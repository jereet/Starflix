import { apiFetch } from './client'
import type {
  AuditEntriesQueryParams,
  AuditEntry,
  AuditSummary,
} from '../types/audit'
import type { PaginatedResponse } from '../types/catalog'

export const DEFAULT_AUDIT_PAGE_SIZE = 8

export async function fetchAuditSummary(signal?: AbortSignal): Promise<AuditSummary> {
  return apiFetch<AuditSummary>('/audit/summary', { signal })
}

export async function fetchAuditEntries(
  params: AuditEntriesQueryParams = {},
  signal?: AbortSignal,
): Promise<PaginatedResponse<AuditEntry>> {
  const normalized: AuditEntriesQueryParams = {
    type: params.type || undefined,
    page: Math.max(1, params.page ?? 1),
    limit: params.limit ?? DEFAULT_AUDIT_PAGE_SIZE,
  }

  const searchParams = new URLSearchParams()
  searchParams.set('page', String(normalized.page))
  searchParams.set('limit', String(normalized.limit))
  if (normalized.type) {
    searchParams.set('type', normalized.type)
  }

  return apiFetch<PaginatedResponse<AuditEntry>>(
    `/audit/entries?${searchParams.toString()}`,
    { signal },
  )
}
