"""Motor de politicas por perfil (docs/05)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from memora.domain.enums import ConsentStatus, MemoryScope, PolicyDecision, Sensitivity
from memora.domain.models import ProfilePolicy
from memora.policy.engine import can_activate, evaluate_candidate

PROFILES_PATH = Path(__file__).resolve().parents[2] / "examples" / "agent_profiles.json"
POLICIES = {p["id"]: ProfilePolicy(**p["policy"]) for p in json.loads(PROFILES_PATH.read_text("utf-8"))}
NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)

A, D, C = PolicyDecision.ALLOW, PolicyDecision.DENY, PolicyDecision.REQUIRE_CONSENT


@pytest.mark.parametrize(
    ("profile", "category", "expected"),
    [
        ("travel_agent", "destination", A),
        ("travel_agent", "travel_budget", A),
        ("travel_agent", "academic_program", D),
        ("travel_agent", "allergy", D),
        ("travel_agent", "shopping_budget", D),
        ("shopping_agent", "shopping_budget", A),
        ("shopping_agent", "destination", D),
        ("shopping_agent", "academic_program", D),
        ("shopping_agent", "allergy", D),
        ("tutor_agent", "academic_program", A),
        ("tutor_agent", "travel_budget", D),
        ("tutor_agent", "destination", D),
        ("tutor_agent", "allergy", D),
        ("health_context_demo", "allergy", C),
        ("health_context_demo", "destination", D),
        ("health_context_demo", "shopping_budget", D),
    ],
)
def test_tabla_perfiles_demo(profile, category, expected):
    out = evaluate_candidate(POLICIES[profile], category=category, now=NOW)
    assert out.decision == expected
    if expected == C:
        assert out.consent_status == ConsentStatus.PENDING
        assert out.sensitivity == Sensitivity.HEALTH_SENSITIVE
    else:
        assert out.consent_status == ConsentStatus.NOT_REQUIRED


def test_deny_gana_sobre_allow():
    policy = ProfilePolicy(allow_categories=["x"], deny_categories=["x"])
    out = evaluate_candidate(policy, category="x")
    assert out.decision == D
    assert "excluida" in out.reason


def test_default_deny_categoria_desconocida():
    out = evaluate_candidate(ProfilePolicy(), category="lo_que_sea")
    assert out.decision == D
    assert "defecto" in out.reason


def test_sensibilidad_no_normal_nunca_es_allow():
    policy = ProfilePolicy(allow_categories=["destination"])
    out = evaluate_candidate(policy, category="destination", sensitivity=Sensitivity.SENSITIVE)
    assert out.decision == C
    assert out.consent_status == ConsentStatus.PENDING
    denied = evaluate_candidate(ProfilePolicy(), category="destination", sensitivity=Sensitivity.SENSITIVE)
    assert denied.decision == D


def test_razon_no_incluye_contenido():
    out = evaluate_candidate(POLICIES["travel_agent"], category="allergy", now=NOW)
    assert "penicilina" not in out.reason


def test_ttl_con_now_fijo():
    out = evaluate_candidate(POLICIES["travel_agent"], category="travel_budget", now=NOW)
    assert out.expires_at == "2026-04-01T12:00:00.000Z"  # +90 dias


def test_ttl_null_o_ausente_sin_expiracion():
    assert evaluate_candidate(POLICIES["travel_agent"], category="travel_preferences", now=NOW).expires_at is None
    assert evaluate_candidate(POLICIES["travel_agent"], category="accessibility_needs", now=NOW).expires_at is None


def test_scope_shared_solo_si_la_politica_lo_permite():
    cerrada = POLICIES["travel_agent"]
    out = evaluate_candidate(cerrada, category="destination", requested_scope=MemoryScope.SHARED)
    assert out.scope == MemoryScope.PROFILE
    abierta = cerrada.model_copy(update={"allow_shared_scope": True})
    out = evaluate_candidate(abierta, category="destination", requested_scope=MemoryScope.SHARED)
    assert out.scope == MemoryScope.SHARED


def test_sensible_nunca_se_comparte():
    policy = POLICIES["health_context_demo"].model_copy(update={"allow_shared_scope": True})
    out = evaluate_candidate(policy, category="allergy", requested_scope=MemoryScope.SHARED)
    assert out.scope == MemoryScope.PROFILE


def test_require_approval():
    out = evaluate_candidate(POLICIES["travel_agent"], category="destination", require_approval=True)
    assert out.decision == PolicyDecision.REQUIRE_APPROVAL
    assert out.consent_status == ConsentStatus.NOT_REQUIRED
    # No convierte un denegado en aprobable.
    assert evaluate_candidate(POLICIES["travel_agent"], category="allergy", require_approval=True).decision == D


def test_can_activate_sensible_sin_consentimiento_sigue_pendiente():
    out = can_activate(POLICIES["health_context_demo"], category="allergy", grant_consent=False)
    assert out.decision == C
    assert out.consent_status == ConsentStatus.PENDING


def test_can_activate_sensible_con_consentimiento():
    out = can_activate(POLICIES["health_context_demo"], category="allergy", grant_consent=True)
    assert out.decision == A
    assert out.consent_status == ConsentStatus.GRANTED


def test_can_activate_no_normal_normal_y_denegado():
    travel = POLICIES["travel_agent"]
    ok = can_activate(travel, category="destination", now=NOW)
    assert ok.decision == A and ok.consent_status == ConsentStatus.NOT_REQUIRED
    assert ok.expires_at == "2026-06-30T12:00:00.000Z"  # +180 dias
    # El consentimiento no salta el default deny.
    assert can_activate(travel, category="allergy", grant_consent=True).decision == D
