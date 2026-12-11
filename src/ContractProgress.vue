<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Contract, Role } from './types'

const props = defineProps<{ contract: Contract }>()

const lanes: { name: string; role: Role }[] = [
  { name: '草拟与修订', role: 'owner' },
  { name: '法务审查', role: 'reviewer' },
  { name: '合同审批', role: 'approver' },
  { name: '签署登记', role: 'owner' },
  { name: '履约移交', role: 'operator' },
]

const stepByState: Record<string, number> = {
  draft: 0, returned: 0, review: 1, approval: 2, approved: 3, signed: 4, archived: 5,
}
const voided = computed(() => props.contract.status === 'voided')
const current = computed(() => (voided.value ? -1 : (stepByState[props.contract.status] ?? 0)))
const reviewed = computed(() => props.contract.review_conclusions?.filter(item => item.version === props.contract.submitted).at(-1))
const decision = computed(() => props.contract.approvals.filter(item => item.version === props.contract.submitted).at(-1))
const returnedNotes = computed(() =>
  props.contract.status === 'returned' ? props.contract.reviews.filter(item => item.version === props.contract.submitted) : [],
)
const returned = computed(() => returnedNotes.value.at(-1) || null)

const roleNames: Record<Role, string> = {
  owner: '业务经办人', reviewer: '法务审查', approver: '合同审批', operator: '履约负责人',
}
const eventNames: Record<string, string> = {
  create: '创建合同', submit: '提交送审', withdraw: '撤回送审', reopen_approved: '签前退回修订',
  void_contract: '作废合同', review: '法务复核', manual_review: '法务人工复核',
  save_review_clause: '保存人工核对条款', check_previous_issue: '复核上轮问题',
  run: '发起修订任务', resolve: '确认改写口径', resolve_source: '确认修订依据',
  accept: '采纳修订', accept_return: '采纳整版修订', handoff_suggestions: '法务退回修订',
  complete_return: '补充本轮法务意见', reject: '驳回建议', approve: '审批通过',
  return_approval: '审批退回', sign: '登记签署', cancel_signing: '撤销签署邀请',
  import_obligations: '核对 AI 履约义务', confirm_empty_plan: '确认无需跟踪义务',
  confirm_manual_plan: '人工核对签署版', submit_rectification: '提交复验',
  activate: '确认履约义务', complete: '确认完成', record_ticket: '登记工单响应',
  amend_due: '补充协议变更期限', exclude_obligation: '排除候选义务',
  return_proof: '验收退回', archive: '合同归档', classify: '更新合同类型',
  save_draft: '保存草稿修订', add_obligation: '补充履约义务', agent_draft: '生成修订草稿',
}

const proofId = computed(() => (props.contract.signature as { proof_id?: string } | undefined)?.proof_id || '')
const proofUrl = computed(() =>
  proofId.value ? `/api/contracts/${encodeURIComponent(props.contract.id)}/proof-files/${encodeURIComponent(proofId.value)}` : '',
)
const isHtmlProof = computed(() => /\.html?$/i.test(props.contract.signature?.proof || ''))

const previewOpen = ref(false)
const previewLoading = ref(false)
const previewHtml = ref('')
const previewError = ref('')

async function openProofPreview() {
  if (!proofUrl.value) return
  previewOpen.value = true
  previewLoading.value = true
  previewError.value = ''
  previewHtml.value = ''
  try {
    const res = await fetch(proofUrl.value, { credentials: 'same-origin' })
    if (!res.ok) throw new Error(`凭证加载失败 (${res.status})`)
    previewHtml.value = await res.text()
  } catch (e: any) {
    previewError.value = e?.message || '无法加载签署凭证'
  } finally {
    previewLoading.value = false
  }
}

const hasMilestones = computed(() => Boolean(reviewed.value || decision.value || props.contract.signature))
</script>

<template>
  <section class="panel section dossier-timeline cp-card">
    <header class="cp-head">
      <div class="cp-head-left">
        <h2>合同流转进度</h2>
        <span class="cp-head-sub">全生命周期 5 阶段实时追踪</span>
      </div>
      <span v-if="voided" class="cp-ver-pill danger">已作废</span>
      <span v-else-if="contract.submitted" class="cp-ver-pill">送审 V{{ contract.submitted }}</span>
    </header>

    <article v-if="voided" class="cp-alert danger">
      <strong>合同已作废终止</strong>
      <p>{{ contract.voided?.reason || '此合同已终止办理，后续流程已关闭。' }}</p>
    </article>

    <!-- 5-Step Luminous Milestone Stepper -->
    <div class="cp-stepper">
      <div
        v-for="(step, index) in lanes"
        :key="step.name"
        class="cp-step"
        :class="{
          done: !voided && index < current,
          active: !voided && index === current,
          upcoming: voided || index > current,
        }"
      >
        <div class="cp-step-track">
          <span class="cp-node">
            <svg v-if="!voided && index < current" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true">
              <path d="M3.5 8.5 6.5 11.5 12.5 4.8" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <template v-else>{{ index + 1 }}</template>
          </span>
          <span v-if="index < lanes.length - 1" class="cp-line" :class="{ filled: !voided && index < current }"></span>
        </div>
        <div class="cp-step-info">
          <strong>{{ step.name }}</strong>
          <small>{{ contract.participants?.[step.role] || roleNames[step.role] }}</small>
          <span class="cp-step-state">
            {{ voided ? '已终止' : index === current ? '当前环节' : index < current ? '已完成' : '待流转' }}
          </span>
        </div>
      </div>
    </div>

    <!-- Multi-clause Return Summary Callout -->
    <article v-if="returned" class="cp-alert amber">
      <strong>
        <template v-if="returnedNotes.length > 1">{{ returned.source === 'approval' ? '审批退回' : '法务退回' }} · 本轮共 {{ returnedNotes.length }} 项修改意见</template>
        <template v-else>{{ returned.source === 'approval' ? '审批退回' : '法务退回' }} · 第 {{ returned.clause }} 条</template>
      </strong>
      <p v-if="returnedNotes.length > 1">
        涉及第 {{ Array.from(new Set(returnedNotes.map(n => n.clause).filter(Boolean))).join('、') }} 条，请前往「合同审查与修改」逐条核对并采纳修订。
      </p>
      <p v-else>{{ returned.text }}</p>
    </article>

    <!-- 3-Column Executive Milestone Bento Cards -->
    <div v-if="hasMilestones" class="cp-bento">
      <article v-if="reviewed" class="cp-bento-card">
        <div class="cp-bento-top">
          <span class="cp-bento-tag emerald"><i aria-hidden="true"></i>法务复核</span>
          <span class="cp-bento-ver">V{{ reviewed.version }}</span>
        </div>
        <h3>法务复核结论</h3>
        <p>{{ reviewed.text || '法务已逐项核对，确认通过。' }}</p>
      </article>

      <article v-if="decision" class="cp-bento-card">
        <div class="cp-bento-top">
          <span class="cp-bento-tag" :class="decision.decision === 'return_approval' ? 'amber' : 'emerald'">
            <i aria-hidden="true"></i>{{ decision.decision === 'return_approval' ? '审批退回' : '审批通过' }}
          </span>
          <span class="cp-bento-ver">V{{ decision.version }}</span>
        </div>
        <h3>{{ decision.decision === 'return_approval' ? '审批已退回' : '审批已通过' }}</h3>
        <p>{{ decision.text || '已完成管理审批流转，准予办理后续签署。' }}</p>
      </article>

      <article v-if="contract.signature" class="cp-bento-card is-proof">
        <div class="cp-bento-top">
          <span class="cp-bento-tag gold"><i aria-hidden="true"></i>签署存证</span>
          <span class="cp-bento-ver">V{{ contract.signature.version }}</span>
        </div>
        <h3>签署版 V{{ contract.signature.version }}</h3>
        <div class="cp-proof-file">
          <svg width="15" height="15" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
            <path d="M5 2.5h7l4 4v11a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 4 17.5v-13.5A1.5 1.5 0 0 1 5 2.5Z" />
            <path d="M12 2.5v4h4" />
          </svg>
          <span :title="contract.signature.proof">{{ contract.signature.proof }}</span>
        </div>
        <div v-if="proofUrl" class="cp-proof-actions">
          <button v-if="isHtmlProof" type="button" class="cp-proof-btn primary" @click="openProofPreview">
            在线预览签署件 →
          </button>
          <a class="cp-proof-btn" :href="proofUrl" :download="contract.signature.proof">下载凭证</a>
        </div>
      </article>
    </div>

    <!-- Sleek Dark-Glass Full Activity Trail -->
    <details v-if="contract.events?.length" class="cp-history">
      <summary>
        <div class="cp-history-left">
          <span class="cp-history-caret" aria-hidden="true">▸</span>
          <strong>完整流转留痕</strong>
        </div>
        <small>{{ contract.events.length }} 条记录</small>
      </summary>
      <ol class="cp-trail">
        <li v-for="(e, i) in [...contract.events].reverse()" :key="i">
          <span class="cp-trail-dot" aria-hidden="true"></span>
          <div class="cp-trail-main">
            <strong>
              {{ eventNames[e.event] || e.event }}
              <small v-if="e.version">· V{{ e.version }}</small>
            </strong>
            <p v-if="e.reason" class="cp-trail-reason">{{ e.reason }}</p>
          </div>
          <span class="cp-trail-meta">{{ e.name || roleNames[e.role] }} · {{ new Date(e.at).toLocaleString('zh-CN') }}</span>
        </li>
      </ol>
    </details>

    <!-- In-App Signed HTML Proof Preview Modal -->
    <Teleport to="body">
      <div v-if="previewOpen" class="cp-modal-mask" @click.self="previewOpen = false">
        <div class="cp-modal-box">
          <header class="cp-modal-head">
            <div class="cp-modal-title">
              <span class="cp-bento-tag gold"><i aria-hidden="true"></i>签署存证预览</span>
              <strong>{{ contract.signature?.proof }}</strong>
            </div>
            <div class="cp-modal-actions">
              <a v-if="proofUrl" class="cp-proof-btn" :href="proofUrl" :download="contract.signature?.proof">下载原文件</a>
              <button type="button" class="cp-modal-close" @click="previewOpen = false">关闭</button>
            </div>
          </header>
          <div class="cp-modal-body">
            <div v-if="previewLoading" class="cp-modal-state">正在加载签署凭证…</div>
            <div v-else-if="previewError" class="cp-modal-state error">{{ previewError }}</div>
            <iframe v-else class="cp-modal-frame" :srcdoc="previewHtml" sandbox="" title="签署凭证预览"></iframe>
          </div>
        </div>
      </div>
    </Teleport>
  </section>
</template>

<style scoped>
.cp-card {
  padding: 24px 26px !important;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.cp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.cp-head-left {
  display: flex;
  align-items: baseline;
  gap: 12px;
}

.cp-head h2 {
  margin: 0 !important;
  font-size: 18px !important;
  font-weight: 800 !important;
  color: #ffffff !important;
}

.cp-head-sub {
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.46);
}

.cp-ver-pill {
  padding: 4px 12px;
  border-radius: 999px;
  background: rgba(245, 166, 35, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.36);
  color: #ffe2a4;
  font-size: 12px;
  font-weight: 700;
}

.cp-ver-pill.danger {
  background: rgba(244, 63, 94, 0.16);
  border-color: rgba(251, 113, 133, 0.36);
  color: #fda4af;
}

/* 5-Step Luminous Milestone Stepper */
.cp-stepper {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  padding: 18px 20px;
  border-radius: 16px;
  background: rgba(12, 13, 18, 0.56);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.cp-step {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.cp-step-track {
  display: flex;
  align-items: center;
}

.cp-node {
  flex: none;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  display: inline-grid;
  place-items: center;
  font-size: 12px;
  font-weight: 800;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.16);
  color: rgba(255, 255, 255, 0.58);
}

.cp-step.done .cp-node {
  background: rgba(52, 211, 153, 0.18);
  border-color: rgba(52, 211, 153, 0.52);
  color: #6ee7b7;
  box-shadow: 0 0 14px rgba(52, 211, 153, 0.28);
}

.cp-step.active .cp-node {
  background: linear-gradient(135deg, #f8bc50, #e08d16);
  border-color: rgba(255, 232, 184, 0.65);
  color: #161006;
  box-shadow: 0 0 18px rgba(245, 166, 35, 0.52);
}

.cp-line {
  flex: 1;
  height: 2px;
  margin: 0 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.10);
}

.cp-line.filled {
  background: linear-gradient(90deg, #10b981, #34d399);
  box-shadow: 0 0 8px rgba(52, 211, 153, 0.35);
}

.cp-step-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding-right: 12px;
}

.cp-step-info strong {
  font-size: 13.5px;
  font-weight: 700;
  color: #ffffff;
}

.cp-step-info small {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.50);
}

.cp-step-state {
  margin-top: 2px;
  font-size: 11px;
  font-weight: 650;
  color: rgba(255, 255, 255, 0.42);
}

.cp-step.done .cp-step-state {
  color: #6ee7b7;
}

.cp-step.active .cp-step-state {
  color: #fcd388;
}

/* Alert Callout */
.cp-alert {
  padding: 14px 18px;
  border-radius: 14px;
  display: grid;
  gap: 5px;
}

.cp-alert.amber {
  background: linear-gradient(135deg, rgba(245, 166, 35, 0.13) 0%, rgba(24, 22, 18, 0.78) 100%);
  border: 1px solid rgba(248, 196, 86, 0.28);
  border-left: 3px solid #f5a623;
}

.cp-alert.danger {
  background: rgba(244, 63, 94, 0.12);
  border: 1px solid rgba(251, 113, 133, 0.30);
  border-left: 3px solid #fb7185;
}

.cp-alert strong {
  font-size: 14px;
  color: #ffe2a4;
}

.cp-alert p {
  margin: 0;
  font-size: 13px;
  line-height: 1.68;
  color: rgba(255, 255, 255, 0.82);
}

/* 3-Column Executive Milestone Bento Cards */
.cp-bento {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.cp-bento-card {
  padding: 18px 20px;
  border-radius: 16px;
  background: linear-gradient(160deg, rgba(36, 39, 49, 0.82) 0%, rgba(20, 22, 29, 0.90) 100%);
  border: 1px solid rgba(255, 255, 255, 0.09);
  box-shadow: 0 14px 30px -18px rgba(0, 0, 0, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.08);
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.cp-bento-card.is-proof {
  border-color: rgba(248, 196, 86, 0.26);
  background: linear-gradient(160deg, rgba(42, 37, 29, 0.78) 0%, rgba(20, 22, 29, 0.92) 100%);
}

.cp-bento-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.cp-bento-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}

.cp-bento-tag i {
  width: 5.5px;
  height: 5.5px;
  border-radius: 50%;
}

.cp-bento-tag.emerald {
  background: rgba(52, 211, 153, 0.14);
  border: 1px solid rgba(52, 211, 153, 0.30);
  color: #6ee7b7;
}

.cp-bento-tag.emerald i {
  background: #34d399;
}

.cp-bento-tag.amber {
  background: rgba(245, 166, 35, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.32);
  color: #fcd388;
}

.cp-bento-tag.amber i {
  background: #f59e0b;
}

.cp-bento-tag.gold {
  background: rgba(248, 196, 86, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.36);
  color: #ffe2a4;
}

.cp-bento-tag.gold i {
  background: #f5b444;
}

.cp-bento-ver {
  font-size: 11px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.48);
}

.cp-bento-card h3 {
  margin: 0 !important;
  font-size: 15px !important;
  font-weight: 750 !important;
  color: #ffffff !important;
}

.cp-bento-card p {
  margin: 0;
  font-size: 13px;
  line-height: 1.68;
  color: rgba(255, 255, 255, 0.76) !important;
}

.cp-proof-file {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 11px;
  border-radius: 10px;
  background: rgba(0, 0, 0, 0.30);
  border: 1px solid rgba(255, 255, 255, 0.08);
  color: #f3e4c3;
  font-size: 12.5px;
}

.cp-proof-file svg {
  flex-shrink: 0;
  color: #f5b444;
}

.cp-proof-file span {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.cp-proof-actions {
  margin-top: auto;
  padding-top: 4px;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.cp-proof-btn {
  display: inline-flex !important;
  align-items: center;
  justify-content: center;
  height: 32px;
  padding: 0 13px !important;
  border-radius: 999px !important;
  background: rgba(255, 255, 255, 0.07) !important;
  border: 1px solid rgba(255, 255, 255, 0.16) !important;
  color: rgba(255, 255, 255, 0.88) !important;
  font-size: 12px !important;
  font-weight: 650 !important;
  text-decoration: none !important;
  cursor: pointer;
  transition: background 0.16s, border-color 0.16s, transform 0.16s;
}

.cp-proof-btn:hover {
  background: rgba(255, 255, 255, 0.14) !important;
}

.cp-proof-btn.primary {
  background: linear-gradient(135deg, #f8bc50 0%, #e08d16 100%) !important;
  border-color: rgba(255, 228, 168, 0.45) !important;
  color: #161006 !important;
  font-weight: 750 !important;
}

.cp-proof-btn.primary:hover {
  transform: translateY(-1px);
  filter: brightness(1.06);
}

/* Sleek Dark-Glass History Accordion */
.cp-history {
  border-radius: 14px;
  background: rgba(12, 13, 18, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.09);
  overflow: hidden;
}

.cp-history > summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 13px 18px;
  cursor: pointer;
  list-style: none;
}

.cp-history > summary::-webkit-details-marker {
  display: none;
}

.cp-history-left {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13.5px;
  color: #ffffff;
}

.cp-history-caret {
  color: #f8c456;
  transition: transform 0.18s;
}

.cp-history[open] .cp-history-caret {
  transform: rotate(90deg);
}

.cp-history > summary small {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.50);
}

.cp-trail {
  margin: 0;
  padding: 10px 20px 16px;
  list-style: none;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 10px;
}

.cp-trail li {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 8px 12px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.025);
}

.cp-trail-dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #34d399;
  margin-top: 6px;
}

.cp-trail-main {
  flex: 1;
  min-width: 0;
}

.cp-trail-main strong {
  font-size: 13px;
  color: #ffffff;
}

.cp-trail-main small {
  color: rgba(255, 255, 255, 0.48);
  font-weight: 500;
}

.cp-trail-reason {
  margin: 3px 0 0;
  font-size: 12px;
  color: #fcd388;
}

.cp-trail-meta {
  flex: none;
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.46);
  font-variant-numeric: tabular-nums;
}

/* In-App Signed HTML Proof Modal */
.cp-modal-mask {
  position: fixed;
  inset: 0;
  z-index: 2200;
  background: rgba(6, 7, 10, 0.78);
  backdrop-filter: blur(8px);
  display: grid;
  place-items: center;
  padding: 24px;
}

.cp-modal-box {
  width: min(960px, 94vw);
  height: min(82vh, 780px);
  border-radius: 18px;
  background: #161820;
  border: 1px solid rgba(255, 255, 255, 0.14);
  box-shadow: 0 32px 72px rgba(0, 0, 0, 0.75);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.cp-modal-head {
  padding: 14px 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.09);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.cp-modal-title {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.cp-modal-title strong {
  color: #ffffff;
  font-size: 14px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.cp-modal-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.cp-modal-close {
  height: 32px;
  padding: 0 14px !important;
  border-radius: 999px !important;
  background: rgba(255, 255, 255, 0.08) !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  color: #ffffff !important;
  font-size: 12px;
  cursor: pointer;
}

.cp-modal-body {
  flex: 1;
  background: #ffffff;
  position: relative;
}

.cp-modal-state {
  height: 100%;
  display: grid;
  place-items: center;
  background: #14161e;
  color: rgba(255, 255, 255, 0.72);
  font-size: 14px;
}

.cp-modal-state.error {
  color: #fda4af;
}

.cp-modal-frame {
  width: 100%;
  height: 100%;
  border: 0;
  background: #ffffff;
}

@media (max-width: 960px) {
  .cp-stepper {
    grid-template-columns: 1fr;
    gap: 14px;
  }
  .cp-line {
    display: none;
  }
  .cp-bento {
    grid-template-columns: 1fr;
  }
}
</style>
