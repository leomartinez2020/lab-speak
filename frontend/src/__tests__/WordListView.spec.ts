import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import * as catalogApi from '@/api/catalog'
import WordListView from '@/views/WordListView.vue'
import { categories, enzymeItem, page } from './fixtures'

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/words', name: 'words', component: WordListView },
      { path: '/words/:slug', name: 'practice', component: { template: '<div />' } },
    ],
  })
  await router.push(url)
  const wrapper = mount(WordListView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.spyOn(catalogApi, 'getCategories').mockResolvedValue(categories)
})
afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
})

describe('WordListView', () => {
  it('reads filters from the URL and passes them to the API', async () => {
    const list = vi.spyOn(catalogApi, 'listWords').mockResolvedValue(page([enzymeItem]))
    const { wrapper } = await mountAt('/words?category=biology&difficulty=2&search=enz&page=2')

    expect(list).toHaveBeenLastCalledWith({
      category: 'biology',
      difficulty: 2,
      search: 'enz',
      page: 2,
    })
    expect((wrapper.find('input[name=search]').element as HTMLInputElement).value).toBe('enz')
    expect((wrapper.find('select[name=category]').element as HTMLSelectElement).value).toBe(
      'biology',
    )
    expect(wrapper.text()).toContain('enzyme')
    expect(wrapper.text()).toContain('/ˈɛn.zaɪm/')
  })

  it('ignores invalid query values', async () => {
    const list = vi.spyOn(catalogApi, 'listWords').mockResolvedValue(page([]))
    await mountAt('/words?difficulty=9&page=-1')
    expect(list).toHaveBeenLastCalledWith({
      category: undefined,
      difficulty: undefined,
      search: undefined,
      page: undefined,
    })
  })

  it('writes a category change to the URL and resets the page', async () => {
    vi.spyOn(catalogApi, 'listWords').mockResolvedValue(page([enzymeItem]))
    const { wrapper, router } = await mountAt('/words?page=3')

    await wrapper.find('select[name=category]').setValue('chemistry')
    await flushPromises()

    expect(router.currentRoute.value.query).toEqual({ category: 'chemistry' })
  })

  it('debounces search input', async () => {
    vi.useFakeTimers()
    const list = vi.spyOn(catalogApi, 'listWords').mockResolvedValue(page([]))
    const { wrapper, router } = await mountAt('/words')
    const calls = list.mock.calls.length

    const input = wrapper.find('input[name=search]')
    await input.setValue('e')
    await input.setValue('en')
    await input.setValue('enz')
    expect(router.currentRoute.value.query.search).toBeUndefined()

    vi.advanceTimersByTime(300)
    await flushPromises()
    expect(router.currentRoute.value.query.search).toBe('enz')
    expect(list.mock.calls.length).toBe(calls + 1)
  })

  it('shows the empty state', async () => {
    vi.spyOn(catalogApi, 'listWords').mockResolvedValue(page([]))
    const { wrapper } = await mountAt('/words?search=zzz')
    expect(wrapper.text()).toContain('No words match')
  })

  it('shows an error', async () => {
    vi.spyOn(catalogApi, 'listWords').mockRejectedValue(new Error('Request failed (500)'))
    const { wrapper } = await mountAt('/words')
    expect(wrapper.find('[role=alert]').text()).toContain('Request failed (500)')
  })

  it('paginates through the URL', async () => {
    vi.spyOn(catalogApi, 'listWords').mockResolvedValue(
      page([enzymeItem], { count: 25, next: 'http://x/?page=2' }),
    )
    const { wrapper, router } = await mountAt('/words?category=biology')

    const next = wrapper.findAll('.pager button').find((b) => b.text() === 'Next')!
    await next.trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.query).toEqual({ category: 'biology', page: '2' })
  })
})
