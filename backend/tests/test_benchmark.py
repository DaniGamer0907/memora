"""Benchmark A/B/C (P3): métricas con casos calculados a mano, runner sobre el dataset real y endpoint.

Ningún test fija un resultado del benchmark (p. ej. «C supera a B»): solo comprueba la estructura,
los rangos y que el runner mide de verdad (aristas creadas por el uso, valores en [0, 1]).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from memora.benchmark import metrics
from memora.benchmark import runner as benchmark_runner
from memora.config import REPO_ROOT
from memora.domain.enums import BenchmarkStrategy

RATIO_KEYS = (
    "precision_at_k",
    "recall_at_k",
    "irrelevant_rate",
    "update_accuracy",
    "persistence",
)


# --------------------------------------------------------------------- métricas (casos a mano)


def test_precision_at_k_divides_by_k_even_with_fewer_results() -> None:
    # 2 relevantes entre 3 devueltos, K=5: 2/5, no 2/3 (el denominador es siempre K).
    assert metrics.precision_at_k(["a", "b", "c"], {"a", "c"}, 5) == pytest.approx(0.4)
    # Solo se miran los K primeros: con K=2 quedan a y b -> 1/2.
    assert metrics.precision_at_k(["a", "b", "c"], {"a", "c"}, 2) == pytest.approx(0.5)
    assert metrics.precision_at_k([], {"a"}, 3) == 0.0


def test_precision_at_k_rejects_k_below_one() -> None:
    with pytest.raises(ValueError):
        metrics.precision_at_k(["a"], {"a"}, 0)


def test_recall_at_k_uses_ground_truth_size_and_is_undefined_without_it() -> None:
    # De 2 relevantes ({a, c}) se recupera 1 (a) -> 1/2.
    assert metrics.recall_at_k(["a", "b"], {"a", "c"}, 5) == pytest.approx(0.5)
    assert metrics.recall_at_k(["a", "c"], {"a", "c"}, 5) == pytest.approx(1.0)
    assert metrics.recall_at_k(["a"], set(), 5) is None


def test_irrelevant_rate_counts_over_all_retrieved_items() -> None:
    # Consulta 1: a(ok), b(no). Consulta 2: x(no). Consulta 3 (control negativo): nada devuelto.
    # Irrelevantes 2 de 3 devueltos.
    rate = metrics.irrelevant_rate([["a", "b"], ["x"], []], [{"a"}, set(), {"q"}])
    assert rate == pytest.approx(2 / 3)
    assert metrics.irrelevant_rate([[]], [set()]) == 0.0


def test_irrelevant_rate_rejects_mismatched_lengths() -> None:
    with pytest.raises(ValueError):
        metrics.irrelevant_rate([["a"]], [])


def test_update_accuracy_is_share_of_passed_scenarios() -> None:
    assert metrics.update_accuracy([True, False, True, True]) == pytest.approx(0.75)
    assert metrics.update_accuracy([]) == 0.0


def test_persistence_success_is_share_of_accepted_still_present() -> None:
    accepted = ["a", "b", "c", "d"]
    assert metrics.persistence_success(accepted, {"a", "b", "c"}) == pytest.approx(0.75)
    # Un id que sobrevive sin estar aceptado no suma.
    assert metrics.persistence_success(["a"], {"a", "zzz"}) == 1.0
    assert metrics.persistence_success([], {"a"}) == 0.0


def test_latency_stats_median_and_nearest_rank_p95() -> None:
    stats = metrics.latency_stats([1.0, 2.0, 3.0, 4.0])
    assert stats == {"avg": 2.5, "median": 2.5, "p95": 4.0}
    odd = metrics.latency_stats([5.0, 1.0, 3.0, 2.0, 4.0])
    assert odd["median"] == 3.0
    assert odd["p95"] == 5.0
    assert metrics.latency_stats([]) == {"avg": 0.0, "median": 0.0, "p95": 0.0}


# --------------------------------------------------------------------- runner sobre el dataset real


@pytest.fixture(scope="module")
def report() -> dict:
    # Sin escribir archivos: el JSON/CSV se prueba aparte con un directorio temporal.
    return benchmark_runner.run_benchmark(results_dir=None, command="pytest tests/test_benchmark.py")


def test_report_structure_and_provenance(report: dict) -> None:
    assert report["provider"] == {
        "label": "deterministic (test)",
        "extractor": "deterministic",
        "is_test_extractor": True,
        "llm": None,
    }
    assert report["dataset"]["name"] == "memora_demo_synthetic_v1"
    assert report["dataset"]["candidate_memories"] == 4
    assert report["dataset"]["queries"] == 4
    assert len(report["dataset"]["sha256"]) == 64
    assert report["command"] == "pytest tests/test_benchmark.py"
    assert report["created_at"].endswith("Z")
    assert report["hardware"]["python"]
    assert report["top_k"] == 5
    assert report["output_files"] == []


def test_all_three_strategies_are_reported_with_metrics_in_range(report: dict) -> None:
    by_strategy = {row["strategy"]: row for row in report["results"]}
    assert set(by_strategy) == {"A", "B", "C"}
    for row in report["results"]:
        for key in RATIO_KEYS:
            assert 0.0 <= row[key] <= 1.0, (row["strategy"], key)
        assert row["latency_ms_avg"] >= 0.0
        assert row["latency_ms_p95"] >= row["latency_ms_median"] >= 0.0
        assert row["queries"] == 4
        assert row["queries_with_ground_truth"] == 3
        assert row["latency_samples"] == 4 * benchmark_runner.LATENCY_REPEATS
        assert row["description"]


def test_per_query_detail_matches_dataset_ground_truth(report: dict) -> None:
    dataset = json.loads((REPO_ROOT / "examples" / "demo_dataset.json").read_text(encoding="utf-8"))
    expected = {q["id"]: set(q["relevant_memory_ids"]) for q in dataset["queries"]}
    for row in report["results"]:
        for query in row["per_query"]:
            assert set(query["relevant"]) == expected[query["id"]]
            assert len(query["retrieved"]) <= report["top_k"]


def test_profile_store_has_real_graph_edges_from_normal_usage(report: dict) -> None:
    # related_to nace al ingerir el mensaje (travel: ciudad + presupuesto); co_used_with, del uso.
    graph = report["graph"]["profiles_store"]
    assert graph.get("related_to", 0) >= 1
    assert graph.get("co_used_with", 0) >= 1


def test_updates_are_checked_for_every_strategy(report: dict) -> None:
    for row in report["results"]:
        assert row["update_scenarios"] == 2
        assert len(row["per_update"]) == 2
        for update in row["per_update"]:
            assert set(update) >= {"current_returned", "previous_returned", "previous_in_history", "ok"}


def test_runner_does_not_touch_app_database(report: dict) -> None:
    app_db = REPO_ROOT / "data" / "memora.sqlite3"
    before = app_db.stat() if app_db.exists() else None
    benchmark_runner.run_benchmark(results_dir=None)
    after = app_db.stat() if app_db.exists() else None
    assert (before is None) == (after is None)
    if before is not None:
        assert (before.st_size, before.st_mtime) == (after.st_size, after.st_mtime)


def test_rerun_gives_same_retrieval_metrics(report: dict) -> None:
    # Mismo dataset, mismo código: P@K, R@K, irrelevant y actualizaciones no cambian entre ejecuciones.
    again = benchmark_runner.run_benchmark(results_dir=None)
    for first, second in zip(report["results"], again["results"], strict=True):
        for key in ("precision_at_k", "recall_at_k", "irrelevant_rate", "update_accuracy", "persistence"):
            assert first[key] == second[key], (first["strategy"], key)


def test_outputs_json_and_csv_into_given_directory(tmp_path: Path) -> None:
    report = benchmark_runner.run_benchmark(
        strategies=[BenchmarkStrategy.A, BenchmarkStrategy.C],
        results_dir=tmp_path,
        command="test",
    )
    json_path, csv_path = (Path(p) for p in report["output_files"])
    assert json_path.parent == tmp_path and csv_path.parent == tmp_path
    saved = json.loads(json_path.read_text(encoding="utf-8"))
    assert saved["run_id"] == report["run_id"]
    assert [row["strategy"] for row in saved["results"]] == ["A", "C"]
    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["strategy"] for row in rows] == ["A", "C"]
    assert all(0.0 <= float(row["precision_at_k"]) <= 1.0 for row in rows)


# --------------------------------------------------------------------- endpoint


def test_post_benchmarks_run_returns_contract(client: TestClient, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(benchmark_runner, "RESULTS_DIR", tmp_path)
    response = client.post("/benchmarks/run", json={"strategies": ["A", "B", "C"], "top_k": 3})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["top_k"] == 3
    assert body["provider"] == "deterministic (test)"
    assert body["dataset_size"] == 4
    assert [r["strategy"] for r in body["results"]] == ["A", "B", "C"]
    assert len(body["output_files"]) == 2
    assert all(Path(p).parent == tmp_path for p in body["output_files"])


def test_post_benchmarks_run_accepts_empty_body(client: TestClient, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(benchmark_runner, "RESULTS_DIR", tmp_path)
    response = client.post("/benchmarks/run")
    assert response.status_code == 200
    assert response.json()["top_k"] == 5


def test_post_benchmarks_run_validates_input(client: TestClient) -> None:
    assert client.post("/benchmarks/run", json={"top_k": 0}).status_code == 422
    assert client.post("/benchmarks/run", json={"strategies": []}).status_code == 422
