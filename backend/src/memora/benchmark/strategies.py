"""Estrategias A/B/C del benchmark (docs/07). Solo mapean a `RetrieveOptions`; la lógica es la del motor.

- A: memoria genérica. Una sola memoria compartida (perfil `generic_shared` con política
  permisiva, en su propia BD) y recuperación sin filtros de perfil ni relevancia por perfil.
- B: por perfil. Las 4 políticas reales del seed, sin grafo.
- C: por perfil + grafo (activación de vecinos). Misma BD que B.

Las tres usan `record_effects=False`: medir no modifica la memoria (no sube access_count ni
refuerza el grafo).
"""

from __future__ import annotations

from dataclasses import dataclass

from memora.domain.enums import BenchmarkStrategy
from memora.retrieval.service import RetrieveOptions


@dataclass(frozen=True)
class StrategySpec:
    strategy: BenchmarkStrategy
    description: str
    options: RetrieveOptions
    shared_store: bool  # True: A usa la BD genérica; False: la BD con los perfiles del seed


STRATEGY_SPECS: dict[BenchmarkStrategy, StrategySpec] = {
    BenchmarkStrategy.A: StrategySpec(
        strategy=BenchmarkStrategy.A,
        description="Memoria genérica compartida, sin filtros de perfil ni grafo",
        options=RetrieveOptions.strategy_a(),
        shared_store=True,
    ),
    BenchmarkStrategy.B: StrategySpec(
        strategy=BenchmarkStrategy.B,
        description="Por perfil (políticas y aislamiento), sin grafo",
        options=RetrieveOptions.strategy_b(),
        shared_store=False,
    ),
    BenchmarkStrategy.C: StrategySpec(
        strategy=BenchmarkStrategy.C,
        description="MEMORA completa: perfil + grafo (activación de vecinos)",
        options=RetrieveOptions.strategy_c(),
        shared_store=False,
    ),
}
