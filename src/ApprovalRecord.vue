<script setup lang="ts">
import { computed } from 'vue'
import type { Contract } from './types'

const props = defineProps<{ contract: Contract; index: number }>()
defineEmits<{ back: [] }>()
const entry = computed(() => props.contract.approvals[props.index])
const returned = computed(() => entry.value?.decision === 'return_approval')
const signature = computed(() => props.contract.signature?.version === entry.value?.version ? props.contract.signature : null)
function formatTime(at: string) { return new Date(at).toLocaleString('zh-CN', { hour12: false }) }
</script>

<template>
  <Teleport to="body">
    <div class="apr-ambient-bg" aria-hidden="true">
      <div class="apr-orb apr-orb-a"></div>
      <div class="apr-orb apr-orb-b"></div>
      <div class="apr-grid-lines"></div>
    </div>
  </Teleport>

  <section class="apr-stage">
    <div class="apr-top-bar">
      <button type="button" class="apr-back-btn" @click="$emit('back')">← 返回审批与签署记录</button>
    </div>

    <article v-if="entry" class="apr-folio">
      <header class="apr-cover">
        <span class="apr-seal" aria-hidden="true">律</span>
        <div class="apr-cover-main">
          <p class="apr-cover-type">CONTRACT APPROVAL RECEIPT · 合同审批回执</p>
          <h1>{{ contract.title }}</h1>
        </div>
        <div class="apr-cover-id">
          <span>合同编号</span>
          <code>{{ contract.id }}</code>
        </div>
      </header>

      <div class="apr-leaf">
        <header class="apr-leaf-head">
          <h2>审批决策凭证</h2>
          <span class="apr-stamp" :class="{ returned }">{{ returned ? '退回修订' : '审批通过' }}</span>
        </header>

        <dl class="apr-facts">
          <dt>相对方</dt><dd>{{ contract.party }}</dd>
          <dt>审批版本</dt><dd><b class="apr-edition">V{{ entry.version }}</b></dd>
          <dt>决定人</dt><dd>{{ entry.name || '历史记录未登记姓名' }}</dd>
          <dt>审批时间</dt><dd><time :datetime="entry.at">{{ formatTime(entry.at) }}</time></dd>
        </dl>

        <section class="apr-opinion">
          <h3>{{ returned ? '退回意见' : '审批意见' }}</h3>
          <p>{{ entry.text || '未附加意见' }}</p>
        </section>

        <details v-if="entry.accepted_exceptions?.length" class="apr-exceptions">
          <summary>审批人接受的事项 · {{ entry.accepted_exceptions.length }} 项</summary>
          <div class="apr-exc-list">
            <p v-for="(x, i) in entry.accepted_exceptions" :key="i">{{ x.issue }}</p>
          </div>
        </details>

        <section v-if="!returned" class="apr-sign-entry">
          <h3>签署存证记录</h3>
          <p v-if="!signature" class="apr-pending">
            <i aria-hidden="true"></i>V{{ entry.version }} 待经办人登记签署
          </p>
          <dl v-else class="apr-facts">
            <template v-if="signature.at"><dt>登记时间</dt><dd>{{ formatTime(signature.at) }}</dd></template>
            <dt>签署凭证</dt>
            <dd>
              <a
                v-if="signature.proof_id"
                :href="'/api/contracts/' + encodeURIComponent(contract.id) + '/proof-files/' + encodeURIComponent(signature.proof_id)"
              >
                {{ signature.proof }} ↓
              </a>
              <template v-else>{{ signature.proof }}</template>
            </dd>
          </dl>
        </section>
      </div>
    </article>

    <div v-else class="apr-empty">未找到这次审批记录。</div>
  </section>
</template>

<style scoped>
.apr-ambient-bg {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background: radial-gradient(circle at 18% 12%, #211a12 0%, #111319 46%, #0a0b0f 100%);
  overflow: hidden;
}
.apr-orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(95px);
  opacity: 0.34;
}
.apr-orb-a {
  width: 500px;
  height: 500px;
  top: -150px;
  right: 10%;
  background: radial-gradient(circle, rgba(240, 179, 71, 0.4), transparent 70%);
}
.apr-orb-b {
  width: 440px;
  height: 440px;
  bottom: -160px;
  left: 8%;
  background: radial-gradient(circle, rgba(38, 168, 120, 0.28), transparent 70%);
}
.apr-grid-lines {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.022) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.022) 1px, transparent 1px);
  background-size: 64px 64px;
  mask-image: radial-gradient(ellipse 80% 60% at 50% 20%, #000 35%, transparent 100%);
}

.apr-stage {
  position: relative;
  z-index: 1;
  max-width: 1288px;
  margin: 0 auto;
  display: grid;
  gap: 16px;
}
.apr-top-bar {
  display: flex;
  align-items: center;
}
.apr-back-btn {
  padding: 8px 16px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.86);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s, border-color 0.16s, color 0.16s;
}
.apr-back-btn:hover {
  background: rgba(244, 184, 78, 0.16);
  border-color: rgba(244, 184, 78, 0.42);
  color: #fde0a1;
}

/* Executive Obsidian-Gold Cover + Warm Ivory Official Receipt Leaf */
.apr-folio {
  max-width: 1060px;
  width: 100%;
  margin: 4px auto 0;
  display: grid;
  grid-template-columns: minmax(240px, 0.82fr) minmax(0, 1.65fr);
  border-radius: 16px;
  overflow: hidden;
  border: 1px solid rgba(244, 184, 78, 0.26);
  box-shadow: 0 32px 72px -24px rgba(0, 0, 0, 0.78), 0 0 0 1px rgba(255, 255, 255, 0.06);
}
.apr-folio h1,
.apr-folio h2,
.apr-folio h3,
.apr-folio p,
.apr-folio dl,
.apr-folio dd {
  margin: 0;
}

.apr-cover {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: space-between;
  gap: 36px;
  padding: 34px 28px 30px 36px;
  color: #f8eed8;
  background:
    linear-gradient(90deg, #0d1016 0 8px, rgba(212, 168, 83, 0.75) 8px 9px, #161a24 9px 15px, transparent 15px),
    radial-gradient(circle at 80% 18%, rgba(244, 184, 78, 0.16) 0%, transparent 55%),
    linear-gradient(165deg, #1b1f29 0%, #10131a 100%);
}
.apr-seal {
  font: 700 22px/1 "Songti SC", SimSun, serif;
  border: 3px double rgba(226, 184, 98, 0.82);
  color: #f6d58b;
  border-radius: 6px;
  padding: 6px 7px;
  box-shadow: 0 0 24px rgba(244, 184, 78, 0.18);
}
.apr-cover-main {
  display: grid;
  gap: 12px;
}
.apr-cover-type {
  font-size: 11px;
  letter-spacing: 0.1em;
  color: rgba(246, 213, 139, 0.76);
  font-weight: 600;
}
.apr-cover h1 {
  font: 600 clamp(22px, 2.2vw, 30px)/1.45 "Songti SC", SimSun, serif;
  color: #fff8e7;
  overflow-wrap: anywhere;
}
.apr-cover-id {
  width: 100%;
  padding-top: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.12);
  display: grid;
  gap: 6px;
}
.apr-cover-id span {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.50);
}
.apr-cover-id code {
  font: 12px/1.6 ui-monospace, Consolas, monospace;
  color: #f6d58b;
  overflow-wrap: anywhere;
}

/* Official Warm Ivory Parchment Leaf */
.apr-leaf {
  padding: clamp(24px, 3.4vw, 44px);
  background: linear-gradient(90deg, #eee9da 0%, #fdfbf5 20px);
  color: #1f2e28;
}
.apr-leaf-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 16px;
  border-bottom: 3px double #cfc7b2;
}
.apr-leaf-head h2 {
  font: 700 23px/1.35 "Songti SC", SimSun, serif;
  color: #1d2e27;
}
.apr-stamp {
  display: inline-block;
  border: 3px double #2f6b51;
  color: #215b43;
  border-radius: 4px;
  padding: 4px 10px;
  font: 700 15px/1.3 SimSun, serif;
  letter-spacing: 0.1em;
  transform: rotate(-3deg);
}
.apr-stamp.returned {
  color: #9f3c26;
  border-color: #a84934;
}

.apr-facts {
  display: grid;
  grid-template-columns: minmax(9.5em, auto) minmax(0, 1fr);
  column-gap: 18px;
  align-items: baseline;
}
.apr-facts dt,
.apr-facts dd {
  padding: 13px 0;
  border-bottom: 1px solid #e4decb;
  font-size: 14px;
}
.apr-facts dt { color: #686d63; }
.apr-facts dd { color: #1b2823; overflow-wrap: anywhere; }
.apr-edition {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 6px;
  background: #f2ead6;
  color: #785518;
  font: 700 13px ui-monospace, Consolas, monospace;
}
.apr-facts time { font-variant-numeric: tabular-nums; }
.apr-facts a {
  color: #1e624e;
  font-weight: 600;
  text-decoration: underline;
}

.apr-opinion,
.apr-sign-entry {
  margin-top: 20px;
}
.apr-leaf h3 {
  font-size: 14.5px;
  font-weight: 700;
  color: #283c33;
}
.apr-opinion p {
  margin-top: 8px;
  padding: 12px 14px;
  border-radius: 8px;
  background: #f6f2e6;
  border: 1px solid #e5ddc8;
  font-size: 14px;
  line-height: 1.65;
  color: #24332c;
  white-space: pre-wrap;
}
.apr-exceptions {
  margin-top: 16px;
  padding: 10px 14px;
  border-radius: 8px;
  background: #faf4e4;
  border: 1px solid #e6d4ae;
  font-size: 13.5px;
  color: #5c4319;
}
.apr-exceptions summary {
  cursor: pointer;
  font-weight: 600;
}
.apr-exc-list {
  margin-top: 8px;
  display: grid;
  gap: 6px;
}
.apr-sign-entry {
  border-top: 1px dashed #c8c1ad;
  padding-top: 16px;
}
.apr-pending {
  margin-top: 10px !important;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13.5px;
  color: #7c5c22;
}
.apr-pending i {
  width: 9px;
  height: 9px;
  border: 2px solid #b88732;
  border-radius: 50%;
}

.apr-empty {
  padding: 48px 24px;
  text-align: center;
  border-radius: 18px;
  background: rgba(24, 26, 34, 0.86);
  border: 1px solid rgba(255, 255, 255, 0.10);
  color: rgba(255, 255, 255, 0.65);
}

@media (max-width: 740px) {
  .apr-folio { grid-template-columns: 1fr; }
  .apr-cover { gap: 18px; padding: 22px 20px 22px 28px; }
  .apr-leaf { padding: 20px; background: #fdfbf5; }
}
</style>
