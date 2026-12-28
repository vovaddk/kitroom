<script lang="ts">
const shapes = {
  desk: 'M3 10h18M5 10v9M19 10v9M8 10V6h8v4',
  kit: 'M4 8h16v11H4zM9 8V5h6v3M4 13h16',
  tickets: 'M4 5h16v11H10l-4 4v-4H4zM8 9h8M8 12h5',
  scan: 'M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M4 12h16',
  equipment: 'M5 5h14v10H5zM2 19h20',
  handovers: 'M3 9h13l-3.500-3.500M21 15H8l3.500 3.500',
  people: 'M9 11a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7zM3 20c0-4 2.500-6 6-6s6 2 6 6M16 5a3 3 0 0 1 0 6M18 14c2 .8 3 2.800 3 6',
  leaving: 'M13 4H5v16h8M10 12h11M17 8l4 4-4 4',
  stocktakes: 'M6 4h12v17H6zM9 4V2.500h6V4M9 10l1.500 1.500L14 8M9 16h6',
  reports: 'M4 20V4M4 20h17M8 16v-4M13 16V7M18 16v-6',
  settings: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 4.500v5M9 14.500v5',
  more: 'M5 12h.01M12 12h.01M19 12h.01',
} as const
export type IconName = keyof typeof shapes
</script>

<script setup lang="ts">
defineProps<{ name: IconName }>()
</script>

<template>
  <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
    <path
      :d="shapes[name]"
      fill="none"
      stroke="currentColor"
      :stroke-width="name === 'more' ? 4 : 2"
      stroke-linecap="square"
    />
  </svg>
</template>
