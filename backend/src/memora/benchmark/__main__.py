"""CLI del benchmark: `python -m memora.benchmark` (lo llama `scripts/bench.ps1`)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from memora.benchmark.runner import RESULTS_DIR, run_benchmark
from memora.domain.enums import BenchmarkStrategy


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m memora.benchmark", description=__doc__)
    parser.add_argument("--top-k", type=int, default=5, help="K para P@K y R@K (1-50)")
    parser.add_argument(
        "--strategies", default="A,B,C", help="Estrategias separadas por comas (A,B,C)"
    )
    parser.add_argument(
        "--out-dir", default=str(RESULTS_DIR), help="Carpeta de salida (JSON y CSV)"
    )
    parser.add_argument("--no-write", action="store_true", help="No escribir archivos")
    args = parser.parse_args(argv)

    if not 1 <= args.top_k <= 50:
        parser.error("--top-k debe estar entre 1 y 50")
    try:
        strategies = [BenchmarkStrategy(s.strip()) for s in args.strategies.split(",") if s.strip()]
    except ValueError:
        parser.error("--strategies solo admite A, B y C")

    command = "python -m memora.benchmark " + " ".join(sys.argv[1:])
    report = run_benchmark(
        strategies=strategies,
        top_k=args.top_k,
        results_dir=None if args.no_write else Path(args.out_dir),
        command=command.strip(),
    )

    print(f"Benchmark {report['run_id']} - {report['provider']['label']} - K={report['top_k']}")
    print(f"Dataset: {report['dataset']['name']} ({report['dataset']['candidate_memories']} recuerdos, "
          f"{report['dataset']['queries']} consultas)")
    header = f"{'modo':<5}{'P@K':>8}{'R@K':>8}{'irrel.':>9}{'upd.':>8}{'persist.':>10}{'lat ms':>9}"
    print(header)
    for row in report["results"]:
        print(
            f"{row['strategy']:<5}{row['precision_at_k']:>8.3f}{row['recall_at_k']:>8.3f}"
            f"{row['irrelevant_rate']:>9.3f}{row['update_accuracy']:>8.3f}"
            f"{row['persistence']:>10.3f}{row['latency_ms_avg']:>9.3f}"
        )
    for path in report["output_files"]:
        print(f"Escrito: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
