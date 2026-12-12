import createClient from 'openapi-fetch'

import type { components, paths } from '@/types/api'

export type Category = components['schemas']['Category']
export type WordListItem = components['schemas']['WordList']
export type WordDetail = components['schemas']['WordDetail']
export type WordPage = components['schemas']['PaginatedWordListList']
export type AudioUrls = components['schemas']['AudioUrls']
export type AudioVariant = keyof AudioUrls

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }

  get isNotFound(): boolean {
    return this.status === 404
  }
}

// Same-origin everywhere: Vite proxies /api in dev, Firebase Hosting rewrites it in prod.
// fetch is looked up per call so tests (and polyfills) can replace it.
export const client = createClient<paths>({
  baseUrl: typeof window === 'undefined' ? '' : window.location.origin,
  fetch: (input: Request) => globalThis.fetch(input),
})

export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.data !== undefined && result.response.ok) return result.data
  const status = result.response.status
  const message =
    status === 404
      ? 'Not found'
      : status === 429
        ? 'Too many requests. Please wait a moment and try again.'
        : `Request failed (${status})`
  throw new ApiError(status, message)
}

/** Network failures (offline, DNS) become ApiError with status 0. */
export async function request<T>(
  call: () => Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result
  try {
    result = await call()
  } catch {
    throw new ApiError(0, 'Network error. Check your connection and try again.')
  }
  return unwrap(result)
}
