import { apiFetch, USE_MOCKS } from './client'
import { getMockSystemStatus } from '../mocks/system'
import type { SystemStatus } from '../types/system'

export async function fetchSystemStatus(signal?: AbortSignal): Promise<SystemStatus> {
  if (USE_MOCKS) {
    return getMockSystemStatus()
  }

  return apiFetch<SystemStatus>('/system/status', { signal })
}
