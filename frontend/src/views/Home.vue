<script setup lang="ts">
import { useSession } from '@/session'
import Desk from '@/views/Desk.vue'
import MyKit from '@/views/MyKit.vue'

const session = useSession()
</script>

<template>
  <Desk v-if="session.readsAll" />
  <MyKit v-else />
</template>
