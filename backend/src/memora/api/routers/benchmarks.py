from __future__ import annotations

from fastapi import APIRouter

from memora.api.deps import NOT_IMPLEMENTED, not_implemented
from memora.domain.models import BenchmarkRunRequest, BenchmarkRunResponse

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])


@router.post(
    "/run",
    response_model=BenchmarkRunResponse,
    responses=NOT_IMPLEMENTED,
    summary="Ejecutar benchmark reproducible",
)
def run_benchmark(body: BenchmarkRunRequest | None = None) -> BenchmarkRunResponse:
    not_implemented("Sprint 5")
