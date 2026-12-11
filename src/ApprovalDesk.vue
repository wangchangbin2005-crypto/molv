<script setup lang="ts">
import { computed, ref } from 'vue'
import ApprovalOrbitBackdrop from './ApprovalOrbitBackdrop.vue'
import type { Contract, Job, WorkItem } from './types'

const props = defineProps<{ history: boolean; contracts: Contract[]; tasks: WorkItem[]; jobs: Job[] }>()
defineEmits<{ open: [contract: Contract, focus: string]; record: [contract: Contract, index: number]; refresh: [] }>()

const query = ref('')
const historyFilter = ref<'all' | 'approved' | 'returned'>('all')

const queue = computed(() =>
  props.tasks
    .filter(t => t.stage === 'approval')
    .flatMap(t => {
      const c = props.contracts.find(row => row.id === t.contract && row.submitted === t.version && row.status === 'approval')
      return c ? [{ c, version: t.version }] : []
    }),
)

const decisions = computed(() =>
  props.contracts
    .flatMap(c => c.approvals.map((a, index) => ({ c, version: a.version, a, index })))
    .sort((x, y) => y.a.at.localeCompare(x.a.at)),
)

function matches(c: Contract) {
  const q = query.value.trim().toLowerCase()
  if (!q) return true
  return [c.title, c.party, c.id].join(' ').toLowerCase().includes(q)
}

function approvalJob(id: string, n: number) {
  return props.jobs.find(j => j.kind === 'approval' && j.contract === id && j.version === n)
}

function briefInfo(id: string, n: number) {
  const job = approvalJob(id, n)
  if (job?.status === 'done') return { label: 'AI 摘要就绪', tone: 'ready' }
  if (job?.status === 'running' || job?.status === 'queued') return { label: '摘要生成中', tone: 'pending' }
  return null
}

function briefSummary(c: Contract, n: number) {
  const text = approvalJob(c.id, n)?.result?.summary?.trim()
  if (!text) return ''
  return text.length > 110 ? text.slice(0, 110) + '…' : text
}

function riskStats(c: Contract, n: number) {
  const ver = c.versions.find(v => v.number === n)
  const job = approvalJob(c.id, n)
  const alerts = ver?.rule_alerts || job?.result?.rule_alerts || []
  const highAlerts = alerts.filter(a => a.level === 'high').length
  const exceptions = ver?.exceptions?.length || 0
  return { highAlerts, exceptions }
}

function submittedAt(c: Contract, n: number) {
  const at = c.versions.find(v => v.number === n)?.at
  if (!at) return ''
  return new Date(at).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
}

const matchingQueue = computed(() => queue.value.filter(({ c }) => matches(c)))

const approvedCount = computed(() => decisions.value.filter(({ a }) => a.decision !== 'return_approval').length)
const returnedCount = computed(() => decisions.value.length - approvedCount.value)

const filteredDecisions = computed(() =>
  decisions.value.filter(({ c, a }) => {
    if (!matches(c)) return false
    if (historyFilter.value === 'approved') return a.decision !== 'return_approval'
    if (historyFilter.value === 'returned') return a.decision === 'return_approval'
    return true
  }),
)

const historyDays = computed(() => {
  const days = new Map<string, typeof decisions.value>()
  for (const item of filteredDecisions.value) {
    const date = new Date(item.a.at).toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric' })
    const rows = days.get(date)
    if (rows) rows.push(item)
    else days.set(date, [item])
  }
  return days
})

function legalNote(c: Contract, version: number) {
  return c.review_conclusions?.filter(r => r.version === version).at(-1)
}
</script>

<template>
  <ApprovalOrbitBackdrop :motion-enabled="true" :accent="history ? 'emerald' : 'gold'" />

  <div class="ap-desk" :class="history ? 'is-history' : 'is-inbox'">
    <!-- Clean Single-Row Toolbar -->
    <header class="ap-toolbar">
      <div class="ap-toolbar-left">
        <h1>{{ history ? '审批与签署记录' : '待我审批' }}</h1>
        <span v-if="!history" class="ap-count-badge">{{ queue.length }}</span>

        <div v-else class="ap-seg-tabs" role="tablist" aria-label="记录筛选">
          <button type="button" :class="{ on: historyFilter === 'all' }" @click="historyFilter = 'all'">
            全部 <em>{{ decisions.length }}</em>
          </button>
          <button type="button" :class="{ on: historyFilter === 'approved' }" @click="historyFilter = 'approved'">
            已批准 <em>{{ approvedCount }}</em>
          </button>
          <button type="button" :class="{ on: historyFilter === 'returned' }" @click="historyFilter = 'returned'">
            已退回 <em>{{ returnedCount }}</em>
          </button>
        </div>
      </div>

      <div class="ap-toolbar-right">
        <label class="ap-search-box">
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
            <circle cx="7" cy="7" r="4.8" />
            <path d="m10.8 10.8 3 3" stroke-linecap="round" />
          </svg>
          <input type="search" v-model="query" aria-label="查找审批合同" placeholder="搜索合同、编号或相对方" />
        </label>
        <button type="button" class="ap-refresh-btn" @click="$emit('refresh')">刷新</button>
      </div>
    </header>

    <!-- HISTORY TIMELINE MODE (BoardUI Notification Center + Spotlight Feed) -->
    <section v-if="history" class="ap-history-stage">
      <div v-if="historyDays.size" v-row-spot class="ap-feed-shell">
        <section v-for="[date, rows] in historyDays" :key="date" class="ap-feed-group">
          <header class="ap-feed-date">
            <h2>{{ date }}</h2>
            <small>{{ rows.length }} 条记录</small>
          </header>

          <div class="ap-feed-list">
            <article v-for="{ c, version, a, index } in rows" :key="c.id + '-' + index" class="ap-feed-row fx-spot-row fx-row-emerald">
              <span class="ap-feed-icon" :class="a.decision === 'return_approval' ? 'returned' : 'approved'" aria-hidden="true">
                <svg v-if="a.decision === 'return_approval'" width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8">
                  <path d="M5.5 4.5 2.5 7.5l3 3" stroke-linecap="round" stroke-linejoin="round" />
                  <path d="M3 7.5h7a3.5 3.5 0 0 1 0 7H8" stroke-linecap="round" />
                </svg>
                <svg v-else width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="m3.5 8.5 3 3 6-6.5" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
              </span>

              <div class="ap-feed-main">
                <div class="ap-feed-head">
                  <h3>{{ c.title }}</h3>
                  <span class="ap-ver-tag">V{{ version }}</span>
                  <span class="ap-outcome-pill" :class="a.decision === 'return_approval' ? 'returned' : 'approved'">
                    {{ a.decision === 'return_approval' ? '已退回' : '已批准' }}
                  </span>
                </div>
                <p class="ap-feed-meta">
                  <time :datetime="a.at">{{ new Date(a.at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false }) }}</time>
                  <i class="ap-sep" aria-hidden="true"></i>
                  <span>相对方 {{ c.party }}</span>
                  <i class="ap-sep" aria-hidden="true"></i>
                  <code>{{ c.id }}</code>
                </p>
                <p v-if="a.text" class="ap-feed-note">{{ a.text }}</p>
              </div>

              <div class="ap-feed-side">
                <span
                  v-if="a.decision !== 'return_approval'"
                  class="ap-sign-pill"
                  :class="c.signature?.version === version ? 'done' : 'wait'"
                >
                  <i aria-hidden="true"></i>{{ c.signature?.version === version ? '已登记签署' : '待登记签署' }}
                </span>
                <button type="button" class="ap-ghost-btn" @click="$emit('record', c, index)">查看回执 →</button>
              </div>
            </article>
          </div>
        </section>
      </div>

      <div v-else class="ap-empty-glass">
        <h3>{{ query ? '没有匹配的审批记录' : '暂无审批决策记录' }}</h3>
        <p>{{ query ? '请尝试更换合同名称、编号或相对方关键词。' : '完成合同审批后，每条批准与退回留痕都会归档于此。' }}</p>
      </div>
    </section>

    <!-- PENDING APPROVAL QUEUE MODE -->
    <section v-else class="ap-queue-stage">
      <div v-if="matchingQueue.length" v-bento-glow class="ap-docket-list">
        <article v-for="{ c, version } in matchingQueue" :key="c.id" class="ap-docket-row fx-glow-card fx-tone-gold">
          <div class="ap-row-top-sheen" aria-hidden="true"></div>

          <!-- Top Header Row: Title + Minimal Badges on Left, CTA on Right -->
          <div class="ap-row-header">
            <div class="ap-row-title-block">
              <div class="ap-row-head">
                <h2>{{ c.title }}</h2>
                <span class="ap-ver-tag gold">V{{ version }}</span>
                <span v-if="!briefSummary(c, version) && briefInfo(c.id, version)" class="ap-status-chip" :class="briefInfo(c.id, version)!.tone">
                  <i aria-hidden="true"></i>{{ briefInfo(c.id, version)!.label }}
                </span>
                <span v-if="riskStats(c, version).highAlerts" class="ap-status-chip warn">
                  <i aria-hidden="true"></i>{{ riskStats(c, version).highAlerts }} 项高风险提醒
                </span>
                <span v-if="riskStats(c, version).exceptions" class="ap-status-chip warn">
                  <i aria-hidden="true"></i>{{ riskStats(c, version).exceptions }} 项例外待确认
                </span>
              </div>

              <div class="ap-row-meta">
                <span>相对方 <strong>{{ c.party }}</strong></span>
                <template v-if="c.our_role">
                  <i class="ap-sep" aria-hidden="true"></i>
                  <span>我方 {{ c.our_role }}</span>
                </template>
                <template v-if="submittedAt(c, version)">
                  <i class="ap-sep" aria-hidden="true"></i>
                  <span>{{ submittedAt(c, version) }} 送审</span>
                </template>
                <i class="ap-sep" aria-hidden="true"></i>
                <code>{{ c.id }}</code>
              </div>
            </div>

            <button type="button" class="ap-primary-btn" @click="$emit('open', c, 'approval-' + version)">
              办理审批 →
            </button>
          </div>

          <!-- Clean Hairline Editorial Readout (Zero Nested Boxes) -->
          <div class="ap-editorial-readout" :class="{ dual: Boolean(briefSummary(c, version)) }">
            <div class="ap-readout-col">
              <div class="ap-readout-label emerald"><i aria-hidden="true"></i>法务复核结论</div>
              <p>{{ legalNote(c, version)?.text || (legalNote(c, version) ? '法务已复核通过，可进入商业审批决策。' : '暂无法务复核记录') }}</p>
            </div>

            <div v-if="briefSummary(c, version)" class="ap-readout-col">
              <div class="ap-readout-label gold"><i aria-hidden="true"></i>AI 审批摘要</div>
              <p>{{ briefSummary(c, version) }}</p>
            </div>
          </div>
        </article>
      </div>

      <div v-else class="ap-empty-glass">
        <h3>{{ query ? '没有匹配的待审批合同' : '当前待审批合同已处理完毕' }}</h3>
        <p>{{ query ? '可清空搜索词查看全部待决策合同。' : '法务复核通过的新送审合同到达后，会自动呈现在此。' }}</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
/* Main 1288px Container */
.ap-desk {
  position: relative;
  z-index: 1;
  max-width: 1288px;
  margin: 0 auto;
  color: #f4f5f7;
  display: grid;
  gap: 20px;
  padding-bottom: 32px;
}
.ap-desk h1,
.ap-desk h2,
.ap-desk h3,
.ap-desk p {
  margin: 0;
}

/* Clean Single-Row Toolbar */
.ap-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 16px 22px;
  border-radius: 16px;
  background: linear-gradient(180deg, rgba(22, 24, 32, 0.78) 0%, rgba(14, 16, 22, 0.86) 100%);
  border: 1px solid rgba(255, 255, 255, 0.09);
  box-shadow: 0 18px 42px -24px rgba(0, 0, 0, 0.72), inset 0 1px 0 rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(18px);
}
.ap-toolbar-left {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}
.ap-toolbar-left h1 {
  font-size: 21px;
  font-weight: 700;
  letter-spacing: 0.01em;
  color: #ffffff;
}
.ap-count-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  height: 24px;
  padding: 0 8px;
  border-radius: 999px;
  background: rgba(245, 176, 56, 0.14);
  border: 1px solid rgba(245, 176, 56, 0.34);
  font: 700 12.5px/1 ui-monospace, Consolas, monospace;
  color: #fde09b;
}

/* Segmented Filter Tabs */
.ap-seg-tabs {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px;
  border-radius: 999px;
  background: rgba(8, 10, 15, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.09);
}
.ap-seg-tabs button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 999px;
  border: 0;
  background: transparent;
  color: rgba(255, 255, 255, 0.66);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, color 0.16s ease;
}
.ap-seg-tabs button em {
  font-style: normal;
  font: 600 11px/1 ui-monospace, Consolas, monospace;
  opacity: 0.72;
}
.ap-seg-tabs button:hover {
  color: #ffffff;
}
.ap-seg-tabs button.on {
  background: linear-gradient(135deg, #f6c052 0%, #dc8a14 100%);
  color: #161005;
}

/* Right Controls */
.ap-toolbar-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.ap-search-box {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 0 14px;
  height: 36px;
  border-radius: 999px;
  background: rgba(8, 10, 15, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.52);
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
.ap-search-box:focus-within {
  border-color: rgba(245, 184, 78, 0.52);
  box-shadow: 0 0 0 3px rgba(245, 184, 78, 0.12);
  color: #fde09b;
}
.ap-search-box input {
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
.ap-search-box input:focus {
  border: 0 !important;
  box-shadow: none !important;
  background: transparent !important;
}
.ap-search-box input::placeholder {
  color: rgba(255, 255, 255, 0.42) !important;
}
.ap-refresh-btn {
  height: 36px;
  padding: 0 15px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  background: rgba(255, 255, 255, 0.05);
  color: rgba(255, 255, 255, 0.86);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, border-color 0.16s ease, color 0.16s ease;
}
.ap-refresh-btn:hover {
  background: rgba(245, 176, 56, 0.14);
  border-color: rgba(245, 176, 56, 0.4);
  color: #fde09b;
}

/* ==========================================================================
   PENDING APPROVAL EXECUTIVE DOSSIER LIST (Grounded, Zero Tilt/Bounce)
   ========================================================================== */
.ap-docket-list {
  display: grid;
  gap: 16px;
}
.ap-docket-row {
  position: relative;
  display: grid;
  gap: 0;
  border-radius: 18px;
  overflow: hidden;
  background: linear-gradient(165deg, rgba(22, 24, 33, 0.82) 0%, rgba(12, 14, 20, 0.9) 100%);
  border: 1px solid rgba(255, 255, 255, 0.09);
  box-shadow: 0 24px 54px -28px rgba(0, 0, 0, 0.8), inset 0 1px 0 rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(20px);
  transition: border-color 0.2s ease;
}
.ap-docket-row:hover {
  border-color: rgba(245, 184, 78, 0.32);
}
.ap-row-top-sheen {
  position: absolute;
  top: 0;
  left: 8%;
  right: 8%;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(245, 184, 78, 0.4), transparent);
  opacity: 0.5;
  pointer-events: none;
  transition: opacity 0.2s ease;
}
.ap-docket-row:hover .ap-row-top-sheen {
  opacity: 0.95;
}

.ap-row-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 22px 28px 18px;
}
.ap-row-title-block {
  display: grid;
  gap: 8px;
  min-width: 0;
}
.ap-row-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.ap-row-head h2 {
  font-size: 20px;
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: -0.01em;
  color: #ffffff;
}

.ap-ver-tag {
  display: inline-flex;
  align-items: center;
  padding: 3px 9px;
  border-radius: 6px;
  font: 700 11.5px/1 ui-monospace, Consolas, monospace;
  background: rgba(255, 255, 255, 0.07);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.85);
}
.ap-ver-tag.gold {
  background: rgba(245, 176, 56, 0.12);
  border-color: rgba(245, 176, 56, 0.3);
  color: #f8d486;
}

.ap-status-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 6px;
  font-size: 11.5px;
  font-weight: 600;
}
.ap-status-chip i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
}
.ap-status-chip.ready {
  background: rgba(34, 197, 94, 0.1);
  border: 1px solid rgba(52, 211, 153, 0.25);
  color: #86efac;
}
.ap-status-chip.ready i {
  background: #34d399;
}
.ap-status-chip.pending {
  background: rgba(245, 176, 56, 0.1);
  border: 1px solid rgba(245, 176, 56, 0.26);
  color: #fde09b;
}
.ap-status-chip.pending i {
  background: #f5b038;
}
.ap-status-chip.warn {
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(248, 113, 113, 0.26);
  color: #fca5a5;
}
.ap-status-chip.warn i {
  background: #f87171;
}

.ap-row-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.5);
}
.ap-row-meta strong {
  color: rgba(255, 255, 255, 0.88);
  font-weight: 600;
}
.ap-row-meta code {
  font: 12px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.36);
}
.ap-sep {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.22);
}

/* Seamless Hairline Editorial Readout (Zero Nested Boxes) */
.ap-editorial-readout {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  background: rgba(8, 10, 15, 0.34);
}
.ap-editorial-readout.dual {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.ap-readout-col {
  display: grid;
  gap: 6px;
  padding: 16px 28px 18px;
}
.ap-editorial-readout.dual .ap-readout-col + .ap-readout-col {
  border-left: 1px solid rgba(255, 255, 255, 0.07);
}
.ap-readout-label {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: rgba(255, 255, 255, 0.48);
}
.ap-readout-label i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
}
.ap-readout-label.emerald i {
  background: #34d399;
}
.ap-readout-label.gold i {
  background: #f5b038;
}
.ap-readout-col p {
  font-size: 13.5px;
  line-height: 1.65;
  color: rgba(255, 255, 255, 0.84);
}

.ap-primary-btn {
  flex-shrink: 0;
  padding: 10px 22px;
  border-radius: 999px;
  border: 1px solid rgba(255, 232, 178, 0.38);
  background: linear-gradient(135deg, #f8c85c 0%, #e08d16 100%);
  color: #161005;
  font-size: 13.5px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
  box-shadow: 0 6px 20px -8px rgba(245, 176, 56, 0.5);
  transition: filter 0.16s ease, box-shadow 0.16s ease;
}
.ap-primary-btn:hover {
  filter: brightness(1.07);
  box-shadow: 0 8px 26px -6px rgba(245, 176, 56, 0.68);
}

/* ==========================================================================
   BOARDUI NOTIFICATION CENTER UNIFIED FEED (History Mode)
   ========================================================================== */
.ap-history-stage {
  display: grid;
}
.ap-feed-shell {
  border-radius: 16px;
  overflow: hidden;
  background: rgba(17, 18, 22, 0.88);
  border: 1px solid rgba(255, 255, 255, 0.08);
  box-shadow: 0 24px 54px -28px rgba(0, 0, 0, 0.78);
  backdrop-filter: blur(18px);
}
.ap-feed-group + .ap-feed-group {
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}
.ap-feed-date {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 22px;
  background: rgba(255, 255, 255, 0.028);
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}
.ap-feed-date h2 {
  font-size: 12.5px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: rgba(255, 255, 255, 0.72);
}
.ap-feed-date small {
  font: 600 11.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.4);
}
.ap-feed-list {
  display: grid;
}
.ap-feed-row {
  display: grid;
  grid-template-columns: 36px minmax(0, 1fr) auto;
  align-items: center;
  gap: 16px;
  padding: 16px 22px;
  transition: background 0.16s ease;
}
.ap-feed-row + .ap-feed-row {
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.ap-feed-row:hover {
  background: rgba(255, 255, 255, 0.028);
}
.ap-feed-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.ap-feed-icon.approved {
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.24);
  color: #6ee7b7;
}
.ap-feed-icon.returned {
  background: rgba(239, 68, 68, 0.12);
  border: 1px solid rgba(248, 113, 113, 0.26);
  color: #fca5a5;
}

.ap-feed-main {
  display: grid;
  gap: 5px;
  min-width: 0;
}
.ap-feed-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.ap-feed-head h3 {
  font-size: 15.5px;
  font-weight: 600;
  color: #ffffff;
}
.ap-outcome-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 600;
}
.ap-outcome-pill.approved {
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.24);
  color: #86efac;
}
.ap-outcome-pill.returned {
  background: rgba(239, 68, 68, 0.12);
  border: 1px solid rgba(248, 113, 113, 0.26);
  color: #fca5a5;
}
.ap-feed-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.5);
}
.ap-feed-meta time {
  font: 600 12px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.7);
}
.ap-feed-meta code {
  font: 11.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.36);
}
.ap-feed-note {
  font-size: 13px;
  line-height: 1.55;
  color: rgba(255, 255, 255, 0.78);
}

.ap-feed-side {
  display: flex;
  align-items: center;
  gap: 10px;
}
.ap-sign-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 6px;
  font-size: 11.5px;
  font-weight: 600;
}
.ap-sign-pill i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
}
.ap-sign-pill.done {
  background: rgba(34, 197, 94, 0.1);
  border: 1px solid rgba(52, 211, 153, 0.24);
  color: #86efac;
}
.ap-sign-pill.done i {
  background: #34d399;
}
.ap-sign-pill.wait {
  background: rgba(245, 176, 56, 0.1);
  border: 1px solid rgba(245, 176, 56, 0.26);
  color: #fde09b;
}
.ap-sign-pill.wait i {
  background: #f5b038;
}
.ap-ghost-btn {
  padding: 6px 13px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.11);
  background: rgba(255, 255, 255, 0.04);
  color: rgba(255, 255, 255, 0.84);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, border-color 0.16s ease, color 0.16s ease;
}
.ap-ghost-btn:hover {
  border-color: rgba(245, 184, 78, 0.42);
  background: rgba(245, 176, 56, 0.12);
  color: #fde09b;
}

/* Empty State */
.ap-empty-glass {
  display: grid;
  justify-items: center;
  text-align: center;
  gap: 8px;
  padding: 52px 24px;
  border-radius: 18px;
  background: linear-gradient(160deg, rgba(22, 25, 34, 0.76) 0%, rgba(12, 14, 20, 0.86) 100%);
  border: 1px solid rgba(255, 255, 255, 0.09);
  backdrop-filter: blur(16px);
}
.ap-empty-glass h3 {
  font-size: 17px;
  font-weight: 700;
  color: #ffffff;
}
.ap-empty-glass p {
  max-width: 420px;
  font-size: 13.5px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.54);
}

@media (max-width: 900px) {
  .ap-row-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 14px;
  }
  .ap-editorial-readout.dual {
    grid-template-columns: 1fr;
  }
  .ap-editorial-readout.dual .ap-readout-col + .ap-readout-col {
    border-left: 0;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
  }
  .ap-feed-row {
    grid-template-columns: 32px minmax(0, 1fr);
    gap: 12px;
  }
  .ap-feed-side {
    grid-column: 1 / -1;
    justify-content: space-between;
    padding-top: 8px;
    border-top: 1px solid rgba(255, 255, 255, 0.05);
  }
}
</style>
