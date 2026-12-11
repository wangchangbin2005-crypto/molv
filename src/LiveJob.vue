<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import type { Job } from './types'

const props = defineProps<{ job: Job; compact?: boolean }>()
const emit = defineEmits<{ finished: []; checkpoint: [rows: NonNullable<Progress['checkpoint']>] }>()

type Progress = {
  status: string
  text?: string
  total?: number
  completed?: number
  checkpoint?: Record<string, { quote: string; issue: string; text: string }>
}

const progress = ref<Progress | null>(null)
const reconnecting = ref(false)
const elapsedSec = ref(0)
let timerId: number | undefined

const completed = computed(() => Object.entries(progress.value?.checkpoint || {}).filter(([, row]) => row.issue))
const isActive = computed(() => ['queued', 'running'].includes(progress.value?.status || props.job.status))
const isFailed = computed(() => (progress.value?.status || props.job.status) === 'failed')
const pct = computed(() => {
  if (!progress.value?.total) return 0
  return Math.max(0, Math.min(100, Math.round(((progress.value.completed || 0) / progress.value.total) * 100)))
})

const statusText = computed(() => {
  if (reconnecting.value) return '正在恢复实时连接…'
  if (progress.value?.total) return `已核对 ${progress.value.completed || 0} / ${progress.value.total} 条`
  if (props.job.status === 'queued') return '已入队，等待智能体开始处理'
  if (isFailed.value) return '本次生成已停止'
  return '智能体正在深度读取与核验材料…'
})

function stopTimer() {
  if (timerId !== undefined) {
    window.clearInterval(timerId)
    timerId = undefined
  }
}

watch(
  () => [props.job.id, props.job.status],
  (_, __, onCleanup) => {
    progress.value = null
    reconnecting.value = false
    elapsedSec.value = 0
    stopTimer()

    if (!['queued', 'running', 'failed'].includes(props.job.status)) return

    if (['queued', 'running'].includes(props.job.status)) {
      const started = Date.now()
      timerId = window.setInterval(() => {
        elapsedSec.value = (Date.now() - started) / 1000
      }, 100)
    }

    const stream = new EventSource('/api/jobs/' + encodeURIComponent(props.job.id) + '/stream')
    stream.onmessage = event => {
      const next = JSON.parse(event.data) as Progress
      if (next.checkpoint) emit('checkpoint', next.checkpoint)
      progress.value = next
      reconnecting.value = false
      if (!['running', 'queued'].includes(next.status)) {
        stopTimer()
        stream.close()
        if (next.status !== props.job.status) emit('finished')
      }
    }
    stream.onerror = () => {
      reconnecting.value = true
    }
    onCleanup(() => {
      stopTimer()
      stream.close()
    })
  },
  { immediate: true },
)

onUnmounted(stopTimer)
</script>

<template>
  <div class="lj-shell" :class="{ active: isActive, failed: isFailed, compact }">
    <div v-if="isActive" class="lj-top-beam" aria-hidden="true"></div>

    <!-- Header Row: Libraries.dev AI Thinking Orb + Status + Live Elapsed Timer -->
    <div v-if="!compact || !isFailed" class="lj-head" role="status">
      <span class="lj-orb" :class="{ active: isActive, failed: isFailed }" aria-hidden="true">
        <i class="lj-orb-ring"></i>
        <i class="lj-orb-core"></i>
      </span>

      <span class="lj-status-text" :class="{ shimmer: isActive }">{{ statusText }}</span>

      <span v-if="progress?.total" class="lj-pct">{{ pct }}%</span>
      <time v-if="isActive && elapsedSec > 0" class="lj-timer">{{ elapsedSec.toFixed(1) }}s</time>
    </div>

    <!-- Determinate or Indeterminate Hairline Progress Track -->
    <div v-if="isActive" class="lj-track" aria-hidden="true">
      <div v-if="progress?.total" class="lj-bar" :style="{ width: pct + '%' }"></div>
      <div v-else class="lj-bar indeterminate"></div>
    </div>

    <!-- BoardUI Task List: Streaming Completed Clause Findings -->
    <div v-if="!compact && completed.length" class="lj-clauses">
      <div v-for="[id, row] in completed" :key="id" class="lj-clause-row">
        <div class="lj-clause-head">
          <span class="lj-clause-tag">第 {{ id }} 条</span>
          <strong>{{ row.issue }}</strong>
        </div>
        <p v-if="row.text">{{ row.text }}</p>
      </div>
    </div>

    <!-- Live Model Stream Preview -->
    <p v-if="progress?.text && !(compact && isFailed)" class="lj-preview">{{ progress.text }}</p>
  </div>
</template>

<style scoped>
@keyframes ljSweep {
  0% {
    transform: translateX(-100%);
  }
  100% {
    transform: translateX(260%);
  }
}

@keyframes ljOrbSpin {
  to {
    transform: rotate(360deg);
  }
}

@keyframes ljOrbBreathe {
  0%,
  100% {
    opacity: 0.72;
    transform: scale(0.92);
  }
  50% {
    opacity: 1;
    transform: scale(1.08);
  }
}

@keyframes ljShimmer {
  0% {
    background-position: 180% 0;
  }
  100% {
    background-position: -80% 0;
  }
}

.lj-shell {
  position: relative;
  overflow: hidden;
  border-radius: 12px;
  background: #14161c;
  border: 1px solid rgba(255, 255, 255, 0.08);
  padding: 12px 15px;
  display: grid;
  gap: 10px;
}
.lj-shell.active {
  border-color: rgba(245, 184, 78, 0.24);
}
.lj-shell.failed {
  border-color: rgba(248, 113, 113, 0.28);
  background: rgba(46, 18, 22, 0.45);
}

/* Libraries.dev Subtle Top Perimeter Beam */
.lj-top-beam {
  position: absolute;
  top: 0;
  left: 0;
  width: 38%;
  height: 1.5px;
  background: linear-gradient(90deg, transparent, rgba(245, 184, 78, 0.85), rgba(110, 231, 183, 0.75), transparent);
  animation: ljSweep 2.4s cubic-bezier(0.4, 0, 0.2, 1) infinite;
  pointer-events: none;
}

.lj-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* Libraries.dev AI Thinking Orb */
.lj-orb {
  position: relative;
  width: 18px;
  height: 18px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.lj-orb-ring {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  border: 1.5px solid rgba(255, 255, 255, 0.14);
}
.lj-orb.active .lj-orb-ring {
  border-color: rgba(245, 184, 78, 0.22);
  border-top-color: #f8c85c;
  border-right-color: #34d399;
  animation: ljOrbSpin 1.3s linear infinite;
}
.lj-orb.failed .lj-orb-ring {
  border-color: rgba(248, 113, 113, 0.48);
}
.lj-orb-core {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #34d399;
}
.lj-orb.active .lj-orb-core {
  background: #f8c85c;
  box-shadow: 0 0 10px rgba(245, 184, 78, 0.75);
  animation: ljOrbBreathe 1.8s ease-in-out infinite;
}
.lj-orb.failed .lj-orb-core {
  background: #f87171;
}

.lj-status-text {
  font-size: 13px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.88);
  flex: 1;
  min-width: 0;
}
.lj-status-text.shimmer {
  background: linear-gradient(90deg, rgba(255, 255, 255, 0.72) 0%, #fde6a4 45%, rgba(255, 255, 255, 0.72) 90%);
  background-size: 220% 100%;
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  animation: ljShimmer 2.8s linear infinite;
}
.lj-pct,
.lj-timer {
  font: 600 11.5px/1 ui-monospace, Consolas, monospace;
  font-variant-numeric: tabular-nums;
  color: rgba(255, 255, 255, 0.48);
  white-space: nowrap;
}
.lj-pct {
  color: #fde09b;
}

.lj-track {
  position: relative;
  height: 3px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.06);
  overflow: hidden;
}
.lj-bar {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #e08d16, #f8c85c, #34d399);
  transition: width 0.28s ease;
}
.lj-bar.indeterminate {
  width: 36%;
  animation: ljSweep 1.8s ease-in-out infinite;
}

/* Hairline Streaming Clause Results */
.lj-clauses {
  border-top: 1px solid rgba(255, 255, 255, 0.065);
  padding-top: 6px;
  display: grid;
}
.lj-clause-row {
  padding: 9px 2px;
  display: grid;
  gap: 4px;
}
.lj-clause-row + .lj-clause-row {
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}
.lj-clause-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.lj-clause-tag {
  padding: 2px 7px;
  border-radius: 5px;
  background: rgba(245, 176, 56, 0.12);
  border: 1px solid rgba(245, 176, 56, 0.28);
  font: 600 11px/1.2 ui-monospace, Consolas, monospace;
  color: #f8d486;
}
.lj-clause-head strong {
  font-size: 13px;
  font-weight: 600;
  color: #ffffff;
}
.lj-clause-row p {
  margin: 0;
  white-space: pre-wrap;
  font-size: 12.5px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.66);
}

.lj-preview {
  margin: 0;
  padding: 10px 12px;
  border-radius: 8px;
  background: #0c0d11;
  border: 1px solid rgba(255, 255, 255, 0.06);
  font: 12px/1.65 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.72);
  white-space: pre-wrap;
  max-height: 160px;
  overflow-y: auto;
}
</style>
