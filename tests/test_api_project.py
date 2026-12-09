"""Part 0: project identity, scope, the four profiles and the analysis chain."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from config.config import DetectorConfig
from src.api.main import app
from src.profiles import (APPLICATION_PROFILES, PROJECT_NAME, PROJECT_SUBTITLE,
                          PROJECT_TITLE, ZONE_TYPES, catalog_problems,
                          get_profile, list_profiles, project_document)
from src.profiles.identity import ANALYSIS_CHAIN, HONESTY, NON_GOALS


@pytest.fixture()
def client() -> TestClient:
    # No lifespan: this surface is read-only and needs no job sweep.
    return TestClient(app)


# ------------------------------------------------------------------ identity
def test_official_identity_is_exact():
    assert PROJECT_NAME == "NEURAL COMMAND"
    assert PROJECT_SUBTITLE == (
        "Intelligent Irregular Object Tracking and "
        "Scene-Aware Anomaly Detection")
    assert PROJECT_TITLE.startswith("NEURAL COMMAND")
    assert "Scene-Aware Anomaly Detection" in PROJECT_TITLE


def test_scope_keeps_the_domain_and_refuses_the_wrong_ones():
    document = project_document()
    assert "CCTV surveillance" in document["domain"]
    guardrails = " ".join(document["scope"]["guardrails"]).lower()
    for wrong in ("traffic-only", "object-detection demonstration",
                  "industrial monitoring", "unrelated ai product"):
        assert wrong in guardrails, wrong
    assert any("face" in goal.lower() for goal in NON_GOALS)
    assert document["honesty"]["detection_claim"].endswith(
        "is detected.")


# -------------------------------------------------------------------- chain
def test_chain_is_the_ten_step_analytical_contract():
    stages = [step["stage"] for step in ANALYSIS_CHAIN]
    assert stages == [
        "object_detection", "object_classification", "object_tracking",
        "movement_analysis", "scene_understanding", "anomaly_detection",
        "evidence_generation", "alert", "human_review", "evaluation_report",
    ]
    assert [step["step"] for step in ANALYSIS_CHAIN] == list(range(1, 11))
    for step in ANALYSIS_CHAIN:
        assert step["modules"], step["stage"]
        assert step["state"] in ("implemented", "partial", "pending")
    # A partial step must say what is missing instead of implying completion.
    for step in ANALYSIS_CHAIN:
        if step["state"] == "partial":
            assert step["detail"]


def test_chain_never_claims_guaranteed_detection():
    assert "guaranteed_detection" in HONESTY["prohibited_claims"]
    text = str(project_document()).lower()
    assert "every object" in text
    assert "never claims" in text


# ----------------------------------------------------------------- profiles
def test_exactly_the_four_application_profiles_exist():
    assert tuple(p.id for p in list_profiles()) == APPLICATION_PROFILES
    assert len(APPLICATION_PROFILES) == 4
    assert catalog_problems() == []


def test_every_profile_is_a_usable_preset():
    allowed = set(DetectorConfig().classes)
    for profile in list_profiles():
        assert profile.name and profile.description
        assert len(profile.zones) >= 5, profile.id
        assert profile.rules
        assert set(profile.allowed_classes) <= allowed, profile.id
        names = [zone.name for zone in profile.zones]
        assert len(names) == len(set(names)), profile.id
        assert any(zone.zone_type == "restricted" for zone in profile.zones), \
            profile.id
        for zone in profile.zones:
            assert zone.zone_type in ZONE_TYPES
            assert zone.dwell_seconds >= 0
            if zone.zone_type == "restricted":
                assert zone.severity in ("high", "critical")
            assert set(zone.allowed_classes) <= allowed


def test_profiles_differ_in_their_security_emphasis():
    by_id = {profile.id: profile for profile in list_profiles()}
    assert any(z.name == "vault_door" for z in by_id["banking"].zones)
    assert any(z.name == "laboratory" for z in by_id["college_campus"].zones)
    assert any(z.name == "perimeter" for z in by_id["restricted_area"].zones)
    assert any(z.name == "fire_exit" for z in by_id["general_security"].zones)
    # A restricted-area profile must not be a copy of the general one.
    assert by_id["restricted_area"].as_dict() != \
        by_id["general_security"].as_dict()


def test_unknown_profile_is_none():
    assert get_profile("banking").id == "banking"
    assert get_profile("traffic") is None


# --------------------------------------------------------------------- API
def test_project_document_is_served_on_both_mirrors(client):
    for path in ("/project", "/api/v1/project"):
        r = client.get(path)
        assert r.status_code == 200, path
        body = r.json()
        assert body["name"] == PROJECT_NAME
        assert body["domain"] == project_document()["domain"]
        assert len(body["chain"]) == 10
        assert [p["id"] for p in body["profiles"]] == list(APPLICATION_PROFILES)
        assert body["scope"]["non_goals"]


def test_profile_catalog_endpoint_lists_four_full_profiles(client):
    r = client.get("/api/v1/project/profiles")
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 4
    assert len(body["profiles"]) == 4
    for profile in body["profiles"]:
        assert profile["zone_templates"]
        assert profile["rules"]
        assert profile["allowed_classes"]


def test_single_profile_endpoint_and_unknown_id(client):
    r = client.get("/api/v1/project/profiles/banking")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == "banking"
    assert any(zone["zone_type"] == "restricted"
               for zone in body["zone_templates"])

    missing = client.get("/api/v1/project/profiles/nope")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "http_404"


def test_profile_endpoints_are_documented_once(client):
    schema = client.get("/openapi.json").json()
    for path in ("/project", "/project/profiles",
                 "/project/profiles/{profile_id}"):
        assert path in schema["paths"], path
        assert f"/api/v1{path}" not in schema["paths"]
