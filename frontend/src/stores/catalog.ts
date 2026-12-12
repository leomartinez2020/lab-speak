import { defineStore } from 'pinia'
import { ref } from 'vue'

import { getCategories } from '@/api/catalog'
import type { Category } from '@/api/client'

export const useCatalogStore = defineStore('catalog', () => {
  const categories = ref<Category[]>([])
  const loaded = ref(false)
  const error = ref<string | null>(null)

  async function loadCategories(force = false): Promise<void> {
    if (loaded.value && !force) return
    error.value = null
    try {
      categories.value = await getCategories()
      loaded.value = true
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Could not load categories.'
    }
  }

  return { categories, loaded, error, loadCategories }
})
