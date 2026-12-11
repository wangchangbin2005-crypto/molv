<script setup lang="ts">
withDefaults(defineProps<{ size?: number }>(), { size: 28 })
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 84 84"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    class="molu-logo-svg"
    aria-hidden="true"
  >
    <defs>
      <linearGradient id="moluGoldGrad" x1="12" y1="8" x2="72" y2="76" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stop-color="#f7ebd2" />
        <stop offset="52%" stop-color="#caa970" />
        <stop offset="100%" stop-color="#856a3f" />
      </linearGradient>
    </defs>
    <rect x="2.5" y="2.5" width="79" height="79" rx="18" fill="#0d0e12" stroke="url(#moluGoldGrad)" stroke-width="3" />
    <path d="M22 58V27L42 43L62 27V58" stroke="url(#moluGoldGrad)" stroke-width="4.4" stroke-linecap="round" stroke-linejoin="round" />
    <path d="M42 43V62" stroke="#f7ebd2" stroke-width="4" stroke-linecap="round" />
    <path d="M22 27L42 19L62 27" stroke="rgba(232,206,158,0.48)" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" />
  </svg>
</template>

<style scoped>
.molu-logo-svg {
  display: block;
  flex: none;
}
</style>
