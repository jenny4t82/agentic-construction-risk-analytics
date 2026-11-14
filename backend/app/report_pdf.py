"""Accessible, text-first A4 presentation for canonical safety reports."""

from io import BytesIO
from pathlib import Path
from typing import Any, Iterable

from fpdf import FPDF
from fpdf.enums import TableBordersLayout, TableCellFillMode
from fpdf.fonts import FontFace

try:
    from PIL import Image, ImageOps
except ImportError:  # pragma: no cover - Pillow is already a runtime dependency
    Image = None
    ImageOps = None


NAVY = "#123047"
TEAL = "#0F766E"
INK = "#1E293B"
MUTED = "#475569"
PALE = "#F1F5F9"
MAX_EVIDENCE_IMAGES = 8
MAX_IMAGE_SIZE = (1280, 960)


def _font_path() -> Path | None:
    for candidate in (
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
    ):
        if candidate.is_file():
            return candidate
    return None


def _bold_font_path() -> Path | None:
    for candidate in (
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
    ):
        if candidate.is_file():
            return candidate
    return None


def _fallback_font_paths() -> list[tuple[str, Path]]:
    """Return optional local CJK/Indic fonts without adding project dependencies."""
    candidates = (
        ("SafeSiteCJK", Path("C:/Windows/Fonts/msyh.ttc")),
        ("SafeSiteJapanese", Path("C:/Windows/Fonts/msgothic.ttc")),
        ("SafeSiteIndic", Path("C:/Windows/Fonts/Nirmala.ttc")),
        ("SafeSiteCJK", Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")),
        ("SafeSiteIndic", Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf")),
    )
    found: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for name, path in candidates:
        if name not in seen and path.is_file():
            found.append((name, path))
            seen.add(name)
    return found


def _text(value: Any, *, unicode_font: bool) -> str:
    text = str(value if value is not None else "—")
    text = "".join(character for character in text if character in "\n\t" or ord(character) >= 32)
    return text if unicode_font else text.encode("latin-1", errors="replace").decode("latin-1")


def _hazard_label(value: str | None) -> str:
    return value.replace("_", " ").title() if value else "Finding unavailable"


def _date_text(value: Any) -> str:
    return value.isoformat() if hasattr(value, "isoformat") else str(value or "—")


def _image_jpeg(path: Path) -> BytesIO:
    """Create a bounded, orientation-correct in-memory JPEG; never alter source."""
    if Image is None or ImageOps is None:
        raise RuntimeError("Pillow image processing is unavailable")
    with Image.open(path) as source:
        oriented = ImageOps.exif_transpose(source)
        oriented.thumbnail(MAX_IMAGE_SIZE)
        if oriented.mode in {"RGBA", "LA"} or "transparency" in oriented.info:
            rgba = oriented.convert("RGBA")
            flattened = Image.new("RGB", rgba.size, "white")
            flattened.paste(rgba, mask=rgba.getchannel("A"))
            image = flattened
        else:
            image = oriented.convert("RGB")
        output = BytesIO()
        image.save(output, format="JPEG", quality=80, optimize=True)
        output.seek(0)
        return output


def _set_table_body_colors(pdf: FPDF) -> None:
    """Reset section-header colors before alternating table body rows."""
    pdf.set_fill_color(255, 255, 255)
    pdf.set_text_color(30, 41, 59)


class _ReportPDF(FPDF):
    def footer(self) -> None:
        self.set_y(-11)
        self.set_font("Helvetica", size=8)
        self.set_text_color(71, 85, 105)
        self.cell(0, 6, f"SafeSite Risk Intelligence  |  Page {self.page_no()} of {{nb}}", align="C")


def _ensure_evidence_block_fits(
    pdf: _ReportPDF, image_height: float, *, prefix_height: float = 0,
) -> None:
    """Keep the evidence caption and image together when a page is nearly full."""
    caption_height = 18  # Three wrapped metadata lines plus their small gaps.
    image_gap = 2
    if pdf.get_y() + prefix_height + caption_height + image_height + image_gap > pdf.page_break_trigger:
        pdf.add_page()


def _ensure_minimum_vertical_space(pdf: _ReportPDF, height: float) -> None:
    """Avoid splitting a short closing section onto an almost-empty page."""
    if pdf.get_y() + height > pdf.page_break_trigger:
        pdf.add_page()


def render_safety_report_pdf(
    report: dict[str, Any], *, evidence_items: Iterable[dict[str, Any]] = (),
) -> bytes:
    """Render canonical report metrics and a bounded optional evidence appendix."""
    pdf = _ReportPDF(format="A4")
    pdf.alias_nb_pages()
    pdf.set_margins(16, 15, 16)
    pdf.set_auto_page_break(auto=True, margin=17)
    pdf.add_page()

    font_file = _font_path()
    font = "Helvetica"
    unicode_font = font_file is not None
    bold_font = False
    if font_file is not None:
        pdf.add_font("SafeSite", fname=str(font_file))
        font = "SafeSite"
        bold_file = _bold_font_path()
        if bold_file is not None:
            pdf.add_font("SafeSite", style="B", fname=str(bold_file))
            bold_font = True
        fallback_fonts = []
        for fallback_name, fallback_path in _fallback_font_paths():
            pdf.add_font(fallback_name, fname=str(fallback_path))
            fallback_fonts.append(fallback_name)
        if fallback_fonts:
            pdf.set_fallback_fonts(fallback_fonts, exact_match=False)
    pdf.set_title("SafeSite Construction Safety Intelligence Report")
    pdf.set_subject("Persisted safety observations, PPE assessments, alerts and analytics")
    pdf.set_creator("SafeSite Risk Intelligence")
    pdf.set_author(str(report.get("generated_by", {}).get("email", "SafeSite")))
    generated_at = report.get("generated_at")
    if hasattr(generated_at, "tzinfo"):
        pdf.set_creation_date(generated_at)

    def line(value: Any, *, size: int = 9, space: float = 0, color: str = INK, bold: bool = False) -> None:
        pdf.set_font(font, style="B" if bold and (font == "Helvetica" or bold_font) else "", size=size)
        pdf.set_text_color(color)
        pdf.multi_cell(0, 5.2, _text(value, unicode_font=unicode_font), new_x="LMARGIN", new_y="NEXT")
        if space:
            pdf.ln(space)

    def section(title: str, subtitle: str | None = None) -> None:
        # Keep the compact report from spilling a final methodology paragraph
        # onto an otherwise empty page while retaining visible section gaps.
        pdf.ln(1.5)
        pdf.set_fill_color(18, 48, 71)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font(font, style="B" if font == "Helvetica" or bold_font else "", size=12)
        pdf.cell(0, 8, _text(title, unicode_font=unicode_font), fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(INK)
        if subtitle:
            line(subtitle, size=8, color=MUTED, space=1)

    def table(headers: list[str], rows: Iterable[Iterable[Any]], widths: list[float] | None = None) -> None:
        normalized = [[_text(value, unicode_font=unicode_font) for value in row] for row in rows]
        if not normalized:
            line("No records in this section for the selected report scope.", size=8, color=MUTED)
            return
        # FPDF2 alternates the configured row fill with the current document
        # fill. Sections use navy, so reset both colors to keep body-row text
        # readable against its background.
        _set_table_body_colors(pdf)
        with pdf.table(
            width=pdf.epw,
            col_widths=widths or [1] * len(headers),
            line_height=4.8,
            padding=(1.3, 1.5),
            headings_style=FontFace(emphasis="B", color="#FFFFFF", fill_color=NAVY, size_pt=8),
            cell_fill_color=PALE,
            cell_fill_mode=TableCellFillMode.ROWS,
            borders_layout=TableBordersLayout.HORIZONTAL_LINES,
            repeat_headings=1,
            wrapmode="WORD",
        ) as pdf_table:
            header = pdf_table.row()
            for value in headers:
                header.cell(_text(value, unicode_font=unicode_font))
            for values in normalized:
                row = pdf_table.row()
                for value in values:
                    row.cell(value)

    scope = report.get("scope", {})
    summary = report.get("summary", {})
    pdf.set_text_color(NAVY)
    pdf.set_font(font, style="B" if font == "Helvetica" or bold_font else "", size=20)
    pdf.multi_cell(0, 9, "SafeSite Risk Intelligence", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(TEAL)
    pdf.set_font(font, style="B" if font == "Helvetica" or bold_font else "", size=15)
    pdf.multi_cell(0, 7, "Construction Safety Report", new_x="LMARGIN", new_y="NEXT")
    line("Generated: " + _date_text(generated_at), size=8, color=MUTED)
    creator = report.get("generated_by", {})
    line(f"Prepared by: {creator.get('email', 'Unavailable')} ({creator.get('role', 'role unavailable')})", size=8, color=MUTED)
    start, end = scope.get("window_start"), scope.get("window_end")
    period = "All recorded history" if start is None and end is None else f"{_date_text(start) if start else 'Beginning'} inclusive  to  {_date_text(end) if end else 'Present'} exclusive"
    line(f"Observation period: {period}", size=8, color=MUTED)
    areas = "All work areas" if scope.get("all_work_areas") else ", ".join(scope.get("work_areas", [])) or "No named areas selected"
    if scope.get("include_unassigned") and not scope.get("all_work_areas"):
        areas += ", Unassigned work area"
    line(f"Work areas: {areas}", size=8, color=MUTED, space=2)

    section("1. Executive Safety Summary", "Counts describe persisted records within the selected observation-time and work-area scope.")
    table(
        ["Measure", "Count", "Unit / meaning"],
        [
            ("Observations", summary.get("total_observations", 0), "Distinct persisted observation IDs"),
            ("Supported PPE findings", summary.get("supported_ppe_findings", 0), "Supported detected-hazard rows"),
            ("Individual alerts", summary.get("individual_alert_count", summary.get("actionable_alerts", 0)), "Persisted alert records"),
            ("Unresolved alerts", summary.get("unresolved_individual_alert_count", 0), "Open or acknowledged alerts"),
            ("Safety cases", summary.get("safety_case_count", 0), "Unique observations with one or more alerts"),
            ("Unresolved cases", summary.get("unresolved_safety_case_count", 0), "Cases summarized as open or acknowledged"),
            ("Pending assessments", summary.get("pending_assessments", 0), "Latest pending assessment per supported finding"),
            ("Incomplete / missing", f"{summary.get('incomplete_assessments', 0)} / {summary.get('missing_assessments', 0)}", "Latest assessment state per supported finding"),
        ], [1.2, .5, 2.3],
    )
    if not summary.get("total_observations"):
        line("No recorded SafeSite observations match the selected report scope.", size=9, color=MUTED, space=2)

    section("2. Risk Assessment Overview", "Observation-level and finding-level distributions use different units; bands are not accident probabilities.")
    overall = report.get("overall_observation_risk", {})
    table(["Overall observation risk", "Observations"], overall.get("risk_distribution", {}).items(), [2, 1])
    line(f"Provisional observations: {overall.get('provisional_observation_count', 0)} of {overall.get('observation_count', 0)} observations.", size=8)
    line("A provisional score is the highest valid completed finding score while one or more findings remain pending or incomplete. Pending, incomplete, and no-supported-finding states have no fabricated score.", size=8, color=MUTED)
    line("Validated latest finding risk (supported finding rows): " + ", ".join(f"{key}: {value}" for key, value in report.get("validated_finding_risk_distribution", {}).items()), size=8)
    line("Risk scores are project-defined heuristic assessments and are not validated probabilities of an accident.", size=8, color=MUTED)

    section("3. Safety Cases and Alert Lifecycle", "A safety case is derived from one observation and its child alerts; case status is distinct from risk classification.")
    cases = report.get("safety_cases", {})
    table(["Case status", "Cases"], cases.get("case_status_counts", {}).items(), [2, 1])
    table(
        ["Observation / case", "Status", "Alerts", "Unresolved", "Review"],
        ((f"{item['observation_id']}\n{item['case_id']}", item["case_status"], item["alert_count"], item["unresolved_alert_count"], "Required" if item["review_required"] else "—") for item in cases.get("cases", [])),
        [1.8, 1, .55, .75, .7],
    )
    line("Individual alert lifecycle: " + ", ".join(f"{key}: {value}" for key, value in report.get("alert_status_counts", {}).items()), size=8)
    line("Mixed closed child states remain mixed_closed. Open and acknowledged child alerts are unresolved.", size=8, color=MUTED)

    section("4. Zone Analytics", "Frequency is not severity. Work areas are operator-entered names; the most frequent area is not necessarily the highest-risk area.")
    zone = report.get("zone_analytics", {})
    table(
        ["Work area", "Findings", "Distinct obs.", "Valid assessments", "Pending", "Incomplete", "Alerts", "Cases"],
        ((item["work_area"], item["supported_hazard_finding_rows"], item["distinct_observations"], item["valid_latest_completed_assessments"], item["pending_latest_assessments"], item["incomplete_latest_assessments"], item["individual_alert_count"], item["safety_case_count"]) for item in zone.get("work_areas", [])),
        [1.15, .6, .9, .95, .55, .7, .55, .55],
    )
    if not zone.get("work_areas"):
        line("No named work-area metrics are available in this scope; unassigned observations remain in overall totals where selected.", size=8, color=MUTED)
    line("Finding-level legacy risk uses stored band labels for compatibility. Validated assessment and overall observation summaries are shown separately above.", size=8, color=MUTED)

    section("5. Recurring Hazard Patterns", "Recurrence means the same supported PPE category appears in distinct observations in the same named work area; it does not identify workers.")
    recurrence = report.get("recurrence_analytics", {})
    recurring_rows = (
        (item["work_area"], _hazard_label(item["hazard_type"]), item["observation_count"], "Repeated" if item["is_repeated"] else "Observed once", ", ".join(item["observation_ids"]))
        for item in recurrence.get("groups", [])
    )
    table(["Work area", "Supported PPE category", "Distinct observations", "Pattern", "Observation IDs"], recurring_rows, [1, 1.2, .9, .8, 1.1])
    if not recurrence.get("groups"):
        line("No supported named-area hazard groups match this report scope.", size=8, color=MUTED)

    evidence_list = list(evidence_items)[:MAX_EVIDENCE_IMAGES]
    if evidence_list and Image is not None:
        # Keep the section label with its first usable evidence block too.
        for candidate in evidence_list:
            try:
                preview = _image_jpeg(Path(candidate["path"]))
                with Image.open(preview) as processed:
                    width, height = processed.size
                preview_height = min(155, pdf.epw) * height / width
                _ensure_evidence_block_fits(pdf, preview_height, prefix_height=20)
                break
            except (OSError, ValueError, RuntimeError, KeyError, TypeError, ZeroDivisionError):
                continue
    section("6. Selected Supporting Evidence", f"A deterministic selection of at most {MAX_EVIDENCE_IMAGES} images is included; it is not the complete observation population.")
    if not evidence_list:
        line("No available evidence images were selected for this report. Observation metadata and finding summaries remain available above.", size=8, color=MUTED)
    for item in evidence_list:
        image_data = None
        image_height = 0.0
        try:
            image_data = _image_jpeg(Path(item["path"]))
            if Image is not None:
                with Image.open(image_data) as processed:
                    image_width, processed_height = processed.size
                image_data.seek(0)
                image_height = min(155, pdf.epw) * processed_height / image_width
                _ensure_evidence_block_fits(pdf, image_height)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, ZeroDivisionError):
            image_data = None

        caption = f"Observation {item.get('observation_id')}  |  {item.get('work_area')}  |  {_date_text(item.get('observed_at'))}"
        line(caption, size=8, bold=True, space=1)
        line(f"Evidence: {item.get('variant', 'unknown').title()} image  |  Findings: {', '.join(_hazard_label(value) for value in item.get('hazard_types', [])) or 'No supported PPE finding'}", size=8, color=MUTED)
        risk = item.get("overall_risk", {})
        risk_label = f"{risk.get('overall_risk_band')} ({risk.get('overall_risk_score')})" if risk.get("overall_risk_score") is not None else str(risk.get("overall_risk_status", "unavailable")).replace("_", " ")
        line(f"Overall observation risk: {risk_label}{' — provisional' if risk.get('overall_risk_provisional') else ''}", size=8, color=MUTED, space=1)
        if image_data is not None:
            try:
                image_data.seek(0)
                pdf.image(image_data, w=min(155, pdf.epw), keep_aspect_ratio=True, alt_text=f"{item.get('variant')} evidence for observation {item.get('observation_id')}")
            except (OSError, ValueError, RuntimeError, KeyError, TypeError):
                line("Image unavailable or unreadable; the report continues without this optional image.", size=8, color=MUTED)
        else:
            line("Image unavailable or unreadable; the report continues without this optional image.", size=8, color=MUTED)
        pdf.ln(2)

    _ensure_minimum_vertical_space(pdf, 55)
    section("7. Methodology and Limitations")
    line(report.get("disclaimer", "This report summarizes persisted observations and does not certify site safety."), size=8)
    line("Metrics use observation time with timezone-aware bounds: start inclusive, end exclusive. Generation time includes its timezone offset.", size=8, color=MUTED)
    line("Observations, findings, alerts and cases are distinct units. Risk is heuristic, not accident probability; recurrence does not identify workers.", size=8, color=MUTED)
    line("Preview and PDF are separate requests; both use this assembler, but data and generation time may differ between requests.", size=8, color=MUTED)
    line("Evidence appendix: up to four newest observations and eight images, annotated first. Missing or unreadable images are omitted.", size=8, color=MUTED)

    return bytes(pdf.output())
