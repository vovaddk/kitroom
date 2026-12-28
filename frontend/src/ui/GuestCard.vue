<script setup lang="ts">
import LanguageSwitch from '@/ui/LanguageSwitch.vue'
import PageHead from '@/ui/PageHead.vue'

defineProps<{ title: string; lead?: string }>()
</script>

<template>
  <div class="counter">
    <div class="brand">
      <img src="/icon.svg" alt="" width="44" height="44" />
      <span>Kitroom</span>
    </div>
    <div class="card stack">
      <PageHead :title="title" :lead="lead" />
      <slot />
      <LanguageSwitch />
    </div>
  </div>
</template>

<style scoped>
.counter {
  min-height: 100dvh;
  display: grid;
  align-content: center;
  justify-items: center;
  gap: var(--s4);
  padding: var(--s4);
  background-color: var(--cage);
  background-image:
    repeating-linear-gradient(45deg, rgb(255 255 255 / 0.05) 0 1px, transparent 1px 22px),
    repeating-linear-gradient(-45deg, rgb(255 255 255 / 0.05) 0 1px, transparent 1px 22px);
}
.brand {
  display: flex;
  align-items: center;
  gap: var(--s3);
  width: min(27rem, 100%);
  color: var(--cage-ink);
  font-family: var(--head);
  font-size: 2.6rem;
  font-weight: 800;
  line-height: 1;
}
.brand img {
  border-radius: 4px;
  background: var(--cage-2);
}
.card {
  width: min(27rem, 100%);
  padding: var(--s5);
  background: var(--paper);
  border-top: 8px solid var(--tape);
}
</style>
