import { useState } from 'react'
import { useHealth, useProviders, useTestProvider } from '../api/hooks.ts'
import type { ProviderInfo, ProviderTestResponse } from '../api/models.ts'
import ApiErrorNotice from '../components/ApiErrorNotice.tsx'
import PageHeader from '../components/PageHeader.tsx'
import { chipClass, secondaryButton } from '../lib/ui.ts'

const KIND_LABEL = { test: 'Pruebas (determinista)', local: 'Local', remote: 'Remoto' } as const
const KIND_TONE = {
  test: 'border-warn/40 text-warn',
  local: 'border-ok/40 text-ok',
  remote: 'border-accent/40 text-accent',
} as const

function Field({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <div className="flex justify-between gap-4 border-b border-border py-1.5 last:border-0">
      <dt className="text-muted">{label}</dt>
      <dd className="truncate text-right font-mono text-xs">{value || '—'}</dd>
    </div>
  )
}

function TestResult({ result }: { result: ProviderTestResponse }) {
  return (
    <div
      className={`mt-3 rounded-lg border px-3 py-2.5 text-xs ${
        result.ok ? 'border-ok/40 bg-ok/10' : 'border-danger/40 bg-danger/10'
      }`}
    >
      <p className="font-medium">
        {result.ok ? 'Conexión correcta' : 'Fallo de conexión'}
        {result.latency_ms !== null && result.latency_ms !== undefined && (
          <span className="font-normal text-muted"> · {Math.round(result.latency_ms)} ms</span>
        )}
      </p>
      <p className="mt-0.5 text-muted">{result.detail}</p>
      {(result.available_models?.length ?? 0) > 0 && (
        <p className="mt-1.5">
          <span className="text-muted">Modelos disponibles: </span>
          <span className="font-mono">{result.available_models?.join(', ')}</span>
        </p>
      )}
    </div>
  )
}

function ProviderCard({ provider }: { provider: ProviderInfo }) {
  const test = useTestProvider()
  const [lastTest, setLastTest] = useState<ProviderTestResponse | null>(null)

  return (
    <li className="rounded-xl border border-border bg-surface p-5 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-semibold">{provider.name}</h2>
        <span className={`${chipClass} ${KIND_TONE[provider.kind]}`}>{KIND_LABEL[provider.kind]}</span>
        {provider.active && <span className={`${chipClass} border-accent bg-accent-soft`}>Activo</span>}
        {!provider.configured && <span className={`${chipClass} border-border text-muted`}>Sin configurar</span>}
      </div>

      {provider.kind === 'remote' && (
        <p className="mt-2 text-xs text-warn">
          Proveedor remoto: el contenido que se le envíe saldrá de este equipo.
        </p>
      )}

      <dl className="mt-3">
        <Field label="Endpoint" value={provider.base_url} />
        <Field label="Modelo (extracción / respuesta)" value={provider.chat_model} />
        <Field label="Modelo de embeddings" value={provider.embedding_model} />
        {provider.kind === 'remote' && (
          <Field label="API key" value={provider.has_api_key ? 'configurada (oculta)' : 'no configurada'} />
        )}
      </dl>

      <button
        type="button"
        onClick={() => test.mutate(provider.name, { onSuccess: setLastTest })}
        disabled={test.isPending || !provider.configured}
        className={`${secondaryButton} mt-3`}
      >
        {test.isPending ? 'Probando…' : 'Probar conexión'}
      </button>
      {test.error && (
        <div className="mt-3">
          <ApiErrorNotice error={test.error} action="probar el proveedor" />
        </div>
      )}
      {lastTest && !test.error && <TestResult result={lastTest} />}
    </li>
  )
}

export default function Models() {
  const health = useHealth()
  const providers = useProviders()
  const configured = health.data?.provider

  return (
    <section className="flex flex-col gap-5">
      <PageHeader
        title="Models"
        description="Proveedores de modelos del motor: determinista de pruebas, Ollama local o API compatible con OpenAI."
      />

      <div className="rounded-xl border border-border bg-surface p-5 text-sm">
        <h2 className="font-semibold">Configuración activa del backend</h2>
        <p className="mt-1 text-xs text-muted">
          Se lee de <span className="font-mono">/health</span>. Se cambia en el archivo{' '}
          <span className="font-mono">.env</span> del backend (<span className="font-mono">MEMORA_PROVIDER</span>,{' '}
          <span className="font-mono">OLLAMA_*</span>, <span className="font-mono">OPENAI_COMPATIBLE_*</span>) y
          requiere reiniciarlo. Las API keys nunca llegan al frontend.
        </p>
        {configured ? (
          <dl className="mt-3 max-w-xl">
            <Field label="Proveedor" value={configured.configured} />
            <Field label="Modo de pruebas" value={configured.is_test_provider ? 'sí (sin LLM)' : 'no'} />
            <Field label="Endpoint" value={configured.base_url} />
            <Field label="Modelo de chat" value={configured.chat_model} />
            <Field label="Modelo de embeddings" value={configured.embedding_model} />
            <Field label="API key" value={configured.has_api_key ? 'configurada (oculta)' : 'no'} />
          </dl>
        ) : (
          <p className="mt-3 text-xs text-muted">
            {health.isPending ? 'Consultando el backend…' : 'Backend sin respuesta: no se puede leer la configuración.'}
          </p>
        )}
      </div>

      <div>
        <h2 className="mb-3 font-semibold">Proveedores disponibles</h2>
        {providers.isPending && <p className="text-sm text-muted">Cargando proveedores…</p>}
        <ApiErrorNotice
          error={providers.error}
          action="listar los proveedores"
          onRetry={() => void providers.refetch()}
        />
        {providers.data && (
          <ul className="grid gap-4 xl:grid-cols-2">
            {providers.data.providers.map((provider) => (
              <ProviderCard key={provider.name} provider={provider} />
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}
