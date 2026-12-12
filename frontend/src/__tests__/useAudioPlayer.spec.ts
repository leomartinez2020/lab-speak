import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import type { AudioUrls } from '@/api/client'
import { useAudioPlayer } from '@/composables/useAudioPlayer'

/** A controllable stand-in for HTMLAudioElement. */
class FakeAudio {
  static created: FakeAudio[] = []
  onplaying: (() => void) | null = null
  onended: (() => void) | null = null
  paused = true
  constructor(
    public src: string,
    private fail = false,
  ) {
    FakeAudio.created.push(this)
  }
  play(): Promise<void> {
    if (this.fail) return Promise.reject(new Error('NotSupportedError'))
    this.paused = false
    this.onplaying?.()
    return Promise.resolve()
  }
  pause(): void {
    this.paused = true
  }
  end(): void {
    this.onended?.()
  }
}

function setup(opts: { urls?: AudioUrls | null; age?: number; failFor?: Set<string> } = {}) {
  FakeAudio.created = []
  const urls = ref<AudioUrls | null>(
    opts.urls === undefined
      ? { normal: 'https://s3/normal?v=1', slow: 'https://s3/slow?v=1' }
      : opts.urls,
  )
  const now = 1_000_000
  const fetchedAt = ref(now - (opts.age ?? 0))
  const refresh = vi.fn<() => Promise<void>>(async () => {
    urls.value = { normal: 'https://s3/normal?v=2', slow: 'https://s3/slow?v=2' }
    fetchedAt.value = now
  })
  const failFor = opts.failFor ?? new Set<string>()
  const player = useAudioPlayer({
    urls,
    fetchedAt,
    refresh,
    now: () => now,
    createAudio: (src) => new FakeAudio(src, failFor.has(src)) as unknown as HTMLAudioElement,
  })
  return { player, refresh, urls }
}

describe('useAudioPlayer', () => {
  it('goes idle → playing → idle', async () => {
    const { player } = setup()
    expect(player.state.value).toBe('idle')

    await player.play('normal')
    expect(player.state.value).toBe('playing')
    expect(player.current.value).toBe('normal')
    expect(FakeAudio.created[0]!.src).toBe('https://s3/normal?v=1')

    FakeAudio.created[0]!.end()
    expect(player.state.value).toBe('idle')
    expect(player.current.value).toBeNull()
  })

  it('stops the previous recording when another starts', async () => {
    const { player } = setup()
    await player.play('normal')
    await player.play('slow')

    expect(FakeAudio.created[0]!.paused).toBe(true)
    expect(FakeAudio.created[1]!.paused).toBe(false)
    expect(player.current.value).toBe('slow')
    FakeAudio.created[0]!.end() // a late event from the old one must not reset state
    expect(player.state.value).toBe('playing')
  })

  it('reports availability and ignores variants without audio', async () => {
    const { player } = setup({ urls: { normal: 'https://s3/n', slow: null } })
    expect(player.available('normal')).toBe(true)
    expect(player.available('slow')).toBe(false)

    await player.play('slow')
    expect(FakeAudio.created).toHaveLength(0)
    expect(player.state.value).toBe('idle')
  })

  it('refreshes stale URLs before playing', async () => {
    const { player, refresh } = setup({ age: 13 * 60 * 1000 })
    await player.play('normal')
    expect(refresh).toHaveBeenCalledOnce()
    expect(FakeAudio.created[0]!.src).toBe('https://s3/normal?v=2')
  })

  it('does not refresh fresh URLs', async () => {
    const { player, refresh } = setup({ age: 60 * 1000 })
    await player.play('normal')
    expect(refresh).not.toHaveBeenCalled()
  })

  it('refreshes once and retries when playback fails', async () => {
    const { player, refresh } = setup({ failFor: new Set(['https://s3/normal?v=1']) })
    await player.play('normal')
    expect(refresh).toHaveBeenCalledOnce()
    expect(FakeAudio.created.map((a) => a.src)).toEqual([
      'https://s3/normal?v=1',
      'https://s3/normal?v=2',
    ])
    expect(player.state.value).toBe('playing')
  })

  it('shows an error when the retry also fails', async () => {
    const { player } = setup({
      failFor: new Set(['https://s3/normal?v=1', 'https://s3/normal?v=2']),
    })
    await player.play('normal')
    expect(player.state.value).toBe('error')
    expect(player.errorMessage.value).toMatch(/could not play/i)
  })
})
