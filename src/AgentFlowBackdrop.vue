<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

const canvasRef = ref<HTMLCanvasElement | null>(null)
let rafId = 0

onMounted(() => {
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

  /* Subtle AI neural constellation nodes */
  const nodes = Array.from({ length: 34 }, (_, i) => ({
    x: ((i * 73 + 19) % 100) / 100,
    y: ((i * 41 + 11) % 100) / 100,
    vx: (((i % 7) - 3) * 0.000045) || 0.00003,
    vy: (((i % 5) - 2) * 0.00004) || -0.000025,
    r: 1.1 + (i % 3) * 0.55,
    phase: i * 0.85,
  }))

  /* 5 layered champagne-gold & warm amber silk light waves */
  const waves = [
    { yBase: 0.72, amp: 56, freq: 0.0017, speed: 0.36, color: 'rgba(245, 166, 35, 0.24)', width: 2.0 },
    { yBase: 0.76, amp: 44, freq: 0.0022, speed: -0.28, color: 'rgba(253, 214, 132, 0.30)', width: 1.4 },
    { yBase: 0.81, amp: 64, freq: 0.0014, speed: 0.22, color: 'rgba(234, 138, 14, 0.20)', width: 2.4 },
    { yBase: 0.66, amp: 38, freq: 0.0025, speed: 0.31, color: 'rgba(255, 226, 164, 0.16)', width: 1.1 },
    { yBase: 0.86, amp: 50, freq: 0.0019, speed: -0.24, color: 'rgba(248, 196, 86, 0.22)', width: 1.6 },
  ]

  let t = 0
  const draw = () => {
    t += 0.011

    /* 1. Rich Warm-Charcoal Obsidian Studio Base (Bright Enough to Feel Alive, Never Pitch Black) */
    const baseGrad = ctx.createLinearGradient(0, 0, w * 0.35, h)
    baseGrad.addColorStop(0, '#1c1d23')
    baseGrad.addColorStop(0.5, '#16171d')
    baseGrad.addColorStop(1, '#121318')
    ctx.fillStyle = baseGrad
    ctx.fillRect(0, 0, w, h)

    /* 2. Soft Breathing Champagne-Amber Studio Auras */
    const pulse = 0.5 + 0.5 * Math.sin(t * 0.55)
    const aura1 = ctx.createRadialGradient(
      w * (0.20 + 0.04 * Math.sin(t * 0.3)),
      h * (0.76 + 0.03 * Math.cos(t * 0.25)),
      20,
      w * 0.22,
      h * 0.78,
      Math.max(w, h) * 0.52,
    )
    aura1.addColorStop(0, `rgba(245, 166, 35, ${(0.18 + pulse * 0.06).toFixed(3)})`)
    aura1.addColorStop(0.45, `rgba(218, 132, 28, ${(0.07 + pulse * 0.03).toFixed(3)})`)
    aura1.addColorStop(1, 'rgba(0, 0, 0, 0)')
    ctx.fillStyle = aura1
    ctx.fillRect(0, 0, w, h)

    const aura2 = ctx.createRadialGradient(
      w * (0.84 - 0.03 * Math.cos(t * 0.28)),
      h * 0.22,
      10,
      w * 0.84,
      h * 0.22,
      Math.max(w, h) * 0.44,
    )
    aura2.addColorStop(0, `rgba(252, 206, 118, ${(0.11 + (1 - pulse) * 0.04).toFixed(3)})`)
    aura2.addColorStop(0.5, 'rgba(130, 146, 180, 0.05)')
    aura2.addColorStop(1, 'rgba(0, 0, 0, 0)')
    ctx.fillStyle = aura2
    ctx.fillRect(0, 0, w, h)

    /* 3. Flowing Golden-Silk AI Light Ribbons */
    ctx.save()
    ctx.globalCompositeOperation = 'screen'
    for (let wi = 0; wi < waves.length; wi++) {
      const wv = waves[wi]
      const yCenter = h * wv.yBase

      /* Soft luminous ribbon fill beneath each silk filament */
      ctx.beginPath()
      for (let x = 0; x <= w; x += 18) {
        const y =
          yCenter +
          Math.sin(x * wv.freq + t * wv.speed + wi * 1.3) * wv.amp +
          Math.cos(x * wv.freq * 0.55 - t * wv.speed * 0.7 + wi) * (wv.amp * 0.42)
        if (x === 0) ctx.moveTo(x, y)
        else ctx.lineTo(x, y)
      }
      ctx.lineWidth = wv.width
      ctx.strokeStyle = wv.color
      ctx.stroke()

      /* Soft downward glow gradient under first 2 primary waves */
      if (wi < 2) {
        ctx.lineTo(w, h)
        ctx.lineTo(0, h)
        ctx.closePath()
        const fillGrad = ctx.createLinearGradient(0, yCenter - wv.amp, 0, h)
        fillGrad.addColorStop(0, wi === 0 ? 'rgba(245, 166, 35, 0.09)' : 'rgba(253, 214, 132, 0.06)')
        fillGrad.addColorStop(1, 'rgba(245, 166, 35, 0)')
        ctx.fillStyle = fillGrad
        ctx.fill()
      }
    }

    /* 4. Living AI Agent Neural Constellation (Fine Gold Nodes + Filaments) */
    for (const n of nodes) {
      n.x = (n.x + n.vx + 1) % 1
      n.y = (n.y + n.vy + 1) % 1
    }

    const maxDist = Math.min(180, w * 0.14)
    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i]
      const ax = a.x * w
      const ay = a.y * h
      for (let j = i + 1; j < nodes.length; j++) {
        const b = nodes[j]
        const bx = b.x * w
        const by = b.y * h
        const d = Math.hypot(ax - bx, ay - by)
        if (d < maxDist) {
          const alpha = (1 - d / maxDist) * 0.16
          ctx.beginPath()
          ctx.moveTo(ax, ay)
          ctx.lineTo(bx, by)
          ctx.strokeStyle = `rgba(252, 211, 136, ${alpha.toFixed(3)})`
          ctx.lineWidth = 0.8
          ctx.stroke()
        }
      }
    }

    for (const n of nodes) {
      const alpha = 0.25 + 0.42 * (0.5 + 0.5 * Math.sin(t * 1.6 + n.phase))
      ctx.beginPath()
      ctx.arc(n.x * w, n.y * h, n.r, 0, Math.PI * 2)
      ctx.fillStyle = `rgba(255, 228, 168, ${alpha.toFixed(3)})`
      ctx.fill()
    }
    ctx.restore()

    rafId = requestAnimationFrame(draw)
  }

  rafId = requestAnimationFrame(draw)

  onUnmounted(() => {
    window.removeEventListener('resize', resize)
    cancelAnimationFrame(rafId)
  })
})
</script>

<template>
  <Teleport to="body">
    <div class="af-backdrop" aria-hidden="true">
      <canvas ref="canvasRef" class="af-canvas"></canvas>
      <div class="af-micro-grid"></div>
    </div>
  </Teleport>
</template>

<style scoped>
.af-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  overflow: hidden;
  background: #16171d;
}
.af-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: block;
}
.af-micro-grid {
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgba(255, 255, 255, 0.045) 1px, transparent 1px);
  background-size: 28px 28px;
  mask-image: radial-gradient(ellipse 90% 85% at 50% 45%, rgba(0, 0, 0, 0.65) 0%, transparent 90%);
  -webkit-mask-image: radial-gradient(ellipse 90% 85% at 50% 45%, rgba(0, 0, 0, 0.65) 0%, transparent 90%);
}
</style>
