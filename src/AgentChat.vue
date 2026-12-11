<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import ApprovalOrbitBackdrop from './ApprovalOrbitBackdrop.vue'
import { streamRequest } from './streamRequest'
import { serviceMessage } from './serviceMessage'
import type { Contract, Obligation, Role } from './types'

type Evidence = { kind: string; id: string; title: string; text: string }
type Turn = {
  id: string
  task: string
  message: string
  summary: string
  version: number
  mode: string
  status: string
  evidence: Evidence[]
  checks: string[]
  issues: { issue: string; impact: string; advice: string }[]
  calls: { tool: string; outcome: string }[]
  missing: string[]
  obligations: Obligation[]
  extracted?: { clause: string; kind: string; quote: string }[] | null
  proposal: string
  run: string | null
  duration_ms: number
  runtime_session?: string
  model_attempted?: boolean
}
type Session = { id: string; contract: string; title: string; version: number; turns: Turn[] }

const props = defineProps<{ contracts: Contract[]; role: Role; preferred: { id: string; version?: number; task?: 'review' } | null }>()
const emit = defineEmits<{ create: []; detail: [contract: Contract, tab: string]; refresh: []; back: []; applied: [contract: Contract] }>()

const session = ref<Session | null>(null)
const history = ref<Omit<Session, 'turns'>[]>([])
const contractId = ref('')
const version = ref(1)
const query = ref('')
const reviewPrompt = '请对当前版本做送审前预审，检查主要商务条款、风险和待补充材料，并引用原文依据。'
const hasReviewPreset = ref(false)
const available = ref({ online: false, fixture: false })
const mode = computed(() => (available.value.online ? 'online' : available.value.fixture ? 'fixture' : ''))
const active = ref(false)
const live = ref('')
const error = ref('')
const notice = ref('')
const selectedEvidence = ref<{ source: Evidence; version: number } | null>(null)
const thread = ref<HTMLElement | null>(null)

const modes: Record<string, string> = { demo: '本地规则', online: '在线智能体', fixture: '本地模拟模型' }
const names: Record<string, string> = { answer: '合同问答', review: '风险审查', revision: '条款修订', obligations: '履约提取' }
const states: Record<string, string> = { done: '已完成', waiting: '待确认', failed: '执行失败', stale: '版本已失效' }

const suggestions = computed(() =>
  [
    { task: 'review', title: '审查风险', message: '帮我审一下这份合同，重点看验收和付款。' },
    { task: 'answer', title: '查询依据', message: '请解释这份合同里的验收条件，引用原文。' },
    { task: 'revision', title: '修订条款', message: '按法务确认的口径，只改验收条款，给我看 Diff。' },
    { task: 'obligations', title: '提取履约义务', message: '根据已签署版本，整理交付、验收和付款待办。' },
  ].filter(
    item =>
      item.task === 'answer' ||
      (item.task === 'review' && props.role !== 'operator') ||
      (item.task === 'revision' && props.role === 'owner') ||
      (item.task === 'obligations' && props.role === 'operator'),
  ),
)

const contract = computed(() => props.contracts.find(c => c.id === contractId.value))
const current = computed(() => (session.value?.contract === contractId.value && session.value.version === version.value ? session.value : null))
const pending = computed(() => !!session.value && !current.value)
const contextual = computed(() => props.role === 'owner' && !!props.preferred)
const contextHistory = computed(() => history.value.filter(item => item.contract === contractId.value))

async function request<T>(url: string, data?: unknown): Promise<T> {
  const response = await fetch('/api/agent' + url, {
    method: data === undefined ? 'GET' : 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  const result = await response.json()
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? serviceMessage(result.detail) : '请求失败，请检查后重试。')
  return result as T
}
function failure(e: unknown) {
  error.value = e instanceof Error ? e.message : String(e)
}
async function refreshHistory() {
  history.value = await request('/sessions')
}
function chooseContract(id = contractId.value) {
  contractId.value = id
  const item = props.contracts.find(c => c.id === id)
  version.value = item?.versions.at(-1)?.number || 1
  error.value = ''
  notice.value = ''
}
watch(
  () => props.contracts,
  items => {
    if (!contractId.value && items.length) chooseContract(items[0].id)
  },
  { immediate: true },
)
watch(
  () => props.preferred,
  context => {
    if (!context) return
    chooseContract(context.id)
    if (context.version) version.value = context.version
    hasReviewPreset.value = context.task === 'review'
    if (hasReviewPreset.value) query.value = reviewPrompt
  },
  { immediate: true },
)
watch(
  () => current.value?.turns.length,
  async () => {
    await nextTick()
    if (thread.value) thread.value.scrollTop = thread.value.scrollHeight
  },
)
onMounted(async () => {
  try {
    available.value = await request('/modes')
    await refreshHistory()
  } catch (e) {
    failure(e)
  }
})
async function open(id: string) {
  if (!id || active.value) return
  active.value = true
  error.value = ''
  try {
    session.value = await request('/sessions/' + id)
    contractId.value = session.value!.contract
    version.value = session.value!.version
  } catch (e) {
    failure(e)
  } finally {
    active.value = false
  }
}
function newConversation() {
  session.value = null
  query.value = ''
  hasReviewPreset.value = false
  error.value = ''
  notice.value = '已准备新会话'
}
async function send(text = query.value, task?: string) {
  if (!text.trim() || !contractId.value || active.value || !mode.value) return
  active.value = true
  error.value = ''
  notice.value = ''
  try {
    const bound = current.value || (await request<Session>('/sessions', { contract: contractId.value, version: version.value, role: props.role }))
    session.value = bound
    const requestedTask = task || (hasReviewPreset.value && text.trim() === reviewPrompt ? 'review' : undefined)
    live.value = '正在读取合同资料…'
    session.value = await streamRequest<Session>(
      '/agent/sessions/' + bound.id + '/turns',
      { message: text, role: props.role, mode: mode.value, task: requestedTask },
      part => (live.value = part),
    )
    query.value = ''
    hasReviewPreset.value = false
    await refreshHistory()
    emit('refresh')
  } catch (e) {
    failure(e)
  } finally {
    active.value = false
    live.value = ''
  }
}
function runFor(turn: Turn) {
  return contract.value?.runs.find(r => r.id === turn.run)
}
function missedReview(turn: Turn) {
  return turn.task === 'answer' && turn.message.trim() === reviewPrompt && !turn.evidence.length && !turn.calls.length
}
function canDecide(turn: Turn) {
  return contract.value?.versions.at(-1)?.number === turn.version && ['draft', 'returned'].includes(contract.value?.status || '')
}
async function decide(turn: Turn) {
  if (!current.value || active.value) return
  active.value = true
  error.value = ''
  notice.value = ''
  try {
    const updated = await request<Contract>('/sessions/' + current.value.id + '/decision', { turn: turn.id, role: props.role })
    emit('applied', updated)
  } catch (e) {
    failure(e)
  } finally {
    active.value = false
  }
}
function original(turn: Turn) {
  return (
    turn.evidence.find(e => e.kind === 'clause' && e.id === runFor(turn)?.clause)?.text ||
    contract.value?.versions.find(v => v.number === turn.version)?.clauses.find(c => c.id === runFor(turn)?.clause)?.text ||
    ''
  )
}
function nextLabel(turn: Turn) {
  return turn.task === 'obligations' ? '去履约台账确认义务' : '打开合同流程'
}
</script>

<template>
  <ApprovalOrbitBackdrop :motion-enabled="true" accent="gold" />

  <div class="ac-layout" :class="{ contextual }">
    <!-- Main Conversation Stage -->
    <section class="ac-main">
      <!-- Top Command Header -->
      <header class="ac-header">
        <div class="ac-header-left">
          <button v-if="contextual" type="button" class="ac-back-btn" title="返回合同" @click="emit('back')">
            <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <path d="M10 3.5 5.5 8 10 12.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>
          <div>
            <h1>{{ contextual ? contract?.title || '合同审查与修改' : '合同智能体对话' }}</h1>
            <p class="ac-sub">
              {{ contextual ? `V${version} · ${mode ? modes[mode] : '模型未就绪'}` : '围绕选定合同查原文、审风险、改条款或提取履约义务' }}
            </p>
          </div>
        </div>

        <div class="ac-header-right">
          <details v-if="contextual" class="ac-hist-pop">
            <summary>历史会话 <em v-if="contextHistory.length">{{ contextHistory.length }}</em></summary>
            <div class="ac-hist-menu">
              <button type="button" class="ac-hist-item new" :disabled="active" @click="newConversation">＋ 新会话</button>
              <button v-for="item in contextHistory" :key="item.id" type="button" class="ac-hist-item" :disabled="active" @click="open(item.id)">
                <span>{{ item.title }}</span>
                <small>V{{ item.version }}</small>
              </button>
            </div>
          </details>
          <button v-else-if="role === 'owner'" type="button" class="ac-ghost-btn" @click="emit('create')">＋ 新建 / 上传合同</button>
        </div>
      </header>

      <!-- Context Scope Selector (Non-contextual mode) -->
      <div v-if="!contextual" class="ac-scope-bar" aria-label="会话范围">
        <label class="ac-select-field">
          <span>当前合同</span>
          <select v-model="contractId" :disabled="active" aria-label="选择合同" @change="chooseContract()">
            <option value="">选择合同</option>
            <option v-for="c in contracts" :key="c.id" :value="c.id">{{ c.title }}</option>
          </select>
        </label>
        <label class="ac-select-field sm">
          <span>版本</span>
          <select v-model.number="version" :disabled="active" aria-label="选择版本">
            <option v-for="v in contract?.versions" :key="v.number" :value="v.number">
              V{{ v.number }}{{ contract?.signature?.version === v.number ? ' · 已签署' : '' }}
            </option>
          </select>
        </label>
        <span class="ac-mode-pill" :class="mode ? 'emerald' : 'amber'">
          <i aria-hidden="true"></i>{{ mode ? modes[mode] : '请配置后端 .env 模型' }}
        </span>
      </div>

      <p v-if="pending" class="ac-banner info" role="status">已切换合同或版本，下一次发送将开启新会话，旧会话可在历史记录重新打开。</p>
      <div v-if="error" class="ac-banner error" role="alert">{{ error }}</div>
      <div v-if="notice" class="ac-banner notice" role="status">{{ notice }}</div>

      <!-- Empty Welcome + BoardUI Suggestion Cards -->
      <div v-if="!current?.turns.length" class="ac-intro">
        <h2>你想处理什么合同问题？</h2>
        <div class="ac-suggestions">
          <button
            v-for="item in suggestions"
            :key="item.task"
            type="button"
            class="ac-sug-card"
            :disabled="active || !contractId || !mode"
            @click="send(item.message, item.task)"
          >
            <div class="ac-sug-top">
              <strong>{{ item.title }}</strong>
              <span aria-hidden="true">↗</span>
            </div>
            <small>{{ item.message }}</small>
          </button>
        </div>
      </div>

      <!-- Conversation Thread -->
      <div v-else ref="thread" class="ac-thread" aria-label="对话消息">
        <article v-for="turn in current.turns" :key="turn.id" class="ac-turn">
          <div class="ac-user-bubble">{{ turn.message }}</div>

          <div class="ac-ai-card">
            <header class="ac-ai-head">
              <div class="ac-ai-meta">
                <strong>{{ missedReview(turn) ? '合同预审' : names[turn.task] }}</strong>
                <span class="ac-tag">V{{ turn.version }}</span>
                <span v-if="turn.model_attempted !== false && !missedReview(turn)" class="ac-muted">{{ modes[turn.mode] }}</span>
              </div>
              <span class="ac-tag" :class="turn.status === 'failed' ? 'crimson' : turn.status === 'done' ? 'emerald' : 'gold'">
                {{ missedReview(turn) ? '待重新预审' : states[turn.status] }}
              </span>
            </header>

            <div class="ac-ai-body">
              <div v-if="missedReview(turn)" class="ac-missed">
                <p>这条请求之前被分到了合同问答。重新预审时，系统会检查当前版本。</p>
                <button type="button" class="ac-ghost-btn sm" :disabled="active || !mode" @click="send(turn.message, 'review')">重新运行预审</button>
              </div>
              <details v-else-if="turn.summary.length > 190" class="ac-summary-drawer">
                <summary>{{ turn.summary.slice(0, 155) }}… <span>展开完整结论</span></summary>
                <p>{{ turn.status === 'failed' ? serviceMessage(turn.summary) : turn.summary }}</p>
              </details>
              <p v-else class="ac-summary-text">{{ turn.status === 'failed' ? serviceMessage(turn.summary) : turn.summary }}</p>

              <!-- beUI Collapsible Hairline Evidence / Tool Call Accordion -->
              <div v-if="turn.issues.length || turn.missing.length || turn.evidence.length || turn.calls.length || turn.checks.length" class="ac-sections">
                <details v-if="turn.issues.length">
                  <summary><span>风险与建议</span><em>{{ turn.issues.length }} 项</em></summary>
                  <div class="ac-sec-body">
                    <details v-for="(issue, index) in turn.issues" :key="index" class="ac-risk-item">
                      <summary>{{ issue.issue }}</summary>
                      <p v-if="issue.impact"><b>影响：</b>{{ issue.impact }}</p>
                      <p v-if="issue.advice"><b>建议：</b>{{ issue.advice }}</p>
                    </details>
                  </div>
                </details>

                <details v-if="turn.missing.length">
                  <summary><span>待补充的信息</span><em>{{ turn.missing.length }} 项</em></summary>
                  <ul class="ac-bullets"><li v-for="item in turn.missing" :key="item">{{ item }}</li></ul>
                </details>

                <details v-if="turn.evidence.length">
                  <summary><span>原文依据</span><em>{{ turn.evidence.length }} 处</em></summary>
                  <div class="ac-cites">
                    <button
                      v-for="source in turn.evidence"
                      :key="source.kind + source.id"
                      type="button"
                      class="ac-cite-chip"
                      @click="selectedEvidence = { source, version: turn.version }"
                    >
                      {{ source.kind === 'attachment' ? '附件 ' + source.id : '第 ' + source.id + ' 条' }} · {{ source.title }} ↗
                    </button>
                  </div>
                </details>

                <details v-if="turn.checks.length || turn.calls.length">
                  <summary>
                    <span>检查项与执行记录</span>
                    <em v-if="turn.duration_ms">{{ turn.duration_ms }} ms</em>
                  </summary>
                  <div class="ac-sec-body muted">
                    <ul v-if="turn.checks.length" class="ac-bullets"><li v-for="check in turn.checks" :key="check">{{ check }}</li></ul>
                    <ul v-if="turn.calls.length" class="ac-bullets"><li v-for="(call, i) in turn.calls" :key="i">{{ call.tool }} · {{ call.outcome }}</li></ul>
                  </div>
                </details>
              </div>

              <!-- Side-by-Side Red/Green Clause Diff -->
              <template v-if="turn.run">
                <div v-if="runFor(turn)?.proposal" class="ac-diff">
                  <div class="ac-diff-col del">
                    <span>原条款 · V{{ turn.version }}</span>
                    <p><del>{{ original(turn) }}</del></p>
                  </div>
                  <div class="ac-diff-col ins">
                    <span>候选修订</span>
                    <p><ins>{{ runFor(turn)?.proposal }}</ins></p>
                  </div>
                </div>
                <p v-if="runFor(turn)?.status === 'accepted'" class="ac-ok-note">草稿已采纳，可在合同流程中提交新版本。</p>
                <button v-else-if="runFor(turn)?.status === 'ready' && role === 'owner' && canDecide(turn)" type="button" class="ac-primary-btn" :disabled="active" @click="decide(turn)">
                  采纳 Diff 并生成新版本
                </button>
                <p v-else-if="!canDecide(turn)" class="ac-muted">当前版本或业务状态已变化。</p>
                <p v-else-if="runFor(turn)?.status === 'waiting'" class="ac-muted">待法务确认口径。</p>
              </template>

              <!-- Extracted Obligations Table -->
              <div v-if="turn.obligations.length" class="ac-table-wrap">
                <table class="ac-table">
                  <thead><tr><th>义务</th><th>负责人</th><th>来源</th><th>到期或依赖</th></tr></thead>
                  <tbody>
                    <tr v-for="item in turn.obligations" :key="item.id">
                      <td><strong>{{ item.kind }}</strong></td>
                      <td>履约负责人</td>
                      <td>V{{ turn.version }} · 第 {{ item.clause }} 条</td>
                      <td>
                        {{ item.due || (item.offset !== null ? '前置完成后 ' + item.offset + ' 日' : '待核实') }}
                        <span v-if="item.after"> · 依赖 {{ turn.obligations.find(o => o.id === item.after)?.kind || '关联事项' }}</span>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div v-if="turn.extracted?.length" class="ac-extracted">
                <div v-for="(item, index) in turn.extracted" :key="index" class="ac-ext-row">
                  <strong>{{ item.kind }} · 第 {{ item.clause }} 条</strong>
                  <p>{{ item.quote }}</p>
                </div>
              </div>

              <div v-if="(contract && (turn.task === 'obligations' || turn.run)) || turn.status === 'failed'" class="ac-turn-foot">
                <button
                  v-if="contract && (turn.task === 'obligations' || turn.run)"
                  type="button"
                  class="ac-ghost-btn sm"
                  @click="emit('detail', contract, turn.task === 'obligations' ? 'obligations' : 'revision')"
                >
                  {{ nextLabel(turn) }} →
                </button>
                <button v-if="turn.status === 'failed'" type="button" class="ac-ghost-btn sm" :disabled="active" @click="send(turn.message, turn.task)">
                  重试当前任务
                </button>
              </div>
            </div>
          </div>
        </article>
      </div>

      <!-- Live AI Thinking Stream Bar -->
      <div v-if="active && live" class="ac-live-bar" role="status">
        <span class="ac-live-dot" aria-hidden="true"></span>
        <span>{{ live }}</span>
      </div>

      <!-- Constant-Speed Perimeter Comet Composer -->
      <form class="ac-composer" :class="{ busy: active }" @submit.prevent="send()">
        <svg class="ac-comet-svg" aria-hidden="true">
          <defs>
            <linearGradient id="acCometGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stop-color="#f59e0b" stop-opacity="0.2" />
              <stop offset="55%" stop-color="#fde68a" stop-opacity="1" />
              <stop offset="100%" stop-color="#f5b038" stop-opacity="0.95" />
            </linearGradient>
          </defs>
          <rect class="ac-comet-line" x="1" y="1" width="calc(100% - 2px)" height="calc(100% - 2px)" rx="16" ry="16" pathLength="100" />
        </svg>

        <textarea
          v-model="query"
          maxlength="6000"
          rows="2"
          aria-label="合同问题"
          placeholder="例如：这份合同约定在什么时候付款？"
          :disabled="active || !mode"
          @keydown.ctrl.enter.prevent="send()"
          @keydown.meta.enter.prevent="send()"
        ></textarea>
        <div class="ac-comp-foot">
          <span class="ac-comp-hint">Ctrl + Enter 快速发送</span>
          <button type="submit" class="ac-primary-btn" :disabled="active || !contractId || !query.trim() || !mode">
            {{ active ? '智能体处理中…' : '发送任务 →' }}
          </button>
        </div>
      </form>
    </section>

    <!-- Right History Sidebar (Non-contextual mode) -->
    <aside v-if="!contextual" class="ac-aside">
      <header class="ac-aside-head">
        <h2>历史会话</h2>
        <button type="button" class="ac-ghost-btn sm" :disabled="active" @click="newConversation">＋ 新会话</button>
      </header>
      <div v-if="history.length" class="ac-aside-list">
        <button
          v-for="item in history"
          :key="item.id"
          type="button"
          class="ac-hist-row"
          :class="{ on: current?.id === item.id }"
          :disabled="active"
          @click="open(item.id)"
        >
          <strong>{{ item.title }}</strong>
          <small>V{{ item.version }}</small>
        </button>
      </div>
      <p v-else class="ac-aside-empty">发起任务后，历史会话会保存在这里。</p>
    </aside>

    <!-- Evidence Modal -->
    <Teleport to="body">
      <div v-if="selectedEvidence" class="ac-modal-bg" role="dialog" aria-modal="true" aria-label="原文证据" @click.self="selectedEvidence = null">
        <section class="ac-modal">
          <header class="ac-modal-head">
            <h2>V{{ selectedEvidence.version }} · {{ selectedEvidence.source.title }}</h2>
            <button type="button" class="ac-ghost-btn sm" @click="selectedEvidence = null">关闭</button>
          </header>
          <p class="ac-modal-body">{{ selectedEvidence.source.text }}</p>
        </section>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
@keyframes acComet {
  from { stroke-dashoffset: 0; }
  to { stroke-dashoffset: -100; }
}

.ac-layout {
  position: relative;
  z-index: 1;
  max-width: 1288px;
  margin: 0 auto;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 280px;
  gap: 18px;
  align-items: start;
  color: #f4f5f7;
  padding-bottom: 36px;
}
.ac-layout.contextual {
  grid-template-columns: minmax(0, 1fr);
  max-width: 980px;
}
.ac-layout h1,
.ac-layout h2,
.ac-layout p,
.ac-layout ul {
  margin: 0;
}

.ac-main {
  display: grid;
  gap: 16px;
}

/* Header */
.ac-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 15px 20px;
  border-radius: 16px;
  background: rgba(17, 18, 22, 0.86);
  border: 1px solid rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(16px);
}
.ac-header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}
.ac-header-left h1 {
  font-size: 19px;
  font-weight: 700;
  color: #ffffff;
}
.ac-sub {
  margin-top: 3px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.48);
}
.ac-back-btn {
  width: 34px;
  height: 34px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.045);
  color: rgba(255, 255, 255, 0.84);
  display: grid;
  place-items: center;
  cursor: pointer;
}
.ac-back-btn:hover {
  border-color: rgba(245, 184, 78, 0.44);
  color: #fde09b;
}

/* Scope Bar */
.ac-scope-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  padding: 12px 18px;
  border-radius: 14px;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.075);
}
.ac-select-field {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.56);
}
.ac-select-field select {
  padding: 6px 12px !important;
  border-radius: 8px !important;
  border: 1px solid rgba(255, 255, 255, 0.12) !important;
  background: #0b0c10 !important;
  color: #ffffff !important;
  font-size: 13px !important;
  max-width: 320px;
}
.ac-mode-pill {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
}
.ac-mode-pill i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}
.ac-mode-pill.emerald {
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.28);
  color: #86efac;
}
.ac-mode-pill.emerald i { background: #34d399; }
.ac-mode-pill.amber {
  background: rgba(245, 176, 56, 0.12);
  border: 1px solid rgba(245, 176, 56, 0.28);
  color: #fde09b;
}
.ac-mode-pill.amber i { background: #f5b038; }

/* Banners */
.ac-banner {
  padding: 11px 16px;
  border-radius: 12px;
  font-size: 13px;
}
.ac-banner.info {
  background: rgba(245, 176, 56, 0.1);
  border: 1px solid rgba(245, 176, 56, 0.26);
  color: #fde09b;
}
.ac-banner.error {
  background: rgba(54, 22, 22, 0.9);
  border: 1px solid rgba(248, 113, 113, 0.34);
  color: #fecaca;
}
.ac-banner.notice {
  background: rgba(18, 42, 34, 0.9);
  border: 1px solid rgba(52, 211, 153, 0.3);
  color: #bbf7d0;
}

/* Intro Suggestions */
.ac-intro {
  padding: 28px 24px;
  border-radius: 16px;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.075);
  display: grid;
  gap: 18px;
}
.ac-intro h2 {
  font-size: 17px;
  font-weight: 700;
  color: #ffffff;
}
.ac-suggestions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.ac-sug-card {
  display: grid;
  gap: 6px;
  padding: 14px 16px;
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(255, 255, 255, 0.025);
  text-align: left;
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease;
}
.ac-sug-card:hover:not(:disabled) {
  background: rgba(245, 176, 56, 0.08);
  border-color: rgba(245, 184, 78, 0.34);
}
.ac-sug-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: #ffffff;
  font-size: 14px;
}
.ac-sug-top span {
  color: rgba(245, 184, 78, 0.78);
}
.ac-sug-card small {
  font-size: 12.5px;
  line-height: 1.55;
  color: rgba(255, 255, 255, 0.54);
}

/* Thread */
.ac-thread {
  display: grid;
  gap: 16px;
  max-height: 62vh;
  overflow-y: auto;
  padding-right: 4px;
}
.ac-layout.contextual .ac-thread {
  max-height: none;
  overflow: visible;
}
.ac-turn {
  display: grid;
  gap: 10px;
}
.ac-user-bubble {
  justify-self: end;
  max-width: 82%;
  padding: 11px 16px;
  border-radius: 14px 14px 4px 14px;
  background: rgba(245, 176, 56, 0.14);
  border: 1px solid rgba(245, 176, 56, 0.28);
  color: #fff6e0;
  font-size: 13.5px;
  line-height: 1.6;
}
.ac-ai-card {
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.08);
}
.ac-ai-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 11px 18px;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.065);
}
.ac-ai-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}
.ac-ai-meta strong {
  font-size: 13.5px;
  color: #ffffff;
}
.ac-tag {
  padding: 2px 8px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 600;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.78);
}
.ac-tag.emerald { background: rgba(34, 197, 94, 0.12); border-color: rgba(52, 211, 153, 0.26); color: #86efac; }
.ac-tag.gold { background: rgba(245, 176, 56, 0.12); border-color: rgba(245, 176, 56, 0.28); color: #fde09b; }
.ac-tag.crimson { background: rgba(239, 68, 68, 0.12); border-color: rgba(248, 113, 113, 0.28); color: #fca5a5; }
.ac-muted {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.46);
}
.ac-ai-body {
  padding: 16px 18px;
  display: grid;
  gap: 14px;
}
.ac-summary-text,
.ac-summary-drawer p {
  font-size: 13.5px;
  line-height: 1.7;
  color: rgba(255, 255, 255, 0.86);
  white-space: pre-wrap;
}
.ac-summary-drawer summary {
  cursor: pointer;
  font-size: 13.5px;
  line-height: 1.65;
  color: rgba(255, 255, 255, 0.84);
}
.ac-summary-drawer summary span {
  color: #fde09b;
  font-weight: 600;
}

/* Collapsible Sections */
.ac-sections {
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  overflow: hidden;
  background: rgba(255, 255, 255, 0.015);
}
.ac-sections > details + details {
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}
.ac-sections > details > summary {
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
.ac-sections > details > summary em {
  font-style: normal;
  font: 600 11px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.44);
}
.ac-sec-body {
  padding: 0 14px 12px;
  display: grid;
  gap: 8px;
}
.ac-risk-item {
  padding: 9px 12px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.025);
  border: 1px solid rgba(255, 255, 255, 0.06);
  font-size: 13px;
}
.ac-risk-item summary {
  cursor: pointer;
  color: #ffffff;
  font-weight: 600;
}
.ac-risk-item p {
  margin-top: 6px;
  color: rgba(255, 255, 255, 0.72);
  line-height: 1.6;
}
.ac-bullets {
  padding: 0 14px 12px 28px;
  display: grid;
  gap: 5px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.72);
}
.ac-cites {
  padding: 0 14px 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.ac-cite-chip {
  padding: 4px 10px;
  border-radius: 7px;
  border: 1px solid rgba(245, 184, 78, 0.28);
  background: rgba(245, 176, 56, 0.09);
  color: #f8d486;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

/* Diff */
.ac-diff {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.075);
}
.ac-diff-col {
  padding: 12px 14px;
  display: grid;
  gap: 6px;
}
.ac-diff-col.del {
  background: rgba(239, 68, 68, 0.08);
}
.ac-diff-col.ins {
  background: rgba(34, 197, 94, 0.08);
  border-left: 1px solid rgba(255, 255, 255, 0.07);
}
.ac-diff-col span {
  font-size: 11.5px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.56);
}
.ac-diff-col del {
  text-decoration: none;
  color: #fecaca;
  font-size: 13px;
  line-height: 1.6;
}
.ac-diff-col ins {
  text-decoration: none;
  color: #bbf7d0;
  font-size: 13px;
  line-height: 1.6;
}
.ac-ok-note {
  font-size: 13px;
  color: #86efac;
}

/* Table */
.ac-table-wrap {
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.07);
}
.ac-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}
.ac-table th {
  padding: 9px 12px;
  text-align: left;
  color: rgba(255, 255, 255, 0.46);
  background: rgba(255, 255, 255, 0.025);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.ac-table td {
  padding: 10px 12px;
  color: rgba(255, 255, 255, 0.8);
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}
.ac-extracted {
  display: grid;
  gap: 8px;
}
.ac-ext-row {
  padding: 10px 12px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.025);
  border: 1px solid rgba(255, 255, 255, 0.06);
  font-size: 12.5px;
}
.ac-ext-row strong {
  display: block;
  color: #fde09b;
  margin-bottom: 4px;
}
.ac-turn-foot {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

/* Live Stream Bar */
.ac-live-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 10px;
  background: #14161c;
  border: 1px solid rgba(245, 184, 78, 0.25);
  font-size: 12.5px;
  color: #fde09b;
}
.ac-live-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #f5b038;
  box-shadow: 0 0 8px #f5b038;
}

/* Constant-Speed Perimeter Comet Composer */
.ac-composer {
  position: relative;
  border-radius: 16px;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.1);
  padding: 14px 16px 12px;
  display: grid;
  gap: 10px;
}
.ac-comet-svg {
  position: absolute;
  inset: -1px;
  width: calc(100% + 2px);
  height: calc(100% + 2px);
  pointer-events: none;
  overflow: visible;
}
.ac-comet-line {
  fill: none;
  stroke: url(#acCometGrad);
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-dasharray: 16 84;
  opacity: 0.65;
  animation: acComet 5.4s linear infinite;
}
.ac-composer:focus-within .ac-comet-line,
.ac-composer.busy .ac-comet-line {
  opacity: 1;
}
.ac-composer.busy .ac-comet-line {
  animation-duration: 2.2s;
}
.ac-composer textarea {
  position: relative;
  z-index: 1;
  width: 100%;
  border: 0 !important;
  padding: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  color: #ffffff !important;
  font-size: 14px !important;
  line-height: 1.6;
  resize: vertical;
  outline: none !important;
}
.ac-composer textarea::placeholder {
  color: rgba(255, 255, 255, 0.38) !important;
}
.ac-comp-foot {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.ac-comp-hint {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.38);
}

/* Buttons */
.ac-primary-btn {
  padding: 8px 18px;
  border-radius: 999px;
  border: 1px solid rgba(255, 232, 178, 0.38);
  background: linear-gradient(135deg, #f8c85c 0%, #e08d16 100%);
  color: #161005;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}
.ac-primary-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.ac-ghost-btn {
  padding: 7px 14px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.045);
  color: rgba(255, 255, 255, 0.86);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
}
.ac-ghost-btn.sm {
  padding: 5px 11px;
  font-size: 12px;
}
.ac-ghost-btn:hover:not(:disabled) {
  border-color: rgba(245, 184, 78, 0.42);
  background: rgba(245, 176, 56, 0.12);
  color: #fde09b;
}

/* Right History Sidebar */
.ac-aside {
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.08);
  position: sticky;
  top: 82px;
}
.ac-aside-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 13px 16px;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.ac-aside-head h2 {
  font-size: 14px;
  font-weight: 700;
  color: #ffffff;
}
.ac-aside-list {
  display: grid;
  max-height: 60vh;
  overflow-y: auto;
}
.ac-hist-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 11px 16px;
  border: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
  color: rgba(255, 255, 255, 0.78);
  transition: background 0.14s ease;
}
.ac-hist-row + .ac-hist-row {
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}
.ac-hist-row:hover,
.ac-hist-row.on {
  background: rgba(245, 176, 56, 0.1);
  color: #fde09b;
}
.ac-hist-row strong {
  font-size: 13px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ac-hist-row small {
  font: 600 11px/1 ui-monospace, Consolas, monospace;
  opacity: 0.6;
}
.ac-aside-empty {
  padding: 24px 16px;
  text-align: center;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.44);
}

/* Contextual History Popover */
.ac-hist-pop {
  position: relative;
}
.ac-hist-pop summary {
  list-style: none;
  padding: 6px 12px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.045);
  font-size: 12.5px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.84);
  cursor: pointer;
}
.ac-hist-pop summary em {
  font-style: normal;
  margin-left: 5px;
  color: #fde09b;
}
.ac-hist-menu {
  position: absolute;
  right: 0;
  top: calc(100% + 8px);
  width: 240px;
  max-height: 260px;
  overflow-y: auto;
  border-radius: 12px;
  background: #14161c;
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: 0 20px 44px rgba(0, 0, 0, 0.72);
  z-index: 20;
  display: grid;
}
.ac-hist-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border: 0;
  background: transparent;
  color: rgba(255, 255, 255, 0.82);
  font-size: 12.5px;
  cursor: pointer;
}
.ac-hist-item + .ac-hist-item {
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}
.ac-hist-item:hover {
  background: rgba(245, 176, 56, 0.12);
  color: #fde09b;
}

/* Evidence Modal */
.ac-modal-bg {
  position: fixed;
  inset: 0;
  z-index: 9998;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(5, 6, 10, 0.75);
  backdrop-filter: blur(8px);
}
.ac-modal {
  width: 100%;
  max-width: 640px;
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.11);
  color: #f4f5f7;
}
.ac-modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}
.ac-modal-head h2 {
  font-size: 15px;
  font-weight: 700;
}
.ac-modal-body {
  padding: 18px;
  font-size: 13.5px;
  line-height: 1.75;
  color: rgba(255, 255, 255, 0.84);
  white-space: pre-wrap;
  max-height: 65vh;
  overflow-y: auto;
}

@media (max-width: 960px) {
  .ac-layout {
    grid-template-columns: 1fr;
  }
  .ac-aside {
    position: static;
  }
  .ac-suggestions,
  .ac-diff {
    grid-template-columns: 1fr;
  }
}
</style>
