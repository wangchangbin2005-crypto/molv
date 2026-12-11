<script setup lang="ts">
import { locale, setLocale } from './i18n'
</script>

<template>
  <div class="molu-lang-switch" role="group" aria-label="Language switch" data-no-i18n>
    <button
      type="button"
      class="molu-lang-opt"
      :class="{ active: locale === 'zh' }"
      :aria-pressed="locale === 'zh'"
      @click="setLocale('zh')"
    >
      中
    </button>
    <button
      type="button"
      class="molu-lang-opt"
      :class="{ active: locale === 'en' }"
      :aria-pressed="locale === 'en'"
      @click="setLocale('en')"
    >
      EN
    </button>
  </div>
</template>

<style scoped>
.molu-lang-switch {
  display: inline-flex;
  align-items: center;
  padding: 2px;
  border-radius: 999px;
  background: rgba(16, 18, 24, 0.82);
  border: 1px solid rgba(214, 184, 128, 0.28);
  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.45);
  gap: 2px;
  flex-shrink: 0;
}

.molu-lang-opt {
  appearance: none;
  border: none;
  background: transparent;
  color: rgba(226, 232, 240, 0.68);
  font-size: 11.5px;
  font-weight: 600;
  line-height: 1;
  padding: 5px 9px;
  border-radius: 999px;
  cursor: pointer;
  transition: color 0.18s ease, background-color 0.18s ease;
  letter-spacing: 0.02em;
}

.molu-lang-opt:hover {
  color: #f8fafc;
}

.molu-lang-opt.active {
  background: linear-gradient(135deg, rgba(228, 196, 134, 0.24), rgba(182, 144, 78, 0.2));
  color: #f6dca8;
  box-shadow: inset 0 0 0 1px rgba(232, 200, 140, 0.36);
}
</style>
