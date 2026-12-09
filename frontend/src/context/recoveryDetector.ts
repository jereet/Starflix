import { ApiRequestError, DEFAULT_RETRY_AFTER_SECONDS } from '../api/client'
import type { BlockableFeature, FeatureProbe } from './notificationsContext'

interface DetectorEntry {
  probe: FeatureProbe
  timer: ReturnType<typeof setTimeout> | null
  controller: AbortController | null
}

/**
 * Detector silencioso: mientras una funcionalidad está en espera, reintenta en segundo plano
 * el endpoint que respondió `423` respetando `Retry-After`. Cuando responde `2xx` notifica
 * `onRecovered`; nunca actualiza el estado de las secciones (solo dispara el aviso).
 */
export class RecoveryDetector {
  private readonly entries = new Map<BlockableFeature, DetectorEntry>()
  private readonly onRecovered: (feature: BlockableFeature) => void
  private readonly delayFor: (retryAfterSeconds: number) => number

  constructor(
    onRecovered: (feature: BlockableFeature) => void,
    delayFor: (retryAfterSeconds: number) => number,
  ) {
    this.onRecovered = onRecovered
    this.delayFor = delayFor
  }

  start(feature: BlockableFeature, probe: FeatureProbe, retryAfterSeconds: number): void {
    const existing = this.entries.get(feature)
    if (existing) {
      existing.probe = probe
      return
    }
    this.entries.set(feature, { probe, timer: null, controller: null })
    this.schedule(feature, retryAfterSeconds)
  }

  stop(feature: BlockableFeature): void {
    const entry = this.entries.get(feature)
    if (!entry) return
    if (entry.timer) clearTimeout(entry.timer)
    entry.controller?.abort()
    this.entries.delete(feature)
  }

  stopAll(): void {
    for (const feature of [...this.entries.keys()]) {
      this.stop(feature)
    }
  }

  private schedule(feature: BlockableFeature, retryAfterSeconds: number): void {
    const entry = this.entries.get(feature)
    if (!entry) return
    entry.timer = setTimeout(() => {
      void this.run(feature)
    }, this.delayFor(retryAfterSeconds))
  }

  private async run(feature: BlockableFeature): Promise<void> {
    const entry = this.entries.get(feature)
    if (!entry) return
    entry.timer = null
    const controller = new AbortController()
    entry.controller = controller

    try {
      await entry.probe(controller.signal)
      if (controller.signal.aborted || this.entries.get(feature) !== entry) return
      this.stop(feature)
      this.onRecovered(feature)
    } catch (error) {
      if (controller.signal.aborted || this.entries.get(feature) !== entry) return
      entry.controller = null
      this.schedule(
        feature,
        error instanceof ApiRequestError ? error.retryAfterSeconds : DEFAULT_RETRY_AFTER_SECONDS,
      )
    }
  }
}
