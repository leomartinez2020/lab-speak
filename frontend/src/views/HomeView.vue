<script setup lang="ts">
import { onMounted } from 'vue'
import { RouterLink } from 'vue-router'

import { useCatalogStore } from '@/stores/catalog'

const catalog = useCatalogStore()
onMounted(() => catalog.loadCategories())
</script>

<template>
  <h1>Pronounce scientific English with confidence</h1>
  <p class="muted">Pick a field, listen to each word at normal and slow speed, and practise.</p>

  <h2>Categories</h2>
  <p v-if="catalog.error" class="error" role="alert">{{ catalog.error }}</p>
  <p v-else-if="!catalog.loaded" aria-live="polite">Loading…</p>
  <ul v-else class="cards">
    <li v-for="category in catalog.categories" :key="category.slug">
      <RouterLink class="card" :to="{ name: 'words', query: { category: category.slug } }">
        <span class="card__title">{{ category.name }}</span>
        <span class="muted">{{ category.word_count }} words</span>
      </RouterLink>
    </li>
  </ul>
</template>

<style scoped>
.cards {
  list-style: none;
  padding: 0;
  display: grid;
  gap: 0.75rem;
  grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr));
}

.card {
  display: flex;
  flex-direction: column;
  min-height: 44px;
  padding: 1rem;
  border: 1px solid var(--color-border);
  border-radius: 0.5rem;
  background: var(--color-surface);
  text-decoration: none;
}

.card__title {
  font-size: 1.125rem;
  font-weight: 700;
}
</style>
