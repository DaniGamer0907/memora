"""Busqueda lexica FTS5/BM25 y mapa de intencion consulta -> categorias (P1).

FTS5 no tiene stemmer de espanol: la consulta se normaliza (minusculas, sin tildes,
sin stopwords) y cada termino se reduce a un prefijo («estudio» y «estudia» -> `estud*`).
Nunca se pasa texto crudo a MATCH: cada termino se emite como cadena entre comillas
formada solo por [a-z0-9], asi que operadores y simbolos no pueden alterar la sintaxis.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field

from memora.domain.models import Memory
from memora.repositories import memories as memories_repo

_MAX_TERMS = 12

_STOPWORDS = frozenset(
    "a al algo algun alguna algunos and ante aqui como con cual cuales cuando de del dentro "
    "desde donde el ella ellos en entre era es esa ese eso esta estas este esto estos fue ha "
    "hay la las le les lo los me mi mis mucho muy near no nos not o or os para pero por que "
    "quien se ser si sin sobre su sus te tengo ti tu tus un una uno unos y ya yo mas "
    "organiza organizar sugiere sugerir dime quiero puedes puede ayudame".split()
)

# Prefijo de termino (ya sin tildes) -> categorias a las que apunta. Es una heuristica de
# intencion: los filtros duros siguen decidiendo que categorias puede ver cada perfil.
INTENT_CATEGORIES: dict[str, tuple[str, ...]] = {
    "viaj": ("destination", "travel_budget", "travel_dates", "travel_preferences"),
    "vuel": ("destination", "travel_dates", "travel_budget"),
    "hotel": ("destination", "travel_budget", "travel_preferences"),
    "hostal": ("destination", "travel_budget", "travel_preferences"),
    "vacacion": ("destination", "travel_dates", "travel_budget", "travel_preferences"),
    "turis": ("destination", "travel_preferences"),
    "itinerar": ("destination", "travel_dates", "travel_budget"),
    "pasaj": ("destination", "travel_dates", "travel_budget"),
    "destin": ("destination",),
    "ciudad": ("destination",),
    "mud": ("destination",),
    "vivo": ("destination",),
    "vive": ("destination",),
    "resid": ("destination",),
    "playa": ("travel_preferences", "destination"),
    "fecha": ("travel_dates",),
    "salid": ("travel_dates",),
    "cuando": ("travel_dates",),
    "accesib": ("accessibility_needs",),
    "movilidad": ("accessibility_needs", "disability"),
    "silla": ("accessibility_needs", "disability"),
    "discapac": ("disability", "accessibility_needs"),
    "presupuest": ("travel_budget", "shopping_budget"),
    "dinero": ("travel_budget", "shopping_budget"),
    "gast": ("travel_budget", "shopping_budget"),
    "precio": ("shopping_budget", "travel_budget"),
    "cost": ("travel_budget", "shopping_budget"),
    "barat": ("shopping_budget", "product_preferences"),
    "compr": ("shopping_budget", "product_preferences", "brand_preferences", "size_preferences"),
    "tienda": ("product_preferences", "brand_preferences", "shopping_budget"),
    "produc": ("product_preferences", "brand_preferences", "shopping_budget"),
    "portat": ("product_preferences", "brand_preferences", "shopping_budget"),
    "celular": ("product_preferences", "brand_preferences", "shopping_budget"),
    "marca": ("brand_preferences",),
    "talla": ("size_preferences",),
    "ropa": ("size_preferences", "product_preferences"),
    "zapato": ("size_preferences", "product_preferences"),
    "estudi": ("academic_program", "subjects", "academic_progress", "study_goals"),
    "carrer": ("academic_program",),
    "program": ("academic_program",),
    "universid": ("academic_program", "academic_progress"),
    "semestre": ("academic_progress", "academic_program"),
    "materia": ("subjects", "academic_progress"),
    "asignatur": ("subjects",),
    "curso": ("subjects", "academic_progress"),
    "nota": ("academic_progress", "subjects"),
    "calific": ("academic_progress", "subjects"),
    "examen": ("academic_progress", "subjects", "study_goals"),
    "tarea": ("subjects", "academic_progress"),
    "aprend": ("learning_preferences", "study_goals", "subjects"),
    "meta": ("study_goals",),
    "objetiv": ("study_goals",),
    "prefer": (
        "travel_preferences", "product_preferences", "brand_preferences", "learning_preferences",
    ),
    "alerg": ("allergy", "health"),
    "penicil": ("allergy", "health"),
    "medic": ("allergy", "health"),
    "salud": ("health", "allergy"),
    "enferm": ("health",),
}


def fold(text: str) -> str:
    """Minusculas y sin tildes (la ñ pasa a n, igual que en el indice FTS5)."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c)
    )


def stem(token: str) -> str:
    """Raiz aproximada para busqueda por prefijo: tolera genero, numero y conjugacion."""
    n = len(token)
    if n <= 4:
        return token
    if n == 5:
        return token[:4]
    return token[: max(4, n - 2)]


def tokenize_query(query: str) -> list[str]:
    """Terminos significativos de la consulta: [a-z0-9], sin stopwords, sin repetidos."""
    seen: dict[str, None] = {}
    for token in re.findall(r"[a-z0-9]+", fold(query)):
        if len(token) < 2 or token in _STOPWORDS:
            continue
        seen.setdefault(stem(token), None)
        if len(seen) >= _MAX_TERMS:
            break
    return list(seen)


def build_match_query(terms: list[str]) -> str:
    """Expresion MATCH segura: terminos entre comillas con prefijo, unidos con OR."""
    return " OR ".join(f'"{term}"*' for term in terms)


def intent_categories(query: str) -> dict[str, float]:
    """Categorias a las que apunta la consulta (categoria -> fuerza en (0, 1])."""
    hits: dict[str, int] = {}
    for token in re.findall(r"[a-z0-9]+", fold(query)):
        for prefix, categories in INTENT_CATEGORIES.items():
            if token.startswith(prefix):
                for category in categories:
                    hits[category] = hits.get(category, 0) + 1
    if not hits:
        return {}
    top = max(hits.values())
    return {category: 0.6 + 0.4 * count / top for category, count in hits.items()}


@dataclass(frozen=True)
class LexicalHit:
    similarity: float  # [0, 1]
    matched_terms: tuple[str, ...] = field(default_factory=tuple)


def _normalize_bm25(raw: float) -> float:
    """bm25() de SQLite es negativo (mas negativo = mejor): se satura a [0, 1)."""
    strength = max(0.0, -raw)
    return strength / (strength + 1.0)


def lexical_hits(
    conn: sqlite3.Connection, query: str, memories: list[Memory]
) -> dict[str, LexicalHit]:
    """Similitud lexical con la consulta de los recuerdos ya filtrados (solo los que casan).

    `similarity` mezcla BM25 normalizado (50 %) y cobertura de terminos (50 %): con pocos
    documentos el IDF de BM25 es casi nulo para terminos comunes y la cobertura lo compensa.
    Sin FTS5 usa solo la cobertura.
    """
    terms = tokenize_query(query)
    if not terms or not memories:
        return {}
    bm25 = memories_repo.fts_bm25(
        conn, build_match_query(terms), [memory.id for memory in memories]
    )
    hits: dict[str, LexicalHit] = {}
    for memory in memories:
        words = re.findall(r"[a-z0-9]+", fold(memory.content))
        matched = tuple(t for t in terms if any(w.startswith(t) for w in words))
        if not matched or (bm25 is not None and memory.id not in bm25):
            continue
        coverage = len(matched) / len(terms)
        norm = _normalize_bm25(bm25[memory.id]) if bm25 is not None else coverage
        hits[memory.id] = LexicalHit(0.5 * norm + 0.5 * coverage, matched)
    return hits
