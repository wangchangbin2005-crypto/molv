<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import ApprovalOrbitBackdrop from './ApprovalOrbitBackdrop.vue'
import type { Contract, Job, Obligation } from './types'
import LiveJob from './LiveJob.vue'
import { sourceLabel, stateLabel, taskState } from './fulfillmentState'
import { serviceMessage } from './serviceMessage'

const props = defineProps<{
  contract: Contract
  jobs: Job[]
  initial: string
  busy: boolean
  backLabel: string
  command: (action: string, value?: Record<string, unknown>) => Promise<boolean | undefined>
  upload: (action: 'complete', event: Event, id: string) => Promise<void>
  retry: (job: Job) => Promise<void>
}>()
const emit = defineEmits<{ back: []; refresh: [] }>()
const proofFileName = ref('')
function onProofFileChange(e: Event) {
  const input = e.target as HTMLInputElement | null
  proofFileName.value = input?.files?.[0]?.name || ''
}

const signed = computed(() => props.contract.versions.find(v => v.number === props.contract.signature?.version))
const archived = computed(() => props.contract.status === 'archived')
const openCase = computed(() => props.contract.status === 'signed' && !!signed.value)
const job = computed(() => props.jobs.find(j => j.kind === 'obligations' && j.contract === props.contract.id && j.version === signed.value?.number))
const rows = computed(() => job.value?.result?.extracted)
const checked = ref<number[]>([])
watch(
  () => [job.value?.id, job.value?.status, rows.value?.length].join('/'),
  () => {
    checked.value = rows.value?.map((_, i) => i) ?? []
  },
  { immediate: true },
)
const needsPlan = computed(() => props.contract.agent_intake && !props.contract.manual_plan_checked && !props.contract.agent_obligations_imported)
const pending = computed(() => props.contract.obligations.filter(o => o.status !== 'done').length)
const materials = computed(() => [
  ...(signed.value?.clauses ?? []).map(r => ({ ...r, kind: 'clause' })),
  ...(signed.value?.attachments ?? []).map(r => ({ ...r, kind: 'attachment' })),
])
const section = ref(archived.value ? '归档记录' : '任务计划')
const selected = ref('')
const selectedMaterial = ref('')
const excerpt = ref('')
async function scrollToMaterial(key: string) {
  if (!key) return
  await nextTick()
  const el = document.getElementById('fc-mat-' + key.replace(':', '-'))
  el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}
function jumpMaterial(key: string) {
  selectedMaterial.value = key
  excerpt.value = ''
  void scrollToMaterial(key)
}
function read(kind: string | undefined, id: string, quote: string) {
  const key = (kind || 'clause') + ':' + id
  selectedMaterial.value = key
  excerpt.value = quote
  section.value = '签署材料'
  void scrollToMaterial(key)
}
function quotePos(key: string, text: string) {
  if (!excerpt.value || selectedMaterial.value !== key) return -1
  return text.indexOf(excerpt.value)
}

const task = computed(() => props.contract.obligations.find(i => i.id === selected.value))
const after = ref('')
const confirmedDue = ref('')
const mode = ref('once')
const firstDue = ref('')
const serviceEnd = ref('')
const extraParents = ref<string[]>([])
const offsetDays = ref<number | string>('')
const ticket = ref('')
const received = ref('')
const responded = ref('')
const quickEnable = ref(false)

function suggestedMode(item?: Obligation) {
  if (/每周|按周/.test(item?.kind || '')) return 'weekly'
  if (/工单/.test(item?.kind || '') && /响应|受理/.test(item?.kind || '')) return 'ticket'
  return 'once'
}
watch(
  () => task.value?.id,
  () => {
    const item = task.value
    mode.value = item?.mode || suggestedMode(item)
    firstDue.value = ''
    serviceEnd.value = ''
    extraParents.value = item?.additional_parents || []
    offsetDays.value = item?.offset ?? item?.source.match(/后\s*(\d+)\s*(?:个)?自然日内/)?.[1] ?? ''
    ticket.value = ''
    received.value = ''
    responded.value = ''
  },
)
async function recordTicket() {
  if (!task.value || !received.value || !responded.value) return
  const ok = await props.command('record_ticket', {
    id: task.value.id,
    ticket: ticket.value,
    received: new Date(received.value).toISOString(),
    responded: new Date(responded.value).toISOString(),
  })
  if (ok) {
    ticket.value = ''
    received.value = ''
    responded.value = ''
  }
}

const reason = ref('')
const due = ref('')
watch(
  () => task.value?.id,
  () => {
    after.value = task.value?.after || ''
    confirmedDue.value = task.value?.due || ''
    reason.value = ''
    due.value = ''
  },
)
const taskPanel = ref<HTMLElement | null>(null)
async function selectTask(id: string) {
  section.value = '任务计划'
  selected.value = id
  await nextTick()
  taskPanel.value?.focus({ preventScroll: true })
}
onMounted(() => {
  if (props.contract.obligations.some(x => x.id === props.initial)) {
    void selectTask(props.initial)
  } else if (props.contract.obligations.length) {
    selected.value = props.contract.obligations[0].id
  }
})

function dutyType(kind: string) {
  if (/付款|支付|结算款|尾款|首期款|首款/.test(kind)) return '付款'
  if (/验收|复验|终验|初验|预验|验货/.test(kind)) return '验收'
  if (/交付|交货|部署/.test(kind)) return '交付'
  return kind
}
function eligible(item: Obligation) {
  const required = item.dependency_kind || (item.needs_dependency || (item.after && item.offset != null) ? (dutyType(item.kind) === '付款' ? '验收' : '交付') : '')
  return props.contract.obligations.filter(x => x.id !== item.id && (!required || dutyType(x.kind) === required))
}

const addOpen = ref(false)
const name = ref('')
const materialKey = ref('')
const manualDue = ref('')
const manualAfter = ref('')
const hasInvoiceTask = computed(() => props.contract.obligations.some(o => o.id !== task.value?.id && /票/.test(o.kind) && dutyType(o.kind) !== '验收'))
async function addInvoiceParent() {
  if (!task.value || props.busy) return
  const ok = await props.command('add_obligation', { kind: '收齐发票', source_kind: task.value.source_kind || 'clause', clause: task.value.clause, due: '', after: '' })
  if (ok) {
    const created = props.contract.obligations.at(-1)?.id
    if (created && created !== after.value && !extraParents.value.includes(created)) extraParents.value = [...extraParents.value, created]
  }
}
async function add() {
  const material = materials.value.find(m => m.kind + ':' + m.id === materialKey.value)
  if (!material || !name.value.trim()) return
  const ok = await props.command('add_obligation', {
    kind: name.value.trim(),
    source_kind: material.kind,
    clause: material.id,
    due: manualDue.value,
    after: manualAfter.value,
  })
  if (ok) {
    addOpen.value = false
    name.value = ''
    materialKey.value = ''
    manualDue.value = ''
    manualAfter.value = ''
    selected.value = props.contract.obligations.at(-1)?.id || ''
  }
}

const emptyChecked = computed(() => props.contract.empty_plan?.version === signed.value?.number && !!signed.value)
const confirming = ref(false)
const eventLabels: Record<string, string> = {
  sign: '签署移交',
  import_obligations: '核对 AI 候选义务',
  confirm_empty_plan: '确认无需跟踪义务',
  confirm_manual_plan: '人工核对签署版',
  add_obligation: '手工补录义务',
  activate: '确认履约任务',
  complete: '任务完成',
  return_proof: '验收退回',
  submit_rectification: '提交复验',
  amend_due: '变更期限',
  archive: '合同归档',
  exclude_obligation: '排除候选义务',
}
const events = computed(() => props.contract.events.filter(e => e.event in eventLabels).slice().reverse())
const archivedAt = computed(() => {
  const at = props.contract.events.filter(e => e.event === 'archive').at(-1)?.at
  return at ? new Date(at).toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }) : ''
})
function fileUrl(id: string) {
  return '/api/contracts/' + encodeURIComponent(props.contract.id) + '/proof-files/' + encodeURIComponent(id)
}
const actionOpen = ref('')
watch(selected, () => (actionOpen.value = ''))
async function recordChange(action: string) {
  if (!task.value) return
  const ok = await props.command(action, { id: task.value.id, due: due.value, proof: reason.value })
  if (ok) {
    actionOpen.value = ''
    reason.value = ''
    due.value = ''
  }
}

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
  <ApprovalOrbitBackdrop :motion-enabled="true" :accent="archived ? 'gold' : 'emerald'" />

  <div class="fc-stage" :class="{ 'is-archived': archived }">
    <!-- Unified Single-Row 1288px Command Bar -->
    <header class="fc-cmd-bar">
      <div class="fc-cmd-left">
        <button type="button" class="fc-back-btn" :title="'返回' + backLabel" :aria-label="'返回' + backLabel" @click="emit('back')">
          <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <path d="M10 3.5 5.5 8 10 12.5" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </button>
        <div class="fc-cmd-id">
          <div class="fc-title-row">
            <h1>{{ contract.title }}</h1>
            <span class="fc-status-pill" :class="archived ? 'gold' : 'emerald'">
              <i aria-hidden="true"></i>{{ archived ? '已归档' : '履约中' }}
            </span>
            <span v-if="signed" class="fc-ver-tag">签署版 V{{ signed.number }}</span>
          </div>
          <p class="fc-meta-row">
            <span>{{ contract.party }}</span>
            <em>·</em>
            <code>{{ contract.id }}</code>
            <template v-if="contract.participants?.operator">
              <em>·</em>
              <span>{{ contract.participants.operator }}</span>
            </template>
          </p>
        </div>
      </div>

      <nav class="fc-tabs" aria-label="履约详情">
        <button
          v-for="s in ['任务计划', '签署材料', '归档记录']"
          :key="s"
          type="button"
          :class="{ on: section === s }"
          :aria-current="section === s ? 'page' : undefined"
          @click="section = s"
        >
          {{ s }}
        </button>
      </nav>

      <div class="fc-cmd-right">
        <span class="fc-prog-pill">
          <b>{{ contract.obligations.length - pending }}</b>
          <em>/ {{ contract.obligations.length }} 已完成</em>
        </span>
        <button
          v-if="section === '任务计划' && openCase && contract.obligations.length > 0 && !pending && !needsPlan"
          type="button"
          class="fc-gold-btn"
          @click="section = '归档记录'"
        >
          前往归档 →
        </button>
      </div>
    </header>

    <!-- TAB 1: 任务计划 -->
    <template v-if="section === '任务计划'">
      <!-- AI Candidate Obligations Extraction Panel -->
      <section v-if="openCase && !contract.agent_obligations_imported && (job || needsPlan)" class="fc-shell fc-extract">
        <header class="fc-shell-head">
          <div class="fc-shell-title">
            <h2>签署版义务提取</h2>
            <span class="fc-subtle-tag">AI 辅助核对</span>
          </div>
        </header>
        <div class="fc-shell-body">
          <LiveJob v-if="job && ['running', 'queued'].includes(job.status)" :job="job" compact @finished="emit('refresh')" />
          <template v-else-if="rows && job?.status === 'done'">
            <p class="fc-note">{{ rows.length ? '勾选需要加入任务计划的义务。' : '本次提取没有候选义务，可查阅签署材料并手工补录。' }}</p>
            <p v-if="job?.result?.unresolved" class="fc-warn-note">
              {{ job.result.unresolved }} 项候选建议缺少有效原文编号，请人工核对后按需补录。其余已定位的候选项可正常导入。
            </p>
            <details v-if="rows.length" class="fc-cand-drawer" :open="!contract.obligations.length && rows.length <= 4">
              <summary>
                <span>候选清单 · {{ rows.length }} 项</span>
                <span aria-hidden="true">▾</span>
              </summary>
              <div class="fc-cand-list">
                <div v-for="(r, i) in rows" :key="i" class="fc-cand-row">
                  <div class="fc-cand-top">
                    <label class="fc-check-label"><input type="checkbox" v-model="checked" :value="i" /><span>{{ r.kind }}</span></label>
                    <button type="button" class="fc-cite-btn" @click="read(r.source_kind, r.clause, r.quote)">
                      {{ sourceLabel(r.source_kind, r.clause) }} ↗
                    </button>
                  </div>
                  <p class="fc-cand-quote">{{ r.quote }}</p>
                </div>
              </div>
            </details>
            <div class="fc-extract-foot">
              <label v-if="checked.length" class="fc-check-label">
                <input type="checkbox" v-model="quickEnable" />
                <span>同时启用无需配置期限和前置条件的普通任务</span>
              </label>
              <div class="fc-btn-row">
                <button
                  type="button"
                  class="fc-primary-btn"
                  :disabled="busy"
                  @click="command('import_obligations', { id: job.id, selected: checked, quick_enable: quickEnable })"
                >
                  {{ checked.length ? '确认选中 ' + checked.length + ' 项' : '确认本轮不导入' }}
                </button>
                <button v-if="needsPlan" type="button" class="fc-ghost-btn" @click="section = '签署材料'">转人工核对签署版 →</button>
              </div>
            </div>
          </template>
          <template v-else>
            <p class="fc-note">{{ job?.error ? serviceMessage(job.error) : '暂无可用的提取结果，可手工核对签署材料。' }}</p>
            <p v-if="contract.manual_plan_checked && job?.status === 'failed'" class="fc-note">
              本版已记录人工核对。重试只会重新提取候选义务，核对后可选入计划。
            </p>
            <div class="fc-btn-row">
              <button v-if="job?.status === 'failed'" type="button" class="fc-ghost-btn" :disabled="busy" @click="retry(job)">重试提取</button>
              <button v-if="needsPlan" type="button" class="fc-ghost-btn" @click="section = '签署材料'">转人工核对签署版 →</button>
            </div>
          </template>
        </div>
      </section>

      <!-- 2-Column Split Workspace: Left Task List | Right Task Inspector -->
      <div class="fc-split">
        <section class="fc-shell fc-task-col">
          <header class="fc-shell-head">
            <div class="fc-shell-title">
              <h2>履约任务</h2>
              <span class="fc-count-mini">{{ contract.obligations.length }}</span>
            </div>
            <button v-if="openCase" type="button" class="fc-ghost-btn sm" @click="addOpen = !addOpen">
              {{ addOpen ? '收起表单' : '＋ 补录义务' }}
            </button>
          </header>

          <form v-if="addOpen && openCase" class="fc-form fc-add-form" @submit.prevent="add">
            <label class="fc-field">
              <span>事项名称</span>
              <input v-model="name" required maxlength="100" placeholder="例如：提交月度巡检报告" />
            </label>
            <label class="fc-field">
              <span>签署依据</span>
              <select v-model="materialKey" required>
                <option disabled value="">选择正文或附件</option>
                <option v-for="m in materials" :key="m.kind + m.id" :value="m.kind + ':' + m.id">
                  {{ sourceLabel(m.kind, m.id) }} · {{ m.heading }}
                </option>
              </select>
            </label>
            <div class="fc-form-row">
              <label class="fc-field">
                <span>到期日期（选填）</span>
                <input type="date" v-model="manualDue" />
              </label>
              <label class="fc-field">
                <span>前置任务</span>
                <select v-model="manualAfter">
                  <option value="">无</option>
                  <option v-for="i in contract.obligations" :key="i.id" :value="i.id">
                    {{ i.kind }} · {{ sourceLabel(i.source_kind, i.clause) }}
                  </option>
                </select>
              </label>
            </div>
            <button type="submit" class="fc-primary-btn" :disabled="busy">保存候选义务</button>
          </form>

          <div v-if="contract.obligations.length" class="fc-task-list">
            <button
              v-for="i in contract.obligations"
              :key="i.id"
              type="button"
              class="fc-task-item"
              :class="{ on: selected === i.id }"
              :aria-pressed="selected === i.id"
              @click="selectTask(i.id)"
            >
              <div class="fc-task-copy">
                <strong>{{ i.kind }}</strong>
                <small>
                  {{ sourceLabel(i.source_kind, i.clause) }}
                  <template v-if="i.deadline || i.due"> · {{ i.deadline || i.due }} 到期</template>
                </small>
              </div>
              <span class="fc-status-pill" :class="stateTone(taskState(i))">
                <i aria-hidden="true"></i>{{ stateLabel[taskState(i)] }}
              </span>
            </button>
          </div>
          <p v-else class="fc-empty">尚无履约任务{{ archived ? '。' : '，可核对 AI 提取结果或手工补录。' }}</p>
        </section>

        <!-- Right Selected Task Inspector -->
        <section v-if="task" :key="task.id" ref="taskPanel" tabindex="-1" class="fc-shell fc-inspector">
          <header class="fc-shell-head">
            <div class="fc-shell-title">
              <h2>{{ task.kind }}</h2>
              <span class="fc-status-pill" :class="stateTone(taskState(task))">
                <i aria-hidden="true"></i>{{ stateLabel[taskState(task)] }}
              </span>
            </div>
            <button type="button" class="fc-cite-btn" @click="read(task.source_kind, task.clause, task.source)">
              {{ sourceLabel(task.source_kind, task.clause) }} ↗
            </button>
          </header>

          <div class="fc-shell-body">
            <blockquote class="fc-quote">{{ task.source }}</blockquote>

            <div
              v-if="task.amount || task.after || task.additional_parents?.length || task.service_end || task.deadline || task.due || task.offset != null"
              class="fc-meta-chips"
            >
              <span v-if="task.amount" class="fc-meta-chip">金额 <b>¥{{ task.amount }}</b></span>
              <span v-if="task.deadline || task.due" class="fc-meta-chip">到期 <b>{{ task.deadline || task.due }}</b></span>
              <span v-else-if="task.offset != null" class="fc-meta-chip">期限 <b>前置后 {{ task.offset }} 日内</b></span>
              <span v-if="task.service_end" class="fc-meta-chip">服务截止 <b>{{ task.service_end }}</b></span>
              <button v-if="task.after" type="button" class="fc-meta-chip link" @click="selectTask(task.after)">
                前置：{{ contract.obligations.find(i => i.id === task?.after)?.kind || '查看' }} ↗
              </button>
              <span v-if="task.additional_parents?.length" class="fc-meta-chip">
                共同前提：{{ task.additional_parents.map(id => contract.obligations.find(o => o.id === id)?.kind).join('、') }}
              </span>
            </div>

            <details v-if="task.amount_source && task.amount_source !== task.source" class="fc-sub-drawer">
              <summary>查看金额依据</summary>
              <blockquote class="fc-quote">{{ task.amount_source }}</blockquote>
            </details>

            <!-- Candidate Activation Form -->
            <form
              v-if="openCase && task.status === 'candidate'"
              class="fc-form fc-action-box"
              @submit.prevent="
                command('activate', {
                  id: task.id,
                  after,
                  additional_parents: after ? extraParents.filter(x => x !== after) : [],
                  offset_days: after && offsetDays !== '' ? Number(offsetDays) : null,
                  due: after && offsetDays !== '' ? '' : confirmedDue,
                  mode,
                  first_due: firstDue,
                  service_end: serviceEnd,
                })
              "
            >
              <div class="fc-form-row">
                <label class="fc-field">
                  <span>办理方式</span>
                  <select v-model="mode">
                    <option value="once">一次性办理</option>
                    <option value="weekly">每周巡检</option>
                    <option value="ticket">按工单跟踪</option>
                  </select>
                </label>
                <label v-if="mode === 'once' && task.offset == null && !task.history.some(h => h.event === '补充协议变更期限')" class="fc-field">
                  <span>原文约定的到期日期（选填）</span>
                  <input type="date" v-model="confirmedDue" />
                </label>
              </div>
              <div v-if="mode !== 'once'" class="fc-form-row">
                <label v-if="mode === 'weekly'" class="fc-field">
                  <span>首期巡检日</span>
                  <input required type="date" v-model="firstDue" />
                </label>
                <label class="fc-field">
                  <span>服务结束日</span>
                  <input required type="date" v-model="serviceEnd" :min="mode === 'weekly' ? firstDue : undefined" />
                </label>
              </div>
              <label class="fc-field">
                <span>主要前置任务</span>
                <select v-model="after" :required="task.needs_dependency || task.receipt_terms">
                  <option value="">{{ task.needs_dependency || task.receipt_terms ? '请选择约定的前置任务（如验收）' : '无前置任务' }}</option>
                  <option v-for="x in eligible(task)" :key="x.id" :value="x.id">
                    {{ x.kind }} · {{ sourceLabel(x.source_kind, x.clause) }}
                  </option>
                </select>
              </label>
              <p v-if="task.receipt_terms" class="fc-note">付款需同时关联验收与收票，取两者较晚日期起算。缺少前置任务可先补录。</p>
              <details v-if="after || task.receipt_terms" class="fc-sub-drawer" :open="task.receipt_terms">
                <summary>共同前提与起算日</summary>
                <div class="fc-sub-body">
                  <p v-if="task.receipt_terms && !after" class="fc-note">
                    请先在上方「主要前置任务」选择验收（或收票）任务，再在此勾选另一项共同前提。
                  </p>
                  <template v-else>
                    <div v-if="task.receipt_terms && !hasInvoiceTask" class="fc-invoice-box">
                      <span>当前任务清单里还没有「收票/发票」类任务，无法满足收票前提。</span>
                      <button type="button" class="fc-ghost-btn sm" :disabled="busy" @click="addInvoiceParent">
                        ＋ 一键补录「收齐发票」前提任务
                      </button>
                    </div>
                    <div class="fc-parent-checks">
                      <label v-for="x in contract.obligations.filter(o => o.id !== task?.id && o.id !== after)" :key="x.id" class="fc-check-label">
                        <input type="checkbox" v-model="extraParents" :value="x.id" />
                        <span>{{ x.kind }}</span>
                      </label>
                    </div>
                    <label class="fc-field">
                      <span>全部前提完成后多少自然日到期（选填）</span>
                      <input type="number" min="0" max="3650" v-model="offsetDays" />
                    </label>
                  </template>
                </div>
              </details>
              <p v-if="(task.needs_dependency || task.receipt_terms) && !eligible(task).length" class="fc-warn-note">
                请先补录{{ dutyType(task.kind) === '付款' ? '验收' : '交付' }}义务。
              </p>
              <p v-else-if="task.receipt_terms && (!after || !extraParents.length)" class="fc-warn-note">
                请先选择「主要前置任务」并勾选至少一项「共同前提」（需同时包含验收与收票）后启用。
              </p>
              <button
                type="submit"
                class="fc-primary-btn"
                :disabled="busy || ((task.needs_dependency || task.receipt_terms) && !after) || (task.receipt_terms && !extraParents.length)"
              >
                确认并启用任务
              </button>
            </form>

            <p v-if="taskState(task) === 'blocked'" class="fc-note">前置任务完成后，此项自动转为待办理。</p>

            <!-- Ticket Response Recorder -->
            <form
              v-if="openCase && task.mode === 'ticket' && ['ready', 'overdue'].includes(taskState(task))"
              class="fc-form fc-action-box"
              @submit.prevent="recordTicket"
            >
              <label class="fc-field"><span>工单编号</span><input required maxlength="120" v-model="ticket" /></label>
              <div class="fc-form-row">
                <label class="fc-field"><span>收到工单</span><input type="datetime-local" required v-model="received" /></label>
                <label class="fc-field"><span>实际响应</span><input type="datetime-local" required v-model="responded" /></label>
              </div>
              <button type="submit" class="fc-ghost-btn" :disabled="busy">登记本次响应</button>
            </form>

            <!-- Complete / Upload Proof Form -->
            <form
              v-if="openCase && ['ready', 'overdue', 'rechecking'].includes(taskState(task))"
              class="fc-form fc-action-box"
              @submit.prevent="upload('complete', $event, task.id)"
            >
              <label class="fc-field">
                <span>完成凭证（选填）</span>
                <div class="fc-file-picker">
                  <input type="file" name="proof" class="fc-file-hidden" @change="onProofFileChange" />
                  <span class="fc-file-btn">选择文件</span>
                  <span class="fc-file-name">{{ proofFileName || '未选择文件' }}</span>
                </div>
              </label>
              <button type="submit" class="fc-primary-btn" :disabled="busy">
                {{ task.status === 'rechecking' ? '复验通过' : task.mode === 'weekly' ? '完成本期巡检' : task.mode === 'ticket' ? '结束工单跟踪' : '确认完成' }}
              </button>
            </form>

            <!-- Secondary Tools -->
            <template v-if="openCase && task.status !== 'done'">
              <p v-if="task.status === 'rectifying' || task.status === 'rechecking'" class="fc-warn-note">
                {{ task.status === 'rectifying' ? '本项验收已退回，登记整改结果后可提交复验。' : '整改已提交，请核对本次交付后确认复验结果。' }}
              </p>
              <div class="fc-tools-row">
                <button v-if="task.status === 'rectifying'" type="button" class="fc-ghost-btn" @click="actionOpen = 'submit_rectification'">
                  登记整改并提交复验
                </button>
                <button v-if="!task.mode || task.mode === 'once'" type="button" class="fc-ghost-btn sm" @click="actionOpen = 'amend_due'">
                  变更期限
                </button>
                <button
                  v-if="dutyType(task.kind) === '验收' && ['ready', 'overdue', 'rechecking'].includes(taskState(task))"
                  type="button"
                  class="fc-ghost-btn sm"
                  @click="actionOpen = 'return_proof'"
                >
                  登记验收退回
                </button>
                <button v-if="task.status === 'candidate'" type="button" class="fc-ghost-btn sm" @click="actionOpen = 'exclude_obligation'">
                  排除候选
                </button>
              </div>
              <form v-if="actionOpen" class="fc-form fc-action-box" @submit.prevent="recordChange(actionOpen)">
                <label v-if="actionOpen === 'amend_due'" class="fc-field">
                  <span>新到期日期</span>
                  <input type="date" v-model="due" required />
                </label>
                <label class="fc-field">
                  <span>{{ actionOpen === 'amend_due' ? '补充协议编号与条款' : actionOpen === 'return_proof' ? '退回原因' : actionOpen === 'submit_rectification' ? '整改说明' : '排除原因' }}</span>
                  <input v-model="reason" required maxlength="500" />
                </label>
                <div class="fc-btn-row">
                  <button type="submit" class="fc-primary-btn sm" :disabled="busy || !reason.trim()">保存记录</button>
                  <button type="button" class="fc-ghost-btn sm" @click="actionOpen = ''">取消</button>
                </div>
              </form>
            </template>

            <div v-if="task.proof" class="fc-proof-bar">
              <span>完成凭证</span>
              <a v-if="task.proof_id" :href="fileUrl(task.proof_id)">{{ task.proof }} ↓</a>
              <span v-else>{{ task.proof }}</span>
            </div>

            <details v-if="task.history.length" class="fc-sub-drawer">
              <summary>办理记录 · {{ task.history.length }}</summary>
              <div class="fc-hist-rows">
                <p v-for="(h, i) in task.history" :key="i">
                  <time>{{ h.at.slice(0, 10) }}</time>
                  <span>{{ h.event }} {{ h.period || '' }} · {{ h.proof }}</span>
                  <a v-if="h.proof_id" :href="fileUrl(h.proof_id)">查看凭证 ↓</a>
                  <span v-if="h.minutes != null"> · {{ h.minutes }} 分钟（{{ new Date(h.received!).toLocaleString() }} 至 {{ new Date(h.responded!).toLocaleString() }}）</span>
                  <span v-if="h.new_due"> · {{ h.old_due || '待定' }} → {{ h.new_due }}</span>
                </p>
              </div>
            </details>
          </div>
        </section>

        <section v-else class="fc-shell fc-inspector-empty">
          <p>请从左侧选择一项履约任务查看详情与办理操作。</p>
        </section>
      </div>
    </template>

    <!-- TAB 2: 签署材料 (Full Continuous Warm Ivory A4 Contract + Clause Anchor Jump) -->
    <section v-else-if="section === '签署材料'" class="fc-reader-stage">
      <div class="fc-shell fc-reader-bar">
        <div class="fc-reader-left">
          <h2>签署材料 · V{{ signed?.number }}</h2>
          <a v-if="contract.signature?.proof_id" class="fc-proof-pill" :href="fileUrl(contract.signature.proof_id)">
            签署凭证：{{ contract.signature.proof }} ↓
          </a>
          <span v-else-if="contract.signature" class="fc-subtle-tag">签署凭证：{{ contract.signature.proof }}</span>
        </div>
        <div class="fc-reader-right">
          <label class="fc-mat-select">
            <span>定位条款</span>
            <select :value="selectedMaterial" @change="jumpMaterial(($event.target as HTMLSelectElement).value)">
              <option value="">全文总览（共 {{ materials.length }} 项）</option>
              <option v-for="m in materials" :key="m.kind + m.id" :value="m.kind + ':' + m.id">
                {{ sourceLabel(m.kind, m.id) }} · {{ m.heading }}
              </option>
            </select>
          </label>
          <button v-if="openCase && needsPlan" type="button" class="fc-primary-btn sm" :disabled="busy" @click="command('confirm_manual_plan', { version: signed?.number })">
            确认已人工核对
          </button>
        </div>
      </div>

      <article v-if="signed" class="fc-a4-paper">
        <div class="fc-a4-top">
          <span>合同编号：{{ contract.id }}</span>
          <span>签署版 V{{ signed.number }}</span>
        </div>

        <h1 class="fc-a4-doc-title">{{ contract.title }}</h1>
        <p class="fc-a4-doc-sub">相对方：{{ contract.party }}</p>
        <div class="fc-a4-rule"></div>

        <div class="fc-a4-body">
          <section
            v-for="c in signed.clauses"
            :key="'clause-' + c.id"
            :id="'fc-mat-clause-' + c.id"
            class="fc-a4-clause"
            :class="{ active: selectedMaterial === 'clause:' + c.id }"
          >
            <h3><span v-if="c.id !== '0'">第 {{ c.id }} 条　</span>{{ c.heading }}</h3>
            <p v-if="quotePos('clause:' + c.id, c.text) >= 0" class="fc-a4-text">
              {{ c.text.slice(0, quotePos('clause:' + c.id, c.text)) }}<mark>{{ excerpt }}</mark>{{ c.text.slice(quotePos('clause:' + c.id, c.text) + excerpt.length) }}
            </p>
            <p v-else class="fc-a4-text">{{ c.text }}</p>
          </section>
        </div>

        <div v-if="signed.attachments.length" class="fc-a4-attach">
          <div class="fc-a4-attach-sep"><span>合 同 附 件</span></div>
          <section
            v-for="a in signed.attachments"
            :key="'attachment-' + a.id"
            :id="'fc-mat-attachment-' + a.id"
            class="fc-a4-clause"
            :class="{ active: selectedMaterial === 'attachment:' + a.id }"
          >
            <h3>附件 {{ a.id }}　{{ a.heading }}</h3>
            <p v-if="quotePos('attachment:' + a.id, a.text) >= 0" class="fc-a4-text">
              {{ a.text.slice(0, quotePos('attachment:' + a.id, a.text)) }}<mark>{{ excerpt }}</mark>{{ a.text.slice(quotePos('attachment:' + a.id, a.text) + excerpt.length) }}
            </p>
            <p v-else class="fc-a4-text">{{ a.text }}</p>
          </section>
        </div>

        <div class="fc-a4-sign-note">（以下无正文，为本合同正式签署版本留存文本）</div>
      </article>
      <div v-else class="fc-shell fc-empty">暂未找到可查阅的签署版本材料。</div>
    </section>

    <!-- TAB 3: 归档记录 (BoardUI 3-Cell Non-Redundant Summary + Unified Hairline Timeline) -->
    <section v-else class="fc-archive-stage">
      <div class="fc-shell">
        <header class="fc-shell-head">
          <div class="fc-shell-title">
            <h2>{{ archived ? '履约归档记录' : '归档核对' }}</h2>
            <span v-if="!archived" class="fc-status-pill" :class="pending ? 'amber' : 'emerald'">
              <i aria-hidden="true"></i>{{ pending ? pending + ' 项未完成' : '可办理归档' }}
            </span>
          </div>
        </header>

        <!-- 3-Column Split-Hairline Summary Strip (Zero Duplication with Command Bar) -->
        <div class="fc-kpi-3">
          <div class="fc-kpi-item">
            <span>{{ archived ? '归档时间' : '归档状态' }}</span>
            <b class="sm">{{ archived ? archivedAt || '已归档' : pending ? '尚有待办任务' : '可办理归档' }}</b>
          </div>
          <div class="fc-kpi-item">
            <span>已传完成凭证</span>
            <b>{{ contract.obligations.filter(i => i.proof).length }} <small>/ {{ contract.obligations.length }} 项</small></b>
          </div>
          <div class="fc-kpi-item">
            <span>签署凭证原件</span>
            <a v-if="contract.signature?.proof_id" class="fc-proof-pill" :href="fileUrl(contract.signature.proof_id)">
              {{ contract.signature.proof }} ↓
            </a>
            <b v-else class="sm">{{ contract.signature?.proof || '暂无记录' }}</b>
          </div>
        </div>

        <!-- Archive Action / Confirmation Band -->
        <div v-if="openCase && !contract.obligations.length && !emptyChecked" class="fc-confirm-band">
          <p>任务清单为空。请核对签署材料，确认是否仍有交付、验收或付款义务。</p>
          <button type="button" class="fc-ghost-btn" :disabled="busy" @click="command('confirm_empty_plan', { version: signed?.number })">
            我已核对，本版确无待跟踪义务
          </button>
        </div>
        <div v-else-if="openCase && (needsPlan || pending)" class="fc-confirm-band muted">
          <p>{{ needsPlan ? '尚需核对签署版义务。' : '' }}{{ pending ? '请完成剩余任务后归档。' : '' }}</p>
        </div>
        <div v-else-if="openCase" class="fc-confirm-band">
          <template v-if="!confirming">
            <p>所有履约任务均已闭环，可正式办理合同归档。</p>
            <button type="button" class="fc-gold-btn" @click="confirming = true">办理归档</button>
          </template>
          <template v-else>
            <p>归档后，签署材料、任务和凭证将转为只读。</p>
            <div class="fc-btn-row">
              <button type="button" class="fc-gold-btn" :disabled="busy" @click="command('archive')">确认归档 V{{ signed?.number }}</button>
              <button type="button" class="fc-ghost-btn sm" @click="confirming = false">取消</button>
            </div>
          </template>
        </div>

        <!-- Proof Files List -->
        <div v-if="contract.obligations.some(i => i.proof)" class="fc-section-block">
          <h3>完成凭证清单</h3>
          <div class="fc-proof-list">
            <div v-for="i in contract.obligations.filter(i => i.proof)" :key="i.id" class="fc-proof-row">
              <strong>{{ i.kind }}</strong>
              <a v-if="i.proof_id" :href="fileUrl(i.proof_id)">{{ i.proof }} ↓</a>
              <span v-else>{{ i.proof }}</span>
            </div>
          </div>
        </div>

        <!-- Unified Hairline Handling Timeline -->
        <div class="fc-section-block">
          <h3>办理时间线</h3>
          <ol v-if="events.length" class="fc-timeline">
            <li v-for="(e, i) in events" :key="i">
              <div class="fc-tl-left">
                <strong>{{ eventLabels[e.event] }}</strong>
                <span v-if="e.name">{{ e.name }}</span>
              </div>
              <time :datetime="e.at">{{ new Date(e.at).toLocaleString('zh-CN') }}</time>
            </li>
          </ol>
          <p v-else class="fc-note">暂无办理记录。</p>
        </div>

        <div v-if="contract.excluded_obligations?.length" class="fc-section-block">
          <h3>已排除候选项</h3>
          <p v-for="x in contract.excluded_obligations" :key="x.id" class="fc-note">已排除 · {{ x.kind }} · {{ x.reason }}</p>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.fc-stage {
  position: relative;
  z-index: 1;
  max-width: 1288px;
  margin: 0 auto;
  display: grid;
  gap: 18px;
  color: #f4f5f7;
  padding-bottom: 40px;
}
.fc-stage h1,
.fc-stage h2,
.fc-stage h3,
.fc-stage p,
.fc-stage ol,
.fc-stage blockquote {
  margin: 0;
}

/* Unified Single-Row 1288px Command Bar */
.fc-cmd-bar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 18px;
  padding: 14px 20px;
  border-radius: 16px;
  background: rgba(17, 18, 22, 0.88);
  border: 1px solid rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(18px);
}
.fc-cmd-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.fc-back-btn {
  width: 34px;
  height: 34px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.045);
  color: rgba(255, 255, 255, 0.82);
  display: grid;
  place-items: center;
  cursor: pointer;
  flex-shrink: 0;
  transition: background 0.16s ease, border-color 0.16s ease, color 0.16s ease;
}
.fc-back-btn:hover {
  border-color: rgba(52, 211, 153, 0.45);
  background: rgba(52, 211, 153, 0.14);
  color: #6ee7b7;
}
.fc-cmd-id {
  display: grid;
  gap: 4px;
  min-width: 0;
}
.fc-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  min-width: 0;
  overflow: hidden;
}
.fc-title-row h1 {
  font-size: 17px;
  font-weight: 700;
  color: #ffffff;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.fc-meta-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.48);
  flex-wrap: wrap;
}
.fc-meta-row em {
  font-style: normal;
  opacity: 0.45;
}
.fc-meta-row code {
  font: 11.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.36);
}
.fc-ver-tag {
  padding: 2px 8px;
  border-radius: 6px;
  font: 600 11px/1.3 ui-monospace, Consolas, monospace;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.11);
  color: rgba(255, 255, 255, 0.8);
}

.fc-tabs {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px;
  margin-left: auto;
  flex-shrink: 0;
  border-radius: 999px;
  background: #0a0b0e;
  border: 1px solid rgba(255, 255, 255, 0.09);
}
.fc-tabs button {
  padding: 6px 14px;
  border-radius: 999px;
  border: 0;
  background: transparent;
  color: rgba(255, 255, 255, 0.64);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, color 0.16s ease;
}
.fc-tabs button:hover {
  color: #ffffff;
}
.fc-tabs button.on {
  background: rgba(52, 211, 153, 0.16);
  color: #86efac;
  box-shadow: inset 0 0 0 1px rgba(52, 211, 153, 0.34);
}

.fc-cmd-right {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}
.fc-prog-pill {
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
  padding: 5px 12px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.045);
  border: 1px solid rgba(255, 255, 255, 0.09);
  font-size: 12px;
}
.fc-prog-pill b {
  font: 700 13.5px/1 ui-monospace, Consolas, monospace;
  color: #6ee7b7;
}
.fc-prog-pill em {
  font-style: normal;
  color: rgba(255, 255, 255, 0.5);
}

/* Shared BoardUI Shell */
.fc-shell {
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.08);
  box-shadow: 0 22px 48px -28px rgba(0, 0, 0, 0.78);
}
.fc-shell-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 20px;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.fc-shell-title {
  display: flex;
  align-items: center;
  gap: 10px;
}
.fc-shell-head h2 {
  font-size: 15.5px;
  font-weight: 700;
  color: #ffffff;
}
.fc-count-mini {
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.06);
  font: 700 11.5px/1.2 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.72);
}
.fc-subtle-tag {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.46);
}
.fc-shell-body {
  padding: 18px 20px;
  display: grid;
  gap: 14px;
}

/* Status Pills */
.fc-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 9px;
  border-radius: 6px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
}
.fc-status-pill i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
}
.fc-status-pill.emerald,
.fc-status-pill.done {
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.26);
  color: #86efac;
}
.fc-status-pill.emerald i,
.fc-status-pill.done i { background: #34d399; }
.fc-status-pill.gold {
  background: rgba(245, 176, 56, 0.12);
  border: 1px solid rgba(245, 176, 56, 0.28);
  color: #fde09b;
}
.fc-status-pill.gold i { background: #f5b038; }
.fc-status-pill.amber {
  background: rgba(251, 146, 60, 0.12);
  border: 1px solid rgba(251, 146, 60, 0.28);
  color: #fdba74;
}
.fc-status-pill.amber i { background: #fb923c; }
.fc-status-pill.crimson {
  background: rgba(239, 68, 68, 0.13);
  border: 1px solid rgba(248, 113, 113, 0.3);
  color: #fca5a5;
}
.fc-status-pill.crimson i { background: #f87171; }
.fc-status-pill.muted {
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.62);
}
.fc-status-pill.muted i { background: rgba(255, 255, 255, 0.42); }

/* Buttons */
.fc-primary-btn {
  padding: 9px 18px;
  border-radius: 9px;
  border: 1px solid rgba(110, 231, 183, 0.38);
  background: linear-gradient(135deg, #34d399 0%, #10b981 100%);
  color: #062118;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  width: fit-content;
  transition: filter 0.16s ease;
}
.fc-primary-btn.sm {
  padding: 6px 14px;
  font-size: 12.5px;
}
.fc-primary-btn:hover:not(:disabled) {
  filter: brightness(1.07);
}
.fc-primary-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.fc-gold-btn {
  padding: 7px 16px;
  border-radius: 999px;
  border: 1px solid rgba(255, 232, 178, 0.4);
  background: linear-gradient(135deg, #f8c85c 0%, #e08d16 100%);
  color: #161005;
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
}
.fc-ghost-btn {
  padding: 8px 14px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.045);
  color: rgba(255, 255, 255, 0.86);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}
.fc-ghost-btn.sm {
  padding: 5px 12px;
  font-size: 12px;
}
.fc-ghost-btn:hover:not(:disabled) {
  border-color: rgba(52, 211, 153, 0.42);
  background: rgba(52, 211, 153, 0.12);
  color: #6ee7b7;
}
.fc-cite-btn {
  padding: 4px 10px;
  border-radius: 7px;
  border: 1px solid rgba(245, 184, 78, 0.28);
  background: rgba(245, 176, 56, 0.09);
  color: #f8d486;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.fc-btn-row,
.fc-tools-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

/* 2-Column Split Workspace */
.fc-split {
  display: grid;
  grid-template-columns: minmax(320px, 0.92fr) minmax(0, 1.35fr);
  gap: 18px;
  align-items: start;
}
.fc-task-list {
  display: grid;
}
.fc-task-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  border: 0;
  border-left: 2.5px solid transparent;
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: background 0.15s ease;
}
.fc-task-item + .fc-task-item {
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.fc-task-item:hover {
  background: rgba(255, 255, 255, 0.028);
}
.fc-task-item.on {
  background: rgba(52, 211, 153, 0.07);
  border-left-color: #34d399;
}
.fc-task-copy {
  display: grid;
  gap: 4px;
  min-width: 0;
}
.fc-task-copy strong {
  font-size: 14px;
  font-weight: 600;
  color: #ffffff;
}
.fc-task-copy small {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.48);
}

.fc-inspector {
  position: sticky;
  top: 82px;
}
.fc-inspector-empty {
  padding: 56px 24px;
  text-align: center;
  color: rgba(255, 255, 255, 0.46);
  font-size: 13.5px;
}
.fc-quote {
  padding: 13px 16px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.07);
  font-size: 13.5px;
  line-height: 1.65;
  color: rgba(255, 255, 255, 0.84);
}
.fc-meta-chips {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.fc-meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 8px;
  background: #16171d;
  border: 1px solid rgba(255, 255, 255, 0.075);
  font-size: 12px;
  color: rgba(255, 255, 255, 0.6);
}
.fc-meta-chip b {
  color: #ffffff;
  font-weight: 600;
}
.fc-meta-chip.link {
  color: #6ee7b7;
  border-color: rgba(52, 211, 153, 0.28);
  cursor: pointer;
}

/* Dark Obsidian Forms */
.fc-form {
  display: grid;
  gap: 12px;
}
.fc-add-form {
  padding: 16px 18px;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.fc-action-box {
  padding: 15px 16px;
  border-radius: 12px;
  background: #15171d;
  border: 1px solid rgba(255, 255, 255, 0.07);
}
.fc-form-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.fc-field {
  display: grid;
  gap: 6px;
}
.fc-field span {
  font-size: 12px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.62);
}
.fc-field input,
.fc-field select {
  width: 100%;
  box-sizing: border-box;
  padding: 8px 12px !important;
  border-radius: 9px !important;
  border: 1px solid rgba(255, 255, 255, 0.12) !important;
  background: #0c0d11 !important;
  color: #ffffff !important;
  font-size: 13px !important;
  outline: none;
}
.fc-field input:focus,
.fc-field select:focus {
  border-color: rgba(52, 211, 153, 0.5) !important;
}
.fc-field input[type='file'] {
  padding: 6px 10px !important;
  color: rgba(255, 255, 255, 0.72) !important;
}
.fc-field input[type='file']::file-selector-button {
  margin-right: 12px;
  padding: 5px 12px;
  border-radius: 7px;
  border: 1px solid rgba(52, 211, 153, 0.34);
  background: rgba(52, 211, 153, 0.14);
  color: #6ee7b7;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.fc-field input[type='file']::file-selector-button:hover {
  background: rgba(52, 211, 153, 0.22);
}
.fc-check-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.84);
  cursor: pointer;
}
.fc-note {
  font-size: 13px;
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.64);
}
.fc-warn-note {
  font-size: 12.5px;
  line-height: 1.55;
  color: #fdba74;
}

/* Candidate Extraction & Sub-Drawers */
.fc-cand-drawer,
.fc-sub-drawer {
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.075);
  background: rgba(255, 255, 255, 0.02);
  overflow: hidden;
}
.fc-cand-drawer > summary,
.fc-sub-drawer > summary {
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  font-size: 12.5px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.8);
  cursor: pointer;
}
.fc-cand-list {
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}
.fc-cand-row {
  padding: 12px 14px;
  display: grid;
  gap: 6px;
}
.fc-cand-row + .fc-cand-row {
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.fc-cand-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.fc-cand-quote {
  font-size: 12.5px;
  line-height: 1.55;
  color: rgba(255, 255, 255, 0.58);
}
.fc-extract-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
}
.fc-sub-body {
  padding: 12px 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  display: grid;
  gap: 10px;
}
.fc-invoice-box {
  display: grid;
  gap: 8px;
  font-size: 12.5px;
  color: #fdba74;
}
.fc-parent-checks {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 16px;
}
.fc-proof-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  border-radius: 10px;
  background: rgba(34, 197, 94, 0.09);
  border: 1px solid rgba(52, 211, 153, 0.24);
  font-size: 13px;
}
.fc-proof-bar a {
  color: #86efac;
  font-weight: 600;
  text-decoration: none;
}
.fc-hist-rows {
  padding: 10px 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  display: grid;
  gap: 8px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.72);
}
.fc-hist-rows time {
  font: 600 11.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.45);
  margin-right: 8px;
}
.fc-hist-rows a {
  color: #6ee7b7;
  margin-left: 6px;
}
.fc-empty {
  padding: 40px 20px;
  text-align: center;
  font-size: 13.5px;
  color: rgba(255, 255, 255, 0.48);
}

/* TAB 2: Formal Warm Ivory A4 Reading Surface */
.fc-reader-stage {
  display: grid;
  gap: 18px;
}
.fc-reader-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 14px 20px;
}
.fc-reader-left {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.fc-reader-left h2 {
  font-size: 16px;
  font-weight: 700;
  color: #ffffff;
}
.fc-proof-pill {
  display: inline-flex;
  align-items: center;
  padding: 4px 11px;
  border-radius: 8px;
  background: rgba(34, 197, 94, 0.11);
  border: 1px solid rgba(52, 211, 153, 0.26);
  color: #86efac;
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
}
.fc-reader-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.fc-mat-select {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.6);
}
.fc-mat-select select {
  padding: 6px 12px !important;
  border-radius: 9px !important;
  border: 1px solid rgba(255, 255, 255, 0.12) !important;
  background: #0c0d11 !important;
  color: #ffffff !important;
  font-size: 13px !important;
}
.fc-a4-paper {
  max-width: 860px;
  width: 100%;
  margin: 0 auto;
  padding: clamp(28px, 4vw, 48px) clamp(26px, 4.5vw, 56px);
  border-radius: 14px;
  background: linear-gradient(180deg, #fffefb 0%, #f8f5ec 100%);
  color: #1c2420;
  box-shadow: 0 28px 64px -26px rgba(0, 0, 0, 0.85);
}
.fc-a4-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 14px;
  margin-bottom: 24px;
  border-bottom: 1px solid #e2dccd;
  font: 500 12px/1 ui-monospace, Consolas, monospace;
  color: #6b726c;
}
.fc-a4-doc-title {
  text-align: center;
  font: 700 26px/1.4 "Songti SC", SimSun, serif;
  color: #14201a;
  margin-bottom: 8px;
}
.fc-a4-doc-sub {
  text-align: center;
  font-size: 13.5px;
  color: #5b665f;
  margin-bottom: 22px;
}
.fc-a4-rule {
  height: 2px;
  background: linear-gradient(90deg, transparent, #cfc6b2 20%, #cfc6b2 80%, transparent);
  margin-bottom: 26px;
}
.fc-a4-body {
  display: grid;
  gap: 20px;
}
.fc-a4-clause {
  padding: 12px 16px;
  margin: 0 -16px;
  border-radius: 8px;
  border-left: 3px solid transparent;
  transition: background 0.2s ease, border-color 0.2s ease;
}
.fc-a4-clause.active {
  background: rgba(245, 176, 56, 0.12);
  border-left-color: #d98212;
}
.fc-a4-paper h3 {
  font: 700 16.5px/1.45 "Songti SC", SimSun, serif;
  color: #15211b;
  margin-bottom: 8px;
}
.fc-a4-text {
  font-size: 14.5px;
  line-height: 1.9;
  color: #26312b;
  white-space: pre-wrap;
}
.fc-a4-text mark {
  background: #fde68a;
  color: #1a1203;
  padding: 1px 3px;
  border-radius: 3px;
}
.fc-a4-attach {
  margin-top: 32px;
  display: grid;
  gap: 20px;
}
.fc-a4-attach-sep {
  display: flex;
  align-items: center;
  gap: 14px;
  font: 700 13px/1 "Songti SC", SimSun, serif;
  letter-spacing: 0.25em;
  color: #7c7462;
}
.fc-a4-attach-sep::before,
.fc-a4-attach-sep::after {
  content: '';
  flex: 1;
  height: 1px;
  background: #ded7c6;
}
.fc-a4-sign-note {
  margin-top: 34px;
  padding-top: 18px;
  border-top: 1px dashed #d8d1c0;
  text-align: center;
  font-size: 12.5px;
  color: #7b7566;
}

.fc-file-picker {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 12px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.03);
  cursor: pointer;
}
.fc-file-hidden {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
  width: 100%;
  height: 100%;
}
.fc-file-btn {
  padding: 4px 10px;
  border-radius: 6px;
  background: rgba(16, 185, 129, 0.14);
  border: 1px solid rgba(52, 211, 153, 0.35);
  color: #6ee7b7;
  font-size: 12px;
  font-weight: 600;
  flex-shrink: 0;
}
.fc-file-name {
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.56);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* TAB 3: Archive Summary & Timeline */
.fc-kpi-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.fc-kpi-item {
  padding: 18px 22px;
  display: grid;
  gap: 6px;
}
.fc-kpi-item + .fc-kpi-item {
  border-left: 1px solid rgba(255, 255, 255, 0.07);
}
.fc-kpi-item span {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.48);
}
.fc-kpi-item b {
  font: 700 22px/1 ui-monospace, Consolas, monospace;
  color: #ffffff;
}
.fc-kpi-item b.sm {
  font-size: 16px;
}
.fc-kpi-item small {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.46);
}
.fc-confirm-band {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 14px 22px;
  background: rgba(245, 176, 56, 0.07);
  border-bottom: 1px solid rgba(245, 176, 56, 0.18);
  font-size: 13px;
  color: #fde09b;
}
.fc-confirm-band.muted {
  background: rgba(255, 255, 255, 0.02);
  border-bottom-color: rgba(255, 255, 255, 0.07);
  color: rgba(255, 255, 255, 0.62);
}
.fc-section-block {
  padding: 18px 22px;
  display: grid;
  gap: 12px;
}
.fc-section-block + .fc-section-block {
  border-top: 1px solid rgba(255, 255, 255, 0.07);
}
.fc-section-block h3 {
  font-size: 13.5px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.72);
}
.fc-proof-list,
.fc-timeline {
  list-style: none;
  padding: 0;
  border: 1px solid rgba(255, 255, 255, 0.065);
  border-radius: 12px;
  overflow: hidden;
}
.fc-proof-row,
.fc-timeline li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 12px 16px;
  font-size: 13px;
}
.fc-proof-row + .fc-proof-row,
.fc-timeline li + li {
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}
.fc-proof-row a {
  color: #6ee7b7;
  font-weight: 600;
  text-decoration: none;
}
.fc-tl-left {
  display: flex;
  align-items: center;
  gap: 10px;
}
.fc-tl-left strong {
  color: #ffffff;
  font-weight: 600;
}
.fc-tl-left span {
  color: rgba(255, 255, 255, 0.5);
  font-size: 12px;
}
.fc-timeline time {
  font: 500 12px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.44);
}

@media (max-width: 980px) {
  .fc-cmd-bar {
    grid-template-columns: 1fr;
  }
  .fc-cmd-right {
    justify-content: flex-start;
  }
  .fc-split {
    grid-template-columns: 1fr;
  }
  .fc-inspector {
    position: static;
  }
  .fc-kpi-3 {
    grid-template-columns: 1fr;
  }
  .fc-kpi-item + .fc-kpi-item {
    border-left: 0;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
  }
}
</style>
