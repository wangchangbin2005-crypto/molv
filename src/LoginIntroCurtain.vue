<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

const emit = defineEmits<{ done: [] }>()
const canvasRef = ref<HTMLCanvasElement | null>(null)
let rafId = 0
let doneTimer: number | undefined

function finish() {
  if (doneTimer) {
    window.clearTimeout(doneTimer)
    doneTimer = undefined
  }
  if (rafId) {
    window.cancelAnimationFrame(rafId)
    rafId = 0
  }
  emit('done')
}

function onKeyDown(e: KeyboardEvent) {
  if (e.key === 'Escape' || e.key === ' ' || e.key === 'Enter') {
    e.preventDefault()
    finish()
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeyDown)

  const cv = canvasRef.value
  if (cv) {
    const ctx = cv.getContext('2d')
    if (ctx) {
      const dpr = window.devicePixelRatio || 1
      const W = window.innerWidth
      const H = window.innerHeight
      cv.width = W * dpr
      cv.height = H * dpr
      ctx.scale(dpr, dpr)
      const pts = Array.from({ length: 48 }, () => ({
        x: Math.random() * W,
        y: Math.random() * H,
        r: Math.random() * 1.6 + 0.5,
        vx: (Math.random() - 0.5) * 0.45,
        vy: -Math.random() * 0.55 - 0.15,
        a: Math.random() * 0.65 + 0.25,
      }))
      const start = performance.now()
      const draw = (now: number) => {
        const dt = now - start
        ctx.clearRect(0, 0, W, H)
        for (const p of pts) {
          p.x += p.vx
          p.y += p.vy
          const twinkle = 0.5 + 0.5 * Math.sin(now * 0.006 + p.x)
          ctx.beginPath()
          ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2)
          ctx.fillStyle = `rgba(246, 220, 166, ${(p.a * twinkle).toFixed(2)})`
          ctx.fill()
        }
        if (dt < 2250) rafId = window.requestAnimationFrame(draw)
      }
      rafId = window.requestAnimationFrame(draw)
    }
  }

  doneTimer = window.setTimeout(finish, 2380)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeyDown)
  if (doneTimer) window.clearTimeout(doneTimer)
  if (rafId) window.cancelAnimationFrame(rafId)
})
</script>

<template>
  <div class="mi-overlay" role="presentation" @click="finish">
    <div class="mi-curtain-top"><div class="mi-grid"></div></div>
    <div class="mi-curtain-bot"><div class="mi-grid"></div></div>

    <span class="mi-crosshair" style="top: 24px; left: 26px">+</span>
    <span class="mi-crosshair" style="top: 24px; right: 26px">+</span>
    <span class="mi-crosshair" style="bottom: 24px; left: 26px">+</span>
    <span class="mi-crosshair" style="bottom: 24px; right: 26px">+</span>

    <canvas ref="canvasRef" class="mi-sparks" aria-hidden="true"></canvas>

    <svg class="mi-beams" viewBox="0 0 1000 562" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="miArcGold" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stop-color="rgba(238,204,138,0)" />
          <stop offset="50%" stop-color="rgba(255,244,218,0.95)" />
          <stop offset="100%" stop-color="rgba(238,204,138,0)" />
        </linearGradient>
      </defs>
      <path class="mi-arc" d="M 0 60 Q 280 250 500 281" />
      <path class="mi-arc b2" d="M 1000 60 Q 720 250 500 281" />
      <path class="mi-arc b3" d="M 0 502 Q 280 312 500 281" />
      <path class="mi-arc b4" d="M 1000 502 Q 720 312 500 281" />
    </svg>

    <div class="mi-halo" aria-hidden="true"></div>
    <div class="mi-ring" aria-hidden="true"></div>

    <div class="mi-center">
      <div class="mi-logo-shell">
        <svg width="92" height="92" viewBox="0 0 84 84" fill="none" aria-hidden="true">
          <defs>
            <linearGradient id="miLogoGold" x1="10" y1="8" x2="74" y2="76" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="#fff4db" />
              <stop offset="50%" stop-color="#d4b274" />
              <stop offset="100%" stop-color="#876b3e" />
            </linearGradient>
          </defs>
          <rect class="mi-draw" x="2.5" y="2.5" width="79" height="79" rx="18" fill="#0d0e12" stroke="url(#miLogoGold)" stroke-width="3" />
          <path class="mi-draw d2" d="M22 58V27L42 43L62 27V58" stroke="url(#miLogoGold)" stroke-width="4.4" stroke-linecap="round" stroke-linejoin="round" />
          <path class="mi-draw d2" d="M42 43V62" stroke="#fff5de" stroke-width="4" stroke-linecap="round" />
          <path class="mi-draw d2" d="M22 27L42 19L62 27" stroke="rgba(242,216,164,0.62)" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </div>
      <div class="mi-titles">
        <div class="mi-brand">墨律</div>
        <div class="mi-sub">智能合同风控中枢</div>
      </div>
    </div>

    <div class="mi-blade-glow" aria-hidden="true"></div>
    <div class="mi-blade-core" aria-hidden="true"></div>
    <span class="mi-skip-hint">点击任意处跳过</span>
  </div>
</template>

<style scoped>
.mi-overlay {
  position: fixed;
  inset: 0;
  z-index: 90;
  overflow: hidden;
  cursor: pointer;
  user-select: none;
}

.mi-curtain-top,
.mi-curtain-bot {
  position: absolute;
  left: 0;
  right: 0;
  height: 50%;
  z-index: 2;
}

.mi-curtain-top {
  top: 0;
  background:
    radial-gradient(ellipse 64% 90% at 50% 100%, rgba(232, 200, 140, 0.09) 0%, transparent 70%),
    linear-gradient(180deg, #07080c 0%, #0d0f15 100%);
  border-bottom: 1px solid rgba(238, 208, 152, 0.34);
  box-shadow: 0 8px 32px rgba(238, 204, 138, 0.14);
  animation: miSplitUp 0.78s cubic-bezier(0.77, 0, 0.175, 1) 1.56s forwards;
}

.mi-curtain-bot {
  bottom: 0;
  background:
    radial-gradient(ellipse 64% 90% at 50% 0%, rgba(232, 200, 140, 0.09) 0%, transparent 70%),
    linear-gradient(0deg, #07080c 0%, #0d0f15 100%);
  border-top: 1px solid rgba(238, 208, 152, 0.34);
  box-shadow: 0 -8px 32px rgba(238, 204, 138, 0.14);
  animation: miSplitDown 0.78s cubic-bezier(0.77, 0, 0.175, 1) 1.56s forwards;
}

.mi-grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(232, 204, 152, 0.04) 1px, transparent 1px),
    linear-gradient(90deg, rgba(232, 204, 152, 0.04) 1px, transparent 1px);
  background-size: 52px 52px;
  mask-image: radial-gradient(ellipse 70% 70% at 50% 50%, #000 10%, transparent 80%);
  -webkit-mask-image: radial-gradient(ellipse 70% 70% at 50% 50%, #000 10%, transparent 80%);
}

.mi-crosshair {
  position: absolute;
  width: 16px;
  height: 16px;
  color: rgba(232, 204, 152, 0.42);
  font-size: 14px;
  line-height: 1;
  display: grid;
  place-items: center;
  z-index: 4;
  animation: miFadeOut 0.35s ease 1.48s forwards;
}

.mi-sparks {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  z-index: 3;
  pointer-events: none;
  animation: miFadeOut 0.45s ease 1.65s forwards;
}

.mi-beams {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  z-index: 3;
  pointer-events: none;
  animation: miFadeOut 0.35s ease 1.45s forwards;
}

.mi-arc {
  fill: none;
  stroke: url(#miArcGold);
  stroke-width: 1.5;
  stroke-linecap: round;
  stroke-dasharray: 120 800;
  stroke-dashoffset: 480;
  animation: miBeamRush 0.82s cubic-bezier(0.22, 1, 0.36, 1) forwards;
}

.mi-arc.b2 { animation-delay: 0.08s; }
.mi-arc.b3 { animation-delay: 0.14s; }
.mi-arc.b4 { animation-delay: 0.18s; }

.mi-halo {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 380px;
  height: 380px;
  border-radius: 50%;
  transform: translate(-50%, -50%) scale(0.6);
  background: radial-gradient(circle, rgba(238, 204, 138, 0.26) 0%, rgba(238, 204, 138, 0.06) 45%, transparent 72%);
  opacity: 0;
  z-index: 3;
  pointer-events: none;
  animation: miHalo 1.4s ease 0.25s forwards;
}

.mi-ring {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 100px;
  height: 100px;
  border-radius: 50%;
  transform: translate(-50%, -50%) scale(0.3);
  border: 1.5px solid rgba(246, 222, 172, 0.85);
  box-shadow: 0 0 36px rgba(242, 206, 134, 0.55), inset 0 0 24px rgba(242, 206, 134, 0.3);
  opacity: 0;
  z-index: 4;
  pointer-events: none;
  animation: miRingBurst 0.85s cubic-bezier(0.16, 1, 0.3, 1) 0.28s forwards;
}

.mi-center {
  position: absolute;
  inset: 0;
  z-index: 5;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 18px;
  pointer-events: none;
  animation: miBrandExit 0.34s cubic-bezier(0.55, 0, 1, 0.45) 1.38s forwards;
}

.mi-logo-shell {
  filter: drop-shadow(0 0 24px rgba(238, 204, 138, 0.38));
  animation: miLogoPop 0.72s cubic-bezier(0.22, 1, 0.36, 1) 0.2s backwards;
}

.mi-draw {
  stroke-dasharray: 340;
  stroke-dashoffset: 340;
  animation: miLaserDraw 0.78s cubic-bezier(0.22, 1, 0.36, 1) 0.22s forwards;
}

.mi-draw.d2 { animation-delay: 0.38s; }

.mi-titles {
  text-align: center;
}

.mi-brand {
  font-size: 42px;
  font-weight: 750;
  letter-spacing: 0.44em;
  padding-left: 0.44em;
  opacity: 0;
  filter: blur(14px);
  background: linear-gradient(115deg, #c2ac84 0%, #c2ac84 40%, #ffffff 50%, #c2ac84 60%, #c2ac84 100%);
  background-size: 300% 100%;
  background-position: 100% 0;
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  animation:
    miTitleResolve 0.65s cubic-bezier(0.22, 1, 0.36, 1) 0.56s forwards,
    miTitleSheen 0.85s ease-in-out 0.78s forwards;
}

.mi-sub {
  margin-top: 8px;
  font-size: 13px;
  letter-spacing: 0.32em;
  padding-left: 0.32em;
  color: rgba(232, 208, 162, 0.86);
  opacity: 0;
  transform: translateY(8px);
  animation: miSubFade 0.5s cubic-bezier(0.22, 1, 0.36, 1) 0.76s forwards;
}

.mi-blade-core {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 0;
  height: 2.5px;
  transform: translate(-50%, -50%);
  z-index: 6;
  pointer-events: none;
  background: linear-gradient(90deg, transparent 0%, #e8c47c 15%, #ffffff 50%, #e8c47c 85%, transparent 100%);
  box-shadow:
    0 0 16px 2px rgba(255, 246, 224, 0.9),
    0 0 48px 10px rgba(236, 198, 124, 0.65);
  animation: miBladeSlash 0.48s cubic-bezier(0.16, 1, 0.3, 1) 1.24s forwards, miFadeOut 0.28s ease 1.72s forwards;
}

.mi-blade-glow {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 0;
  height: 96px;
  transform: translate(-50%, -50%);
  z-index: 5;
  pointer-events: none;
  background: radial-gradient(ellipse 50% 50% at 50% 50%, rgba(246, 214, 148, 0.42) 0%, transparent 72%);
  animation: miBladeSlash 0.52s cubic-bezier(0.16, 1, 0.3, 1) 1.24s forwards, miFadeOut 0.35s ease 1.70s forwards;
}

.mi-skip-hint {
  position: absolute;
  bottom: 24px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 6;
  font-size: 11.5px;
  letter-spacing: 0.12em;
  color: rgba(255, 255, 255, 0.34);
  animation: miFadeOut 0.3s ease 1.48s forwards;
}

@keyframes miBeamRush {
  0% { stroke-dashoffset: 520; opacity: 0; }
  30% { opacity: 0.95; }
  100% { stroke-dashoffset: -120; opacity: 0; }
}
@keyframes miHalo {
  0% { opacity: 0; transform: translate(-50%, -50%) scale(0.5); }
  45% { opacity: 1; transform: translate(-50%, -50%) scale(1.1); }
  100% { opacity: 0; transform: translate(-50%, -50%) scale(1.5); }
}
@keyframes miRingBurst {
  0% { opacity: 0; transform: translate(-50%, -50%) scale(0.25); }
  30% { opacity: 1; }
  100% { opacity: 0; transform: translate(-50%, -50%) scale(3.4); }
}
@keyframes miLogoPop {
  from { opacity: 0; transform: scale(0.84); }
  to { opacity: 1; transform: scale(1); }
}
@keyframes miLaserDraw { to { stroke-dashoffset: 0; } }
@keyframes miTitleResolve {
  to { opacity: 1; filter: blur(0); letter-spacing: 0.26em; padding-left: 0.26em; }
}
@keyframes miTitleSheen {
  0% { background-position: 100% 0; }
  100% { background-position: 0% 0; }
}
@keyframes miSubFade { to { opacity: 1; transform: translateY(0); } }
@keyframes miBrandExit { to { opacity: 0; transform: scale(1.08); filter: blur(6px); } }
@keyframes miBladeSlash {
  from { width: 0; opacity: 0.5; }
  to { width: 108%; opacity: 1; }
}
@keyframes miSplitUp { to { transform: translateY(-104%); } }
@keyframes miSplitDown { to { transform: translateY(104%); } }
@keyframes miFadeOut { to { opacity: 0; } }
</style>
