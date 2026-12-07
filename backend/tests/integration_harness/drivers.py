"""Reusable scenario interfaces with explicitly mock-only offline dispatch.

The HTTP/JWT, independent SQL and Chrome/PDF protocols define future adapter
requirements. These fake drivers cannot establish real authentication/persistence.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import re
from typing import Protocol

from .authorization import Operation
from .safety import api_destination, require
from .scenarios import SCENARIOS


class AuthenticatedApi(Protocol):
    def login(self, username: str, password: str) -> object: ...
    def request(self, method: str, path: str, *, session: object, payload: dict | None,
                idempotency_key: str | None) -> object: ...


class IndependentOracle(Protocol):
    def read_source(self, *, permit: object, table: str, identifiers: tuple[str, ...]) -> object: ...
    def query_counts(self, *, permit: object) -> object: ...


class BrowserAndPdf(Protocol):
    def authenticate(self, *, permit: object, origin: str, session: object) -> object: ...
    def download_selected_pdf(self, *, permit: object, selection: object, fingerprint: str) -> bytes: ...


@dataclass(frozen=True)
class Step:
    area: str
    method: str
    path: str
    mutation: bool = False


# Actual endpoint families inspected in main.py/reporting_api.py. No remote URL
# or user-provided request path is accepted by the offline driver.
STEPS = {
    "login": Step("authentication", "POST", "/auth/login", True),
    "me": Step("authentication", "GET", "/auth/me"),
    "role": Step("authentication", "PATCH", "/auth/users/{user}/role", True),
    "image": Step("safety", "POST", "/assessments/image", True),
    "observation": Step("safety", "GET", "/observations/{observation}"),
    "evidence": Step("safety", "GET", "/observations/{observation}/image/{variant}"),
    "alerts": Step("safety", "GET", "/alerts"),
    "evaluation": Step("compliance", "GET", "/compliance/evaluations/{evaluation}"),
    "evaluate": Step("compliance", "POST", "/compliance/observations/{observation}/evaluations", True),
    "compliance_review": Step("compliance", "POST", "/compliance/evaluation-results/{result}/reviews", True),
    "compliance_analytics": Step("compliance", "GET", "/compliance/analytics"),
    "incident_create": Step("insurance", "POST", "/insurance/incidents", True),
    "incident": Step("insurance", "GET", "/insurance/incidents/{incident}"),
    "incident_update": Step("insurance", "PUT", "/insurance/incidents/{incident}/draft", True),
    "assess": Step("insurance", "POST", "/insurance/incidents/{incident}/assessments", True),
    "assessment": Step("insurance", "GET", "/insurance/assessments/{assessment}"),
    "insurance_review": Step("insurance", "POST", "/insurance/assessments/{assessment}/reviews", True),
    "insurance_analytics": Step("insurance", "GET", "/insurance/analytics"),
    "draft_revisions": Step("insurance", "GET", "/insurance/incidents/{incident}/draft-revisions"),
    "assessments": Step("insurance", "GET", "/insurance/incidents/{incident}/assessments"),
    "insurance_reviews": Step("insurance", "GET", "/insurance/assessments/{assessment}/reviews"),
    "observation_query": Step("safety", "GET", "/observation-query"),
    "report_preview": Step("reporting", "POST", "/reports/consolidated/preview"),
    "report_pdf": Step("reporting", "POST", "/reports/consolidated/download"),
}


class MockApi:
    """Scripted data responses; no HTTP/JWT implementation or secret logging."""
    def __init__(self, responses):
        self._responses = list(responses)
        self.diagnostics = []

    def exchange(self, method, url, *, payload, session, idempotency_key):
        require(bool(self._responses), "No scripted mock response; no transport fallback")
        self.diagnostics.append({"method": method, "headers_logged": False,
                                 "body_logged": False, "credential_values_logged": False})
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return deepcopy(item)

    def __repr__(self):
        return "MockApi(<no network or authentication proof>)"


class OfflineScenarioDriver:
    def __init__(self, authority, *, browser_permit, api):
        authority.require(browser_permit, Operation.BROWSER)
        require(type(api) is MockApi, "Only data-only mock service allowed offline")
        self.authority, self.permit, self._api = authority, browser_permit, api

    def step(self, scenario_id, action, *, identifiers=None, payload=None, session=None,
             write_permit=None, idempotency_key=None):
        self.authority.require(self.permit, Operation.BROWSER)
        require(scenario_id in self.permit.scenarios, "Scenario not explicitly approved")
        require(action in STEPS, "Unknown driver action")
        spec = STEPS[action]
        identifiers = identifiers or {}
        require(type(identifiers) is dict and all(type(k) is str and type(v) is str
            and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,255}", v)) for k, v in identifiers.items()), "Unsafe source identifier")
        fields = set(re.findall(r"{([a-z_]+)}", spec.path))
        require(set(identifiers) == fields, "Missing or unexpected source identifiers")
        if "variant" in identifiers:
            require(identifiers["variant"] in {"original", "annotated"}, "Unknown evidence variant")
        if spec.mutation:
            self.authority.require(write_permit, Operation.WRITE)
            require(scenario_id in write_permit.scenarios, "Synthetic write not approved for scenario")
        if idempotency_key is not None:
            require(type(idempotency_key) is str and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", idempotency_key)), "Unsafe idempotency key")
        url = api_destination(self.authority.manifest, spec.path.format(**identifiers))
        return self._api.exchange(spec.method, url, payload=payload, session=session, idempotency_key=idempotency_key)

    def coverage(self):
        return {"mode": "offline_mock", "live_scenarios_executed": 0,
            "approved_scenarios": list(self.permit.scenarios),
            "available_definition_count": len(SCENARIOS), "areas": sorted({s.area for s in STEPS.values()})}
