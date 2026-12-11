<script setup lang="ts">
import type {PolicySource} from './types'
defineProps<{sources:PolicySource[]}>()
</script>
<template>
  <section v-if="sources.length" class="policy-cites" aria-label="引用的公司制度">
    <strong>公司制度依据</strong>
    <details v-for="s in sources" :key="s.id"><summary>{{s.title}} · {{s.section}} <small>{{s.version}}</small></summary><blockquote>{{s.body}}</blockquote><small v-if="s.applicability">{{s.applicability}}</small></details>
  </section>
</template>
<style scoped>
.policy-cites{padding:12px 15px;margin:10px 0 14px;border:1px solid #cfe0d2;border-left:3.5px solid #2d6f56;border-radius:10px;background:linear-gradient(135deg,#f4f9f4 0%,#edf5ef 100%);font-size:13px;box-shadow:0 2px 6px rgba(20,56,43,.04)}
.policy-cites strong{display:inline-flex;align-items:center;gap:6px;color:#1b523c;font-size:12.5px;letter-spacing:.04em}
.policy-cites details{margin:7px 0 0;padding-top:6px;border-top:1px dashed rgba(68,112,89,.22)}
.policy-cites details:first-of-type{border-top:0;padding-top:2px}
.policy-cites summary{cursor:pointer;font-weight:600;color:#244b3b}
.policy-cites small{color:#556b60}
.policy-cites blockquote{margin:7px 0;padding:8px 12px;border-left:2.5px solid #94b39f;border-radius:0 6px 6px 0;background:rgba(255,255,255,.78);line-height:1.68;white-space:pre-wrap;color:#2a4238}
</style>
