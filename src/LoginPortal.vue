<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import BrandLogo from './BrandLogo.vue'
import LoginIntroCurtain from './LoginIntroCurtain.vue'
import LocaleToggle from './LocaleToggle.vue'
import { locale } from './i18n'
import type { Role } from './types'

const props = defineProps<{
  localRoles: boolean
  setupAvailable: boolean
  loading: boolean
  busy: boolean
  error: string
  loginForm: { username: string; password: string }
  setupForm: { org: string; password: string }
}>()

const emit = defineEmits<{
  enterRole: [role: Role]
  signIn: []
  initialize: []
}>()

const selectedRole = ref<Role>('owner')
const rememberRole = ref(true)
const showPassword = ref(false)
const videoReady = ref(false)
const slideIndex = ref(0)
const rayShift = ref(0)
const showIntro = ref(true)
let slideTimer: number | undefined

function onStageMove(e: PointerEvent) {
  const nx = e.clientX / Math.max(window.innerWidth, 1) - 0.5
  rayShift.value = Number((nx * 14).toFixed(2))
}

const slidesZh = [
  {
    line1: '起草更高效，审查更审得住。',
    line2: '全链路智能协办。',
    sub1: '面向企业真实业务场景的多角色合同智能体，',
    sub2: '从合同起草、风险互校到签后履约全程无缝协同。',
  },
  {
    line1: '三层内控防线，人机互校。',
    line2: '守住每条商业底线。',
    sub1: '自动拦截白底白字隐藏指令与文本注入，',
    sub2: '确定性规则与大模型交叉核验金额、日期与模糊条款。',
  },
  {
    line1: '四角色权责闭环，全程留痕。',
    line2: '沉淀企业审查制度。',
    sub1: '经办、法务、审批、履约各司其职可追溯，',
    sub2: '法务改写与驳回样本一键沉淀至公司专属制度库。',
  },
]

const slidesEn = [
  {
    line1: 'Draft faster. Review with proof.',
    line2: 'End-to-end contract agents.',
    sub1: 'Multi-role contract AI built for real enterprise workflows,',
    sub2: 'uniting drafting, risk cross-checking, signing, and fulfillment.',
  },
  {
    line1: 'Three-layer defense. Human-in-the-loop.',
    line2: 'Guard every commercial baseline.',
    sub1: 'Blocks hidden white-on-white text and prompt injections,',
    sub2: 'pairing deterministic rules with LLM policy verification.',
  },
  {
    line1: 'Four-role accountability. Full audit trail.',
    line2: 'Compound your legal playbook.',
    sub1: 'Version-locked handoffs across owner, legal, approver, and ops,',
    sub2: 'promoting legal redlines directly back into company policy.',
  },
]

const slides = computed(() => (locale.value === 'en' ? slidesEn : slidesZh))

const roleMetaZh: Record<Role, { name: string; tag: string; duty: string }> = {
  owner: { name: '业务经办人', tag: '起草与签署', duty: 'AI 合同起草、相对方版本比对、修订采纳与线上签署登记' },
  reviewer: { name: '法务审查', tag: '风控与复盘', duty: 'AI 逐条预审、确定性规则互校、高敏人工核对与制度沉淀' },
  approver: { name: '合同审批', tag: '摘要与签批', duty: '核对核心交易条件、AI 商业摘要、法务保留意见与风险决策' },
  operator: { name: '履约负责人', tag: '义务与归档', duty: '自动提取签署版履约义务、交付验收付款跟踪与合同归档' },
}

const roleMetaEn: Record<Role, { name: string; tag: string; duty: string }> = {
  owner: { name: 'Business Owner', tag: 'Draft & Sign', duty: 'AI drafting, counterparty diff, revision adoption, and e-signing' },
  reviewer: { name: 'Legal Reviewer', tag: 'Risk & Retro', duty: 'Clause-by-clause AI review, deterministic rule checks, and policy updates' },
  approver: { name: 'Approver', tag: 'Brief & Decide', duty: 'Review commercial terms, AI risk briefs, legal notes, and sign-off' },
  operator: { name: 'Fulfillment Lead', tag: 'Track & Archive', duty: 'Auto-extracted post-sign obligations, milestone proofs, and archiving' },
}

const roleMeta = computed(() => (locale.value === 'en' ? roleMetaEn : roleMetaZh))

const roleOrder: Role[] = ['owner', 'reviewer', 'approver', 'operator']
const activeRole = computed(() => roleMeta.value[selectedRole.value])

function enterSelected() {
  if (props.busy) return
  if (rememberRole.value) {
    try { localStorage.setItem('molu-last-role', selectedRole.value) } catch {}
  }
  emit('enterRole', selectedRole.value)
}

function selectSlide(idx: number) {
  slideIndex.value = idx
}

onMounted(() => {
  try {
    const saved = (localStorage.getItem('molu-last-role') || localStorage.getItem('qixing-last-role')) as Role | null
    if (saved && saved in roleMetaZh) selectedRole.value = saved
  } catch {}
  slideTimer = window.setInterval(() => {
    slideIndex.value = (slideIndex.value + 1) % slides.value.length
  }, 5500)
})

onUnmounted(() => {
  if (slideTimer) window.clearInterval(slideTimer)
})
</script>

<template>
  <LoginIntroCurtain v-if="showIntro" @done="showIntro = false" />
  <main class="ct-stage" :style="{ '--ray-shift': rayShift + 'deg' }" @pointermove="onStageMove">
    <div class="ct-lang-float">
      <LocaleToggle />
    </div>
    <!-- Atmospheric Backdrop + React Bits Volumetric Light Rays -->
    <div class="ct-backdrop" aria-hidden="true">
      <div class="ct-plate"></div>
      <video
        class="ct-video"
        :class="{ ready: videoReady }"
        src="/cutora-loop.mp4"
        poster="/cutora-plate.jpg"
        autoplay
        muted
        loop
        playsinline
        @loadeddata="videoReady = true"
      />
      <div class="ct-dark-veil"></div>
      <div class="ct-light-ray ct-ray-a"></div>
      <div class="ct-light-ray ct-ray-b"></div>
      <div class="ct-wash-left"></div>
      <div class="ct-wash-top"></div>
      <div class="ct-wash-bottom"></div>
    </div>

    <!-- Left Hero Column -->
    <section class="ct-hero">
      <header class="ct-topbar">
        <div class="ct-brand">
          <BrandLogo :size="50" />
          <div class="ct-brand-text">
            <strong class="fx-shiny-brand">墨律</strong>
            <span>智能合同风控中枢</span>
          </div>
        </div>
      </header>

      <div class="ct-pitch">
        <transition name="ct-swap" mode="out-in">
          <div :key="slideIndex">
            <h1 class="ct-headline">
              <span class="ct-clip"><span class="ct-line ct-l1 ct-shiny">{{ slides[slideIndex].line1 }}</span></span>
              <span class="ct-clip"><span class="ct-line ct-l2">{{ slides[slideIndex].line2 }}</span></span>
            </h1>
            <p class="ct-subline">
              {{ slides[slideIndex].sub1 }}<br />
              {{ slides[slideIndex].sub2 }}
            </p>
          </div>
        </transition>

        <div class="ct-dots" role="tablist" aria-label="系统亮点切换">
          <button
            v-for="(_, idx) in slides"
            :key="idx"
            type="button"
            :aria-label="'切换到第 ' + (idx + 1) + ' 屏'"
            :aria-selected="slideIndex === idx"
            :class="{ active: slideIndex === idx }"
            @click="selectSlide(idx)"
          />
        </div>
      </div>
    </section>

    <!-- Right Obsidian-Titanium Frosted Portal Card -->
    <section class="ct-card" aria-label="进入墨律工作台">
      <div class="ct-form-wrap">
        <template v-if="loading">
          <h2 class="ct-rise r1">欢迎回来</h2>
          <p class="ct-card-sub ct-rise r2">正在连接墨律工作区…</p>
        </template>

        <template v-else-if="localRoles">
          <h2 class="ct-rise r1">欢迎回来</h2>
          <p class="ct-card-sub ct-rise r2">选择业务角色，免密一键进入墨律合同风控中枢。</p>
          <p v-if="error" class="ct-error" role="alert">{{ error }}</p>

          <div class="ct-fields">
            <div class="ct-field ct-rise r3">
              <span>选择演示角色</span>
              <div v-bento-glow class="ct-role-grid" role="radiogroup" aria-label="选择业务角色">
                <button
                  v-for="r in roleOrder"
                  :key="r"
                  type="button"
                  role="radio"
                  class="ct-role-tile fx-glow-card fx-tone-champagne"
                  :aria-checked="selectedRole === r"
                  :class="{ on: selectedRole === r }"
                  :disabled="busy"
                  @click="selectedRole = r"
                  @dblclick="enterSelected"
                >
                  <span class="ct-tile-head">
                    <strong>{{ roleMeta[r].name }}</strong>
                    <i class="ct-tile-dot" aria-hidden="true"></i>
                  </span>
                  <small>{{ roleMeta[r].tag }}</small>
                </button>
              </div>
            </div>

            <div class="ct-duty-panel ct-rise r4">
              <i class="ct-duty-dot" aria-hidden="true"></i>
              <p>{{ activeRole.duty }}</p>
            </div>

            <div class="ct-options ct-rise r5">
              <label class="ct-check">
                <input v-model="rememberRole" type="checkbox" />
                <span>记住默认角色</span>
              </label>
              <span class="ct-amber-link">四角色免密演示</span>
            </div>

            <button type="button" class="ct-btn-login ct-rise r6" :disabled="busy" @click="enterSelected">
              {{ busy ? '正在进入…' : `以「${activeRole.name}」进入工作台` }}
            </button>
          </div>
        </template>

        <form v-else-if="setupAvailable" class="ct-fields" @submit.prevent="emit('initialize')">
          <h2 class="ct-rise r1">初始化工作区</h2>
          <p class="ct-card-sub ct-rise r2">设置企业名称与经办人初始密码，系统将自动创建四角色账号。</p>
          <p v-if="error" class="ct-error" role="alert">{{ error }}</p>
          <label class="ct-field ct-rise r3">
            <span>企业名称</span>
            <input v-model="setupForm.org" class="ct-input" required maxlength="100" placeholder="请输入企业或组织名称" />
          </label>
          <label class="ct-field ct-rise r4">
            <span>经办人密码</span>
            <div class="ct-pwd">
              <input v-model="setupForm.password" class="ct-input" :type="showPassword ? 'text' : 'password'" autocomplete="new-password" required minlength="12" maxlength="256" placeholder="请输入至少 12 位密码" />
              <button type="button" class="ct-eye" @click="showPassword = !showPassword">{{ showPassword ? '隐藏' : '显示' }}</button>
            </div>
          </label>
          <button type="submit" class="ct-btn-login ct-rise r5" :disabled="busy">{{ busy ? '正在创建…' : '创建并进入' }}</button>
        </form>

        <form v-else class="ct-fields" @submit.prevent="emit('signIn')">
          <h2 class="ct-rise r1">欢迎回来</h2>
          <p class="ct-card-sub ct-rise r2">登录您的企业账号，继续处理合同审查与审批任务。</p>
          <p v-if="error" class="ct-error" role="alert">{{ error }}</p>
          <label class="ct-field ct-rise r3">
            <span>账号</span>
            <input v-model="loginForm.username" class="ct-input" autocomplete="username" required placeholder="请输入账号" />
          </label>
          <label class="ct-field ct-rise r4">
            <span>密码</span>
            <div class="ct-pwd">
              <input v-model="loginForm.password" class="ct-input" :type="showPassword ? 'text' : 'password'" autocomplete="current-password" required placeholder="请输入密码" />
              <button type="button" class="ct-eye" @click="showPassword = !showPassword">{{ showPassword ? '隐藏' : '显示' }}</button>
            </div>
          </label>
          <button type="submit" class="ct-btn-login ct-rise r5" :disabled="busy">{{ busy ? '正在登录…' : '登录' }}</button>
        </form>
      </div>
    </section>
  </main>
</template>

<style scoped>
/* 1:1 Cutora 1672x941 Artboard Scale System */
.ct-stage {
  --u: max(0.62px, min(calc(100vw / 1672), calc(100dvh / 941)));
  position: relative;
  width: 100%;
  min-height: 100dvh;
  overflow: hidden;
  display: flex;
  flex-direction: row;
  align-items: stretch;
  background: #0e1624;
  font-family: "Inter", "PingFang SC", "Microsoft YaHei UI", -apple-system, sans-serif;
}

/* Exact Cutora Background Plate + 4s Loop Video + 3 Readability Washes */
.ct-backdrop {
  position: absolute;
  inset: 0;
  overflow: hidden;
  pointer-events: none;
}

.ct-plate {
  position: absolute;
  inset: 0;
  background: url('/cutora-plate.jpg') center center / cover no-repeat;
}

.ct-video {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center center;
  opacity: 0;
  transition: opacity 0.8s ease;
}

.ct-video.ready {
  opacity: 1;
}

.ct-dark-veil {
  position: absolute;
  inset: 0;
  background: radial-gradient(ellipse 90% 80% at 30% 45%, rgba(10, 12, 18, 0.04) 0%, rgba(8, 10, 16, 0.24) 100%);
}

/* React Bits Inspired Volumetric Champagne-Gold Light Rays */
.ct-light-ray {
  position: absolute;
  top: -18%;
  left: 16%;
  width: 44vw;
  height: 120vh;
  transform-origin: top center;
  pointer-events: none;
  mix-blend-mode: screen;
  filter: blur(28px);
  transition: transform 0.65s cubic-bezier(0.22, 1, 0.36, 1);
}

.ct-ray-a {
  background: conic-gradient(
    from 165deg at 50% 0%,
    transparent 0deg,
    rgba(238, 206, 146, 0.22) 16deg,
    rgba(255, 240, 204, 0.14) 24deg,
    transparent 42deg
  );
  transform: rotate(calc(-12deg + var(--ray-shift, 0deg)));
}

.ct-ray-b {
  left: 34%;
  width: 38vw;
  background: conic-gradient(
    from 170deg at 50% 0%,
    transparent 0deg,
    rgba(218, 178, 108, 0.16) 14deg,
    transparent 34deg
  );
  transform: rotate(calc(8deg + var(--ray-shift, 0deg) * 0.65));
}

.ct-wash-left {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: calc(150 * var(--u));
  background: linear-gradient(90deg, rgba(10, 14, 22, 0.32) 0%, rgba(10, 14, 22, 0) 100%);
}

.ct-wash-top {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: calc(140 * var(--u));
  background: linear-gradient(180deg, rgba(10, 14, 22, 0.34) 0%, rgba(10, 14, 22, 0) 100%);
}

.ct-wash-bottom {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: calc(420 * var(--u));
  background: linear-gradient(0deg, rgba(20, 10, 0, 0.42) 0%, rgba(20, 10, 0, 0) 100%);
}

/* Left Hero Column */
.ct-hero {
  position: relative;
  z-index: 1;
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: calc(57 * var(--u)) calc(54 * var(--u)) calc(62 * var(--u)) calc(92.5 * var(--u));
  color: #ffffff;
}

.ct-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: calc(16 * var(--u));
  animation: ctFadeUp 0.7s cubic-bezier(0.22, 1, 0.36, 1) 0.08s backwards;
}

.ct-brand {
  display: inline-flex;
  align-items: center;
  gap: calc(15 * var(--u));
}

.ct-brand-text {
  display: grid;
  gap: calc(4 * var(--u));
}

.ct-brand strong {
  font-size: calc(36 * var(--u));
  font-weight: 700;
  letter-spacing: 0.14em;
  background: linear-gradient(180deg, #ffffff 0%, #e7d4b0 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  line-height: 1;
}

.ct-brand-text span {
  font-size: calc(13 * var(--u));
  letter-spacing: 0.18em;
  color: rgba(248, 236, 212, 0.88);
  text-shadow: 0 1px 10px rgba(0, 0, 0, 0.45);
}

.ct-shiny {
  display: inline-block;
  background: linear-gradient(
    115deg,
    #d6cbb8 0%,
    #d6cbb8 42%,
    #ffffff 50%,
    #d6cbb8 58%,
    #d6cbb8 100%
  );
  background-size: 300% 100%;
  background-repeat: no-repeat;
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  animation: ctShinySweep 3.2s ease-in-out infinite;
}

@keyframes ctShinySweep {
  0% { background-position: 100% 0; }
  100% { background-position: 0% 0; }
}

.ct-pitch {
  max-width: calc(760 * var(--u));
}

.ct-headline {
  margin: 0;
  font-size: calc(54 * var(--u));
  font-weight: 600;
  line-height: calc(68 * var(--u));
  letter-spacing: calc(-1.4 * var(--u));
  color: #ffffff;
}

.ct-clip {
  display: block;
  overflow: hidden;
}

.ct-line {
  display: block;
}

.ct-l1 {
  animation: ctWipeUp 0.72s cubic-bezier(0.22, 1, 0.36, 1) 0.24s backwards;
}

.ct-l2 {
  animation: ctWipeUp 0.72s cubic-bezier(0.22, 1, 0.36, 1) 0.36s backwards;
}

.ct-subline {
  margin: calc(19 * var(--u)) 0 0;
  font-size: calc(20 * var(--u));
  font-weight: 460;
  line-height: calc(28.5 * var(--u));
  color: rgba(255, 255, 255, 0.88);
  animation: ctFadeUp 0.68s cubic-bezier(0.22, 1, 0.36, 1) 0.48s backwards;
}

.ct-dots {
  display: flex;
  align-items: center;
  gap: calc(9 * var(--u));
  margin-top: calc(35.5 * var(--u));
  animation: ctFadeUp 0.6s cubic-bezier(0.22, 1, 0.36, 1) 0.58s backwards;
}

.ct-dots button {
  width: calc(9 * var(--u));
  height: calc(9 * var(--u));
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.55);
  transition: width 0.3s cubic-bezier(0.22, 1, 0.36, 1), background 0.25s;
}

.ct-dots button.active {
  width: calc(34.5 * var(--u));
  background: #f59a08;
}

/* Right Floating Obsidian-Titanium Frosted Portal Card */
.ct-card {
  position: relative;
  z-index: 1;
  flex: none;
  align-self: center;
  width: calc(608 * var(--u));
  min-height: calc(740 * var(--u));
  margin: calc(28 * var(--u)) calc(34 * var(--u)) calc(28 * var(--u)) 0;
  background: linear-gradient(160deg, rgba(19, 21, 27, 0.86) 0%, rgba(11, 12, 16, 0.92) 100%);
  backdrop-filter: blur(36px) saturate(145%);
  -webkit-backdrop-filter: blur(36px) saturate(145%);
  border: 1px solid rgba(226, 198, 148, 0.26);
  border-radius: calc(26 * var(--u));
  box-shadow:
    0 calc(32 * var(--u)) calc(84 * var(--u)) -14px rgba(0, 0, 0, 0.82),
    inset 0 1px 0 rgba(255, 242, 214, 0.16);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: calc(62 * var(--u)) calc(54 * var(--u));
  animation: ctCardIn 0.85s cubic-bezier(0.22, 1, 0.36, 1) 0.14s backwards;
}

.ct-form-wrap {
  width: 100%;
}

.ct-form-wrap h2 {
  margin: 0;
  font-size: calc(38 * var(--u));
  font-weight: 650;
  letter-spacing: calc(-0.4 * var(--u));
  color: #ffffff;
  line-height: 1.2;
}

.ct-card-sub {
  margin: calc(10 * var(--u)) 0 calc(34 * var(--u));
  font-size: calc(15.5 * var(--u));
  color: rgba(255, 255, 255, 0.56);
  line-height: 1.55;
}

.ct-error {
  margin: 0 0 calc(16 * var(--u));
  padding: calc(11 * var(--u)) calc(14 * var(--u));
  border-radius: calc(12 * var(--u));
  background: rgba(248, 113, 113, 0.12);
  border: 1px solid rgba(248, 113, 113, 0.30);
  color: #fecaca;
  font-size: calc(13.5 * var(--u));
}

.ct-fields {
  display: flex;
  flex-direction: column;
}

.ct-field {
  display: flex;
  flex-direction: column;
  gap: calc(12 * var(--u));
  margin-bottom: calc(22 * var(--u));
}

.ct-field > span {
  font-size: calc(14 * var(--u));
  font-weight: 600;
  color: rgba(255, 255, 255, 0.72);
}

.ct-role-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: calc(14 * var(--u));
}

.ct-role-tile {
  display: flex;
  flex-direction: column;
  gap: calc(7 * var(--u));
  padding: calc(18 * var(--u)) calc(20 * var(--u));
  border-radius: calc(14 * var(--u));
  text-align: left;
  cursor: pointer;
  transition: border-color 0.2s ease, background 0.2s ease;
}

.ct-role-tile.on {
  border-color: rgba(232, 204, 152, 0.62) !important;
  background:
    conic-gradient(
      from 28deg at 50% 48%,
      #101115 0deg,
      #2d2820 38deg,
      #0c0d10 86deg,
      #23201b 150deg,
      #0b0c0f 214deg,
      #342e23 268deg,
      #101115 322deg,
      #101115 360deg
    ) !important;
}

.ct-tile-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: calc(8 * var(--u));
}

.ct-tile-head strong {
  font-size: calc(16 * var(--u));
  font-weight: 650;
  color: #f4f5f8;
}

.ct-tile-dot {
  width: calc(8 * var(--u));
  height: calc(8 * var(--u));
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.16);
  transition: background 0.2s, box-shadow 0.2s;
}

.ct-role-tile.on .ct-tile-dot {
  background: #e6c687;
  box-shadow: 0 0 0 calc(4 * var(--u)) rgba(230, 198, 135, 0.20);
}

.ct-role-tile small {
  font-size: calc(12.5 * var(--u));
  color: rgba(255, 255, 255, 0.46);
}

.ct-role-tile.on small {
  color: #e6cfa4;
  font-weight: 540;
}

.ct-duty-panel {
  display: flex;
  align-items: flex-start;
  gap: calc(11 * var(--u));
  padding: calc(15 * var(--u)) calc(18 * var(--u));
  margin-bottom: calc(22 * var(--u));
  border-radius: calc(12 * var(--u));
  background: rgba(8, 9, 13, 0.65);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.ct-duty-panel p {
  margin: 0;
  font-size: calc(14 * var(--u));
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.68);
}

.ct-duty-dot {
  flex: none;
  margin-top: calc(6 * var(--u));
  width: calc(6.5 * var(--u));
  height: calc(6.5 * var(--u));
  border-radius: 50%;
  background: #e6c687;
  box-shadow: 0 0 0 calc(3 * var(--u)) rgba(230, 198, 135, 0.16);
}

.ct-input {
  width: 100%;
  height: calc(50 * var(--u));
  padding: 0 calc(16 * var(--u));
  border-radius: calc(12 * var(--u));
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(8, 9, 13, 0.78);
  color: #f4f5f8;
  font-size: calc(15 * var(--u));
  transition: border-color 0.18s, background 0.18s;
}

.ct-input:focus {
  outline: none;
  background: rgba(12, 13, 18, 0.96);
  border-color: rgba(230, 202, 148, 0.52);
}

.ct-options {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: calc(12 * var(--u));
}

.ct-check {
  display: inline-flex;
  align-items: center;
  gap: calc(8 * var(--u));
  font-size: calc(13.5 * var(--u));
  color: rgba(255, 255, 255, 0.62);
  cursor: pointer;
}

.ct-check input {
  width: calc(16 * var(--u));
  height: calc(16 * var(--u));
  margin: 0;
  accent-color: #d8be8e;
  border-radius: calc(4 * var(--u));
  cursor: pointer;
}

.ct-amber-link {
  font-size: calc(13 * var(--u));
  font-weight: 540;
  color: #d6bc8c;
}

.ct-btn-login {
  width: 100%;
  height: calc(58 * var(--u));
  margin-top: calc(28 * var(--u));
  border: 1px solid rgba(246, 228, 188, 0.56);
  border-radius: calc(12 * var(--u));
  background: linear-gradient(135deg, #e0cca6 0%, #b19668 48%, #e8d6b2 100%);
  color: #110f0a;
  font-size: calc(17 * var(--u));
  font-weight: 700;
  letter-spacing: 0.03em;
  box-shadow:
    inset 0 1px 0 rgba(255, 250, 238, 0.72),
    0 calc(16 * var(--u)) calc(34 * var(--u)) -12px rgba(212, 180, 122, 0.42);
  transition: filter 0.18s ease;
}

.ct-btn-login:hover:not(:disabled) {
  filter: brightness(1.06);
}

.ct-or {
  position: relative;
  text-align: center;
  margin: calc(30 * var(--u)) 0 calc(24 * var(--u));
}

.ct-or::before {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  top: 50%;
  border-top: max(1px, var(--u)) solid #e9eaec;
}

.ct-or span {
  position: relative;
  padding: 0 calc(14 * var(--u));
  background: #fefefe;
  font-size: calc(16 * var(--u));
  color: #898d94;
}

.ct-quick-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: calc(12 * var(--u));
}

.ct-btn-white {
  height: calc(58 * var(--u));
  padding: 0 calc(12 * var(--u));
  border-radius: 999px;
  border: max(1px, var(--u)) solid #e2e4e7;
  background: #ffffff;
  color: #000000;
  font-size: calc(16.5 * var(--u));
  font-weight: 540;
  white-space: nowrap;
  transition: border-color 0.16s, background 0.16s, transform 0.15s;
}

.ct-btn-white:hover:not(:disabled) {
  border-color: #161515;
  background: #fafafa;
  transform: translateY(-1px);
}

.ct-foot {
  margin: calc(32 * var(--u)) 0 0;
  text-align: center;
  font-size: calc(16.5 * var(--u));
  color: #898d94;
}

.ct-foot span {
  color: #f59a08;
  font-weight: 560;
}

.ct-pwd {
  position: relative;
  display: flex;
  align-items: center;
}

.ct-pwd .ct-input {
  padding-right: calc(74 * var(--u));
}

.ct-eye {
  position: absolute;
  right: calc(12 * var(--u));
  border: 0;
  background: transparent;
  color: #898d94;
  font-size: calc(15 * var(--u));
  padding: calc(6 * var(--u)) calc(10 * var(--u));
}

.ct-eye:hover {
  color: #000000;
}

/* 1.6s Staggered Cutora Entrance Sequence */
@keyframes ctFadeUp {
  from { opacity: 0; transform: translateY(calc(16 * var(--u))); }
  to { opacity: 1; transform: translateY(0); }
}

@keyframes ctWipeUp {
  from { opacity: 0; transform: translateY(105%); }
  to { opacity: 1; transform: translateY(0); }
}

@keyframes ctCardIn {
  from { opacity: 0; transform: translateY(calc(24 * var(--u))) scale(0.99); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

.ct-rise { animation: ctFadeUp 0.58s cubic-bezier(0.22, 1, 0.36, 1) backwards; }
.r1 { animation-delay: 0.38s; }
.r2 { animation-delay: 0.45s; }
.r3 { animation-delay: 0.52s; }
.r4 { animation-delay: 0.59s; }
.r5 { animation-delay: 0.66s; }
.r6 { animation-delay: 0.73s; }
.r7 { animation-delay: 0.80s; }
.r8 { animation-delay: 0.87s; }
.r9 { animation-delay: 0.94s; }

.ct-swap-enter-active,
.ct-swap-leave-active {
  transition: opacity 0.28s ease, transform 0.28s ease;
}
.ct-swap-enter-from { opacity: 0; transform: translateY(8px); }
.ct-swap-leave-to { opacity: 0; transform: translateY(-6px); }

@media (max-width: 960px) {
  .ct-stage {
    --u: max(0.75px, min(calc(100vw / 390), calc(100dvh / 844)));
    flex-direction: column;
  }
  .ct-hero {
    flex: none;
    padding: calc(24 * var(--u)) calc(22 * var(--u)) calc(20 * var(--u));
    gap: calc(28 * var(--u));
  }
  .ct-brand strong { font-size: calc(22 * var(--u)); }
  .ct-tile { width: calc(32 * var(--u)); height: calc(32 * var(--u)); }
  .ct-tile span { font-size: calc(17 * var(--u)); }
  .ct-headline { font-size: calc(26 * var(--u)); line-height: calc(33 * var(--u)); }
  .ct-subline { font-size: calc(13 * var(--u)); line-height: calc(19 * var(--u)); }
  .ct-card {
    width: auto;
    margin: 0 calc(12 * var(--u)) calc(14 * var(--u));
    padding: calc(26 * var(--u)) calc(20 * var(--u));
  }
  .ct-form-wrap {
    width: 100%;
    margin: 0;
  }
  .ct-form-wrap h2 { font-size: calc(28 * var(--u)); }
  .ct-card-sub { font-size: calc(13 * var(--u)); margin-bottom: calc(20 * var(--u)); }
  .ct-field > span, .ct-check, .ct-amber-link { font-size: calc(13 * var(--u)); }
  .ct-input, .ct-btn-login { height: calc(46 * var(--u)); font-size: calc(14 * var(--u)); }
  .ct-btn-white { height: calc(40 * var(--u)); font-size: calc(13 * var(--u)); }
}

.ct-lang-float {
  position: fixed;
  top: 22px;
  right: 26px;
  z-index: 40;
}

@media (prefers-reduced-motion: reduce) {
  .ct-video { display: none; }
  .ct-topbar, .ct-l1, .ct-l2, .ct-subline, .ct-dots, .ct-card, .ct-rise {
    animation: none !important;
  }
}
</style>
