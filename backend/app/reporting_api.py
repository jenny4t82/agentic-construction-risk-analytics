"""Additive authenticated Reporting endpoints; existing reports stay unchanged."""
import logging
from contextlib import contextmanager

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .auth import require_safety_manager
from .database import get_db
from .db_models import UserAccount
from .reporting_agent import ConsolidatedReport, DownloadRequest, ReportSelection
from .reporting_service import ReportSourceError, load_authorized_report
from .consolidated_report_pdf import (
    _ConsolidatedPDF, FOREST, JADE, INK, MUTED, PALE, LINE, WHITE,
    render_consolidated_report_pdf, safe_report_filename,
)
from .report_pdf import _font_path, _bold_font_path, _fallback_font_paths
from .retrieval_errors import retrieval_error
from .compliance_analytics import compliance_analytics
from .insurance_analytics import insurance_analytics
from .analytics import get_safety_analytics

router = APIRouter(prefix="/reports/consolidated", tags=["Reporting Agent"])
logger = logging.getLogger(__name__)
REPORT_HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


PERIOD_SCOPES = {"safety", "compliance", "insurance", "consolidated"}
# Labels only: say what each Compliance count is counting. Numbers and rules are unchanged.
# Automatic PPE outcomes fold Not checked into Uncertain (compliance_analytics); catalogue statuses keep it separate.
AUTOMATIC_OUTCOME_LABELS = {"COMPLIANT": "Compliant checks", "NON_COMPLIANT": "Non-compliant checks",
                            "UNCERTAIN": "Uncertain checks (incl. not checked)"}
COMPLIANCE_COUNT_NOTE = ("Counts below are policy checks in each observation's latest saved evaluation, not observations. "
                         "Catalogue policy checks cover all 12 catalogue policies (C001-C012) and list Not checked separately. "
                         "Automatic PPE checks cover C001, C003 and C004 only and count Not checked as Uncertain, "
                         "so the two Uncertain figures measure different things.")


def _period_report(db, actor, start: datetime, end: datetime, scope: str):
    if scope not in PERIOD_SCOPES or start >= end:
        raise HTTPException(422, detail={"code": "invalid_period"})
    if db is None:
        raise HTTPException(503, detail={"code": "persistence_unavailable"}, headers=REPORT_HEADERS)
    # Analytics services enforce the same owner/role scope as dashboard APIs.
    safety = get_safety_analytics(db, start=start, end=end)
    compliance = jsonable_encoder(compliance_analytics(db, start=start, end=end))
    insurance = jsonable_encoder(insurance_analytics(db, actor, start=start, end=end))
    included_sections = [scope] if scope != "consolidated" else ["safety", "compliance", "insurance"]
    return {
        "title": "SafeSite Period Report",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "period": {"start": start.isoformat(), "end_exclusive": end.isoformat()},
        "scope": scope,
        "generated_by": {"user_id": actor.user_id, "role": actor.role},
        "included_sections": included_sections,
        "demo_data_notice": "Synthetic records, when present, are DEMO DATA and are not real incidents, claims, or compliance findings.",
        "safety": {"findings": safety.total_violations, "observations": safety.unique_observation_count,
                   "alerts": safety.individual_alert_count, "risk_distribution": safety.risk_level_distribution},
        "compliance": compliance,
        "insurance": insurance,
    }


def _flat_numeric_rows(value, prefix=""):
    rows = []
    if not isinstance(value, dict):
        return rows
    for key, item in value.items():
        label = f"{prefix} / {key.replace('_', ' ')}" if prefix else key.replace("_", " ")
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            rows.append((label, f"{item:g}"))
        elif isinstance(item, dict):
            rows.extend(_flat_numeric_rows(item, label))
    return rows


def _period_bar_chart(pdf, title, values, labels=None):
    """Render a compact, labeled vector bar chart only when real counts exist."""
    labels = labels or {}
    rows = [(labels.get(label, str(label).replace("_", " ").title()), value, str(label).upper())
            for label, value in (values.items() if isinstance(values, dict) else [])
            if isinstance(value, int) and not isinstance(value, bool) and value > 0]
    if not rows:
        return
    pdf.heading(title)
    label_width, value_width = 62, 14
    bar_width = pdf.epw - label_width - value_width - 4
    maximum = max(value for _, value, _ in rows)
    for label, value, raw_label in rows:
        if pdf.will_page_break(9):
            pdf.add_page()
        y = pdf.get_y()
        pdf.set_font("SafeSite", size=8)
        pdf.set_text_color(INK)
        pdf.set_xy(pdf.l_margin, y)
        pdf.cell(label_width, 7, label[:40])
        x = pdf.l_margin + label_width
        pdf.set_fill_color(238, 242, 239)
        pdf.rect(x, y + 1.5, bar_width, 4, style="F")
        if "NON_COMPLIANT" in raw_label or raw_label in {"FATAL", "CRITICAL", "HIGH"}:
            color = "#B83F38"
        elif "UNCERTAIN" in raw_label or "UNKNOWN" in raw_label or raw_label in {"MODERATE", "SERIOUS"}:
            color = "#C28725"
        else:
            color = JADE
        pdf.set_fill_color(*(int(color[i:i + 2], 16) for i in (1, 3, 5)))
        pdf.rect(x, y + 1.5, max(1.5, bar_width * value / maximum), 4, style="F")
        pdf.set_xy(x + bar_width + 2, y)
        pdf.set_font("SafeSite", "B", 8)
        pdf.cell(value_width, 7, str(value), align="R")
        pdf.set_y(y + 8)
    # Do not leave a status colour active: later tables would inherit it as a row fill.
    pdf.set_fill_color(WHITE)
    pdf.ln(2)


def _period_pdf(report):
    font = _font_path()
    if font is None:
        raise RuntimeError("A Unicode report font is required")
    pdf = _ConsolidatedPDF(format="A4")
    pdf.set_margins(16, 29, 16)
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_font("SafeSite", fname=str(font))
    pdf.add_font("SafeSite", style="B", fname=str(_bold_font_path() or font))
    fallbacks = []
    for name, path in _fallback_font_paths():
        pdf.add_font(name, fname=str(path))
        fallbacks.append(name)
    if fallbacks:
        pdf.set_fallback_fonts(fallbacks, exact_match=False)
    pdf.set_title("SafeSite Risk Intelligence - Period Report")
    pdf.set_creator("SafeSite Risk Intelligence")
    pdf.set_creation_date(datetime.fromisoformat(report["generated_at"]))
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.set_text_color(JADE)
    pdf.paragraph("SYNTHETIC DEMO DATA IS IDENTIFIED; LIVE DATA IS NOT RECLASSIFIED", size=9, bold=True, color=JADE)
    pdf.ln(4)
    pdf.paragraph("Period analytics report", size=23, bold=True, color=FOREST, line_height=11)
    pdf.ln(1)
    pdf.paragraph("Scope: " + report["scope"].capitalize() + " Agent" if report["scope"] != "consolidated" else "Scope: Consolidated authorized portfolio", bold=True)
    pdf.paragraph(f"Period: {report['period']['start']} to {report['period']['end_exclusive']} (end exclusive)")
    pdf.paragraph("Generated: " + report["generated_at"], color=MUTED)
    pdf.ln(3)
    pdf.paragraph(report["demo_data_notice"], size=9, color=MUTED)
    pdf.heading("Executive summary")
    safety = report["safety"]
    compliance = report["compliance"]
    insurance = report["insurance"]
    cards = []
    if "safety" in report["included_sections"]:
        cards.extend([("Observations", safety["observations"]), ("Safety findings", safety["findings"]), ("Alerts", safety["alerts"])])
    if "compliance" in report["included_sections"]:
        obs = compliance.get("observations", {})
        evals = compliance.get("evaluations", {})
        cards.extend([("Compliance observations", obs.get("total", 0)), ("Saved evaluations", evals.get("latest", 0)), ("Verified-applicable rate", f"{compliance.get('compliance_rate') if compliance.get('compliance_rate') is not None else 'N/A'}%")])
    if "insurance" in report["included_sections"]:
        incidents = insurance.get("incidents", {})
        cards.extend([("Insurance incidents", incidents.get("total", 0)), ("Assessed incidents", incidents.get("with_assessment", 0))])
    width = pdf.epw / 2
    # Two-column tile grid: both tiles in a row start at the row's saved top y and have the same
    # height (7 mm label + 9 mm value); the cursor then moves below the row before the next one.
    label_height, value_height, row_gap = 7, 9, 4
    for row_start in range(0, len(cards), 2):
        if pdf.will_page_break(label_height + value_height + row_gap): pdf.add_page()
        row_top = pdf.get_y()
        for column, (label, value) in enumerate(cards[row_start:row_start + 2]):
            x = pdf.l_margin + column * width
            pdf.set_fill_color(PALE)
            pdf.set_draw_color(LINE)
            pdf.set_xy(x, row_top)
            pdf.set_font("SafeSite", "B", 9)
            pdf.set_text_color(JADE)
            pdf.cell(width, label_height, str(label), border=1, fill=True, new_x="RIGHT", new_y="TOP")
            pdf.set_xy(x, row_top + label_height)
            pdf.set_font("SafeSite", "B", 15)
            pdf.set_text_color(INK)
            pdf.cell(width, value_height, str(value), border="LRB", fill=True, new_x="RIGHT", new_y="TOP")
        pdf.set_xy(pdf.l_margin, row_top + label_height + value_height + row_gap)
    for section in report["included_sections"]:
        pdf.add_page()
        if section == "safety":
            pdf.heading("Safety & Site Risk", "Persisted observations and supported risk/alert analytics.")
            pdf.grid(["Measure", "Count"], [["Observations", safety["observations"]], ["Supported findings", safety["findings"]], ["Individual alerts", safety["alerts"]]], (120, 58), neutral=True)
            distribution = safety.get("risk_distribution", {})
            if isinstance(distribution, dict) and distribution:
                _period_bar_chart(pdf, "Finding risk distribution", distribution)
                pdf.heading("Finding risk distribution counts")
                pdf.grid(["Risk band", "Finding rows"], [[str(k).capitalize(), v] for k, v in distribution.items()], (120, 58), neutral=True)
        elif section == "compliance":
            pdf.heading("Compliance", "Latest saved evaluations; applicability, review and non-compliance remain separate dimensions.")
            pdf.paragraph("Verified-applicable compliance rate: " + (f"{compliance['compliance_rate']}% ({compliance['compliance_rate_numerator']}/{compliance['compliance_rate_denominator']})" if compliance.get("compliance_rate") is not None else "not calculable (zero denominator)"), bold=True)
            _period_bar_chart(pdf, "Automatic PPE policy checks by outcome (C001, C003, C004)", compliance.get("supported_outcomes"), AUTOMATIC_OUTCOME_LABELS)
            pdf.paragraph(COMPLIANCE_COUNT_NOTE, size=8, color=MUTED)
            pdf.ln(2)
            rows = []
            for title, source, folds_not_checked in (
                    ("Catalogue policy checks (C001-C012)", compliance.get("catalogue_statuses"), False),
                    ("Automatic PPE checks", compliance.get("supported_outcomes"), True),
                    ("Automatic PPE checks, verified applicable", compliance.get("applicable_outcomes"), True),
                    ("Automatic PPE checks: review and availability", compliance.get("supported_results"), False)):
                rows.extend([[title, f"{name} (incl. not checked)" if folds_not_checked and name == "UNCERTAIN" else name, count]
                             for name, count in _flat_numeric_rows(source)])
            rules = compliance.get("rules", {})
            for rule_id, rule in rules.items() if isinstance(rules, dict) else []:
                rows.extend([[f"Automatic PPE checks, policy {rule_id}",
                              "Uncertain (incl. not checked)" if name.split(" / ")[-1] == "UNCERTAIN" else name.split(" / ")[-1].capitalize(), count]
                             for name, count in _flat_numeric_rows(rule)])
            if rows:
                pdf.grid(["Population", "Status / measure", "Policy checks"], rows, (52, 86, 40), size=8, neutral=True)
        else:
            pdf.heading("Insurance", "Authorized persisted incidents and latest saved assessments; this is not claim adjudication.")
            _period_bar_chart(pdf, "Latest saved injury severity", insurance.get("severity"))
            rows = []
            for title, source in (("Incident coverage", insurance.get("incidents")), ("Assessment coverage", insurance.get("assessments")), ("Severity", insurance.get("severity")), ("Severity evidence", insurance.get("severity_evidence_status")), ("Reviews", insurance.get("reviews")), ("Financial completeness", insurance.get("financial"))):
                rows.extend([[title, name.split(" / ")[-1].replace("_", " ").capitalize(), count] for name, count in _flat_numeric_rows(source)])
            if rows:
                pdf.grid(["Measure group", "Status / measure", "Count"], rows, (52, 86, 40), size=8, neutral=True)
            currencies = insurance.get("currencies", [])
            if currencies:
                pdf.heading("Saved financial groups by currency and basis")
                pdf.grid(["Currency / basis", "Incidents", "Known subtotal", "Complete total"], [[f"{r.get('currency')} / {r.get('basis') or 'unspecified'}", r.get("assessed_incidents"), r.get("known_component_subtotal") or "N/A", r.get("complete_exposure_total") or "N/A"] for r in currencies], (48, 28, 48, 48), size=8, neutral=True)
                pdf.paragraph("Currencies and recorded/hypothetical bases are not combined. Amounts are saved aggregates, not verified loss or payout.", size=8, color=MUTED)
    pdf.heading("Provenance and limitations")
    pdf.paragraph(f"Generated by {report['generated_by']['role']} account {report['generated_by']['user_id']} using persisted analytics. Dates are start-inclusive and end-exclusive.")
    pdf.paragraph("Synthetic tagged records are demonstration data only. Unmarked records remain ordinary persisted application data. Report is read-only and is not safety certification, statutory compliance certification, verified loss, coverage, liability or claim adjudication.", size=8, color=MUTED)
    return bytes(pdf.output())


@router.get("/period/preview", tags=["Reporting Agent"])
def preview_period_report(start: datetime, end: datetime, scope: str = Query("consolidated", pattern="^(safety|compliance|insurance|consolidated)$"),
                          actor: UserAccount = Depends(require_safety_manager), db=Depends(get_db)):
    with reporting_read_session(db) as (source, _consistency):
        current_actor = source.get(UserAccount, actor.user_id)
        if current_actor is None or not current_actor.is_active:
            raise HTTPException(401, detail={"code": "invalid_session"}, headers=REPORT_HEADERS)
        return _period_report(source, current_actor, start, end, scope)


@router.get("/period/download", tags=["Reporting Agent"])
def download_period_report(start: datetime, end: datetime, scope: str = Query("consolidated", pattern="^(safety|compliance|insurance|consolidated)$"),
                           actor: UserAccount = Depends(require_safety_manager), db=Depends(get_db)):
    with reporting_read_session(db) as (source, _consistency):
        current_actor = source.get(UserAccount, actor.user_id)
        if current_actor is None or not current_actor.is_active:
            raise HTTPException(401, detail={"code": "invalid_session"}, headers=REPORT_HEADERS)
        report = _period_report(source, current_actor, start, end, scope)
        content = _period_pdf(report)
    return Response(content=content, media_type="application/pdf", headers={
        **REPORT_HEADERS, "Content-Disposition": 'attachment; filename="SafeSite_Period_Report.pdf"',
    })


@contextmanager
def reporting_read_session(db):
    """Auth may have queried db already. Use a NEW connection for PostgreSQL.

    Isolation/read-only options are installed BEFORE any SQL on that connection.
    SQLite fixtures use their explicit transaction; not a PostgreSQL guarantee.
    No mutations/commit are issued by Reporting.
    """
    if db.get_bind().dialect.name == "postgresql":
        with db.get_bind().engine.connect().execution_options(
            isolation_level="REPEATABLE READ", postgresql_readonly=True,
        ) as connection:
            with Session(bind=connection, autoflush=False) as source_session:
                yield source_session, "postgresql_repeatable_read"
    else:
        with db.no_autoflush:
            yield db, "fixture_transaction"


def _read(selection, db, actor):
    if db is None:
        raise HTTPException(503, detail={"code": "persistence_unavailable"}, headers=REPORT_HEADERS)
    try:
        with reporting_read_session(db) as (source, consistency):
            current_actor = source.get(UserAccount, actor.user_id)
            if current_actor is None or not current_actor.is_active:
                raise HTTPException(401, detail={"code": "invalid_session"}, headers=REPORT_HEADERS)
            return load_authorized_report(source, current_actor, selection, consistency=consistency)
    except ReportSourceError as error:
        raise HTTPException(error.status, detail={"code": error.code}, headers=REPORT_HEADERS) from None
    except SQLAlchemyError as error:
        failure = retrieval_error(error, operation="consolidated_source_read", logger=logger)
        failure.headers = REPORT_HEADERS
        raise failure from None
    except HTTPException:
        raise
    except Exception as error:
        failure = retrieval_error(error, operation="consolidated_source_assembly", logger=logger)
        failure.headers = REPORT_HEADERS
        raise failure from None


@router.post("/preview", response_model=ConsolidatedReport)
def preview_report(selection: ReportSelection, response: Response,
                   actor: UserAccount = Depends(require_safety_manager), db=Depends(get_db)):
    response.headers.update(REPORT_HEADERS)
    return _read(selection, db, actor).report


@router.post("/download")
def download_report(request: DownloadRequest, actor: UserAccount = Depends(require_safety_manager), db=Depends(get_db)):
    loaded = _read(request.selection, db, actor)
    if loaded.report.source_fingerprint != request.expected_source_fingerprint:
        raise HTTPException(409, detail={"code": "source_changed", "message": "Saved source information changed; generate a new preview."}, headers=REPORT_HEADERS)
    try:
        content = render_consolidated_report_pdf(loaded.report, loaded.images)
    except Exception:
        logger.error("Consolidated PDF rendering failed")
        raise HTTPException(500, detail={"code": "pdf_generation_failed"}, headers=REPORT_HEADERS) from None
    return Response(content=content, media_type="application/pdf", headers={
        **REPORT_HEADERS, "Content-Disposition": f'attachment; filename="{safe_report_filename(loaded.report)}"',
    })
