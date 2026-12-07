"""Actual PDF bytes and parsed contents; not browser or full visual verification."""
from io import BytesIO

import pytest
from pypdf import PdfReader

from app.consolidated_report_pdf import render_consolidated_report_pdf
from app import image_storage
from .support import preview, download, observation_selection, incident_selection

pytestmark = pytest.mark.pdf


def test_observation_download_headers_title_and_risk_details(authenticated_test_client,
        sample_observation, sample_risk_assessment, sample_reviewed_compliance):
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    response = download(authenticated_test_client, report)
    assert response.status_code == 200 and response.content.startswith(b"%PDF-")
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-disposition"].startswith('attachment; filename="SafeSite_Consolidated_')
    reader = PdfReader(BytesIO(response.content))
    text = "\n".join(page.extract_text() for page in reader.pages)
    for expected in ("Internal Consolidated Draft", sample_observation.observation_id, "High", "60",
                     "UNCERTAIN", "COMPLIANT", "Source provenance", "r003-inspection-document"):
        assert expected in text


def test_incident_pdf_preserves_version_currency_basis_and_missing_total(authenticated_test_client,
        sample_insurance_incident, sample_insurance_assessment):
    report = preview(authenticated_test_client, incident_selection(sample_insurance_incident, sample_insurance_assessment))
    response = download(authenticated_test_client, report)
    assert response.status_code == 200
    reader = PdfReader(BytesIO(response.content))
    text = "\n".join(page.extract_text() for page in reader.pages)
    for expected in (sample_insurance_assessment["assessment_id"], "Assessment Version: 1",
                     "INR", "hypothetical", "0.00", "123.45", "Unavailable / not supplied", "Source provenance"):
        assert expected in text


def test_long_unicode_notes_produce_multiple_pages_without_missing_last_note(sample_consolidated_report):
    sample_consolidated_report.identity.work_area = "Synthetic caf\u00e9 zone"
    sample_consolidated_report.limitations.extend([f"Synthetic note {i}: " + "long-identifier-"*60 for i in range(20)])
    reader = PdfReader(BytesIO(render_consolidated_report_pdf(sample_consolidated_report)))
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert len(reader.pages) > 2
    assert "Synthetic note 19" in text
    assert "caf\u00e9" in text  # Existing environment includes a Unicode font.


def test_user_text_does_not_create_pdf_links_or_executable_actions(sample_consolidated_report):
    sample_consolidated_report.limitations.append("javascript:alert('fixture'); https://example.invalid; <script>fixture</script>")
    reader = PdfReader(BytesIO(render_consolidated_report_pdf(sample_consolidated_report)))
    assert all(not page.get("/Annots") for page in reader.pages)
    catalog = reader.trailer["/Root"]
    assert "/AA" not in catalog and "/Names" not in catalog
    action = catalog.get("/OpenAction")
    assert action is None or isinstance(action, list)  # fpdf2 internal page/zoom destination, not executable action.


def test_retained_image_bytes_and_changed_evidence_fingerprint(authenticated_test_client,
        synthetic_evidence_image, isolated_test_session, sample_observation):
    metadata = image_storage.save_observation_images(sample_observation.observation_id,
        synthetic_evidence_image, "image/png", None)
    sample_observation.raw_metadata = {"image":metadata}
    isolated_test_session.commit()
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    assert report["evidence"]["items"][0]["availability"] == "available"
    response = download(authenticated_test_client, report)
    assert response.status_code == 200 and b"/Subtype /Image" in response.content
    path, _ = image_storage.get_observation_image_path(sample_observation.observation_id, "original", metadata)
    path.write_bytes(b"Unreadable synthetic replacement")
    assert download(authenticated_test_client, report).status_code == 409
