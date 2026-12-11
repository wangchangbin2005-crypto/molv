<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

defineProps<{ dimmed?: boolean; activePulse?: boolean }>()

const canvasRef = ref<HTMLCanvasElement | null>(null)
let rafId = 0

onMounted(() => {
  const canvas = canvasRef.value
  const ctx = canvas?.getContext('2d')

  const motes = Array.from({ length: 36 }, (_, i) => ({
    x: ((i * 67 + 11) % 100) / 100,
    y: ((i * 43 + 7) % 100) / 100,
    r: 0.95 + (i % 4) * 0.55,
    vy: -(0.00009 + (i % 5) * 0.000035),
    phase: i * 0.9,
  }))

  const resize = () => {
    if (!canvas) return
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    canvas.width = Math.floor(window.innerWidth * dpr)
    canvas.height = Math.floor(window.innerHeight * dpr)
    if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  }
  resize()
  window.addEventListener('resize', resize)

  let t = 0
  const loop = () => {
    t += 0.012
    if (canvas && ctx) {
      const w = window.innerWidth
      const h = window.innerHeight
      ctx.clearRect(0, 0, w, h)

      const pulse = 0.5 + 0.5 * Math.sin(t * 0.55)
      /* Warm golden-hour horizon light bloom */
      const g1 = ctx.createRadialGradient(w * 0.5, h * 0.52, 14, w * 0.5, h * 0.52, Math.max(w, h) * 0.52)
      g1.addColorStop(0, `rgba(255, 198, 92, ${(0.20 + pulse * 0.09).toFixed(3)})`)
      g1.addColorStop(0.42, `rgba(242, 152, 28, ${(0.08 + pulse * 0.04).toFixed(3)})`)
      g1.addColorStop(1, 'rgba(0, 0, 0, 0)')
      ctx.fillStyle = g1
      ctx.fillRect(0, 0, w, h)

      for (const m of motes) {
        m.y = (m.y + m.vy + 1) % 1
        const alpha = 0.20 + 0.30 * (0.5 + 0.5 * Math.sin(t * 1.4 + m.phase))
        ctx.beginPath()
        ctx.arc(m.x * w, m.y * h, m.r, 0, Math.PI * 2)
        ctx.fillStyle = `rgba(255, 232, 174, ${alpha.toFixed(3)})`
        ctx.fill()
      }
    }
    rafId = requestAnimationFrame(loop)
  }
  rafId = requestAnimationFrame(loop)

  onUnmounted(() => {
    window.removeEventListener('resize', resize)
    cancelAnimationFrame(rafId)
  })
})
</script>

<template>
  <div class="tb-atrium-bg" :class="{ dimmed, pulse: activePulse }" aria-hidden="true">
    <div class="tb-atrium-img"></div>
    <canvas ref="canvasRef" class="tb-atrium-canvas"></canvas>
    <div class="tb-atrium-vignette"></div>
  </div>
</template>

<style scoped>
.tb-atrium-bg {
  position: fixed;
  inset: 0;
  z-index: 0;
  overflow: hidden;
  background: #141518;
  pointer-events: none;
}

.tb-atrium-img {
  position: absolute;
  inset: 0;
  background: url("/owner-draft-bg.jpg") center 48% / cover no-repeat;
  filter: saturate(1.18) contrast(1.04) brightness(1.18);
  transform-origin: center 46%;
  animation: atriumBreathe 16s ease-in-out infinite alternate;
  transition: filter 0.6s ease;
  will-change: transform;
}

.tb-atrium-bg.dimmed .tb-atrium-img {
  filter: saturate(1.12) contrast(1.04) brightness(0.92);
}

@keyframes atriumBreathe {
  0% { transform: scale(1.0); }
  100% { transform: scale(1.12); }
}

.tb-atrium-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  mix-blend-mode: screen;
}

/* Balanced warm neutral cinematic veil (bright & clear, zero heavy black crush) */
.tb-atrium-vignette {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(ellipse at 50% 45%, rgba(14, 15, 18, 0.10) 0%, rgba(12, 13, 16, 0.44) 82%),
    linear-gradient(180deg, rgba(14, 15, 18, 0.34) 0%, rgba(14, 15, 18, 0.08) 40%, rgba(12, 13, 16, 0.48) 100%);
  transition: opacity 0.45s ease;
}

.tb-atrium-bg.dimmed .tb-atrium-vignette {
  background:
    radial-gradient(ellipse at 50% 42%, rgba(12, 13, 16, 0.24) 0%, rgba(10, 11, 14, 0.56) 82%),
    linear-gradient(180deg, rgba(12, 13, 16, 0.46) 0%, rgba(12, 13, 16, 0.22) 45%, rgba(10, 11, 14, 0.58) 100%);
}
</style>
