<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ApprovalOrbitBackdrop from './ApprovalOrbitBackdrop.vue'
import { locale } from './i18n'
import type { Contract, Job, Obligation } from './types'
import { stateLabel, taskState } from './fulfillmentState'

const props = defineProps<{ contracts: Contract[]; jobs: Job[]; page: string; busy: boolean }>()
const emit = defineEmits<{ open: [c: Contract, focus: string]; refresh: [] }>()

const query = ref('')
const filter = ref('')
const viewMode = ref<'list' | 'timeline' | 'calendar'>('list')
const urgencyFilter = ref<'' | 'today' | 'soon' | 'overdue' | 'candidate' | 'confirmed'>('')
const calendarCursor = ref(new Date())

watch(
  () => props.page,
  () => {
    query.value = ''
    filter.value = ''
    urgencyFilter.value = ''
  },
)

function parseIsoDate(raw?: string): Date | null {
  if (!raw) return null
  const m = raw.match(/(\d{4})-(\d{1,2})-(\d{1,2})/)
  if (!m) return null
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
  return Number.isNaN(d.getTime()) ? null : d
}

function daysFromToday(raw?: string): number | null {
  const d = parseIsoDate(raw)
  if (!d) return null
  const now = new Date()
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  return Math.round((d.getTime() - today.getTime()) / 86400000)
}

function parentLabel(c: Contract, item: Obligation): string {
  if (!item.after) return ''
  const p = c.obligations.find(o => o.id === item.after)
  return p ? p.kind : item.after
}

const signed = computed(() => props.contracts.filter(c => c.status === 'signed'))
const archived = computed(() => props.contracts.filter(c => c.status === 'archived'))

const priority: Record<string, number> = { overdue: 0, rectifying: 1, rechecking: 1, ready: 1, candidate: 2, blocked: 3, done: 4 }
const tasks = computed(() =>
  signed.value
    .flatMap(c => c.obligations.map(item => ({ c, item, state: taskState(item) })))
    .sort((a, b) => (priority[a.state] ?? 9) - (priority[b.state] ?? 9) || (a.item.deadline || '9999').localeCompare(b.item.deadline || '9999')),
)

function matches(c: Contract, extra = '') {
  const q = query.value.trim().toLowerCase()
  if (!q) return true
  return [c.title, c.id, c.party, extra].join(' ').toLowerCase().includes(q)
}

const entries = computed(() =>
  tasks.value.filter(({ c, item, state }) => {
    if (!matches(c, item.kind)) return false
    if (filter.value) {
      if (filter.value === '__active__') {
        if (!['ready', 'rectifying', 'rechecking'].includes(state)) return false
      } else if (state !== filter.value) return false
    }
    if (urgencyFilter.value === 'overdue') return state === 'overdue'
    if (urgencyFilter.value === 'candidate') return state === 'candidate'
    if (urgencyFilter.value === 'confirmed') return state !== 'candidate'
    if (urgencyFilter.value === 'today') {
      const diff = daysFromToday(item.deadline || item.due)
      return state !== 'done' && diff !== null && diff === 0
    }
    if (urgencyFilter.value === 'soon') {
      const diff = daysFromToday(item.deadline || item.due)
      return state !== 'done' && diff !== null && diff >= 0 && diff <= 7
    }
    return true
  }),
)

const todayCount = computed(() => tasks.value.filter(t => t.state !== 'done' && daysFromToday(t.item.deadline || t.item.due) === 0).length)
const soonCount = computed(() => tasks.value.filter(t => {
  const diff = daysFromToday(t.item.deadline || t.item.due)
  return t.state !== 'done' && diff !== null && diff >= 0 && diff <= 7
}).length)
const candidateCount = computed(() => tasks.value.filter(t => t.state === 'candidate').length)

/* Timeline / Gantt Grouped by Contract */
const timelineGroups = computed(() => {
  const map = new Map<string, { contract: Contract; items: { c: Contract; item: Obligation; state: string; startPct: number; widthPct: number; depName: string; dateLabel: string }[] }>()
  for (const row of entries.value) {
    if (!map.has(row.c.id)) map.set(row.c.id, { contract: row.c, items: [] })
    map.get(row.c.id)!.items.push({
      ...row,
      startPct: 0,
      widthPct: 24,
      depName: parentLabel(row.c, row.item),
      dateLabel: row.item.deadline || row.item.due || (locale.value === 'en' ? 'Condition-triggered' : '条件触发'),
    })
  }
  const allDates = entries.value.map(r => parseIsoDate(r.item.deadline || r.item.due)?.getTime()).filter((x): x is number => Boolean(x))
  const minTs = allDates.length ? Math.min(...allDates) - 5 * 86400000 : Date.now()
  const maxTs = allDates.length ? Math.max(...allDates) + 10 * 86400000 : Date.now() + 45 * 86400000
  const span = Math.max(maxTs - minTs, 14 * 86400000)

  for (const group of map.values()) {
    const n = Math.max(group.items.length, 1)
    group.items.forEach((it, idx) => {
      const ts = parseIsoDate(it.item.deadline || it.item.due)?.getTime()
      if (ts) {
        const endPct = Math.min(96, Math.max(16, ((ts - minTs) / span) * 100))
        const w = Math.min(26, Math.max(14, 100 / Math.max(n, 3)))
        it.widthPct = w
        it.startPct = Math.max(2, endPct - w)
      } else {
        const step = Math.min(72 / n, 18)
        it.startPct = Math.min(74, 4 + idx * step)
        it.widthPct = 22
      }
    })
  }
  return Array.from(map.values())
})

const timelineAxisTicks = computed(() => {
  const allDates = entries.value.map(r => parseIsoDate(r.item.deadline || r.item.due)?.getTime()).filter((x): x is number => Boolean(x))
  const minTs = allDates.length ? Math.min(...allDates) - 5 * 86400000 : Date.now()
  const maxTs = allDates.length ? Math.max(...allDates) + 10 * 86400000 : Date.now() + 45 * 86400000
  const span = Math.max(maxTs - minTs, 14 * 86400000)
  return [0, 0.25, 0.5, 0.75, 1].map(ratio => {
    const d = new Date(minTs + span * ratio)
    return `${d.getMonth() + 1}/${d.getDate()}`
  })
})

/* Calendar View */
const calendarTitle = computed(() => {
  const y = calendarCursor.value.getFullYear()
  const m = calendarCursor.value.getMonth() + 1
  return locale.value === 'en' ? `${y}-${String(m).padStart(2, '0')}` : `${y} 年 ${m} 月`
})

const calendarWeekdays = computed(() =>
  locale.value === 'en' ? ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'] : ['周一', '周二', '周三', '周四', '周五', '周六', '周日'],
)

function shiftCalendarMonth(delta: number) {
  const d = calendarCursor.value
  calendarCursor.value = new Date(d.getFullYear(), d.getMonth() + delta, 1)
}

const calendarCells = computed(() => {
  const y = calendarCursor.value.getFullYear()
  const m = calendarCursor.value.getMonth()
  const first = new Date(y, m, 1)
  const offset = (first.getDay() + 6) % 7
  const start = new Date(y, m, 1 - offset)
  const now = new Date()
  const todayKey = `${now.getFullYear()}-${now.getMonth()}-${now.getDate()}`

  const byDay = new Map<string, typeof entries.value>()
  for (const row of entries.value) {
    const d = parseIsoDate(row.item.deadline || row.item.due)
    if (!d) continue
    const k = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`
    if (!byDay.has(k)) byDay.set(k, [])
    byDay.get(k)!.push(row)
  }

  return Array.from({ length: 35 }, (_, i) => {
    const cur = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i)
    const key = `${cur.getFullYear()}-${cur.getMonth()}-${cur.getDate()}`
    return {
      key,
      day: cur.getDate(),
      inMonth: cur.getMonth() === m,
      isToday: key === todayKey,
      items: byDay.get(key) || [],
    }
  })
})

const unscheduledEntries = computed(() => entries.value.filter(r => !parseIsoDate(r.item.deadline || r.item.due)))
const showUnschedDone = ref(false)
const expandedUnsched = ref<Record<string, boolean>>({})

const unscheduledDoneCount = computed(() => unscheduledEntries.value.filter(u => u.state === 'done').length)
const unscheduledActiveCount = computed(() => unscheduledEntries.value.length - unscheduledDoneCount.value)

const unscheduledGroups = computed(() => {
  const list = showUnschedDone.value ? unscheduledEntries.value : unscheduledEntries.value.filter(u => u.state !== 'done')
  const map = new Map<string, { contract: Contract; items: typeof list }>()
  for (const row of list) {
    if (!map.has(row.c.id)) map.set(row.c.id, { contract: row.c, items: [] })
    map.get(row.c.id)!.items.push(row)
  }
  return Array.from(map.values())
})

function isUnschedOpen(contractId: string, idx: number) {
  if (contractId in expandedUnsched.value) return expandedUnsched.value[contractId]
  return idx === 0
}

function toggleUnschedGroup(contractId: string, idx: number) {
  expandedUnsched.value[contractId] = !isUnschedOpen(contractId, idx)
}
const files = computed(() => signed.value.filter(c => matches(c)))

function archiveDate(c: Contract) {
  return c.events.filter(e => e.event === 'archive').at(-1)?.at || ''
}
const archiveFiles = computed(() =>
  archived.value
    .filter(c => matches(c))
    .map(c => ({ contract: c, at: archiveDate(c) }))
    .sort((a, b) => b.at.localeCompare(a.at)),
)

function stage(c: Contract) {
  if (c.status === 'archived') return { label: '已归档', tone: 'gold' }
  const job = props.jobs.find(j => j.contract === c.id && j.version === c.signature?.version && j.kind === 'obligations')
  if (!c.agent_obligations_imported && !c.manual_plan_checked && c.agent_intake) {
    return {
      label: job?.status === 'failed' ? '待人工核对' : job?.status === 'done' ? '待核对提取结果' : '待核对签署版',
      tone: 'amber',
    }
  }
  if (c.obligations.some(i => taskState(i) === 'overdue')) return { label: '有逾期任务', tone: 'crimson' }
  if (!c.obligations.length) {
    return c.empty_plan?.version === c.signature?.version && c.empty_plan
      ? { label: '无需跟踪 · 待归档', tone: 'gold' }
      : { label: '尚无已建任务', tone: 'muted' }
  }
  return c.obligations.every(i => i.status === 'done') ? { label: '待归档', tone: 'gold' } : { label: '履约中', tone: 'emerald' }
}

function progressPct(c: Contract) {
  if (!c.obligations.length) return 0
  const done = c.obligations.filter(i => i.status === 'done').length
  return Math.round((done / c.obligations.length) * 100)
}

/* KPI Metrics */
const overdueTaskCount = computed(() => tasks.value.filter(t => t.state === 'overdue').length)
const activeTaskCount = computed(() => tasks.value.filter(t => ['ready', 'rectifying', 'rechecking'].includes(t.state)).length)
const doneTaskCount = computed(() => tasks.value.filter(t => t.state === 'done').length)
const completionRate = computed(() => (tasks.value.length ? Math.round((doneTaskCount.value / tasks.value.length) * 100) : 0))
const overdueContractCount = computed(() => signed.value.filter(c => c.obligations.some(i => taskState(i) === 'overdue')).length)
const readyToArchiveCount = computed(() => signed.value.filter(c => stage(c).tone === 'gold').length)
const archivedObligationsTotal = computed(() => archived.value.reduce((sum, c) => sum + c.obligations.length, 0))
const latestArchiveLabel = computed(() => {
  const first = archiveFiles.value[0]?.at
  return first ? new Date(first).toLocaleDateString('zh-CN') : '暂无记录'
})

const stateKeys = ['', 'overdue', 'rectifying', 'rechecking', 'ready', 'blocked', 'candidate', 'done'] as const
function stateCount(key: string) {
  return key ? tasks.value.filter(t => t.state === key).length : tasks.value.length
}
const visibleStateKeys = computed(() => stateKeys.filter(key => key === '' || stateCount(key) > 0 || filter.value === key))
function stateTone(state: string) {
  if (state === 'overdue') return 'crimson'
  if (['rectifying', 'rechecking'].includes(state)) return 'amber'
  if (state === 'ready') return 'emerald'
  if (state === 'done') return 'done'
  if (state === 'candidate') return 'gold'
  return 'muted'
}
</script>

<template>
  <ApprovalOrbitBackdrop :motion-enabled="true" :accent="page === 'archives' ? 'gold' : 'emerald'" />

  <div class="op-desk" :class="{ 'is-archive': page === 'archives' }">
    <!-- Single-Row BoardUI Toolbar -->
    <header class="op-toolbar">
      <div class="op-toolbar-left">
        <h1>{{ page === 'archives' ? '合同归档库' : page === 'fulfillment' ? '履约任务台账' : '我的履约工作台' }}</h1>
      </div>

      <div class="op-toolbar-right">
        <label class="op-search-box">
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
            <circle cx="7" cy="7" r="4.8" />
            <path d="m10.8 10.8 3 3" stroke-linecap="round" />
          </svg>
          <input
            v-model="query"
            type="search"
            :aria-label="locale === 'en' ? 'Search fulfillment records' : '搜索履约记录'"
            :placeholder="locale === 'en' ? (page === 'fulfillment' ? 'Search tasks, contracts, or counterparties' : 'Search contracts, IDs, or counterparties') : (page === 'fulfillment' ? '搜索任务、合同或相对方' : '搜索合同、编号或相对方')"
          />
        </label>
        <button type="button" class="op-refresh-btn" :disabled="busy" @click="emit('refresh')">刷新</button>
      </div>
    </header>

    <!-- Magic Bento + Glowing Effect KPI Strip (Zero 3px flat lines!) -->
    <section v-if="page === 'archives'" v-bento-glow class="op-kpi-strip cols-3" aria-label="归档概览">
      <div class="op-kpi-cell fx-glow-card fx-tone-champagne">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot gold"></i>已归档合同</span></div>
        <div class="op-kpi-val"><b>{{ archived.length }}</b><small>份</small></div>
        <div class="fx-micro-bars" aria-hidden="true">
          <i style="height: 40%"></i>
          <i style="height: 55%"></i>
          <i style="height: 48%"></i>
          <i style="height: 70%"></i>
          <i style="height: 62%"></i>
          <i class="hi-champagne" style="height: 92%"></i>
        </div>
      </div>
      <div class="op-kpi-cell fx-glow-card fx-tone-emerald">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot emerald"></i>已闭环履约项</span></div>
        <div class="op-kpi-val"><b>{{ archivedObligationsTotal }}</b><small>项</small></div>
        <svg class="fx-micro-spark" viewBox="0 0 140 36" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="opArchEm" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#34d399" stop-opacity="0.34" />
              <stop offset="100%" stop-color="#34d399" stop-opacity="0" />
            </linearGradient>
          </defs>
          <path d="M0 30 L28 24 L56 20 L84 14 L112 9 L140 4 L140 36 L0 36 Z" fill="url(#opArchEm)" />
          <path d="M0 30 L28 24 L56 20 L84 14 L112 9 L140 4" fill="none" stroke="#5eead4" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </div>
      <div class="op-kpi-cell fx-glow-card fx-tone-slate">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot slate"></i>最近归档日期</span></div>
        <div class="op-kpi-val sm"><b>{{ latestArchiveLabel }}</b></div>
        <div class="fx-mini-status-stack" aria-hidden="true">
          <div class="fx-mini-status-row">
            <span>全量电子存证</span>
            <b class="em">100% 完备</b>
          </div>
        </div>
      </div>
    </section>

    <section v-else-if="page === 'fulfillment'" v-bento-glow class="op-kpi-strip cols-4" aria-label="履约任务指标">
      <button type="button" class="op-kpi-cell clickable fx-glow-card fx-tone-emerald" :class="{ active: filter === '' }" @click="filter = ''">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot slate"></i>全部任务</span><span class="op-kpi-pct">100%</span></div>
        <div class="op-kpi-val"><b>{{ tasks.length }}</b><small>项</small></div>
        <div class="fx-micro-bars" aria-hidden="true">
          <i style="height: 46%"></i>
          <i style="height: 62%"></i>
          <i style="height: 54%"></i>
          <i style="height: 76%"></i>
          <i style="height: 68%"></i>
          <i class="hi-emerald" style="height: 92%"></i>
        </div>
      </button>
      <button type="button" class="op-kpi-cell clickable fx-glow-card fx-tone-gold" :class="{ active: filter === 'overdue' }" @click="filter = filter === 'overdue' ? '' : 'overdue'">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot crimson"></i>已逾期</span><span class="op-kpi-pct">{{ tasks.length ? Math.round((overdueTaskCount / tasks.length) * 100) : 0 }}%</span></div>
        <div class="op-kpi-val"><b :class="{ crimson: overdueTaskCount > 0 }">{{ overdueTaskCount }}</b><small>项</small></div>
        <div class="fx-micro-bars" aria-hidden="true">
          <i style="height: 28%"></i>
          <i style="height: 36%"></i>
          <i style="height: 24%"></i>
          <i style="height: 42%"></i>
          <i :class="{ 'hi-rose': overdueTaskCount > 0 }" :style="{ height: overdueTaskCount > 0 ? '84%' : '30%' }"></i>
          <i style="height: 32%"></i>
        </div>
      </button>
      <button type="button" class="op-kpi-cell clickable fx-glow-card fx-tone-gold" :class="{ active: filter === '__active__' }" @click="filter = filter === '__active__' ? '' : '__active__'">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot amber"></i>待办与整改</span><span class="op-kpi-pct">{{ tasks.length ? Math.round((activeTaskCount / tasks.length) * 100) : 0 }}%</span></div>
        <div class="op-kpi-val"><b>{{ activeTaskCount }}</b><small>项</small></div>
        <div class="fx-mini-status-stack" aria-hidden="true">
          <div class="fx-mini-status-row">
            <span>当前需跟进</span>
            <b>{{ activeTaskCount }} 项</b>
          </div>
        </div>
      </button>
      <button type="button" class="op-kpi-cell clickable fx-glow-card fx-tone-emerald" :class="{ active: filter === 'done' }" @click="filter = filter === 'done' ? '' : 'done'">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot emerald"></i>已完成</span><span class="op-kpi-pct">{{ completionRate }}%</span></div>
        <div class="op-kpi-val"><b>{{ doneTaskCount }}</b><small>项</small></div>
        <svg class="fx-micro-spark" viewBox="0 0 140 36" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="opTaskEm" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#34d399" stop-opacity="0.34" />
              <stop offset="100%" stop-color="#34d399" stop-opacity="0" />
            </linearGradient>
          </defs>
          <path d="M0 31 L28 28 L56 23 L84 18 L112 13 L140 6 L140 36 L0 36 Z" fill="url(#opTaskEm)" />
          <path d="M0 31 L28 28 L56 23 L84 18 L112 13 L140 6" fill="none" stroke="#5eead4" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>
    </section>

    <section v-else v-bento-glow class="op-kpi-strip cols-4" aria-label="履约工作台概览">
      <div class="op-kpi-cell fx-glow-card fx-tone-emerald">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot emerald"></i>履约中合同</span></div>
        <div class="op-kpi-val"><b>{{ signed.length }}</b><small>份</small></div>
        <div class="fx-micro-bars" aria-hidden="true">
          <i style="height: 42%"></i>
          <i style="height: 58%"></i>
          <i style="height: 50%"></i>
          <i style="height: 74%"></i>
          <i class="hi-emerald" style="height: 92%"></i>
          <i style="height: 64%"></i>
        </div>
      </div>
      <div class="op-kpi-cell fx-glow-card fx-tone-gold">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot crimson"></i>含逾期合同</span><span class="op-kpi-pct">{{ signed.length ? Math.round((overdueContractCount / signed.length) * 100) : 0 }}%</span></div>
        <div class="op-kpi-val"><b :class="{ crimson: overdueContractCount > 0 }">{{ overdueContractCount }}</b><small>份</small></div>
        <div class="fx-micro-bars" aria-hidden="true">
          <i style="height: 26%"></i>
          <i style="height: 36%"></i>
          <i style="height: 30%"></i>
          <i :class="{ 'hi-rose': overdueContractCount > 0 }" :style="{ height: overdueContractCount > 0 ? '86%' : '32%' }"></i>
          <i style="height: 34%"></i>
          <i style="height: 28%"></i>
        </div>
      </div>
      <div class="op-kpi-cell fx-glow-card fx-tone-champagne">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot gold"></i>待办理归档</span><span class="op-kpi-pct">{{ signed.length ? Math.round((readyToArchiveCount / signed.length) * 100) : 0 }}%</span></div>
        <div class="op-kpi-val"><b>{{ readyToArchiveCount }}</b><small>份</small></div>
        <div class="fx-mini-status-stack" aria-hidden="true">
          <div class="fx-mini-status-row">
            <span>满足闭环条件</span>
            <b>{{ readyToArchiveCount }} 份</b>
          </div>
        </div>
      </div>
      <div class="op-kpi-cell fx-glow-card fx-tone-emerald">
        <div class="op-kpi-top"><span class="op-kpi-label"><i class="dot slate"></i>任务整体完成率</span><span class="op-kpi-pct">{{ doneTaskCount }}/{{ tasks.length }}</span></div>
        <div class="op-kpi-val"><b>{{ completionRate }}</b><small>%</small></div>
        <svg class="fx-micro-spark" viewBox="0 0 140 36" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="opRateEm" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#34d399" stop-opacity="0.34" />
              <stop offset="100%" stop-color="#34d399" stop-opacity="0" />
            </linearGradient>
          </defs>
          <path d="M0 30 L28 26 L56 24 L84 16 L112 12 L140 6 L140 36 L0 36 Z" fill="url(#opRateEm)" />
          <path d="M0 30 L28 26 L56 24 L84 16 L112 12 L140 6" fill="none" stroke="#5eead4" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </div>
    </section>

    <!-- VIEW 1: 履约任务台账 (List / Gantt Timeline / Calendar Tri-View) -->
    <section v-if="page === 'fulfillment'" class="op-table-shell">
      <div class="op-view-bar">
        <div class="op-urgency-strip" role="group" :aria-label="locale === 'en' ? 'Quick urgency and type filter' : '快捷时间与类型筛选'">
          <button type="button" class="op-u-chip" :class="{ on: urgencyFilter === '' }" @click="urgencyFilter = ''">
            {{ locale === 'en' ? 'All' : '全部' }} <em>{{ tasks.length }}</em>
          </button>
          <button type="button" class="op-u-chip" :class="{ on: urgencyFilter === 'today' }" @click="urgencyFilter = urgencyFilter === 'today' ? '' : 'today'">
            {{ locale === 'en' ? 'Due Today' : '今日待办' }} <em>{{ todayCount }}</em>
          </button>
          <button type="button" class="op-u-chip" :class="{ on: urgencyFilter === 'soon' }" @click="urgencyFilter = urgencyFilter === 'soon' ? '' : 'soon'">
            {{ locale === 'en' ? 'Due in 7d' : '即将到期' }} <em>{{ soonCount }}</em>
          </button>
          <button type="button" class="op-u-chip danger" :class="{ on: urgencyFilter === 'overdue' }" @click="urgencyFilter = urgencyFilter === 'overdue' ? '' : 'overdue'">
            {{ locale === 'en' ? 'Overdue' : '已逾期' }} <em>{{ overdueTaskCount }}</em>
          </button>
          <button type="button" class="op-u-chip gold" :class="{ on: urgencyFilter === 'candidate' }" @click="urgencyFilter = urgencyFilter === 'candidate' ? '' : 'candidate'">
            {{ locale === 'en' ? 'AI Candidates' : 'AI 候选义务' }} <em>{{ candidateCount }}</em>
          </button>
          <button type="button" class="op-u-chip" :class="{ on: urgencyFilter === 'confirmed' }" @click="urgencyFilter = urgencyFilter === 'confirmed' ? '' : 'confirmed'">
            {{ locale === 'en' ? 'Confirmed' : '已确认任务' }} <em>{{ tasks.length - candidateCount }}</em>
          </button>
        </div>

        <div class="op-view-switch" role="tablist" :aria-label="locale === 'en' ? 'Fulfillment view switcher' : '履约视图切换'">
          <button type="button" :class="{ on: viewMode === 'list' }" @click="viewMode = 'list'">
            {{ locale === 'en' ? 'List' : '任务列表' }}
          </button>
          <button type="button" :class="{ on: viewMode === 'timeline' }" @click="viewMode = 'timeline'">
            {{ locale === 'en' ? 'Timeline' : '甘特时间轴' }}
          </button>
          <button type="button" :class="{ on: viewMode === 'calendar' }" @click="viewMode = 'calendar'">
            {{ locale === 'en' ? 'Calendar' : '日历视图' }}
          </button>
        </div>
      </div>

      <div class="op-filter-bar" role="tablist" aria-label="按任务状态筛选">
        <button
          v-for="key in visibleStateKeys"
          :key="key"
          type="button"
          class="op-filter-pill"
          :class="{ on: filter === key }"
          :aria-pressed="filter === key"
          @click="filter = key"
        >
          <span>{{ stateLabel[key] || '全部' }}</span>
          <em>{{ stateCount(key) }}</em>
        </button>
      </div>

      <!-- MODE A: Enhanced List View -->
      <template v-if="viewMode === 'list'">
        <table v-if="entries.length" v-row-spot class="op-table">
          <thead>
            <tr>
              <th>履约义务</th>
              <th>所属合同 / 相对方</th>
              <th>状态</th>
              <th>到期日期</th>
              <th class="num">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="{ c, item, state } in entries" :key="c.id + item.id" class="op-tr fx-spot-row fx-row-emerald" @click="emit('open', c, item.id)">
              <td>
                <div class="op-td-sub">
                  <div class="op-task-title-row">
                    <strong class="op-td-main">{{ item.kind }}</strong>
                    <span v-if="state === 'candidate'" class="op-ai-tag">{{ locale === 'en' ? 'AI Candidate' : 'AI 候选' }}</span>
                    <span v-if="item.clause" class="op-clause-tag">{{ locale === 'en' ? `Clause ${item.clause}` : `第 ${item.clause} 条` }}</span>
                  </div>
                  <small v-if="parentLabel(c, item)" class="op-dep-hint">↳ {{ locale === 'en' ? 'Depends on:' : '前置条件：' }} {{ parentLabel(c, item) }}</small>
                </div>
              </td>
              <td>
                <div class="op-td-sub">
                  <span>{{ c.title }}</span>
                  <small>{{ c.party }}</small>
                </div>
              </td>
              <td>
                <span class="op-status-pill" :class="stateTone(state)"><i aria-hidden="true"></i>{{ stateLabel[state] }}</span>
              </td>
              <td>
                <time class="op-td-date" :class="{ crimson: state === 'overdue' }">{{ item.deadline || item.due || '日期待定' }}</time>
              </td>
              <td class="num">
                <button type="button" class="op-row-btn" @click.stop="emit('open', c, item.id)">查看任务 →</button>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else class="op-empty">
          <p>{{ tasks.length ? '没有符合筛选条件的任务。' : '签署义务加入计划后，会在这里显示。' }}</p>
        </div>
      </template>

      <!-- MODE B: Gantt Timeline View with Dependency Connectors -->
      <div v-else-if="viewMode === 'timeline'" class="op-gantt">
        <div v-if="timelineGroups.length" class="op-gantt-wrap">
          <div class="op-gantt-axis">
            <div class="op-gantt-axis-label">{{ locale === 'en' ? 'Contract / Obligation' : '合同与履约义务' }}</div>
            <div class="op-gantt-axis-ticks">
              <span v-for="(tk, i) in timelineAxisTicks" :key="i">{{ tk }}</span>
            </div>
          </div>
          <div v-for="grp in timelineGroups" :key="grp.contract.id" class="op-gantt-group">
            <div class="op-gantt-ghead">
              <strong>{{ grp.contract.title }}</strong>
              <small>{{ grp.contract.party }} · {{ grp.items.length }} {{ locale === 'en' ? 'obligations' : '项义务' }}</small>
            </div>
            <div
              v-for="row in grp.items"
              :key="row.item.id"
              class="op-gantt-row"
              @click="emit('open', row.c, row.item.id)"
            >
              <div class="op-gantt-meta">
                <div class="op-gantt-title">
                  <span :title="row.item.kind">{{ row.item.kind }}</span>
                  <em v-if="row.item.clause">{{ locale === 'en' ? `Cl.${row.item.clause}` : `第${row.item.clause}条` }}</em>
                </div>
                <small v-if="row.depName" class="op-gantt-dep" :title="row.depName"><em>↳ {{ locale === 'en' ? 'After:' : '依赖：' }}</em><span>{{ row.depName }}</span></small>
              </div>
              <div class="op-gantt-track">
                <div
                  class="op-gantt-bar"
                  :class="stateTone(row.state)"
                  :style="{ left: row.startPct + '%', width: row.widthPct + '%' }"
                >
                  <span v-if="row.depName" class="op-gantt-link-dot" aria-hidden="true"></span>
                  <b>{{ row.dateLabel }}</b>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div v-else class="op-empty">
          <p>{{ locale === 'en' ? 'No obligations match the current filter.' : '没有符合筛选条件的履约时间轴任务。' }}</p>
        </div>
      </div>

      <!-- MODE C: Interactive Monthly Calendar View -->
      <div v-else class="op-cal">
        <div class="op-cal-head">
          <strong>{{ calendarTitle }}</strong>
          <div class="op-cal-nav">
            <button type="button" @click="shiftCalendarMonth(-1)">‹</button>
            <button type="button" @click="calendarCursor = new Date()">{{ locale === 'en' ? 'Today' : '本月' }}</button>
            <button type="button" @click="shiftCalendarMonth(1)">›</button>
          </div>
        </div>
        <div class="op-cal-grid">
          <div v-for="w in calendarWeekdays" :key="w" class="op-cal-wd">{{ w }}</div>
          <div
            v-for="cell in calendarCells"
            :key="cell.key"
            class="op-cal-cell"
            :class="{ muted: !cell.inMonth, today: cell.isToday }"
          >
            <span class="op-cal-day">{{ cell.day }}</span>
            <div class="op-cal-events">
              <button
                v-for="ev in cell.items.slice(0, 3)"
                :key="ev.c.id + ev.item.id"
                type="button"
                class="op-cal-pill"
                :class="stateTone(ev.state)"
                :title="`${ev.c.title} · ${ev.item.kind}`"
                @click="emit('open', ev.c, ev.item.id)"
              >
                {{ ev.item.kind }}
              </button>
              <span v-if="cell.items.length > 3" class="op-cal-more">+{{ cell.items.length - 3 }}</span>
            </div>
          </div>
        </div>
        <div v-if="unscheduledEntries.length" class="op-cal-unsched">
          <div class="op-cal-uhead">
            <div class="op-cal-utitle">
              <strong>{{ locale === 'en' ? 'Condition-Triggered & Unscheduled Obligations' : '条件触发 / 日期待定任务' }}</strong>
              <span>{{ locale === 'en' ? `${unscheduledActiveCount} active · ${unscheduledDoneCount} completed` : `待处理 ${unscheduledActiveCount} 项 · 已完成 ${unscheduledDoneCount} 项` }}</span>
            </div>
            <label v-if="unscheduledDoneCount > 0" class="op-cal-utoggle">
              <input v-model="showUnschedDone" type="checkbox" />
              <span>{{ locale === 'en' ? `Show completed (${unscheduledDoneCount})` : `显示已完成 (${unscheduledDoneCount})` }}</span>
            </label>
          </div>

          <div v-if="unscheduledGroups.length" class="op-cal-ugroups">
            <div v-for="(grp, gIdx) in unscheduledGroups" :key="grp.contract.id" class="op-cal-ugroup">
              <button type="button" class="op-cal-ughead" @click="toggleUnschedGroup(grp.contract.id, gIdx)">
                <span class="op-cal-ucaret" :class="{ open: isUnschedOpen(grp.contract.id, gIdx) }">▸</span>
                <strong>{{ grp.contract.title }}</strong>
                <small>{{ grp.contract.party }}</small>
                <em>{{ grp.items.length }} {{ locale === 'en' ? 'items' : '项' }}</em>
              </button>
              <div v-if="isUnschedOpen(grp.contract.id, gIdx)" class="op-cal-ugrid">
                <button
                  v-for="u in grp.items"
                  :key="u.item.id"
                  type="button"
                  class="op-cal-urow"
                  :class="stateTone(u.state)"
                  @click="emit('open', u.c, u.item.id)"
                >
                  <i class="op-cal-udot" aria-hidden="true"></i>
                  <span class="op-cal-uname">{{ u.item.kind }}</span>
                  <span v-if="u.item.clause" class="op-cal-uclause">{{ locale === 'en' ? `Cl.${u.item.clause}` : `第${u.item.clause}条` }}</span>
                  <span class="op-cal-ustate">{{ stateLabel[u.state] }}</span>
                </button>
              </div>
            </div>
          </div>
          <p v-else class="op-cal-uempty">{{ locale === 'en' ? 'All condition-triggered obligations are completed.' : '所有条件触发任务均已完成。' }}</p>
        </div>
      </div>
    </section>

    <!-- VIEW 2: 合同归档库 (BoardUI Unified Vault Feed) -->
    <section v-else-if="page === 'archives'" class="op-table-shell">
      <div v-if="archiveFiles.length" v-row-spot class="op-archive-list">
        <article v-for="{ contract: c, at } in archiveFiles" :key="c.id" class="op-archive-row fx-spot-row fx-row-champagne" @click="emit('open', c, 'obligations')">
          <div class="op-archive-spine fx-gold-plate">
            <span>{{ c.signature?.version ? 'V' + c.signature.version : '—' }}</span>
          </div>
          <div class="op-archive-main">
            <h3>{{ c.title }}</h3>
            <p>
              <span>{{ c.party }}</span>
              <i class="op-sep" aria-hidden="true"></i>
              <code>{{ c.id }}</code>
              <i class="op-sep" aria-hidden="true"></i>
              <span>{{ c.obligations.length }} 项履约已闭环</span>
            </p>
          </div>
          <div class="op-archive-side">
            <div class="op-archive-date">
              <small>归档日期</small>
              <time :datetime="at">{{ at ? new Date(at).toLocaleDateString('zh-CN') : '暂无记录' }}</time>
            </div>
            <button type="button" class="op-row-btn gold" @click.stop="emit('open', c, 'obligations')">查阅档案 →</button>
          </div>
        </article>
      </div>
      <div v-else class="op-empty">
        <strong>{{ query.trim() ? '未找到匹配的档案' : '暂无已归档合同' }}</strong>
        <p>{{ query.trim() ? '可按合同名称、相对方或编号重新搜索。' : '履约负责人完成归档后，合同和办理记录将在这里保存。' }}</p>
        <button v-if="query.trim()" type="button" class="op-refresh-btn" @click="query = ''">清除搜索</button>
      </div>
    </section>

    <!-- VIEW 3: 我的履约工作台 (BoardUI High-Density Contract Execution Table) -->
    <section v-else class="op-table-shell">
      <table v-if="files.length" v-row-spot class="op-table">
        <thead>
          <tr>
            <th>合同名称 / 相对方</th>
            <th>签署版本</th>
            <th>当前阶段</th>
            <th>履约进度</th>
            <th class="num">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in files" :key="c.id" class="op-tr fx-spot-row fx-row-emerald" @click="emit('open', c, 'obligations')">
            <td>
              <div class="op-td-sub">
                <strong>{{ c.title }}</strong>
                <small>{{ c.party }} · <code>{{ c.id }}</code></small>
              </div>
            </td>
            <td>
              <span class="op-ver-tag">V{{ c.signature?.version || '—' }}</span>
            </td>
            <td>
              <span class="op-status-pill" :class="stage(c).tone"><i aria-hidden="true"></i>{{ stage(c).label }}</span>
            </td>
            <td>
              <div class="op-td-prog">
                <div class="op-prog-track">
                  <i :class="stage(c).tone === 'crimson' ? 'crimson' : 'emerald'" :style="{ width: progressPct(c) + '%' }"></i>
                </div>
                <span>
                  <b>{{ c.obligations.filter(i => i.status === 'done').length }} / {{ c.obligations.length }}</b>
                  <em>{{ progressPct(c) }}%</em>
                </span>
              </div>
            </td>
            <td class="num">
              <button type="button" class="op-row-btn emerald" @click.stop="emit('open', c, 'obligations')">办理履约 →</button>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-else class="op-empty">
        <p>{{ query ? '没有匹配的合同。' : '当前没有已移交给你的签署合同。' }}</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.op-desk {
  position: relative;
  z-index: 1;
  max-width: 1288px;
  margin: 0 auto;
  display: grid;
  gap: 18px;
  color: #f4f5f7;
  padding-bottom: 36px;
}
.op-desk h1,
.op-desk h3,
.op-desk p {
  margin: 0;
}

/* Single-Row Toolbar */
.op-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 15px 22px;
  border-radius: 16px;
  background: rgba(17, 18, 22, 0.86);
  border: 1px solid rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(16px);
}
.op-toolbar-left {
  display: flex;
  align-items: center;
  gap: 12px;
}
.op-toolbar-left h1 {
  font-size: 20px;
  font-weight: 700;
  color: #ffffff;
}
.op-count-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  height: 24px;
  padding: 0 8px;
  border-radius: 999px;
  font: 700 12px/1 ui-monospace, Consolas, monospace;
}
.op-count-badge.emerald {
  background: rgba(34, 197, 94, 0.13);
  border: 1px solid rgba(52, 211, 153, 0.3);
  color: #6ee7b7;
}
.op-count-badge.gold {
  background: rgba(245, 176, 56, 0.14);
  border: 1px solid rgba(245, 176, 56, 0.32);
  color: #fde09b;
}

.op-toolbar-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.op-search-box {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 0 14px;
  height: 36px;
  border-radius: 999px;
  background: rgba(8, 10, 15, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.5);
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
.op-search-box:focus-within {
  border-color: rgba(52, 211, 153, 0.5);
  box-shadow: 0 0 0 3px rgba(52, 211, 153, 0.12);
  color: #6ee7b7;
}
.op-search-box input {
  width: 220px;
  height: 100%;
  padding: 0 !important;
  margin: 0 !important;
  border: 0 !important;
  border-radius: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  color: #ffffff !important;
  font-size: 13px;
  outline: none !important;
  appearance: none;
  -webkit-appearance: none;
}
.op-search-box input::placeholder {
  color: rgba(255, 255, 255, 0.42) !important;
}
.op-refresh-btn {
  height: 36px;
  padding: 0 15px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.05);
  color: rgba(255, 255, 255, 0.86);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, border-color 0.16s ease, color 0.16s ease;
}
.op-refresh-btn:hover:not(:disabled) {
  background: rgba(52, 211, 153, 0.14);
  border-color: rgba(52, 211, 153, 0.4);
  color: #6ee7b7;
}

/* Magic Bento + Glowing Effect KPI Strip */
.op-kpi-strip {
  display: grid;
  gap: 12px;
  border-radius: 0;
  overflow: visible;
  background: transparent;
  border: 0;
  box-shadow: none;
}
.op-kpi-strip.cols-4 {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.op-kpi-strip.cols-3 {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.op-kpi-cell {
  border-radius: 14px;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 10px;
  text-align: left;
  position: relative;
}
.op-kpi-cell.clickable {
  cursor: pointer;
}
.op-kpi-cell.clickable.active {
  border-color: rgba(52, 211, 153, 0.52) !important;
}
.op-kpi-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.op-kpi-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.62);
}
.op-kpi-pct {
  font: 600 11.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.38);
}
.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
}
.dot.emerald { background: #34d399; }
.dot.gold { background: #f5b038; }
.dot.amber { background: #fb923c; }
.dot.crimson { background: #f87171; }
.dot.slate { background: #94a3b8; }

.op-kpi-val {
  display: flex;
  align-items: baseline;
  gap: 5px;
}
.op-kpi-val b {
  font: 700 26px/1 ui-monospace, Consolas, monospace;
  font-variant-numeric: tabular-nums;
  color: #ffffff;
}
.op-kpi-val.sm b {
  font-size: 20px;
}
.op-kpi-val b.crimson {
  color: #fca5a5;
}
.op-kpi-val small {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.44);
}
.op-kpi-track {
  height: 3px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.06);
  overflow: hidden;
}
.op-kpi-track i {
  display: block;
  height: 100%;
  border-radius: 999px;
}
.op-kpi-track i.emerald { background: #34d399; }
.op-kpi-track i.gold { background: #f5b038; }
.op-kpi-track i.amber { background: #fb923c; }
.op-kpi-track i.crimson { background: #f87171; }
.op-kpi-track i.slate { background: #94a3b8; }

/* BoardUI High-Density Data Table Shell */
.op-table-shell {
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.08);
  box-shadow: 0 22px 48px -28px rgba(0, 0, 0, 0.78);
  overflow-x: auto;
}
.op-filter-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  padding: 12px 18px;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.op-filter-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 11px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: transparent;
  color: rgba(255, 255, 255, 0.6);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}
.op-filter-pill em {
  font-style: normal;
  font: 600 11px/1 ui-monospace, Consolas, monospace;
  opacity: 0.65;
}
.op-filter-pill:hover {
  color: #ffffff;
  background: rgba(255, 255, 255, 0.04);
}
.op-filter-pill.on {
  background: rgba(52, 211, 153, 0.14);
  border-color: rgba(52, 211, 153, 0.32);
  color: #6ee7b7;
}

.op-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
}
.op-table thead th {
  padding: 12px 20px;
  font-size: 12px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.45);
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  white-space: nowrap;
}
.op-table thead th.num,
.op-table tbody td.num {
  text-align: right;
}
.op-tr {
  cursor: pointer;
  transition: background 0.15s ease;
}
.op-tr + .op-tr td {
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.op-tr:hover {
  background: rgba(255, 255, 255, 0.028);
}
.op-table tbody td {
  padding: 15px 20px;
  vertical-align: middle;
}
.op-td-main {
  font-size: 14px;
  font-weight: 600;
  color: #ffffff;
}
.op-td-sub {
  display: grid;
  gap: 3px;
}
.op-td-sub strong,
.op-td-sub span {
  font-size: 14px;
  font-weight: 600;
  color: #ffffff;
}
.op-td-sub small {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.48);
}
.op-td-sub code {
  font: 11.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.36);
}
.op-ver-tag {
  display: inline-flex;
  align-items: center;
  padding: 3px 9px;
  border-radius: 6px;
  font: 700 11.5px/1 ui-monospace, Consolas, monospace;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.11);
  color: rgba(255, 255, 255, 0.84);
}

.op-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 6px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
}
.op-status-pill i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
}
.op-status-pill.emerald {
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.26);
  color: #86efac;
}
.op-status-pill.emerald i { background: #34d399; }
.op-status-pill.done {
  background: rgba(34, 197, 94, 0.09);
  border: 1px solid rgba(52, 211, 153, 0.2);
  color: #6ee7b7;
}
.op-status-pill.done i { background: #34d399; }
.op-status-pill.gold {
  background: rgba(245, 176, 56, 0.12);
  border: 1px solid rgba(245, 176, 56, 0.28);
  color: #fde09b;
}
.op-status-pill.gold i { background: #f5b038; }
.op-status-pill.amber {
  background: rgba(251, 146, 60, 0.12);
  border: 1px solid rgba(251, 146, 60, 0.28);
  color: #fdba74;
}
.op-status-pill.amber i { background: #fb923c; }
.op-status-pill.crimson {
  background: rgba(239, 68, 68, 0.13);
  border: 1px solid rgba(248, 113, 113, 0.3);
  color: #fca5a5;
}
.op-status-pill.crimson i { background: #f87171; }
.op-status-pill.muted {
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.62);
}
.op-status-pill.muted i { background: rgba(255, 255, 255, 0.42); }

.op-td-prog {
  display: grid;
  gap: 5px;
  min-width: 132px;
}
.op-prog-track {
  height: 5px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.07);
  overflow: hidden;
}
.op-prog-track i {
  display: block;
  height: 100%;
  border-radius: 999px;
}
.op-prog-track i.emerald { background: #34d399; }
.op-prog-track i.crimson { background: #f87171; }
.op-td-prog span {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.op-td-prog b {
  font: 700 12px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.88);
}
.op-td-prog em {
  font-style: normal;
  font: 500 11px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.44);
}
.op-td-date {
  font: 600 12.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.64);
  white-space: nowrap;
}
.op-td-date.crimson {
  color: #fca5a5;
}

.op-row-btn {
  padding: 6px 13px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.045);
  color: rgba(255, 255, 255, 0.86);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}
.op-row-btn:hover,
.op-row-btn.emerald:hover {
  border-color: rgba(52, 211, 153, 0.45);
  background: rgba(52, 211, 153, 0.14);
  color: #6ee7b7;
}
.op-row-btn.gold:hover {
  border-color: rgba(245, 184, 78, 0.45);
  background: rgba(245, 176, 56, 0.14);
  color: #fde09b;
}

/* Archive Vault Unified Feed */
.op-archive-list {
  display: grid;
}
.op-archive-row {
  display: grid;
  grid-template-columns: 44px minmax(0, 1fr) auto;
  align-items: center;
  gap: 16px;
  padding: 18px 22px;
  cursor: pointer;
  transition: background 0.15s ease;
}
.op-archive-row + .op-archive-row {
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.op-archive-row:hover {
  background: rgba(255, 255, 255, 0.028);
}
.op-archive-spine {
  width: 44px;
  height: 44px;
  border-radius: 11px;
  display: grid;
  place-items: center;
  background: rgba(245, 176, 56, 0.11);
  border: 1px solid rgba(245, 176, 56, 0.28);
  font: 700 13px/1 ui-monospace, Consolas, monospace;
  color: #fde09b;
}
.op-archive-main {
  display: grid;
  gap: 5px;
  min-width: 0;
}
.op-archive-main h3 {
  font-size: 15.5px;
  font-weight: 600;
  color: #ffffff;
}
.op-archive-main p {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.5);
}
.op-archive-main code {
  font: 11.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.36);
}
.op-sep {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.24);
}
.op-archive-side {
  display: flex;
  align-items: center;
  gap: 18px;
}
.op-archive-date {
  display: grid;
  gap: 3px;
  text-align: right;
}
.op-archive-date small {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.42);
}
.op-archive-date time {
  font: 600 12.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.78);
}

.op-empty {
  display: grid;
  justify-items: center;
  gap: 8px;
  padding: 52px 24px;
  text-align: center;
  color: rgba(255, 255, 255, 0.52);
  font-size: 13.5px;
}
.op-empty strong {
  font-size: 16px;
  color: #ffffff;
}

.op-view-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 14px;
  padding: 12px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.op-urgency-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.op-u-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 11px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.09);
  background: rgba(255, 255, 255, 0.03);
  color: rgba(255, 255, 255, 0.72);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 0.16s ease, background 0.16s ease, color 0.16s ease;
}

.op-u-chip em {
  font-style: normal;
  font-size: 10.5px;
  opacity: 0.78;
}

.op-u-chip.on {
  background: rgba(16, 185, 129, 0.16);
  border-color: rgba(52, 211, 153, 0.45);
  color: #a7f3d0;
}

.op-u-chip.danger.on {
  background: rgba(244, 63, 94, 0.16);
  border-color: rgba(251, 113, 133, 0.45);
  color: #fecdd3;
}

.op-u-chip.gold.on {
  background: rgba(245, 166, 35, 0.16);
  border-color: rgba(248, 196, 86, 0.45);
  color: #fde68a;
}

.op-view-switch {
  display: inline-flex;
  padding: 3px;
  border-radius: 10px;
  background: rgba(8, 10, 14, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.09);
}

.op-view-switch button {
  padding: 5px 12px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: rgba(255, 255, 255, 0.62);
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
  transition: background 0.16s ease, color 0.16s ease;
}

.op-view-switch button.on {
  background: rgba(16, 185, 129, 0.22);
  color: #a7f3d0;
}

.op-task-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.op-ai-tag {
  font-size: 10px;
  font-weight: 750;
  padding: 1.5px 6px;
  border-radius: 5px;
  background: rgba(245, 166, 35, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.36);
  color: #fde68a;
}

.op-clause-tag {
  font-size: 10px;
  font-weight: 650;
  padding: 1.5px 6px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.68);
}

.op-dep-hint {
  color: rgba(94, 234, 212, 0.76) !important;
  font-size: 11px !important;
}

/* Gantt Timeline View */
.op-gantt {
  padding: 16px 18px 20px;
}

.op-gantt-wrap {
  display: grid;
  gap: 16px;
}

.op-gantt-axis {
  display: grid;
  grid-template-columns: minmax(260px, 340px) minmax(0, 1fr);
  gap: 16px;
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.5);
  font-weight: 650;
}

.op-gantt-axis-ticks {
  display: flex;
  justify-content: space-between;
}

.op-gantt-group {
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  background: rgba(10, 12, 17, 0.56);
  overflow: hidden;
}

.op-gantt-ghead {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  background: rgba(255, 255, 255, 0.03);
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.op-gantt-ghead strong {
  font-size: 13px;
  color: #ffffff;
}

.op-gantt-ghead small {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.5);
}

.op-gantt-row {
  display: grid;
  grid-template-columns: minmax(260px, 340px) minmax(0, 1fr);
  gap: 16px;
  align-items: center;
  padding: 10px 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.04);
  cursor: pointer;
  transition: background 0.15s ease;
}

.op-gantt-row:last-child {
  border-bottom: none;
}

.op-gantt-row:hover {
  background: rgba(52, 211, 153, 0.06);
}

.op-gantt-meta {
  min-width: 0;
  overflow: hidden;
  display: grid;
  gap: 3px;
}

.op-gantt-title {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  overflow: hidden;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.9);
  font-weight: 600;
}

.op-gantt-title span {
  min-width: 0;
  flex: 0 1 auto;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.op-gantt-title em {
  flex: none;
  font-style: normal;
  font-size: 10px;
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.07);
  color: rgba(255, 255, 255, 0.65);
}

.op-gantt-dep {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  overflow: hidden;
  font-size: 10.5px;
  color: rgba(94, 234, 212, 0.78);
}

.op-gantt-dep em {
  flex: none;
  font-style: normal;
}

.op-gantt-dep span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.op-gantt-track {
  position: relative;
  min-width: 0;
  overflow: hidden;
  height: 28px;
  border-radius: 7px;
  background: repeating-linear-gradient(
    90deg,
    rgba(255, 255, 255, 0.025) 0px,
    rgba(255, 255, 255, 0.025) 1px,
    transparent 1px,
    transparent 25%
  );
}

.op-gantt-bar {
  position: absolute;
  top: 2px;
  height: 24px;
  border-radius: 6px;
  padding: 0 9px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 10.5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  background: rgba(16, 185, 129, 0.24);
  border: 1px solid rgba(52, 211, 153, 0.52);
  color: #a7f3d0;
}

.op-gantt-bar.crimson {
  background: rgba(244, 63, 94, 0.24);
  border-color: rgba(251, 113, 133, 0.56);
  color: #fecdd3;
}

.op-gantt-bar.amber,
.op-gantt-bar.gold {
  background: rgba(245, 166, 35, 0.22);
  border-color: rgba(248, 196, 86, 0.52);
  color: #fde68a;
}

.op-gantt-bar.done {
  background: rgba(255, 255, 255, 0.08);
  border-color: rgba(255, 255, 255, 0.2);
  color: rgba(255, 255, 255, 0.65);
}

.op-gantt-link-dot {
  flex: none;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #5eead4;
}

/* Monthly Calendar View */
.op-cal {
  padding: 16px 18px 20px;
  display: grid;
  gap: 14px;
}

.op-cal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.op-cal-head strong {
  font-size: 15px;
  color: #ffffff;
}

.op-cal-nav {
  display: inline-flex;
  gap: 6px;
}

.op-cal-nav button {
  padding: 5px 11px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.04);
  color: rgba(255, 255, 255, 0.85);
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
}

.op-cal-nav button:hover {
  border-color: rgba(52, 211, 153, 0.48);
  color: #a7f3d0;
}

.op-cal-grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 12px;
  overflow: hidden;
}

.op-cal-wd {
  padding: 8px 10px;
  text-align: center;
  font-size: 11px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.55);
  background: rgba(255, 255, 255, 0.03);
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.op-cal-cell {
  min-height: 92px;
  padding: 7px 8px;
  border-right: 1px solid rgba(255, 255, 255, 0.05);
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  background: rgba(12, 14, 20, 0.55);
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.op-cal-cell.muted {
  opacity: 0.36;
}

.op-cal-cell.today {
  background: rgba(16, 185, 129, 0.08);
  box-shadow: inset 0 0 0 1px rgba(52, 211, 153, 0.45);
}

.op-cal-day {
  font-size: 11.5px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.72);
}

.op-cal-events {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.op-cal-pill {
  width: 100%;
  text-align: left;
  padding: 3px 7px;
  border-radius: 5px;
  border: 1px solid rgba(52, 211, 153, 0.36);
  background: rgba(16, 185, 129, 0.16);
  color: #a7f3d0;
  font-size: 10.5px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.op-cal-pill.crimson {
  background: rgba(244, 63, 94, 0.18);
  border-color: rgba(251, 113, 133, 0.42);
  color: #fecdd3;
}

.op-cal-pill.amber,
.op-cal-pill.gold {
  background: rgba(245, 166, 35, 0.16);
  border-color: rgba(248, 196, 86, 0.42);
  color: #fde68a;
}

.op-cal-pill.done {
  background: rgba(255, 255, 255, 0.07);
  border-color: rgba(255, 255, 255, 0.16);
  color: rgba(255, 255, 255, 0.56);
}

.op-cal-more {
  font-size: 10px;
  color: rgba(255, 255, 255, 0.5);
}

.op-cal-unsched {
  padding: 14px 16px;
  border-radius: 12px;
  background: rgba(12, 14, 20, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 12px;
}

.op-cal-uhead {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.op-cal-utitle {
  display: flex;
  align-items: baseline;
  gap: 10px;
}

.op-cal-utitle strong {
  font-size: 13px;
  color: #ffffff;
}

.op-cal-utitle span {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.48);
}

.op-cal-utoggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.68);
  cursor: pointer;
}

.op-cal-ugroups {
  display: grid;
  gap: 8px;
}

.op-cal-ugroup {
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  background: rgba(255, 255, 255, 0.02);
  overflow: hidden;
}

.op-cal-ughead {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  border: none;
  background: rgba(255, 255, 255, 0.025);
  color: #ffffff;
  font-size: 12.5px;
  text-align: left;
  cursor: pointer;
}

.op-cal-ughead:hover {
  background: rgba(255, 255, 255, 0.05);
}

.op-cal-ucaret {
  display: inline-block;
  color: rgba(255, 255, 255, 0.5);
  transition: transform 0.16s ease;
}

.op-cal-ucaret.open {
  transform: rotate(90deg);
  color: #5eead4;
}

.op-cal-ughead strong {
  font-weight: 700;
}

.op-cal-ughead small {
  color: rgba(255, 255, 255, 0.46);
  font-size: 11.5px;
}

.op-cal-ughead em {
  margin-left: auto;
  font-style: normal;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.07);
  color: rgba(255, 255, 255, 0.78);
}

.op-cal-ugrid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  padding: 10px 12px 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}

.op-cal-urow {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  background: rgba(15, 18, 26, 0.75);
  color: rgba(255, 255, 255, 0.88);
  font-size: 12px;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.op-cal-urow:hover {
  border-color: rgba(52, 211, 153, 0.42);
  background: rgba(16, 185, 129, 0.08);
}

.op-cal-udot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #34d399;
}

.op-cal-urow.crimson .op-cal-udot { background: #fb7185; }
.op-cal-urow.amber .op-cal-udot,
.op-cal-urow.gold .op-cal-udot { background: #f59e0b; }
.op-cal-urow.done .op-cal-udot { background: rgba(255, 255, 255, 0.3); }
.op-cal-urow.done { opacity: 0.62; }

.op-cal-uname {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 550;
}

.op-cal-uclause {
  flex: none;
  font-size: 10.5px;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.58);
}

.op-cal-ustate {
  flex: none;
  font-size: 10.5px;
  color: rgba(255, 255, 255, 0.52);
}

.op-cal-uempty {
  margin: 0;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.48);
}

@media (max-width: 960px) {
  .op-cal-ugrid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 960px) {
  .op-gantt-axis,
  .op-gantt-row {
    grid-template-columns: 1fr;
    gap: 8px;
  }
  .op-kpi-strip.cols-4,
  .op-kpi-strip.cols-3 {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .op-archive-row {
    grid-template-columns: 40px minmax(0, 1fr);
  }
  .op-archive-side {
    grid-column: 1 / -1;
    justify-content: space-between;
    padding-top: 8px;
    border-top: 1px solid rgba(255, 255, 255, 0.05);
  }
  .op-archive-date {
    text-align: left;
  }
}
</style>
