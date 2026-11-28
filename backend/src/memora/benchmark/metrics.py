"""Métricas del benchmark (docs/07). Funciones puras: sin BD, sin red, sin azar.

Convenciones comunes a todos los modos (A, B, C):
- `retrieved` es la lista de ids de ground truth devueltos, en el orden de ranking, ya limitada
  a top-k. Un recuerdo que no está en el ground truth es irrelevante.
- `relevant` es el conjunto `relevant_memory_ids` de la consulta.
"""

from __future__ import annotations

import math
from collections.abc import Sequence


def precision_at_k(retrieved: Sequence[str], relevant: set[str], k: int) -> float:
    """precision@k = |relevantes entre los k primeros| / k.

    El denominador es siempre k, aunque se devuelvan menos de k resultados: así un modo que
    devuelve poco no obtiene precisión alta por omisión. Requiere k >= 1.
    """
    if k < 1:
        raise ValueError("k debe ser >= 1")
    hits = sum(1 for memory_id in retrieved[:k] if memory_id in relevant)
    return hits / k


def recall_at_k(retrieved: Sequence[str], relevant: set[str], k: int) -> float | None:
    """recall@k = |relevantes entre los k primeros| / |relevantes totales del ground truth|.

    Devuelve None si la consulta no tiene relevantes en el ground truth (recall indefinido).
    """
    if not relevant:
        return None
    hits = sum(1 for memory_id in retrieved[:k] if memory_id in relevant)
    return hits / len(relevant)


def irrelevant_rate(retrieved_per_query: Sequence[Sequence[str]], relevant_per_query: Sequence[set[str]]) -> float:
    """irrelevant_rate = recuerdos irrelevantes devueltos / recuerdos devueltos, sumando consultas.

    Un recuerdo es irrelevante si no está en el ground truth de su consulta. Si no se devuelve
    ninguno, la tasa es 0.0: el modo no ha mostrado nada irrelevante. Consultas sin relevantes
    (controles negativos) cuentan igual: todo lo que devuelven es irrelevante.
    """
    if len(retrieved_per_query) != len(relevant_per_query):
        raise ValueError("retrieved y relevant deben tener la misma longitud")
    total = 0
    irrelevant = 0
    for retrieved, relevant in zip(retrieved_per_query, relevant_per_query, strict=True):
        total += len(retrieved)
        irrelevant += sum(1 for memory_id in retrieved if memory_id not in relevant)
    return irrelevant / total if total else 0.0


def update_accuracy(outcomes: Sequence[bool]) -> float:
    """Porcentaje de escenarios de actualización superados.

    Un escenario se supera cuando, tras el cambio de valor, la recuperación devuelve el valor
    vigente y no el anterior, y el anterior queda en el historial. Lo calcula el runner por
    escenario; aquí solo se promedia. Sin escenarios devuelve 0.0 (el runner reporta n=0).
    """
    if not outcomes:
        return 0.0
    return sum(1 for ok in outcomes if ok) / len(outcomes)


def persistence_success(accepted_ids: Sequence[str], surviving_ids: set[str]) -> float:
    """Porcentaje de recuerdos aceptados que siguen disponibles tras cerrar y reabrir la BD.

    `surviving_ids` son los que el runner encuentra activos, con el mismo valor y consentimiento,
    en una conexión nueva. Sin recuerdos aceptados devuelve 0.0.
    """
    if not accepted_ids:
        return 0.0
    return sum(1 for memory_id in accepted_ids if memory_id in surviving_ids) / len(accepted_ids)


def latency_stats(samples_ms: Sequence[float]) -> dict[str, float]:
    """Media, mediana y p95 (nearest-rank) de las latencias en milisegundos."""
    if not samples_ms:
        return {"avg": 0.0, "median": 0.0, "p95": 0.0}
    ordered = sorted(samples_ms)
    n = len(ordered)
    median = ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2
    p95 = ordered[min(n - 1, math.ceil(0.95 * n) - 1)]
    return {"avg": sum(ordered) / n, "median": median, "p95": p95}
