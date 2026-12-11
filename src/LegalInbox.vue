<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Contract, Job, WorkItem } from './types'
import AgentFlowBackdrop from './AgentFlowBackdrop.vue'

const props = defineProps<{ tasks: WorkItem[]; contracts: Contract[]; jobs: Job[] }>()
defineEmits<{ open: [task: WorkItem]; refresh: [] }>()
const filter = ref('')
const selected = ref('')
const filters = [
  { id: '', label: '全部' },
  { id: 'review', label: '待审合同' },
  { id: 'clarify', label: '待确认依据' },
]

const rows = computed(() =>
  props.tasks
    .filter(t => !filter.value || t.stage === filter.value)
    .map(task => ({
      task,
      contract: props.contracts.find(c => c.id === task.contract),
      job: props.jobs.find(
        j => j.contract === task.contract && j.version === task.version && (j.kind === 'legal_suggestions' || j.kind === 'review'),
      ),
    })),
)

const active = computed(() => rows.value.find(row => row.task.id === selected.value) ?? rows.value[0])
const activeVersion = computed(() => {
  const c = active.value?.contract
  return c?.versions.find(v => v.number === active.value?.task.version) ?? c?.versions.at(-1)
})
const risks = computed(() => active.value?.job?.result?.issues ?? [])
const ruleAlertCount = computed(() => activeVersion.value?.rule_alerts?.length ?? 0)
const conflict = computed(() => active.value?.contract?.runs.find(r => r.version === active.value?.task.version && r.status === 'waiting'))

function clauseHeading(clauseId?: string) {
  if (!clauseId) return ''
  return activeVersion.value?.clauses?.find(c => String(c.id) === String(clauseId))?.heading || ''
}

function riskTier(risk: { clause?: string; issue: string; needs_check?: boolean }) {
  const matchedRule = activeVersion.value?.rule_alerts?.find(a => a.clause && risk.clause && String(a.clause) === String(risk.clause))
  if (matchedRule?.level === 'high') return { label: '高风险', tone: 'high' }
  if (matchedRule?.level === 'medium') return { label: '中风险', tone: 'mid' }
  if (/安全|人身伤害|不存在|知识产权|侵权|保密|解除|误付/.test(risk.issue)) return { label: '高风险', tone: 'high' }
  if (/占位符|空白|验收|付款|期限|账户|送达|变更|税|交付|节点/.test(risk.issue)) return { label: '中风险', tone: 'mid' }
  return { label: '关注', tone: 'low' }
}
</script>

<template>
  <div class="lw-inbox-stage">
    <!-- 60fps AI Agent Golden-Silk Neural Flow Backdrop -->
    <AgentFlowBackdrop />

    <div class="lw-inbox">
      <!-- Left Queue Rail (~30%) -->
      <aside class="in-rail" aria-label="审查待办队列">
        <div class="in-rail-top">
          <div class="in-eyebrow">
            <div class="in-eyebrow-left">
              <span class="in-eyebrow-title">REVIEW QUEUE</span>
              <span class="in-count-pill">{{ tasks.length }}</span>
            </div>
            <button type="button" class="in-refresh-btn" title="刷新待办队列" @click="$emit('refresh')">
              <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
                <path d="M13.2 8a5.2 5.2 0 1 1-1.3-3.4M13.2 2.8v2.6h-2.6" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
              <span>刷新</span>
            </button>
          </div>

          <div class="in-filter-tabs" role="tablist" aria-label="筛选待办">
            <button v-for="f in filters" :key="f.id" type="button" :class="{ on: filter === f.id }" @click="filter = f.id">
              {{ f.label }}
            </button>
          </div>
        </div>

        <div v-if="rows.length" class="in-list">
          <button
            v-for="{ task, contract, job } in rows"
            :key="task.id"
            type="button"
            class="in-item"
            :class="{ on: active?.task.id === task.id }"
            @click="selected = task.id"
            @dblclick="$emit('open', task)"
          >
            <div class="in-item-top">
              <span class="in-item-ver">送审版 V{{ task.version }}</span>
              <span v-if="job?.result?.issues?.length" class="in-item-risk">{{ job.result.issues.length }} 项风险</span>
            </div>
            <strong>{{ contract?.title || task.contract }}</strong>
            <div class="in-item-foot">
              <span>{{ contract?.party || '相对方待确认' }}</span>
              <i class="in-item-dot" aria-hidden="true"></i>
            </div>
          </button>
        </div>
        <div v-else class="in-empty">
          <div class="in-empty-orb" aria-hidden="true">
            <span class="in-empty-ring"></span>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M9 12.5 11.2 14.7 15.5 9.8" stroke-linecap="round" stroke-linejoin="round" />
              <path d="M12 3.2 19 6v5.4c0 4.5-3 8.1-7 9.4-4-1.3-7-4.9-7-9.4V6l7-2.8Z" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </div>
          <strong class="in-empty-title">{{ filter ? '当前分类暂无待办' : '审查队列已清空' }}</strong>
          <p class="in-empty-sub">
            {{ filter ? '切换「全部」可查看其他阶段任务' : '新送审合同到达后将自动触发 AI 预审' }}
          </p>
        </div>

        <div class="in-rail-foot">
          <div class="in-engine-card">
            <div class="in-engine-head">
              <span>三层风控引擎</span>
              <span class="in-engine-live"><i aria-hidden="true"></i>运行中</span>
            </div>
            <div class="in-engine-pills">
              <span><i aria-hidden="true"></i>规则预检</span>
              <span><i aria-hidden="true"></i>AI 审查</span>
              <span><i aria-hidden="true"></i>制度检索</span>
            </div>
          </div>
          <p class="in-footnote">
            <span class="in-foot-dot" aria-hidden="true"></span>
            预审结论与原文条款双向定位已就绪
          </p>
        </div>
      </aside>

      <!-- Right Preview Sheet (~70%) -->
      <section v-if="active" class="in-main">
        <header class="in-main-head">
          <div class="in-main-copy">
            <div class="in-title-line">
              <h1>{{ active.contract?.title || active.task.contract }}</h1>
              <span v-if="active.contract?.skill_name" class="in-skill-chip">⚡ {{ active.contract.skill_name }} Skill</span>
              <span v-else class="in-skill-chip">AI 合规审查</span>
            </div>
            <div class="in-meta-row">
              <span class="in-meta-ver">送审版 V{{ active.task.version }}</span>
              <template v-if="active.contract?.our_role">
                <span class="in-meta-sep">·</span>
                <span>我方 {{ active.contract.our_role }}</span>
              </template>
              <span class="in-meta-sep">·</span>
              <span>相对方：{{ active.contract?.party || '相对方待确认' }}</span>
              <span class="in-meta-sep">·</span>
              <code class="in-code">{{ active.task.contract }}</code>
            </div>
          </div>

          <button type="button" class="in-enter-cta" @click="$emit('open', active.task)">
            <span>{{ active.task.stage === 'clarify' ? '确认修订依据' : '进入审查台' }}</span>
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <path d="M3.5 8h9m0 0-3.5-3.5M12.5 8 9 11.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>
        </header>

        <div class="in-main-body">
          <template v-if="active.task.stage === 'clarify'">
            <div class="in-sec-bar"><h2>待确认的修订依据</h2></div>
            <p class="in-clarify">{{ conflict?.error || '请核对修订所依据的条款和材料，确认本轮修改口径。' }}</p>
          </template>

          <template v-else>
            <div class="in-sec-bar">
              <h2>AI 预审重点与规则告警</h2>
              <div class="in-sec-badges">
                <span v-if="ruleAlertCount" class="in-badge amber"><i aria-hidden="true"></i>规则预检 {{ ruleAlertCount }} 处</span>
                <span v-if="risks.length" class="in-badge rose"><i aria-hidden="true"></i>AI 检出 {{ risks.length }} 项</span>
              </div>
            </div>

            <ul v-if="risks.length" class="in-risk-list">
              <li v-for="(risk, i) in risks.slice(0, 5)" :key="i" @click="$emit('open', active.task)">
                <div class="in-risk-head">
                  <div class="in-risk-title">
                    <span v-if="risk.clause" class="in-clause-num">第 {{ risk.clause }} 条</span>
                    <strong v-if="clauseHeading(risk.clause)" class="in-clause-name">{{ clauseHeading(risk.clause) }}</strong>
                  </div>
                  <span class="in-tier-label" :class="riskTier(risk).tone"><i aria-hidden="true"></i>{{ riskTier(risk).label }}</span>
                </div>
                <p>{{ risk.issue }}</p>
              </li>
            </ul>

            <div v-if="risks.length > 5" class="in-more-bar">
              <span>其余 {{ risks.length - 5 }} 项风险提示请在审查台逐条对照处理</span>
              <button type="button" class="in-more-link" @click="$emit('open', active.task)">查看全部 {{ risks.length }} 项 →</button>
            </div>

            <div v-else-if="!risks.length" class="in-placeholder">
              {{
                active.job?.status === 'failed'
                  ? '智能审查曾中断，可进入审查台查看原因并一键继续。'
                  : active.job?.status === 'done'
                    ? '本次智能审查未提出风险项，可进入审查台核对原文后直接放行。'
                    : '智能审查材料准备中，可先进入审查台查阅送审原文。'
              }}
            </div>
          </template>
        </div>
      </section>

      <section v-else class="in-main in-empty-main">
        <div class="in-empty-icon">✓</div>
        <strong>当前审查队列已全部清空</strong>
        <p>有新的送审合同到达后，会在这里自动汇总 AI 预审重点与风险评分。</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.lw-inbox-stage {
  position: relative;
  min-height: calc(100dvh - 120px);
}

/* ==========================================================================
   Original 30% / 70% Graphite Glass Workbench Layout
   ========================================================================== */
.lw-inbox {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: minmax(290px, 0.37fr) minmax(0, 1fr);
  gap: 24px;
  align-items: start;
  color: #f4f5f7;
  font-family: "Inter", "PingFang SC", "Microsoft YaHei UI", -apple-system, sans-serif;
}

.in-rail,
.in-main {
  border-radius: 22px;
  background: linear-gradient(166deg, rgba(30, 31, 38, 0.80) 0%, rgba(20, 21, 26, 0.86) 100%);
  backdrop-filter: blur(20px) saturate(130%);
  -webkit-backdrop-filter: blur(20px) saturate(130%);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow:
    0 28px 60px -22px rgba(0, 0, 0, 0.56),
    inset 0 1px 0 rgba(255, 255, 255, 0.11);
}

/* Left Rail */
.in-rail {
  position: sticky;
  top: 88px;
  padding: 22px 20px 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.in-rail-top { display: grid; gap: 14px; }
.in-eyebrow { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.in-eyebrow-left { display: inline-flex; align-items: center; gap: 9px; }
.in-eyebrow-title { font-size: 12px; font-weight: 750; letter-spacing: 0.14em; color: #f8c456; }
.in-count-pill {
  min-width: 22px; height: 20px; padding: 0 7px; border-radius: 999px;
  background: rgba(248, 196, 86, 0.16); border: 1px solid rgba(248, 196, 86, 0.34);
  color: #ffe2a4; font-size: 11.5px; font-weight: 750;
  display: inline-flex; align-items: center; justify-content: center; font-variant-numeric: tabular-nums;
}
.in-refresh-btn {
  display: inline-flex !important; align-items: center; gap: 5px;
  padding: 5px 11px !important; border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important; background: rgba(255, 255, 255, 0.05) !important;
  color: rgba(255, 255, 255, 0.78) !important; font-size: 11.5px; font-weight: 600;
  transition: background 0.16s, border-color 0.16s, color 0.16s;
}
.in-refresh-btn svg { width: 12.5px; height: 12.5px; }
.in-refresh-btn:hover { background: rgba(255, 255, 255, 0.12) !important; color: #ffffff !important; }

.in-filter-tabs {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 3px; border-radius: 999px; background: rgba(0, 0, 0, 0.30);
  border: 1px solid rgba(255, 255, 255, 0.08); gap: 3px;
}
.in-filter-tabs button {
  padding: 7px 6px !important; border-radius: 999px !important; border: 1px solid transparent !important;
  background: transparent !important; color: rgba(255, 255, 255, 0.56) !important;
  font-size: 12px; font-weight: 600; white-space: nowrap; transition: background 0.16s, color 0.16s;
}
.in-filter-tabs button:hover:not(.on) { color: rgba(255, 255, 255, 0.88) !important; }
.in-filter-tabs button.on {
  background: rgba(245, 166, 35, 0.18) !important; border-color: rgba(248, 196, 86, 0.36) !important; color: #ffe2a4 !important;
}

.in-list { display: grid; gap: 10px; align-content: start; overflow-y: auto; }
.in-item {
  width: 100%; padding: 14px 16px !important; border-radius: 14px !important;
  border: 1px solid rgba(255, 255, 255, 0.08) !important; background: rgba(255, 255, 255, 0.04) !important;
  text-align: left; display: grid; gap: 7px; color: #f4f5f7 !important;
  transition: background 0.16s, border-color 0.16s, box-shadow 0.16s;
}
.in-item:hover:not(.on) { background: rgba(255, 255, 255, 0.08) !important; border-color: rgba(255, 255, 255, 0.18) !important; }
.in-item.on {
  background: linear-gradient(135deg, rgba(245, 166, 35, 0.14) 0%, rgba(255, 255, 255, 0.05) 100%) !important;
  border-color: rgba(248, 196, 86, 0.56) !important;
  box-shadow: 0 10px 24px -14px rgba(245, 154, 8, 0.38), inset 0 1px 0 rgba(255, 228, 176, 0.14);
}
.in-item-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.in-item-ver { font-size: 11px; font-weight: 650; color: rgba(255, 255, 255, 0.60); }
.in-item-risk {
  padding: 2px 8px; border-radius: 999px; background: rgba(244, 63, 94, 0.16);
  border: 1px solid rgba(251, 113, 133, 0.28); color: #fda4af; font-size: 11px; font-weight: 650;
}
.in-item strong { font-size: 14.5px; font-weight: 720; color: #ffffff; line-height: 1.35; }
.in-item-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; color: rgba(255, 255, 255, 0.56); }
.in-item-dot { flex: none; width: 7px; height: 7px; border-radius: 50%; background: rgba(255, 255, 255, 0.22); }
.in-item.on .in-item-dot { background: #f8b846; box-shadow: 0 0 8px rgba(248, 184, 70, 0.85), 0 0 0 3px rgba(248, 184, 70, 0.20); }
.in-empty {
  padding: 34px 16px 30px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  border-radius: 16px;
  background: radial-gradient(circle at 50% 24%, rgba(52, 211, 153, 0.08) 0%, rgba(255, 255, 255, 0.02) 62%, transparent 100%);
  border: 1px dashed rgba(255, 255, 255, 0.09);
}

.in-empty-orb {
  position: relative;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: linear-gradient(145deg, rgba(52, 211, 153, 0.18), rgba(248, 196, 86, 0.12));
  border: 1px solid rgba(110, 231, 183, 0.34);
  color: #6ee7b7;
  display: grid;
  place-items: center;
  margin-bottom: 4px;
  box-shadow: 0 0 24px rgba(52, 211, 153, 0.16), inset 0 1px 0 rgba(255, 255, 255, 0.22);
}

.in-empty-orb svg {
  width: 22px;
  height: 22px;
  position: relative;
  z-index: 1;
}

.in-empty-ring {
  position: absolute;
  inset: -7px;
  border-radius: 50%;
  border: 1px solid rgba(110, 231, 183, 0.16);
  animation: in-orb-pulse 3.2s ease-in-out infinite;
}

@keyframes in-orb-pulse {
  0%, 100% { transform: scale(1); opacity: 0.65; }
  50% { transform: scale(1.1); opacity: 0.18; }
}

.in-empty-title {
  font-size: 14px;
  font-weight: 700;
  color: #f4f5f7;
  letter-spacing: 0.02em;
}

.in-empty-sub {
  margin: 0;
  font-size: 12px;
  line-height: 1.55;
  color: rgba(255, 255, 255, 0.50);
  max-width: 220px;
}

.in-rail-foot { display: grid; gap: 12px; padding-top: 14px; border-top: 1px solid rgba(255, 255, 255, 0.08); }

.in-engine-card {
  padding: 12px 13px;
  border-radius: 14px;
  background: linear-gradient(160deg, rgba(255, 255, 255, 0.045) 0%, rgba(255, 255, 255, 0.02) 100%);
  border: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 10px;
}

.in-engine-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 11.5px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.62);
}

.in-engine-live {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(52, 211, 153, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.26);
  color: #6ee7b7;
  font-size: 10.5px;
  font-weight: 650;
}

.in-engine-live i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #34d399;
  box-shadow: 0 0 6px rgba(52, 211, 153, 0.9);
}

.in-engine-pills {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}

.in-engine-pills span {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 6px 4px;
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.26);
  border: 1px solid rgba(255, 255, 255, 0.07);
  font-size: 11px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.82);
  white-space: nowrap;
}

.in-engine-pills i {
  width: 4.5px;
  height: 4.5px;
  border-radius: 50%;
  background: #f5b846;
  box-shadow: 0 0 6px rgba(245, 184, 70, 0.7);
}

.in-footnote { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 11.5px; color: rgba(255, 255, 255, 0.48); }
.in-foot-dot { flex: none; width: 6px; height: 6px; border-radius: 50%; background: #34d399; box-shadow: 0 0 8px rgba(52, 211, 153, 0.65); }

/* Right Preview Sheet */
.in-main { display: flex; flex-direction: column; overflow: hidden; min-width: 0; }
.in-main-head {
  padding: 24px 30px 20px; border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  display: flex; align-items: center; justify-content: space-between; gap: 20px; flex-wrap: wrap;
}
.in-main-copy { display: grid; gap: 8px; min-width: 0; }
.in-title-line { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.in-title-line h1 { margin: 0; font-size: 23px; font-weight: 800; letter-spacing: -0.02em; color: #ffffff; line-height: 1.25; }
.in-skill-chip {
  padding: 4px 11px; border-radius: 999px; background: rgba(245, 166, 35, 0.14);
  border: 1px solid rgba(248, 196, 86, 0.34); color: #fcd388; font-size: 11.5px; font-weight: 700;
}
.in-meta-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12.5px; color: rgba(255, 255, 255, 0.64); }
.in-meta-ver { padding: 2px 8px; border-radius: 6px; background: rgba(255, 255, 255, 0.09); color: rgba(255, 255, 255, 0.90); font-size: 11.5px; font-weight: 650; }
.in-meta-sep { opacity: 0.32; }
.in-code { font-family: ui-monospace, Consolas, monospace; font-size: 11px; color: rgba(255, 255, 255, 0.42); }

.in-enter-cta {
  display: inline-flex !important; align-items: center; gap: 7px;
  padding: 10px 22px !important; border-radius: 999px !important;
  border: 1px solid rgba(255, 232, 180, 0.42) !important;
  background: linear-gradient(135deg, #f9bc50 0%, #ea9012 100%) !important;
  color: #14120c !important; font-size: 13.5px; font-weight: 750; white-space: nowrap;
  box-shadow: 0 8px 22px -8px rgba(245, 154, 8, 0.52), inset 0 1px 0 rgba(255, 255, 255, 0.40);
  transition: transform 0.16s, box-shadow 0.16s, filter 0.16s;
}
.in-enter-cta svg { width: 14px; height: 14px; transition: transform 0.16s; }
.in-enter-cta:hover { transform: translateY(-1px); filter: brightness(1.05); }
.in-enter-cta:hover svg { transform: translateX(2px); }

.in-main-body { flex: 1; padding: 18px 30px 24px; display: flex; flex-direction: column; gap: 12px; }
.in-sec-bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.in-sec-bar h2 { margin: 0; font-size: 13px; font-weight: 650; letter-spacing: 0.05em; color: rgba(255, 255, 255, 0.60); }
.in-sec-badges { display: flex; align-items: center; gap: 8px; }
.in-badge { display: inline-flex; align-items: center; gap: 6px; padding: 4px 11px; border-radius: 999px; font-size: 11.5px; font-weight: 650; }
.in-badge i { width: 6px; height: 6px; border-radius: 50%; }
.in-badge.rose { background: rgba(244, 63, 94, 0.15); border: 1px solid rgba(251, 113, 133, 0.30); color: #fda4af; }
.in-badge.rose i { background: #fb7185; }
.in-badge.amber { background: rgba(245, 166, 35, 0.14); border: 1px solid rgba(248, 196, 86, 0.30); color: #fcd388; }
.in-badge.amber i { background: #f59e0b; }

.in-risk-list { list-style: none; padding: 0; margin: 0; display: grid; }
.in-risk-list li {
  display: grid; gap: 7px; padding: 15px 12px; border-top: 1px solid rgba(255, 255, 255, 0.075);
  border-radius: 12px; cursor: pointer; transition: background 0.16s;
}
.in-risk-list li:first-child { border-top: 0; padding-top: 10px; }
.in-risk-list li:hover { background: rgba(255, 255, 255, 0.05); }
.in-risk-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.in-risk-title { display: inline-flex; align-items: center; gap: 9px; min-width: 0; }
.in-clause-num {
  flex: none; padding: 2px 8px; border-radius: 6px; background: rgba(245, 178, 68, 0.14);
  border: 1px solid rgba(248, 196, 86, 0.30); color: #fcd388; font-size: 11.5px; font-weight: 700;
}
.in-clause-name { font-size: 13.5px; font-weight: 700; color: #ffffff; }
.in-tier-label { flex: none; display: inline-flex; align-items: center; gap: 6px; font-size: 11.5px; font-weight: 650; white-space: nowrap; }
.in-tier-label i { width: 6px; height: 6px; border-radius: 50%; }
.in-tier-label.high { color: #fda4af; }
.in-tier-label.high i { background: #fb7185; box-shadow: 0 0 8px rgba(251, 113, 133, 0.65); }
.in-tier-label.mid { color: #fcd388; }
.in-tier-label.mid i { background: #f59e0b; box-shadow: 0 0 8px rgba(245, 158, 11, 0.55); }
.in-tier-label.low { color: rgba(255, 255, 255, 0.64); }
.in-tier-label.low i { background: rgba(255, 255, 255, 0.50); }
.in-risk-list p { margin: 0; font-size: 13.5px; line-height: 1.66; color: rgba(255, 255, 255, 0.80); }

.in-more-bar {
  margin-top: auto; display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding-top: 14px; border-top: 1px dashed rgba(255, 255, 255, 0.12); font-size: 12.5px; color: rgba(255, 255, 255, 0.54);
}
.in-more-link {
  padding: 5px 12px !important; border-radius: 999px !important; border: 1px solid rgba(248, 196, 86, 0.30) !important;
  background: rgba(245, 166, 35, 0.10) !important; color: #fcd388 !important; font-size: 12px; font-weight: 650;
}
.in-more-link:hover { background: rgba(245, 166, 35, 0.20) !important; }

.in-clarify,
.in-placeholder {
  margin: 0; padding: 22px; border-radius: 14px; background: rgba(255, 255, 255, 0.04);
  border: 1px dashed rgba(255, 255, 255, 0.16); font-size: 13.5px; color: rgba(255, 255, 255, 0.78); line-height: 1.68;
}

.in-empty-main { padding: 88px 28px; text-align: center; display: grid; place-content: center; justify-items: center; gap: 12px; }
.in-empty-icon {
  width: 52px; height: 52px; border-radius: 50%; background: rgba(52, 211, 153, 0.15);
  border: 1px solid rgba(52, 211, 153, 0.32); color: #6ee7b7; display: grid; place-items: center; font-size: 22px; font-weight: 800;
}
.in-empty-main strong { color: #ffffff; font-size: 16.5px; }
.in-empty-main p { margin: 0; font-size: 13px; color: rgba(255, 255, 255, 0.60); }

@media (max-width: 960px) {
  .lw-inbox { grid-template-columns: 1fr; min-height: auto; }
}
</style>
