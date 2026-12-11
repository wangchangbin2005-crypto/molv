<script setup lang="ts">
import { clauseDiff } from './clauseDiff'
import LiveJob from './LiveJob.vue'
import ExternalCompare from './ExternalCompare.vue'
import { computed, nextTick, ref, watch } from 'vue'
import { locale, translateString } from './i18n'
import type { Evidence, PolicySource, Clause, Contract, Job, Run, Version } from './types'
import { serviceMessage } from './serviceMessage'

const props = defineProps<{
  contract: Contract
  jobs: Job[]
  busy: boolean
  checks: string[]
  account: string
  fromLedger?: boolean
  saveClause: (value: Record<string, unknown>) => Promise<boolean | undefined>
}>()
const emit = defineEmits<{
  back: []
  refresh: []
  retry: [job: Job]
  action: [action: string, value: Record<string, unknown>]
}>()

const latest = computed(() => props.contract.versions.at(-1)!)
const number = ref(props.contract.submitted || latest.value.number)
const version = computed(() => props.contract.versions.find(v => v.number === number.value)!)
const current = computed(() => number.value === latest.value.number && number.value === props.contract.submitted)
const supplement = computed(
  () =>
    current.value &&
    props.contract.status === 'returned' &&
    !props.contract.return_batches?.some(b => b.version === number.value) &&
    props.contract.reviews.some(r => r.version === number.value) &&
    !props.contract.reviews.some(r => r.version === number.value && r.source === 'approval'),
)
const reviewable = computed(() => (current.value && props.contract.status === 'review') || supplement.value)

const job = computed(() => {
  const jobs = props.jobs.filter(j => j.contract === props.contract.id && j.version === number.value)
  return jobs.find(j => j.kind === 'legal_suggestions') || jobs.find(j => j.kind === 'review')
})
const report = computed(() => job.value?.result)
const suggestions = computed(() => report.value?.changes || [])
const prepared = computed(() => job.value?.status === 'done' && Array.isArray(report.value?.changes))

type Finding = {
  manual?: boolean
  sources?: Evidence[]
  policy_sources?: PolicySource[]
  quote: string
  issue: string
  text: string
}
const live = ref<Record<string, Finding>>({})
const decisions = ref<Record<string, 'accept' | 'skip' | 'owner' | 'approver'>>({})
const edits = ref<Record<string, string>>({})
const activeId = ref('')
const focusedDocClause = ref('')
const editing = ref('')
const editText = ref('')
const reasons = ref<Record<string, string>>({})
const manual = ref(false)
const manualTarget = ref('')
const manualEdits = ref<Record<string, string>>({})
const storageError = ref(false)
const docTab = ref<'clauses' | 'attachments'>('clauses')
const a4PaperRef = ref<HTMLElement | null>(null)

const draftKey = computed(() => JSON.stringify(['contract-legal', props.account, props.contract.id, number.value]))
watch(
  draftKey,
  key => {
    let data
    try {
      data = JSON.parse(sessionStorage.getItem(key) || '{}')
    } catch {
      data = {}
    }
    live.value = {}
    decisions.value = data.decisions || {}
    edits.value = data.edits || {}
    reasons.value = data.reasons || {}
    editing.value = data.editing || ''
    editText.value = data.editText || ''
    activeId.value = data.active || ''
    manual.value = !!data.manual
    manualEdits.value = data.manualEdits || {}
    manualTarget.value = data.manualTarget || ''
  },
  { immediate: true, flush: 'sync' },
)
watch(
  [decisions, edits, reasons, editing, editText, activeId, manual, manualEdits, manualTarget, reviewable],
  () => {
    try {
      if (!reviewable.value) {
        sessionStorage.removeItem(draftKey.value)
        return
      }
      sessionStorage.setItem(
        draftKey.value,
        JSON.stringify({
          decisions: decisions.value,
          edits: edits.value,
          reasons: reasons.value,
          editing: editing.value,
          editText: editText.value,
          active: activeId.value,
          manual: manual.value,
          manualEdits: manualEdits.value,
          manualTarget: manualTarget.value,
        }),
      )
      storageError.value = false
    } catch {
      storageError.value = true
    }
  },
  { deep: true },
)

const findings = computed(() =>
  version.value.clauses.flatMap(clause => {
    const change = suggestions.value.find(item => item.clause === clause.id)
    const row = prepared.value
      ? change
        ? {
            issue:
              report.value?.issues
                .filter(i => i.id && change.reviews.includes(i.id))
                .map(i => i.issue)
                .join('；') || '建议修订本条',
            text: change.text,
            manual: change.manual,
            sources: change.sources,
            policy_sources: change.policy_sources,
            quote: report.value?.evidence.find(e => e.kind === 'clause' && e.id === clause.id)?.text || '',
          }
        : undefined
      : live.value[clause.id]
    return row?.issue ? [{ ...row, clause }] : []
  }),
)

function disposition(row: { clause: Clause; manual?: boolean }) {
  return decisions.value[row.clause.id] || (row.manual ? 'accept' : undefined)
}

const ruleAlerts = computed(() => version.value.rule_alerts || report.value?.rule_alerts || [])
const highRuleAlerts = computed(() => ruleAlerts.value.filter(r => r.level === 'high'))
const activeRuleAlerts = computed(() => (active.value ? ruleAlerts.value.filter(r => r.clause === active.value!.clause.id) : []))

function isSensitive(row: { clause: Clause; text: string; policy_sources?: PolicySource[] }) {
  return (
    Boolean(row.policy_sources?.length) ||
    /【[^】]*(?:待确认|待核实|待填写|待补充|业务确认)[^】]*】/.test(row.text) ||
    ruleAlerts.value.some(r => r.level === 'high' && r.clause === row.clause.id)
  )
}

const bulkEligible = computed(() => findings.value.filter(r => !disposition(r) && !isSensitive(r)))
const sensitivePending = computed(() => findings.value.filter(r => !disposition(r) && isSensitive(r)).length)
const selected = computed(() => findings.value.filter(r => ['accept', 'owner'].includes(disposition(r) || '')).map(r => r.clause.id))
const pending = computed(() => findings.value.filter(r => !disposition(r)).length)
const active = computed(() => findings.value.find(row => row.clause.id === activeId.value) ?? findings.value[0])
const diff = computed(() => {
  if (!active.value) return { original: [], proposed: [] }
  const orig = active.value.clause.text
  const prop = edits.value[active.value.clause.id] ?? active.value.text
  return locale.value === 'en'
    ? clauseDiff(translateString(orig), translateString(prop))
    : clauseDiff(orig, prop)
})

// Dynamic risk score gauge (0..100) for ContractLens-style top overview ring
const riskScore = computed(() => {
  const highPenalty = highRuleAlerts.value.length * 11
  const medPenalty = Math.max(0, ruleAlerts.value.length - highRuleAlerts.value.length) * 3
  const inputPenalty = (props.contract.input_alerts?.length || 0) * 8
  const unresolvedCount = reviewable.value ? pending.value : findings.value.length
  const findingPenalty = Math.min(28, unresolvedCount * 4)
  return Math.max(18, Math.min(98, 98 - highPenalty - medPenalty - inputPenalty - findingPenalty))
})
const gaugeRadius = 36
const gaugeCircumference = 2 * Math.PI * gaugeRadius
const gaugeArc = gaugeCircumference * 0.75 // 270 deg horseshoe arc
const gaugeDashOffset = computed(() => gaugeArc * (1 - riskScore.value / 100))
const gaugeTone = computed(() => (riskScore.value >= 85 ? 'safe' : riskScore.value >= 65 ? 'warn' : 'danger'))

function clauseStatusTag(row: { clause: Clause; text: string; manual?: boolean; policy_sources?: PolicySource[] }) {
  const d = decisions.value[row.clause.id]
  if (d === 'owner') return { text: '待补充', cls: 'warn' }
  if (d === 'approver') return { text: '交审批', cls: 'warn' }
  if (d === 'skip') return { text: '保留', cls: 'muted' }
  if (row.manual) return { text: '人工已改', cls: 'ok' }
  if (d === 'accept') return { text: '已采纳', cls: 'ok' }
  if (isSensitive(row)) return { text: '高敏', cls: 'danger' }
  return { text: '待审核', cls: 'warn' }
}

const decisionLabel = (id: string) =>
  decisions.value[id] === 'owner'
    ? '待经办补充'
    : decisions.value[id] === 'approver'
      ? '提请审批'
      : decisions.value[id] === 'skip'
        ? '保留原文'
        : findings.value.some(r => r.clause.id === id && r.manual)
          ? '人工已改'
          : decisions.value[id] === 'accept'
            ? '已采纳'
            : '待审核'

function decide(id: string, decision: 'accept' | 'skip' | 'owner' | 'approver') {
  decisions.value[id] = decision
  const rows = findings.value
  const index = rows.findIndex(r => r.clause.id === id)
  const next = [...rows.slice(index + 1), ...rows.slice(0, index)].find(r => !disposition(r))
  activeId.value = next?.clause.id ?? id
}

const position = computed(() => findings.value.findIndex(r => r.clause.id === active.value?.clause.id))
function step(offset: number) {
  const row = findings.value[position.value + offset]
  if (row && !editing.value) activeId.value = row.clause.id
}

function saveEdit(id: string) {
  if (!editText.value.trim()) return
  edits.value[id] = editText.value.trim()
  editing.value = ''
  decide(id, 'accept')
}

function confirm() {
  if (!reviewable.value || props.busy || !prepared.value || pending.value || editing.value) return
  const retained = Object.fromEntries(
    findings.value.filter(r => ['skip', 'approver'].includes(disposition(r) || '')).map(r => [r.clause.id, reasons.value[r.clause.id]?.trim() || '']),
  )
  const escalated = findings.value.filter(r => disposition(r) === 'approver').map(r => r.clause.id)
  const business = findings.value.filter(r => disposition(r) === 'owner').map(r => r.clause.id)
  if (selected.value.length)
    emit('action', 'handoff_suggestions', {
      version: number.value,
      id: job.value?.id,
      kind: job.value?.kind,
      retained,
      business,
      escalated,
      clauses: selected.value,
      edits: Object.fromEntries(selected.value.filter(id => id in edits.value).map(id => [id, edits.value[id]])),
    })
  else if (!supplement.value)
    emit('action', 'review', {
      version: number.value,
      decision: 'pass',
      kind: job.value?.kind,
      id: job.value?.id,
      retained,
      escalated,
      text: findings.value.length ? '法务已逐项核对，决定保留原文。' : '本版逐条复核完成，无修改建议。',
    })
}

const manualClause = computed(() => version.value.clauses.find(c => c.id === manualTarget.value))
const manualFinding = computed(() => findings.value.find(r => r.clause.id === manualTarget.value))
const manualBody = computed({
  get: () =>
    manualEdits.value[manualTarget.value] ??
    edits.value[manualTarget.value] ??
    (manualFinding.value?.manual ? manualFinding.value.text : manualClause.value?.text) ??
    '',
  set: (text: string) => {
    manualEdits.value[manualTarget.value] = text
  },
})

function takeOver() {
  const unfinished = prepared.value ? undefined : version.value.clauses.find(c => !live.value[c.id])
  manualTarget.value = unfinished?.id || active.value?.clause.id || version.value.clauses[0]?.id || ''
  manual.value = true
}

async function saveManualClause() {
  const clause = manualClause.value
  const task = job.value
  if (!clause || !task || !manualBody.value.trim() || props.busy) return
  const numberAtSave = number.value
  const changed = manualBody.value.trim() !== clause.text.trim()
  const ok = await props.saveClause({ version: numberAtSave, id: task.id, clause: clause.id, text: manualBody.value.trim() })
  if (!ok || number.value !== numberAtSave) return
  delete manualEdits.value[clause.id]
  delete edits.value[clause.id]
  delete reasons.value[clause.id]
  if (changed) decisions.value[clause.id] = 'accept'
  else delete decisions.value[clause.id]
  activeId.value = clause.id
  manual.value = false
}

const highlightedClauseId = computed(() => {
  if (!reviewable.value) return focusedDocClause.value || ''
  return manual.value ? manualTarget.value : active.value?.clause.id || focusedDocClause.value || ''
})

async function scrollA4ToClause(clauseId: string) {
  if (!clauseId || docTab.value !== 'clauses') return
  await nextTick()
  const el = a4PaperRef.value?.querySelector(`[data-clause-id="${CSS.escape(clauseId)}"]`)
  el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

watch(
  highlightedClauseId,
  id => {
    if (id) {
      docTab.value = 'clauses'
      void scrollA4ToClause(id)
    }
  },
  { immediate: true },
)

function locateClause(clauseId: string) {
  focusedDocClause.value = clauseId
  docTab.value = 'clauses'
  if (!editing.value && findings.value.some(f => f.clause.id === clauseId)) {
    activeId.value = clauseId
  }
  void scrollA4ToClause(clauseId)
}

function clickA4Clause(clauseId: string) {
  focusedDocClause.value = clauseId
  if (!editing.value && !manual.value && findings.value.some(f => f.clause.id === clauseId)) {
    activeId.value = clauseId
  }
}

const cited = computed(() => report.value?.evidence || [])
const history = computed(() => props.contract.reviews.filter(r => r.version === number.value))
const previousIssues = computed(() =>
  props.contract.reviews.filter(r => {
    const prior = Object.entries(r.checks || {})
      .filter(([v]) => Number(v) < number.value)
      .sort(([a], [b]) => Number(b) - Number(a))
    return r.version < number.value && prior[0]?.[1].state !== 'resolved'
  }),
)
function issueText(v: number, r: Contract['reviews'][number]) {
  const group = r.target_kind === 'attachment' ? 'attachments' : 'clauses'
  return props.contract.versions.find(row => row.number === v)?.[group].find(row => row.id === r.clause)?.text || ''
}
const conclusions = computed(() => props.contract.review_conclusions?.filter(r => r.version === number.value) || [])
const runs = computed(() => props.contract.runs.filter(r => r.version === number.value && r.purpose !== 'assessment'))
const assessments = computed(() => props.contract.runs.filter(r => r.version === number.value && r.purpose === 'assessment'))
const manualText = ref('')
const previous = ref<number>()
watch(
  number,
  () => {
    manualText.value = ''
    previous.value = props.contract.versions.filter(v => v.number < number.value).at(-1)?.number
    docTab.value = 'clauses'
  },
  { immediate: true },
)
const base = computed(() => props.contract.versions.find(v => v.number === previous.value))
function changedText(oldText: string, newText: string) {
  let start = 0
  let end = 0
  const shorter = Math.min(oldText.length, newText.length)
  while (start < shorter && oldText[start] === newText[start]) start++
  while (end < shorter - start && oldText.at(-1 - end) === newText.at(-1 - end)) end++
  return {
    head: oldText.slice(0, start),
    old: oldText.slice(start, oldText.length - end),
    next: newText.slice(start, newText.length - end),
    tail: oldText.slice(oldText.length - end),
  }
}
function compare(oldRows: Clause[], newRows: Clause[], kind: string) {
  return [...new Set([...oldRows, ...newRows].map(c => c.id))].flatMap(id => {
    const a = oldRows.find(c => c.id === id)
    const b = newRows.find(c => c.id === id)
    return a?.text === b?.text && a?.heading === b?.heading
      ? []
      : [
          {
            key: kind + id,
            label: kind + ' ' + id,
            old: a,
            new: b,
            diff: changedText(a?.text || '', b?.text || ''),
            change: !a ? '新增' : !b ? '删除' : '修改',
          },
        ]
  })
}
function differences(a: Version, b: Version) {
  return [...compare(a.clauses, b.clauses, '条款'), ...compare(a.attachments, b.attachments, '附件')]
}
const changes = computed(() => (base.value ? differences(base.value, version.value) : []))
function resolve(run: Run, kind: string, id: string) {
  emit('action', 'resolve_source', { id: run.id, kind, source: id })
}

const states: Record<string, string> = {
  draft: '草稿',
  review: '待法务审查',
  returned: '退回修订',
  approval: '已交审批',
  approved: '审批通过',
  signed: '已签署',
  archived: '已归档',
  voided: '已作废',
}
const recheckLabels: Record<string, string> = { resolved: '已解决', partial: '部分解决', open: '仍待处理' }
const uncheckedPrevious = computed(() => previousIssues.value.filter(r => !r.checks?.[number.value]?.state).length)
const activePreviousIssues = computed(() =>
  active.value ? previousIssues.value.filter(r => (r.target_kind || 'clause') === 'clause' && r.clause === active.value!.clause.id) : [],
)
const ctxDrawer = ref<'' | 'context' | 'rules' | 'followup'>('')
const materialTab = ref<'compare' | 'records'>('compare')
watch(
  number,
  () => {
    ctxDrawer.value = ''
  },
  { immediate: true },
)
</script>

<template>
  <div class="lr-page">
    <!-- Lifted Warm-Graphite Dark Studio Backdrop (Teleported to body for zero layout gap & full viewport) -->
    <Teleport to="body">
      <div class="lr-studio-bg" aria-hidden="true">
        <div class="lr-bg-glow"></div>
        <div class="lr-bg-dots"></div>
      </div>
    </Teleport>

    <!-- Two-Tier BoardUI Command Header (Row 1: Identity + Primary Actions | Row 2: Telemetry + Quick Drawers) -->
    <section class="lr-hero-card" :class="{ archive: !reviewable }">
      <div class="lr-hero-top">
        <!-- Left: Back + Contract Identity -->
        <div class="lr-hero-left">
          <button
            type="button"
            class="lr-back-circle"
            :title="fromLedger ? '返回合同台账' : '返回审查待办'"
            :aria-label="fromLedger ? '返回合同台账' : '返回审查待办'"
            @click="$emit('back')"
          >
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
              <path d="M10.5 3.5 6 8l4.5 4.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>

          <div class="lr-hero-main">
            <div class="lr-title-row">
              <h1>{{ contract.title }}</h1>
              <span class="lr-state-tag" :class="{ archived: ['signed', 'archived', 'approved'].includes(contract.status) }">
                <i aria-hidden="true"></i>{{ states[contract.status] || contract.status }}
              </span>
              <span v-if="contract.skill_name" class="lr-skill-tag">{{ contract.skill_name }}</span>
            </div>
            <div class="lr-sub-meta">
              <span>相对方：{{ contract.party || '待确认' }}</span>
              <template v-if="contract.our_role"><i>·</i><span>我方：{{ contract.our_role }}</span></template>
              <i>·</i><code>{{ contract.id }}</code>
            </div>
          </div>
        </div>

        <!-- Right: Version Picker & Document Actions -->
        <div class="lr-hero-actions">
          <label class="lr-ver-picker">
            <span>版本</span>
            <select v-model.number="number">
              <option v-for="v in contract.versions" :key="v.number" :value="v.number">
                V{{ v.number }}{{ contract.submitted === v.number ? ' · 送审版' : '' }}
              </option>
            </select>
          </label>
          <button
            v-if="current && contract.status === 'review' && (!prepared || manual)"
            type="button"
            class="lr-ghost-pill"
            :class="{ on: manual }"
            :disabled="busy || !!editing || !job"
            :aria-expanded="manual"
            @click="manual ? (manual = false) : takeOver()"
          >
            {{ manual ? '返回对照审查' : '手动接管修改' }}
          </button>
          <a class="lr-outline-btn" :href="'/api/contracts/' + encodeURIComponent(contract.id) + '/export-docx?version=' + number">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
              <path d="M8 2.5v7.5m0 0-2.8-2.8M8 10l2.8-2.8M3 13h10" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            导出 Word
          </a>
          <a
            v-if="contract.source_file"
            class="lr-outline-btn subtle"
            :href="'/api/contracts/' + encodeURIComponent(contract.id) + '/source-file'"
          >
            下载原件
          </a>
        </div>
      </div>

      <!-- Row 2: Hairline-Separated Telemetry Strip & Quick Inspect Triggers -->
      <div class="lr-hero-strip">
        <div class="lr-hero-mid">
          <div v-if="reviewable" class="lr-score-unit" :title="'综合风控评分 ' + riskScore">
            <div class="lr-mini-gauge" :data-tone="gaugeTone">
              <svg viewBox="0 0 44 44" aria-hidden="true">
                <circle class="lr-mg-track" cx="22" cy="22" r="17" />
                <circle
                  class="lr-mg-fill"
                  cx="22"
                  cy="22"
                  r="17"
                  :stroke="gaugeTone === 'safe' ? '#34d399' : '#f59e0b'"
                  :stroke-dasharray="2 * Math.PI * 17"
                  :stroke-dashoffset="2 * Math.PI * 17 * (1 - riskScore / 100)"
                  transform="rotate(-90 22 22)"
                />
              </svg>
              <strong>{{ riskScore }}</strong>
            </div>
            <div class="lr-score-meta">
              <span>风控评分</span>
              <b :class="gaugeTone">{{ gaugeTone === 'safe' ? '可控' : '需重点复核' }}</b>
            </div>
          </div>

          <div class="lr-hero-kpis">
            <div>
              <span>合同条款</span>
              <b>{{ version.clauses.length }} 条</b>
            </div>
            <div>
              <span>版本留痕</span>
              <b>{{ contract.versions.length }} 版</b>
            </div>
            <div v-if="reviewable && findings.length">
              <span>审查进度</span>
              <b>{{ findings.length - pending }}/{{ findings.length }}</b>
            </div>
          </div>
        </div>

        <div v-if="reviewable && (ruleAlerts.length || contract.deal_context || previousIssues.length)" class="lr-pills">
          <button
            v-if="ruleAlerts.length"
            type="button"
            class="lr-pill"
            :class="[highRuleAlerts.length ? 'rose' : 'amber', { active: ctxDrawer === 'rules' }]"
            @click="ctxDrawer = ctxDrawer === 'rules' ? '' : 'rules'"
          >
            {{ highRuleAlerts.length ? '高危规则 ' + highRuleAlerts.length : '规则提示 ' + ruleAlerts.length }}
            <span class="caret">{{ ctxDrawer === 'rules' ? '▴' : '▾' }}</span>
          </button>
          <button
            v-if="contract.deal_context"
            type="button"
            class="lr-pill slate"
            :class="{ active: ctxDrawer === 'context' }"
            @click="ctxDrawer = ctxDrawer === 'context' ? '' : 'context'"
          >
            交易底线 <span class="caret">{{ ctxDrawer === 'context' ? '▴' : '▾' }}</span>
          </button>
          <button
            v-if="previousIssues.length"
            type="button"
            class="lr-pill amber"
            :class="{ active: ctxDrawer === 'followup' }"
            @click="ctxDrawer = ctxDrawer === 'followup' ? '' : 'followup'"
          >
            上轮复核 {{ uncheckedPrevious ? '待核 ' + uncheckedPrevious : '已核全' }}/{{ previousIssues.length }}
            <span class="caret">{{ ctxDrawer === 'followup' ? '▴' : '▾' }}</span>
          </button>
        </div>
      </div>
    </section>

    <!-- High-priority Input Guard Alert (always visible when triggered) -->
    <section v-if="contract.input_alerts?.length" class="lr-alert-banner" role="alert">
      <div class="lr-alert-head">
        <strong>⚠ 输入层安全扫描拦截 {{ contract.input_alerts.length }} 项异常（隐藏/注入文本已隔离清洗）</strong>
        <a v-if="contract.source_file" :href="'/api/contracts/' + encodeURIComponent(contract.id) + '/source-file'">下载上传原件核验 →</a>
      </div>
      <ul>
        <li v-for="(a, idx) in contract.input_alerts" :key="idx">
          <span class="guard-pill" :class="a.level">{{ a.category }}</span>
          <span>{{ a.detail }}</span>
          <code v-if="a.sample">「{{ a.sample }}」</code>
        </li>
      </ul>
    </section>

    <!-- Expandable Context Drawer (Rule Pre-check / Deal Context / Previous Issues) -->
    <section v-if="ctxDrawer" class="lr-drawer">
      <div v-if="ctxDrawer === 'context' && contract.deal_context" class="lr-drawer-body">
        <div class="lr-drawer-head"><strong>文本外交易背景与谈判底线（经办人补充）</strong><button type="button" class="lr-close" @click="ctxDrawer = ''">收起</button></div>
        <p class="lr-context-text">{{ contract.deal_context }}</p>
      </div>
      <div v-else-if="ctxDrawer === 'rules' && ruleAlerts.length" class="lr-drawer-body">
        <div class="lr-drawer-head"><strong>确定性规则预检清单（与大模型交叉互校）</strong><button type="button" class="lr-close" @click="ctxDrawer = ''">收起</button></div>
        <ul class="lr-rule-list">
          <li v-for="(ra, idx) in ruleAlerts" :key="idx">
            <span class="guard-pill" :class="ra.level">{{ ra.rule }}</span>
            <b>{{ ra.clause === '0' ? '合同前文' : '第 ' + ra.clause + ' 条' }}</b>
            <span class="lr-rule-desc">{{ ra.detail }}</span>
            <button type="button" class="lr-jump-btn" @click="locateClause(ra.clause)">定位原文 ↗</button>
          </li>
        </ul>
      </div>
      <div v-else-if="ctxDrawer === 'followup' && previousIssues.length" class="lr-drawer-body">
        <div class="lr-drawer-head"><strong>上轮退回问题复核 · 共 {{ previousIssues.length }} 项</strong><button type="button" class="lr-close" @click="ctxDrawer = ''">收起</button></div>
        <div class="lr-followup-scroll">
          <details v-for="r in previousIssues" :key="r.id" class="lr-followup-row">
            <summary>
              <span class="lr-f-tag">V{{ r.version }} · {{ r.target_kind === 'attachment' ? '附件' : '条款' }} {{ r.clause }}</span>
              <span class="lr-f-text">{{ r.text }}</span>
              <span class="lr-pill" :class="r.checks?.[number]?.state === 'resolved' ? 'emerald' : 'amber'">
                {{ recheckLabels[r.checks?.[number]?.state || ''] || '待复核' }}
              </span>
            </summary>
            <div class="lr-f-detail">
              <div class="lr-f-compare">
                <div><small>V{{ r.version }} 原文</small><p>{{ issueText(r.version, r) || '整份合同' }}</p></div>
                <div><small>V{{ number }} 送审原文</small><p>{{ issueText(number, r) || '请核对整版材料' }}</p></div>
              </div>
              <p v-if="report?.rechecks?.[r.id]" class="lr-ai-recheck">
                AI 复核建议 · <b>{{ report.rechecks[r.id].assessment }}</b>「{{ report.rechecks[r.id].quote }}」
              </p>
              <label v-if="current && contract.status === 'review'" class="lr-recheck-select">
                法务复核结论
                <select
                  :disabled="busy"
                  :value="r.checks?.[number]?.state || ''"
                  @change="$emit('action', 'check_previous_issue', { version: number, id: r.id, state: ($event.target as HTMLSelectElement).value })"
                >
                  <option disabled value="">选择结论</option>
                  <option value="resolved">已解决</option>
                  <option value="partial">部分解决</option>
                  <option value="open">仍待处理</option>
                </select>
              </label>
            </div>
          </details>
        </div>
      </div>
    </section>

    <!-- Active Review: 3-Column Desk | Archive/Read-Only: Clean 2-Column Dossier Reader -->
    <div class="lr-workspace" :class="{ archive: !reviewable }">
      <!-- Column 1: Clause Index -->
      <aside class="lr-card lr-col-index" aria-label="条款目录">
        <header class="lr-col-head">
          <h2>{{ reviewable ? '审查条款' : '合同目录' }}</h2>
          <span v-if="reviewable && findings.length" class="lr-progress-pill">{{ findings.length - pending }}/{{ findings.length }}</span>
          <span v-else class="lr-progress-pill">{{ version.clauses.length }} 条</span>
        </header>
        <div v-if="reviewable && findings.length" class="lr-clause-list" role="group" aria-label="选择审查条款">
          <button
            v-for="row in findings"
            :key="row.clause.id"
            type="button"
            class="lr-clause-item"
            :class="{ active: active?.clause.id === row.clause.id && !manual }"
            :disabled="!!editing"
            @click="manual = false; activeId = row.clause.id"
          >
            <span class="lr-clause-label">{{ row.clause.id === '0' ? '' : row.clause.id + ' · ' }}{{ row.clause.heading }}</span>
            <span class="lr-mini-tag" :class="clauseStatusTag(row).cls">{{ clauseStatusTag(row).text }}</span>
          </button>
        </div>
        <div v-else class="lr-clause-list" role="group" aria-label="全部合同条款">
          <button
            v-for="c in version.clauses"
            :key="c.id"
            type="button"
            class="lr-clause-item"
            :class="{ active: highlightedClauseId === c.id }"
            @click="locateClause(c.id)"
          >
            <span class="lr-clause-label">{{ c.id === '0' ? '' : c.id + ' · ' }}{{ c.heading }}</span>
          </button>
        </div>

        <!-- Compact Archive Dossier Summary (Only in Read-Only Archive View) -->
        <div v-if="!reviewable" class="lr-archive-meta">
          <div><span>版本留痕</span><b>共 {{ contract.versions.length }} 版</b></div>
          <div><span>当前状态</span><b>{{ states[contract.status] || contract.status }}</b></div>
          <p v-if="conclusions.length" class="lr-archive-note">{{ conclusions.at(-1)?.text || '已完成法务复核' }}</p>
        </div>
      </aside>

      <!-- Column 2: Center Diff & Decision Card (Shown ONLY when actively reviewing — zero stale read-only AI clutter!) -->
      <section v-if="reviewable" class="lr-card lr-col-diff">
        <LiveJob
          v-if="job && ['queued', 'running', 'failed'].includes(job.status)"
          v-show="!manual"
          :job="job"
          compact
          @checkpoint="live = $event"
          @finished="$emit('refresh')"
        />

        <div v-if="!manual && job?.status === 'failed'" class="lr-interrupt" role="alert">
          <div>
            <strong>{{ findings.length ? '其余条款尚未审完' : '尚未生成修改建议' }}</strong>
            <p>{{ serviceMessage(job.error || '智能审查未完成') }}</p>
          </div>
          <button type="button" class="lr-dark-btn" :disabled="busy" @click="$emit('retry', job)">继续智能审查</button>
        </div>

        <!-- Manual Clause Takeover Editor -->
        <div v-if="manual && current && contract.status === 'review'" class="lr-manual-desk">
          <header class="lr-diff-head">
            <h3>人工修改条款</h3>
            <button type="button" class="lr-close" @click="manual = false">返回对照审查</button>
          </header>
          <label class="lr-field">
            <span>选择条款</span>
            <select v-model="manualTarget" :disabled="busy">
              <option v-for="c in version.clauses" :key="c.id" :value="c.id">
                {{ c.id === '0' ? '' : '第 ' + c.id + ' 条 · ' }}{{ c.heading }}
              </option>
            </select>
          </label>
          <template v-if="manualClause">
            <label class="lr-field">
              <span>本条修改后正文</span>
              <textarea v-model="manualBody" :disabled="busy" maxlength="100000" rows="8"></textarea>
            </label>
            <p class="lr-muted-tip">
              {{
                manualFinding?.issue && manualBody.trim() === manualClause.text.trim()
                  ? '可在正文中直接调整措辞；如需沿用原文，请返回对照审查并选择「保留原文」。'
                  : '右侧原文面板已同步定位本条；保存后将自动保留此人工修改稿。'
              }}
            </p>
            <div class="lr-action-row">
              <button
                type="button"
                class="lr-dark-btn"
                :disabled="busy || !job || !manualBody.trim() || (!!manualFinding?.issue && manualBody.trim() === manualClause.text.trim())"
                @click="saveManualClause"
              >
                {{ busy ? '正在保存…' : manualBody.trim() === manualClause.text.trim() ? '确认本条原文并继续' : '保存本条并继续审核' }}
              </button>
            </div>
          </template>
        </div>

        <!-- Active Clause Review & Redline Diff -->
        <template v-else-if="active">
          <small v-if="reviewable && storageError" role="alert" class="lr-storage-warn">浏览器无法暂存进度，请在离页前完成提交。</small>
          <article class="lr-diff-body" :key="active.clause.id">
            <header class="lr-diff-head">
              <div class="lr-diff-title">
                <h3>{{ active.clause.id === '0' ? '' : '第 ' + active.clause.id + ' 条 · ' }}{{ active.clause.heading }}</h3>
              </div>
              <div class="lr-diff-badges">
                <span v-if="isSensitive(active)" class="lr-pill amber">须逐条人工核对</span>
                <span v-if="reviewable" class="lr-pill" :class="clauseStatusTag(active).cls">{{ decisionLabel(active.clause.id) }}</span>
              </div>
            </header>

            <!-- Deterministic Rule Alert for This Clause -->
            <div v-if="activeRuleAlerts.length" class="lr-rule-callout">
              <div v-for="(ra, idx) in activeRuleAlerts" :key="idx" class="lr-rule-callout-item">
                <span class="lr-bang" aria-hidden="true">!</span>
                <div><b>{{ ra.rule }}：</b><span>{{ ra.detail }}</span></div>
              </div>
            </div>

            <!-- Previous-Round Contextual Issue -->
            <details v-for="r in activePreviousIssues" :key="'ctx-' + r.id" class="lr-inline-followup">
              <summary>
                <span>本条上轮问题（V{{ r.version }}）</span>
                <span class="lr-pill" :class="r.checks?.[number]?.state === 'resolved' ? 'emerald' : 'amber'">
                  {{ recheckLabels[r.checks?.[number]?.state || ''] || '待复核' }}
                </span>
              </summary>
              <div class="lr-inline-followup-body">
                <p>{{ r.text }}</p>
                <p v-if="report?.rechecks?.[r.id]" class="lr-ai-recheck">
                  AI 复核 · <b>{{ report.rechecks[r.id].assessment }}</b>「{{ report.rechecks[r.id].quote }}」
                </p>
                <label v-if="current && contract.status === 'review'" class="lr-recheck-select">
                  法务复核结论
                  <select
                    :disabled="busy"
                    :value="r.checks?.[number]?.state || ''"
                    @change="$emit('action', 'check_previous_issue', { version: number, id: r.id, state: ($event.target as HTMLSelectElement).value })"
                  >
                    <option disabled value="">选择结论</option>
                    <option value="resolved">已解决</option>
                    <option value="partial">部分解决</option>
                    <option value="open">仍待处理</option>
                  </select>
                </label>
              </div>
            </details>

            <!-- Reason Summary -->
            <p class="lr-issue-summary"><b>{{ active.manual ? '人工核对说明' : '风险与修改依据' }}：</b>{{ active.issue }}</p>

            <!-- Side-by-Side Diff Pair (Clean Red / Green Cards) -->
            <div class="lr-diff-pair">
              <div class="lr-box lr-box-old">
                <div class="lr-box-cap">送审原文</div>
                <p>
                  <template v-for="(part, i) in diff.original" :key="i">
                    <del v-if="part.changed">{{ part.text }}</del>
                    <template v-else>{{ part.text }}</template>
                  </template>
                </p>
              </div>
              <div class="lr-box lr-box-new">
                <div class="lr-box-cap">{{ active.manual || active.clause.id in edits ? '法务调整稿' : 'AI 建议改文' }}</div>
                <textarea v-if="editing === active.clause.id" v-model="editText" rows="7" maxlength="100000" aria-label="调整建议改文"></textarea>
                <p v-else>
                  <template v-for="(part, i) in diff.proposed" :key="i">
                    <ins v-if="part.changed">{{ part.text }}</ins>
                    <template v-else>{{ part.text }}</template>
                  </template>
                </p>
              </div>
            </div>

            <!-- Action Row + Inline Audit Fingerprint -->
            <div v-if="reviewable" class="lr-action-wrap">
              <div class="lr-action-row">
                <template v-if="editing">
                  <button
                    type="button"
                    class="lr-dark-btn"
                    :disabled="!editText.trim() || editText.trim() === active.clause.text.trim()"
                    @click="saveEdit(active.clause.id)"
                  >
                    保存并采纳
                  </button>
                  <button type="button" class="lr-outline-btn subtle" @click="editing = ''">取消</button>
                </template>
                <template v-else>
                  <button type="button" class="lr-dark-btn" @click="decide(active.clause.id, 'accept')">
                    {{ active.manual ? '采用此改文' : '采纳建议' }}
                  </button>
                  <button
                    type="button"
                    class="lr-outline-btn"
                    @click="editing = active.clause.id; editText = edits[active.clause.id] ?? active.text"
                  >
                    调整措辞
                  </button>
                  <button type="button" class="lr-outline-btn" @click="decide(active.clause.id, 'skip')">保留原文</button>
                  <div class="lr-step-nav">
                    <button type="button" class="lr-icon-btn" aria-label="上一条" :disabled="position <= 0" @click="step(-1)">‹</button>
                    <span>{{ position + 1 }}/{{ findings.length }}</span>
                    <button type="button" class="lr-icon-btn" aria-label="下一条" :disabled="position >= findings.length - 1" @click="step(1)">›</button>
                  </div>
                </template>
              </div>

              <div v-if="!editing" class="lr-secondary-row">
                <div class="lr-secondary-left">
                  <details class="lr-mini-pop">
                    <summary>更多流转 ▾</summary>
                    <div class="lr-pop-body">
                      <button type="button" @click="decide(active.clause.id, 'owner')">请经办人补全条款</button>
                      <button type="button" @click="decide(active.clause.id, 'approver')">保留并提请审批决定</button>
                    </div>
                  </details>
                  <!-- Only show retain-reason input when clause is marked 保留原文 or 提请审批 -->
                  <details
                    v-if="['skip', 'approver'].includes(decisions[active.clause.id] || '') || reasons[active.clause.id]?.trim()"
                    class="lr-mini-pop"
                  >
                    <summary>{{ reasons[active.clause.id]?.trim() ? '已填保留理由 ▾' : '补充保留理由 ▾' }}</summary>
                    <div class="lr-pop-body">
                      <textarea v-model="reasons[active.clause.id]" maxlength="1500" rows="2" placeholder="选填：说明保留原文的商业或风控考量"></textarea>
                    </div>
                  </details>
                  <details v-if="active.sources?.length || active.policy_sources?.length" class="lr-mini-pop">
                    <summary>
                      审查依据 ({{ (active.sources?.length || 0) + (active.policy_sources?.length || 0) }}) ▾
                    </summary>
                    <div class="lr-pop-body lr-sources-pop">
                      <blockquote v-for="s in active.sources" :key="s.kind + s.id + s.text">
                        <strong>{{ s.kind === 'attachment' ? '附件' : '条款' }} {{ s.id }} · {{ s.title }}</strong>
                        <p>{{ s.text }}</p>
                      </blockquote>
                      <blockquote v-for="p in active.policy_sources" :key="p.id">
                        <strong>{{ p.title }} · {{ p.section }} {{ p.version }}</strong>
                        <p>{{ p.body }}</p>
                      </blockquote>
                    </div>
                  </details>
                </div>
                <span v-if="report?.audit_meta" class="lr-fingerprint" title="AI 审查留痕指纹">
                  {{ report.audit_meta.model }} · #{{ report.audit_meta.prompt_hash }}
                </span>
              </div>
            </div>
            <div v-else-if="report?.audit_meta" class="lr-readonly-foot">
              <span class="lr-fingerprint">{{ report.audit_meta.model }} · #{{ report.audit_meta.prompt_hash }}</span>
            </div>
          </article>
        </template>

        <div v-else-if="prepared && !findings.length" class="lr-empty-center">
          <div class="lr-empty-check">✓</div>
          <h3>本版逐条复核完毕，暂无风险修改建议</h3>
          <p>可在右侧直接通览签署全文，确认无误后通过原稿并提交审批。</p>
        </div>
        <div v-else-if="reviewable && !job" class="lr-empty-center">
          <p>正在读取送审版的智能审查任务…</p>
        </div>

        <!-- Bottom Decision Submit Footer -->
        <footer v-if="reviewable && prepared && !manual" class="lr-decision-footer">
          <div class="lr-decision-stat">
            <strong>本轮结论</strong>
            <span>退回经办 {{ selected.length }} 条 · 已审 {{ findings.length - pending }}/{{ findings.length }}</span>
            <em v-if="sensitivePending">另有 {{ sensitivePending }} 条高敏项须逐条核对</em>
          </div>
          <div class="lr-decision-btns">
            <button
              v-if="bulkEligible.length > 1"
              type="button"
              class="lr-bulk-btn"
              :disabled="!!editing"
              @click="bulkEligible.forEach(r => { decisions[r.clause.id] = 'accept' })"
            >
              采纳其余 {{ bulkEligible.length }} 条常规建议
            </button>
            <button
              type="button"
              class="lr-amber-cta"
              :disabled="busy || !!pending || !!editing || (!selected.length && supplement)"
              @click="confirm"
            >
              {{ pending || selected.length || supplement ? '确认并整版退回经办人' : '通过原稿并送审批' }}
            </button>
          </div>
        </footer>
        <div v-else-if="contract.return_batches?.some(b => b.version === number)" class="lr-status-bar" role="status">
          本版已完成退回，经办人正在修订对照。
        </div>
      </section>

      <!-- Column 3: Signature Label Workspace Dark Obsidian Live A4 Original Viewer -->
      <aside class="lr-col-doc" aria-label="合同原文实时对照">
        <header class="lr-doc-head">
          <div class="lr-doc-title">
            <strong>原文对照 · 实时定位</strong>
          </div>
          <div class="lr-doc-tools">
            <div v-if="version.attachments.length" class="lr-doc-switch">
              <button type="button" :class="{ on: docTab === 'clauses' }" @click="docTab = 'clauses'">正文</button>
              <button type="button" :class="{ on: docTab === 'attachments' }" @click="docTab = 'attachments'">附件 {{ version.attachments.length }}</button>
            </div>
            <span class="lr-doc-count">{{ docTab === 'clauses' ? version.clauses.length : version.attachments.length }} 条</span>
          </div>
        </header>

        <div ref="a4PaperRef" class="lr-a4-paper paper">
          <div class="lr-a4-header">
            <h4>{{ contract.title }}</h4>
            <p>
              {{ contract.party || (locale === 'en' ? 'Counterparty TBD' : '相对方待确认') }} · V{{ number }}
              {{ locale === 'en' ? (['signed', 'archived'].includes(contract.status) ? 'Executed Final' : contract.status === 'approved' ? 'Approved Draft' : contract.status === 'approval' ? 'Submitted for Approval' : 'Submitted Draft') : (['signed', 'archived'].includes(contract.status) ? '正式签署文本' : contract.status === 'approved' ? '审批通过文本' : contract.status === 'approval' ? '已送批文本' : '送审文本') }}
            </p>
          </div>

          <template v-if="docTab === 'clauses'">
            <article
              v-for="c in version.clauses"
              :key="c.id"
              :data-clause-id="c.id"
              class="lr-a4-clause"
              :class="{
                spotlit: highlightedClauseId === c.id,
                hasFinding: reviewable && findings.some(f => f.clause.id === c.id),
                hasRule: reviewable && ruleAlerts.some(r => r.clause === c.id),
              }"
              @click="clickA4Clause(c.id)"
            >
              <div class="lr-a4-clause-head">
                <strong>{{ c.id === '0' ? c.heading : '第 ' + c.id + ' 条  ' + c.heading }}</strong>
                <span v-if="highlightedClauseId === c.id" class="lr-spot-tag">{{ reviewable ? '当前审查' : '当前定位' }}</span>
                <span v-else-if="reviewable && ruleAlerts.some(r => r.clause === c.id && r.level === 'high')" class="lr-spot-dot" title="命中高危规则"></span>
              </div>
              <p>{{ c.text }}</p>
            </article>
          </template>
          <template v-else>
            <article v-for="a in version.attachments" :key="a.id" class="lr-a4-clause">
              <div class="lr-a4-clause-head">
                <strong>附件 {{ a.id }} · {{ a.heading }}</strong>
              </div>
              <p>{{ a.text }}</p>
            </article>
          </template>
        </div>
      </aside>
    </div>

    <!-- Bottom Collapsible Utility Card: External Compare & History -->
    <details class="lr-card lr-utility-card">
      <summary>
        <span>外部版本比对（防暗改）与历史处理记录</span>
        <small>{{ contract.versions.length > 1 ? '共 ' + contract.versions.length + ' 个版本' : '可上传相对方回传件比对' }}</small>
      </summary>
      <div class="lr-utility-body">
        <div class="lr-util-tabs" role="tablist">
          <button type="button" :class="{ on: materialTab === 'compare' }" @click="materialTab = 'compare'">相对方回传比对（防暗改）</button>
          <button type="button" :class="{ on: materialTab === 'records' }" @click="materialTab = 'records'">历史版本差异与法务记录</button>
        </div>
        <div v-if="materialTab === 'compare'">
          <ExternalCompare :contract="contract" :version-number="number" :can-import="false" :busy="busy" />
        </div>
        <div v-else class="lr-records-pane">
          <template v-if="contract.versions.length > 1">
            <label v-if="contract.versions.some(v => v.number < number)" class="lr-inline-select">
              对照历史版本
              <select v-model.number="previous">
                <option v-for="v in contract.versions.filter(v => v.number < number)" :key="v.number" :value="v.number">V{{ v.number }}</option>
              </select>
            </label>
            <p v-if="base" class="lr-records-sub">V{{ base.number }} → V{{ number }} · 共 {{ changes.length }} 处条款或附件变更</p>
            <article v-for="c in changes" :key="c.key" class="lr-change-item">
              <strong>{{ c.change }} · {{ c.label }}</strong>
              <div class="lr-f-compare">
                <div>
                  <small>V{{ previous }} 原文</small>
                  <p v-if="c.old">{{ c.diff.head }}<del>{{ c.diff.old }}</del>{{ c.diff.tail }}</p>
                  <p v-else>该版未包含此项</p>
                </div>
                <div>
                  <small>V{{ number }} 正文</small>
                  <p v-if="c.new">{{ c.diff.head }}<ins>{{ c.diff.next }}</ins>{{ c.diff.tail }}</p>
                  <p v-else>该版已移除此项</p>
                </div>
              </div>
            </article>
          </template>
          <template v-if="history.length || conclusions.length || runs.length || assessments.length">
            <article
              v-for="r in runs.filter(r => r.status === 'waiting' && current && contract.status === 'returned')"
              :key="r.id"
              class="lr-change-item"
            >
              <strong>第 {{ r.clause }} 条 · 确认修订依据</strong>
              <template v-if="r.job">
                <div v-for="e in r.evidence" :key="e.kind + e.id" class="lr-resolve-opt">
                  <b>{{ e.kind === 'attachment' ? '附件' : '条款' }} {{ e.id }} · {{ e.title }}</b>
                  <p>{{ e.text }}</p>
                  <button type="button" class="lr-outline-btn" :disabled="busy" @click="resolve(r, e.kind, e.id)">以此为据重新拟稿</button>
                </div>
              </template>
              <template v-else>
                <textarea v-model="manualText" rows="3" placeholder="输入法务确认的建议正文" />
                <button type="button" class="lr-dark-btn" :disabled="busy || !manualText.trim()" @click="$emit('action', 'resolve', { id: r.id, proposal: manualText })">确认修订口径</button>
              </template>
            </article>
            <p v-for="r in assessments" :key="r.id" class="lr-log-line">第 {{ r.clause }} 条 · {{ r.proposal || r.error }}</p>
            <p v-for="r in history" :key="r.id" class="lr-log-line">
              <b>退回意见 · {{ r.target_kind === 'attachment' ? '附件 ' + r.clause : r.clause ? '第 ' + r.clause + ' 条' : '整份合同' }}</b>
              {{ r.text }}
            </p>
            <p v-for="r in conclusions" :key="r.at" class="lr-log-line">
              <b>{{ r.decision === 'return' ? '人工退回修订' : '复核通过' }}</b>
              {{ r.text || '已确认通过' }}
            </p>
          </template>
          <p v-else-if="contract.versions.length <= 1" class="lr-records-sub">V{{ number }} 为首个送审版本，暂无历史对比或处理记录。</p>
        </div>
      </div>
    </details>
  </div>
</template>

<style scoped>
/* ==========================================================================
   Lifted Warm-Graphite Dark Studio (Unified with 审查待办 · Zero White Slabs)
   ========================================================================== */
.lr-page {
  position: relative;
  display: grid;
  gap: 16px;
  color: #f4f5f7;
  font-family: "Inter", "PingFang SC", "Microsoft YaHei UI", -apple-system, sans-serif;
}
.lr-page > *:not(.lr-studio-bg) {
  position: relative;
  z-index: 1;
}

.lr-studio-bg {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  overflow: hidden;
  background: linear-gradient(160deg, #25272f 0%, #1d1f26 52%, #17191f 100%);
}
.lr-bg-glow {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(ellipse 72% 48% at 50% 0%, rgba(255, 224, 168, 0.13) 0%, rgba(160, 168, 190, 0.07) 46%, transparent 74%),
    radial-gradient(ellipse 56% 42% at 12% 18%, rgba(245, 178, 68, 0.12) 0%, transparent 66%),
    radial-gradient(ellipse 58% 42% at 88% 82%, rgba(245, 166, 35, 0.10) 0%, transparent 68%);
}
.lr-bg-dots {
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgba(255, 255, 255, 0.065) 1px, transparent 1px);
  background-size: 28px 28px;
  mask-image: radial-gradient(ellipse 92% 86% at 50% 45%, rgba(0, 0, 0, 0.55) 0%, transparent 88%);
  -webkit-mask-image: radial-gradient(ellipse 92% 86% at 50% 45%, rgba(0, 0, 0, 0.55) 0%, transparent 88%);
}

/* Shared Silk-Graphite Card Surface */
.lr-hero-card,
.lr-card,
.lr-drawer,
.lr-col-doc {
  border-radius: 20px;
  background: linear-gradient(166deg, rgba(44, 47, 56, 0.86) 0%, rgba(30, 32, 39, 0.92) 100%);
  backdrop-filter: blur(20px) saturate(125%);
  -webkit-backdrop-filter: blur(20px) saturate(125%);
  border: 1px solid rgba(255, 255, 255, 0.11);
  box-shadow:
    0 22px 48px -20px rgba(0, 0, 0, 0.48),
    inset 0 1px 0 rgba(255, 255, 255, 0.11);
}

/* ==========================================================================
   Top Breadcrumb Row
   ========================================================================== */
.lr-crumb-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.lr-back-inline {
  padding: 4px 11px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  background: rgba(255, 255, 255, 0.06) !important;
  color: rgba(244, 245, 247, 0.78) !important;
  font-size: 12px;
  font-weight: 600;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
}
.lr-back-inline:hover {
  background: rgba(255, 255, 255, 0.14) !important;
  border-color: rgba(255, 255, 255, 0.28) !important;
  color: #ffffff !important;
}
.lr-back,
.lr-ghost-pill {
  padding: 6px 14px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  background: rgba(255, 255, 255, 0.06) !important;
  color: rgba(244, 245, 247, 0.84) !important;
  font-size: 12.5px;
  font-weight: 600;
  transition: background 0.16s, border-color 0.16s, color 0.16s;
}
.lr-back:hover,
.lr-ghost-pill:hover {
  background: rgba(255, 255, 255, 0.12) !important;
  border-color: rgba(255, 255, 255, 0.26) !important;
  color: #ffffff !important;
}
.lr-ghost-pill.on {
  background: rgba(245, 166, 35, 0.20) !important;
  border-color: rgba(248, 196, 86, 0.48) !important;
  color: #ffe2a4 !important;
}
.lr-crumb-tools {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.lr-ver-picker {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 3px 6px 3px 13px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.14);
  font-size: 12px;
  color: rgba(255, 255, 255, 0.56);
}
.lr-ver-picker select {
  border: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  padding: 4px 20px 4px 4px !important;
  font-size: 12.5px;
  font-weight: 650;
  color: #ffffff !important;
  cursor: pointer;
}
.lr-ver-picker select option {
  background: #23252d;
  color: #ffffff;
}

/* ==========================================================================
   Top Risk Overview Banner (Two-Tier BoardUI Command Header)
   ========================================================================== */
.lr-hero-card {
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  padding: 0;
  background:
    radial-gradient(ellipse 38% 95% at 6% 24%, rgba(246, 207, 130, 0.08) 0%, transparent 72%),
    linear-gradient(166deg, rgba(34, 36, 44, 0.92) 0%, rgba(20, 22, 28, 0.96) 100%);
}
.lr-hero-card::before {
  content: "";
  position: absolute;
  top: 0;
  left: 12%;
  right: 12%;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(248, 196, 86, 0.38), transparent);
}
.lr-hero-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  flex-wrap: wrap;
  padding: 16px 22px;
}
.lr-hero-left {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
  flex: 1 1 360px;
}
.lr-hero-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px 24px;
  flex-wrap: wrap;
  padding: 11px 22px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(12, 13, 18, 0.42);
}
.lr-hero-mid {
  display: flex;
  align-items: center;
  gap: 22px;
  flex-wrap: wrap;
}
.lr-score-unit {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding-right: 22px;
  border-right: 1px solid rgba(255, 255, 255, 0.08);
}
.lr-score-meta {
  display: grid;
  gap: 2px;
}
.lr-score-meta span {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.46);
}
.lr-score-meta b {
  font-size: 12.5px;
  font-weight: 650;
  color: #f5c973;
}
.lr-score-meta b.safe {
  color: #6ee7b7;
}
.lr-mini-gauge {
  position: relative;
  width: 38px;
  height: 38px;
  display: grid;
  place-items: center;
  flex: none;
}
.lr-mini-gauge svg {
  width: 38px;
  height: 38px;
}
.lr-mg-track {
  fill: none;
  stroke: rgba(255, 255, 255, 0.11);
  stroke-width: 4;
}
.lr-mg-fill {
  fill: none;
  stroke-width: 4;
  stroke-linecap: round;
}
.lr-mini-gauge strong {
  position: absolute;
  font-size: 12px;
  font-weight: 800;
  color: #ffffff;
  font-variant-numeric: tabular-nums;
}
.lr-hero-kpis {
  display: flex;
  align-items: center;
  gap: 0;
}
.lr-hero-kpis > div {
  display: inline-flex;
  align-items: baseline;
  gap: 7px;
}
.lr-hero-kpis > div + div {
  margin-left: 18px;
  padding-left: 18px;
  border-left: 1px solid rgba(255, 255, 255, 0.08);
}
.lr-hero-kpis span {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.48);
}
.lr-hero-kpis b {
  font-size: 13.5px;
  font-weight: 700;
  color: #f4f5f8;
  font-variant-numeric: tabular-nums;
}
.lr-hero-actions {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
  flex: none;
}
.lr-back-circle {
  width: 38px;
  height: 38px;
  padding: 0 !important;
  border-radius: 50% !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  background: rgba(255, 255, 255, 0.06) !important;
  color: rgba(244, 245, 247, 0.84) !important;
  display: grid;
  place-items: center;
  flex: none;
  transition: background 0.16s, border-color 0.16s, color 0.16s, transform 0.16s;
}
.lr-back-circle svg {
  width: 16px;
  height: 16px;
}
.lr-back-circle:hover {
  background: rgba(245, 166, 35, 0.18) !important;
  border-color: rgba(248, 196, 86, 0.46) !important;
  color: #ffe2a4 !important;
  transform: translateX(-2px);
}
.lr-gauge-outer {
  fill: none;
  stroke: rgba(255, 255, 255, 0.14);
  stroke-width: 1;
}
.lr-state-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 10px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.86);
  font-size: 11.5px;
  font-weight: 650;
}
.lr-state-tag i {
  width: 5.5px;
  height: 5.5px;
  border-radius: 50%;
  background: #f59e0b;
}
.lr-state-tag.archived {
  background: rgba(16, 185, 129, 0.15);
  border-color: rgba(52, 211, 153, 0.30);
  color: #6ee7b7;
}
.lr-state-tag.archived i {
  background: #34d399;
}

.lr-gauge {
  position: relative;
  width: 82px;
  height: 82px;
  display: grid;
  place-items: center;
  flex: none;
}
.lr-gauge svg {
  width: 82px;
  height: 82px;
  overflow: visible;
}
.lr-gauge-track {
  fill: none;
  stroke: rgba(255, 255, 255, 0.11);
  stroke-width: 7.5;
  stroke-linecap: round;
}
.lr-gauge-fill {
  fill: none;
  stroke-width: 7.5;
  stroke-linecap: round;
  transition: stroke-dashoffset 0.7s cubic-bezier(0.22, 1, 0.36, 1);
}
.lr-gauge-num {
  position: absolute;
  inset: 0;
  display: grid;
  place-content: center;
  text-align: center;
  margin-top: 2px;
}
.lr-gauge-num strong {
  font-size: 24px;
  font-weight: 800;
  line-height: 1;
  color: #ffffff;
  font-variant-numeric: tabular-nums;
}
.lr-gauge-num small {
  margin-top: 3px;
  font-size: 10px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.54);
}

.lr-hero-main {
  display: grid;
  gap: 7px;
  min-width: 0;
}
.lr-title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.lr-title-row h1 {
  margin: 0;
  font-size: 21px;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: #ffffff;
}
.lr-state-tag {
  padding: 3px 10px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.09);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.86);
  font-size: 11.5px;
  font-weight: 650;
}
.lr-skill-tag {
  padding: 3px 10px;
  border-radius: 999px;
  background: rgba(245, 166, 35, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.34);
  color: #fcd388;
  font-size: 11.5px;
  font-weight: 700;
}
.lr-sub-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.62);
}
.lr-sub-meta i {
  font-style: normal;
  opacity: 0.36;
}
.lr-sub-meta code {
  font-family: ui-monospace, Consolas, monospace;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.42);
}

.lr-pills {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 2px;
}
.lr-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 11px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 650;
  border: 1px solid transparent;
  transition: background 0.15s, border-color 0.15s;
}
button.lr-pill {
  cursor: pointer;
}
.lr-pill.rose {
  background: rgba(244, 63, 94, 0.16);
  border-color: rgba(251, 113, 133, 0.32);
  color: #fda4af;
}
.lr-pill.rose:hover,
.lr-pill.rose.active {
  background: rgba(244, 63, 94, 0.28);
  border-color: rgba(251, 113, 133, 0.56);
}
.lr-pill.amber {
  background: rgba(245, 166, 35, 0.15);
  border-color: rgba(248, 196, 86, 0.30);
  color: #fcd388;
}
.lr-pill.amber:hover,
.lr-pill.amber.active {
  background: rgba(245, 166, 35, 0.26);
  border-color: rgba(248, 196, 86, 0.54);
}
.lr-pill.emerald {
  background: rgba(16, 185, 129, 0.16);
  border-color: rgba(52, 211, 153, 0.30);
  color: #6ee7b7;
}
.lr-pill.slate,
.lr-pill.neutral {
  background: rgba(255, 255, 255, 0.08);
  border-color: rgba(255, 255, 255, 0.14);
  color: rgba(244, 245, 247, 0.84);
}
.lr-pill.slate:hover,
.lr-pill.slate.active {
  background: rgba(255, 255, 255, 0.16);
  border-color: rgba(255, 255, 255, 0.30);
}
.lr-pill.ok {
  background: rgba(16, 185, 129, 0.16);
  border-color: rgba(52, 211, 153, 0.30);
  color: #6ee7b7;
}
.lr-pill.warn {
  background: rgba(245, 166, 35, 0.15);
  border-color: rgba(248, 196, 86, 0.30);
  color: #fcd388;
}
.lr-pill.danger {
  background: rgba(244, 63, 94, 0.16);
  border-color: rgba(251, 113, 133, 0.32);
  color: #fda4af;
}
.lr-pill.muted {
  background: rgba(255, 255, 255, 0.08);
  border-color: rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.62);
}

.lr-hero-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.lr-outline-btn {
  display: inline-flex !important;
  align-items: center;
  gap: 6px;
  padding: 8px 16px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.16) !important;
  background: rgba(255, 255, 255, 0.06) !important;
  color: rgba(244, 245, 247, 0.90) !important;
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
  transition: background 0.16s, border-color 0.16s, color 0.16s;
}
.lr-outline-btn svg {
  width: 14px;
  height: 14px;
}
.lr-outline-btn:hover {
  background: rgba(255, 255, 255, 0.13) !important;
  border-color: rgba(255, 255, 255, 0.30) !important;
  color: #ffffff !important;
}
.lr-outline-btn.subtle {
  color: rgba(255, 255, 255, 0.72) !important;
}

/* Alert Banner & Expandable Drawers */
.lr-alert-banner {
  padding: 14px 18px;
  border-radius: 16px;
  background: rgba(244, 63, 94, 0.12);
  border: 1px solid rgba(251, 113, 133, 0.32);
  display: grid;
  gap: 8px;
}
.lr-alert-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.lr-alert-head strong {
  color: #fda4af;
  font-size: 13.5px;
}
.lr-alert-head a {
  color: #fcd388;
  font-size: 12.5px;
  font-weight: 650;
  text-decoration: none;
}
.lr-alert-banner ul {
  margin: 0;
  padding-left: 18px;
  display: grid;
  gap: 5px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.82);
}

.lr-drawer {
  padding: 18px 22px;
}
.lr-drawer-body {
  display: grid;
  gap: 12px;
}
.lr-drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.lr-drawer-head strong {
  font-size: 14px;
  color: #ffffff;
}
.lr-close {
  padding: 4px 11px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.16) !important;
  background: rgba(255, 255, 255, 0.06) !important;
  color: rgba(255, 255, 255, 0.76) !important;
  font-size: 12px;
}
.lr-close:hover {
  background: rgba(255, 255, 255, 0.14) !important;
  color: #ffffff !important;
}
.lr-context-text {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.7;
  color: rgba(255, 255, 255, 0.84);
  white-space: pre-wrap;
}
.lr-rule-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 8px;
}
.lr-rule-list li {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 9px 12px;
  border-radius: 12px;
  background: rgba(0, 0, 0, 0.24);
  border: 1px solid rgba(255, 255, 255, 0.08);
  font-size: 13px;
  color: rgba(255, 255, 255, 0.84);
}
.lr-rule-list b {
  color: #fcd388;
}
.lr-rule-desc {
  flex: 1;
  min-width: 200px;
}
.lr-jump-btn {
  padding: 4px 10px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(248, 196, 86, 0.34) !important;
  background: rgba(245, 166, 35, 0.12) !important;
  color: #fcd388 !important;
  font-size: 11.5px;
  font-weight: 650;
}

/* ==========================================================================
   Main 3-Column Workspace
   ========================================================================== */
.lr-workspace {
  display: grid;
  grid-template-columns: 224px minmax(0, 1.24fr) minmax(300px, 0.86fr);
  gap: 16px;
  align-items: start;
}
.lr-workspace.archive {
  grid-template-columns: 264px minmax(0, 1fr);
}
.lr-workspace.archive .lr-col-doc {
  position: static;
  max-height: none;
}
.lr-workspace.archive .lr-a4-paper {
  padding: 28px 36px 36px;
}
.lr-archive-meta {
  margin-top: 4px;
  padding-top: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 8px;
}
.lr-archive-meta > div {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.56);
}
.lr-archive-meta b {
  color: #ffffff;
  font-weight: 650;
}
.lr-archive-note {
  margin: 2px 0 0;
  padding: 9px 10px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.04);
  font-size: 11.5px;
  line-height: 1.55;
  color: rgba(255, 255, 255, 0.72);
}

/* Column 1: Clause Index (Zero Horizontal Scrollbar) */
.lr-col-index {
  position: sticky;
  top: 86px;
  padding: 16px 12px;
  display: grid;
  gap: 12px;
  max-height: calc(100dvh - 108px);
  overflow: hidden;
}
.lr-col-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 6px;
}
.lr-col-head h2 {
  margin: 0;
  font-size: 13.5px;
  font-weight: 750;
  color: #ffffff;
}
.lr-progress-pill {
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(248, 196, 86, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.32);
  color: #ffe2a4;
  font-size: 11.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.lr-clause-list {
  display: grid;
  gap: 5px;
  overflow-y: auto;
  overflow-x: hidden;
  padding-right: 2px;
}
.lr-clause-item {
  width: 100%;
  min-width: 0;
  padding: 10px 10px !important;
  border-radius: 12px !important;
  border: 1px solid transparent !important;
  background: transparent !important;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  text-align: left;
  color: rgba(255, 255, 255, 0.78) !important;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
}
.lr-clause-item:hover:not(.active) {
  background: rgba(255, 255, 255, 0.06) !important;
  color: #ffffff !important;
}
.lr-clause-item.active {
  background: linear-gradient(135deg, rgba(245, 166, 35, 0.16) 0%, rgba(255, 255, 255, 0.06) 100%) !important;
  border-color: rgba(248, 196, 86, 0.56) !important;
  color: #ffffff !important;
}
.lr-clause-label {
  flex: 1;
  min-width: 0;
  font-size: 12.5px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.lr-mini-tag {
  flex: none;
  padding: 2px 6px;
  border-radius: 6px;
  font-size: 10.5px;
  font-weight: 700;
  white-space: nowrap;
}
.lr-mini-tag.ok {
  background: rgba(16, 185, 129, 0.18);
  color: #6ee7b7;
}
.lr-mini-tag.danger {
  background: rgba(244, 63, 94, 0.18);
  color: #fda4af;
}
.lr-mini-tag.warn {
  background: rgba(245, 166, 35, 0.18);
  color: #fcd388;
}
.lr-mini-tag.muted {
  background: rgba(255, 255, 255, 0.09);
  color: rgba(255, 255, 255, 0.62);
}

/* Column 2: Center Diff & Decision Card */
.lr-col-diff {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-width: 0;
}
.lr-diff-body,
.lr-manual-desk {
  padding: 22px 24px 18px;
  display: grid;
  gap: 14px;
}
.lr-diff-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.lr-diff-head h3 {
  margin: 0;
  font-size: 17px;
  font-weight: 800;
  color: #ffffff;
}
.lr-diff-badges {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}

/* Deterministic Rule Alert Strip */
.lr-rule-callout {
  padding: 11px 14px;
  border-radius: 12px;
  background: rgba(244, 63, 94, 0.12);
  border: 1px solid rgba(251, 113, 133, 0.28);
  display: grid;
  gap: 6px;
}
.lr-rule-callout-item {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  font-size: 12.5px;
  line-height: 1.55;
  color: #fecdd3;
}
.lr-bang {
  flex: none;
  width: 17px;
  height: 17px;
  border-radius: 50%;
  background: rgba(251, 113, 133, 0.26);
  color: #fda4af;
  font-size: 11px;
  font-weight: 800;
  display: grid;
  place-items: center;
  margin-top: 2px;
}

.lr-issue-summary {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.68;
  color: rgba(244, 245, 247, 0.84);
}
.lr-issue-summary b {
  color: #fcd388;
  font-weight: 700;
}

/* Side-by-Side Diff Reading Wells */
.lr-diff-pair {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.lr-box {
  padding: 14px 16px;
  border-radius: 14px;
  background: rgba(16, 18, 24, 0.56);
  border: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  align-content: start;
  gap: 8px;
}
.lr-box-new {
  background: rgba(16, 26, 24, 0.54);
  border-color: rgba(52, 211, 153, 0.22);
}
.lr-box-cap {
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.03em;
  color: rgba(255, 255, 255, 0.52);
}
.lr-box-new .lr-box-cap {
  color: #6ee7b7;
}
.lr-box p {
  margin: 0;
  font-size: 13px;
  line-height: 1.75;
  color: rgba(244, 245, 247, 0.88);
  white-space: pre-wrap;
  word-break: break-word;
}
.lr-box del {
  background: rgba(244, 63, 94, 0.24);
  color: #fda4af;
  text-decoration: line-through;
  padding: 1px 3px;
  border-radius: 4px;
}
.lr-box ins {
  background: rgba(16, 185, 129, 0.22);
  color: #86efac;
  text-decoration: none;
  padding: 1px 3px;
  border-radius: 4px;
}
.lr-box textarea,
.lr-field textarea,
.lr-field select,
.lr-pop-body textarea {
  width: 100%;
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(12, 14, 19, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.16);
  color: #ffffff;
  font-size: 13px;
  line-height: 1.65;
  font-family: inherit;
}

/* Primary Decision Controls (Clean, Uncluttered) */
.lr-action-wrap {
  display: grid;
  gap: 12px;
  padding-top: 4px;
}
.lr-action-row {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}
.lr-dark-btn {
  padding: 9px 20px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 232, 180, 0.42) !important;
  background: linear-gradient(135deg, #f9bc50 0%, #ea9012 100%) !important;
  color: #14120c !important;
  font-size: 13px;
  font-weight: 750;
  box-shadow: 0 8px 20px -8px rgba(245, 154, 8, 0.50);
  transition: transform 0.15s, filter 0.15s;
}
.lr-dark-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  filter: brightness(1.06);
}
.lr-dark-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.lr-step-nav {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.60);
  font-variant-numeric: tabular-nums;
}
.lr-icon-btn {
  width: 28px;
  height: 28px;
  padding: 0 !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  background: rgba(255, 255, 255, 0.05) !important;
  color: rgba(255, 255, 255, 0.84) !important;
  font-size: 15px;
  display: grid;
  place-items: center;
}
.lr-icon-btn:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.14) !important;
}
.lr-icon-btn:disabled {
  opacity: 0.35;
}

/* Whisper-Quiet Secondary Utility Strip */
.lr-secondary-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding-top: 10px;
  border-top: 1px dashed rgba(255, 255, 255, 0.10);
}
.lr-secondary-left {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}
.lr-mini-pop {
  position: relative;
}
.lr-mini-pop > summary {
  list-style: none;
  cursor: pointer;
  font-size: 12px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.64);
  transition: color 0.15s;
}
.lr-mini-pop > summary::-webkit-details-marker {
  display: none;
}
.lr-mini-pop > summary:hover,
.lr-mini-pop[open] > summary {
  color: #fcd388;
}
.lr-pop-body {
  margin-top: 8px;
  padding: 10px 12px;
  border-radius: 12px;
  background: #1c1e25;
  border: 1px solid rgba(255, 255, 255, 0.14);
  display: grid;
  gap: 8px;
  min-width: 220px;
  box-shadow: 0 14px 32px rgba(0, 0, 0, 0.45);
}
.lr-pop-body button {
  padding: 7px 10px !important;
  border-radius: 8px !important;
  border: 1px solid rgba(255, 255, 255, 0.10) !important;
  background: rgba(255, 255, 255, 0.05) !important;
  color: #f4f5f7 !important;
  text-align: left;
  font-size: 12px;
  font-weight: 600;
}
.lr-pop-body button:hover {
  background: rgba(245, 166, 35, 0.16) !important;
  border-color: rgba(248, 196, 86, 0.36) !important;
  color: #ffe2a4 !important;
}
.lr-sources-pop {
  max-width: 420px;
  max-height: 220px;
  overflow-y: auto;
}
.lr-sources-pop blockquote {
  margin: 0;
  padding: 8px 10px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  border-left: 2px solid #f59a08;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.80);
}
.lr-sources-pop strong {
  display: block;
  color: #fcd388;
  margin-bottom: 3px;
}
.lr-sources-pop p {
  margin: 0;
  line-height: 1.55;
}
.lr-fingerprint {
  font-family: ui-monospace, Consolas, monospace;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.36);
}

/* Bottom Decision Submit Bar */
.lr-decision-footer {
  margin-top: auto;
  padding: 14px 24px;
  border-top: 1px solid rgba(255, 255, 255, 0.09);
  background: rgba(16, 18, 24, 0.46);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
}
.lr-decision-stat {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.70);
}
.lr-decision-stat strong {
  color: #ffffff;
}
.lr-decision-stat em {
  font-style: normal;
  color: #fcd388;
  font-weight: 600;
}
.lr-decision-btns {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.lr-bulk-btn {
  padding: 8px 14px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(248, 196, 86, 0.34) !important;
  background: rgba(245, 166, 35, 0.12) !important;
  color: #fcd388 !important;
  font-size: 12.5px;
  font-weight: 650;
}
.lr-amber-cta {
  padding: 9px 20px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 232, 180, 0.42) !important;
  background: linear-gradient(135deg, #f9bc50 0%, #ea9012 100%) !important;
  color: #14120c !important;
  font-size: 13px;
  font-weight: 750;
  box-shadow: 0 8px 22px -8px rgba(245, 154, 8, 0.52);
}
.lr-amber-cta:disabled {
  opacity: 0.42;
  cursor: not-allowed;
  box-shadow: none;
}

.lr-status-bar,
.lr-empty-center {
  padding: 32px 24px;
  text-align: center;
  color: rgba(255, 255, 255, 0.72);
  font-size: 13.5px;
}
.lr-empty-check {
  width: 44px;
  height: 44px;
  margin: 0 auto 10px;
  border-radius: 50%;
  background: rgba(16, 185, 129, 0.16);
  color: #6ee7b7;
  display: grid;
  place-items: center;
  font-size: 20px;
  font-weight: 800;
}

/* ==========================================================================
   Column 3: Dark Editorial A4 Reader (With 1-Click 纸面视图 Toggle)
   ========================================================================== */
.lr-col-doc {
  position: sticky;
  top: 86px;
  display: flex;
  flex-direction: column;
  max-height: calc(100dvh - 108px);
  overflow: hidden;
}
.lr-doc-head {
  padding: 14px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.09);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.lr-doc-title strong {
  font-size: 13px;
  font-weight: 750;
  color: #ffffff;
}
.lr-doc-tools {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.lr-doc-switch {
  display: inline-flex;
  padding: 2px;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.30);
}
.lr-doc-switch button {
  padding: 3px 9px !important;
  border-radius: 999px !important;
  border: 0 !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.62) !important;
  font-size: 11px;
  font-weight: 600;
}
.lr-doc-switch button.on {
  background: rgba(255, 255, 255, 0.14) !important;
  color: #ffffff !important;
}
.lr-mode-toggle {
  padding: 3px 9px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.16) !important;
  background: rgba(255, 255, 255, 0.06) !important;
  color: rgba(255, 255, 255, 0.78) !important;
  font-size: 11px;
  font-weight: 600;
}
.lr-mode-toggle:hover {
  background: rgba(255, 255, 255, 0.14) !important;
  color: #ffffff !important;
}
.lr-doc-count {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.48);
}

/* Default Sleek Dark Editorial Reader */
.lr-a4-paper {
  flex: 1;
  overflow-y: auto;
  padding: 18px 18px 24px;
  background: rgba(16, 18, 24, 0.50);
  display: grid;
  align-content: start;
  gap: 12px;
}
.lr-a4-header {
  text-align: center;
  padding-bottom: 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.09);
}
.lr-a4-header h4 {
  margin: 0;
  font-size: 15px;
  font-weight: 750;
  color: #ffffff;
}
.lr-a4-header p {
  margin: 4px 0 0;
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.50);
}
.lr-a4-clause {
  padding: 11px 12px;
  border-radius: 12px;
  border: 1px solid transparent;
  cursor: pointer;
  transition: background 0.16s, border-color 0.16s;
}
.lr-a4-clause:hover {
  background: rgba(255, 255, 255, 0.04);
}
.lr-a4-clause.spotlit {
  background: rgba(245, 166, 35, 0.12);
  border-color: rgba(248, 196, 86, 0.44);
}
.lr-a4-clause-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 5px;
}
.lr-a4-clause-head strong {
  font-size: 13px;
  font-weight: 700;
  color: #f4f5f7;
}
.lr-spot-tag {
  padding: 2px 7px;
  border-radius: 999px;
  background: rgba(245, 166, 35, 0.22);
  color: #ffe2a4;
  font-size: 10.5px;
  font-weight: 700;
}
.lr-spot-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #fb7185;
  flex: none;
}
.lr-a4-clause p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.72;
  color: rgba(244, 245, 247, 0.74);
  white-space: pre-wrap;
}

/* Optional Warm-Ivory Paper Mode */
.lr-a4-paper.paper {
  background: #f9f7f1;
  color: #1c1e24;
}
.lr-a4-paper.paper .lr-a4-header {
  border-bottom-color: #e6e2d8;
}
.lr-a4-paper.paper .lr-a4-header h4,
.lr-a4-paper.paper .lr-a4-clause-head strong {
  color: #141518;
}
.lr-a4-paper.paper .lr-a4-header p {
  color: #6b7280;
}
.lr-a4-paper.paper .lr-a4-clause p {
  color: #374151;
}
.lr-a4-paper.paper .lr-a4-clause.spotlit {
  background: #fef6e4;
  border-color: #e9c173;
}
.lr-a4-paper.paper .lr-spot-tag {
  background: #141518;
  color: #f8c456;
}

/* ==========================================================================
   Bottom Collapsible Utility Card
   ========================================================================== */
.lr-utility-card {
  padding: 0;
  overflow: hidden;
}
.lr-utility-card > summary {
  padding: 14px 22px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
  font-weight: 700;
  color: rgba(244, 245, 247, 0.88);
}
.lr-utility-card > summary small {
  font-weight: 500;
  color: rgba(255, 255, 255, 0.48);
}
.lr-utility-body {
  padding: 16px 22px 20px;
  display: grid;
  gap: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}
.lr-util-tabs {
  display: inline-flex;
  gap: 6px;
  padding: 3px;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.30);
  width: fit-content;
}
.lr-util-tabs button {
  padding: 6px 14px !important;
  border-radius: 999px !important;
  border: 0 !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.62) !important;
  font-size: 12px;
  font-weight: 600;
}
.lr-util-tabs button.on {
  background: rgba(245, 166, 35, 0.20) !important;
  color: #ffe2a4 !important;
}
.lr-records-pane {
  display: grid;
  gap: 12px;
}
.lr-records-sub,
.lr-muted-tip {
  margin: 0;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.56);
}
.lr-change-item,
.lr-resolve-opt {
  padding: 12px 14px;
  border-radius: 12px;
  background: rgba(0, 0, 0, 0.24);
  border: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 8px;
}
.lr-f-compare {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.lr-f-compare > div {
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.04);
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.82);
}
.lr-f-compare small {
  display: block;
  color: rgba(255, 255, 255, 0.48);
  margin-bottom: 4px;
}
.lr-log-line {
  margin: 0;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.78);
  line-height: 1.6;
}
.lr-interrupt {
  margin: 16px 24px 0;
  padding: 14px 16px;
  border-radius: 14px;
  background: rgba(244, 63, 94, 0.12);
  border: 1px solid rgba(251, 113, 133, 0.30);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.lr-interrupt strong {
  color: #fda4af;
}
.lr-interrupt p {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.76);
}
.lr-storage-warn {
  display: block;
  padding: 8px 24px 0;
  color: #fcd388;
  font-size: 12px;
}
.lr-field {
  display: grid;
  gap: 6px;
}
.lr-field span {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.66);
}
.lr-inline-followup {
  padding: 10px 12px;
  border-radius: 12px;
  background: rgba(245, 166, 35, 0.10);
  border: 1px solid rgba(248, 196, 86, 0.26);
  font-size: 12.5px;
}
.lr-inline-followup > summary {
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: #ffe2a4;
  font-weight: 650;
}
.lr-inline-followup-body {
  margin-top: 8px;
  display: grid;
  gap: 6px;
  color: rgba(255, 255, 255, 0.82);
}

@media (max-width: 1180px) {
  .lr-workspace {
    grid-template-columns: 210px minmax(0, 1fr);
  }
  .lr-col-doc {
    grid-column: 1 / -1;
    position: static;
    max-height: none;
  }
  .lr-a4-paper {
    max-height: 420px;
  }
}

@media (max-width: 820px) {
  .lr-hero-top,
  .lr-hero-strip {
    padding: 12px 16px;
  }
  .lr-score-unit {
    padding-right: 0;
    border-right: 0;
  }
  .lr-workspace {
    grid-template-columns: 1fr;
  }
  .lr-col-index {
    position: static;
  }
  .lr-diff-pair,
  .lr-f-compare {
    grid-template-columns: 1fr;
  }
}
</style>
