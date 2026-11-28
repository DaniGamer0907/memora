import { useState, type FormEvent } from 'react'
import { useRunBenchmark } from '../api/hooks.ts'
import type { BenchmarkRunResponse, BenchmarkStrategy, BenchmarkStrategyResult } from '../api/models.ts'
import ApiErrorNotice from '../components/ApiErrorNotice.tsx'
import PageHeader from '../components/PageHeader.tsx'
import { formatDate } from '../lib/memory.ts'
import { fieldClass, labelClass, primaryButton } from '../lib/ui.ts'

// Modos de docs/07_DEMO_AND_BENCHMARK.md. La descripción real de cada ejecución
// la devuelve el backend en `results[].description`.
const STRATEGIES: { id: BenchmarkStrategy; label: string }[] = [
  { id: 'A', label: 'A · Memoria genérica (sin políticas)' },
  { id: 'B', label: 'B · Por perfil (sin grafo)' },
  { id: 'C', label: 'C · MEMORA completa (perfil + grafo)' },
]

type Metric = {
  key: keyof BenchmarkStrategyResult
  label: string
  kind: 'ratio' | 'ms' | 'count'
  /** true si un valor más bajo es mejor. */
  lowerIsBetter?: boolean
}

const METRICS: Metric[] = [
  { key: 'precision_at_k', label: 'Precision@K', kind: 'ratio' },
  { key: 'recall_at_k', label: 'Recall@K', kind: 'ratio' },
  { key: 'irrelevant_rate', label: 'Irrelevant rate', kind: 'ratio', lowerIsBetter: true },
  { key: 'update_accuracy', label: 'Update accuracy', kind: 'ratio' },
  { key: 'persistence', label: 'Persistence', kind: 'ratio' },
  { key: 'latency_ms_avg', label: 'Latencia media', kind: 'ms', lowerIsBetter: true },
  { key: 'queries', label: 'Consultas', kind: 'count' },
]

function formatMetric(value: number, kind: Metric['kind']) {
  if (kind === 'ratio') return `${(value * 100).toFixed(1)} %`
  if (kind === 'ms') return `${value.toFixed(1)} ms`
  return String(value)
}

function ResultsTable({ run }: { run: BenchmarkRunResponse }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-border bg-surface">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-border text-xs text-muted">
          <tr>
            <th scope="col" className="px-4 py-2.5 font-normal">Métrica</th>
            {run.results.map((result) => (
              <th key={result.strategy} scope="col" className="px-4 py-2.5 font-normal">
                <span className="text-text">Modo {result.strategy}</span>
                <span className="block max-w-56 text-xs">{result.description}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {METRICS.map((metric) => {
            const values = run.results.map((result) => Number(result[metric.key]))
            const best = metric.kind === 'count' ? null : metric.lowerIsBetter ? Math.min(...values) : Math.max(...values)
            return (
              <tr key={metric.key} className="border-b border-border last:border-0">
                <th scope="row" className="px-4 py-2.5 font-normal text-muted">
                  {metric.label}
                  {metric.lowerIsBetter && <span className="block text-xs">menor es mejor</span>}
                </th>
                {values.map((value, index) => {
                  const isBest = best !== null && run.results.length > 1 && value === best
                  return (
                    <td key={run.results[index].strategy} className="px-4 py-2.5">
                      <span className={`tabular-nums ${isBest ? 'font-semibold text-ok' : ''}`}>
                        {formatMetric(value, metric.kind)}
                      </span>
                      {metric.kind === 'ratio' && (
                        <span className="mt-1 block h-1.5 w-28 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
                          <span
                            className={`block h-full rounded-full ${metric.lowerIsBetter ? 'bg-warn' : 'bg-accent'}`}
                            style={{ width: `${Math.min(1, Math.max(0, value)) * 100}%` }}
                          />
                        </span>
                      )}
                    </td>
                  )
                })}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function RunMetadata({ run }: { run: BenchmarkRunResponse }) {
  const hardware = Object.entries(run.hardware ?? {})
  return (
    <dl className="grid gap-x-6 gap-y-2 rounded-xl border border-border bg-surface p-4 text-sm sm:grid-cols-2 xl:grid-cols-3">
      <div><dt className="text-xs text-muted">Ejecución</dt><dd className="font-mono text-xs">{run.run_id}</dd></div>
      <div><dt className="text-xs text-muted">Fecha</dt><dd>{formatDate(run.created_at)}</dd></div>
      <div><dt className="text-xs text-muted">Dataset</dt><dd>{run.dataset_name} · {run.dataset_size} elementos</dd></div>
      <div><dt className="text-xs text-muted">Proveedor</dt><dd className="font-mono text-xs">{run.provider}</dd></div>
      <div><dt className="text-xs text-muted">Top-k</dt><dd>{run.top_k}</dd></div>
      {hardware.length > 0 && (
        <div className="sm:col-span-2 xl:col-span-3">
          <dt className="text-xs text-muted">Hardware</dt>
          <dd className="font-mono text-xs">
            {hardware.map(([key, value]) => `${key}: ${typeof value === 'string' ? value : JSON.stringify(value)}`).join(' · ')}
          </dd>
        </div>
      )}
      {(run.output_files?.length ?? 0) > 0 && (
        <div className="sm:col-span-2 xl:col-span-3">
          <dt className="text-xs text-muted">Archivos generados</dt>
          <dd className="font-mono text-xs">{run.output_files?.join(', ')}</dd>
        </div>
      )}
    </dl>
  )
}

export default function Benchmarks() {
  const [selected, setSelected] = useState<BenchmarkStrategy[]>(['A', 'B', 'C'])
  const [topK, setTopK] = useState('5')
  const run = useRunBenchmark()

  const toggle = (id: BenchmarkStrategy) =>
    setSelected((current) =>
      current.includes(id) ? current.filter((s) => s !== id) : [...current, id].sort(),
    )

  const parsedTopK = Number(topK)
  const validTopK = Number.isInteger(parsedTopK) && parsedTopK >= 1 && parsedTopK <= 50

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (selected.length === 0 || !validTopK) return
    run.mutate({ strategies: selected, top_k: parsedTopK })
  }

  return (
    <section className="flex flex-col gap-5">
      <PageHeader
        title="Benchmarks"
        description="Compara memoria genérica, por perfil y perfil + grafo con el mismo dataset y las mismas consultas. Las métricas las calcula el backend; aquí no se escribe ningún número a mano."
      />

      <form onSubmit={handleSubmit} className="flex flex-wrap items-end gap-6 rounded-xl border border-border bg-surface p-5">
        <fieldset className="flex flex-col gap-2">
          <legend className={`${labelClass} mb-2`}>Modos a comparar</legend>
          {STRATEGIES.map((strategy) => (
            <label key={strategy.id} className="flex cursor-pointer items-center gap-2.5 text-sm">
              <input
                type="checkbox"
                checked={selected.includes(strategy.id)}
                onChange={() => toggle(strategy.id)}
                className="size-4 accent-[var(--color-accent)]"
              />
              {strategy.label}
            </label>
          ))}
        </fieldset>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="bench-topk" className={labelClass}>Top-k (1–50)</label>
          <input
            id="bench-topk"
            type="number"
            min={1}
            max={50}
            value={topK}
            onChange={(e) => setTopK(e.target.value)}
            className={`${fieldClass} w-28`}
          />
        </div>
        <button type="submit" disabled={run.isPending || selected.length === 0 || !validTopK} className={primaryButton}>
          {run.isPending ? 'Ejecutando… (puede tardar)' : 'Ejecutar benchmark'}
        </button>
      </form>

      <ApiErrorNotice error={run.error} action="ejecutar el benchmark" />

      {!run.data && !run.error && (
        <p className="rounded-xl border border-dashed border-border px-6 py-10 text-center text-sm text-muted">
          Todavía no hay resultados en esta sesión. Ejecuta el benchmark para verlos.
        </p>
      )}

      {run.data && (
        <>
          <RunMetadata run={run.data} />
          <ResultsTable run={run.data} />
        </>
      )}
    </section>
  )
}
