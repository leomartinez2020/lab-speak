<script setup lang="ts">
import { RouterLink, RouterView } from 'vue-router'
</script>

<template>
  <a class="skip-link" href="#main">Skip to content</a>
  <header class="site-header">
    <nav class="container nav" aria-label="Main">
      <RouterLink to="/" class="brand">LabSpeak</RouterLink>
      <RouterLink to="/words">Words</RouterLink>
    </nav>
  </header>
  <main id="main" class="container" tabindex="-1">
    <RouterView />
  </main>
</template>

<style scoped>
.site-header {
  border-bottom: 1px solid var(--color-border);
  background: var(--color-surface);
}

.nav {
  display: flex;
  align-items: center;
  gap: 1.25rem;
  padding-block: 0.75rem;
}

.nav a {
  min-height: 44px;
  display: inline-flex;
  align-items: center;
  font-weight: 600;
}

.brand {
  font-size: 1.25rem;
  text-decoration: none;
  margin-right: auto;
}

.skip-link {
  position: absolute;
  left: -999px;
}

.skip-link:focus {
  left: 1rem;
  top: 1rem;
  z-index: 10;
  background: var(--color-bg);
  padding: 0.5rem;
}
</style>
