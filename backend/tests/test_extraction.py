"""Extractor determinista: demo, hechos sueltos, formatos de presupuesto, versionado y límites."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from memora.domain.enums import Sensitivity
from memora.extraction.base import ExtractedCandidate, Extractor
from memora.extraction.deterministic import DeterministicExtractor

DEMO_MESSAGE = (
    "Me mudé a Medellín, mi presupuesto de viaje es 2.000.000 COP, "
    "estudio Ingeniería de Sistemas y tengo alergia a la penicilina."
)
PROFILES = Path(__file__).resolve().parents[2] / "examples" / "agent_profiles.json"


@pytest.fixture
def ex() -> DeterministicExtractor:
    return DeterministicExtractor()


def by_key(cands: list[ExtractedCandidate]) -> dict[str, ExtractedCandidate]:
    return {c.canonical_key: c for c in cands}  # type: ignore[misc]


def test_protocolo_y_etiqueta_de_test(ex: DeterministicExtractor) -> None:
    assert isinstance(ex, Extractor)
    assert ex.name == "deterministic"
    assert ex.is_test is True


def test_mensaje_de_la_demo_completo(ex: DeterministicExtractor) -> None:
    cands = ex.extract(DEMO_MESSAGE)
    assert [c.canonical_key for c in cands] == [
        "user.current_city",
        "user.travel_budget",
        "user.academic_program",
        "user.allergy.penicillin",
    ]
    k = {c.category: c for c in cands}
    assert k["destination"].value == "Medellín"
    assert k["travel_budget"].value == "2000000 COP"
    assert k["academic_program"].value == "Ingeniería de Sistemas"
    assert k["allergy"].value == "penicilina"
    assert k["allergy"].sensitivity == Sensitivity.HEALTH_SENSITIVE
    assert all(c.sensitivity == Sensitivity.NORMAL for c in cands if c.category != "allergy")
    assert all(c.content != DEMO_MESSAGE and len(c.content) < 80 for c in cands)


def test_hechos_por_separado(ex: DeterministicExtractor) -> None:
    (city,) = ex.extract("Me mudé a Medellín.")
    assert (city.category, city.value, city.canonical_key) == (
        "destination", "Medellín", "user.current_city"
    )
    (prog,) = ex.extract("Estudio Ingeniería de Sistemas")
    assert (prog.category, prog.value) == ("academic_program", "Ingeniería de Sistemas")
    (alg,) = ex.extract("Tengo alergia a la penicilina.")
    assert alg.category == "allergy" and alg.sensitivity == Sensitivity.HEALTH_SENSITIVE
    (dest,) = ex.extract("Quiero viajar a Cartagena")
    assert dest.canonical_key == "user.destination_city" and dest.value == "Cartagena"


@pytest.mark.parametrize(
    "texto",
    [
        "Mi presupuesto de viaje es 2.000.000 COP",
        "Mi presupuesto de viaje es 2 millones",
        "Mi presupuesto de viaje es 2 millones de pesos",
        "Mi presupuesto de viaje es $2.000.000",
        "mi presupuesto para el viaje es de 2000000",
        "Mi presupuesto de viaje es de unos 2 millones COP.",
    ],
)
def test_formatos_de_presupuesto(ex: DeterministicExtractor, texto: str) -> None:
    (c,) = ex.extract(texto)
    assert c.canonical_key == "user.travel_budget"
    assert c.category == "travel_budget"
    assert c.value == "2000000 COP"


def test_presupuesto_otras_monedas_y_decimales(ex: DeterministicExtractor) -> None:
    assert ex.extract("Mi presupuesto de viaje es 1,5 millones")[0].value == "1500000 COP"
    assert ex.extract("Mi presupuesto de viaje es 3.000 USD")[0].value == "3000 USD"
    assert ex.extract("Mi presupuesto de viaje es 800 euros")[0].value == "800 EUR"


def test_actualizacion_misma_clave_valor_distinto(ex: DeterministicExtractor) -> None:
    antes = by_key(ex.extract(DEMO_MESSAGE))["user.travel_budget"]
    (despues,) = ex.extract("Ahora mi presupuesto de viaje es 3.000.000 COP")
    assert despues.canonical_key == antes.canonical_key == "user.travel_budget"
    assert (antes.value, despues.value) == ("2000000 COP", "3000000 COP")
    (demo_upd,) = ex.extract("Mi presupuesto de viaje ahora es 1.500.000 COP.")
    assert demo_upd.value == "1500000 COP"


def test_semestre_del_escenario_de_actualizacion(ex: DeterministicExtractor) -> None:
    (c,) = ex.extract("Ahora estoy cursando sexto semestre.")
    assert (c.canonical_key, c.category, c.value) == (
        "user.current_semester", "academic_progress", "6"
    )
    assert ex.extract("Estoy en el 4º semestre")[0].value == "4"


def test_presupuesto_de_compras_y_preferencias(ex: DeterministicExtractor) -> None:
    (b,) = ex.extract("Mi presupuesto de compras es 1 millón")
    assert (b.canonical_key, b.category, b.value) == (
        "user.shopping_budget", "shopping_budget", "1000000 COP"
    )
    assert ex.extract("Uso talla M")[0].category == "size_preferences"
    assert ex.extract("Prefiero la marca Samsung")[0].category == "brand_preferences"
    assert ex.extract("Aprendo mejor con ejemplos prácticos")[0].category == "learning_preferences"
    assert ex.extract("Voy a viajar a Cartagena el 15 de diciembre")[1].category == "travel_dates"
    assert ex.extract("Prefiero la playa")[0].category == "travel_preferences"
    mats = ex.extract("Estoy viendo las materias Cálculo y Física")
    assert {c.value for c in mats} == {"Cálculo", "Física"}


def test_presupuesto_sin_calificar_no_se_inventa(ex: DeterministicExtractor) -> None:
    assert ex.extract("Mi presupuesto es 2.000.000 COP") == []


@pytest.mark.parametrize(
    "texto",
    ["", "   ", "Hola, ¿qué tal?", "Organiza un viaje con mi presupuesto disponible.",
     "¿Qué carrera estudio?", "Estudio para el examen de mañana", "Tengo mucha hambre"],
)
def test_sin_hechos_devuelve_lista_vacia(ex: DeterministicExtractor, texto: str) -> None:
    assert ex.extract(texto) == []


def test_determinismo(ex: DeterministicExtractor) -> None:
    a = [c.model_dump() for c in ex.extract(DEMO_MESSAGE)]
    b = [c.model_dump() for c in DeterministicExtractor().extract(DEMO_MESSAGE)]
    assert a == b


def test_categorias_existen_en_los_perfiles(ex: DeterministicExtractor) -> None:
    perfiles = json.loads(PROFILES.read_text(encoding="utf-8"))
    conocidas: set[str] = set()
    for p in perfiles:
        conocidas |= set(p["policy"]["allow_categories"])
        conocidas |= set(p["policy"]["sensitive_categories_require_consent"])
    textos = [
        DEMO_MESSAGE,
        "Mi presupuesto de compras es 1 millón. Uso talla M. Prefiero la marca Nike.",
        "Prefiero portátiles livianos y prefiero la playa. Uso silla de ruedas.",
        "Voy a viajar a Cartagena el 15 de diciembre. Tengo asma.",
        "Estoy cursando sexto semestre y estoy viendo las materias Cálculo y Física.",
        "Aprendo mejor con ejemplos. Quiero aprobar cálculo.",
    ]
    emitidas = {c.category for t in textos for c in ex.extract(t)}
    assert len(emitidas) >= 12
    assert emitidas <= conocidas, emitidas - conocidas
