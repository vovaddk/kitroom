<script setup lang="ts">
import { computed } from 'vue'

import { bars } from '@/lib/tag'

/** The paper label of a thing, drawn. The printed one has a QR code instead of the bars. */
const props = defineProps<{ tag: string; big?: boolean }>()
const strip = computed(() => {
  let x = 0
  return bars(props.tag).map((width, index) => {
    const bar = { x, width, ink: index % 2 === 0 }
    x += width
    return bar
  })
})
const total = computed(() => strip.value.reduce((sum, bar) => sum + bar.width, 0))
</script>

<template>
  <span class="label" :class="{ big }">
    <span class="hole" aria-hidden="true"></span>
    <span class="text">{{ tag }}</span>
    <svg
      v-if="big"
      class="bars"
      :viewBox="`0 0 ${total} 10`"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <rect
        v-for="bar in strip.filter((one) => one.ink)"
        :key="bar.x"
        :x="bar.x"
        :width="bar.width"
        height="10"
      />
    </svg>
  </span>
</template>

<style scoped>
.label {
  display: inline-grid;
  grid-template-columns: auto auto;
  align-items: center;
  gap: 0 0.45em;
  padding: 0.22em 0.6em 0.22em 0.7em;
  font-family: var(--mono);
  font-size: 0.8rem;
  font-weight: 600;
  letter-spacing: -0.02em;
  white-space: nowrap;
  color: var(--tape-ink);
  background: var(--tape);
  clip-path: polygon(0.5em 0, 100% 0, 100% 100%, 0.5em 100%, 0 calc(100% - 0.6em), 0 0.6em);
}
.hole {
  width: 0.5em;
  height: 0.5em;
  border-radius: 50%;
  background: var(--tape-ink);
}
.big {
  grid-template-columns: auto 1fr;
  gap: 0.5rem 0.9rem;
  width: min(100%, 25rem);
  padding: 1.25rem 1.5rem 1.1rem 1.4rem;
  font-size: clamp(1.45rem, 6.6vw, 2.35rem);
  clip-path: polygon(1.4rem 0, 100% 0, 100% 100%, 1.4rem 100%, 0 calc(100% - 1.4rem), 0 1.4rem);
}
.big .hole {
  width: 1rem;
  height: 1rem;
}
.big .text {
  overflow: hidden;
  text-overflow: ellipsis;
}
.bars {
  grid-column: 1 / -1;
  width: 100%;
  height: 1.9rem;
  fill: var(--tape-ink);
}
</style>
