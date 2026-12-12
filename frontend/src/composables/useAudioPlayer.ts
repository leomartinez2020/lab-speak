import { getCurrentInstance, onBeforeUnmount, ref, type Ref } from 'vue'

import type { AudioUrls, AudioVariant } from '@/api/client'

export type PlayerState = 'idle' | 'loading' | 'playing' | 'error'

export interface AudioPlayerOptions {
  /** Current presigned URLs (null while the word is loading). */
  urls: Ref<AudioUrls | null>
  /** When the URLs were fetched (ms since epoch). */
  fetchedAt: Ref<number>
  /** Fetch the word again to get fresh URLs. */
  refresh: () => Promise<void>
  /** Presigned URLs live 15 minutes; refresh before this age. */
  maxAgeMs?: number
  createAudio?: (src: string) => HTMLAudioElement
  now?: () => number
}

/**
 * Plays one reference recording at a time. Presigned URLs expire, so stale URLs are
 * refreshed before playing, and a failed play refreshes once and retries.
 */
export function useAudioPlayer(options: AudioPlayerOptions) {
  const {
    urls,
    fetchedAt,
    refresh,
    maxAgeMs = 12 * 60 * 1000,
    createAudio = (src: string) => new Audio(src),
    now = () => Date.now(),
  } = options

  const state = ref<PlayerState>('idle')
  const current = ref<AudioVariant | null>(null)
  const errorMessage = ref<string | null>(null)
  let audio: HTMLAudioElement | null = null
  let generation = 0

  function available(variant: AudioVariant): boolean {
    return Boolean(urls.value?.[variant])
  }

  function stop(): void {
    generation++
    if (audio) {
      audio.onplaying = null
      audio.onended = null
      audio.pause()
      audio = null
    }
    state.value = 'idle'
    current.value = null
  }

  async function start(url: string, mine: number): Promise<void> {
    const element = createAudio(url)
    audio = element
    element.onplaying = () => {
      if (mine === generation) state.value = 'playing'
    }
    element.onended = () => {
      if (mine === generation) {
        state.value = 'idle'
        current.value = null
      }
    }
    await element.play()
    if (mine === generation) state.value = 'playing'
  }

  async function play(variant: AudioVariant): Promise<void> {
    stop()
    const mine = generation
    current.value = variant
    state.value = 'loading'
    errorMessage.value = null

    try {
      if (now() - fetchedAt.value > maxAgeMs) await refresh()
      if (mine !== generation) return
      const url = urls.value?.[variant]
      if (!url) {
        stop()
        return
      }
      try {
        await start(url, mine)
      } catch {
        if (mine !== generation) return
        // The URL may have expired: refresh once and retry.
        await refresh()
        const retryUrl = urls.value?.[variant]
        if (!retryUrl || mine !== generation) throw new Error('no audio after refresh')
        await start(retryUrl, mine)
      }
    } catch {
      if (mine !== generation) return
      audio = null
      state.value = 'error'
      errorMessage.value = 'Could not play the audio. Please try again.'
    }
  }

  if (getCurrentInstance()) onBeforeUnmount(stop)

  return { state, current, errorMessage, available, play, stop }
}
