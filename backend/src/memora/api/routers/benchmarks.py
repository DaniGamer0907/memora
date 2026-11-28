from __future__ import annotations

from fastapi import APIRouter

from memora.benchmark import runner as benchmark_runner
from memora.domain.models import BenchmarkRunRequest, BenchmarkRunResponse, BenchmarkStrategyResult

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])

_RESULT_FIELDS = tuple(BenchmarkStrategyResult.model_fields)


@router.post(
    "/run",
    response_model=BenchmarkRunResponse,
    summary="Ejecutar benchmark reproducible",
)
def run_benchmark(body: BenchmarkRunRequest | None = None) -> BenchmarkRunResponse:
    """Ejecuta A/B/C en BD temporales (nunca la de la app) y escribe JSON/CSV en benchmarks/results.

    Síncrono: el dataset de demo tarda milisegundos. Las cifras salen del runner, no de la API.
    """
    request = body or BenchmarkRunRequest()
    report = benchmark_runner.run_benchmark(
        strategies=request.strategies,
        top_k=request.top_k,
        results_dir=benchmark_runner.RESULTS_DIR,
        command=f"POST /benchmarks/run {request.model_dump_json()}",
    )
    return BenchmarkRunResponse(
        run_id=report["run_id"],
        created_at=report["created_at"],
        dataset_name=report["dataset"]["name"],
        dataset_size=report["dataset"]["candidate_memories"],
        provider=report["provider"]["label"],
        hardware=report["hardware"],
        top_k=report["top_k"],
        results=[
            BenchmarkStrategyResult(**{field: result[field] for field in _RESULT_FIELDS})
            for result in report["results"]
        ],
        output_files=report["output_files"],
    )
