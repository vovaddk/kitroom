<script setup lang="ts">
import { useToasts } from '@/toasts'

const toasts = useToasts()
</script>

<template>
  <section class="toasts" :aria-label="$t('app.messages')" aria-live="polite">
    <div v-for="toast in toasts.list" :key="toast.id" class="toast" :class="{ bad: toast.bad }">
      <p>{{ toast.text }}</p>
      <button
        type="button"
        class="btn btn-plain btn-small"
        :aria-label="$t('app.close')"
        @click="toasts.close(toast.id)"
      >
        <span aria-hidden="true">✕</span>
      </button>
    </div>
  </section>
</template>

<style scoped>
.toasts {
  position: fixed;
  z-index: 20;
  inset-inline: var(--s3);
  bottom: calc(var(--s3) + env(safe-area-inset-bottom));
  display: grid;
  gap: var(--s2);
  justify-items: end;
  pointer-events: none;
}
@media (max-width: 61.99rem) {
  .toasts {
    bottom: calc(4.75rem + env(safe-area-inset-bottom));
  }
}
.toast {
  display: flex;
  gap: var(--s3);
  align-items: center;
  justify-content: space-between;
  max-width: 28rem;
  padding: var(--s2) var(--s2) var(--s2) var(--s4);
  color: var(--tape-ink);
  background: var(--tape);
  border-radius: var(--round);
  box-shadow: 0 6px 24px rgb(0 0 0 / 0.25);
  pointer-events: auto;
  animation: rise 180ms ease-out;
}
.toast .btn {
  color: inherit;
}
.toast .btn:hover {
  background: rgb(0 0 0 / 0.12);
}
.toast.bad {
  color: #fff;
  background: #8f1b0c;
}
@keyframes rise {
  from {
    opacity: 0;
    transform: translateY(0.75rem);
  }
}
</style>
