import { afterEach, describe, expect, it, vi } from 'vitest'

import { getWord, listWords } from '@/api/catalog'
import { ApiError } from '@/api/client'
import { enzymeDetail, jsonResponse, page } from './fixtures'

afterEach(() => vi.restoreAllMocks())

describe('API client', () => {
  it('sends filters as query parameters', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(page([])))
    await listWords({ category: 'biology', difficulty: 2, search: 'chrom', page: 2 })
    const request = fetchMock.mock.calls[0]![0] as Request
    const url = new URL(request.url, 'http://x')
    expect(url.pathname).toBe('/api/v1/words/')
    expect(Object.fromEntries(url.searchParams)).toEqual({
      category: 'biology',
      difficulty: '2',
      search: 'chrom',
      page: '2',
    })
  })

  it('returns parsed data', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(enzymeDetail()))
    expect((await getWord('enzyme')).ipa).toBe('/ˈɛn.zaɪm/')
  })

  it.each([
    [404, true],
    [500, false],
  ])('maps HTTP %s to ApiError', async (status, isNotFound) => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse({ detail: 'x' }, status))
    const error = await getWord('nope').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(status)
    expect((error as ApiError).isNotFound).toBe(isNotFound)
  })

  it('maps network failures to ApiError(0)', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    const error = (await getWord('enzyme').catch((e: unknown) => e)) as ApiError
    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(0)
  })
})
