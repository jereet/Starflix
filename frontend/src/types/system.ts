export type SystemLifecycleState =
  | 'curating'
  | 'curated'
  | 'indexing'
  | 'ready'
  | 'degraded'

export interface SystemFeatures {
  catalog: boolean
  recommendations: boolean
  interactions: boolean
}

export interface SystemCurationStatus {
  status: 'pending' | 'running' | 'done' | 'degraded'
  startedAt?: string | null
  finishedAt?: string | null
}

export interface SystemRecommendationsStatus {
  status: 'pending' | 'indexing' | 'ready' | 'degraded'
  indexedAt?: string | null
  version?: string | null
}

export interface SystemStatus {
  state: SystemLifecycleState
  curation: SystemCurationStatus
  recommendations: SystemRecommendationsStatus
  features: SystemFeatures
  dataVersion?: string | null
  updatedAt: string
}
