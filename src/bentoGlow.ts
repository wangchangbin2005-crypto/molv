import type { Directive } from 'vue'

type CleanupEl = HTMLElement & { __fxCleanup?: () => void }

/**
 * Aceternity Glowing Effect + React Bits Magic Bento proximity border glow directive.
 * Attach `v-bento-glow` to a grid/container holding `.fx-glow-card` elements
 * (or directly to a `.fx-glow-card` element). Zero 3D tilt, zero layout shift.
 */
export const bentoGlowDirective: Directive<CleanupEl> = {
  mounted(el) {
    let raf = 0
    let lastX = 0
    let lastY = 0

    const getTargets = () => {
      const found = Array.from(el.querySelectorAll<HTMLElement>('.fx-glow-card'))
      return found.length ? found : [el]
    }

    const update = () => {
      raf = 0
      const targets = getTargets()
      for (const card of targets) {
        const r = card.getBoundingClientRect()
        const x = lastX - r.left
        const y = lastY - r.top
        card.style.setProperty('--fx-mx', x + 'px')
        card.style.setProperty('--fx-my', y + 'px')
        card.style.setProperty('--fx-go', '1')
      }
    }

    const onMove = (e: PointerEvent) => {
      lastX = e.clientX
      lastY = e.clientY
      if (!raf) raf = window.requestAnimationFrame(update)
    }

    const onLeave = () => {
      if (raf) {
        window.cancelAnimationFrame(raf)
        raf = 0
      }
      for (const card of getTargets()) {
        card.style.setProperty('--fx-go', '0')
      }
    }

    el.addEventListener('pointermove', onMove, { passive: true })
    el.addEventListener('pointerleave', onLeave, { passive: true })
    el.__fxCleanup = () => {
      if (raf) window.cancelAnimationFrame(raf)
      el.removeEventListener('pointermove', onMove)
      el.removeEventListener('pointerleave', onLeave)
    }
  },
  unmounted(el) {
    el.__fxCleanup?.()
    delete el.__fxCleanup
  },
}

/**
 * Spotlight horizontal sweep tracker for high-density table / archive rows.
 * Attach `v-row-spot` to a table or list container holding `.fx-spot-row` elements.
 */
export const rowSpotDirective: Directive<CleanupEl> = {
  mounted(el) {
    const onMove = (e: PointerEvent) => {
      const target = (e.target as HTMLElement | null)?.closest<HTMLElement>('.fx-spot-row')
      if (!target || !el.contains(target)) return
      const r = target.getBoundingClientRect()
      target.style.setProperty('--fx-rx', e.clientX - r.left + 'px')
    }
    el.addEventListener('pointermove', onMove, { passive: true })
    el.__fxCleanup = () => {
      el.removeEventListener('pointermove', onMove)
    }
  },
  unmounted(el) {
    el.__fxCleanup?.()
    delete el.__fxCleanup
  },
}
