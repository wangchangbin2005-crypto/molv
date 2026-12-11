<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    motionEnabled?: boolean
    accent?: 'gold' | 'emerald'
  }>(),
  {
    motionEnabled: true,
    accent: 'gold',
  },
)

const canvasRef = ref<HTMLCanvasElement | null>(null)
let rafId = 0
let cleanup: (() => void) | null = null

function initScene() {
  const canvas = canvasRef.value
  const ctx = canvas?.getContext('2d')
  if (!canvas || !ctx) return

  let w = window.innerWidth
  let h = window.innerHeight

  const resize = () => {
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    w = window.innerWidth
    h = window.innerHeight
    canvas.width = Math.floor(w * dpr)
    canvas.height = Math.floor(h * dpr)
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  }
  resize()
  window.addEventListener('resize', resize)

  // Flowing bottom silk ribbon waves
  const ribbons = [
    { yFrac: 0.80, amp: 24, freq: 0.0020, speed: 0.52, width: 1.5, alpha: 0.34, fill: 0.08 },
    { yFrac: 0.84, amp: 32, freq: 0.0016, speed: -0.38, width: 1.9, alpha: 0.28, fill: 0.06 },
    { yFrac: 0.88, amp: 20, freq: 0.0025, speed: 0.64, width: 1.2, alpha: 0.40, fill: 0.05 },
    { yFrac: 0.92, amp: 26, freq: 0.0018, speed: -0.45, width: 1.4, alpha: 0.24, fill: 0 },
    { yFrac: 0.95, amp: 14, freq: 0.0028, speed: 0.72, width: 1.0, alpha: 0.20, fill: 0 },
  ]

  // Sliding luminous tracer pulses gliding along the bottom ribbons
  const tracers = [
    { ribbonIdx: 0, offset: 0.0, speed: 0.14, len: 0.16 },
    { ribbonIdx: 1, offset: 0.45, speed: 0.11, len: 0.18 },
    { ribbonIdx: 2, offset: 0.78, speed: 0.18, len: 0.14 },
    { ribbonIdx: 3, offset: 0.22, speed: 0.13, len: 0.15 },
  ]

  let t = 0
  const drawFrame = () => {
    if (props.motionEnabled) t += 0.014

    const isEmerald = props.accent === 'emerald'
    const primaryRgb = isEmerald ? '52, 211, 153' : '245, 176, 56'
    const brightRgb = isEmerald ? '167, 243, 208' : '255, 228, 168'
    const deepRgb = isEmerald ? '16, 130, 96' : '206, 118, 18'

    // 1. Clean Deep Obsidian Base
    const bg = ctx.createLinearGradient(0, 0, 0, h)
    bg.addColorStop(0, '#090a0e')
    bg.addColorStop(0.65, '#0b0d13')
    bg.addColorStop(1, '#0e1017')
    ctx.fillStyle = bg
    ctx.fillRect(0, 0, w, h)

    // 2. Soft Bottom Horizon Glow
    const pulse = 0.5 + 0.5 * Math.sin(t * 0.75)
    const bottomGlow = ctx.createRadialGradient(
      w * (0.5 + Math.sin(t * 0.25) * 0.14),
      h * 0.98,
      20,
      w * 0.5,
      h * 0.98,
      Math.max(w * 0.58, 520),
    )
    bottomGlow.addColorStop(0, `rgba(${primaryRgb}, ${(0.16 + pulse * 0.04).toFixed(3)})`)
    bottomGlow.addColorStop(0.42, `rgba(${deepRgb}, 0.07)`)
    bottomGlow.addColorStop(1, 'rgba(0, 0, 0, 0)')
    ctx.fillStyle = bottomGlow
    ctx.fillRect(0, 0, w, h)

    // 3. Subtle Bottom Perspective Floor Grid (low, unobtrusive)
    ctx.save()
    const horizonY = h * 0.74
    const floorH = h - horizonY
    const rows = 7
    const zShift = props.motionEnabled ? (t * 0.26) % 1 : 0.2
    for (let r = 0; r < rows; r++) {
      const frac = (r + zShift) / rows
      const y = horizonY + frac * frac * floorH * 1.12
      const alpha = frac * frac * 0.11
      if (alpha < 0.005) continue
      const g = ctx.createLinearGradient(0, y, w, y)
      g.addColorStop(0, 'rgba(255,255,255,0)')
      g.addColorStop(0.5, `rgba(${primaryRgb}, ${alpha.toFixed(3)})`)
      g.addColorStop(1, 'rgba(255,255,255,0)')
      ctx.strokeStyle = g
      ctx.lineWidth = 1
      ctx.beginPath()
      ctx.moveTo(0, y)
      ctx.lineTo(w, y)
      ctx.stroke()
    }
    ctx.restore()

    // Helper to compute ribbon Y at X
    const ribbonY = (idx: number, x: number) => {
      const rb = ribbons[idx]
      return (
        h * rb.yFrac +
        Math.sin(x * rb.freq + t * rb.speed + idx * 1.4) * rb.amp +
        Math.cos(x * rb.freq * 0.55 - t * rb.speed * 0.65 + idx) * (rb.amp * 0.42)
      )
    }

    // 4. Flowing Multi-Layer Silk Lines across the Bottom
    ctx.save()
    ctx.globalCompositeOperation = 'screen'
    for (let i = 0; i < ribbons.length; i++) {
      const rb = ribbons[i]
      ctx.beginPath()
      for (let x = 0; x <= w; x += 14) {
        const y = ribbonY(i, x)
        if (x === 0) ctx.moveTo(x, y)
        else ctx.lineTo(x, y)
      }

      const lineGrad = ctx.createLinearGradient(0, 0, w, 0)
      lineGrad.addColorStop(0, `rgba(${primaryRgb}, 0)`)
      lineGrad.addColorStop(0.18, `rgba(${primaryRgb}, ${(rb.alpha * 0.7).toFixed(3)})`)
      lineGrad.addColorStop(0.5, `rgba(${brightRgb}, ${rb.alpha.toFixed(3)})`)
      lineGrad.addColorStop(0.82, `rgba(${primaryRgb}, ${(rb.alpha * 0.7).toFixed(3)})`)
      lineGrad.addColorStop(1, `rgba(${primaryRgb}, 0)`)
      ctx.strokeStyle = lineGrad
      ctx.lineWidth = rb.width
      ctx.stroke()

      // Soft downward aura fade beneath top ribbons
      if (rb.fill > 0) {
        ctx.lineTo(w, h)
        ctx.lineTo(0, h)
        ctx.closePath()
        const fillGrad = ctx.createLinearGradient(0, h * rb.yFrac - rb.amp, 0, h)
        fillGrad.addColorStop(0, `rgba(${primaryRgb}, ${rb.fill})`)
        fillGrad.addColorStop(1, 'rgba(0, 0, 0, 0)')
        ctx.fillStyle = fillGrad
        ctx.fill()
      }
    }

    // 5. Sliding Luminous Energy Streaks gliding smoothly left -> right
    for (let k = 0; k < tracers.length; k++) {
      const tr = tracers[k]
      const headFrac = ((t * tr.speed + tr.offset) % 1.35) - 0.18
      const tailFrac = headFrac - tr.len
      const startX = Math.max(0, tailFrac * w)
      const endX = Math.min(w, headFrac * w)
      if (endX <= startX + 4) continue

      ctx.beginPath()
      for (let x = startX; x <= endX; x += 6) {
        const y = ribbonY(tr.ribbonIdx, x)
        if (x === startX) ctx.moveTo(x, y)
        else ctx.lineTo(x, y)
      }
      const trGrad = ctx.createLinearGradient(startX, 0, endX, 0)
      trGrad.addColorStop(0, `rgba(${primaryRgb}, 0)`)
      trGrad.addColorStop(0.75, `rgba(${primaryRgb}, 0.65)`)
      trGrad.addColorStop(1, `rgba(${brightRgb}, 0.95)`)
      ctx.strokeStyle = trGrad
      ctx.lineWidth = 2.2
      ctx.lineCap = 'round'
      ctx.stroke()
    }
    ctx.restore()

    if (props.motionEnabled) {
      rafId = requestAnimationFrame(drawFrame)
    }
  }

  drawFrame()

  cleanup = () => {
    cancelAnimationFrame(rafId)
    window.removeEventListener('resize', resize)
  }
}

onMounted(() => {
  initScene()
})

watch(
  () => [props.motionEnabled, props.accent],
  () => {
    cleanup?.()
    initScene()
  },
)

onUnmounted(() => {
  cleanup?.()
})
</script>

<template>
  <Teleport to="body">
    <div class="ap-orbit-backdrop" aria-hidden="true">
      <canvas ref="canvasRef" class="ap-orbit-canvas"></canvas>
      <div class="ap-orbit-vignette"></div>
    </div>
  </Teleport>
</template>

<style scoped>
.ap-orbit-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  overflow: hidden;
  background: #090a0e;
}
.ap-orbit-canvas {
  display: block;
  width: 100%;
  height: 100%;
}
.ap-orbit-vignette {
  position: absolute;
  inset: 0;
  background: radial-gradient(ellipse 90% 70% at 50% 45%, transparent 45%, rgba(5, 6, 9, 0.52) 100%);
}
</style>
