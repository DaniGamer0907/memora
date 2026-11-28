"""Extractor LLM (P3) con proveedor simulado por httpx.MockTransport: sin red real.

Cubre: JSON válido, categorías desconocidas, JSON inválido, timeout y fallback determinista,
y que un candidato sensible propuesto por el LLM sigue exigiendo consentimiento en la política.
"""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from memora.config import Settings
from memora.db.connection import get_conn
from memora.domain.enums import PolicyDecision
from memora.extraction.base import Extractor
from memora.extraction.deterministic import DeterministicExtractor
from memora.extraction.llm import LLMExtractor, build_messages, parse_candidates
from memora.ingestion import service as ingestion
from memora.ingestion.extractors import get_extractor
from memora.providers.gateway import ModelGateway

TEXT = "Me mudé a Medellín"

VALID = {
    "candidates": [
        {
            "canonical_key": "user.current_city",
            "category": "destination",
            "content": "El usuario vive en Medellín.",
            "subject": "usuario",
            "predicate": "vive_en",
            "value": "Medellín",
            "importance": 0.7,
            "confidence": 0.9,
            "sensitivity": "normal",
        },
        {
            "canonical_key": "user.hidden",
            "category": "categoria_inventada",
            "content": "No debe pasar.",
            "importance": 0.5,
            "confidence": 0.5,
        },
        {"canonical_key": "user.bad_scores", "category": "destination", "content": "x", "importance": 9},
    ]
}


def _llm_returning(content: str, seen: list[dict] | None = None) -> LLMExtractor:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    settings = Settings(_env_file=None, memora_database_path="x.sqlite3", memora_provider="ollama")
    provider = ModelGateway(settings, transport=httpx.MockTransport(handler)).get_provider("ollama")
    return LLMExtractor(provider, fallback=DeterministicExtractor())


def test_json_valido_descarta_categorias_desconocidas_e_invalidos() -> None:
    cands = parse_candidates(json.dumps(VALID))
    assert [c.canonical_key for c in cands] == ["user.current_city"]
    assert cands[0].category == "destination" and cands[0].value == "Medellín"


def test_salida_con_think_y_vallas_se_acepta() -> None:
    raw = "<think>razono…</think>\n```json\n" + json.dumps(VALID) + "\n```"
    assert len(parse_candidates(raw)) == 1


def test_llm_valido_usa_su_nombre_y_no_es_test() -> None:
    seen: list[dict] = []
    extractor = _llm_returning(json.dumps(VALID), seen)
    cands = extractor.extract(TEXT)
    assert extractor.name == "ollama" and extractor.is_test is False
    assert isinstance(extractor, Extractor)
    assert [c.canonical_key for c in cands] == ["user.current_city"]
    body = seen[0]
    assert body["think"] is False and body["format"] == "json" and body["stream"] is False
    assert body["messages"] == build_messages(TEXT)


@pytest.mark.parametrize(
    "raw",
    [
        "no es json en absoluto",
        '{"candidates": "no es lista"}',
        '{"candidates": [{"category": "destination"}]}',  # todos inválidos
        "[1, 2, 3]",
    ],
)
def test_json_invalido_cae_al_determinista(raw: str) -> None:
    extractor = _llm_returning(raw)
    cands = extractor.extract(TEXT)
    expected = DeterministicExtractor().extract(TEXT)
    assert [c.canonical_key for c in cands] == [c.canonical_key for c in expected]
    assert extractor.name == "deterministic-fallback" and extractor.is_test is True


def test_timeout_cae_al_determinista() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("tarda demasiado", request=request)

    settings = Settings(_env_file=None, memora_database_path="x.sqlite3", memora_provider="ollama")
    provider = ModelGateway(settings, transport=httpx.MockTransport(handler)).get_provider("ollama")
    extractor = LLMExtractor(provider, fallback=DeterministicExtractor())
    cands = extractor.extract(TEXT)
    assert cands and cands[0].canonical_key == "user.current_city"
    assert extractor.name == "deterministic-fallback" and extractor.is_test is True


def test_texto_vacio_no_llama_al_proveedor() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no debía llamarse")

    settings = Settings(_env_file=None, memora_database_path="x.sqlite3", memora_provider="ollama")
    provider = ModelGateway(settings, transport=httpx.MockTransport(handler)).get_provider("ollama")
    assert LLMExtractor(provider, fallback=DeterministicExtractor()).extract("  ") == []


def test_get_extractor_segun_proveedor(db_path) -> None:
    det = get_extractor(Settings(_env_file=None, memora_database_path=str(db_path)))
    assert isinstance(det, DeterministicExtractor) and det.is_test is True
    llm = get_extractor(
        Settings(_env_file=None, memora_database_path=str(db_path), memora_provider="ollama")
    )
    assert isinstance(llm, LLMExtractor) and llm.name == "ollama" and llm.is_test is False


def test_sensible_propuesto_por_llm_exige_consentimiento(client: TestClient, settings: Settings) -> None:
    allergy = {
        "candidates": [
            {
                "canonical_key": "user.allergy.penicillin",
                "category": "allergy",
                "content": "El usuario reportó una alergia: penicilina.",
                "value": "penicilina",
                "importance": 1.0,
                "confidence": 0.95,
                # El LLM intenta rebajar la sensibilidad: la política debe ignorarlo.
                "sensitivity": "normal",
            }
        ]
    }
    extractor = _llm_returning(json.dumps(allergy))
    conn = get_conn(settings.database_path)
    try:
        response = ingestion.ingest(
            conn,
            profile_id="health_context_demo",  # permite allergy, pero con consentimiento
            text="Soy alérgico a la penicilina",
            source="user_message",
            require_approval=False,
            extractor=extractor,
        )
        conn.commit()
    finally:
        conn.close()
    assert extractor.name == "ollama"
    (cand,) = response.candidates
    assert cand.category == "allergy"
    assert cand.policy_decision == PolicyDecision.REQUIRE_CONSENT
    assert response.stored_ids == []
