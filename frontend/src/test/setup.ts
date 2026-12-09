import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'
import { installFakeApi, installFakeEventSource } from './fakeApi'

Object.defineProperty(window, 'scrollTo', {
  value: () => {},
  writable: true,
})

Object.defineProperty(HTMLCanvasElement.prototype, 'getContext', {
  value: () => null,
  writable: true,
})

// Cada test arranca con un backend simulado limpio (fetch) y un EventSource falso.
beforeEach(() => {
  installFakeApi()
  installFakeEventSource()
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})
