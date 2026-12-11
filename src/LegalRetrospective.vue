<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { locale, translateString } from './i18n'

type RetroSample = {
  kind: 'edited' | 'retained' | 'manual'
  contract: string
  title: string
  version: number
  clause: string
  issue: string
  detail: string
  at: string
}
type RetroData = {
  contracts_count: number
  reviewed_jobs: number
  ai_suggestions: number
  direct_accept: number
  legal_edited: number
  legal_retained: number
  manual_added: number
  accept_rate: number
  edit_rate: number
  retain_rate: number
  input_alerts: number
  models: string[]
  top_rules: { rule: string; count: number }[]
  samples: RetroSample[]
}

const emit = defineEmits<{ promote: [draft: { title: string; section: string; body: string; applicability: string }] }>()
const data = ref<RetroData | null>(null)
const error = ref('')
const loading = ref(true)
const sampleFilter = ref<'all' | RetroSample['kind']>('all')
const hoveredRule = ref<string | null>(null)
const hoveredStage = ref<string | null>(null)

const kindLabel: Record<RetroSample['kind'], string> = {
  edited: '法务改写',
  retained: '保留原文',
  manual: '人工补漏',
}

const handledTotal = computed(() => (data.value ? data.value.direct_accept + data.value.legal_edited + data.value.legal_retained : 0))
const totalRuleHits = computed(() => (data.value?.top_rules || []).reduce((sum, r) => sum + r.count, 0))
const maxRuleCount = computed(() => Math.max(1, ...(data.value?.top_rules.map(r => r.count) || [1])))

const dispositionStages = computed(() => {
  if (!data.value) return []
  return [
    { id: 'accept', label: '直接采纳', count: data.value.direct_accept, rate: data.value.accept_rate, tone: 'gold' },
    { id: 'retain', label: '保留原文', count: data.value.legal_retained, rate: data.value.retain_rate, tone: 'slate' },
    { id: 'edit', label: '法务改写', count: data.value.legal_edited, rate: data.value.edit_rate, tone: 'emerald' },
  ]
})

const filteredSamples = computed(() =>
  (data.value?.samples || []).filter(s => sampleFilter.value === 'all' || s.kind === sampleFilter.value),
)

const healthScore = computed(() => {
  if (!data.value) return 0
  const base = 62 + Math.round(data.value.accept_rate * 0.34)
  const penalty = Math.min(18, data.value.input_alerts * 6 + Math.max(0, data.value.manual_added - 2) * 2)
  return Math.max(40, Math.min(98, base - penalty))
})
const totalTicks = 28
const litTicks = computed(() => Math.max(1, Math.min(totalTicks, Math.round((healthScore.value / 100) * totalTicks))))

/* BoardUI Activity Rings Geometry (Dual Concentric Rings) */
const outerR = 62
const outerC = 2 * Math.PI * outerR
const outerOffset = computed(() => {
  const pct = Math.max(0, Math.min(100, data.value?.accept_rate || 0))
  return outerC * (1 - pct / 100)
})
const innerR = 47
const innerC = 2 * Math.PI * innerR
const innerOffset = computed(() => {
  const pct = Math.max(0, Math.min(100, (data.value?.retain_rate || 0) + (data.value?.edit_rate || 0)))
  return innerC * (1 - pct / 100)
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const res = await fetch('/api/legal/retrospective')
    if (!res.ok) throw new Error('无法读取复盘数据')
    data.value = await res.json()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}
onMounted(load)

function promoteToPolicy(item: RetroSample) {
  if (locale.value === 'en') {
    const kindEn: Record<string, string> = { rewrite: 'Legal Rewrite', keep: 'Keep Original', added: 'Manual Addition' }
    const issueEn = translateString(item.issue)
    emit('promote', {
      title: 'Legal Review Playbook',
      section: `Clause ${item.clause} · ${kindEn[item.kind] || translateString(kindLabel[item.kind])}`,
      body: translateString(item.detail || item.issue),
      applicability: `Source Contract: ${translateString(item.title)} (V${item.version}); Original AI Note: ${issueEn.slice(0, 140)}`,
    })
    return
  }
  emit('promote', {
    title: '合同审查经验沉淀',
    section: `条款 ${item.clause} · ${kindLabel[item.kind]}`,
    body: item.detail || item.issue,
    applicability: `来源合同：${item.title}（V${item.version}）；原 AI 提示：${item.issue.slice(0, 120)}`,
  })
}
</script>

<template>
  <div class="bu-retro">
    <!-- Subtle Dark Obsidian Ambient Backdrop -->
    <Teleport to="body">
      <div class="bu-backdrop" aria-hidden="true">
        <div class="bu-glow-a"></div>
        <div class="bu-glow-b"></div>
        <div class="bu-grid"></div>
      </div>
    </Teleport>

    <!-- Single-Row BoardUI Header -->
    <header class="bu-header">
      <div class="bu-header-left">
        <h1>法务复盘与风控</h1>
        <span v-if="data" class="bu-header-meta">{{ locale === 'en' ? `Covering ${data.contracts_count} Contracts · ${data.reviewed_jobs} Review Rounds` : `覆盖 ${data.contracts_count} 份合同 · ${data.reviewed_jobs} 轮审查` }}</span>
      </div>
      <div class="bu-header-right">
        <span v-if="data?.models?.length" class="bu-model-pill">{{ data.models.join(' · ') }}</span>
        <button type="button" class="bu-refresh-btn" :disabled="loading" @click="load">
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
            <path d="M13.2 8a5.2 5.2 0 1 1-1.3-3.4M13.2 2.8v2.6h-2.6" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
          <span>{{ loading ? '刷新中…' : '刷新统计' }}</span>
        </button>
      </div>
    </header>

    <p v-if="error" class="message error" role="alert">{{ error }}</p>
    <div v-if="loading && !data" class="bu-loading">正在汇总复盘指标…</div>

    <template v-else-if="data">
      <!-- BoardUI Analytics Bento Grid with Aceternity Glowing Effect -->
      <section v-bento-glow class="bu-bento">
        <div class="bu-bento-main">
          <!-- Top Row: 3 BoardUI Specialized Cards -->
          <div class="bu-row-3">
            <!-- 1. BoardUI Bar List Card: 高频规则命中 -->
            <article class="bu-card fx-glow-card fx-tone-gold">
              <div class="bu-card-head">
                <div>
                  <span class="bu-card-kicker">高频规则命中</span>
                  <div class="bu-headline-row">
                    <strong>{{ totalRuleHits }}</strong>
                    <small>处检出</small>
                  </div>
                </div>
                <span class="bu-chip muted">{{ data.top_rules.length }} 类</span>
              </div>

              <div v-if="data.top_rules.length" class="bu-barlist" @mouseleave="hoveredRule = null">
                <div
                  v-for="(r, idx) in data.top_rules.slice(0, 4)"
                  :key="r.rule"
                  class="bu-barlist-row"
                  :class="{ dimmed: hoveredRule && hoveredRule !== r.rule }"
                  @mouseenter="hoveredRule = r.rule"
                >
                  <div
                    class="bu-barlist-fill"
                    :class="{ lead: idx === 0 }"
                    :style="{ width: Math.max(10, Math.round((r.count / maxRuleCount) * 100)) + '%' }"
                  ></div>
                  <span class="bu-barlist-name" :title="r.rule">{{ r.rule }}</span>
                  <span class="bu-barlist-val">
                    <b>{{ r.count }}</b>
                    <em>{{ totalRuleHits ? Math.round((r.count / totalRuleHits) * 100) : 0 }}%</em>
                  </span>
                </div>
              </div>
              <p v-else class="bu-empty-mini">暂无规则告警</p>
            </article>

            <!-- 2. BoardUI Stage Bars Card: 审查处理构成 -->
            <article class="bu-card fx-glow-card fx-tone-slate">
              <div class="bu-card-head">
                <div>
                  <span class="bu-card-kicker">审查处理构成</span>
                  <div class="bu-headline-row">
                    <strong>{{ handledTotal }}</strong>
                    <small>条处理</small>
                  </div>
                </div>
                <span class="bu-chip muted">占比分布</span>
              </div>

              <div class="bu-stages" @mouseleave="hoveredStage = null">
                <div
                  v-for="st in dispositionStages"
                  :key="st.id"
                  class="bu-stage-item"
                  :class="{ dimmed: hoveredStage && hoveredStage !== st.id }"
                  @mouseenter="hoveredStage = st.id"
                >
                  <div class="bu-stage-top">
                    <span class="bu-stage-name"><i :class="st.tone"></i>{{ st.label }}</span>
                    <span class="bu-stage-nums"><b>{{ st.count }}</b> <em>{{ st.rate }}%</em></span>
                  </div>
                  <div class="bu-stage-track">
                    <div class="bu-stage-bar" :class="st.tone" :style="{ width: Math.max(4, st.rate) + '%' }"></div>
                  </div>
                </div>
              </div>
            </article>

            <!-- 3. BoardUI Stat Card (Footer Variant): 安全与人工兜底 -->
            <article class="bu-card bu-card-footer-variant fx-glow-card fx-tone-emerald">
              <div class="bu-card-body">
                <div class="bu-card-head">
                  <span class="bu-card-kicker">安全与人工兜底</span>
                  <span class="bu-chip emerald"><i aria-hidden="true"></i>正常</span>
                </div>

                <div class="bu-kv-list">
                  <div class="bu-kv-row">
                    <span>AI 累计建议</span>
                    <b>{{ data.ai_suggestions }} 条</b>
                  </div>
                  <div class="bu-kv-row">
                    <span>人工补漏条款</span>
                    <b>{{ data.manual_added }} 条</b>
                  </div>
                  <div class="bu-kv-row">
                    <span>输入层注入拦截</span>
                    <b :class="{ warn: data.input_alerts > 0 }">{{ data.input_alerts }} 次</b>
                  </div>
                </div>
              </div>

              <div class="bu-inset-footer">
                <span>可沉淀复审样本</span>
                <span class="bu-chip gold">{{ data.samples.length }} 条</span>
              </div>
            </article>
          </div>

          <!-- Bottom Row: BoardUI Precision Score Strip (Sleep Score inspired) -->
          <article class="bu-card bu-health-card fx-glow-card fx-tone-champagne">
            <div class="bu-health-top">
              <div class="bu-health-title">
                <span class="bu-card-kicker">风控健康度 · 三层内控综合评估</span>
                <div class="bu-health-score">
                  <strong>{{ healthScore }}</strong>
                  <small>/ 100</small>
                  <span class="bu-chip" :class="healthScore >= 80 ? 'emerald' : 'gold'">{{ healthScore >= 80 ? '稳健' : '关注' }}</span>
                </div>
              </div>

              <div class="bu-health-subtiles">
                <div class="bu-subtile">
                  <span>规则类别</span>
                  <b>{{ data.top_rules.length }} 类</b>
                </div>
                <div class="bu-subtile">
                  <span>法务改写率</span>
                  <b>{{ data.edit_rate }}%</b>
                </div>
                <div class="bu-subtile">
                  <span>保留原文率</span>
                  <b>{{ data.retain_rate }}%</b>
                </div>
              </div>
            </div>

            <div class="bu-tick-meter" role="img" :aria-label="'风控健康度 ' + healthScore + ' 分'">
              <i
                v-for="n in totalTicks"
                :key="n"
                :class="{ on: n <= litTicks, high: n <= litTicks && n > totalTicks * 0.72 }"
              ></i>
            </div>
          </article>
        </div>

        <!-- Right Tall Card: BoardUI Activity Rings Card (AI 采纳率) -->
        <aside class="bu-card bu-rings-card fx-glow-card fx-tone-emerald">
          <div class="bu-card-head">
            <span class="bu-card-kicker">AI 采纳率</span>
            <span class="bu-chip emerald"><i aria-hidden="true"></i>实时</span>
          </div>

          <div class="bu-rings-stage">
            <svg viewBox="0 0 160 160" aria-hidden="true">
              <defs>
                <linearGradient id="buGoldArc" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stop-color="#f8d486" />
                  <stop offset="100%" stop-color="#e49419" />
                </linearGradient>
                <linearGradient id="buTealArc" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stop-color="#6ee7b7" />
                  <stop offset="100%" stop-color="#10b981" />
                </linearGradient>
              </defs>
              <!-- Outer Track & Fill: Direct Accept -->
              <circle class="bu-ring-track" cx="80" cy="80" :r="outerR" />
              <circle
                class="bu-ring-fill"
                cx="80"
                cy="80"
                :r="outerR"
                stroke="url(#buGoldArc)"
                :stroke-dasharray="outerC"
                :stroke-dashoffset="outerOffset"
                transform="rotate(-90 80 80)"
              />
              <!-- Inner Track & Fill: Human Review -->
              <circle class="bu-ring-track inner" cx="80" cy="80" :r="innerR" />
              <circle
                class="bu-ring-fill inner"
                cx="80"
                cy="80"
                :r="innerR"
                stroke="url(#buTealArc)"
                :stroke-dasharray="innerC"
                :stroke-dashoffset="innerOffset"
                transform="rotate(-90 80 80)"
              />
            </svg>
            <div class="bu-rings-center">
              <strong>{{ data.accept_rate }}<em>%</em></strong>
              <small>直接采纳</small>
            </div>
          </div>

          <div class="bu-rings-tiles">
            <div class="bu-subtile">
              <span><i class="dot gold"></i>采纳建议</span>
              <b>{{ data.direct_accept }} 条</b>
            </div>
            <div class="bu-subtile">
              <span><i class="dot emerald"></i>人工复核</span>
              <b>{{ data.legal_edited + data.legal_retained }} 条</b>
            </div>
          </div>
        </aside>
      </section>

      <!-- Bottom Unified Hairline Discrepancy Samples Panel (BoardUI Notification Center Style) -->
      <section class="bu-samples-shell">
        <header class="bu-samples-head">
          <div class="bu-samples-title">
            <h2>复审分歧与沉淀样本</h2>
            <span>支持将法务改写、保留或补漏案例一键沉淀至制度库</span>
          </div>
          <div class="bu-seg-tabs" role="tablist" aria-label="筛选样本类型">
            <button type="button" :class="{ on: sampleFilter === 'all' }" @click="sampleFilter = 'all'">全部 {{ data.samples.length }}</button>
            <button type="button" :class="{ on: sampleFilter === 'edited' }" @click="sampleFilter = 'edited'">改写</button>
            <button type="button" :class="{ on: sampleFilter === 'retained' }" @click="sampleFilter = 'retained'">保留</button>
            <button type="button" :class="{ on: sampleFilter === 'manual' }" @click="sampleFilter = 'manual'">补漏</button>
          </div>
        </header>

        <div v-if="filteredSamples.length" class="bu-sample-list">
          <article v-for="(s, i) in filteredSamples" :key="i" class="bu-sample-row">
            <div class="bu-sample-top">
              <span class="bu-kind-badge" :class="s.kind">{{ kindLabel[s.kind] }}</span>
              <strong class="bu-sample-title">{{ s.title }}</strong>
              <span class="bu-clause-tag">V{{ s.version }} · 第 {{ s.clause }} 条</span>
              <button type="button" class="bu-promote-btn" @click="promoteToPolicy(s)">沉淀到制度库 →</button>
            </div>
            <p class="bu-sample-issue"><b>AI 提示：</b>{{ s.issue }}</p>
            <p v-if="s.detail" class="bu-sample-detail"><b>{{ s.kind === 'retained' ? '保留理由' : '法务改文' }}：</b>{{ s.detail }}</p>
          </article>
        </div>
        <div v-else class="bu-empty-mini">当前筛选下暂无样本记录。</div>
      </section>
    </template>
  </div>
</template>

<style scoped>
/* Calm Obsidian Studio Backdrop */
.bu-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background: #090a0e;
  overflow: hidden;
}
.bu-glow-a {
  position: absolute;
  width: 620px;
  height: 620px;
  top: -220px;
  left: 8%;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(245, 176, 56, 0.11), transparent 70%);
  filter: blur(80px);
}
.bu-glow-b {
  position: absolute;
  width: 560px;
  height: 560px;
  bottom: -200px;
  right: 6%;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(52, 211, 153, 0.09), transparent 70%);
  filter: blur(85px);
}
.bu-grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.018) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.018) 1px, transparent 1px);
  background-size: 64px 64px;
  mask-image: radial-gradient(ellipse 80% 60% at 50% 15%, #000 30%, transparent 100%);
}

/* Main 1288px Stage */
.bu-retro {
  position: relative;
  z-index: 1;
  max-width: 1288px;
  margin: 0 auto;
  display: grid;
  gap: 18px;
  color: #f4f5f7;
  padding-bottom: 36px;
}
.bu-retro h1,
.bu-retro h2,
.bu-retro p {
  margin: 0;
}

/* Single-Row Header */
.bu-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 6px 2px;
}
.bu-header-left {
  display: flex;
  align-items: baseline;
  gap: 14px;
  flex-wrap: wrap;
}
.bu-header-left h1 {
  font-size: 22px;
  font-weight: 700;
  color: #ffffff;
}
.bu-header-meta {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.5);
}
.bu-header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.bu-model-pill {
  padding: 6px 12px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.045);
  border: 1px solid rgba(255, 255, 255, 0.09);
  font: 600 12px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.72);
}
.bu-refresh-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 34px;
  padding: 0 14px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.05);
  color: rgba(255, 255, 255, 0.88);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, border-color 0.16s ease, color 0.16s ease;
}
.bu-refresh-btn:hover:not(:disabled) {
  border-color: rgba(245, 184, 78, 0.42);
  background: rgba(245, 176, 56, 0.12);
  color: #fde09b;
}
.bu-loading {
  padding: 48px;
  text-align: center;
  color: rgba(255, 255, 255, 0.55);
}

/* BoardUI Card Shell */
.bu-bento {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 292px;
  gap: 16px;
  align-items: stretch;
}
.bu-bento-main {
  display: grid;
  gap: 16px;
}
.bu-row-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}
.bu-card {
  border-radius: 16px;
  padding: 20px;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.075);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 16px;
}
.bu-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}
.bu-card-kicker {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.62);
}
.bu-headline-row {
  display: flex;
  align-items: baseline;
  gap: 6px;
  margin-top: 6px;
}
.bu-headline-row strong {
  font: 700 28px/1 ui-monospace, Consolas, monospace;
  font-variant-numeric: tabular-nums;
  color: #ffffff;
}
.bu-headline-row small {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.44);
}

/* Semantic Chips */
.bu-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px;
  border-radius: 6px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
}
.bu-chip i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
}
.bu-chip.muted {
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.62);
}
.bu-chip.emerald {
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.24);
  color: #86efac;
}
.bu-chip.emerald i {
  background: #34d399;
}
.bu-chip.gold {
  background: rgba(245, 176, 56, 0.13);
  border: 1px solid rgba(245, 176, 56, 0.28);
  color: #fde09b;
}

/* 1. BoardUI Bar List Card */
.bu-barlist {
  display: grid;
  gap: 7px;
}
.bu-barlist-row {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 7px 10px;
  border-radius: 7px;
  overflow: hidden;
  transition: opacity 0.16s ease;
}
.bu-barlist-row.dimmed {
  opacity: 0.42;
}
.bu-barlist-fill {
  position: absolute;
  inset: 0 auto 0 0;
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.06);
  pointer-events: none;
}
.bu-barlist-fill.lead {
  background: rgba(245, 176, 56, 0.16);
}
.bu-barlist-name {
  position: relative;
  z-index: 1;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.88);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.bu-barlist-val {
  position: relative;
  z-index: 1;
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  flex-shrink: 0;
}
.bu-barlist-val b {
  font: 700 12.5px/1 ui-monospace, Consolas, monospace;
  color: #ffffff;
}
.bu-barlist-val em {
  font-style: normal;
  font: 500 11px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.45);
}

/* 2. BoardUI Stage Bars Card */
.bu-stages {
  display: grid;
  gap: 12px;
}
.bu-stage-item {
  display: grid;
  gap: 6px;
  transition: opacity 0.16s ease;
}
.bu-stage-item.dimmed {
  opacity: 0.4;
}
.bu-stage-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12.5px;
}
.bu-stage-name {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: rgba(255, 255, 255, 0.82);
}
.bu-stage-name i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}
.bu-stage-name i.gold { background: #f5b038; }
.bu-stage-name i.slate { background: #94a3b8; }
.bu-stage-name i.emerald { background: #34d399; }
.bu-stage-nums {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
}
.bu-stage-nums b {
  font: 700 12.5px/1 ui-monospace, Consolas, monospace;
  color: #ffffff;
}
.bu-stage-nums em {
  font-style: normal;
  font: 500 11px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.44);
}
.bu-stage-track {
  height: 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.055);
  overflow: hidden;
}
.bu-stage-bar {
  height: 100%;
  border-radius: 999px;
}
.bu-stage-bar.gold { background: linear-gradient(90deg, #e08d16, #f8c85c); }
.bu-stage-bar.slate { background: linear-gradient(90deg, #64748b, #94a3b8); }
.bu-stage-bar.emerald { background: linear-gradient(90deg, #10b981, #6ee7b7); }

/* 3. BoardUI Stat Card (Footer Variant) */
.bu-card-footer-variant {
  padding: 0;
  overflow: hidden;
}
.bu-card-body {
  padding: 20px 20px 14px;
  display: grid;
  gap: 14px;
}
.bu-kv-list {
  display: grid;
}
.bu-kv-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 9px 0;
  font-size: 13px;
}
.bu-kv-row + .bu-kv-row {
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.bu-kv-row span {
  color: rgba(255, 255, 255, 0.56);
}
.bu-kv-row b {
  font: 700 13.5px/1 ui-monospace, Consolas, monospace;
  color: #ffffff;
}
.bu-kv-row b.warn {
  color: #fca5a5;
}
.bu-inset-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 20px;
  background: #16171d;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.62);
}

/* 4. BoardUI Precision Health Card */
.bu-health-card {
  gap: 18px;
}
.bu-health-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  flex-wrap: wrap;
}
.bu-health-score {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-top: 6px;
}
.bu-health-score strong {
  font: 700 32px/1 ui-monospace, Consolas, monospace;
  color: #ffffff;
}
.bu-health-score small {
  font: 600 13px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.4);
}
.bu-health-subtiles {
  display: grid;
  grid-template-columns: repeat(3, minmax(104px, 1fr));
  gap: 10px;
}
.bu-subtile {
  padding: 10px 12px;
  border-radius: 10px;
  background: #16171d;
  border: 1px solid rgba(255, 255, 255, 0.06);
  display: grid;
  gap: 5px;
}
.bu-subtile span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.5);
}
.bu-subtile b {
  font: 700 15px/1 ui-monospace, Consolas, monospace;
  color: #ffffff;
}
.bu-subtile .dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}
.bu-subtile .dot.gold { background: #f5b038; }
.bu-subtile .dot.emerald { background: #34d399; }

.bu-tick-meter {
  display: grid;
  grid-template-columns: repeat(28, minmax(0, 1fr));
  gap: 5px;
  height: 22px;
  align-items: stretch;
}
.bu-tick-meter i {
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.06);
}
.bu-tick-meter i.on {
  background: linear-gradient(180deg, #f8c85c 0%, #d98212 100%);
}
.bu-tick-meter i.high {
  background: linear-gradient(180deg, #6ee7b7 0%, #10b981 100%);
}

/* 5. BoardUI Activity Rings Card */
.bu-rings-card {
  align-items: stretch;
}
.bu-rings-stage {
  position: relative;
  width: 176px;
  height: 176px;
  margin: auto;
}
.bu-rings-stage svg {
  width: 100%;
  height: 100%;
  display: block;
}
.bu-ring-track {
  fill: none;
  stroke: rgba(255, 255, 255, 0.06);
  stroke-width: 10;
}
.bu-ring-track.inner {
  stroke-width: 8;
}
.bu-ring-fill {
  fill: none;
  stroke-width: 10;
  stroke-linecap: round;
  transition: stroke-dashoffset 0.55s cubic-bezier(0.22, 1, 0.36, 1);
}
.bu-ring-fill.inner {
  stroke-width: 8;
}
.bu-rings-center {
  position: absolute;
  inset: 0;
  display: grid;
  place-content: center;
  text-align: center;
  gap: 2px;
}
.bu-rings-center strong {
  font: 700 26px/1 ui-monospace, Consolas, monospace;
  color: #ffffff;
}
.bu-rings-center em {
  font-style: normal;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.6);
  margin-left: 1px;
}
.bu-rings-center small {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.45);
}
.bu-rings-tiles {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

/* 6. BoardUI Unified Hairline Samples Panel */
.bu-samples-shell {
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.075);
}
.bu-samples-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 16px 22px;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.bu-samples-title {
  display: grid;
  gap: 3px;
}
.bu-samples-title h2 {
  font-size: 15.5px;
  font-weight: 700;
  color: #ffffff;
}
.bu-samples-title span {
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.48);
}

.bu-seg-tabs {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px;
  border-radius: 10px;
  background: #0a0b0e;
  border: 1px solid rgba(255, 255, 255, 0.08);
}
.bu-seg-tabs button {
  padding: 5px 11px;
  border-radius: 7px;
  border: 0;
  background: transparent;
  color: rgba(255, 255, 255, 0.62);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, color 0.16s ease;
}
.bu-seg-tabs button:hover {
  color: #ffffff;
}
.bu-seg-tabs button.on {
  background: linear-gradient(135deg, #f6c052, #dc8a14);
  color: #161005;
}

.bu-sample-list {
  display: grid;
}
.bu-sample-row {
  display: grid;
  gap: 6px;
  padding: 16px 22px;
  transition: background 0.16s ease;
}
.bu-sample-row + .bu-sample-row {
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.bu-sample-row:hover {
  background: rgba(255, 255, 255, 0.025);
}
.bu-sample-top {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.bu-kind-badge {
  padding: 2px 8px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 600;
}
.bu-kind-badge.retained {
  background: rgba(255, 255, 255, 0.07);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.78);
}
.bu-kind-badge.edited {
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.26);
  color: #86efac;
}
.bu-kind-badge.manual {
  background: rgba(245, 176, 56, 0.12);
  border: 1px solid rgba(245, 176, 56, 0.28);
  color: #fde09b;
}
.bu-sample-title {
  font-size: 14.5px;
  font-weight: 600;
  color: #ffffff;
}
.bu-clause-tag {
  font: 500 12px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.44);
}
.bu-promote-btn {
  margin-left: auto;
  padding: 5px 12px;
  border-radius: 8px;
  border: 1px solid rgba(245, 184, 78, 0.3);
  background: rgba(245, 176, 56, 0.09);
  color: #f8d486;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, border-color 0.16s ease;
}
.bu-promote-btn:hover {
  background: rgba(245, 176, 56, 0.18);
  border-color: rgba(245, 184, 78, 0.52);
}
.bu-sample-issue,
.bu-sample-detail {
  font-size: 13px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.72);
}
.bu-sample-issue b,
.bu-sample-detail b {
  font-weight: 600;
  color: rgba(255, 255, 255, 0.9);
}
.bu-empty-mini {
  padding: 28px;
  text-align: center;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.46);
}

@media (max-width: 1080px) {
  .bu-bento {
    grid-template-columns: 1fr;
  }
  .bu-row-3 {
    grid-template-columns: 1fr;
  }
  .bu-health-subtiles {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    width: 100%;
  }
}
</style>
