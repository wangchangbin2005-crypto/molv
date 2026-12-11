<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Contract } from './types'

const props = defineProps<{
  rows: Contract[]
  total: number
  types: Record<string, { name: string }>
  states: Record<string, string>
  canCreate: boolean
  approval: boolean
}>()
defineEmits<{ open: [contract: Contract]; create: [] }>()
const search = defineModel<string>('search', { required: true })
const kind = defineModel<string>('kind', { required: true })
const filter = defineModel<string>('filter', { required: true })

type QuickTab = 'all' | 'active' | 'signing' | 'done'
const quickTab = ref<QuickTab>('all')
const viewMode = ref<'table' | 'cards'>('table')

function matchesGroup(c: Contract, tab: QuickTab) {
  if (tab === 'all') return true
  if (tab === 'active') return ['draft', 'review', 'returned', 'approval'].includes(c.status)
  if (tab === 'signing') return ['approved'].includes(c.status)
  if (tab === 'done') return ['signed', 'archived'].includes(c.status)
  return true
}

const activeCount = computed(() => props.rows.filter(c => matchesGroup(c, 'active')).length)
const signingCount = computed(() => props.rows.filter(c => matchesGroup(c, 'signing')).length)
const doneCount = computed(() => props.rows.filter(c => matchesGroup(c, 'done')).length)

const quickTabs = computed(() => [
  { id: 'all' as QuickTab, label: '全部', count: props.rows.length },
  { id: 'active' as QuickTab, label: '流转中', count: activeCount.value },
  { id: 'signing' as QuickTab, label: '待签署', count: signingCount.value },
  { id: 'done' as QuickTab, label: '已签归档', count: doneCount.value },
])

const displayedRows = computed(() =>
  quickTab.value === 'all' ? props.rows : props.rows.filter(c => matchesGroup(c, quickTab.value)),
)

/* Smart Differentiated Compliance & Progress Ring per Contract */
const ringR = 28
const ringC = 2 * Math.PI * ringR

function contractScore(c: Contract) {
  const latestVer = c.versions.at(-1)
  const alerts = latestVer?.rule_alerts || []
  const highCount = alerts.filter(a => a.level === 'high').length
  const reviewCount = c.reviews?.filter(r => r.version === latestVer?.number).length || 0

  if (c.status === 'archived') {
    return { score: 100, tone: 'emerald', sub: '已归档' }
  }
  if (c.status === 'signed') {
    const obs = c.obligations || []
    if (obs.length) {
      const done = obs.filter(o => o.status === 'done').length
      const pct = Math.max(20, Math.round((done / obs.length) * 100))
      return { score: pct, tone: 'emerald', sub: `履约 ${done}/${obs.length}` }
    }
    return { score: 96, tone: 'emerald', sub: '履约中' }
  }
  if (c.status === 'approved') {
    return { score: 92, tone: 'gold', sub: '待签署' }
  }
  if (c.status === 'returned') {
    const score = Math.max(54, Math.min(82, 82 - reviewCount * 4 - highCount * 6))
    return { score, tone: 'amber', sub: '待修订' }
  }
  if (c.status === 'voided') {
    return { score: 0, tone: 'rose', sub: '已作废' }
  }
  const score = Math.max(46, Math.min(88, 88 - highCount * 8 - (alerts.length - highCount) * 3))
  return {
    score,
    tone: score >= 76 ? 'gold' : 'rose',
    sub: alerts.length ? `${alerts.length}项告警` : '审查中',
  }
}

function ringOffset(score: number) {
  return ringC * (1 - Math.max(0, Math.min(100, score)) / 100)
}

function clear() {
  search.value = ''
  kind.value = ''
  filter.value = ''
  quickTab.value = 'all'
}

function toggleQuick(tab: QuickTab) {
  filter.value = ''
  quickTab.value = quickTab.value === tab && tab !== 'all' ? 'all' : tab
}

function statusTone(status: string) {
  if (['signed', 'archived'].includes(status)) return 'emerald'
  if (['returned', 'approved'].includes(status)) return 'amber'
  if (['review', 'approval'].includes(status)) return 'indigo'
  if (status === 'voided') return 'rose'
  return 'neutral'
}

function shortDate(iso?: string) {
  if (!iso) return '近期更新'
  return iso.slice(0, 10)
}

function cardExcerpt(c: Contract) {
  const clauses = c.versions.at(-1)?.clauses || []
  const first = clauses.find(cl => cl.id !== '0' && cl.text?.trim()) || clauses[0]
  if (!first?.text) return '点击查看完整合同文本与流转留痕'
  const clean = first.text.replace(/\s+/g, ' ').trim()
  return clean.length > 42 ? clean.slice(0, 42) + '…' : clean
}
</script>

<template>
  <div class="lw-ledger-stage">
    <!-- Unified Obsidian-Graphite Studio Backdrop -->
    <Teleport to="body">
      <div class="ld-studio-bg" aria-hidden="true">
        <div class="ld-bg-glow"></div>
        <div class="ld-bg-dots"></div>
      </div>
    </Teleport>

    <!-- Sleek Single-Row Control Bar (Zero View-Switch Clutter) -->
    <header class="ld-control-bar">
      <div class="ld-ctrl-left">
        <h1>{{ approval ? '审批台账' : '合同台账' }}</h1>
        <div class="ld-tabs" role="tablist" aria-label="快捷状态筛选">
          <button
            v-for="t in quickTabs"
            :key="t.id"
            type="button"
            role="tab"
            :aria-selected="quickTab === t.id"
            :class="{ on: quickTab === t.id }"
            @click="toggleQuick(t.id)"
          >
            <span>{{ t.label }}</span>
            <em>{{ t.count }}</em>
          </button>
        </div>
      </div>

      <div class="ld-ctrl-right">
        <label class="ld-search">
          <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
            <circle cx="9" cy="9" r="5.8" />
            <path d="M13.5 13.5L17 17" stroke-linecap="round" />
          </svg>
          <input v-model="search" aria-label="搜索合同" placeholder="搜索合同名称或相对方…" />
        </label>
        <select v-model="kind" class="ld-select" aria-label="合同类型">
          <option value="">全部类型</option>
          <option v-for="(info, id) in types" :key="id" :value="id">{{ info.name }}</option>
        </select>
        <div class="ld-view-switch" role="group" aria-label="切换视图">
          <button type="button" :class="{ on: viewMode === 'table' }" @click="viewMode = 'table'">表格</button>
          <button type="button" :class="{ on: viewMode === 'cards' }" @click="viewMode = 'cards'">卡片</button>
        </div>
        <button v-if="search || kind || filter || quickTab !== 'all'" type="button" class="ld-reset" @click="clear">重置</button>
        <button v-if="canCreate" type="button" class="ld-create-btn" @click="$emit('create')">＋ 新建</button>
      </div>
    </header>

    <!-- BoardUI High-Density Data Table View -->
    <section v-if="displayedRows.length && viewMode === 'table'" class="ld-table-shell" aria-label="合同台账表格">
      <table v-row-spot class="ld-table">
        <thead>
          <tr>
            <th>合同名称 / 相对方</th>
            <th>类型与版本</th>
            <th>当前状态</th>
            <th>完成 / 合规度</th>
            <th>最近更新</th>
            <th class="num">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in displayedRows" :key="c.id" class="ld-tr fx-spot-row" @click="$emit('open', c)">
            <td>
              <div class="ld-td-title">
                <strong>{{ c.title }}</strong>
                <small>{{ c.party || '相对方待确认' }}<template v-if="c.our_role"> · {{ c.our_role }}</template></small>
              </div>
            </td>
            <td>
              <div class="ld-td-meta">
                <span>{{ types[c.kind]?.name || '标准合同' }}</span>
                <span class="ld-ver-mini">V{{ c.versions.at(-1)?.number ?? 1 }}</span>
              </div>
            </td>
            <td>
              <span class="ld-status compact" :class="statusTone(c.status)">
                <i aria-hidden="true"></i>{{ states[c.status] || c.status }}
              </span>
            </td>
            <td>
              <div class="ld-td-prog" :class="contractScore(c).tone">
                <div class="ld-prog-track">
                  <i :style="{ width: contractScore(c).score + '%' }"></i>
                </div>
                <span><b>{{ contractScore(c).score }}%</b><em>{{ contractScore(c).sub }}</em></span>
              </div>
            </td>
            <td>
              <time class="ld-td-date">{{ shortDate(c.versions.at(-1)?.at || c.created) }}</time>
            </td>
            <td class="num">
              <button type="button" class="ld-row-btn" @click.stop="$emit('open', c)">查看 →</button>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- Refined 3-Column Obsidian Glowing-Ring Contract Card Wall -->
    <section v-else-if="displayedRows.length" class="ld-card-grid" aria-label="合同卡片墙">
      <article
        v-for="c in displayedRows"
        :key="c.id"
        class="ld-card"
        :data-tone="contractScore(c).tone"
        @click="$emit('open', c)"
      >
        <div class="ld-card-top">
          <div class="ld-card-head">
            <div class="ld-head-badges">
              <span class="ld-status compact" :class="statusTone(c.status)">
                <i aria-hidden="true"></i>{{ states[c.status] || c.status }}
              </span>
              <span class="ld-ver-mini">V{{ c.versions.at(-1)?.number ?? 1 }}</span>
            </div>
            <h2>{{ c.title }}</h2>
            <p class="ld-card-party">
              <span>{{ c.party || '相对方待确认' }}</span>
              <template v-if="c.our_role"><i>·</i><span>{{ c.our_role }}</span></template>
            </p>
            <p class="ld-card-excerpt">{{ cardExcerpt(c) }}</p>
          </div>
          <span class="ld-card-arrow" aria-hidden="true">→</span>
        </div>

        <div class="ld-card-bottom">
          <div class="ld-card-meta">
            <div class="ld-card-chips">
              <span v-if="types[c.kind]?.name" class="ld-chip-dark">{{ types[c.kind].name }}</span>
              <span class="ld-chip-dark">{{ c.versions.at(-1)?.clauses?.length || 0 }} 条款</span>
              <span v-if="c.versions.length > 1" class="ld-chip-dark">{{ c.versions.length }} 版留痕</span>
            </div>
            <div class="ld-card-foot">更新于 {{ shortDate(c.versions.at(-1)?.at || c.created) }}</div>
          </div>

          <!-- Precision Glowing Compliance / Progress Ring -->
          <div class="ld-ring" :class="contractScore(c).tone" :title="contractScore(c).sub + ' ' + contractScore(c).score + '%'">
            <svg viewBox="0 0 70 70" aria-hidden="true">
              <circle class="ld-ring-outer" cx="35" cy="35" r="33" stroke-dasharray="1.5 5.5" />
              <circle class="ld-ring-track" cx="35" cy="35" :r="ringR" />
              <circle
                class="ld-ring-fill"
                cx="35"
                cy="35"
                :r="ringR"
                :stroke-dasharray="ringC"
                :stroke-dashoffset="ringOffset(contractScore(c).score)"
                transform="rotate(-90 35 35)"
              />
            </svg>
            <div class="ld-ring-text">
              <strong>{{ contractScore(c).score }}<em>%</em></strong>
              <small>{{ contractScore(c).sub }}</small>
            </div>
          </div>
        </div>
      </article>
    </section>

    <div v-else class="ld-empty-panel">
      <p>{{ total ? '当前筛选条件下暂无匹配合同。' : '当前还没有可查看的合同记录。' }}</p>
      <button v-if="search || kind || filter || quickTab !== 'all'" type="button" class="ld-reset" @click="clear">查看全部合同</button>
    </div>
  </div>
</template>

<style scoped>
/* ==========================================================================
   Unified Obsidian-Graphite Studio Backdrop
   ========================================================================== */
.ld-studio-bg {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  overflow: hidden;
  background: linear-gradient(160deg, #1b1d24 0%, #13151b 54%, #0e1015 100%);
}
.ld-bg-glow {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(ellipse 68% 44% at 50% 0%, rgba(246, 207, 130, 0.11) 0%, transparent 70%),
    radial-gradient(ellipse 52% 38% at 86% 84%, rgba(52, 211, 153, 0.08) 0%, transparent 66%);
}
.ld-bg-dots {
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgba(255, 255, 255, 0.045) 1px, transparent 1px);
  background-size: 28px 28px;
  mask-image: radial-gradient(ellipse 92% 86% at 50% 45%, rgba(0, 0, 0, 0.55) 0%, transparent 88%);
  -webkit-mask-image: radial-gradient(ellipse 92% 86% at 50% 45%, rgba(0, 0, 0, 0.55) 0%, transparent 88%);
}

.lw-ledger-stage {
  position: relative;
  z-index: 1;
  display: grid;
  gap: 18px;
  color: #f4f5f7;
  font-family: "Inter", "PingFang SC", "Microsoft YaHei UI", -apple-system, sans-serif;
}

/* BoardUI View Switcher & High-Density Data Table */
.ld-view-switch {
  display: inline-flex;
  align-items: center;
  padding: 3px;
  border-radius: 10px;
  background: #0b0c10;
  border: 1px solid rgba(255, 255, 255, 0.09);
}
.ld-view-switch button {
  padding: 5px 11px;
  border-radius: 7px;
  border: 0;
  background: transparent;
  color: rgba(255, 255, 255, 0.6);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, color 0.16s ease;
}
.ld-view-switch button:hover {
  color: #ffffff;
}
.ld-view-switch button.on {
  background: rgba(255, 255, 255, 0.11);
  color: #ffffff;
}

.ld-table-shell {
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.075);
  box-shadow: 0 22px 48px -28px rgba(0, 0, 0, 0.78);
  overflow-x: auto;
}
.ld-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
}
.ld-table thead th {
  padding: 12px 18px;
  font-size: 12px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.46);
  background: rgba(255, 255, 255, 0.024);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  white-space: nowrap;
}
.ld-table thead th.num,
.ld-table tbody td.num {
  text-align: right;
}
.ld-tr {
  cursor: pointer;
  transition: background 0.15s ease;
}
.ld-tr + .ld-tr td {
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.ld-tr:hover {
  background: rgba(255, 255, 255, 0.028);
}
.ld-table tbody td {
  padding: 14px 18px;
  vertical-align: middle;
}
.ld-td-title {
  display: grid;
  gap: 3px;
  max-width: 420px;
}
.ld-td-title strong {
  font-size: 14px;
  font-weight: 600;
  color: #ffffff;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ld-td-title small {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.48);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ld-td-meta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.72);
  white-space: nowrap;
}
.ld-td-prog {
  display: grid;
  gap: 5px;
  min-width: 132px;
}
.ld-prog-track {
  height: 5px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.07);
  overflow: hidden;
}
.ld-prog-track i {
  display: block;
  height: 100%;
  border-radius: 999px;
}
.ld-td-prog.emerald .ld-prog-track i { background: #34d399; }
.ld-td-prog.gold .ld-prog-track i { background: #f5b038; }
.ld-td-prog.amber .ld-prog-track i { background: #fb923c; }
.ld-td-prog.rose .ld-prog-track i { background: #f87171; }
.ld-td-prog span {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.ld-td-prog b {
  font: 700 12px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.88);
}
.ld-td-prog em {
  font-style: normal;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.44);
}
.ld-td-date {
  font: 500 12px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.48);
  white-space: nowrap;
}
.ld-row-btn {
  padding: 5px 12px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.11);
  background: rgba(255, 255, 255, 0.04);
  color: rgba(255, 255, 255, 0.84);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}
.ld-row-btn:hover {
  border-color: rgba(245, 184, 78, 0.44);
  background: rgba(245, 176, 56, 0.12);
  color: #fde09b;
}

/* ==========================================================================
   Compact Single-Row Control Bar
   ========================================================================== */
.ld-control-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  padding: 13px 20px;
  border-radius: 16px;
  background: linear-gradient(168deg, rgba(32, 35, 43, 0.88) 0%, rgba(20, 22, 28, 0.94) 100%);
  backdrop-filter: blur(22px);
  border: 1px solid rgba(255, 255, 255, 0.085);
  box-shadow: 0 18px 40px -22px rgba(0, 0, 0, 0.62), inset 0 1px 0 rgba(255, 255, 255, 0.09);
}
.ld-ctrl-left {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}
.ld-ctrl-left h1 {
  margin: 0;
  font-size: 19px;
  font-weight: 780;
  letter-spacing: -0.02em;
  color: #ffffff;
}
.ld-ctrl-right {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}

.ld-tabs {
  display: inline-flex;
  padding: 3px;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.34);
  border: 1px solid rgba(255, 255, 255, 0.08);
  gap: 2px;
}
.ld-tabs button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 11px !important;
  border-radius: 999px !important;
  border: 1px solid transparent !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.56) !important;
  font-size: 12px;
  font-weight: 600;
  transition: background 0.15s, color 0.15s;
}
.ld-tabs button em {
  font-style: normal;
  font-size: 11px;
  opacity: 0.72;
  font-variant-numeric: tabular-nums;
}
.ld-tabs button:hover:not(.on) { color: rgba(255, 255, 255, 0.90) !important; }
.ld-tabs button.on {
  background: rgba(245, 166, 35, 0.18) !important;
  border-color: rgba(248, 196, 86, 0.36) !important;
  color: #ffe2a4 !important;
}

.ld-search {
  width: 230px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 13px;
  height: 36px;
  border-radius: 999px;
  background: rgba(10, 12, 16, 0.56);
  border: 1px solid rgba(255, 255, 255, 0.10);
  color: rgba(255, 255, 255, 0.44);
}
.ld-search:focus-within {
  border-color: rgba(248, 196, 86, 0.46);
}
.ld-search svg { width: 14px; height: 14px; flex: none; }
.ld-search input {
  flex: 1; min-width: 0; border: 0 !important; background: transparent !important;
  padding: 0 !important; font-size: 12.5px; color: #ffffff !important; outline: none !important; box-shadow: none !important;
}
.ld-search input::placeholder { color: rgba(255, 255, 255, 0.38); }

.ld-select {
  height: 36px;
  padding: 0 26px 0 13px !important;
  border-radius: 999px !important;
  background: rgba(10, 12, 16, 0.56) !important;
  border: 1px solid rgba(255, 255, 255, 0.10) !important;
  color: rgba(255, 255, 255, 0.84) !important;
  font-size: 12px;
  font-weight: 550;
  cursor: pointer;
}
.ld-select option { background: #1d1f26; color: #ffffff; }

.ld-reset {
  height: 36px;
  padding: 0 12px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.12) !important;
  background: rgba(255, 255, 255, 0.05) !important;
  color: rgba(255, 255, 255, 0.76) !important;
  font-size: 12px;
  font-weight: 600;
}
.ld-create-btn {
  height: 36px;
  padding: 0 15px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 232, 180, 0.40) !important;
  background: linear-gradient(135deg, #f9bc50 0%, #ea9012 100%) !important;
  color: #14120c !important;
  font-size: 12.5px;
  font-weight: 750;
}

/* ==========================================================================
   Refined 3-Column Obsidian Glowing-Ring Card Wall
   ========================================================================== */
.ld-card-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.ld-card {
  position: relative;
  overflow: hidden;
  padding: 20px 22px 18px;
  border-radius: 18px;
  background:
    radial-gradient(circle 130px at 88% 82%, var(--card-glow, rgba(246, 196, 83, 0.14)), transparent 72%),
    linear-gradient(156deg, rgba(38, 41, 51, 0.92) 0%, rgba(20, 22, 29, 0.96) 100%);
  backdrop-filter: blur(22px);
  border: 1px solid rgba(255, 255, 255, 0.10);
  box-shadow:
    0 20px 44px -24px rgba(0, 0, 0, 0.74),
    inset 0 1px 0 rgba(255, 255, 255, 0.12);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 14px;
  cursor: pointer;
  transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.2s ease, box-shadow 0.2s ease;
}
.ld-card[data-tone="emerald"] { --card-glow: rgba(52, 211, 153, 0.16); }
.ld-card[data-tone="gold"] { --card-glow: rgba(246, 196, 83, 0.16); }
.ld-card[data-tone="amber"] { --card-glow: rgba(245, 158, 11, 0.16); }
.ld-card[data-tone="rose"] { --card-glow: rgba(251, 113, 133, 0.16); }
/* Subtle top hairline sheen */
.ld-card::before {
  content: "";
  position: absolute;
  top: 0;
  left: 14%;
  right: 14%;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.26), transparent);
  transition: background 0.22s ease;
}
.ld-card:hover {
  transform: translateY(-3px);
  border-color: rgba(248, 196, 86, 0.42);
  box-shadow:
    0 28px 56px -22px rgba(0, 0, 0, 0.82),
    inset 0 1px 0 rgba(255, 232, 180, 0.18);
}
.ld-card:hover::before {
  background: linear-gradient(90deg, transparent, rgba(248, 196, 86, 0.72), transparent);
}
.ld-card-excerpt {
  margin: 2px 0 0;
  font-size: 11.5px;
  line-height: 1.5;
  color: rgba(255, 255, 255, 0.44);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ld-card-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.ld-card-head {
  display: grid;
  gap: 7px;
  min-width: 0;
}
.ld-head-badges {
  display: flex;
  align-items: center;
  gap: 7px;
}
.ld-ver-mini {
  padding: 2px 7px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.07);
  color: rgba(255, 255, 255, 0.64);
  font-family: ui-monospace, Consolas, monospace;
  font-size: 10.5px;
  font-weight: 700;
}
.ld-card-head h2 {
  margin: 0;
  font-size: 15.5px;
  font-weight: 740;
  color: #ffffff;
  line-height: 1.38;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.ld-card-party {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.54);
}
.ld-card-party i { font-style: normal; opacity: 0.40; }

.ld-card-arrow {
  flex: none;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.09);
  color: rgba(255, 255, 255, 0.56);
  font-size: 13px;
  display: grid;
  place-items: center;
  transition: background 0.16s, border-color 0.16s, color 0.16s, transform 0.16s;
}
.ld-card:hover .ld-card-arrow {
  background: rgba(245, 166, 35, 0.22);
  border-color: rgba(248, 196, 86, 0.46);
  color: #ffe2a4;
  transform: translateX(2px);
}

.ld-card-bottom {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 14px;
  padding-top: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.065);
}
.ld-card-meta {
  display: grid;
  gap: 9px;
  min-width: 0;
  flex: 1;
}
.ld-card-chips {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.ld-chip-dark {
  padding: 3px 9px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.055);
  border: 1px solid rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.70);
  font-size: 10.5px;
  font-weight: 600;
}
.ld-card-foot {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.40);
  font-variant-numeric: tabular-nums;
}

/* Status Pill */
.ld-status {
  display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px;
  border-radius: 999px; font-size: 10.5px; font-weight: 650; white-space: nowrap;
}
.ld-status i { width: 5.5px; height: 5.5px; border-radius: 50%; }
.ld-status.emerald { background: rgba(16, 185, 129, 0.14); color: #6ee7b7; }
.ld-status.emerald i { background: #34d399; }
.ld-status.amber { background: rgba(245, 166, 35, 0.15); color: #fcd388; }
.ld-status.amber i { background: #f59e0b; }
.ld-status.indigo { background: rgba(99, 102, 241, 0.16); color: #a5b4fc; }
.ld-status.indigo i { background: #818cf8; }
.ld-status.rose { background: rgba(244, 63, 94, 0.16); color: #fda4af; }
.ld-status.rose i { background: #fb7185; }
.ld-status.neutral { background: rgba(255, 255, 255, 0.08); color: rgba(255, 255, 255, 0.68); }
.ld-status.neutral i { background: rgba(255, 255, 255, 0.50); }

/* Precision Glowing Ring (Differentiated Emerald / Gold / Amber / Rose) */
.ld-ring {
  position: relative;
  width: 72px;
  height: 72px;
  flex: none;
  display: grid;
  place-items: center;
}
.ld-ring svg {
  width: 72px;
  height: 72px;
  overflow: visible;
}
.ld-ring-outer {
  fill: none;
  stroke: rgba(255, 255, 255, 0.11);
  stroke-width: 1;
}
.ld-ring-track {
  fill: none;
  stroke: rgba(255, 255, 255, 0.08);
  stroke-width: 5.5;
}
.ld-ring-fill {
  fill: none;
  stroke-width: 5.5;
  stroke-linecap: round;
  transition: stroke-dashoffset 0.6s ease;
}
.ld-ring.emerald .ld-ring-fill {
  stroke: #34d399;
  filter: drop-shadow(0 0 8px rgba(52, 211, 153, 0.45));
}
.ld-ring.gold .ld-ring-fill {
  stroke: #f6c453;
  filter: drop-shadow(0 0 8px rgba(246, 196, 83, 0.45));
}
.ld-ring.amber .ld-ring-fill {
  stroke: #f59e0b;
  filter: drop-shadow(0 0 8px rgba(245, 158, 11, 0.45));
}
.ld-ring.rose .ld-ring-fill {
  stroke: #fb7185;
  filter: drop-shadow(0 0 8px rgba(251, 113, 133, 0.45));
}
.ld-ring-text {
  position: absolute;
  inset: 0;
  display: grid;
  place-content: center;
  text-align: center;
}
.ld-ring-text strong {
  font-size: 14.5px;
  font-weight: 800;
  color: #ffffff;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.ld-ring-text strong em {
  font-style: normal;
  font-size: 10px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.60);
}
.ld-ring-text small {
  margin-top: 2px;
  font-size: 9px;
  color: rgba(255, 255, 255, 0.52);
}

.ld-empty-panel {
  padding: 64px 20px;
  text-align: center;
  border-radius: 18px;
  background: rgba(24, 26, 32, 0.86);
  border: 1px solid rgba(255, 255, 255, 0.09);
  display: grid;
  justify-items: center;
  gap: 12px;
  color: rgba(255, 255, 255, 0.56);
}

@media (max-width: 1120px) {
  .ld-card-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 680px) {
  .ld-card-grid { grid-template-columns: 1fr; }
  .ld-search { width: 100%; }
}
</style>
