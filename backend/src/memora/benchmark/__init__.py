"""Benchmark reproducible A/B/C de MEMORA (P3, docs/07).

Uso: `python -m memora.benchmark` (o `scripts\bench.ps1`). Las cifras salen solo del runner.
"""

from memora.benchmark.runner import run_benchmark

__all__ = ["run_benchmark"]
