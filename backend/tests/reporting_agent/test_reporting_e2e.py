"""Auth + mocked image detection + persisted SQLite APIs -> actual PDF download.

This is synthetic ASGI E2E, NOT PostgreSQL/Chrome integration or trained YOLO.
"""
from io import BytesIO
from uuid import uuid4

import pytest
from pypdf import PdfReader

from app.main import app, get_hazard_detector
from app.detector import MockHazardDetector, BoundingBox
from .support import preview, download

pytestmark = pytest.mark.synthetic_e2e


def test_synthetic_image_to_compliance_insurance_and_pdf(authenticated_test_client, synthetic_evidence_image):
    observation_id = "r003-image-api-e2e"
    app.dependency_overrides[get_hazard_detector] = lambda: MockHazardDetector([
        BoundingBox(class_name="NO-Hardhat", confidence=0.81, x_min=1, y_min=2, x_max=30, y_max=40)])
    response = authenticated_test_client.post(
        "/assessments/image?observation_id=" + observation_id +
        "&people_count=1&duration_minutes=20&repeated_count=0&work_area=R003%20Synthetic%20Zone",
        content=synthetic_evidence_image, headers={"Content-Type":"image/png"})
    assert response.status_code == 200, response.text
    observation = authenticated_test_client.get("/observations/" + observation_id)
    assert observation.status_code == 200
    assert observation.json()["observation_id"] == observation_id

    saved = authenticated_test_client.post(f"/compliance/observations/{observation_id}/evaluations",
        json={"idempotency_key":"r003-e2e-compliance"})
    assert saved.status_code == 201, saved.text
    evaluation = saved.json()
    helmet = next(row for row in evaluation["results"] if row["rule_id"] == "C001")
    review = authenticated_test_client.post(f"/compliance/evaluation-results/{helmet['evaluation_result_id']}/reviews",
        json={"decision":"approved", "note":"Synthetic documented finding confirmation",
              "evidence_reference":"r003-e2e-finding-document", "idempotency_key":"r003-e2e-review"})
    assert review.status_code == 201, review.text

    incident = authenticated_test_client.post("/insurance/incidents", json={
        "incident_id":"r003-e2e-incident", "observation_id":observation_id,
        "severity_evidence":[{"source_reference":"synthetic incident intake", "reported_severity":"minor"}],
        "financials":{"currency":"INR", "basis":"hypothetical", "source_reference":"synthetic expenses",
            "medical_cost":"0.00", "property_damage_cost":"12.34"}, "idempotency_key":"r003-e2e-incident-create"})
    assert incident.status_code == 201, incident.text
    saved_assessment = authenticated_test_client.post("/insurance/incidents/r003-e2e-incident/assessments",
        json={"expected_draft_revision":1, "idempotency_key":"r003-e2e-assessment"})
    assert saved_assessment.status_code == 201, saved_assessment.text
    assessment = saved_assessment.json()

    report = preview(authenticated_test_client, {"kind":"incident", "incident_id":"r003-e2e-incident",
        "insurance_assessment_id":assessment["assessment_id"]})
    assert report["identity"]["observation_id"] == observation_id
    assert report["compliance"]["evaluation_id"] == evaluation["evaluation_id"]
    assert report["compliance"]["checks"][0]["effective_outcome"] == "NON_COMPLIANT"
    pdf_response = download(authenticated_test_client, report)
    assert pdf_response.status_code == 200 and pdf_response.content.startswith(b"%PDF-")
    text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf_response.content)).pages)
    for expected in (observation_id, "r003-e2e-incident", assessment["assessment_id"], "NON_COMPLIANT", "INR", "12.34"):
        assert expected in text
    # Reopen by the exact saved assessment after another API request; no preview regeneration of Insurance.
    reopened = authenticated_test_client.get("/insurance/assessments/" + assessment["assessment_id"])
    assert reopened.status_code == 200
    assert reopened.json()["report_snapshot"] == assessment["report_snapshot"]
