<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Contract } from './types'
import OnlineSigning from './OnlineSigning.vue'

const props = defineProps<{ contracts: Contract[]; contract: Contract | null; busy: boolean }>()
const emit = defineEmits<{
  open: [contract: Contract]
  back: []
  refresh: []
  register: [event: Event]
  action: [action: string, value: Record<string, unknown>]
}>()

const queue = ref<'pending' | 'registered'>('pending')
const method = ref<'online' | 'offline'>('online')
const search = ref('')
const reopenClause = ref('')
const reopenReason = ref('')
const voidReason = ref('')
const confirmedVoid = ref(false)
const signingAction = ref<'revise' | 'void'>('revise')

// In-app HTML proof preview modal
const previewOpen = ref(false)
const previewLoading = ref(false)
const previewHtml = ref('')
const previewError = ref('')

// 3D tactile tilt for list cards

const pending = computed(() => props.contracts.filter(c => c.status === 'approved'))
const registered = computed(() => props.contracts.filter(c => ['signed', 'archived'].includes(c.status)))
const rows = computed(() => {
  const source = queue.value === 'pending' ? pending.value : registered.value
  const query = search.value.trim().toLowerCase()
  return source
    .filter(c => [c.title, c.party, c.id].some(s => s.toLowerCase().includes(query)))
    .sort((a, b) => registeredAt(b).localeCompare(registeredAt(a)))
})

const version = computed(() =>
  props.contract?.versions.find(v => v.number === (props.contract?.signature?.version ?? props.contract?.submitted)),
)
const cancellations = computed(() =>
  props.contract?.events.filter(e => e.event === 'cancel_signing').slice().reverse() ?? [],
)

const proofId = computed(() => (props.contract?.signature as { proof_id?: string } | undefined)?.proof_id || '')
const proofUrl = computed(() =>
  props.contract && proofId.value
    ? `/api/contracts/${encodeURIComponent(props.contract.id)}/proof-files/${encodeURIComponent(proofId.value)}`
    : '',
)
const isHtmlProof = computed(() => /\.html?$/i.test(props.contract?.signature?.proof || ''))

const dateFmt = new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
function formatTime(v: string) {
  if (!v) return ''
  const d = new Date(v)
  return Number.isNaN(d.getTime()) ? '' : dateFmt.format(d)
}

function registeredAt(c: Contract) {
  return c.signature?.at || c.approvals.at(-1)?.at || c.created || ''
}

function state(c: Contract) {
  if (c.status !== 'approved') return '已登记存证'
  if (!c.online_signing) return '待办理签署'
  return c.online_signing.parties.some(p => p.at) ? '待另一方签署' : '等待双方签署'
}

function clauseCount(c: Contract) {
  const v = c.versions.find(x => x.number === (c.signature?.version ?? c.submitted)) ?? c.versions.at(-1)
  return v?.clauses.length || 0
}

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

watch(
  () => props.contract?.id,
  () => {
    method.value = 'online'
    reopenClause.value = ''
    reopenReason.value = ''
    voidReason.value = ''
    signingAction.value = 'revise'
    confirmedVoid.value = false
    previewOpen.value = false
  },
)
watch(
  () => props.contract?.status,
  status => {
    if (status) queue.value = status === 'approved' ? 'pending' : 'registered'
  },
  { immediate: true },
)
</script>

<template>
  <div class="sr-page">
    <!-- Full-Bleed Obsidian × Ceremonial Gold Studio Backdrop -->
    <Teleport to="body">
      <div class="sr-backdrop" aria-hidden="true">
        <div class="sr-glow-gold"></div>
        <div class="sr-glow-emerald"></div>
        <div class="sr-grid-floor"></div>
      </div>
    </Teleport>

    <!-- ====================================================================
         LIST VIEW: Executive 2-Column 3D Signing & Certificate Wall
         ==================================================================== -->
    <template v-if="!contract">
      <!-- Single Unified Floating Control Bar (1288px Aligned with Top Nav) -->
      <header class="sr-control-bar">
        <div class="sr-bar-left">
          <div class="sr-tabs" role="tablist" aria-label="签署状态">
            <button
              type="button"
              class="sr-tab"
              :class="{ on: queue === 'pending' }"
              :aria-pressed="queue === 'pending'"
              @click="queue = 'pending'"
            >
              <span>待办理签署</span>
              <b>{{ pending.length }}</b>
            </button>
            <button
              type="button"
              class="sr-tab"
              :class="{ on: queue === 'registered' }"
              :aria-pressed="queue === 'registered'"
              @click="queue = 'registered'"
            >
              <span>已登记存证</span>
              <b>{{ registered.length }}</b>
            </button>
          </div>
          <span class="sr-bar-meta">
            {{ queue === 'pending' ? '审批已通过，可发起线上签署或上传线下签章扫描件' : '已完成签署存证，点击可查阅签署件与双方落款记录' }}
          </span>
        </div>

        <div class="sr-search-wrap">
          <svg width="14" height="14" class="sr-search-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            v-model="search"
            type="search"
            class="sr-search"
            aria-label="搜索签署合同"
            placeholder="搜索合同名称、相对方或编号..."
          />
          <button v-if="search" type="button" class="sr-search-clear" @click="search = ''">×</button>
        </div>
      </header>

      <!-- 2-Column Obsidian Glowing Signing Cards (Zero 3D Tilt) -->
      <section v-if="rows.length" v-bento-glow class="sr-card-grid">
        <article
          v-for="c in rows"
          :key="c.id"
          class="sr-card fx-glow-card"
          :class="c.status === 'approved' ? 'is-pending fx-tone-gold' : 'is-registered fx-tone-emerald'"
          @click="emit('open', c)"
        >
          <div class="sr-card-glare" aria-hidden="true"></div>

          <div class="sr-card-main">
            <!-- Embossed Ceremonial Seal Edition Emblem -->
            <div class="sr-seal-badge" :class="c.status === 'approved' ? 'gold' : 'emerald'">
              <small>{{ queue === 'pending' ? '获批版' : '签署版' }}</small>
              <strong>V{{ c.signature?.version ?? c.submitted }}</strong>
            </div>

            <div class="sr-card-copy">
              <div class="sr-card-badges">
                <span class="sr-status-pill" :class="c.status === 'approved' ? 'amber' : 'emerald'">
                  <i aria-hidden="true"></i>{{ state(c) }}
                </span>
                <span v-if="c.signature?.method" class="sr-method-chip">
                  {{ c.signature.method === 'online' ? '线上签署' : '线下登记' }}
                </span>
                <span v-if="c.demo" class="sr-method-chip">模拟</span>
              </div>

              <h2 class="sr-card-title">{{ c.title }}</h2>
              <p class="sr-card-party">{{ c.party || '相对方待确认' }}</p>
            </div>
          </div>

          <footer class="sr-card-foot">
            <div class="sr-card-meta">
              <span>{{ clauseCount(c) }} 条款</span>
              <span v-if="formatTime(registeredAt(c))">· {{ queue === 'pending' ? '获批于 ' : '签署于 ' }}{{ formatTime(registeredAt(c)) }}</span>
            </div>
            <button
              type="button"
              class="sr-card-cta"
              :class="c.status === 'approved' ? 'gold' : 'ghost'"
              :disabled="busy"
              @click.stop="emit('open', c)"
            >
              <span>{{ c.status === 'approved' ? (c.online_signing ? '跟进签署' : '办理签署') : '查看存证' }}</span>
              <span aria-hidden="true">→</span>
            </button>
          </footer>
        </article>
      </section>

      <!-- Refined Empty State -->
      <section v-else class="sr-empty">
        <div class="sr-empty-orb" aria-hidden="true">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <path d="M12 2.8 19 5.6v5.6c0 4.5-3 8.2-7 9.6-4-1.4-7-5.1-7-9.6V5.6l7-2.8Z" stroke-linecap="round" stroke-linejoin="round" />
            <path d="m9 12 2.2 2.2 4.3-4.5" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </div>
        <strong>{{ search.trim() ? '没有匹配的合同' : queue === 'pending' ? '当前暂无待办理签署的合同' : '暂无签署登记记录' }}</strong>
        <p v-if="!search.trim()">
          {{ queue === 'pending' ? '合同通过管理审批后，将自动进入此处办理线上签署或登记线下凭证。' : '完成双方签署后，正式签署存证与落款记录将归档于此。' }}
        </p>
        <button v-else type="button" class="sr-ghost-btn" @click="search = ''">清除搜索</button>
      </section>
    </template>

    <!-- ====================================================================
         DETAIL VIEW: Executive Signing / Certificate Workbench
         ==================================================================== -->
    <template v-else>
      <!-- Single-Row 1288px Executive Command Bar -->
      <header class="sr-cmd-bar">
        <div class="sr-cmd-left">
          <button type="button" class="sr-cmd-back" title="返回签署登记" aria-label="返回签署登记" @click="emit('back')">
            <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <path d="M10 3.5 5.5 8 10 12.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>
          <div class="sr-cmd-id">
            <div class="sr-cmd-title-row">
              <h1>{{ contract.title }}</h1>
              <span class="sr-status-pill" :class="contract.status === 'approved' ? 'amber' : 'emerald'">
                <i aria-hidden="true"></i>{{ contract.status === 'approved' ? state(contract) : '已签署 · 移交履约' }}
              </span>
              <span class="sr-ver-chip">V{{ contract.signature?.version ?? contract.submitted }}</span>
            </div>
            <span class="sr-cmd-meta">
              <template v-if="contract.our_role">我方 {{ contract.our_role }} · </template>相对方：{{ contract.party || '待确认' }}
            </span>
          </div>
        </div>
        <div class="sr-cmd-right">
          <a
            v-if="version"
            class="sr-ghost-btn"
            :href="'/api/contracts/' + encodeURIComponent(contract.id) + '/export-docx?version=' + version.number"
          >
            导出 Word
          </a>
        </div>
      </header>

      <!-- 2-Column Signing Workbench -->
      <div class="sr-detail-grid">
        <!-- Left Action / Certificate Column -->
        <div class="sr-detail-main">
          <template v-if="contract.status === 'approved'">
            <div v-if="!contract.online_signing" class="sr-method-tabs" aria-label="签署方式">
              <button type="button" :class="{ on: method === 'online' }" :aria-pressed="method === 'online'" @click="method = 'online'">
                线上电子签署
              </button>
              <button type="button" :class="{ on: method === 'offline' }" :aria-pressed="method === 'offline'" @click="method = 'offline'">
                线下签署登记
              </button>
            </div>

            <OnlineSigning v-if="contract.online_signing || method === 'online'" :key="contract.id" :contract="contract" @refresh="emit('refresh')" />

            <section v-else class="panel section sr-upload-card">
              <h2>登记已签署文件</h2>
              <p class="sr-sub">上传双方已签字盖章的 V{{ contract.submitted }} 正式合同扫描件或 PDF，确认后将自动移交履约负责人。</p>
              <form class="sr-form" @submit.prevent="emit('register', $event)">
                <label class="sr-file-drop">
                  <span>选择双方已签署的 V{{ contract.submitted }} 凭证文件</span>
                  <input type="file" name="proof" required />
                </label>
                <button class="primary sr-submit-btn" :disabled="busy">确认登记并移交履约 →</button>
              </form>
            </section>

            <details v-if="version" class="sr-escape-box">
              <summary><span>签前变更</span><span class="sr-escape-chevron" aria-hidden="true"></span></summary>
              <div class="sr-escape-body">
                <p v-if="contract.online_signing" class="sr-escape-notice">
                  {{ contract.online_signing.parties.some(p => p.at)
                    ? '已有一方签署。请先在上方作废本轮签署，再调整条款或作废合同。'
                    : '签署邀请已发出。请先在上方撤销邀请，再调整条款或作废合同。' }}
                </p>
                <template v-else>
                  <div class="sr-escape-options" role="group" aria-label="签前变更方式">
                    <button type="button" :aria-pressed="signingAction === 'revise'" @click="signingAction = 'revise'; confirmedVoid = false">
                      <strong>调整条款</strong><span>修订后重新送审</span>
                    </button>
                    <button type="button" class="sr-option-void" :aria-pressed="signingAction === 'void'" @click="signingAction = 'void'">
                      <strong>作废合同</strong><span>结束本合同的签署流程</span>
                    </button>
                  </div>
                  <form v-if="signingAction === 'revise'" class="sr-form" @submit.prevent="emit('action', 'reopen_approved', { version: contract.submitted, clause: reopenClause, text: reopenReason })">
                    <label class="sr-field">拟调整条款
                      <select v-model="reopenClause" required>
                        <option disabled value="">选择需要调整的条款</option>
                        <option v-for="c in version.clauses" :key="c.id" :value="c.id">{{ c.id === '0' ? c.heading : '第 ' + c.id + ' 条 · ' + c.heading }}</option>
                      </select>
                    </label>
                    <label class="sr-field">调整原因
                      <textarea v-model.trim="reopenReason" rows="2" required maxlength="3000" placeholder="例如：双方同意调整付款周期"></textarea>
                    </label>
                    <div class="sr-escape-footer"><p>保存新版本后，需重新经过法务审查和审批。</p>
                      <button class="sr-ghost-btn" :disabled="busy || !reopenClause || !reopenReason">退回修订</button></div>
                  </form>
                  <form v-else class="sr-form" @submit.prevent="confirmedVoid && emit('action', 'void_contract', { text: voidReason })">
                    <label class="sr-field">作废原因
                      <textarea v-model.trim="voidReason" rows="2" required maxlength="500" placeholder="例如：双方决定终止签约"></textarea>
                    </label>
                    <label class="sr-void-confirm"><input v-model="confirmedVoid" type="checkbox" required>我确认结束本合同的签署流程。</label>
                    <div class="sr-escape-footer"><p>作废后保留合同和历史记录供查阅。</p>
                      <button class="sr-danger-btn" :disabled="busy || !voidReason || !confirmedVoid">确认作废合同</button></div>
                  </form>
                </template>
              </div>
            </details>
          </template>

          <!-- Ceremonial Signing Certificate Card (for Signed / Archived) -->
          <section v-else class="sr-receipt-card">
            <header class="sr-receipt-head">
              <div>
                <h2>签署登记存证记录</h2>
                <p>本版本已完成正式签署存证，履约负责人可按此签署本跟踪合同义务。</p>
              </div>
              <span class="sr-wax-stamp">已签署存证</span>
            </header>

            <template v-if="contract.signature">
              <div class="sr-stat-row">
                <div class="sr-stat-tile">
                  <span>签署方式</span>
                  <strong>{{ contract.signature.method === 'online' ? '双方线上电子签署' : '线下签署登记' }}</strong>
                </div>
                <div class="sr-stat-tile">
                  <span>签署版本</span>
                  <strong>V{{ contract.signature.version }}</strong>
                </div>
                <div v-if="contract.signature.at" class="sr-stat-tile">
                  <span>完成时间</span>
                  <strong>{{ new Date(contract.signature.at).toLocaleString('zh-CN', { hour12: false }) }}</strong>
                </div>
              </div>

              <div v-if="contract.online_signing?.parties?.length" class="sr-signers">
                <h3>双方落款记录</h3>
                <div class="sr-signers-grid">
                  <div v-for="(p, i) in contract.online_signing.parties" :key="i" class="sr-signer-card">
                    <span class="sr-signer-role">{{ i === 0 ? '我方签署人' : '相对方签署人' }}</span>
                    <strong>{{ p.name }}</strong>
                    <small v-if="p.at">已落款 · {{ new Date(p.at).toLocaleString('zh-CN', { hour12: false }) }}</small>
                  </div>
                </div>
              </div>

              <div class="sr-proof-panel">
                <div class="sr-proof-ico" aria-hidden="true">
                  <svg width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6">
                    <path d="M5 2.5h7l4 4v11a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 4 17.5v-13.5A1.5 1.5 0 0 1 5 2.5Z" />
                    <path d="M12 2.5v4h4" />
                  </svg>
                </div>
                <div class="sr-proof-copy">
                  <small>正式签署存证文件</small>
                  <strong>{{ contract.signature.proof || '未留存文件' }}</strong>
                </div>
                <div v-if="proofUrl" class="sr-proof-btns">
                  <button v-if="isHtmlProof" type="button" class="sr-card-cta gold" @click="openProofPreview">在线预览 →</button>
                  <a class="sr-ghost-btn" :href="proofUrl" :download="contract.signature.proof">下载凭证</a>
                </div>
              </div>
            </template>
            <p v-else class="sr-sub">该合同暂无可查阅的签署凭证。</p>
          </section>
        </div>

        <!-- Right Signing Document Preview Column -->
        <aside class="sr-detail-aside" aria-label="签署文本">
          <div class="sr-aside-head">
            <div>
              <h2>签署文本预览</h2>
              <small v-if="version">V{{ version.number }} · {{ version.clauses.length }} 条正文 · {{ version.attachments.length }} 份附件</small>
            </div>
          </div>

          <div v-if="version" class="sr-document-viewer" tabindex="0" role="region" aria-label="合同正文与附件">
            <div class="sr-aside-paper">
              <header class="sr-document-heading">
                <h3>{{ contract.title }}</h3>
                <p>合同编号 <span>{{ contract.id }}</span> · V{{ version.number }}</p>
              </header>
              <article v-for="c in version.clauses" :key="c.id" class="sr-aside-clause">
                <h4 v-if="c.id !== '0' || c.heading !== contract.title"><span v-if="c.id !== '0'">第 {{ c.id }} 条</span>{{ c.heading }}</h4>
                <p>{{ c.text }}</p>
              </article>
              <section v-if="version.attachments.length" class="sr-document-attachments" aria-label="合同附件">
                <h3>合同附件</h3>
                <article v-for="a in version.attachments" :key="a.id" class="sr-aside-clause">
                  <h4><span>附件 {{ a.id }}</span>{{ a.heading }}</h4>
                  <p>{{ a.text }}</p>
                </article>
              </section>
            </div>
          </div>
          <p v-else class="sr-document-empty">暂无可预览的合同版本。</p>

          <details v-if="cancellations.length" class="sr-cancel-box">
            <summary>签署邀请撤销记录 · {{ cancellations.length }}</summary>
            <div class="sr-cancel-list">
              <article v-for="(entry, i) in cancellations" :key="i">
                <strong>V{{ entry.version }} · {{ entry.name }} 撤销邀请</strong>
                <p>{{ new Date(entry.at).toLocaleString('zh-CN') }}<span v-if="entry.reason"> · {{ entry.reason }}</span></p>
              </article>
            </div>
          </details>
        </aside>
      </div>

      <!-- In-App Signed HTML Proof Preview Modal -->
      <Teleport to="body">
        <div v-if="previewOpen" class="sr-modal-mask" @click.self="previewOpen = false">
          <div class="sr-modal-box">
            <header class="sr-modal-head">
              <div class="sr-modal-title">
                <span class="sr-status-pill amber"><i aria-hidden="true"></i>签署存证预览</span>
                <strong>{{ contract.signature?.proof }}</strong>
              </div>
              <div class="sr-modal-actions">
                <a v-if="proofUrl" class="sr-ghost-btn" :href="proofUrl" :download="contract.signature?.proof">下载原文件</a>
                <button type="button" class="sr-ghost-btn" @click="previewOpen = false">关闭</button>
              </div>
            </header>
            <div class="sr-modal-body">
              <div v-if="previewLoading" class="sr-modal-state">正在加载签署凭证…</div>
              <div v-else-if="previewError" class="sr-modal-state error">{{ previewError }}</div>
              <iframe v-else class="sr-modal-frame" :srcdoc="previewHtml" sandbox="" title="签署凭证预览"></iframe>
            </div>
          </div>
        </div>
      </Teleport>
    </template>
  </div>
</template>

<style scoped>
/* Full-Bleed Obsidian × Ceremonial Gold Backdrop */
.sr-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background: radial-gradient(circle at 20% 14%, #221c15 0%, #101218 48%, #090a0e 100%);
  overflow: hidden;
}

.sr-glow-gold {
  position: absolute;
  left: -8%;
  top: -10%;
  width: 54vw;
  height: 52vh;
  background: radial-gradient(ellipse at center, rgba(245, 166, 35, 0.16) 0%, rgba(245, 166, 35, 0.03) 48%, transparent 74%);
  filter: blur(44px);
}

.sr-glow-emerald {
  position: absolute;
  right: -8%;
  bottom: -10%;
  width: 52vw;
  height: 52vh;
  background: radial-gradient(ellipse at center, rgba(52, 211, 153, 0.11) 0%, rgba(52, 211, 153, 0.02) 48%, transparent 74%);
  filter: blur(48px);
}

.sr-grid-floor {
  position: absolute;
  left: -20%;
  right: -20%;
  bottom: -18%;
  height: 54vh;
  opacity: 0.13;
  background-image:
    linear-gradient(rgba(248, 196, 86, 0.28) 1px, transparent 1px),
    linear-gradient(90deg, rgba(248, 196, 86, 0.28) 1px, transparent 1px);
  background-size: 56px 56px;
  transform: perspective(680px) rotateX(68deg);
  transform-origin: center bottom;
  mask-image: linear-gradient(180deg, transparent 0%, rgba(0, 0, 0, 0.85) 55%, transparent 100%);
}

.sr-page {
  position: relative;
  z-index: 2;
  width: 100%;
  max-width: 1288px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 18px;
  color: #f4f5f7;
  font-family: "Inter", "PingFang SC", "Microsoft YaHei UI", -apple-system, sans-serif;
}

/* Single Unified Floating Control Bar (1288px Locked) */
.sr-control-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 56px;
  padding: 8px 14px;
  border-radius: 999px;
  background: linear-gradient(180deg, rgba(30, 32, 40, 0.84) 0%, rgba(20, 22, 28, 0.90) 100%);
  border: 1px solid rgba(255, 255, 255, 0.11);
  box-shadow: 0 18px 40px -16px rgba(0, 0, 0, 0.54), inset 0 1px 0 rgba(255, 255, 255, 0.09);
  backdrop-filter: blur(20px);
  flex-wrap: wrap;
}

.sr-bar-left {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}

.sr-tabs {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.30);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.sr-tab {
  display: inline-flex !important;
  align-items: center;
  gap: 7px;
  padding: 6px 14px !important;
  border-radius: 999px !important;
  border: 1px solid transparent !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.62) !important;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s, color 0.16s, border-color 0.16s;
}

.sr-tab b {
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  opacity: 0.88;
}

.sr-tab.on {
  background: rgba(245, 166, 35, 0.18) !important;
  border-color: rgba(248, 196, 86, 0.42) !important;
  color: #ffe2a4 !important;
}

.sr-bar-meta {
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.50);
}

.sr-search-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.sr-search-ico {
  position: absolute;
  left: 13px;
  color: rgba(255, 255, 255, 0.45);
  pointer-events: none;
  z-index: 2;
}

.sr-search {
  width: 260px;
  height: 36px !important;
  padding: 0 28px 0 36px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.13) !important;
  background: rgba(11, 12, 16, 0.78) !important;
  color: #f4f5f7 !important;
  font-size: 12.5px !important;
  outline: none !important;
  transition: border-color 0.2s, width 0.24s;
}

.sr-search::placeholder {
  color: rgba(255, 255, 255, 0.38) !important;
}

.sr-search:focus {
  width: 300px;
  border-color: rgba(248, 196, 86, 0.56) !important;
}

.sr-search-clear {
  position: absolute;
  right: 10px;
  border: 0 !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.56) !important;
  font-size: 15px;
  cursor: pointer;
}

/* 2-Column 3D Tactile Signing Cards */
.sr-card-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
}

.sr-card {
  position: relative;
  padding: 22px 24px 18px;
  border-radius: 20px;
  background: linear-gradient(158deg, rgba(34, 37, 47, 0.88) 0%, rgba(19, 20, 26, 0.95) 100%);
  border: 1px solid rgba(255, 255, 255, 0.10);
  box-shadow: 0 22px 48px -20px rgba(0, 0, 0, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.10);
  display: flex;
  flex-direction: column;
  gap: 18px;
  overflow: hidden;
  cursor: pointer;
  transform-style: preserve-3d;
  will-change: transform;
  transition: transform 0.18s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.2s, box-shadow 0.2s;
}

.sr-card::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
}

.sr-card.is-pending::before {
  background: radial-gradient(circle at 10% 12%, rgba(245, 166, 35, 0.14) 0%, transparent 52%);
}

.sr-card.is-registered::before {
  background: radial-gradient(circle at 10% 12%, rgba(52, 211, 153, 0.12) 0%, transparent 52%);
}

.sr-card:hover {
  border-color: rgba(248, 196, 86, 0.44);
  box-shadow: 0 28px 56px -18px rgba(0, 0, 0, 0.78), 0 0 28px -10px rgba(245, 166, 35, 0.26);
}

.sr-card-glare {
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: var(--glare-op, 0);
  background: radial-gradient(280px circle at var(--mx, 50%) var(--my, 50%), rgba(248, 196, 86, 0.16), transparent 65%);
  transition: opacity 0.25s;
}

.sr-card-main {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  gap: 16px;
}

/* Embossed Ceremonial Seal Version Emblem */
.sr-seal-badge {
  flex: none;
  width: 64px;
  height: 70px;
  border-radius: 14px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  font-family: Georgia, "Songti SC", serif;
}

.sr-seal-badge.gold {
  background: linear-gradient(145deg, rgba(245, 180, 68, 0.22) 0%, rgba(168, 108, 22, 0.08) 100%);
  border: 1px solid rgba(248, 196, 86, 0.44);
  box-shadow: inset 0 1px 0 rgba(255, 236, 190, 0.28), 0 8px 18px -10px rgba(245, 166, 35, 0.45);
  color: #ffe2a4;
}

.sr-seal-badge.emerald {
  background: linear-gradient(145deg, rgba(52, 211, 153, 0.20) 0%, rgba(16, 120, 82, 0.08) 100%);
  border: 1px solid rgba(52, 211, 153, 0.38);
  box-shadow: inset 0 1px 0 rgba(167, 243, 208, 0.22);
  color: #6ee7b7;
}

.sr-seal-badge small {
  font-size: 10.5px;
  opacity: 0.78;
  font-family: "PingFang SC", sans-serif;
}

.sr-seal-badge strong {
  font-size: 22px;
  font-weight: 800;
  line-height: 1.1;
}

.sr-card-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sr-card-badges {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}

.sr-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}

.sr-status-pill i {
  width: 5.5px;
  height: 5.5px;
  border-radius: 50%;
}

.sr-status-pill.amber {
  background: rgba(245, 166, 35, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.34);
  color: #fcd388;
}

.sr-status-pill.amber i {
  background: #f59e0b;
  box-shadow: 0 0 7px rgba(245, 158, 11, 0.8);
}

.sr-status-pill.emerald {
  background: rgba(52, 211, 153, 0.14);
  border: 1px solid rgba(52, 211, 153, 0.32);
  color: #6ee7b7;
}

.sr-status-pill.emerald i {
  background: #34d399;
  box-shadow: 0 0 7px rgba(52, 211, 153, 0.8);
}

.sr-method-chip {
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.10);
  color: rgba(255, 255, 255, 0.62);
  font-size: 11px;
}

.sr-card-title {
  margin: 2px 0 0;
  font-size: 17.5px;
  font-weight: 760;
  color: #ffffff;
  line-height: 1.35;
}

.sr-card-party {
  margin: 0;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.58);
}

.sr-card-foot {
  position: relative;
  z-index: 1;
  padding-top: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.sr-card-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.46);
}

.sr-card-cta {
  display: inline-flex !important;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 16px !important;
  border-radius: 999px !important;
  font-size: 12.5px !important;
  font-weight: 750 !important;
  cursor: pointer;
  transition: transform 0.16s, filter 0.16s, background 0.16s;
}

.sr-card-cta.gold {
  border: 1px solid rgba(255, 228, 168, 0.45) !important;
  background: linear-gradient(135deg, #f8bc50 0%, #e08d16 100%) !important;
  color: #161006 !important;
  box-shadow: 0 6px 18px -6px rgba(245, 154, 8, 0.52);
}

.sr-card-cta.gold:hover {
  transform: translateY(-1px);
  filter: brightness(1.06);
}

.sr-card-cta.ghost {
  background: rgba(255, 255, 255, 0.07) !important;
  border: 1px solid rgba(255, 255, 255, 0.15) !important;
  color: rgba(255, 255, 255, 0.88) !important;
}

.sr-card-cta.ghost:hover {
  background: rgba(248, 196, 86, 0.16) !important;
  border-color: rgba(248, 196, 86, 0.40) !important;
  color: #ffe2a4 !important;
}

/* Empty State */
.sr-empty {
  padding: 72px 24px;
  border-radius: 22px;
  background: linear-gradient(166deg, rgba(30, 32, 40, 0.78) 0%, rgba(19, 20, 26, 0.88) 100%);
  border: 1px solid rgba(255, 255, 255, 0.10);
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 10px;
}

.sr-empty-orb {
  width: 56px;
  height: 56px;
  border-radius: 50%;
  background: linear-gradient(145deg, rgba(248, 196, 86, 0.18), rgba(52, 211, 153, 0.12));
  border: 1px solid rgba(248, 196, 86, 0.34);
  color: #ffe2a4;
  display: grid;
  place-items: center;
  margin-bottom: 4px;
}

.sr-empty strong {
  font-size: 16px;
  color: #ffffff;
}

.sr-empty p {
  margin: 0;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.54);
  max-width: 440px;
}

/* ==========================================================================
   DETAIL VIEW: Executive Signing & Certificate Studio
   ========================================================================== */
.sr-cmd-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 62px;
  padding: 10px 18px 10px 14px;
  border-radius: 18px;
  background: linear-gradient(180deg, rgba(30, 32, 40, 0.88) 0%, rgba(20, 22, 28, 0.94) 100%);
  border: 1px solid rgba(255, 255, 255, 0.11);
  box-shadow: 0 18px 40px -18px rgba(0, 0, 0, 0.58), inset 0 1px 0 rgba(255, 255, 255, 0.09);
  flex-wrap: wrap;
}

.sr-cmd-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.sr-cmd-back {
  width: 34px;
  height: 34px;
  padding: 0 !important;
  border-radius: 50% !important;
  background: rgba(255, 255, 255, 0.06) !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  color: rgba(255, 255, 255, 0.84) !important;
  display: inline-grid;
  place-items: center;
  cursor: pointer;
}

.sr-cmd-back:hover {
  background: rgba(248, 196, 86, 0.16) !important;
  border-color: rgba(248, 196, 86, 0.42) !important;
  color: #ffe2a4 !important;
}

.sr-cmd-id {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sr-cmd-title-row {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}

.sr-cmd-title-row h1 {
  margin: 0;
  font-size: 18px;
  font-weight: 800;
  color: #ffffff;
}

.sr-ver-chip {
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.88);
  font-size: 11.5px;
  font-weight: 700;
}

.sr-cmd-meta {
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.54);
}

.sr-ghost-btn {
  display: inline-flex !important;
  align-items: center;
  justify-content: center;
  height: 34px;
  padding: 0 14px !important;
  border-radius: 999px !important;
  background: rgba(255, 255, 255, 0.06) !important;
  border: 1px solid rgba(255, 255, 255, 0.15) !important;
  color: rgba(255, 255, 255, 0.88) !important;
  font-size: 12.5px !important;
  font-weight: 600 !important;
  text-decoration: none !important;
  cursor: pointer;
  transition: background 0.16s, border-color 0.16s;
}

.sr-ghost-btn:hover {
  background: rgba(248, 196, 86, 0.16) !important;
  border-color: rgba(248, 196, 86, 0.42) !important;
  color: #ffe2a4 !important;
}

.sr-danger-btn {
  height: 34px;
  padding: 0 14px !important;
  border-radius: 999px !important;
  background: rgba(244, 63, 94, 0.14) !important;
  border: 1px solid rgba(251, 113, 133, 0.34) !important;
  color: #fda4af !important;
  font-size: 12.5px !important;
  font-weight: 650 !important;
  cursor: pointer;
}

.sr-detail-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.32fr) minmax(320px, 0.78fr);
  gap: 18px;
  align-items: start;
}

.sr-detail-main {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}

.sr-method-tabs {
  display: inline-flex;
  align-self: flex-start;
  padding: 3px;
  border-radius: 999px;
  background: rgba(16, 17, 22, 0.80);
  border: 1px solid rgba(255, 255, 255, 0.10);
  gap: 4px;
}

.sr-method-tabs button {
  padding: 7px 16px !important;
  border-radius: 999px !important;
  border: 1px solid transparent !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.62) !important;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.sr-method-tabs button.on {
  background: rgba(245, 166, 35, 0.18) !important;
  border-color: rgba(248, 196, 86, 0.42) !important;
  color: #ffe2a4 !important;
}

.sr-upload-card {
  padding: 22px 24px !important;
}

.sr-sub {
  margin: 4px 0 14px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.62);
}

.sr-form {
  display: grid;
  gap: 12px;
}

.sr-file-drop {
  padding: 18px;
  border-radius: 14px;
  border: 1px dashed rgba(248, 196, 86, 0.36);
  background: rgba(245, 166, 35, 0.05);
  display: grid;
  gap: 10px;
  font-size: 13px;
  color: #ffe2a4 !important;
}

.sr-submit-btn {
  justify-self: start;
  height: 38px;
  padding: 0 20px !important;
}

.sr-escape-box {
  border-radius: 16px;
  background: rgba(22, 24, 30, 0.86);
  border: 1px solid rgba(255, 255, 255, 0.09);
  overflow: hidden;
}

.sr-escape-box > summary {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 13px 18px;
  cursor: pointer;
  list-style: none;
  font-size: 13px;
  font-weight: 650;
  color: rgba(255, 255, 255, 0.78);
}

.sr-escape-box > summary::-webkit-details-marker {
  display: none;
}

.sr-escape-body {
  padding: 14px 18px 18px;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  display: grid;
  gap: 16px;
}

.sr-escape-chevron {
  width: 8px; height: 8px; border-right: 1px solid #c9aa75;
  border-bottom: 1px solid #c9aa75; transform: rotate(45deg);
}
.sr-escape-box[open] .sr-escape-chevron { transform: rotate(225deg); }
.sr-escape-options { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.sr-escape-options button {
  display: grid; gap: 3px; padding: 10px 12px; text-align: left;
  background: #1e2027; color: #ececf0; border: 1px solid #3c3e46; border-radius: 8px;
}
.sr-escape-options button span { font-size: 12px; color: #c0c0c8; }
.sr-escape-options button[aria-pressed="true"] { background: #30291e; border-color: #927341; color: #ffdc9c; }
.sr-escape-options .sr-option-void[aria-pressed="true"] { background: #38242a; border-color: #995762; color: #ffc4c9; }
.sr-escape-footer { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
.sr-escape-footer p, .sr-escape-notice { margin: 0; color: #c5c5cc; font-size: 12px; }
.sr-escape-footer button { margin-left: auto; width: auto; }
.sr-void-confirm { display: flex; gap: 8px; align-items: center; font-size: 13px; color: #f3d9db; }
.sr-void-confirm input { width: auto; accent-color: #e99da5; }
.sr-escape-box .sr-field textarea {
  width: 100%; resize: vertical; padding: 9px 12px;
  color: #f2f2f5; background: #101117; border: 1px solid #40424b; border-radius: 8px;
}

.sr-field {
  display: grid;
  gap: 6px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.76);
}

.sr-field input,
.sr-field select {
  padding: 9px 12px !important;
  border-radius: 10px !important;
  background: rgba(10, 11, 16, 0.84) !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  color: #f4f5f7 !important;
}

/* Ceremonial Obsidian-Gold Certificate Card */
.sr-receipt-card {
  padding: 24px 26px;
  border-radius: 20px;
  background: linear-gradient(160deg, rgba(34, 36, 44, 0.90) 0%, rgba(19, 20, 26, 0.96) 100%);
  border: 1px solid rgba(248, 196, 86, 0.24);
  box-shadow: 0 24px 52px -22px rgba(0, 0, 0, 0.68), inset 0 1px 0 rgba(255, 232, 184, 0.12);
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.sr-receipt-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding-bottom: 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.sr-receipt-head h2 {
  margin: 0 0 4px;
  font-size: 19px;
  font-weight: 800;
  color: #ffffff;
}

.sr-receipt-head p {
  margin: 0;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.58);
}

.sr-wax-stamp {
  flex: none;
  padding: 5px 12px;
  border: 2px double rgba(52, 211, 153, 0.62);
  border-radius: 6px;
  background: rgba(52, 211, 153, 0.12);
  color: #6ee7b7;
  font-family: "Songti SC", Georgia, serif;
  font-size: 12.5px;
  font-weight: 700;
  letter-spacing: 0.12em;
  transform: rotate(-3deg);
}

.sr-stat-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.sr-stat-tile {
  padding: 12px 14px;
  border-radius: 12px;
  background: rgba(0, 0, 0, 0.26);
  border: 1px solid rgba(255, 255, 255, 0.07);
  display: grid;
  gap: 4px;
}

.sr-stat-tile span {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.48);
}

.sr-stat-tile strong {
  font-size: 14px;
  color: #ffffff;
  font-variant-numeric: tabular-nums;
}

.sr-signers h3 {
  margin: 0 0 10px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.68);
}

.sr-signers-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.sr-signer-card {
  padding: 12px 14px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-left: 3px solid #34d399;
  display: grid;
  gap: 3px;
}

.sr-signer-card:nth-child(2) {
  border-left-color: #f5b444;
}

.sr-signer-role {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.48);
}

.sr-signer-card strong {
  font-size: 14.5px;
  color: #ffffff;
}

.sr-signer-card small {
  font-size: 11.5px;
  color: #6ee7b7;
}

.sr-proof-panel {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px 16px;
  border-radius: 14px;
  background: linear-gradient(135deg, rgba(245, 166, 35, 0.10) 0%, rgba(16, 18, 24, 0.85) 100%);
  border: 1px solid rgba(248, 196, 86, 0.26);
  flex-wrap: wrap;
}

.sr-proof-ico {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  background: rgba(245, 166, 35, 0.16);
  color: #fcd388;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.sr-proof-copy {
  flex: 1;
  min-width: 180px;
  display: grid;
  gap: 2px;
}

.sr-proof-copy small {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.50);
}

.sr-proof-copy strong {
  font-size: 13.5px;
  color: #ffffff;
  overflow-wrap: anywhere;
}

.sr-proof-btns {
  display: flex;
  align-items: center;
  gap: 8px;
}

/* Right Signing Document Aside */
.sr-detail-aside {
  border-radius: 20px;
  background: linear-gradient(166deg, rgba(28, 30, 38, 0.88) 0%, rgba(18, 19, 25, 0.94) 100%);
  border: 1px solid rgba(255, 255, 255, 0.10);
  box-shadow: 0 22px 48px -20px rgba(0, 0, 0, 0.62);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.sr-aside-head {
  padding: 15px 18px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.sr-aside-head h2 {
  margin: 0 0 2px;
  font-size: 14.5px;
  font-weight: 750;
  color: #ffffff;
}

.sr-aside-head small {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.48);
}

.sr-document-viewer {
  max-height: min(68vh, 740px);
  overflow: auto;
  padding: clamp(8px, 1vw, 16px);
  background: #101117;
  scrollbar-color: #676875 #181a20;
}
.sr-document-viewer:focus-visible { outline: 2px solid #e6b259; outline-offset: -3px; }
.sr-aside-paper {
  padding: clamp(16px, 2.1vw, 34px);
  background: #fffdf8;
  border: 1px solid #e4dccb;
  border-radius: 3px;
  font-family: "Noto Serif SC", "Songti SC", SimSun, serif;
  overflow-wrap: anywhere;
}
.sr-document-heading { text-align:center; border-bottom:1px solid #cdbd9f; margin-bottom:18px; padding-bottom:14px; }
.sr-document-heading h3 { margin:0 0 8px; color:#211c16; font-size:clamp(1.05rem,1.55vw,1.35rem); line-height:1.5; }
.sr-document-heading p { margin:0; color:#5f564a; font:.78rem/1.6 system-ui,sans-serif; }
.sr-aside-clause + .sr-aside-clause { margin-top:16px; }
.sr-aside-clause h4 { margin:0 0 5px; color:#211c16; font-size:.94rem; line-height:1.55; }
.sr-aside-clause h4 span { margin-inline-end:.7em; }
.sr-aside-clause p { margin:0; color:#302a25; font-size:.91rem; line-height:1.85; white-space:pre-wrap; }
.sr-document-attachments { margin-top:22px; padding-top:14px; border-top:1px solid #d5c9b4; }
.sr-document-attachments h3 { margin:0 0 12px; font-size:1rem; color:#211c16; }
.sr-document-empty { margin:0; padding:16px 18px; color:#c5c5cb; }

.sr-cancel-box {
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  padding: 10px 16px;
}

.sr-cancel-box summary {
  cursor: pointer;
  font-size: 12.5px;
  color: #fcd388;
}

.sr-cancel-list {
  margin-top: 8px;
  display: grid;
  gap: 8px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.72);
}

/* Modal */
.sr-modal-mask {
  position: fixed;
  inset: 0;
  z-index: 2200;
  background: rgba(6, 7, 10, 0.78);
  backdrop-filter: blur(8px);
  display: grid;
  place-items: center;
  padding: 24px;
}

.sr-modal-box {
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

.sr-modal-head {
  padding: 14px 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.09);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.sr-modal-title {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.sr-modal-title strong {
  color: #ffffff;
  font-size: 14px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sr-modal-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.sr-modal-body {
  flex: 1;
  background: #ffffff;
}

.sr-modal-state {
  height: 100%;
  display: grid;
  place-items: center;
  background: #14161e;
  color: rgba(255, 255, 255, 0.72);
  font-size: 14px;
}

.sr-modal-state.error {
  color: #fda4af;
}

.sr-modal-frame {
  width: 100%;
  height: 100%;
  border: 0;
  background: #ffffff;
}

@media (max-width: 960px) {
  .sr-card-grid,
  .sr-detail-grid,
  .sr-stat-row,
  .sr-signers-grid {
    grid-template-columns: 1fr;
  }
}
</style>
