"""Runner del benchmark A/B/C (docs/07). Único productor de las cifras de `benchmarks/results/`.

Procedimiento (todo por el camino normal del producto; nada de aristas ni pesos escritos a mano):

1. BD temporal propia (directorio temporal, nunca `data/` ni la BD de la app). Dos BD:
   - `profiles.sqlite3`: los 4 perfiles reales del seed. Se ingiere `ingest_message` en cada
     perfil con `POST /memories/ingest` (misma función, extractor determinista). La alergia queda
     pendiente de consentimiento y se aprueba con `grant_consent=True` (paso de consentimiento
     simulado: el dataset la marca como sensible y solo para el perfil autorizado).
   - `generic.sqlite3`: estrategia A. Un único perfil `generic_shared` que admite las categorías
     de los 4 perfiles, sin aislamiento: el mismo mensaje se ingiere una vez y todo queda en una
     memoria compartida.
2. Calentamiento del grafo (solo `profiles.sqlite3`): `WARMUP_QUERIES` se ejecutan
   `WARMUP_ROUNDS` veces con la recuperación normal de la API (con efectos). Así nacen
   `co_used_with` entre recuerdos que salen juntos. Las consultas de calentamiento NO son del
   dataset: no contienen ground truth. Sin este paso C no tendría aristas de co-uso que usar.
   Los `related_to` nacen solos al ingerir el mensaje (mismo mensaje, mismo perfil).
3. Evaluación (efectos desactivados, `RetrieveOptions` de `strategies.py`): cada consulta del
   dataset se ejecuta en A (BD genérica, perfil `generic_shared`), B y C (BD de perfiles, perfil de
   la consulta). Los ids devueltos se traducen a los ids del dataset por `canonical_key`.
4. Actualizaciones: cada escenario se ingiere como mensaje normal (valor nuevo sustituye al activo
   con historial). Después se comprueba, por estrategia, que la recuperación con el texto del
   escenario devuelve el valor vigente, no devuelve el anterior, y que el anterior queda en el
   historial de la versión.
5. Persistencia: se cierran las conexiones y, en un proceso Python nuevo, se abren las BD y se
   comprueba que cada recuerdo activo conserva id, valor y consentimiento.
6. Latencia: `LATENCY_REPEATS` pasadas de evaluación completa (in-process, sin HTTP).

Las cifras las calcula este módulo a partir de la ejecución real. No hay valores fijados a mano.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

from memora.benchmark import metrics
from memora.benchmark.strategies import STRATEGY_SPECS, StrategySpec
from memora.config import REPO_ROOT
from memora.db.connection import get_conn, init_db
from memora.domain.enums import BenchmarkStrategy, MemoryStatus
from memora.domain.ids import new_id, utcnow_iso
from memora.domain.models import ProfilePolicy
from memora.extraction.deterministic import DeterministicExtractor
from memora.ingestion import service as ingestion
from memora.repositories import memories as memories_repo
from memora.repositories import profiles as profiles_repo
from memora.repositories import versions as versions_repo
from memora.retrieval import service as retrieval
from memora.seed import seed_profiles

DATASET_PATH = REPO_ROOT / "examples" / "demo_dataset.json"
PROFILES_SEED_PATH = REPO_ROOT / "examples" / "agent_profiles.json"
RESULTS_DIR = REPO_ROOT / "benchmarks" / "results"

GENERIC_PROFILE_ID = "generic_shared"
WARMUP_ROUNDS = 3
LATENCY_REPEATS = 5
PROVIDER_LABEL = "deterministic (test)"

# Consultas de uso previo para el grafo. Escritas para el benchmark, NO salen del dataset.
WARMUP_QUERIES: dict[str, list[str]] = {
    "travel_agent": ["Quiero planear un viaje a Medellín", "Cuánto presupuesto tengo para un viaje"],
    "tutor_agent": ["Quiero organizar mi aprendizaje de la carrera"],
    "shopping_agent": ["Busco un producto con mi presupuesto de compras"],
    "health_context_demo": ["¿Qué datos de salud tengo registrados?"],
}

LIMITATIONS = [
    "Dataset sintético de un único mensaje: 4 recuerdos candidatos, 4 consultas (3 con ground "
    "truth) y 2 escenarios de actualización. Con tan pocos casos cada diferencia de una consulta "
    "mueve la métrica varios puntos; no son estimaciones estadísticamente sólidas.",
    "Q2 no tiene relevantes en el ground truth: no entra en Precision@K ni Recall@K (indefinidos); "
    "sí en Irrelevant Memory Rate, como control negativo.",
    "Extractor determinista por reglas (proveedor de test). No mide la extracción con LLM ni "
    "comportamiento de un modelo real.",
    "El grafo se calienta con WARMUP_QUERIES (uso previo escrito para el benchmark, no del "
    "dataset). Si cambian esas consultas, cambian las aristas co_used_with y las cifras de C.",
    "Update accuracy usa como consulta el propio texto del mensaje de actualización: el dataset "
    "no define otra consulta para estos escenarios.",
    "Latencia in-process en un único equipo, sin concurrencia ni red; no incluye el coste de HTTP.",
    "Persistencia: reapertura de la BD en un proceso Python nuevo; no se reinicia el servidor "
    "completo ni se mide la recuperación tras un reinicio de la app de escritorio.",
    "No se miden tokens enviados al LLM (no hay LLM en esta ejecución).",
]

_PERSISTENCE_CHILD = """
import json, sys
from memora.db.connection import get_conn, init_db
from memora.repositories import memories as memories_repo
path, payload_file = sys.argv[1], sys.argv[2]
with open(payload_file, encoding="utf-8") as handle:
    expected = json.load(handle)
init_db(path)
conn = get_conn(path)
surviving = []
for memory_id, want in expected.items():
    memory = memories_repo.get_memory(conn, memory_id)
    if (
        memory is not None
        and memory.status.value == "active"
        and memory.value == want["value"]
        and memory.consent_status.value == want["consent"]
    ):
        surviving.append(memory_id)
conn.close()
print(json.dumps(surviving))
"""


# --------------------------------------------------------------------- carga y hardware


def load_dataset(path: Path = DATASET_PATH) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes()
    return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()


def _cpu_name() -> str:
    try:
        import winreg  # solo Windows

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        ) as key:
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    except (ImportError, OSError):
        return platform.processor() or "desconocida"


def _ram_gb() -> float | None:
    try:
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
        return round(status.ullTotalPhys / 1024**3, 1)
    except (AttributeError, OSError):
        return None


def hardware_info() -> dict[str, Any]:
    return {
        "cpu": _cpu_name(),
        "cpu_logical_cores": os.cpu_count(),
        "ram_gb": _ram_gb(),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "machine": platform.machine(),
        "python": platform.python_version(),
    }


# --------------------------------------------------------------------- construcción de las BD


def _ingest(conn, profile_id: str, text: str, source: str = "benchmark") -> ingestion.IngestResponse:
    response = ingestion.ingest(
        conn,
        profile_id=profile_id,
        text=text,
        source=source,
        require_approval=False,
        extractor=DeterministicExtractor(),
    )
    conn.commit()
    return response


def _approve_pending(conn, response: ingestion.IngestResponse) -> None:
    """Paso de consentimiento simulado: aprueba lo que la política dejó pendiente."""
    for memory_id in response.requires_confirmation:
        ingestion.approve(conn, memory_id, grant_consent=True)
    conn.commit()


def _seed_entries() -> list[dict[str, Any]]:
    return json.loads(PROFILES_SEED_PATH.read_text(encoding="utf-8"))


def _build_profile_store(db_path: Path, dataset: dict[str, Any]) -> None:
    init_db(db_path)
    seed_profiles(db_path, PROFILES_SEED_PATH)
    conn = get_conn(db_path)
    try:
        for entry in _seed_entries():
            _approve_pending(conn, _ingest(conn, entry["id"], dataset["ingest_message"]))
        _warm_up(conn)
    finally:
        conn.close()


def _generic_policy() -> ProfilePolicy:
    """Memoria genérica: admite todas las categorías que cualquier perfil del seed admite.

    Sin denegaciones, sin retención por categoría y sin perfiles. Es lo que guardaría una memoria
    compartida única. La sensibilidad y el consentimiento siguen el mismo flujo de aprobación.
    """
    categories = sorted({c for entry in _seed_entries() for c in entry["policy"]["allow_categories"]})
    return ProfilePolicy(allow_categories=categories, require_confirmation_for_sensitive=False)


def _build_generic_store(db_path: Path, dataset: dict[str, Any]) -> None:
    init_db(db_path)
    conn = get_conn(db_path)
    try:
        profiles_repo.create_profile(
            conn,
            profile_id=GENERIC_PROFILE_ID,
            name="Memoria genérica (benchmark A)",
            description="Una sola memoria compartida sin políticas por perfil. Solo benchmark.",
            policy=_generic_policy(),
        )
        conn.commit()
        _approve_pending(conn, _ingest(conn, GENERIC_PROFILE_ID, dataset["ingest_message"]))
    finally:
        conn.close()


def _warm_up(conn) -> None:
    """Uso previo por la ruta normal de la API (efectos activados, grafo C)."""
    for _ in range(WARMUP_ROUNDS):
        for profile_id, queries in WARMUP_QUERIES.items():
            for query in queries:
                retrieval.retrieve(
                    conn,
                    profile_id=profile_id,
                    query=query,
                    options=retrieval.RetrieveOptions(use_graph=True),
                )
                conn.commit()


def _apply_updates(conn, dataset: dict[str, Any], *, shared: bool) -> None:
    for scenario in dataset["update_scenarios"]:
        profile_id = GENERIC_PROFILE_ID if shared else scenario["profile_id"]
        _ingest(conn, profile_id, scenario["input"])


def _graph_counts(conn) -> dict[str, int]:
    rows = conn.execute(
        "SELECT relation_type, COUNT(*) AS n FROM memory_relations GROUP BY relation_type"
    ).fetchall()
    return {row["relation_type"]: row["n"] for row in rows}


# --------------------------------------------------------------------- evaluación


def _dataset_ids(dataset: dict[str, Any]) -> dict[str, str]:
    return {item["canonical_key"]: item["id"] for item in dataset["candidate_memories"]}


def _to_dataset_id(memory, by_key: dict[str, str]) -> str:
    if memory.canonical_key in by_key:
        return by_key[memory.canonical_key]
    return f"other:{memory.canonical_key or memory.id}"


def _evaluate(conn, spec: StrategySpec, dataset: dict[str, Any], k: int) -> tuple[list[dict], list[float]]:
    """Una pasada por consultas (métricas) + repeticiones solo para latencia."""
    by_key = _dataset_ids(dataset)
    per_query: list[dict[str, Any]] = []
    latencies: list[float] = []
    for query in dataset["queries"]:
        profile_id = GENERIC_PROFILE_ID if spec.shared_store else query["profile_id"]
        started = perf_counter()
        response = retrieval.retrieve(
            conn, profile_id=profile_id, query=query["query"], top_k=k, options=spec.options
        )
        elapsed = (perf_counter() - started) * 1000
        latencies.append(elapsed)
        retrieved = [_to_dataset_id(item.memory, by_key) for item in response.memories]
        relevant = set(query["relevant_memory_ids"])
        forbidden = set(query["forbidden_memory_ids"])
        per_query.append(
            {
                "id": query["id"],
                "profile_id": profile_id,
                "retrieved": retrieved,
                "relevant": sorted(relevant),
                "precision_at_k": metrics.precision_at_k(retrieved, relevant, k),
                "recall_at_k": metrics.recall_at_k(retrieved, relevant, k),
                "irrelevant_retrieved": sum(1 for r in retrieved if r not in relevant),
                "forbidden_retrieved": sorted({r for r in retrieved if r in forbidden}),
                "blocked_count": response.blocked_count,
                "latency_ms": round(elapsed, 3),
            }
        )
    for _ in range(LATENCY_REPEATS - 1):
        for query in dataset["queries"]:
            profile_id = GENERIC_PROFILE_ID if spec.shared_store else query["profile_id"]
            started = perf_counter()
            retrieval.retrieve(
                conn, profile_id=profile_id, query=query["query"], top_k=k, options=spec.options
            )
            latencies.append((perf_counter() - started) * 1000)
    return per_query, latencies


def _check_updates(conn, spec: StrategySpec, dataset: dict[str, Any], k: int) -> list[dict[str, Any]]:
    outcomes: list[dict[str, Any]] = []
    for scenario in dataset["update_scenarios"]:
        profile_id = GENERIC_PROFILE_ID if spec.shared_store else scenario["profile_id"]
        response = retrieval.retrieve(
            conn, profile_id=profile_id, query=scenario["input"], top_k=k, options=spec.options
        )
        key = scenario["canonical_key"]
        expected = str(scenario["expected_current_value"])
        previous = scenario["expected_previous_value_in_history"]
        current = [m for m in (i.memory for i in response.memories) if m.canonical_key == key]
        current_ok = any(str(m.value) == expected for m in current)
        previous_returned = previous is not None and any(
            str(m.value) == str(previous) for m in current
        )
        history_ok = True
        if previous is not None:
            vigente = next((m for m in current if str(m.value) == expected), None)
            history_ok = vigente is not None and any(
                str(v.previous_value) == str(previous)
                for v in versions_repo.list_versions(conn, vigente.id)
            )
        outcomes.append(
            {
                "profile_id": profile_id,
                "canonical_key": key,
                "expected_current_value": expected,
                "expected_previous_value": previous,
                "current_returned": current_ok,
                "previous_returned": previous_returned,
                "previous_in_history": history_ok,
                "ok": current_ok and not previous_returned and history_ok,
            }
        )
    return outcomes


def _snapshot(conn) -> dict[str, dict[str, Any]]:
    items, total = memories_repo.list_memories(conn, status=MemoryStatus.ACTIVE, limit=1000)
    if total > len(items):  # una foto incompleta falsearía la persistencia
        raise RuntimeError("snapshot incompleto: amplía el límite de recuerdos activos")
    return {
        m.id: {"value": m.value, "consent": m.consent_status.value, "canonical_key": m.canonical_key}
        for m in items
    }


def _persistence_survivors(db_path: Path, expected: dict[str, dict[str, Any]], workdir: Path) -> set[str]:
    """Reabre la BD en un proceso Python nuevo y devuelve los ids que siguen activos e íntegros."""
    if not expected:
        return set()
    payload = workdir / f"expected_{db_path.stem}.json"
    payload.write_text(json.dumps(expected, ensure_ascii=False), encoding="utf-8")
    completed = subprocess.run(
        [sys.executable, "-c", _PERSISTENCE_CHILD, str(db_path), str(payload)],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return set(json.loads(completed.stdout.strip().splitlines()[-1]))


# --------------------------------------------------------------------- orquestación


def _strategy_result(
    spec: StrategySpec,
    per_query: list[dict[str, Any]],
    latencies: list[float],
    updates: list[dict[str, Any]],
    persistence: dict[str, Any],
) -> dict[str, Any]:
    with_gt = [q for q in per_query if q["relevant"]]
    precision = sum(q["precision_at_k"] for q in with_gt) / len(with_gt) if with_gt else 0.0
    recalls = [q["recall_at_k"] for q in with_gt if q["recall_at_k"] is not None]
    recall = sum(recalls) / len(recalls) if recalls else 0.0
    lat = metrics.latency_stats(latencies)
    return {
        "strategy": spec.strategy.value,
        "description": spec.description,
        "precision_at_k": precision,
        "recall_at_k": recall,
        "irrelevant_rate": metrics.irrelevant_rate(
            [q["retrieved"] for q in per_query], [set(q["relevant"]) for q in per_query]
        ),
        "update_accuracy": metrics.update_accuracy([u["ok"] for u in updates]),
        "persistence": metrics.persistence_success(
            persistence["accepted_ids"], persistence["surviving_ids"]
        ),
        "latency_ms_avg": lat["avg"],
        "latency_ms_median": lat["median"],
        "latency_ms_p95": lat["p95"],
        "latency_samples": len(latencies),
        "queries": len(per_query),
        "queries_with_ground_truth": len(with_gt),
        "update_scenarios": len(updates),
        "update_scenarios_ok": sum(1 for u in updates if u["ok"]),
        "persistence_accepted": len(persistence["accepted_ids"]),
        "persistence_surviving": len(persistence["surviving_ids"]),
        "per_query": per_query,
        "per_update": updates,
    }


def run_benchmark(
    *,
    strategies: Iterable[BenchmarkStrategy] = (BenchmarkStrategy.A, BenchmarkStrategy.B, BenchmarkStrategy.C),
    top_k: int = 5,
    dataset_path: Path = DATASET_PATH,
    results_dir: Path | None = None,
    command: str = "",
) -> dict[str, Any]:
    """Ejecuta el benchmark en BD temporales. Si `results_dir` existe, escribe JSON y CSV.

    Nunca abre la BD de la aplicación: todo vive en un directorio temporal que se borra al final.
    """
    wanted = [BenchmarkStrategy(s) for s in strategies]
    specs = [STRATEGY_SPECS[s] for s in sorted(set(wanted), key=lambda s: s.value)]
    dataset, digest = load_dataset(dataset_path)
    created_at = utcnow_iso()

    with tempfile.TemporaryDirectory(prefix="memora_bench_") as tmp:
        workdir = Path(tmp)
        profiles_db = workdir / "profiles.sqlite3"
        generic_db = workdir / "generic.sqlite3"
        _build_profile_store(profiles_db, dataset)
        _build_generic_store(generic_db, dataset)

        profile_conn = get_conn(profiles_db)
        generic_conn = get_conn(generic_db)
        stores = {False: profile_conn, True: generic_conn}
        try:
            graph = {"profiles_store": _graph_counts(profile_conn)}
            evaluation = {s.strategy: _evaluate(stores[s.shared_store], s, dataset, top_k) for s in specs}

            _apply_updates(profile_conn, dataset, shared=False)
            _apply_updates(generic_conn, dataset, shared=True)
            updates = {s.strategy: _check_updates(stores[s.shared_store], s, dataset, top_k) for s in specs}
            snapshots = {False: _snapshot(profile_conn), True: _snapshot(generic_conn)}
            graph["profiles_store_after_updates"] = _graph_counts(profile_conn)
        finally:
            profile_conn.close()
            generic_conn.close()

        survivors = {
            shared: _persistence_survivors(path, snapshots[shared], workdir)
            for shared, path in ((False, profiles_db), (True, generic_db))
        }
        results = []
        for spec in specs:
            per_query, latencies = evaluation[spec.strategy]
            snapshot = snapshots[spec.shared_store]
            persistence = {
                "accepted_ids": sorted(snapshot),
                "surviving_ids": survivors[spec.shared_store],
            }
            results.append(
                _strategy_result(spec, per_query, latencies, updates[spec.strategy], persistence)
            )

    report: dict[str, Any] = {
        "run_id": new_id("bench"),
        "created_at": created_at,
        "command": command or " ".join(sys.argv),
        "dataset": {
            "name": dataset["dataset_name"],
            "file": str(dataset_path.relative_to(REPO_ROOT)).replace("\\", "/"),
            "sha256": digest,
            "candidate_memories": len(dataset["candidate_memories"]),
            "queries": len(dataset["queries"]),
            "queries_with_ground_truth": sum(1 for q in dataset["queries"] if q["relevant_memory_ids"]),
            "update_scenarios": len(dataset["update_scenarios"]),
            "ingest_message": dataset["ingest_message"],
        },
        "provider": {
            "label": PROVIDER_LABEL,
            "extractor": DeterministicExtractor.name,
            "is_test_extractor": True,
            "llm": None,
        },
        "hardware": hardware_info(),
        "top_k": top_k,
        "method": {
            "precision_at_k_denominator": "k",
            "precision_recall_scope": "consultas con ground truth no vacío",
            "warmup_rounds": WARMUP_ROUNDS,
            "warmup_queries": WARMUP_QUERIES,
            "latency_repeats": LATENCY_REPEATS,
            "effects": "record_effects=False en A, B y C",
        },
        "graph": graph,
        "results": results,
        "limitations": LIMITATIONS,
        "output_files": [],
    }
    if results_dir is not None:
        report["output_files"] = write_outputs(report, results_dir)
    return report


# --------------------------------------------------------------------- salida


_CSV_FIELDS = [
    "strategy", "description", "precision_at_k", "recall_at_k", "irrelevant_rate",
    "update_accuracy", "persistence", "latency_ms_avg", "latency_ms_median", "latency_ms_p95",
    "queries", "queries_with_ground_truth", "update_scenarios_ok", "update_scenarios",
    "persistence_surviving", "persistence_accepted",
]  # fmt: skip


def write_outputs(report: dict[str, Any], results_dir: Path) -> list[str]:
    results_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    stem = f"bench_{stamp}_{report['run_id'][-8:]}"
    json_path = results_dir / f"{stem}.json"
    csv_path = results_dir / f"{stem}.csv"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=_CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in report["results"]:
            writer.writerow(row)
    return [str(json_path), str(csv_path)]
