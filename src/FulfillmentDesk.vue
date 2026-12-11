<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ApprovalOrbitBackdrop from './ApprovalOrbitBackdrop.vue'
import type { Contract, Job } from './types'
import { stateLabel, taskState } from './fulfillmentState'

const props = defineProps<{ contracts: Contract[]; jobs: Job[]; page: string; busy: boolean }>()
const emit = defineEmits<{ open: [c: Contract, focus: string]; refresh: [] }>()

const query = ref('')
const filter = ref('')
watch(
  () => props.page,
  () => {
    query.value = ''
    filter.value = ''
  },
)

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
    if (!filter.value) return true
    if (filter.value === '__active__') return ['ready', 'rectifying', 'rechecking'].includes(state)
    return state === filter.value
  }),
)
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
            aria-label="搜索履约记录"
            :placeholder="page === 'fulfillment' ? '搜索任务、合同或相对方' : '搜索合同、编号或相对方'"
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

    <!-- VIEW 1: 履约任务台账 (BoardUI Data Table + Status Filter Strip) -->
    <section v-if="page === 'fulfillment'" class="op-table-shell">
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
              <strong class="op-td-main">{{ item.kind }}</strong>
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

@media (max-width: 960px) {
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
