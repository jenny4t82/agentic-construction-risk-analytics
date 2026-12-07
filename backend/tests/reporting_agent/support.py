"""Request helpers only: no fixtures, database setup or expected report fabrication."""


def observation_selection(observation, evaluation=None):
    return {"kind":"observation", "observation_id":observation.observation_id,
        "compliance_evaluation_id":str(evaluation.evaluation_id) if evaluation else None}


def incident_selection(incident, assessment=None):
    return {"kind":"incident", "incident_id":incident["incident_id"],
        "insurance_assessment_id":assessment["assessment_id"] if assessment else None}


def preview(client, selection):
    response = client.post("/reports/consolidated/preview", json=selection)
    assert response.status_code == 200, response.text
    return response.json()


def download(client, report):
    return client.post("/reports/consolidated/download", json={
        "selection":report["selection"], "expected_source_fingerprint":report["source_fingerprint"]})
