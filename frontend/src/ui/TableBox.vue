<script setup lang="ts">
/** The frame of a plain table: head cells as texts, rows in the slot. */
defineProps<{ caption: string; heads: string[] }>()
</script>

<template>
  <div class="table-box">
    <div class="table-scroll">
      <table class="table">
        <caption class="visually-hidden">{{ caption }}</caption>
        <thead>
          <tr>
            <th v-for="head in heads" :key="head" scope="col">{{ head }}</th>
          </tr>
        </thead>
        <tbody><slot /></tbody>
      </table>
    </div>
  </div>
</template>
