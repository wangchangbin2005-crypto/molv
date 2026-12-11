<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import type { Contract } from './types'

const props = defineProps<{ contract: Contract }>()
const emit = defineEmits<{ refresh: [] }>()

const names = ref(['', ''])
const links = ref<Record<string, string>>({})
const pending = ref(false)
const message = ref('')
const messageKind = ref<'info' | 'error'>('info')
const cancelling = ref(false)
const reason = ref('')
const copiedIndex = ref<number | null>(null)
let copyTimer: ReturnType<typeof setTimeout> | null = null

const signedCount = computed(() => (props.contract.online_signing?.parties || []).filter(p => Boolean(p.at)).length)
const partiallySigned = computed(() => signedCount.value > 0)
const signingStep = computed(() => {
  if (!props.contract.online_signing) return 1
  if (signedCount.value >= 2) return 3
  return 2
})

function formatTime(raw?: string) {
  if (!raw) return ''
  return raw.replace('T', ' ').slice(0, 16)
}

async function cancelInvite() {
  pending.value = true
  message.value = ''
  messageKind.value = 'info'
  try {
    const r = await fetch('/api/contracts/' + encodeURIComponent(props.contract.id) + '/sign-links/cancel', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ version: props.contract.submitted, rev: props.contract.rev, reason: reason.value }),
    })
    const data = await r.json()
    if (!r.ok) throw Error(typeof data.detail === 'string' ? data.detail : '撤销邀请失败')
    names.value = props.contract.online_signing?.parties.map(p => p.name) || ['', '']
    links.value = {}
    cancelling.value = false
    reason.value = ''
    message.value = '旧链接已失效，可更正姓名重新邀请，或登记线下文件。'
    emit('refresh')
  } catch (e) {
    messageKind.value = 'error'
    message.value = e instanceof Error ? e.message : String(e)
  } finally {
    pending.value = false
  }
}

async function issue() {
  pending.value = true
  message.value = ''
  messageKind.value = 'info'
  try {
    const r = await fetch('/api/contracts/' + encodeURIComponent(props.contract.id) + '/sign-links', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ version: props.contract.submitted, rev: props.contract.rev, names: names.value }),
    })
    const data = await r.json()
    if (!r.ok) throw Error(typeof data.detail === 'string' ? data.detail : '无法生成签署邀请')
    links.value = Object.fromEntries(Object.entries(data.links).map(([k, t]) => [k, location.origin + '/sign.html#' + t]))
    message.value = '双方专属签署链接已生成，请分别发送给对应签署人。'
    emit('refresh')
  } catch (e) {
    messageKind.value = 'error'
    message.value = e instanceof Error ? e.message : String(e)
  } finally {
    pending.value = false
  }
}

async function copy(url: string, idx: number) {
  try {
    await navigator.clipboard.writeText(url)
    copiedIndex.value = idx
    messageKind.value = 'info'
    message.value = (idx === 0 ? '我方' : '相对方') + '签署链接已复制到剪贴板'
    if (copyTimer) clearTimeout(copyTimer)
    copyTimer = setTimeout(() => {
      if (copiedIndex.value === idx) copiedIndex.value = null
    }, 2200)
  } catch {
    messageKind.value = 'error'
    message.value = '请在签署入口上右键复制链接地址'
  }
}

onBeforeUnmount(() => {
  if (copyTimer) clearTimeout(copyTimer)
})
</script>

<template>
  <section class="panel section os-signing">
    <header class="os-head">
      <div>
        <h2>线上电子签署</h2>
        <p>登记双方签署人并签发专属链接，双方完成签署后合同自动移交履约。</p>
      </div>
      <span class="os-version-badge">获批版 V{{ contract.submitted }}</span>
    </header>

    <!-- 极简三阶段签署仪轨 -->
    <ol class="os-rail" aria-label="签署进度">
      <li :class="{ done: signingStep > 1, active: signingStep === 1 }">
        <span class="os-step-dot">1</span>
        <span class="os-step-label">登记签署人</span>
      </li>
      <li :class="{ done: signingStep > 2, active: signingStep === 2 }">
        <span class="os-step-dot">2</span>
        <span class="os-step-label">双方电子签署<em v-if="contract.online_signing" class="os-step-count">{{ signedCount }}/2</em></span>
      </li>
      <li :class="{ active: signingStep === 3 }">
        <span class="os-step-dot">3</span>
        <span class="os-step-label">自动移交履约</span>
      </li>
    </ol>

    <form @submit.prevent="issue">
      <!-- 单一容器 1px 细线双席位（无盒套盒） -->
      <div class="os-parties">
        <div
          v-for="(party, i) in ['我方', contract.party]"
          :key="i"
          class="os-seat"
          :class="{ signed: Boolean(contract.online_signing?.parties[i]?.at) }"
        >
          <div class="os-seat-head">
            <div class="os-seat-role">
              <span class="os-seat-title">{{ i === 0 ? '我方签署人' : '相对方签署人' }}</span>
              <span class="os-seat-org">{{ i === 0 ? '发起方' : party }}</span>
            </div>
            <span
              v-if="contract.online_signing"
              class="os-state-tag"
              :class="contract.online_signing.parties[i]?.at ? 'is-signed' : 'is-pending'"
            >
              <span class="os-state-dot" aria-hidden="true"></span>
              {{ contract.online_signing.parties[i]?.at ? '已签署' : '待签署' }}
            </span>
          </div>

          <div class="os-seat-body">
            <input
              v-if="!contract.online_signing"
              :aria-label="i === 0 ? '我方签署人' : '相对方签署人'"
              type="text"
              v-model.trim="names[i]"
              required
              maxlength="80"
              placeholder="填写实际签署人姓名"
            />
            <div v-else class="os-signer-locked">
              <strong>{{ contract.online_signing.parties[i]?.name }}</strong>
              <span v-if="contract.online_signing.parties[i]?.at" class="os-signed-at">
                签署于 {{ formatTime(contract.online_signing.parties[i]?.at) }}
              </span>
              <span v-else class="os-await-note">等待对方进入签署室完成手写签字</span>
            </div>
          </div>

          <div v-if="links[i] && !contract.online_signing?.parties[i]?.at" class="os-link-bar">
            <a :href="links[i]" target="_blank" rel="noreferrer" class="os-link-open">打开签署页 ↗</a>
            <button
              type="button"
              class="os-link-copy"
              :class="{ copied: copiedIndex === i }"
              @click="copy(links[i], i)"
            >
              {{ copiedIndex === i ? '✓ 已复制' : '复制链接' }}
            </button>
          </div>
        </div>
      </div>

      <div class="os-footer">
        <p>
          {{ contract.online_signing
            ? '链接有效期 72 小时，重新生成将替换未签方的旧链接。'
            : '链接生成后请分别交给对应签署人，无需登录系统即可完成签署。' }}
        </p>
        <button class="os-btn-primary" :disabled="pending || cancelling">
          {{ pending ? '正在生成…' : contract.online_signing ? '重新生成待签链接' : '生成双方签署链接' }}
        </button>
      </div>
    </form>

    <div v-if="contract.online_signing" class="os-controls">
      <button
        v-if="!cancelling"
        type="button"
        class="os-btn-danger-ghost"
        :disabled="pending"
        @click="cancelling = true"
      >
        {{ partiallySigned ? '作废本轮签署' : '撤销签署邀请' }}
      </button>

      <form v-else class="os-cancel-panel" @submit.prevent="cancelInvite">
        <p class="os-cancel-note">
          本轮邀请链接将立即失效。{{ partiallySigned
            ? '已签方的记录将留档保留，重新发起后双方均需重新签署。'
            : '撤销后可更正签署人姓名，或改为线下签署登记。' }}
        </p>
        <label v-if="partiallySigned" class="os-cancel-field">
          <span>作废原因</span>
          <input type="text" v-model.trim="reason" required maxlength="500" placeholder="请简述作废本轮签署的原因" />
        </label>
        <div class="os-cancel-actions">
          <button class="os-btn-danger" :disabled="pending || (partiallySigned && !reason)">
            确认{{ partiallySigned ? '作废' : '撤销' }}
          </button>
          <button type="button" class="os-btn-ghost" :disabled="pending" @click="cancelling = false">返回</button>
        </div>
      </form>
    </div>

    <p v-if="message" role="status" class="os-status" :class="'is-' + messageKind">{{ message }}</p>
  </section>
</template>

<style scoped>
.os-signing {
  background: #111216 !important;
  border: 1px solid rgba(255, 255, 255, 0.09) !important;
  border-radius: 14px !important;
  padding: 22px 24px !important;
  color: #eef0f4 !important;
  box-shadow: none !important;
}

.os-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 14px;
  flex-wrap: wrap;
}

.os-head h2 {
  margin: 0 !important;
  font-size: 16.5px !important;
  font-weight: 650 !important;
  color: #f6f7fa !important;
  letter-spacing: 0.01em;
}

.os-head p {
  margin: 5px 0 0 !important;
  font-size: 13px !important;
  line-height: 1.55 !important;
  color: rgba(255, 255, 255, 0.56) !important;
}

.os-version-badge {
  flex: none;
  padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid rgba(244, 198, 104, 0.30);
  background: rgba(244, 198, 104, 0.09);
  color: #f3d08b;
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

/* 三阶段签署仪轨 */
.os-rail {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0;
  list-style: none;
  margin: 18px 0 16px;
  padding: 12px 14px;
  border-radius: 10px;
  background: #0c0d11;
  border: 1px solid rgba(255, 255, 255, 0.07);
}

.os-rail li {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: rgba(255, 255, 255, 0.42);
  font-size: 12.5px;
}

.os-rail li + li {
  padding-left: 14px;
  border-left: 1px solid rgba(255, 255, 255, 0.07);
}

.os-step-dot {
  flex: none;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.03);
  color: rgba(255, 255, 255, 0.50);
  transition: border-color 0.2s ease, background-color 0.2s ease, color 0.2s ease;
}

.os-rail li.active {
  color: #f4e3bc;
  font-weight: 600;
}

.os-rail li.active .os-step-dot {
  border-color: rgba(244, 198, 104, 0.55);
  background: rgba(244, 198, 104, 0.16);
  color: #f7d58b;
}

.os-rail li.done {
  color: #96e4c5;
}

.os-rail li.done .os-step-dot {
  border-color: rgba(52, 211, 153, 0.45);
  background: rgba(52, 211, 153, 0.14);
  color: #6ee7b7;
}

.os-step-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.os-step-count {
  font-style: normal;
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(244, 198, 104, 0.12);
  color: #f5cd7c;
}

/* 双席位一体化容器（无盒套盒） */
.os-parties {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-radius: 10px;
  overflow: hidden;
  background: #0d0e12;
  margin: 0 0 18px;
}

.os-seat {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
  padding: 16px 18px;
  transition: background-color 0.2s ease;
}

.os-seat + .os-seat {
  border-left: 1px solid rgba(255, 255, 255, 0.08);
}

.os-seat.signed {
  background: rgba(52, 211, 153, 0.03);
}

.os-seat-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
}

.os-seat-role {
  display: grid;
  gap: 3px;
  min-width: 0;
}

.os-seat-title {
  font-size: 13.5px;
  font-weight: 650;
  color: #f3f4f8;
}

.os-seat-org {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.48);
  overflow-wrap: anywhere;
}

.os-state-tag {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 8px;
  border-radius: 5px;
  font-size: 11.5px;
  font-weight: 600;
  border: 1px solid transparent;
}

.os-state-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.os-state-tag.is-pending {
  background: rgba(245, 184, 72, 0.11);
  border-color: rgba(245, 184, 72, 0.28);
  color: #f4c973;
}

.os-state-tag.is-pending .os-state-dot {
  background: #f0b646;
}

.os-state-tag.is-signed {
  background: rgba(52, 211, 153, 0.12);
  border-color: rgba(52, 211, 153, 0.30);
  color: #6ee7b7;
}

.os-state-tag.is-signed .os-state-dot {
  background: #34d399;
}

.os-seat-body {
  margin-top: auto;
}

.os-seat-body input {
  width: 100%;
  padding: 9px 12px !important;
  border-radius: 8px !important;
  background: #14161d !important;
  border: 1px solid rgba(255, 255, 255, 0.12) !important;
  color: #f4f5f8 !important;
  font-size: 13.5px;
  transition: border-color 0.16s ease;
}

.os-seat-body input::placeholder {
  color: rgba(255, 255, 255, 0.34) !important;
}

.os-seat-body input:focus {
  outline: none !important;
  border-color: rgba(244, 198, 104, 0.52) !important;
}

.os-signer-locked {
  display: grid;
  gap: 4px;
}

.os-signer-locked strong {
  font-size: 15px;
  font-weight: 650;
  color: #ffffff !important;
  letter-spacing: 0.01em;
}

.os-signed-at {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: #79e2bc;
}

.os-await-note {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.46);
}

.os-link-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
}

.os-link-open {
  display: inline-flex;
  align-items: center;
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid rgba(244, 198, 104, 0.34);
  background: rgba(244, 198, 104, 0.09);
  color: #f6d591;
  font-size: 12.5px;
  font-weight: 600;
  text-decoration: none;
  transition: background-color 0.16s ease, border-color 0.16s ease;
}

.os-link-open:hover {
  background: rgba(244, 198, 104, 0.18);
  border-color: rgba(244, 198, 104, 0.52);
}

.os-link-copy {
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.04);
  color: rgba(255, 255, 255, 0.78);
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
}

.os-link-copy:hover {
  background: rgba(255, 255, 255, 0.09);
  color: #ffffff;
}

.os-link-copy.copied {
  border-color: rgba(52, 211, 153, 0.42);
  background: rgba(52, 211, 153, 0.12);
  color: #7ee7c0;
}

.os-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  padding-top: 15px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

.os-footer p {
  margin: 0 !important;
  font-size: 12.5px !important;
  line-height: 1.55 !important;
  color: rgba(255, 255, 255, 0.54) !important;
}

.os-btn-primary {
  margin-left: auto;
  padding: 9px 18px;
  border-radius: 8px;
  border: 1px solid rgba(245, 200, 112, 0.44);
  background: linear-gradient(180deg, #e7b556 0%, #cf9532 100%);
  color: #151108;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
  transition: filter 0.16s ease, opacity 0.16s ease;
}

.os-btn-primary:hover:not(:disabled) {
  filter: brightness(1.06);
}

.os-btn-primary:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.os-controls {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.os-btn-danger-ghost {
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid transparent;
  background: transparent;
  color: rgba(252, 165, 165, 0.78);
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
}

.os-btn-danger-ghost:hover:not(:disabled) {
  background: rgba(248, 113, 113, 0.10);
  border-color: rgba(248, 113, 113, 0.26);
  color: #fca5a5;
}

.os-cancel-panel {
  padding: 14px 16px;
  border-radius: 10px;
  background: rgba(248, 113, 113, 0.06);
  border: 1px solid rgba(248, 113, 113, 0.22);
  display: grid;
  gap: 12px;
}

.os-cancel-note {
  margin: 0 !important;
  font-size: 12.5px !important;
  line-height: 1.55 !important;
  color: #f4c6c6 !important;
}

.os-cancel-field {
  display: grid;
  gap: 6px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.72) !important;
}

.os-cancel-field input {
  width: 100%;
  padding: 8px 11px !important;
  border-radius: 8px !important;
  background: #111216 !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  color: #f4f5f8 !important;
}

.os-cancel-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.os-btn-danger {
  padding: 7px 14px;
  border-radius: 7px;
  border: 1px solid rgba(248, 113, 113, 0.42);
  background: rgba(248, 113, 113, 0.16);
  color: #fecaca;
  font-size: 12.5px;
  font-weight: 650;
  cursor: pointer;
}

.os-btn-danger:hover:not(:disabled) {
  background: rgba(248, 113, 113, 0.24);
}

.os-btn-danger:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.os-btn-ghost {
  padding: 7px 12px;
  border-radius: 7px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: transparent;
  color: rgba(255, 255, 255, 0.72);
  font-size: 12.5px;
  cursor: pointer;
}

.os-btn-ghost:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.06);
  color: #ffffff;
}

.os-status {
  margin: 14px 0 0 !important;
  padding: 9px 12px;
  border-radius: 8px;
  font-size: 12.5px !important;
  line-height: 1.5;
}

.os-status.is-info {
  background: rgba(244, 198, 104, 0.08);
  border: 1px solid rgba(244, 198, 104, 0.24);
  color: #f3d79b !important;
}

.os-status.is-error {
  background: rgba(248, 113, 113, 0.10);
  border: 1px solid rgba(248, 113, 113, 0.28);
  color: #fca5a5 !important;
}

@media (max-width: 640px) {
  .os-signing {
    padding: 16px !important;
  }
  .os-rail {
    grid-template-columns: 1fr;
    gap: 8px;
  }
  .os-rail li + li {
    padding-left: 0;
    padding-top: 8px;
    border-left: 0;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
  }
  .os-parties {
    grid-template-columns: 1fr;
  }
  .os-seat + .os-seat {
    border-left: 0;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
  }
  .os-btn-primary {
    width: 100%;
    margin-left: 0;
  }
}
</style>
