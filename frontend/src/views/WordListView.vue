<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter, type LocationQueryRaw } from 'vue-router'

import { listWords, type WordQuery } from '@/api/catalog'
import type { WordPage } from '@/api/client'
import { useCatalogStore } from '@/stores/catalog'

const SEARCH_DEBOUNCE_MS = 300
const DIFFICULTIES = [
  { value: '1', label: 'Easy' },
  { value: '2', label: 'Medium' },
  { value: '3', label: 'Hard' },
]

const route = useRoute()
const router = useRouter()
const catalog = useCatalogStore()

const search = ref('')
const category = ref('')
const difficulty = ref('')
const page = ref<WordPage | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
let debounce: ReturnType<typeof setTimeout> | undefined

function one(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function queryFromRoute(): WordQuery {
  const q = route.query
  const diff = Number(one(q.difficulty))
  const pageNumber = Number(one(q.page))
  return {
    search: one(q.search) || undefined,
    category: one(q.category) || undefined,
    difficulty: diff === 1 || diff === 2 || diff === 3 ? diff : undefined,
    page: pageNumber > 1 ? pageNumber : undefined,
  }
}

function syncInputs(): void {
  search.value = one(route.query.search)
  category.value = one(route.query.category)
  difficulty.value = one(route.query.difficulty)
}

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    page.value = await listWords(queryFromRoute())
  } catch (e) {
    page.value = null
    error.value = e instanceof Error ? e.message : 'Could not load words.'
  } finally {
    loading.value = false
  }
}

function updateQuery(changes: Record<string, string>, resetPage = true): void {
  const next: LocationQueryRaw = { ...route.query }
  for (const [key, value] of Object.entries(changes)) {
    if (value) next[key] = value
    else delete next[key]
  }
  if (resetPage) delete next.page
  router.push({ query: next })
}

function onSearchInput(): void {
  clearTimeout(debounce)
  debounce = setTimeout(() => updateQuery({ search: search.value.trim() }), SEARCH_DEBOUNCE_MS)
}

function goToPage(n: number): void {
  updateQuery({ page: n > 1 ? String(n) : '' }, false)
}

function currentPage(): number {
  return queryFromRoute().page ?? 1
}

watch(
  () => route.query,
  () => {
    syncInputs()
    load()
  },
)

onMounted(() => {
  syncInputs()
  catalog.loadCategories()
  load()
})
onBeforeUnmount(() => clearTimeout(debounce))
</script>

<template>
  <h1>Words</h1>

  <form class="filters" role="search" @submit.prevent>
    <label>
      <span>Search</span>
      <input
        v-model="search"
        type="search"
        name="search"
        placeholder="e.g. enzyme"
        autocomplete="off"
        @input="onSearchInput"
      />
    </label>
    <label>
      <span>Category</span>
      <select v-model="category" name="category" @change="updateQuery({ category })">
        <option value="">All categories</option>
        <option v-for="c in catalog.categories" :key="c.slug" :value="c.slug">{{ c.name }}</option>
      </select>
    </label>
    <label>
      <span>Difficulty</span>
      <select v-model="difficulty" name="difficulty" @change="updateQuery({ difficulty })">
        <option value="">Any difficulty</option>
        <option v-for="d in DIFFICULTIES" :key="d.value" :value="d.value">{{ d.label }}</option>
      </select>
    </label>
  </form>

  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-else-if="loading && !page" aria-live="polite">Loading…</p>
  <template v-else-if="page">
    <p class="muted" aria-live="polite">
      {{ page.count }} {{ page.count === 1 ? 'word' : 'words' }}
    </p>
    <p v-if="page.count === 0">No words match. Try another search or category.</p>
    <ul v-else class="words" data-testid="word-list">
      <li v-for="word in page.results" :key="word.slug">
        <RouterLink class="word" :to="{ name: 'practice', params: { slug: word.slug } }">
          <span class="word__text">{{ word.text }}</span>
          <span class="ipa muted">{{ word.ipa }}</span>
          <span class="muted">{{ word.category.name }}</span>
        </RouterLink>
      </li>
    </ul>
    <nav v-if="page.next || page.previous" class="pager" aria-label="Pages">
      <button
        class="btn btn--secondary"
        type="button"
        :disabled="!page.previous"
        @click="goToPage(currentPage() - 1)"
      >
        Previous
      </button>
      <span>Page {{ currentPage() }}</span>
      <button
        class="btn btn--secondary"
        type="button"
        :disabled="!page.next"
        @click="goToPage(currentPage() + 1)"
      >
        Next
      </button>
    </nav>
  </template>
</template>

<style scoped>
.filters {
  display: grid;
  gap: 0.75rem;
  margin-bottom: 1rem;
}

.filters label {
  display: grid;
  gap: 0.25rem;
  font-weight: 600;
}

@media (min-width: 40rem) {
  .filters {
    grid-template-columns: 2fr 1fr 1fr;
  }
}

.words {
  list-style: none;
  padding: 0;
  margin: 0;
}

.word {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 0 1rem;
  min-height: 44px;
  padding: 0.75rem 0.25rem;
  border-bottom: 1px solid var(--color-border);
  text-decoration: none;
}

.word__text {
  font-weight: 700;
  font-size: 1.125rem;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 1rem;
}
</style>
