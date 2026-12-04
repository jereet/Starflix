import type { SystemLifecycleState, SystemStatus } from '../types/system'

const MOCK_STATUS_STORAGE_KEY = 'starflix:mock-system-status'
const MOCK_COLDSTART_STARTED_KEY = 'starflix:mock-coldstart-started-at'

const COLDSTART_CURATING_MS = 6_000
const COLDSTART_INDEXING_MS = 12_000

type MockStatusMode = SystemLifecycleState | 'coldstart'

const VALID_MODES = new Set<string>([
  'coldstart',
  'curating',
  'curated',
  'indexing',
  'ready',
  'degraded',
])

export function buildMockSystemStatus(state: SystemLifecycleState): SystemStatus {
  const now = new Date().toISOString()

  switch (state) {
    case 'curating':
      return {
        state: 'curating',
        curation: { status: 'running', startedAt: now, finishedAt: null },
        recommendations: { status: 'pending', indexedAt: null, version: null },
        features: { catalog: true, recommendations: false, interactions: false },
        dataVersion: null,
        updatedAt: now,
      }
    case 'curated':
      return {
        state: 'curated',
        curation: { status: 'done', startedAt: now, finishedAt: now },
        recommendations: { status: 'pending', indexedAt: null, version: null },
        features: { catalog: true, recommendations: false, interactions: false },
        dataVersion: 'v1',
        updatedAt: now,
      }
    case 'indexing':
      return {
        state: 'indexing',
        curation: { status: 'done', startedAt: now, finishedAt: now },
        recommendations: { status: 'indexing', indexedAt: null, version: null },
        features: { catalog: true, recommendations: false, interactions: false },
        dataVersion: 'v1',
        updatedAt: now,
      }
    case 'degraded':
      return {
        state: 'degraded',
        curation: { status: 'degraded', startedAt: now, finishedAt: now },
        recommendations: { status: 'degraded', indexedAt: null, version: null },
        features: { catalog: true, recommendations: false, interactions: false },
        dataVersion: 'v1',
        updatedAt: now,
      }
    case 'ready':
    default:
      return {
        state: 'ready',
        curation: { status: 'done', startedAt: now, finishedAt: now },
        recommendations: { status: 'ready', indexedAt: now, version: 'v1' },
        features: { catalog: true, recommendations: true, interactions: true },
        dataVersion: 'v1',
        updatedAt: now,
      }
  }
}

function resolveMockStatusMode(): MockStatusMode {
  if (typeof window === 'undefined') return 'ready'

  try {
    const params = new URLSearchParams(window.location.search)
    const fromUrl = params.get('mockStatus')?.trim().toLowerCase()

    if (fromUrl && VALID_MODES.has(fromUrl)) {
      if (fromUrl === 'ready') {
        window.sessionStorage.removeItem(MOCK_STATUS_STORAGE_KEY)
        window.sessionStorage.removeItem(MOCK_COLDSTART_STARTED_KEY)
        return 'ready'
      }

      const prevMode = window.sessionStorage.getItem(MOCK_STATUS_STORAGE_KEY)
      window.sessionStorage.setItem(MOCK_STATUS_STORAGE_KEY, fromUrl)

      if (fromUrl === 'coldstart' && prevMode !== 'coldstart') {
        window.sessionStorage.setItem(MOCK_COLDSTART_STARTED_KEY, String(Date.now()))
      }
      return fromUrl as MockStatusMode
    }

    const stored = window.sessionStorage.getItem(MOCK_STATUS_STORAGE_KEY)
    if (stored && VALID_MODES.has(stored)) {
      return stored as MockStatusMode
    }
  } catch {
    // Ignore storage errors in restricted environments
  }

  return 'ready'
}

export function getMockSystemStatus(): SystemStatus {
  const mode = resolveMockStatusMode()

  if (mode !== 'coldstart') {
    return buildMockSystemStatus(mode)
  }

  let startedAt = Date.now()
  try {
    const raw = window.sessionStorage.getItem(MOCK_COLDSTART_STARTED_KEY)
    if (raw) {
      const parsed = Number(raw)
      if (Number.isFinite(parsed)) startedAt = parsed
    } else {
      window.sessionStorage.setItem(MOCK_COLDSTART_STARTED_KEY, String(startedAt))
    }
  } catch {
    // Ignore storage errors
  }

  const elapsed = Date.now() - startedAt
  if (elapsed < COLDSTART_CURATING_MS) {
    return buildMockSystemStatus('curating')
  }
  if (elapsed < COLDSTART_INDEXING_MS) {
    return buildMockSystemStatus('indexing')
  }

  try {
    window.sessionStorage.removeItem(MOCK_STATUS_STORAGE_KEY)
    window.sessionStorage.removeItem(MOCK_COLDSTART_STARTED_KEY)
  } catch {
    // Ignore storage errors
  }

  return buildMockSystemStatus('ready')
}

export function resetMockSystemStatus(): void {
  if (typeof window === 'undefined') return
  try {
    window.sessionStorage.removeItem(MOCK_STATUS_STORAGE_KEY)
    window.sessionStorage.removeItem(MOCK_COLDSTART_STARTED_KEY)
  } catch {
    // Ignore storage errors
  }
}
