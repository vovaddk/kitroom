<script setup lang="ts">
import { onBeforeUnmount, ref, useTemplateRef } from 'vue'

/** The camera. Pictures are read in the browser and never leave the device. */
const emit = defineEmits<{ code: [text: string] }>()
const video = useTemplateRef('video')
const running = ref(false)
const failed = ref(false)

let stream: MediaStream | null = null
let timer: ReturnType<typeof setTimeout> | undefined
let last = { text: '', at: 0 }

let starting = false

async function start() {
  if (starting) return // A second click would open a second camera that nobody closes.
  starting = true
  failed.value = false
  try {
    const wanted = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'environment', width: { ideal: 1280 } },
    })
    if (!video.value) return wanted.getTracks().forEach((track) => track.stop())
    stream = wanted
    video.value.srcObject = stream
    await video.value.play()
    running.value = true
    const { default: jsQR } = await import('jsqr')
    const canvas = document.createElement('canvas')
    const context = canvas.getContext('2d', { willReadFrequently: true })

    const look = () => {
      const picture = video.value
      if (!running.value || !picture || !context) return
      if (picture.videoWidth) {
        // 640 pixels are enough for a label and quick on an old phone.
        const scale = Math.min(1, 640 / picture.videoWidth)
        canvas.width = picture.videoWidth * scale
        canvas.height = picture.videoHeight * scale
        context.drawImage(picture, 0, 0, canvas.width, canvas.height)
        const { data } = context.getImageData(0, 0, canvas.width, canvas.height)
        const text = jsQR(data, canvas.width, canvas.height)?.data
        const now = Date.now()
        // The same label stays in front of the camera for a while.
        if (text && (text !== last.text || now - last.at > 3000)) {
          last = { text, at: now }
          emit('code', text)
        }
      }
      timer = setTimeout(look, 150)
    }
    look()
  } catch {
    stop()
    failed.value = true
  } finally {
    starting = false
  }
}

function stop() {
  running.value = false
  clearTimeout(timer)
  stream?.getTracks().forEach((track) => track.stop())
  stream = null
}
onBeforeUnmount(stop)
</script>

<template>
  <div class="stack-tight">
    <div v-show="running" class="frame">
      <video ref="video" muted playsinline :aria-label="$t('scan.video')"></video>
    </div>
    <button type="button" class="btn" :class="{ 'btn-main': !running }" @click="running ? stop() : start()">
      {{ running ? $t('scan.stop') : $t('scan.start') }}
    </button>
    <p v-if="failed" class="note warn" role="alert">{{ $t('scan.noCamera') }}</p>
  </div>
</template>

<style scoped>
.frame {
  position: relative;
  overflow: hidden;
  border-radius: var(--round);
  background: #000;
}
video {
  display: block;
  width: 100%;
  max-height: 60dvh;
  object-fit: cover;
}
.frame::after {
  content: '';
  position: absolute;
  inset: 0;
  margin: auto;
  width: min(60%, 14rem);
  aspect-ratio: 1;
  border: 3px solid var(--tape);
}
</style>
