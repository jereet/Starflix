import type React from 'react'
import { useEffect, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ClipboardList,
  Clock,
  Sparkles,
} from 'lucide-react'
import {
  DEFAULT_AUDIT_PAGE_SIZE,
  fetchAuditEntries,
  fetchAuditSummary,
} from '../api/audit'
import {
  AUDIT_ANOMALY_LABELS,
  AUDIT_ANOMALY_META,
  AUDIT_ENTRY_STATUS_LABELS,
  AUDIT_STATUS_LABELS,
  AUDIT_STATUS_ORDER,
  createEmptyAuditCounts,
} from '../constants/audit'
import type { AuditAnomalyType, AuditEntry, AuditStatusCounts } from '../types/audit'
import { Chip } from '../components/ui/Chip'
import { EmptyState } from '../components/ui/EmptyState'
import { ErrorState } from '../components/ui/ErrorState'
import { Pagination } from '../components/ui/Pagination'

/** Intervalo de refresco mientras `curationStatus` sea `pending` o `running`. */
export const AUDIT_POLL_INTERVAL_MS = 2_000

function isCurationInProgress(status: string | undefined): boolean {
  return status === 'running' || status === 'pending'
}

const VALID_ANOMALY_TYPES = new Set<string>(AUDIT_ANOMALY_META.map((item) => item.type))

function parsePageParam(raw: string | null): number {
  if (!raw) return 1
  const parsed = Number.parseInt(raw, 10)
  return Number.isFinite(parsed) && parsed >= 1 ? parsed : 1
}

function parseTypeParam(raw: string | null): AuditAnomalyType | '' {
  if (!raw) return ''
  const trimmed = raw.trim()
  return VALID_ANOMALY_TYPES.has(trimmed) ? (trimmed as AuditAnomalyType) : ''
}

function formatAuditValue(value: unknown): string {
  if (value === null || value === undefined) return 'null'
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

function formatConfidence(confidence: number | null): string | null {
  if (confidence === null || !Number.isFinite(confidence)) return null
  const percentage = confidence <= 1 ? Math.round(confidence * 100) : Math.round(confidence)
  return `${percentage}%`
}

function formatAuditTimestamp(iso: string): string {
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) return iso
  return new Intl.DateTimeFormat('es-AR', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(parsed)
}

/**
 * Desglose "N corregidas · M eliminadas" de un tipo. Solo se muestra cuando el tipo mezcla
 * acciones (por ejemplo, fechas corregidas y reseñas eliminadas por fecha inválida).
 */
function formatStatusBreakdown(statuses: AuditStatusCounts | undefined): string | null {
  if (!statuses) return null
  const parts = AUDIT_STATUS_ORDER.filter((status) => (statuses[status] ?? 0) > 0).map(
    (status) => `${statuses[status]} ${AUDIT_STATUS_LABELS[status]}`,
  )
  return parts.length > 1 ? parts.join(' · ') : null
}

const LlmDetailBlock: React.FC<{ entry: AuditEntry }> = ({ entry }) => {
  if (!entry.llm) return null
  const confidenceLabel = formatConfidence(entry.llm.confidence)

  return (
    <div className="mt-2.5 p-3 rounded-lg bg-starflix-bg border border-starflix-accent/40 space-y-1.5">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="inline-flex items-center gap-1 font-semibold text-starflix-accent">
          <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
          <span>Inferencia LLM</span>
        </span>
        <span className="font-mono text-starflix-text-secondary">{entry.llm.model}</span>
        {confidenceLabel && (
          <span className="font-metadata text-xs text-emerald-400 tabular-nums">
            Confianza {confidenceLabel}
          </span>
        )}
      </div>

      {entry.llm.sourceComment && (
        <p className="text-xs text-starflix-text-secondary">
          <span className="font-semibold text-starflix-text">Comentario original:</span> “
          {entry.llm.sourceComment}”
        </p>
      )}

      <p className="text-xs text-starflix-text/80">
        <span className="font-semibold text-starflix-text">Justificación:</span>{' '}
        {entry.llm.justification}
      </p>
    </div>
  )
}

export const AuditPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams()

  const activeType = parseTypeParam(searchParams.get('type'))
  const page = parsePageParam(searchParams.get('page'))

  const summaryQuery = useQuery({
    queryKey: ['audit', 'summary'],
    queryFn: ({ signal }) => fetchAuditSummary(signal),
    refetchInterval: (query) =>
      isCurationInProgress(query.state.data?.curationStatus) ? AUDIT_POLL_INTERVAL_MS : false,
  })

  const isCurationRunning = isCurationInProgress(summaryQuery.data?.curationStatus)
  const queryClient = useQueryClient()
  const previousCurationStatus = useRef(summaryQuery.data?.curationStatus)

  // Al finalizar la curación se refrescan los registros para mostrar el resultado completo.
  useEffect(() => {
    const current = summaryQuery.data?.curationStatus
    const previous = previousCurationStatus.current
    previousCurationStatus.current = current
    if (isCurationInProgress(previous) && current && !isCurationInProgress(current)) {
      void queryClient.invalidateQueries({ queryKey: ['audit', 'entries'] })
    }
  }, [summaryQuery.data?.curationStatus, queryClient])

  const entriesQuery = useQuery({
    queryKey: [
      'audit',
      'entries',
      { type: activeType, page, limit: DEFAULT_AUDIT_PAGE_SIZE },
    ],
    queryFn: ({ signal }) =>
      fetchAuditEntries(
        {
          type: activeType || undefined,
          page,
          limit: DEFAULT_AUDIT_PAGE_SIZE,
        },
        signal,
      ),
    placeholderData: keepPreviousData,
    refetchInterval: isCurationRunning ? AUDIT_POLL_INTERVAL_MS : false,
  })

  const handleSelectType = (nextType: AuditAnomalyType | '') => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      if (!nextType) {
        next.delete('type')
      } else {
        next.set('type', nextType)
      }
      next.delete('page')
      return next
    })
  }

  const handlePageChange = (nextPage: number) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      if (nextPage <= 1) {
        next.delete('page')
      } else {
        next.set('page', String(nextPage))
      }
      return next
    })
  }

  const summary = summaryQuery.data
  const counts = summary?.byType ?? createEmptyAuditCounts()
  const statusCounts = summary?.byTypeAndStatus ?? {}
  const totalSummaryRecords = summary?.totalRecords ?? 0
  const curationStatus = summary?.curationStatus ?? 'pending'
  const entries = entriesQuery.data?.items ?? []
  const totalFiltered = entriesQuery.data?.total ?? 0
  const totalPages = entriesQuery.data?.totalPages ?? 0

  return (
    <div className="starflix-container py-8 md:py-12 flex-1 min-w-0 space-y-10">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div className="max-w-2xl space-y-2">
          <p className="font-eyebrow text-starflix-accent">AUDITORÍA DE CURACIÓN</p>
          <h1 className="font-page-title text-starflix-text">Panel de auditoría del catálogo</h1>
          <p className="text-sm text-starflix-text-secondary">
            Métricas consolidadas y trazabilidad de cada anomalía detectada, normalizada o inferida
            por el LLM durante el saneamiento.
          </p>
        </div>

        {summary && (
          <div className="flex flex-wrap items-center gap-3">
            {curationStatus === 'done' && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-starflix-surface border border-starflix-border text-xs font-semibold text-emerald-400">
                <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Curación finalizada</span>
              </span>
            )}
            {(curationStatus === 'running' || curationStatus === 'pending') && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-starflix-surface border border-starflix-border text-xs font-semibold text-amber-400">
                <Clock className="w-3.5 h-3.5" aria-hidden="true" />
                <span>
                  {curationStatus === 'running' ? 'Curación en curso' : 'Curación pendiente'}
                </span>
              </span>
            )}
            {curationStatus === 'degraded' && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-starflix-surface border border-starflix-border text-xs font-semibold text-amber-400">
                <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Curación degradada</span>
              </span>
            )}
            {summary.runId && (
              <span className="font-mono text-xs text-starflix-text-secondary px-2.5 py-1 rounded bg-starflix-surface border border-starflix-border">
                {summary.runId}
              </span>
            )}
          </div>
        )}
      </div>

      {/* Partial metrics banner while curation is running */}
      {summary && curationStatus === 'running' && (
        <div
          role="status"
          aria-live="polite"
          className="p-4 rounded-xl bg-starflix-surface border border-starflix-border flex items-start gap-3"
        >
          <Clock className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
          <p className="text-xs sm:text-sm text-starflix-text-secondary">
            La curación todavía está en curso. Las métricas y los registros mostrados son parciales
            y seguirán acumulándose hasta finalizar.
          </p>
        </div>
      )}

      {/* Macro Metrics Grid */}
      <section aria-labelledby="audit-metrics-heading" className="space-y-4">
        <h2 id="audit-metrics-heading" className="font-section-title text-starflix-text">
          Métricas consolidadas
        </h2>

        {summaryQuery.isPending ? (
          <div
            role="status"
            aria-label="Cargando métricas de auditoría"
            className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4"
          >
            {[1, 2, 3, 4, 5, 6, 7, 8].map((slot) => (
              <div
                key={slot}
                aria-hidden="true"
                className="h-24 rounded-xl bg-starflix-surface border border-starflix-muted/20 animate-pulse motion-reduce:animate-none"
              />
            ))}
            <span className="sr-only">Cargando métricas de auditoría…</span>
          </div>
        ) : summaryQuery.isError ? (
          <ErrorState
            title="No pudimos cargar las métricas de auditoría"
            message={
              summaryQuery.error instanceof Error
                ? summaryQuery.error.message
                : 'Ocurrió un error al consultar el resumen de auditoría.'
            }
            onRetry={() => {
              void summaryQuery.refetch()
            }}
          />
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
            <button
              type="button"
              onClick={() => handleSelectType('')}
              aria-pressed={activeType === ''}
              className={`p-5 rounded-xl bg-starflix-surface border text-left transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent cursor-pointer ${
                activeType === ''
                  ? 'border-starflix-accent'
                  : 'border-starflix-border hover:border-starflix-accent'
              }`}
            >
              <p className="text-xs font-semibold uppercase tracking-wider text-starflix-text-secondary">
                Total auditado
              </p>
              <p className="text-3xl font-bold text-starflix-accent tabular-nums mt-2">
                {totalSummaryRecords}
              </p>
            </button>

            {AUDIT_ANOMALY_META.map((meta) => {
              const count = counts[meta.type] ?? 0
              const breakdown = formatStatusBreakdown(statusCounts[meta.type])
              const isSelected = activeType === meta.type
              return (
                <button
                  key={meta.type}
                  type="button"
                  onClick={() => handleSelectType(isSelected ? '' : meta.type)}
                  aria-pressed={isSelected}
                  className={`p-5 rounded-xl bg-starflix-surface border text-left transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent cursor-pointer ${
                    isSelected
                      ? 'border-starflix-accent'
                      : 'border-starflix-border hover:border-starflix-accent'
                  }`}
                >
                  <p className="text-xs font-medium text-starflix-text-secondary line-clamp-2">
                    {meta.label}
                  </p>
                  <p className="text-2xl font-bold text-starflix-accent tabular-nums mt-2">
                    {count}
                  </p>
                  {breakdown && (
                    <p className="font-metadata text-xs text-starflix-text-secondary tabular-nums mt-1">
                      {breakdown}
                    </p>
                  )}
                </button>
              )
            })}
          </div>
        )}
      </section>

      {/* Filter Chips & Detail Records */}
      <section aria-labelledby="audit-entries-heading" className="space-y-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="audit-entries-heading" className="font-section-title text-starflix-text">
            Detalle de registros
          </h2>
          {!entriesQuery.isPending && !entriesQuery.isError && (
            <p className="font-metadata text-xs text-starflix-text-secondary tabular-nums">
              {totalFiltered} {totalFiltered === 1 ? 'registro' : 'registros'}
              {activeType ? ` · ${AUDIT_ANOMALY_LABELS[activeType]}` : ''}
              {entriesQuery.isFetching ? ' · Actualizando…' : ''}
            </p>
          )}
        </div>

        {/* Anomaly type filter chips */}
        <div
          className="flex flex-wrap gap-2"
          role="group"
          aria-label="Filtrar auditoría por tipo de anomalía"
        >
          <Chip
            label="Todos"
            active={activeType === ''}
            onClick={() => handleSelectType('')}
          />
          {AUDIT_ANOMALY_META.map((meta) => (
            <Chip
              key={meta.type}
              label={meta.shortLabel}
              active={activeType === meta.type}
              onClick={() => handleSelectType(meta.type)}
            />
          ))}
        </div>

        {entriesQuery.isPending ? (
          <div role="status" aria-label="Cargando registros de auditoría" className="space-y-3">
            {[1, 2, 3, 4].map((slot) => (
              <div
                key={slot}
                aria-hidden="true"
                className="h-20 rounded-xl bg-starflix-surface border border-starflix-muted/20 animate-pulse motion-reduce:animate-none"
              />
            ))}
            <span className="sr-only">Cargando registros de auditoría…</span>
          </div>
        ) : entriesQuery.isError ? (
          <ErrorState
            title="No pudimos cargar el detalle de auditoría"
            message={
              entriesQuery.error instanceof Error
                ? entriesQuery.error.message
                : 'Ocurrió un error al consultar los registros corregidos.'
            }
            onRetry={() => {
              void entriesQuery.refetch()
            }}
          />
        ) : entries.length === 0 ? (
          activeType ? (
            <EmptyState
              icon={<ClipboardList className="w-10 h-10 stroke-[1.5]" />}
              title="Sin registros para este tipo de anomalía"
              description={`No se registraron correcciones de tipo “${AUDIT_ANOMALY_LABELS[activeType]}”.`}
              actionLabel="Ver todos los registros"
              onAction={() => handleSelectType('')}
            />
          ) : (
            <EmptyState
              icon={<ClipboardList className="w-10 h-10 stroke-[1.5]" />}
              title="Aún no hay registros de auditoría"
              description="Todavía no se registró ninguna ejecución de curación sobre el catálogo."
            />
          )
        ) : (
          <>
            {/* Desktop Table (md+) */}
            <div className="hidden md:block rounded-xl bg-starflix-surface border border-starflix-border overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-starflix-border text-xs uppercase tracking-wider text-starflix-text-secondary">
                    <th scope="col" className="py-3.5 px-4 font-semibold">
                      Registro
                    </th>
                    <th scope="col" className="py-3.5 px-4 font-semibold">
                      Anomalía
                    </th>
                    <th scope="col" className="py-3.5 px-4 font-semibold">
                      Antes → Después
                    </th>
                    <th scope="col" className="py-3.5 px-4 font-semibold">
                      Motivo / LLM
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-starflix-muted/20 text-xs">
                  {entries.map((entry) => (
                    <tr key={entry.id} className="align-top">
                      <td className="py-4 px-4 space-y-1 max-w-[220px]">
                        <p className="font-semibold text-starflix-text break-words">
                          {entry.documentLabel || entry.documentId}
                        </p>
                        <p className="font-mono text-starflix-text-secondary break-all">
                          {entry.collection} · {entry.documentId}
                        </p>
                        <p className="text-starflix-text-secondary">
                          Campo: <code className="text-starflix-text">{entry.field}</code>
                        </p>
                      </td>

                      <td className="py-4 px-4 whitespace-nowrap">
                        <span className="inline-flex items-center px-2.5 py-1 rounded-full bg-starflix-bg border border-starflix-border text-xs font-semibold text-starflix-text">
                          {AUDIT_ANOMALY_LABELS[entry.anomalyType]}
                        </span>
                        <p className="text-xs text-starflix-text-secondary mt-2">
                          Acción: {AUDIT_ENTRY_STATUS_LABELS[entry.status] ?? entry.status}
                        </p>
                        <p className="font-metadata text-xs text-starflix-text-secondary mt-1 tabular-nums">
                          {formatAuditTimestamp(entry.createdAt)}
                        </p>
                      </td>

                      <td className="py-4 px-4 max-w-[260px]">
                        <div className="flex flex-col gap-1.5">
                          <div className="px-2.5 py-1.5 rounded bg-starflix-bg border border-starflix-muted/30">
                            <span className="block text-[11px] uppercase tracking-wider text-amber-400 font-semibold">
                              Antes
                            </span>
                            <code className="text-xs text-starflix-text break-all">
                              {formatAuditValue(entry.before)}
                            </code>
                          </div>
                          <div className="px-2.5 py-1.5 rounded bg-starflix-bg border border-starflix-muted/30">
                            <span className="block text-[11px] uppercase tracking-wider text-emerald-400 font-semibold">
                              Después
                            </span>
                            <code className="text-xs text-starflix-text break-all">
                              {formatAuditValue(entry.after)}
                            </code>
                          </div>
                        </div>
                      </td>

                      <td className="py-4 px-4 min-w-[260px]">
                        <p className="text-xs text-starflix-text/80 leading-relaxed">
                          {entry.reason}
                        </p>
                        <LlmDetailBlock entry={entry} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Mobile Stacked Cards (< md) */}
            <div data-testid="audit-mobile-cards" className="md:hidden space-y-4">
              {entries.map((entry) => (
                <article
                  key={entry.id}
                  className="p-4 rounded-xl bg-starflix-surface border border-starflix-border space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center px-2.5 py-1 rounded-full bg-starflix-bg border border-starflix-border text-xs font-semibold text-starflix-text">
                      {AUDIT_ANOMALY_LABELS[entry.anomalyType]}
                    </span>
                    <span className="font-metadata text-xs text-starflix-text-secondary tabular-nums">
                      {formatAuditTimestamp(entry.createdAt)}
                    </span>
                  </div>

                  <div className="space-y-0.5">
                    <p className="text-sm font-semibold text-starflix-text break-words">
                      {entry.documentLabel || entry.documentId}
                    </p>
                    <p className="font-mono text-xs text-starflix-text-secondary break-all">
                      {entry.collection} · {entry.field} · {entry.documentId}
                    </p>
                    <p className="text-xs text-starflix-text-secondary">
                      Acción: {AUDIT_ENTRY_STATUS_LABELS[entry.status] ?? entry.status}
                    </p>
                  </div>

                  <div className="grid grid-cols-1 gap-2">
                    <div className="p-2.5 rounded-lg bg-starflix-bg border border-starflix-muted/30">
                      <span className="block text-[11px] uppercase tracking-wider text-amber-400 font-semibold">
                        Antes
                      </span>
                      <code className="text-xs text-starflix-text break-all">
                        {formatAuditValue(entry.before)}
                      </code>
                    </div>
                    <div className="flex justify-center text-starflix-muted" aria-hidden="true">
                      <ArrowRight className="w-4 h-4 rotate-90" />
                    </div>
                    <div className="p-2.5 rounded-lg bg-starflix-bg border border-starflix-muted/30">
                      <span className="block text-[11px] uppercase tracking-wider text-emerald-400 font-semibold">
                        Después
                      </span>
                      <code className="text-xs text-starflix-text break-all">
                        {formatAuditValue(entry.after)}
                      </code>
                    </div>
                  </div>

                  <p className="text-xs text-starflix-text/80 leading-relaxed">{entry.reason}</p>
                  <LlmDetailBlock entry={entry} />
                </article>
              ))}
            </div>

            <Pagination
              page={page}
              totalPages={totalPages}
              totalItems={totalFiltered}
              onPageChange={handlePageChange}
              ariaLabel="Paginación de auditoría"
              itemLabelSingular="registro"
              itemLabelPlural="registros"
            />
          </>
        )}
      </section>
    </div>
  )
}
