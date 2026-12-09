import { describe, expect, it } from 'vitest'
import { apiFetch, ApiRequestError, parseRetryAfter } from './client'
import { getFakeApi } from '../test/fakeApi'

describe('apiFetch', () => {
  it('exposes code, message and Retry-After on 423 responses', async () => {
    const api = getFakeApi()
    api.locked.recommendations = true
    api.retryAfter = '7'

    const error = await apiFetch('/recommendations').catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiRequestError)
    expect(error).toMatchObject({
      status: 423,
      code: 'RECOMMENDATIONS_INDEXING',
      retryAfterSeconds: 7,
    })
  })

  it('parses numeric Retry-After values and defaults to 10 seconds otherwise', () => {
    expect(parseRetryAfter('15')).toBe(15)
    expect(parseRetryAfter(' 2 ')).toBe(2)
    expect(parseRetryAfter(null)).toBe(10)
    expect(parseRetryAfter('')).toBe(10)
    expect(parseRetryAfter('Wed, 21 Oct 2026 07:28:00 GMT')).toBe(10)
    expect(parseRetryAfter('-3')).toBe(10)
  })
})
