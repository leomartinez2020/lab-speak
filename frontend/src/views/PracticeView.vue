<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { getWord } from '@/api/catalog'
import { ApiError, type AudioUrls, type AudioVariant, type WordDetail } from '@/api/client'
import { useAudioPlayer } from '@/composables/useAudioPlayer'

const props = defineProps<{ slug: string }>()

const word = ref<WordDetail | null>(null)
const fetchedAt = ref(0)
const loading = ref(true)
const notFound = ref(false)
const error = ref<string | null>(null)
const urls = computed<AudioUrls | null>(() => word.value?.audio ?? null)

async function load(): Promise<void> {
  error.value = null
  try {
    word.value = await getWord(props.slug)
    fetchedAt.value = Date.now()
    notFound.value = false
  } catch (e) {
    if (e instanceof ApiError && e.isNotFound) notFound.value = true
    else error.value = e instanceof Error ? e.message : 'Could not load this word.'
  } finally {
    loading.value = false
  }
}

const player = useAudioPlayer({ urls, fetchedAt, refresh: load })

const VARIANTS: Array<{ variant: AudioVariant; label: string }> = [
  { variant: 'normal', label: 'Play normal' },
  { variant: 'slow', label: 'Play slow' },
]

const status = computed(() => {
  if (player.state.value === 'error') return player.errorMessage.value
  if (player.state.value === 'loading') return 'Loading audio…'
  if (player.state.value === 'playing')
    return player.current.value === 'slow' ? 'Playing slowly…' : 'Playing…'
  return ''
})

const TYPING = new Set(['INPUT', 'TEXTAREA', 'SELECT'])

function onKeydown(event: KeyboardEvent): void {
  if (event.code !== 'Space' || event.repeat || event.ctrlKey || event.metaKey || event.altKey)
    return
  const target = event.target as HTMLElement | null
  // Let buttons and links keep their own Space behaviour; never hijack typing.
  if (target && (TYPING.has(target.tagName) || target.isContentEditable)) return
  if (target && (target.tagName === 'BUTTON' || target.tagName === 'A')) return
  if (!player.available('normal')) return
  event.preventDefault()
  player.play('normal')
}

watch(
  () => props.slug,
  () => {
    player.stop()
    loading.value = true
    word.value = null
    load()
  },
)

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  load()
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <p v-if="loading" aria-live="polite">Loading…</p>

  <section v-else-if="notFound" data-testid="not-found">
    <h1>Word not found</h1>
    <p>This word does not exist or is not published yet.</p>
    <RouterLink to="/words">Back to all words</RouterLink>
  </section>

  <p v-else-if="error" class="error" role="alert">{{ error }}</p>

  <article v-else-if="word" class="practice">
    <p class="muted category">{{ word.category.name }}</p>
    <h1 class="word">{{ word.text }}</h1>
    <p class="ipa pron" :aria-label="`IPA: ${word.ipa}`">{{ word.ipa }}</p>
    <p class="respelling">
      <span class="visually-hidden">Respelling: </span><strong>{{ word.respelling }}</strong>
    </p>

    <div class="controls" role="group" aria-label="Listen">
      <button
        v-for="item in VARIANTS"
        :key="item.variant"
        class="btn"
        :class="{ 'btn--secondary': item.variant === 'slow' }"
        type="button"
        :data-testid="`play-${item.variant}`"
        :disabled="!player.available(item.variant)"
        :aria-pressed="player.current.value === item.variant && player.state.value === 'playing'"
        @click="player.play(item.variant)"
      >
        {{ player.available(item.variant) ? item.label : 'Audio not available yet' }}
      </button>
    </div>
    <p class="status" role="status" aria-live="polite" data-testid="player-status">{{ status }}</p>
    <p class="muted hint">Tip: press <kbd>Space</kbd> to play.</p>

    <h2>Meaning</h2>
    <p>{{ word.definition }}</p>
    <h2>Example</h2>
    <p>
      <em>{{ word.example_sentence }}</em>
    </p>
  </article>
</template>

<style scoped>
.category {
  margin-bottom: 0;
}

.word {
  font-size: 2.25rem;
  margin: 0;
}

.pron {
  font-size: 1.5rem;
  margin: 0.25rem 0;
}

.controls {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem;
  margin-top: 1rem;
}

.controls .btn {
  flex: 1 1 10rem;
}

.status {
  min-height: 1.5em;
}

kbd {
  border: 1px solid var(--color-border);
  border-radius: 0.25rem;
  padding: 0 0.3rem;
}
</style>
