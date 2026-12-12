import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import * as catalogApi from '@/api/catalog'
import { ApiError } from '@/api/client'
import PracticeView from '@/views/PracticeView.vue'
import { enzymeDetail } from './fixtures'

const play = vi.fn<() => Promise<void>>(() => Promise.resolve())

class StubAudio {
  onplaying: (() => void) | null = null
  onended: (() => void) | null = null
  constructor(public src: string) {
    created.push(this)
  }
  play = play
  pause = vi.fn<() => void>()
}
let created: StubAudio[] = []
const mounted: Array<{ unmount: () => void }> = []

async function mountPractice() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/words/:slug', component: PracticeView, props: true },
      { path: '/words', component: { template: '<div />' } },
    ],
  })
  await router.push('/words/enzyme')
  const wrapper = mount(PracticeView, {
    props: { slug: 'enzyme' },
    global: { plugins: [router] },
    attachTo: document.body,
  })
  mounted.push(wrapper)
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  created = []
  play.mockClear()
  vi.stubGlobal('Audio', StubAudio)
})
afterEach(() => {
  mounted.splice(0).forEach((w) => w.unmount())
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
})

const withAudio = { normal: 'https://s3/normal', slow: 'https://s3/slow' }

describe('PracticeView', () => {
  it('shows every field of the word', async () => {
    vi.spyOn(catalogApi, 'getWord').mockResolvedValue(enzymeDetail(withAudio))
    const wrapper = await mountPractice()
    const text = wrapper.text()
    for (const part of [
      'enzyme',
      '/ˈɛn.zaɪm/',
      'EN-zime',
      'Biology',
      'A protein that speeds up',
      'The enzyme amylase',
    ]) {
      expect(text).toContain(part)
    }
  })

  it('plays normal and slow audio', async () => {
    vi.spyOn(catalogApi, 'getWord').mockResolvedValue(enzymeDetail(withAudio))
    const wrapper = await mountPractice()

    await wrapper.find('[data-testid=play-slow]').trigger('click')
    await flushPromises()

    expect(created.map((a) => a.src)).toEqual(['https://s3/slow'])
    expect(wrapper.find('[data-testid=player-status]').text()).toBe('Playing slowly…')
  })

  it('disables buttons when no audio is approved', async () => {
    vi.spyOn(catalogApi, 'getWord').mockResolvedValue(enzymeDetail())
    const wrapper = await mountPractice()

    for (const variant of ['normal', 'slow']) {
      const button = wrapper.find(`[data-testid=play-${variant}]`)
      expect(button.attributes('disabled')).toBeDefined()
      expect(button.text()).toBe('Audio not available yet')
    }
  })

  it('plays normal audio on Space', async () => {
    vi.spyOn(catalogApi, 'getWord').mockResolvedValue(enzymeDetail(withAudio))
    await mountPractice()

    const event = new KeyboardEvent('keydown', { code: 'Space', bubbles: true, cancelable: true })
    document.body.dispatchEvent(event)
    await flushPromises()

    expect(event.defaultPrevented).toBe(true)
    expect(created.map((a) => a.src)).toEqual(['https://s3/normal'])
  })

  it('ignores Space while typing in a field', async () => {
    vi.spyOn(catalogApi, 'getWord').mockResolvedValue(enzymeDetail(withAudio))
    await mountPractice()
    const input = document.createElement('input')
    document.body.appendChild(input)

    const event = new KeyboardEvent('keydown', { code: 'Space', bubbles: true, cancelable: true })
    input.dispatchEvent(event)
    await flushPromises()

    expect(event.defaultPrevented).toBe(false)
    expect(created).toHaveLength(0)
  })

  it('shows "not found" for a 404', async () => {
    vi.spyOn(catalogApi, 'getWord').mockRejectedValue(new ApiError(404, 'Not found'))
    const wrapper = await mountPractice()
    expect(wrapper.find('[data-testid=not-found]').text()).toContain('Word not found')
  })
})
