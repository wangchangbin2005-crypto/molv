<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import LiveJob from './LiveJob.vue'
import PolicySources from './PolicySources.vue'
import type { Contract, Evidence, Job } from './types'
import { serviceMessage } from './serviceMessage'

const props = defineProps<{ contract: Contract; jobs: Job[]; busy: boolean; initial: number; retryJob: (job: Job) => Promise<void> }>()
const emit = defineEmits<{ back: []; refresh: []; action: [action: string, value: Record<string, unknown>] }>()
const number = ref(props.initial)
const version = computed(() => props.contract.versions.find(v => v.number === number.value)!)
const job = computed(() => props.jobs.find(j => j.contract === props.contract.id && j.version === number.value && j.kind === 'approval'))
const brief = computed(() => job.value?.result)
const ruleAlerts = computed(() => version.value.rule_alerts || brief.value?.rule_alerts || [])
const highRuleAlerts = computed(() => ruleAlerts.value.filter(r => r.level === 'high'))
const apCtxDrawer = ref<'' | 'rules' | 'missing'>('')
const legal = computed(() => props.contract.review_conclusions?.filter(r => r.version === number.value) ?? [])
const latestLegal = computed(() => legal.value.at(-1))
const approvals = computed(() => props.contract.approvals.filter(r => r.version === number.value))
const approved = computed(() => approvals.value.some(a => a.decision !== 'return_approval'))
const signed = computed(() => props.contract.signature?.version === number.value ? props.contract.signature : null)
const pastReturns = computed(() => props.contract.return_batches?.filter(b => b.version < number.value) ?? [])
const businessRevision = computed(() => {
  const batch = pastReturns.value.find(b => b.owner_edit && b.id === version.value.return_job)
  if (!batch) return []
  const previous = props.contract.versions.find(v => v.number === batch.version)
  return props.contract.reviews.filter(r => batch.reviews.includes(r.id)).map(r => ({
    review: r, previous: previous?.clauses.find(c => c.id === r.clause),
    current: version.value.clauses.find(c => c.id === r.clause), from: batch.version
  }))
})
const canDecide = computed(() => props.contract.status === 'approval' && props.contract.submitted === number.value && props.contract.versions.at(-1)?.number === number.value)
const statusLabel = computed(() => canDecide.value ? '待审批' : signed.value ? '签署已登记' : approved.value ? '已获批' : approvals.value.length ? '已退回' : '版本材料')
const statusTone = computed(() => canDecide.value ? 'gold' : (signed.value || approved.value) ? 'emerald' : approvals.value.length ? 'crimson' : 'muted')
const materials = computed(() => [
  ...version.value.clauses.map(c => ({ ...c, kind: 'clause' })),
  ...version.value.attachments.map(c => ({ ...c, kind: 'attachment' }))
])
function materialLabel(kind: string, id: string) {
  if (kind === 'attachment') return '附件 ' + id
  return id === '0' ? '合同前文' : '第 ' + id + ' 条'
}
function splitSentences(text: string) {
  return text
    .split(/(?<=[。；！？\n])/)
    .map(s => s.trim())
    .filter(Boolean)
}
const factRows = computed(() => {
  const facts = version.value.business_facts ?? brief.value?.business_facts ?? []
  const pickClause = (headingRe: RegExp, contentRe: RegExp) =>
    materials.value.find(m => headingRe.test(m.heading) && contentRe.test(m.text)) ??
    materials.value.find(m => headingRe.test(m.heading)) ??
    materials.value.find(m => contentRe.test(m.text))

  // 1. 合同价款
  const priceExcerpt = facts.find(
    f => /价款|价格|合同金额|费用|报价|劳务费|报酬|付款|结算/.test(f.title) && /总价|总额|总劳务费|总费用|合同金额|合同价款|人民币|元/.test(f.text),
  )
  const priceMat = pickClause(/价款|价格|合同金额|费用|报价|劳务费|报酬|付款|结算/, /总价|总额|总劳务费|总费用|合同金额|合同价款|人民币[\d,，]+/)
  let priceText = priceExcerpt?.text.trim() || ''
  if (!priceText && priceMat) {
    const sents = splitSentences(priceMat.text)
    priceText = sents.find(s => /总价|总额|总劳务费|总费用|合同金额|合同价款|人民币[\d,，]+/.test(s)) || priceMat.text.trim()
  }
  const priceRef = priceExcerpt ?? (priceMat && { ...priceMat, title: priceMat.heading })

  // 2. 付款约定（尽量展示分期/付款节点，避免与合同价款完全重复）
  const payExcerpt = facts.find(f => /付款|支付|结算|劳务费|报酬|费用/.test(f.title) && /分.*期|工作日|首期|尾款|付款|支付|结算/.test(f.text))
  const payMat = pickClause(/付款|支付|结算|劳务费|报酬|费用/, /分.*期|工作日|首期|尾款|支付|付款|结算/)
  let payText = ''
  if (payMat) {
    const sents = splitSentences(payMat.text)
    const scheduleSents = sents.filter(s => /分.*期|工作日|首期|尾款|验收|初稿|终稿|支付|付款/.test(s) && s !== priceText)
    if (scheduleSents.length) {
      payText = scheduleSents.slice(0, 2).join(' ')
    }
  }
  if (!payText) payText = payExcerpt?.text.trim() || payMat?.text.trim() || ''
  const payRef = payMat ? { ...payMat, title: payMat.heading } : payExcerpt

  // 3. 合同期限
  const termExcerpt = facts.find(f => /^(合同|服务|合作|履行|履约|许可|项目|劳务)(有效期|期限|周期|期间)|^有效期|期限/.test(f.title))
  const termMat = pickClause(/^(合同|服务|合作|履行|履约|许可|项目|劳务)(有效期|期限|周期|期间)|^有效期|期限/, /期限|有效期|自.*至/)
  const termRef = termExcerpt ?? (termMat && { ...termMat, title: termMat.heading })
  const termText = termRef?.text.trim() || ''

  const clean = (t: string) => {
    const s = t.replace(/\s+/g, ' ').trim()
    if (!s || /^[\d.\s]+$/.test(s)) return '需核对送审材料'
    return s.length > 96 ? s.slice(0, 96) + '…' : s
  }

  return [
    { label: '合同价款', ref: priceRef, text: clean(priceText) },
    { label: '付款约定', ref: payRef, text: clean(payText) },
    { label: '合同期限', ref: termRef, text: clean(termText) },
  ]
})
const uniqueSummarySources = computed(() => {
  const seen = new Set<string>()
  return (brief.value?.summary_sources ?? []).filter(ref => {
    const key = `${ref.kind}:${ref.id}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
})
const showBriefSummary = computed(() => {
  const b = brief.value
  if (!b?.summary_kind || !b.summary?.trim()) return false
  if (b.summary_kind === 'model') return true
  const norm = b.summary.replace(/[：:\s。，,]/g, '')
  const alreadyInFacts = factRows.value.some(r => {
    const fn = r.text.replace(/[：:\s。，,…]/g, '')
    return fn.length > 8 && (fn.includes(norm) || norm.includes(fn))
  })
  return !alreadyInFacts
})
const views = ['审批要点', '原文与附件', '处理记录'] as const
const view = ref<typeof views[number]>('审批要点')
const chosen = ref('')
const quote = ref('')
const reader = ref<HTMLElement | null>(null)
function materialKey(kind: string, id: string) {
  return kind + ':' + id
}
function quoteIndex(kind: string, id: string, text: string) {
  if (!quote.value || chosen.value !== materialKey(kind, id)) return -1
  return text.indexOf(quote.value)
}
async function scrollToMaterial(key: string) {
  if (!key) return
  await nextTick()
  const host = reader.value
  if (!host) return
  const targetEl = host.querySelector(`[data-material-key="${CSS.escape(key)}"]`) as HTMLElement | null
  const markEl = targetEl?.querySelector('mark') as HTMLElement | null
  ;(markEl ?? targetEl)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}
function onPickMaterial() {
  quote.value = ''
  void scrollToMaterial(chosen.value)
}
const decision = ref<'approve' | 'return_approval'>('approve')
const target = ref('')
const acceptsExceptions = ref(false)
const approveNote = ref('')
const returnNote = ref('')
const returnField = ref<HTMLTextAreaElement | null>(null)
const retrying = ref(false)
const refTab = ref<'facts' | 'evidence'>('facts')
watch(number, () => {
  view.value = '审批要点'
  chosen.value = materials.value[0] ? materials.value[0].kind + ':' + materials.value[0].id : ''
  quote.value = ''
  target.value = ''
  decision.value = 'approve'
  acceptsExceptions.value = false
  approveNote.value = ''
  returnNote.value = ''
  apCtxDrawer.value = ''
}, { immediate: true })
async function read(reference?: Pick<Evidence, 'id' | 'kind' | 'text'>) {
  if (reference) {
    chosen.value = reference.kind + ':' + reference.id
    quote.value = reference.text
  }
  view.value = '原文与附件'
  await nextTick()
  reader.value?.focus({ preventScroll: true })
  if (chosen.value) {
    await scrollToMaterial(chosen.value)
  }
}
async function useRisk(issue: NonNullable<Job['result']>['issues'][number]) {
  if (!canDecide.value || issue.needs_check) return
  decision.value = 'return_approval'
  target.value = issue.source ? issue.source.kind + ':' + issue.source.id : issue.clause ? 'clause:' + issue.clause : ''
  returnNote.value = [issue.issue, issue.advice].filter(Boolean).join('\n')
  await nextTick()
  returnField.value?.focus()
}
async function retryBrief() {
  if (!job.value || retrying.value) return
  retrying.value = true
  try { await props.retryJob(job.value) } finally { retrying.value = false }
}
const incomplete = computed(() => decision.value === 'return_approval' && (!target.value || !returnNote.value.trim()) || decision.value === 'approve' && !!version.value.exceptions?.length && !acceptsExceptions.value)
function submit() {
  if (!canDecide.value || props.busy || incomplete.value) return
  const returning = decision.value === 'return_approval'
  emit('action', decision.value, {
    version: number.value, accept_exceptions: acceptsExceptions.value,
    target_kind: returning && target.value.startsWith('attachment:') ? 'attachment' : 'clause',
    clause: returning ? target.value.slice(target.value.indexOf(':') + 1) : '',
    text: (returning ? returnNote.value : approveNote.value).trim()
  })
}
function legalLabel(r: NonNullable<Contract['review_conclusions']>[number]) {
  return r.decision === 'return' ? '法务退回修订' : r.method === 'manual' ? '人工复核通过' : '法务复核通过'
}
function date(at: string) { return new Date(at).toLocaleString('zh-CN') }
</script>

<template>
  <Teleport to="body">
    <div class="apc-ambient-bg" aria-hidden="true">
      <div class="apc-orb apc-orb-a"></div>
      <div class="apc-orb apc-orb-b"></div>
      <div class="apc-grid-lines"></div>
    </div>
  </Teleport>

  <div v-if="version" :key="number" class="apc-stage">
    <!-- Unified Single-Row 1288px Command Bar -->
    <header class="apc-cmd-bar">
      <div class="apc-cmd-left">
        <button type="button" class="apc-back-btn" title="返回列表" aria-label="返回列表" @click="emit('back')">
          <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <path d="M10 3.5 5.5 8 10 12.5" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </button>
        <div class="apc-cmd-id">
          <div class="apc-title-row">
            <h1>{{ contract.title }}</h1>
            <span class="apc-status-pill" :class="statusTone"><i aria-hidden="true"></i>{{ statusLabel }}</span>
            <label class="apc-ver-select" aria-label="查阅版本">
              <select v-model.number="number">
                <option v-for="v in contract.versions" :key="v.number" :value="v.number">
                  V{{ v.number }}{{ contract.submitted === v.number ? ' · 送审版' : '' }}
                </option>
              </select>
            </label>
          </div>
          <p class="apc-meta-row">
            <span>{{ contract.party }}</span>
            <template v-if="contract.our_role"><em>·</em><span>我方：{{ contract.our_role }}</span></template>
            <em>·</em><code>{{ contract.id }}</code>
          </p>
        </div>
      </div>

      <nav aria-label="审批材料" class="apc-tabs">
        <button
          v-for="name in views"
          :key="name"
          type="button"
          :class="{ on: view === name }"
          :aria-current="view === name ? 'page' : undefined"
          @click="view = name"
        >
          {{ name }}
        </button>
      </nav>

      <div class="apc-cmd-right">
        <a v-if="contract.source_file" class="apc-ghost-link" :href="'/api/contracts/' + encodeURIComponent(contract.id) + '/source-file'">下载原件</a>
        <a class="apc-ghost-link gold" :href="'/api/contracts/' + encodeURIComponent(contract.id) + '/export-docx?version=' + number">导出 Word</a>
      </div>
    </header>

    <!-- Tab 1: 审批要点 -->
    <div v-if="view === '审批要点'" class="apc-columns" :class="{ readonly: !canDecide }">
      <div class="apc-main-col">
        <!-- 交易条件 Bento -->
        <section class="apc-glass-card">
          <div class="apc-card-head">
            <h2>交易条件</h2>
            <span class="apc-subtle-tag">送审核心商业条款</span>
          </div>
          <div class="apc-facts-grid">
            <div v-for="row in factRows" :key="row.label" class="apc-fact-tile">
              <div class="apc-fact-top">
                <span class="apc-fact-label">{{ row.label }}</span>
                <button v-if="row.ref" type="button" class="apc-cite-mini" @click="read(row.ref)">
                  {{ materialLabel(row.ref.kind, row.ref.id) }} ↗
                </button>
              </div>
              <p class="apc-fact-text">{{ row.text }}</p>
            </div>
          </div>
          <div v-if="contract.deal_context" class="apc-context-box">
            <span class="apc-context-label">谈判底线与背景</span>
            <p>{{ contract.deal_context }}</p>
          </div>
        </section>

        <!-- 审批关注事项 -->
        <section class="apc-glass-card apc-focus-card">
          <div class="apc-card-head">
            <h2>审批关注事项</h2>
          </div>

          <section v-if="contract.input_alerts?.length" class="apc-danger-box" role="alert">
            <div class="apc-danger-head">
              <strong>⚠ 输入安全扫描告警（{{ contract.input_alerts.length }} 项）</strong>
              <a v-if="contract.source_file" :href="'/api/contracts/' + encodeURIComponent(contract.id) + '/source-file'">下载上传原件 →</a>
            </div>
            <ul>
              <li v-for="(a, idx) in contract.input_alerts" :key="idx">
                <span class="apc-sev-pill" :class="a.level">{{ a.category }}</span>
                <span>{{ a.detail }}</span>
                <code v-if="a.sample">「{{ a.sample }}」</code>
              </li>
            </ul>
          </section>

          <details v-for="change in businessRevision" :key="change.review.id" class="apc-accordion biz">
            <summary>
              <span class="apc-acc-title">本轮商务修订 · {{ materialLabel('clause', change.review.clause) }} {{ change.current?.heading }}</span>
              <span class="apc-chev" aria-hidden="true">▾</span>
            </summary>
            <div class="apc-acc-body">
              <p><b>退回意见</b>{{ change.review.text }}</p>
              <p><b>V{{ change.from }} 原文</b>{{ change.previous?.text }}</p>
              <p><b>V{{ number }} 送审</b>{{ change.current?.text }}</p>
            </div>
          </details>

          <div v-if="latestLegal" class="apc-legal-banner">
            <div class="apc-legal-copy">
              <div class="apc-legal-title">
                <i class="apc-legal-dot" aria-hidden="true"></i>
                <strong>{{ legalLabel(latestLegal) }}</strong>
              </div>
              <p v-if="latestLegal.text">{{ latestLegal.text }}</p>
            </div>
            <button type="button" class="apc-pill-btn emerald" @click="view = '处理记录'">
              {{ latestLegal.retained?.length ? latestLegal.retained.length + ' 项保留意见' : '复核记录' }} ›
            </button>
          </div>
          <p v-else class="apc-muted-note">本版本暂无法务复核记录。</p>

          <div v-if="ruleAlerts.length || version.intake_missing?.length" class="apc-ctx-strip">
            <div class="apc-ctx-pills">
              <button
                v-if="ruleAlerts.length"
                type="button"
                class="apc-ctx-pill"
                :class="{ on: apCtxDrawer === 'rules', danger: highRuleAlerts.length > 0, warn: !highRuleAlerts.length }"
                @click="apCtxDrawer = apCtxDrawer === 'rules' ? '' : 'rules'"
              >
                规则预检 · {{ ruleAlerts.length }} 项<template v-if="highRuleAlerts.length">（{{ highRuleAlerts.length }} 高危）</template>
                <i aria-hidden="true">{{ apCtxDrawer === 'rules' ? '▴' : '▾' }}</i>
              </button>
              <button
                v-if="version.intake_missing?.length"
                type="button"
                class="apc-ctx-pill"
                :class="{ on: apCtxDrawer === 'missing' }"
                @click="apCtxDrawer = apCtxDrawer === 'missing' ? '' : 'missing'"
              >
                送审待核实 · {{ version.intake_missing.length }} 项
                <i aria-hidden="true">{{ apCtxDrawer === 'missing' ? '▴' : '▾' }}</i>
              </button>
            </div>
            <ul v-if="apCtxDrawer === 'rules' && ruleAlerts.length" class="apc-ctx-drawer list">
              <li v-for="(ra, idx) in ruleAlerts" :key="idx">
                <span class="apc-sev-pill" :class="ra.level">{{ ra.rule }}</span>
                <b>{{ materialLabel('clause', ra.clause) }}</b>
                <span>{{ ra.detail }}</span>
              </li>
            </ul>
            <ul v-else-if="apCtxDrawer === 'missing' && version.intake_missing?.length" class="apc-ctx-drawer bullets">
              <li v-for="s in version.intake_missing" :key="s">{{ s }}</li>
            </ul>
          </div>

          <section v-if="version.exceptions?.length" class="apc-exceptions">
            <div class="apc-sub-head">
              <h3>需要本次决定</h3>
              <span class="apc-count-pill warn">{{ version.exceptions.length }} 项</span>
            </div>
            <details v-for="(x, i) in version.exceptions" :key="i" class="apc-accordion exception">
              <summary>
                <span class="apc-acc-title">{{ x.issue }}</span>
                <span class="apc-chev" aria-hidden="true">▾</span>
              </summary>
              <div class="apc-acc-body">
                <PolicySources v-if="x.policy_sources?.length" :sources="x.policy_sources" />
                <div class="apc-card-actions">
                  <button
                    v-if="materials.some(m => m.kind === x.kind && m.id === x.clause)"
                    type="button"
                    class="apc-cite-chip"
                    @click="read(materials.find(m => m.kind === x.kind && m.id === x.clause))"
                  >
                    查看送审原文 ↗
                  </button>
                  <button
                    v-if="canDecide"
                    type="button"
                    class="apc-pill-btn warn"
                    @click="decision = 'return_approval'; target = x.kind + ':' + x.clause; returnNote = x.issue"
                  >
                    退回补充
                  </button>
                </div>
              </div>
            </details>
          </section>

          <!-- AI 辅助分析 -->
          <details class="apc-ai-panel" :open="canDecide && !version.exceptions?.length">
            <summary class="apc-ai-head">
              <span class="apc-ai-label"><i class="apc-spark" aria-hidden="true">✦</i>AI 辅助分析</span>
              <span class="apc-chev" aria-hidden="true">▾</span>
            </summary>
            <div class="apc-ai-body">
              <LiveJob v-if="job && ['running', 'queued'].includes(job.status)" :job="job" compact @finished="emit('refresh')" />
              <template v-if="brief">
                <div v-if="showBriefSummary" class="apc-ai-summary">
                  <div class="apc-ai-summary-bar">
                    <strong>{{ brief.summary_kind === 'model' ? 'AI 商业摘要' : '送审原文摘录' }}</strong>
                    <span class="apc-ai-tag">{{ brief.summary_kind === 'model' ? '模型提炼 · 已核验引文' : '原文摘录' }}</span>
                  </div>
                  <p class="apc-ai-summary-text">{{ brief.summary }}</p>
                  <div v-if="uniqueSummarySources.length" class="apc-cite-row">
                    <span class="apc-cite-prefix">原文出处</span>
                    <button v-for="ref in uniqueSummarySources" :key="ref.kind + ':' + ref.id" type="button" class="apc-cite-chip" @click="read(ref)">
                      {{ materialLabel(ref.kind, ref.id) }} ↗
                    </button>
                  </div>
                  <div v-if="brief.audit_meta" class="apc-audit-fp">
                    <span>AI 留痕指纹</span>
                    <code>模型 {{ brief.audit_meta.model }}</code>
                    <code>Prompt #{{ brief.audit_meta.prompt_hash }}</code>
                    <code v-if="brief.audit_meta.config_version">配置 {{ brief.audit_meta.config_version }}</code>
                  </div>
                </div>

                <div v-if="brief.issues?.length" class="apc-risk-group">
                  <div class="apc-sub-head">
                    <h3>待判断风险与缺口</h3>
                    <span class="apc-count-pill">{{ brief.issues.length }} 项</span>
                  </div>
                  <details v-for="(item, i) in brief.issues" :key="i" class="apc-risk-card">
                    <summary>
                      <span class="apc-risk-idx">{{ i + 1 }}</span>
                      <span class="apc-risk-title">{{ item.issue }}</span>
                      <span v-if="item.needs_check" class="apc-caution-pill">数字待核对</span>
                      <span class="apc-chev" aria-hidden="true">▾</span>
                    </summary>
                    <div class="apc-risk-body">
                      <div class="apc-risk-kv"><span>业务影响</span><p>{{ item.impact }}</p></div>
                      <div class="apc-risk-kv"><span>建议核对</span><p>{{ item.advice }}</p></div>
                      <div class="apc-card-actions">
                        <button v-if="item.source" type="button" class="apc-cite-chip" @click="read(item.source)">
                          核对{{ materialLabel(item.source.kind, item.source.id) }}原文 ↗
                        </button>
                        <button v-if="canDecide && !item.needs_check" type="button" class="apc-pill-btn warn" @click="useRisk(item)">
                          用作退回意见
                        </button>
                      </div>
                    </div>
                  </details>
                </div>
                <p v-else class="apc-muted-note">本次 AI 摘要未列出待判断事项。</p>
              </template>
              <template v-else-if="job?.status === 'failed'">
                <div class="apc-ai-empty">
                  <p>本版 AI 摘要暂未生成，可查阅原文和法务意见继续审批。</p>
                  <button v-if="canDecide" type="button" class="apc-pill-btn" :disabled="retrying" @click="retryBrief">
                    {{ retrying ? '正在提交…' : '重新生成摘要' }}
                  </button>
                  <details v-if="job.error" class="apc-err-details">
                    <summary>失败详情</summary>
                    <p>{{ serviceMessage(job.error) }}</p>
                  </details>
                </div>
              </template>
              <p v-else-if="!job || !['running', 'queued'].includes(job.status)" class="apc-muted-note">本版本暂无可用的 AI 摘要。</p>
            </div>
          </details>
        </section>
      </div>

      <!-- Sticky Right Decision Panel -->
      <aside v-if="canDecide" class="apc-glass-card apc-decision">
        <div class="apc-card-head">
          <h2>审批决定</h2>
        </div>
        <form @submit.prevent="submit" class="apc-decision-form">
          <div class="apc-mode-switch" role="radiogroup" aria-label="处理方式">
            <label class="apc-mode-opt" :class="{ active: decision === 'approve', pass: decision === 'approve' }">
              <input type="radio" value="approve" v-model="decision" :disabled="busy" />
              <span>批准签署</span>
            </label>
            <label class="apc-mode-opt" :class="{ active: decision === 'return_approval', reject: decision === 'return_approval' }">
              <input type="radio" value="return_approval" v-model="decision" :disabled="busy" />
              <span>退回修订</span>
            </label>
          </div>

          <template v-if="decision === 'return_approval'">
            <label class="apc-field">
              <span>退回材料</span>
              <select v-model="target" required>
                <option value="" disabled>选择正文或附件</option>
                <option v-for="m in materials" :key="m.kind + m.id" :value="m.kind + ':' + m.id">
                  {{ materialLabel(m.kind, m.id) }} · {{ m.heading }}
                </option>
              </select>
            </label>
            <label class="apc-field">
              <span>退回原因</span>
              <textarea ref="returnField" v-model="returnNote" required maxlength="3000" rows="4" placeholder="说明经办人需要调整的内容"></textarea>
            </label>
          </template>

          <details v-else class="apc-note-toggle" :open="Boolean(approveNote)">
            <summary>
              <span>审批意见（选填）</span>
              <span class="apc-chev" aria-hidden="true">▾</span>
            </summary>
            <div class="apc-note-body">
              <textarea aria-label="审批意见（选填）" v-model="approveNote" maxlength="3000" rows="3" placeholder="如有补充说明或管理要求可在此填写"></textarea>
            </div>
          </details>

          <label v-if="decision === 'approve' && version.exceptions?.length" class="apc-accept-check" :class="{ checked: acceptsExceptions }">
            <input type="checkbox" v-model="acceptsExceptions" />
            <span>确认接受本版列出的 <b>{{ version.exceptions.length }}</b> 项待决定事项</span>
          </label>

          <button type="submit" class="apc-submit-btn" :class="{ returning: decision === 'return_approval' }" :disabled="busy || incomplete">
            {{ decision === 'approve' ? '批准 V' + number + ' 并交经办人签署' : '退回 V' + number + ' 给经办人' }}
          </button>
        </form>
      </aside>
    </div>

    <!-- Tab 2: 原文与附件 (Full Continuous Warm Ivory A4 Contract + Anchor Jump) -->
    <section v-else-if="view === '原文与附件'" class="apc-reader-stage">
      <div class="apc-glass-card apc-reader-bar">
        <div class="apc-reader-bar-left">
          <h2>送审材料</h2>
          <span class="apc-subtle-tag">
            V{{ number }} 正式法律文本 · {{ version.clauses.length }} 条正文<template v-if="version.attachments.length"> · {{ version.attachments.length }} 份附件</template>
          </span>
        </div>
        <label v-if="materials.length" class="apc-material-select">
          <span>定位条款或附件</span>
          <select v-model="chosen" @change="onPickMaterial">
            <option v-for="m in materials" :key="m.kind + m.id" :value="materialKey(m.kind, m.id)">
              {{ materialLabel(m.kind, m.id) }} · {{ m.heading }}
            </option>
          </select>
        </label>
      </div>

      <article v-if="materials.length" ref="reader" tabindex="-1" class="apc-a4-paper">
        <header class="apc-a4-doc-head">
          <div class="apc-a4-top">
            <span>{{ contract.party || '相对方待确认' }}</span>
            <code>{{ contract.id }} · V{{ number }}</code>
          </div>
          <h3 class="apc-a4-doc-title">{{ contract.title }}</h3>
          <p class="apc-a4-doc-sub">
            共 {{ version.clauses.length }} 条正文<template v-if="version.attachments.length"> · {{ version.attachments.length }} 份附件</template>
          </p>
        </header>

        <div class="apc-a4-body">
          <section
            v-for="c in version.clauses"
            :key="'clause:' + c.id"
            :data-material-key="materialKey('clause', c.id)"
            class="apc-a4-section"
            :class="{ focused: chosen === materialKey('clause', c.id) }"
            @click="chosen = materialKey('clause', c.id)"
          >
            <div class="apc-a4-sec-head">
              <h4>{{ c.id === '0' ? c.heading : '第 ' + c.id + ' 条  ' + c.heading }}</h4>
              <span v-if="chosen === materialKey('clause', c.id)" class="apc-a4-focus-tag">当前定位</span>
            </div>
            <p class="apc-a4-text">
              <template v-if="quoteIndex('clause', c.id, c.text) >= 0">{{ c.text.slice(0, quoteIndex('clause', c.id, c.text)) }}<mark>{{ quote }}</mark>{{ c.text.slice(quoteIndex('clause', c.id, c.text) + quote.length) }}</template>
              <template v-else>{{ c.text }}</template>
            </p>
          </section>

          <div v-if="version.attachments.length" class="apc-a4-att-divider">
            <span>合同附件</span>
          </div>

          <section
            v-for="a in version.attachments"
            :key="'attachment:' + a.id"
            :data-material-key="materialKey('attachment', a.id)"
            class="apc-a4-section"
            :class="{ focused: chosen === materialKey('attachment', a.id) }"
            @click="chosen = materialKey('attachment', a.id)"
          >
            <div class="apc-a4-sec-head">
              <h4>附件 {{ a.id }} · {{ a.heading }}</h4>
              <span v-if="chosen === materialKey('attachment', a.id)" class="apc-a4-focus-tag">当前定位</span>
            </div>
            <p class="apc-a4-text">
              <template v-if="quoteIndex('attachment', a.id, a.text) >= 0">{{ a.text.slice(0, quoteIndex('attachment', a.id, a.text)) }}<mark>{{ quote }}</mark>{{ a.text.slice(quoteIndex('attachment', a.id, a.text) + quote.length) }}</template>
              <template v-else>{{ a.text }}</template>
            </p>
          </section>
        </div>
      </article>
      <div v-else class="apc-glass-card"><p class="apc-muted-note">本版本暂无可展示的原文。</p></div>

      <details v-if="version.business_facts?.length || brief?.evidence?.length" class="apc-ref-drawer">
        <summary class="apc-ref-drawer-head">
          <div class="apc-ref-drawer-left">
            <span>参考摘录与引用定位</span>
            <small>{{ (version.business_facts?.length || 0) + (brief?.evidence?.length || 0) }} 处</small>
          </div>
          <span class="apc-chev" aria-hidden="true">▾</span>
        </summary>
        <div class="apc-ref-drawer-body">
          <div class="apc-ref-tabs" role="tablist">
            <button
              v-if="version.business_facts?.length"
              type="button"
              :class="{ on: refTab === 'facts' || !brief?.evidence?.length }"
              @click="refTab = 'facts'"
            >
              商业条款摘录 <em>{{ version.business_facts.length }}</em>
            </button>
            <button
              v-if="brief?.evidence?.length"
              type="button"
              :class="{ on: refTab === 'evidence' || !version.business_facts?.length }"
              @click="refTab = 'evidence'"
            >
              AI 引用出处 <em>{{ brief.evidence.length }}</em>
            </button>
          </div>

          <div v-if="(refTab === 'facts' || !brief?.evidence?.length) && version.business_facts?.length" class="apc-ref-rows">
            <button v-for="(f, i) in version.business_facts" :key="'f-' + i" type="button" class="apc-ref-row" @click="read(f)">
              <span class="apc-ref-tag">{{ materialLabel(f.kind, f.id) }}</span>
              <span class="apc-ref-copy">{{ f.text }}</span>
              <span class="apc-ref-go" aria-hidden="true">↗</span>
            </button>
          </div>
          <div v-else-if="brief?.evidence?.length" class="apc-ref-rows">
            <button v-for="(e, i) in brief.evidence" :key="'e-' + i" type="button" class="apc-ref-row" @click="read(e)">
              <span class="apc-ref-tag gold">{{ materialLabel(e.kind, e.id) }}</span>
              <span class="apc-ref-copy">{{ e.text }}</span>
              <span class="apc-ref-go" aria-hidden="true">↗</span>
            </button>
          </div>
        </div>
      </details>
    </section>

    <!-- Tab 3: 处理记录 (Balanced 3-Column Milestone Bento — Zero Empty Desert) -->
    <section v-else class="apc-history-shell">
      <header class="apc-history-head">
        <div class="apc-hist-title-group">
          <h2>V{{ number }} 流转与处理记录</h2>
          <span class="apc-subtle-tag">全链路节点留痕与签署凭证</span>
        </div>
        <div class="apc-flow-pills" aria-label="阶段进度">
          <span class="apc-fp" :class="{ done: Boolean(legal.length) }"><i></i>法务复核</span>
          <span class="apc-fp-line" aria-hidden="true"></span>
          <span class="apc-fp" :class="{ done: approved, warn: !approved && approvals.length > 0 }"><i></i>终审决策</span>
          <span class="apc-fp-line" aria-hidden="true"></span>
          <span class="apc-fp" :class="{ done: Boolean(signed) }"><i></i>签署存证</span>
        </div>
      </header>

      <!-- 3-Column Split-Hairline Milestone Bento -->
      <div class="apc-milestone-grid">
        <!-- Milestone 1: 法务复核 -->
        <article class="apc-ms-col">
          <div class="apc-ms-top">
            <span class="apc-ms-step">01 · 法务复核</span>
            <span class="apc-ms-badge" :class="legal.length ? 'emerald' : 'muted'">
              {{ legal.length ? legalLabel(legal.at(-1)!) : '待复核' }}
            </span>
          </div>
          <template v-if="legal.length">
            <div v-for="r in legal" :key="r.at" class="apc-ms-entry">
              <time class="apc-ms-time">{{ date(r.at) }}</time>
              <p class="apc-ms-text">{{ r.text || '法务已完成复核。' }}</p>
              <details v-for="f in r.retained" :key="f.clause" class="apc-accordion">
                <summary>
                  <span class="apc-acc-title">{{ materialLabel('clause', f.clause) }} · 保留原文</span>
                  <span class="apc-chev" aria-hidden="true">▾</span>
                </summary>
                <div class="apc-acc-body">
                  <p>{{ f.issue }}</p>
                  <p v-if="f.reason"><b>法务理由</b>{{ f.reason }}</p>
                  <PolicySources v-if="f.policy_sources?.length" :sources="f.policy_sources" />
                </div>
              </details>
            </div>
          </template>
          <p v-else class="apc-ms-empty">本版本暂无法务复核记录。</p>
        </article>

        <!-- Milestone 2: 审批决定 -->
        <article class="apc-ms-col">
          <div class="apc-ms-top">
            <span class="apc-ms-step">02 · 审批决定</span>
            <span class="apc-ms-badge" :class="approved ? 'gold' : approvals.length ? 'crimson' : 'muted'">
              {{ approved ? '已批准 · V' + number : approvals.length ? '已退回修订' : '待审批' }}
            </span>
          </div>
          <template v-if="approvals.length">
            <div v-for="a in approvals" :key="a.at" class="apc-ms-entry">
              <time class="apc-ms-time">{{ date(a.at) }}<template v-if="a.name"> · {{ a.name }}</template></time>
              <p class="apc-ms-text">
                {{ a.text || (a.decision === 'return_approval' ? '审批人已退回经办人修订。' : '审批人已批准本版本并锁定交付签署。') }}
              </p>
            </div>
          </template>
          <p v-else class="apc-ms-empty">当前等待审批人做出最终决策。</p>
        </article>

        <!-- Milestone 3: 签署存证 -->
        <article class="apc-ms-col">
          <div class="apc-ms-top">
            <span class="apc-ms-step">03 · 签署存证</span>
            <span class="apc-ms-badge" :class="signed ? 'emerald' : approved ? 'gold' : 'muted'">
              {{ signed ? '签署已登记' : approved ? '待登记签署' : '未进入签署' }}
            </span>
          </div>
          <div v-if="signed" class="apc-ms-entry">
            <time v-if="signed.at" class="apc-ms-time">{{ date(signed.at) }}</time>
            <p class="apc-ms-text">签署凭证已归档存证，可直接下载或核验原件。</p>
            <a v-if="signed.proof_id" class="apc-proof-pill" :href="'/api/contracts/' + contract.id + '/proof-files/' + signed.proof_id">
              <span>{{ signed.proof }}</span>
              <span aria-hidden="true">↓</span>
            </a>
            <p v-else class="apc-ms-text">{{ signed.proof }}</p>
          </div>
          <p v-else class="apc-ms-empty">{{ approved ? '审批已通过，等待经办人登记签署凭证。' : '审批通过后将开启线上或线下签署登记。' }}</p>
        </article>
      </div>

      <details v-if="pastReturns.length" class="apc-past-drawer">
        <summary>
          <span>此前版本的退回记录（{{ pastReturns.length }} 次）</span>
          <span class="apc-chev" aria-hidden="true">▾</span>
        </summary>
        <div class="apc-past-body">
          <div v-for="b in pastReturns" :key="b.id" class="apc-past-batch">
            <div class="apc-past-batch-head">V{{ b.version }} · {{ b.reviews.length }} 项退回意见</div>
            <div class="apc-past-rows">
              <div v-for="r in contract.reviews.filter(r => b.reviews.includes(r.id))" :key="r.id" class="apc-past-line">
                <span class="apc-ref-tag">{{ materialLabel(r.target_kind || 'clause', r.clause) }}</span>
                <span>{{ r.text }}</span>
              </div>
              <div v-for="f in b.retained" :key="f.clause" class="apc-past-line">
                <span class="apc-ref-tag gold">{{ materialLabel('clause', f.clause) }}</span>
                <span>保留原文<template v-if="f.reason"> · {{ f.reason }}</template></span>
              </div>
            </div>
          </div>
        </div>
      </details>
    </section>
  </div>
</template>

<style scoped>
/* Ambient Fixed Obsidian Backdrop */
.apc-ambient-bg {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background: radial-gradient(circle at 18% 12%, #211a12 0%, #111319 46%, #0a0b0f 100%);
  overflow: hidden;
}
.apc-orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(95px);
  opacity: 0.34;
}
.apc-orb-a {
  width: 520px;
  height: 520px;
  top: -160px;
  right: 8%;
  background: radial-gradient(circle, rgba(240, 179, 71, 0.4), transparent 70%);
}
.apc-orb-b {
  width: 460px;
  height: 460px;
  bottom: -180px;
  left: 6%;
  background: radial-gradient(circle, rgba(38, 168, 120, 0.26), transparent 70%);
}
.apc-grid-lines {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.022) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.022) 1px, transparent 1px);
  background-size: 64px 64px;
  mask-image: radial-gradient(ellipse 80% 60% at 50% 20%, #000 35%, transparent 100%);
}

/* Main 1288px Container */
.apc-stage {
  position: relative;
  z-index: 1;
  max-width: 1288px;
  margin: 0 auto;
  color: #f4f5f7;
  display: grid;
  gap: 18px;
}
.apc-stage h1,
.apc-stage h2,
.apc-stage h3,
.apc-stage h4,
.apc-stage p {
  margin: 0;
}

/* Unified Single-Row Command Bar */
.apc-cmd-bar {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) auto auto;
  align-items: center;
  gap: 16px;
  padding: 14px 18px;
  border-radius: 18px;
  background: linear-gradient(160deg, rgba(34, 36, 45, 0.88) 0%, rgba(20, 22, 29, 0.94) 100%);
  border: 1px solid rgba(255, 255, 255, 0.11);
  box-shadow: 0 20px 44px -22px rgba(0, 0, 0, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.09);
  backdrop-filter: blur(14px);
}
.apc-cmd-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.apc-back-btn {
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: 999px;
  display: grid;
  place-items: center;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.85);
  cursor: pointer;
  transition: background 0.16s, border-color 0.16s, color 0.16s;
}
.apc-back-btn:hover {
  background: rgba(244, 184, 78, 0.16);
  border-color: rgba(244, 184, 78, 0.44);
  color: #fde0a1;
}
.apc-cmd-id {
  min-width: 0;
  display: grid;
  gap: 4px;
}
.apc-title-row {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}
.apc-title-row h1 {
  font-size: 18px;
  font-weight: 800;
  color: #ffffff;
  letter-spacing: -0.01em;
  overflow-wrap: anywhere;
}
.apc-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 700;
  white-space: nowrap;
}
.apc-status-pill i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}
.apc-status-pill.gold {
  background: rgba(245, 166, 35, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.36);
  color: #fcd388;
}
.apc-status-pill.gold i { background: #f5a623; }
.apc-status-pill.emerald {
  background: rgba(34, 197, 94, 0.15);
  border: 1px solid rgba(52, 211, 153, 0.35);
  color: #86efac;
}
.apc-status-pill.emerald i { background: #34d399; }
.apc-status-pill.crimson {
  background: rgba(244, 96, 74, 0.16);
  border: 1px solid rgba(248, 113, 113, 0.36);
  color: #fca5a5;
}
.apc-status-pill.crimson i { background: #f87171; }
.apc-status-pill.muted {
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.16);
  color: rgba(255, 255, 255, 0.78);
}
.apc-status-pill.muted i { background: rgba(255, 255, 255, 0.5); }

.apc-ver-select select {
  padding: 3px 10px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.15);
  background: rgba(12, 14, 20, 0.78);
  color: #f4f5f7;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.apc-meta-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.56);
}
.apc-meta-row em {
  font-style: normal;
  opacity: 0.45;
}
.apc-meta-row code {
  font-family: ui-monospace, Consolas, monospace;
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.45);
}

/* Segmented Tabs */
.apc-tabs {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  border-radius: 999px;
  background: rgba(10, 12, 18, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.10);
}
.apc-tabs button {
  padding: 7px 16px;
  border-radius: 999px;
  border: 0;
  background: transparent;
  color: rgba(255, 255, 255, 0.65);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.16s, color 0.16s;
}
.apc-tabs button:hover {
  color: #ffffff;
}
.apc-tabs button.on {
  background: linear-gradient(135deg, rgba(248, 196, 86, 0.24) 0%, rgba(224, 141, 22, 0.22) 100%);
  color: #ffe4ab;
  box-shadow: inset 0 0 0 1px rgba(248, 196, 86, 0.36);
}

.apc-cmd-right {
  display: flex;
  align-items: center;
  gap: 8px;
}
.apc-ghost-link {
  padding: 7px 14px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.88);
  text-decoration: none;
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
  transition: background 0.16s, border-color 0.16s, color 0.16s;
}
.apc-ghost-link:hover {
  background: rgba(255, 255, 255, 0.12);
  border-color: rgba(255, 255, 255, 0.28);
}
.apc-ghost-link.gold {
  border-color: rgba(244, 184, 78, 0.34);
  background: rgba(244, 184, 78, 0.10);
  color: #fde0a1;
}
.apc-ghost-link.gold:hover {
  background: rgba(244, 184, 78, 0.20);
  border-color: rgba(244, 184, 78, 0.54);
}

/* Main 2-Column Layout */
.apc-columns {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) 376px;
  gap: 18px;
  align-items: start;
}
.apc-columns.readonly {
  grid-template-columns: 1fr;
}
.apc-main-col {
  display: grid;
  gap: 18px;
  min-width: 0;
}

/* Obsidian Glass Card */
.apc-glass-card {
  padding: 20px 22px;
  border-radius: 18px;
  background: linear-gradient(164deg, rgba(30, 32, 41, 0.88) 0%, rgba(18, 20, 27, 0.94) 100%);
  border: 1px solid rgba(255, 255, 255, 0.10);
  box-shadow: 0 22px 48px -22px rgba(0, 0, 0, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(12px);
}
.apc-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.apc-card-head h2 {
  font-size: 16px;
  font-weight: 750;
  color: #ffffff;
}
.apc-subtle-tag {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.48);
}
.apc-count-pill {
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 700;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.14);
  color: rgba(255, 255, 255, 0.84);
}
.apc-count-pill.gold {
  background: rgba(244, 184, 78, 0.14);
  border-color: rgba(244, 184, 78, 0.34);
  color: #fcd388;
}
.apc-count-pill.warn {
  background: rgba(245, 158, 11, 0.18);
  border-color: rgba(251, 191, 36, 0.38);
  color: #fde68a;
}

/* Commercial Facts Bento */
.apc-facts-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.apc-fact-tile {
  padding: 14px 15px;
  border-radius: 13px;
  background: rgba(12, 14, 20, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 8px;
  align-content: start;
}
.apc-fact-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.apc-fact-label {
  font-size: 12px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.54);
}
.apc-cite-mini {
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid rgba(244, 184, 78, 0.28);
  background: rgba(244, 184, 78, 0.10);
  color: #fcd388;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.apc-cite-mini:hover {
  background: rgba(244, 184, 78, 0.22);
}
.apc-fact-text {
  font-size: 13.5px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.9);
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
  overflow-wrap: anywhere;
}
.apc-context-box {
  margin-top: 12px;
  padding: 12px 14px;
  border-radius: 12px;
  background: rgba(244, 184, 78, 0.07);
  border: 1px solid rgba(244, 184, 78, 0.20);
  display: grid;
  gap: 5px;
}
.apc-context-label {
  font-size: 11.5px;
  font-weight: 700;
  color: #fcd388;
}
.apc-context-box p {
  font-size: 13px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.84);
  white-space: pre-wrap;
}

/* Focus Card Content */
.apc-focus-card {
  display: grid;
  gap: 14px;
}
.apc-focus-card .apc-card-head {
  margin-bottom: 0;
}
.apc-danger-box {
  padding: 13px 15px;
  border-radius: 12px;
  background: rgba(239, 68, 68, 0.10);
  border: 1px solid rgba(248, 113, 113, 0.34);
  display: grid;
  gap: 8px;
}
.apc-danger-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  color: #fecaca;
  font-size: 13.5px;
}
.apc-danger-head a {
  color: #fde0a1;
  font-size: 12.5px;
  text-decoration: none;
}
.apc-danger-box ul {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 6px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.84);
}
.apc-danger-box li {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.apc-sev-pill {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  background: rgba(245, 158, 11, 0.18);
  color: #fde68a;
}
.apc-sev-pill.high {
  background: rgba(239, 68, 68, 0.22);
  color: #fca5a5;
}

.apc-legal-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  padding: 14px 16px;
  border-radius: 14px;
  background: linear-gradient(135deg, rgba(22, 62, 48, 0.44) 0%, rgba(16, 30, 26, 0.68) 100%);
  border: 1px solid rgba(52, 211, 153, 0.28);
  border-left: 3.5px solid #34d399;
}
.apc-legal-copy {
  min-width: 0;
  flex: 1;
  display: grid;
  gap: 5px;
}
.apc-legal-title {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #a7f3d0;
  font-size: 14px;
}
.apc-legal-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #34d399;
  box-shadow: 0 0 10px rgba(52, 211, 153, 0.7);
}
.apc-legal-banner p {
  font-size: 13px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.80);
}
.apc-muted-note {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.52);
}

/* Pills & Buttons */
.apc-pill-btn {
  padding: 6px 13px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.18);
  background: rgba(255, 255, 255, 0.08);
  color: #f4f5f7;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.16s, border-color 0.16s;
}
.apc-pill-btn:hover {
  background: rgba(255, 255, 255, 0.15);
}
.apc-pill-btn.emerald {
  border-color: rgba(52, 211, 153, 0.36);
  background: rgba(52, 211, 153, 0.12);
  color: #a7f3d0;
}
.apc-pill-btn.emerald:hover {
  background: rgba(52, 211, 153, 0.22);
}
.apc-pill-btn.warn {
  border-color: rgba(248, 113, 113, 0.36);
  background: rgba(244, 96, 74, 0.12);
  color: #fca5a5;
}
.apc-pill-btn.warn:hover {
  background: rgba(244, 96, 74, 0.24);
}

.apc-ctx-strip {
  display: grid;
  gap: 8px;
}
.apc-ctx-pills {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.apc-ctx-pill {
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.05);
  color: rgba(255, 255, 255, 0.82);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.apc-ctx-pill i { font-style: normal; margin-left: 4px; opacity: 0.7; }
.apc-ctx-pill.warn {
  border-color: rgba(244, 184, 78, 0.32);
  background: rgba(244, 184, 78, 0.10);
  color: #fcd388;
}
.apc-ctx-pill.danger {
  border-color: rgba(248, 113, 113, 0.36);
  background: rgba(239, 68, 68, 0.14);
  color: #fca5a5;
}
.apc-ctx-pill.on {
  box-shadow: 0 0 0 1px rgba(248, 196, 86, 0.5);
}
.apc-ctx-drawer {
  margin: 0;
  padding: 12px 16px;
  border-radius: 12px;
  background: rgba(10, 12, 18, 0.76);
  border: 1px solid rgba(255, 255, 255, 0.10);
  display: grid;
  gap: 8px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.82);
}
.apc-ctx-drawer.list {
  list-style: none;
}
.apc-ctx-drawer.list li {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.apc-ctx-drawer.list b {
  color: #fcd388;
}
.apc-ctx-drawer.bullets {
  padding-left: 28px;
}

/* Exceptions & Accordions */
.apc-exceptions {
  display: grid;
  gap: 10px;
  padding: 14px 16px;
  border-radius: 14px;
  background: rgba(245, 166, 35, 0.08);
  border: 1px solid rgba(248, 196, 86, 0.28);
}
.apc-sub-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.apc-sub-head h3 {
  font-size: 14px;
  font-weight: 700;
  color: #ffe2a4;
}
.apc-accordion {
  border-radius: 12px;
  background: rgba(14, 16, 23, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.09);
  overflow: hidden;
}
.apc-accordion > summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 14px;
  cursor: pointer;
  list-style: none;
  font-size: 13.5px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.90);
}
.apc-accordion > summary::-webkit-details-marker { display: none; }
.apc-accordion > summary:hover { background: rgba(255, 255, 255, 0.04); }
.apc-chev {
  color: rgba(255, 255, 255, 0.48);
  font-size: 12px;
  transition: transform 0.18s;
}
details[open] > summary .apc-chev { transform: rotate(180deg); }
.apc-acc-body {
  padding: 12px 14px 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 8px;
  font-size: 13px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.78);
}
.apc-acc-body b {
  margin-right: 10px;
  color: #fcd388;
}

/* AI Panel */
.apc-ai-panel {
  border-radius: 14px;
  background: rgba(12, 14, 21, 0.74);
  border: 1px solid rgba(244, 184, 78, 0.22);
  overflow: hidden;
}
.apc-ai-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  cursor: pointer;
  list-style: none;
  background: linear-gradient(90deg, rgba(244, 184, 78, 0.12) 0%, rgba(255, 255, 255, 0.02) 100%);
}
.apc-ai-head::-webkit-details-marker { display: none; }
.apc-ai-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 700;
  color: #ffe2a4;
}
.apc-spark { font-style: normal; color: #f5a623; }
.apc-ai-body {
  padding: 14px 16px 16px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 14px;
}
.apc-ai-summary {
  padding: 14px 16px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-left: 3px solid #f5a623;
  display: grid;
  gap: 10px;
}
.apc-ai-summary-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.apc-ai-summary-bar strong { font-size: 14px; color: #ffffff; }
.apc-ai-tag {
  padding: 2px 9px;
  border-radius: 999px;
  background: rgba(52, 211, 153, 0.14);
  border: 1px solid rgba(52, 211, 153, 0.28);
  color: #86efac;
  font-size: 11px;
  font-weight: 600;
}
.apc-ai-summary-text {
  font-size: 13.5px;
  line-height: 1.72;
  color: rgba(255, 255, 255, 0.86);
}
.apc-cite-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding-top: 8px;
  border-top: 1px dashed rgba(255, 255, 255, 0.12);
}
.apc-cite-prefix {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.50);
}
.apc-cite-chip {
  padding: 4px 10px;
  border-radius: 8px;
  border: 1px solid rgba(244, 184, 78, 0.30);
  background: rgba(244, 184, 78, 0.10);
  color: #fde0a1;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.apc-cite-chip:hover {
  background: rgba(244, 184, 78, 0.22);
}
.apc-audit-fp {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.45);
}
.apc-audit-fp code {
  padding: 2px 7px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.68);
  font-family: ui-monospace, Consolas, monospace;
}

/* Risk Cards */
.apc-risk-group { display: grid; gap: 10px; }
.apc-risk-card {
  border-radius: 12px;
  background: rgba(20, 22, 30, 0.82);
  border: 1px solid rgba(255, 255, 255, 0.09);
  overflow: hidden;
}
.apc-risk-card > summary {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 14px;
  cursor: pointer;
  list-style: none;
  font-size: 13.5px;
  font-weight: 600;
  color: #f4f5f7;
}
.apc-risk-card > summary::-webkit-details-marker { display: none; }
.apc-risk-idx {
  flex: none;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: rgba(244, 184, 78, 0.16);
  border: 1px solid rgba(244, 184, 78, 0.34);
  color: #fcd388;
  font: 700 12px/1 ui-monospace, Consolas, monospace;
}
.apc-risk-title { flex: 1; min-width: 0; line-height: 1.45; }
.apc-caution-pill {
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(245, 158, 11, 0.18);
  border: 1px solid rgba(251, 191, 36, 0.34);
  color: #fde68a;
  font-size: 11px;
  font-weight: 600;
}
.apc-risk-body {
  padding: 12px 14px 14px 46px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 9px;
}
.apc-risk-kv {
  display: grid;
  grid-template-columns: 4.8em minmax(0, 1fr);
  gap: 8px;
  align-items: baseline;
}
.apc-risk-kv span { font-size: 12px; font-weight: 600; color: rgba(255, 255, 255, 0.48); }
.apc-risk-kv p { font-size: 13px; line-height: 1.65; color: rgba(255, 255, 255, 0.84); }
.apc-card-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 4px; }
.apc-ai-empty {
  padding: 14px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px dashed rgba(255, 255, 255, 0.16);
  display: grid;
  gap: 10px;
  justify-items: start;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.72);
}
.apc-err-details { font-size: 12px; color: #fca5a5; }

/* Sticky Decision Panel */
.apc-decision {
  position: sticky;
  top: 84px;
  border-color: rgba(244, 184, 78, 0.24);
}
.apc-ver-badge {
  padding: 3px 10px;
  border-radius: 999px;
  background: rgba(244, 184, 78, 0.14);
  border: 1px solid rgba(244, 184, 78, 0.32);
  color: #fcd388;
  font-size: 11.5px;
  font-weight: 700;
}
.apc-decision-form {
  display: grid;
  gap: 14px;
}
.apc-mode-switch {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  padding: 4px;
  border-radius: 12px;
  background: rgba(10, 12, 18, 0.8);
  border: 1px solid rgba(255, 255, 255, 0.10);
}
.apc-mode-opt {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 9px 10px;
  border-radius: 9px;
  font-size: 13.5px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.58);
  cursor: pointer;
  transition: background 0.16s, color 0.16s, box-shadow 0.16s;
}
.apc-mode-opt input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}
.apc-mode-opt.active.pass {
  background: rgba(34, 197, 94, 0.18);
  color: #86efac;
  box-shadow: inset 0 0 0 1px rgba(52, 211, 153, 0.42);
}
.apc-mode-opt.active.reject {
  background: rgba(239, 68, 68, 0.18);
  color: #fca5a5;
  box-shadow: inset 0 0 0 1px rgba(248, 113, 113, 0.44);
}
.apc-field {
  display: grid;
  gap: 6px;
  font-size: 12.5px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.72);
}
.apc-field select,
.apc-field textarea,
.apc-note-body textarea {
  width: 100%;
  box-sizing: border-box;
  padding: 10px 12px;
  border-radius: 11px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(10, 12, 18, 0.84);
  color: #f4f5f7;
  font-size: 13px;
  line-height: 1.55;
  outline: none;
}
.apc-field select:focus,
.apc-field textarea:focus,
.apc-note-body textarea:focus {
  border-color: rgba(244, 184, 78, 0.55);
}
.apc-note-toggle {
  border-radius: 11px;
  background: rgba(12, 14, 20, 0.7);
  border: 1px solid rgba(255, 255, 255, 0.10);
  overflow: hidden;
}
.apc-note-toggle > summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  cursor: pointer;
  list-style: none;
  font-size: 12.5px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.76);
}
.apc-note-toggle > summary::-webkit-details-marker { display: none; }
.apc-note-body { padding: 0 12px 12px; }
.apc-accept-check {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 11px 12px;
  border-radius: 11px;
  background: rgba(245, 166, 35, 0.10);
  border: 1px solid rgba(248, 196, 86, 0.30);
  color: #fde68a;
  font-size: 12.5px;
  line-height: 1.5;
  cursor: pointer;
}
.apc-accept-check.checked {
  background: rgba(34, 197, 94, 0.12);
  border-color: rgba(52, 211, 153, 0.38);
  color: #a7f3d0;
}
.apc-accept-check input {
  margin-top: 2px;
  accent-color: #34d399;
}
.apc-submit-btn {
  width: 100%;
  padding: 12px 16px;
  border-radius: 999px;
  border: 1px solid rgba(255, 228, 168, 0.45);
  background: linear-gradient(135deg, #f8bc50 0%, #e08d16 100%);
  color: #161006;
  font-size: 13.5px;
  font-weight: 800;
  cursor: pointer;
  box-shadow: 0 10px 24px -10px rgba(245, 154, 8, 0.6);
  transition: transform 0.14s, filter 0.14s, opacity 0.14s;
}
.apc-submit-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  filter: brightness(1.06);
}
.apc-submit-btn.returning {
  border-color: rgba(252, 165, 165, 0.42);
  background: linear-gradient(135deg, #dc5242 0%, #a82d22 100%);
  color: #fff5f5;
  box-shadow: 0 10px 24px -10px rgba(220, 62, 46, 0.55);
}
.apc-submit-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

/* Tab 2: Warm Ivory Formal Reader */
.apc-reader-stage {
  display: grid;
  gap: 16px;
}
.apc-reader-bar {
  position: sticky;
  top: 12px;
  z-index: 4;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 14px 20px;
  backdrop-filter: blur(16px);
}
.apc-reader-bar-left {
  display: flex;
  align-items: center;
  gap: 12px;
}
.apc-material-select {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.65);
}
.apc-material-select select {
  min-width: 260px;
  padding: 8px 12px;
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(10, 12, 18, 0.85);
  color: #f4f5f7;
  font-size: 13px;
}
.apc-a4-paper {
  max-width: 920px;
  width: 100%;
  margin: 0 auto;
  padding: clamp(28px, 4vw, 54px) clamp(24px, 4.5vw, 60px);
  border-radius: 14px;
  background: #fdfbf7;
  color: #1c2421;
  border: 1px solid #e5dec9;
  border-top: 4px solid #c99d4b;
  box-shadow: 0 28px 64px -24px rgba(0, 0, 0, 0.68);
  box-sizing: border-box;
}
.apc-a4-doc-head {
  padding-bottom: 20px;
  margin-bottom: 24px;
  border-bottom: 1px solid #e2d8c3;
}
.apc-a4-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
  font-size: 12px;
  color: #777061;
}
.apc-a4-top code {
  font-family: ui-monospace, Consolas, monospace;
  font-size: 11.5px;
  color: #777061;
}
.apc-a4-doc-title {
  margin: 0 !important;
  text-align: center;
  font: 700 24px/1.45 "Songti SC", "STSong", "Noto Serif SC", SimSun, serif !important;
  letter-spacing: 0.08em;
  color: #161d1a !important;
}
.apc-a4-doc-sub {
  margin: 8px 0 0 !important;
  text-align: center;
  font-size: 12.5px;
  color: #7b7365;
}
.apc-a4-body {
  display: grid;
  gap: 8px;
}
.apc-a4-section {
  scroll-margin-top: 96px;
  padding: 14px 16px;
  border-radius: 10px;
  border: 1px solid transparent;
  cursor: pointer;
  transition: background-color 0.18s ease, border-color 0.18s ease;
}
.apc-a4-section:hover {
  background: rgba(201, 157, 75, 0.05);
}
.apc-a4-section.focused {
  background: #fbf3df;
  border-color: #dec48a;
}
.apc-a4-sec-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
.apc-a4-sec-head h4 {
  margin: 0;
  font: 700 16px/1.5 "Songti SC", "STSong", "Noto Serif SC", SimSun, serif;
  color: #161f1c;
}
.apc-a4-focus-tag {
  flex: none;
  padding: 2px 8px;
  border-radius: 999px;
  background: #231e15;
  color: #f4d38d;
  font-size: 11px;
  font-weight: 600;
}
.apc-a4-att-divider {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 18px 0 8px;
  color: #7c6742;
  font-size: 12.5px;
  font-weight: 700;
  letter-spacing: 0.12em;
}
.apc-a4-att-divider::before,
.apc-a4-att-divider::after {
  content: "";
  flex: 1;
  height: 1px;
  background: #e2d7be;
}
.apc-a4-text {
  margin: 0;
  font: 400 15px/1.9 "Songti SC", "STSong", "Noto Serif SC", SimSun, serif;
  color: #242d29;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.apc-a4-text mark {
  background: #fde68a;
  color: #1f1706;
  padding: 1px 4px;
  border-radius: 4px;
}
.apc-ref-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 16px;
}
.apc-ref-box summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  cursor: pointer;
  list-style: none;
  font-size: 14px;
  font-weight: 700;
  color: #ffffff;
}
.apc-ref-box summary::-webkit-details-marker { display: none; }
.apc-ref-box summary small { color: #fcd388; font-size: 12px; }
.apc-ref-list {
  margin-top: 12px;
  display: grid;
  gap: 8px;
}
.apc-ref-item {
  text-align: left;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(12, 14, 20, 0.65);
  color: rgba(255, 255, 255, 0.80);
  font-size: 12.5px;
  line-height: 1.55;
  cursor: pointer;
  display: grid;
  gap: 4px;
}
.apc-ref-item:hover {
  border-color: rgba(244, 184, 78, 0.36);
  background: rgba(244, 184, 78, 0.08);
}
.apc-ref-item b { color: #fcd388; }

/* Tab 3: History Records */
.apc-record-list {
  display: grid;
  gap: 12px;
}
.apc-record-card {
  padding: 16px 18px;
  border-radius: 14px;
  background: rgba(12, 14, 20, 0.70);
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-left: 3.5px solid rgba(255, 255, 255, 0.25);
  display: grid;
  gap: 8px;
}
.apc-record-card.emerald { border-left-color: #34d399; }
.apc-record-card.gold { border-left-color: #f5a623; }
.apc-record-card.crimson { border-left-color: #f87171; }
.apc-record-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.apc-record-top h3 { font-size: 15px; font-weight: 700; color: #ffffff; }
.apc-record-top time { font-size: 12px; color: rgba(255, 255, 255, 0.50); font-variant-numeric: tabular-nums; }
.apc-record-card > p { font-size: 13.5px; line-height: 1.6; color: rgba(255, 255, 255, 0.80); white-space: pre-wrap; }
.apc-proof-link {
  color: #86efac;
  font-size: 13.5px;
  font-weight: 600;
  text-decoration: none;
}
.apc-proof-link:hover { text-decoration: underline; }
.apc-past-item {
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  display: grid;
  gap: 4px;
}
.apc-past-item:first-child { padding-top: 0; border-top: 0; }
.apc-past-item h4 { font-size: 13px; color: #fcd388; }

/* ==========================================================================
   BoardUI Clean Obsidian Polish (Zero Box-in-Box, Zero Bent Thick Borders)
   ========================================================================== */
.apc-glass-card {
  background: #111216 !important;
  border: 1px solid rgba(255, 255, 255, 0.075) !important;
  border-radius: 16px !important;
  box-shadow: 0 20px 44px -28px rgba(0, 0, 0, 0.78) !important;
}

/* 交易条件: Seamless 3-Column Split-Hairline Strip (Zero Nested Boxes) */
.apc-facts-grid {
  gap: 0 !important;
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.07);
  background: rgba(255, 255, 255, 0.02);
}
.apc-fact-tile {
  border: 0 !important;
  border-radius: 0 !important;
  background: transparent !important;
  padding: 16px 18px !important;
}
.apc-fact-tile + .apc-fact-tile {
  border-left: 1px solid rgba(255, 255, 255, 0.07) !important;
}

/* 法务复核通过: Clean Understated Band (No Neon Green Box) */
.apc-legal-banner {
  background: rgba(255, 255, 255, 0.025) !important;
  border: 1px solid rgba(255, 255, 255, 0.075) !important;
  border-radius: 12px !important;
  padding: 14px 18px !important;
}

/* AI 待判断风险与缺口: Unified 1px Hairline Accordion List (Zero 8 Floating Boxes) */
.apc-ai-panel {
  border-radius: 12px !important;
  border: 1px solid rgba(255, 255, 255, 0.075) !important;
  background: rgba(255, 255, 255, 0.018) !important;
}
.apc-risk-group {
  gap: 10px !important;
}
.apc-risk-card {
  border-radius: 0 !important;
  border: 0 !important;
  border-top: 1px solid rgba(255, 255, 255, 0.06) !important;
  background: transparent !important;
  margin: 0 !important;
}
.apc-risk-card:first-of-type {
  border-top: 1px solid rgba(255, 255, 255, 0.07) !important;
}
.apc-risk-card > summary {
  padding: 13px 6px !important;
}
.apc-risk-card > summary:hover {
  background: rgba(255, 255, 255, 0.025);
}

/* 原文与附件: Fix dark h2 contrast on reader bar */
.apc-reader-bar h2 {
  color: #ffffff !important;
  font-size: 16.5px !important;
  font-weight: 700 !important;
}
.apc-reader-bar .apc-subtle-tag {
  color: rgba(255, 255, 255, 0.56) !important;
}

/* 原文与附件: Collapsed Reference Drawer */
.apc-ref-drawer {
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.075);
}
.apc-ref-drawer-head {
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 20px;
  cursor: pointer;
  color: rgba(255, 255, 255, 0.86);
  font-size: 13.5px;
  font-weight: 600;
}
.apc-ref-drawer-head::-webkit-details-marker {
  display: none;
}
.apc-ref-drawer-left {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}
.apc-ref-drawer-left small {
  font: 600 11.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.44);
}
.apc-ref-drawer-body {
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  padding: 14px 20px 18px;
  display: grid;
  gap: 12px;
}
.apc-ref-tabs {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px;
  width: fit-content;
  border-radius: 10px;
  background: #0a0b0e;
  border: 1px solid rgba(255, 255, 255, 0.08);
}
.apc-ref-tabs button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 7px;
  border: 0;
  background: transparent;
  color: rgba(255, 255, 255, 0.62);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.apc-ref-tabs button em {
  font-style: normal;
  font: 600 11px/1 ui-monospace, Consolas, monospace;
  opacity: 0.7;
}
.apc-ref-tabs button.on {
  background: rgba(255, 255, 255, 0.11);
  color: #ffffff;
}
.apc-ref-rows {
  display: grid;
  border: 1px solid rgba(255, 255, 255, 0.065);
  border-radius: 12px;
  overflow: hidden;
}
.apc-ref-row {
  display: grid;
  grid-template-columns: 68px minmax(0, 1fr) 18px;
  align-items: start;
  gap: 12px;
  padding: 11px 14px;
  border: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: background 0.15s ease;
}
.apc-ref-row + .apc-ref-row {
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.apc-ref-row:hover {
  background: rgba(255, 255, 255, 0.03);
}
.apc-ref-tag {
  display: inline-flex;
  justify-content: center;
  padding: 3px 7px;
  border-radius: 6px;
  font: 600 11px/1.2 ui-monospace, Consolas, monospace;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.78);
  white-space: nowrap;
}
.apc-ref-tag.gold {
  background: rgba(245, 176, 56, 0.12);
  border-color: rgba(245, 176, 56, 0.28);
  color: #f8d486;
}
.apc-ref-copy {
  font-size: 13px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.78);
}
.apc-ref-go {
  font-size: 12px;
  color: rgba(245, 184, 78, 0.7);
}

/* 处理记录: Balanced 3-Column Milestone Bento */
.apc-history-shell {
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.075);
  box-shadow: 0 22px 48px -28px rgba(0, 0, 0, 0.78);
}
.apc-history-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 16px 22px;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.apc-hist-title-group {
  display: flex;
  align-items: baseline;
  gap: 12px;
  flex-wrap: wrap;
}
.apc-history-head h2 {
  font-size: 16px;
  font-weight: 700;
  color: #ffffff;
}
.apc-flow-pills {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.apc-fp {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.42);
}
.apc-fp i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.22);
}
.apc-fp.done {
  color: #86efac;
}
.apc-fp.done i {
  background: #34d399;
}
.apc-fp.warn {
  color: #fca5a5;
}
.apc-fp.warn i {
  background: #f87171;
}
.apc-fp-line {
  width: 22px;
  height: 1px;
  background: rgba(255, 255, 255, 0.14);
}

.apc-milestone-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.apc-ms-col {
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-height: 168px;
}
.apc-ms-col + .apc-ms-col {
  border-left: 1px solid rgba(255, 255, 255, 0.07);
}
.apc-ms-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.apc-ms-step {
  font: 600 12px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.5);
}
.apc-ms-badge {
  padding: 3px 9px;
  border-radius: 6px;
  font-size: 11.5px;
  font-weight: 600;
}
.apc-ms-badge.emerald {
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.26);
  color: #86efac;
}
.apc-ms-badge.gold {
  background: rgba(245, 176, 56, 0.13);
  border: 1px solid rgba(245, 176, 56, 0.28);
  color: #fde09b;
}
.apc-ms-badge.crimson {
  background: rgba(239, 68, 68, 0.12);
  border: 1px solid rgba(248, 113, 113, 0.26);
  color: #fca5a5;
}
.apc-ms-badge.muted {
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.09);
  color: rgba(255, 255, 255, 0.52);
}
.apc-ms-entry {
  display: grid;
  gap: 8px;
}
.apc-ms-entry + .apc-ms-entry {
  padding-top: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.apc-ms-time {
  font: 500 12px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.45);
}
.apc-ms-text {
  font-size: 13.5px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.84);
}
.apc-ms-empty {
  font-size: 13px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.4);
}
.apc-proof-pill {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  width: fit-content;
  max-width: 100%;
  padding: 7px 12px;
  border-radius: 8px;
  background: rgba(34, 197, 94, 0.1);
  border: 1px solid rgba(52, 211, 153, 0.26);
  color: #86efac;
  font-size: 12.5px;
  font-weight: 600;
  text-decoration: none;
  transition: background 0.16s ease, border-color 0.16s ease;
}
.apc-proof-pill:hover {
  background: rgba(34, 197, 94, 0.18);
  border-color: rgba(52, 211, 153, 0.48);
}

.apc-past-drawer {
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  background: rgba(255, 255, 255, 0.015);
}
.apc-past-drawer > summary {
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 22px;
  font-size: 13px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.72);
  cursor: pointer;
}
.apc-past-drawer > summary::-webkit-details-marker {
  display: none;
}
.apc-past-body {
  padding: 0 22px 18px;
  display: grid;
  gap: 14px;
}
.apc-past-batch {
  border: 1px solid rgba(255, 255, 255, 0.065);
  border-radius: 12px;
  overflow: hidden;
}
.apc-past-batch-head {
  padding: 9px 14px;
  background: rgba(255, 255, 255, 0.025);
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  font-size: 12px;
  font-weight: 600;
  color: #f8d486;
}
.apc-past-rows {
  display: grid;
}
.apc-past-line {
  display: grid;
  grid-template-columns: 64px minmax(0, 1fr);
  align-items: start;
  gap: 12px;
  padding: 10px 14px;
  font-size: 13px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.76);
}
.apc-past-line + .apc-past-line {
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}

@media (max-width: 1020px) {
  .apc-cmd-bar { grid-template-columns: 1fr; }
  .apc-columns { grid-template-columns: 1fr; }
  .apc-decision { position: static; }
  .apc-facts-grid { grid-template-columns: 1fr; }
  .apc-fact-tile + .apc-fact-tile {
    border-left: 0 !important;
    border-top: 1px solid rgba(255, 255, 255, 0.07) !important;
  }
  .apc-milestone-grid { grid-template-columns: 1fr; }
  .apc-ms-col { min-height: 0; }
  .apc-ms-col + .apc-ms-col {
    border-left: 0;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
  }
}
@media (max-width: 640px) {
  .apc-risk-body { padding-left: 14px; }
  .apc-risk-kv { grid-template-columns: 1fr; gap: 2px; }
  .apc-material-select { width: 100%; flex-direction: column; align-items: stretch; }
  .apc-material-select select { min-width: 0; width: 100%; }
}
</style>
