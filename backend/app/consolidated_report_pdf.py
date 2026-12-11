"""Reader-facing consolidated A4 PDF from an already authorized source read."""
from decimal import Decimal, InvalidOperation
from io import BytesIO
import re

from fpdf import FPDF
from fpdf.enums import TableCellFillMode
from fpdf.fonts import FontFace
from PIL import Image

from .report_pdf import _font_path, _bold_font_path, _fallback_font_paths, _text
from .reporting_agent import ConsolidatedReport

FOREST = "#27392E"
JADE = "#3C6852"
PALE = "#EDF3ED"
INK = "#1F2C25"
MUTED = "#5F7066"
LINE = "#D3DDD4"
# Neutral table fills: white rows with very light grey stripes. Status colours are never used for striping.
WHITE = "#FFFFFF"
NEUTRAL_STRIPE = "#F4F5F4"
STATUS = {
    "COMPLIANT": "Compliant", "NON_COMPLIANT": "Non-compliant",
    "UNCERTAIN": "Needs verification", "NOT_CHECKED": "Not checked",
    "Pass": "Compliant", "Violation": "Non-compliant", "Needs Review": "Needs verification",
}


def safe_report_filename(report: ConsolidatedReport) -> str:
    anchor = report.identity.incident_id or report.identity.observation_id or "source"
    anchor = re.sub(r"[^A-Za-z0-9_-]", "_", anchor)[:64]
    return f"SafeSite_Consolidated_{report.selection.kind}_{anchor}_{report.generated_at:%Y%m%dT%H%M%SZ}.pdf"


def _date(value):
    return value.strftime("%d %b %Y, %H:%M %z") if value else "Not recorded"


def _label(value):
    return str(value).replace("_", " ").capitalize() if value is not None else "Not recorded"


def _money(value, currency):
    if value is None:
        return "Not recorded"
    try:
        number = Decimal(value)
        if not number.is_finite():
            return "Not recorded"
        # Preserve supplied precision; formatting is not financial calculation.
        places = max(2, -number.as_tuple().exponent)
        amount = f"{number:,.{places}f}"
    except (InvalidOperation, ValueError):
        return "Not recorded"
    return ("\u20b9" if currency == "INR" else (currency or "Currency not recorded") + " ") + amount


def _original(check):
    if not check.interpretation_supported:
        return "Saved legacy: " + (check.original_result or "Not recorded")
    if check.original_result == "Not Applicable":
        return "Not checked"  # Legacy applicability encoding, never a pass.
    if not check.reviews and check.compliance_status == "Not checked":
        return "Not checked"
    return STATUS.get(check.original_automated_outcome or check.original_result, "Not recorded")


def _effective(check):
    if not check.interpretation_supported:
        return "Not recorded (legacy)"
    return check.compliance_status or STATUS.get(check.effective_outcome, "Not recorded")


def _applicability(check):
    return {
        "Applicable": "Applicable", "verified_applicable": "Applicable",
        "Non-applicable": "Not applicable", "not_applicable": "Not applicable",
        "Unverified": "Unverified", "unknown": "Unverified",
    }.get(check.applicability_state or check.applicability, "Not recorded")


class _ConsolidatedPDF(FPDF):
    """Shared page chrome and structured, wrapping, repeated-header tables."""

    def header(self):
        self.set_y(14)
        self.set_font("SafeSite", "B", 10)
        self.set_text_color(FOREST)
        self.cell(0, 6, "SafeSite Risk Intelligence", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(LINE)
        self.line(self.l_margin, 23, self.w - self.r_margin, 23)
        self.set_y(29)

    def footer(self):
        self.set_y(-13)
        self.set_draw_color(LINE)
        self.line(self.l_margin, self.get_y() - 2, self.w - self.r_margin, self.get_y() - 2)
        self.set_font("SafeSite", size=8)
        self.set_text_color(MUTED)
        self.cell(self.epw * .75, 5, "Internal review | Human verification required")
        self.cell(self.epw * .25, 5, f"Page {self.page_no()} of {{nb}}", align="R")

    def paragraph(self, value, *, size=9.5, bold=False, color=INK, line_height=None):
        # Default 5 mm suits body text; large text (e.g. a title) must pass a taller line_height or it overlaps the next line.
        self.set_font("SafeSite", "B" if bold else "", size)
        self.set_text_color(color)
        self.multi_cell(0, line_height or 5, _text(value, unicode_font=True),
                        new_x="LMARGIN", new_y="NEXT", wrapmode="WORD", align="L")

    def heading(self, title, subtitle=None):
        if self.will_page_break(24):
            self.add_page()
        self.ln(3)
        self.paragraph(title, size=15, bold=True, color=FOREST)
        self.ln(3)
        if subtitle:
            self.paragraph(subtitle, color=MUTED)
            self.ln(3)

    def grid(self, headers, rows, widths, *, align=None, size=8.5, neutral=False):
        if not rows:
            return
        self.set_font("SafeSite", size=size)
        self.set_text_color(INK)
        self.set_draw_color(LINE)
        if neutral:
            # fpdf2 paints unstriped rows with the current fill colour, so set white explicitly
            # instead of inheriting whatever an earlier chart left behind.
            self.set_fill_color(WHITE)
        with self.table(
            col_widths=widths, line_height=4.7, padding=2.1,
            text_align=align or "LEFT", wrapmode="WORD", repeat_headings=1,
            cell_fill_color=NEUTRAL_STRIPE if neutral else PALE, cell_fill_mode=TableCellFillMode.ROWS,
            borders_layout="HORIZONTAL_LINES",
            headings_style=FontFace(emphasis="B", color=FOREST, fill_color="#DEE8E0"),
        ) as table:
            for values in [headers, *rows]:
                row = table.row()
                for value in values:
                    row.cell(_text(value if value is not None else "Not recorded", unicode_font=True))
        if neutral:
            self.set_fill_color(WHITE)
        self.ln(4)


def _reviews(pdf, reviews):
    for review in reviews:
        pdf.paragraph(f"{_label(review.review_kind or review.decision)} | {_date(review.created_at)}", bold=True)
        if review.inspection_result:
            pdf.paragraph("Inspection: " + _label(review.inspection_result))
        if review.note:
            pdf.paragraph(review.note)  # Decoded human note, never serialized records.
        if review.evidence_reference:
            pdf.paragraph("Evidence reference: " + review.evidence_reference, size=8, color=MUTED)
        pdf.ln(3)


def render_consolidated_report_pdf(report: ConsolidatedReport, images=()) -> bytes:
    """Layout only: never query, reassess, resolve paths or fetch evidence."""
    font = _font_path()
    if font is None:
        raise RuntimeError("A Unicode report font is required")
    pdf = _ConsolidatedPDF(format="A4")
    pdf.set_margins(16, 29, 16)
    pdf.set_auto_page_break(True, margin=20)
    pdf.add_font("SafeSite", fname=str(font))
    pdf.add_font("SafeSite", style="B", fname=str(_bold_font_path() or font))
    fallbacks = []
    for name, path in _fallback_font_paths():
        pdf.add_font(name, fname=str(path))
        fallbacks.append(name)
    if fallbacks:
        pdf.set_fallback_fonts(fallbacks, exact_match=False)
    pdf.set_title("SafeSite Risk Intelligence - Consolidated Observation Report")
    pdf.set_creator("SafeSite Risk Intelligence")
    pdf.set_creation_date(report.generated_at)
    pdf.alias_nb_pages()
    pdf.add_page()

    identity = report.identity
    synthetic = any(f.detector_name in {"synthetic", "synthetic-scenario"} for f in report.safety.findings)
    pdf.paragraph("SYNTHETIC SCENARIO / INTERNAL REPORT" if synthetic else "INTERNAL OBSERVATION REPORT",
                  size=9, bold=True, color=JADE)
    pdf.ln(6)
    pdf.paragraph("Consolidated Observation Report", size=23, bold=True, color=FOREST)
    pdf.ln(7)
    pdf.paragraph(identity.work_area or "Work area not recorded", size=14, bold=True)
    pdf.paragraph("Observation: " + (identity.observation_id or "Not recorded"))
    if identity.incident_id:
        pdf.paragraph("Incident reference: " + identity.incident_id)
    pdf.paragraph("Observed: " + _date(identity.observed_at))
    pdf.paragraph("Generated: " + _date(report.generated_at), color=MUTED)
    pdf.ln(9)
    insurance = report.associated_insurance or [report.insurance]
    included = [item for item in insurance if item.availability != "not_included"]
    cards = [
        ("Recorded safety findings", str(len(report.safety.findings)), "Unverified observations; not confirmed site facts."),
        ("Overall Site Risk", f"{report.site_risk.overall_band or 'Not assessed'} / {report.site_risk.overall_score if report.site_risk.overall_score is not None else 'Unscored'}", "Highest validated finding score, not a sum."),
        ("Compliance review", _label(report.compliance.evaluation_status), f"{len(report.compliance.checks)} saved checks; original results and reviews remain separate."),
    ]
    if included:
        cards.append(("Insurance information", _label(report.insurance.availability), "Saved incident context, not a claim or coverage decision."))
    for title, value, note in cards:
        with pdf.unbreakable():
            pdf.set_fill_color(PALE)
            pdf.set_font("SafeSite", "B", 10)
            pdf.set_text_color(JADE)
            pdf.multi_cell(0, 7, title, fill=True, new_x="LMARGIN", new_y="NEXT")
            pdf.paragraph(value, size=15, bold=True)
            pdf.paragraph(note, size=9, color=MUTED)
            pdf.ln(4)
    pdf.heading("Executive summary")
    pdf.paragraph(f"This report brings together {len(report.safety.findings)} recorded findings, their saved risk assessments and {len(report.compliance.checks)} policy checks for the selected observation.")
    if synthetic:
        pdf.paragraph("Fictional teaching scenario. The supplied findings and evidence cards are synthetic, not actual YOLO detector output, real workers or verified incident facts.")
    pdf.paragraph("Risk scores are project heuristics, not probabilities of injury. Human review does not certify legal compliance or establish injury causation, coverage or liability.", size=9, color=MUTED)

    pdf.add_page()
    pdf.heading("Safety findings and Site Risk", "Individual findings and validated latest assessments remain distinct from overall observation risk.")
    risks = {item.finding_id: item for item in report.site_risk.latest_findings}
    rows = []
    for finding in report.safety.findings:
        risk = risks.get(finding.finding_id)
        score = risk.validated_score if risk else None
        band = risk.validated_band if risk else None
        rows.append([
            finding.finding_id, finding.hazard_type.replace("_", " ").capitalize(), finding.source_label,
            f"{finding.confidence:.1%}" if finding.confidence is not None else "Not recorded",
            f"{score if score is not None else 'Unscored'} / {band or 'Not assessed'}",
            _label(risk.status) if risk else "Not assessed",
        ])
    pdf.grid(["Finding", "Hazard description", "Source label", "Confidence", "Latest risk", "Status"],
             rows, (18, 43, 27, 24, 34, 32))
    pdf.paragraph(f"Overall risk: {report.site_risk.overall_band or 'Not assessed'} | score {report.site_risk.overall_score if report.site_risk.overall_score is not None else 'Unscored'} | {_label(report.site_risk.overall_status)}", size=12, bold=True)
    if report.site_risk.provisional:
        pdf.paragraph("Provisional: unresolved findings may affect this classification.")
    pdf.heading("Assessment inputs and history")
    pdf.grid(["Finding / version", "Severity", "Likelihood", "Exposure", "Saved score / band", "Assessment"], [
        [f"{a.finding_id} / v{a.assessment_version}" + (" (latest)" if a.is_latest else ""),
         a.severity, a.likelihood, a.exposure,
         f"{a.saved_score if a.saved_score is not None else 'Unscored'} / {a.stored_band or 'Not assessed'}",
         _label(a.saved_status)] for a in report.site_risk.assessments
    ], (34, 22, 24, 22, 42, 34))
    for assessment in report.site_risk.assessments:
        if assessment.explanation:
            pdf.paragraph(f"Finding {assessment.finding_id}, v{assessment.assessment_version}: {assessment.explanation}")
    pdf.heading("Alerts and follow-up")
    pdf.grid(["Alert", "Finding", "Recorded risk", "Lifecycle"], [
        [a.alert_id, a.finding_id, a.risk_band, _label(a.status)] for a in report.safety.alerts
    ], (25, 30, 60, 63))
    if not report.safety.alerts:
        pdf.paragraph("No alerts included in this source read. This does not establish site safety.")
    for recommendation in report.safety.recommendations:
        message = recommendation.get("text") or recommendation.get("message") or recommendation.get("recommendation_text")
        if isinstance(message, str):
            pdf.paragraph(message)
    pdf.paragraph("Detector confidence describes the supplied finding, not injury probability. Scores and alert lifecycle decisions require human interpretation.", color=MUTED)

    pdf.add_page()
    pdf.heading("Compliance evaluation and reviews", "Complete saved catalogue. Assessment status and policy applicability are separate decisions.")
    pdf.paragraph("Not applicable is an applicability state, not a compliant result. Missing evidence and absent detections never establish compliance.", size=9, color=MUTED)
    pdf.ln(4)
    pdf.grid(["Policy", "Original automated outcome", "Effective reviewed status", "Applicability", "Review / evidence note"], [
        [check.rule_id, _original(check), _effective(check), _applicability(check),
         "Positive inspection: " + _label(check.reviews[-1].inspection_result) if check.reviews and check.reviews[-1].inspection_result
         else "Human review recorded" if check.reviews else "No review recorded"]
        for check in report.compliance.checks
    ], (18, 39, 40, 32, 49), size=8.5)
    if not report.compliance.checks:
        pdf.paragraph("No saved Compliance catalogue is included. No compliance conclusion is inferred.")
    for check in report.compliance.checks:
        if check.reviews:
            pdf.heading(check.rule_id + " - recorded human review")
            pdf.paragraph(f"Original: {_original(check)}. Effective: {_effective(check)}. The original finding and evaluation remain unchanged.", bold=True)
            _reviews(pdf, check.reviews)
    for limitation in report.compliance.limitations:
        pdf.paragraph(limitation, size=8, color=MUTED)

    pdf.add_page()
    for item in included:
        pdf.heading("Insurance information", "Saved assessment context. Injury statements are independent of PPE findings; no causal relationship is inferred.")
        pdf.paragraph("Incident: " + (item.incident_id or "Not recorded"), bold=True)
        pdf.paragraph(f"Assessment version: {item.assessment_version if item.assessment_version is not None else 'Not recorded'} | Draft revision: {item.draft_revision if item.draft_revision is not None else 'Not recorded'}")
        pdf.paragraph(f"Reported severity: {_label(item.severity)} | Verification: {_label(item.severity_evidence_status)}")
        money = item.financials
        if money:
            pdf.paragraph(f"Financial basis: {_label(money.basis)} | Currency: {money.currency or 'Not recorded'}", bold=True)
            pdf.grid(["Financial component", "Supplied amount"], [
                [_label(component.name), _money(component.amount, money.currency)] for component in money.components
            ], (110, 68), align=("LEFT", "RIGHT"))
            subtotal_label = "Hypothetical cost subtotal" if money.basis == "hypothetical" else "Recorded cost subtotal (attributed, not verified)" if money.basis == "recorded" else "Supplied cost subtotal (basis not recorded)"
            pdf.paragraph(subtotal_label + ": " + _money(money.known_subtotal, money.currency), size=12, bold=True)
            pdf.paragraph("Completeness: " + _label(money.completeness) + ". Missing components: " + (", ".join(map(_label, money.missing_components)) or "None recorded") + ".")
            if money.total_exposure is None:
                pdf.paragraph("A complete total is not available. Missing values are unknown, not zero.")
            if money.source_reference:
                pdf.paragraph("Cost source: " + money.source_reference, size=8, color=MUTED)
        pdf.paragraph("These figures are not verified losses, insured exposure, a payout or a coverage/liability decision.", size=9, color=MUTED)
        if item.reviews:
            pdf.heading("Insurance human review")
            _reviews(pdf, item.reviews)
        else:
            pdf.paragraph("No Insurance human review is included.")

    pdf.heading("Source provenance and limitations")
    pdf.paragraph("Generated: " + _date(report.generated_at) + " | Observation: " + (identity.observation_id or "Not recorded"), size=8)
    pdf.paragraph("Source consistency: " + _label(report.provenance.source_read_consistency) + ".", size=8)
    if report.compliance.policy_version:
        pdf.paragraph("Compliance version: " + report.compliance.policy_version + " | Evaluated: " + _date(report.compliance.evaluated_at), size=8)
    if report.provenance.compliance_captured_at:
        pdf.paragraph("Compliance captured in Insurance: " + _date(report.provenance.compliance_captured_at), size=8)
    pdf.paragraph("Source fingerprint (change-detection reference, not a signature):", size=8, bold=True)
    pdf.paragraph(report.source_fingerprint, size=7.5, color=MUTED)
    for limitation in report.limitations:
        pdf.paragraph(limitation, size=8, color=MUTED)
    for item in included:
        for limitation in item.limitations:
            pdf.paragraph(limitation, size=8, color=MUTED)

    if images or report.evidence.items:
        pdf.add_page()
        pdf.heading("Evidence appendix", "Current retained images; not an immutable capture-time image archive.")
        if synthetic:
            pdf.paragraph("Synthetic teaching cards - not YOLO output, real worker photographs or proof of injury.", size=9, bold=True)
        pdf.ln(3)
        supplied = dict(images)
        for evidence in report.evidence.items:
            caption = "Original evidence" if evidence.variant == "original" else "Annotated evidence"
            data = supplied.get(evidence.variant)
            if data:
                with Image.open(BytesIO(data)) as image:
                    width, height = image.size
                image_height = min(pdf.epw * height / width, 82)
                image_width = image_height * width / height
                if pdf.will_page_break(image_height + 25):
                    pdf.add_page()
                pdf.paragraph(caption, bold=True)
                pdf.image(BytesIO(data), x=pdf.l_margin + (pdf.epw - image_width) / 2,
                          y=pdf.get_y(), w=image_width, h=image_height, alt_text=caption)
                pdf.set_y(pdf.get_y() + image_height + 2)
            else:
                pdf.paragraph(caption + ": " + _label(evidence.availability), bold=True)
            pdf.paragraph(f"Availability: {_label(evidence.availability)} | Bytes: {evidence.byte_count if evidence.byte_count is not None else 'Not recorded'}", size=7.5, color=MUTED)
            if evidence.sha256:
                pdf.paragraph("SHA-256: " + evidence.sha256, size=7, color=MUTED)
            pdf.ln(3)
    return bytes(pdf.output())
