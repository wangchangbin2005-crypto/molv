<script setup lang="ts">
import { computed, ref } from 'vue'
import { locale } from './i18n'
import type { ContractSkill } from './types'

const props = defineProps<{
  busy: boolean
  online: boolean
  skills: ContractSkill[]
  error?: string
  preview?: string
}>()
defineEmits<{ configure: []; stop: []; retry: [] }>()

const method = defineModel<'ai' | 'upload'>('method', { required: true })
const brief = defineModel<string>('brief', { required: true })
const ourRole = defineModel<string>('ourRole', { default: '' })
const skillId = defineModel<string>('skillId', { default: '' })
const source = defineModel<File>('source')
const attachments = defineModel<File[]>('attachments', { required: true })

const roleOptions = ['', '甲方（采购/发包方）', '乙方（供应/服务方）', '许可方', '被许可方']
const fileNote = ref('')
const skillMenuOpen = ref(false)
const hoveredSkillId = ref('')
const accept = '.txt,.md,.docx,.pdf'

const execStage = computed(() => {
  if (!props.busy) return -1
  const len = (props.preview || '').length
  if (len === 0) return 0
  if (len < 120) return 1
  if (len < 420) return 2
  return 3
})

const execSteps = computed(() =>
  locale.value === 'en'
    ? [
        { title: 'Sanitizing Input', desc: 'Scanning hidden text & prompt injections' },
        { title: 'Routing Skill & Policy', desc: activeSkill.value ? `${activeSkill.value.name} Skill + 51 rules` : 'Matching domain skill & corporate policies' },
        { title: 'Drafting Clauses', desc: 'Streaming structured contract clauses' },
        { title: 'Checking [TBD] Facts', desc: 'Flagging missing commercial terms' },
      ]
    : [
        { title: '输入解析与安全清洗', desc: '扫描隐藏文本与异常指令' },
        { title: '路由领域 Skill 与制度', desc: activeSkill.value ? `${activeSkill.value.name} Skill · 51 条制度红线` : '匹配适用合同技能包与公司制度' },
        { title: '流式起草结构化条款', desc: '按必备骨架逐条生成正文' },
        { title: '核查待确认商业事实', desc: '标注缺失项 [TBD] 防编造' },
      ],
)

const autoMatchedSkill = computed<ContractSkill | null>(() => {
  const haystack = `${brief.value || ''} ${source.value?.name || ''}`.toLowerCase()
  if (!haystack.trim()) return null
  let best: ContractSkill | null = null
  let bestScore = 0
  for (const s of props.skills) {
    const score = s.keywords.reduce((acc, kw) => (haystack.includes(kw.toLowerCase()) ? acc + Math.max(1, kw.length) : acc), 0)
    if (score > bestScore) {
      bestScore = score
      best = s
    }
  }
  return bestScore > 0 ? best : null
})

const selectedSkill = computed<ContractSkill | null>(
  () => props.skills.find(s => s.id === skillId.value) ?? null,
)
const activeSkill = computed<ContractSkill | null>(() => selectedSkill.value ?? autoMatchedSkill.value)
const previewedSkill = computed<ContractSkill | null>(
  () => props.skills.find(s => s.id === hoveredSkillId.value) ?? activeSkill.value ?? props.skills[0] ?? null,
)

function pickSkill(id: string) {
  skillId.value = id
  const found = props.skills.find(s => s.id === id)
  if (found && !ourRole.value && found.default_role) {
    ourRole.value = found.default_role
  }
  skillMenuOpen.value = false
}

function trySkillSample(s: ContractSkill) {
  skillId.value = s.id
  method.value = 'ai'
  brief.value = s.sample_prompt
  if (s.default_role) ourRole.value = s.default_role
  skillMenuOpen.value = false
}

function addFiles(event: Event) {
  const input = event.target as HTMLInputElement
  const next = [...attachments.value]
  fileNote.value = ''
  for (const file of Array.from(input.files || [])) {
    if (next.some(f => f.name === file.name && f.size === file.size && f.lastModified === file.lastModified)) continue
    if (next.length === 12) {
      fileNote.value = '最多可添加 12 份附件。'
      break
    }
    next.push(file)
  }
  attachments.value = next
  input.value = ''
}

function chooseSource(event: Event) {
  const input = event.target as HTMLInputElement
  if (input.files?.[0]) source.value = input.files[0]
  input.value = ''
}
</script>

<template>
  <div class="fs-stage" :class="{ busy }">
    <!-- Centered Fastshot-Style Drafting Hero (Sits Over Persistent 60fps TwilightBackdrop) -->
    <div class="fs-center">
      <header class="fs-hero-copy">
        <h1>{{ method === 'ai' ? '这次合作，想怎么约定？' : '上传合同原件，智能体即刻整理' }}</h1>
        <p>{{ method === 'ai' ? '描述交易要点或上传已有合同，智能体自动匹配公司制度起草条款' : '支持 PDF / DOCX / TXT / MD，自动留存原件并执行输入层安全扫描' }}</p>
      </header>

      <div v-if="error" class="fs-error fs-error-row" role="alert">
        <span>{{ error }}</span>
        <button type="button" class="fs-retry-btn" :disabled="busy" @click="$emit('retry')">
          {{ locale === 'en' ? 'Retry' : '重试生成' }}
        </button>
      </div>

      <!-- Smoked Obsidian Frosted Glass Composer Box -->
      <div class="fs-composer">
        <!-- True Constant-Speed Rounded-Rect Perimeter Light Comet -->
        <svg class="fs-perimeter-svg" aria-hidden="true" preserveAspectRatio="none">
          <defs>
            <linearGradient id="fsCometGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stop-color="#f59e0b" stop-opacity="0.2" />
              <stop offset="50%" stop-color="#fde68a" stop-opacity="1" />
              <stop offset="100%" stop-color="#f5b038" stop-opacity="0.95" />
            </linearGradient>
            <linearGradient id="fsCometBusyGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stop-color="#34d399" stop-opacity="0.4" />
              <stop offset="55%" stop-color="#fde68a" stop-opacity="1" />
              <stop offset="100%" stop-color="#34d399" stop-opacity="0.95" />
            </linearGradient>
          </defs>
          <rect class="fs-comet-glow" x="1" y="1" width="calc(100% - 2px)" height="calc(100% - 2px)" rx="20" ry="20" pathLength="100" />
          <rect class="fs-comet-line" x="1" y="1" width="calc(100% - 2px)" height="calc(100% - 2px)" rx="20" ry="20" pathLength="100" />
        </svg>
        <!-- Top Hairline Mode Switch -->
        <div class="fs-tabs" role="tablist" aria-label="起草方式">
          <button
            type="button"
            role="tab"
            :aria-selected="method === 'ai'"
            :class="{ on: method === 'ai' }"
            :disabled="busy"
            @click="method = 'ai'"
          >
            描述需求
          </button>
          <button
            type="button"
            role="tab"
            :aria-selected="method === 'upload'"
            :class="{ on: method === 'upload' }"
            :disabled="busy"
            @click="method = 'upload'"
          >
            上传已有合同
          </button>
        </div>

        <!-- Body: Textarea or File Dropzone -->
        <div class="fs-body">
          <textarea
            v-if="method === 'ai'"
            v-model="brief"
            class="fs-textarea"
            :disabled="busy"
            aria-label="合作需求"
            required
            rows="4"
            maxlength="12000"
            placeholder="我方是海岳科技（甲方），委托星河数据部署企业级数据中台，验收后 30 天内分期支付 68 万元…"
          ></textarea>

          <div v-else class="fs-upload-area">
            <label class="fs-dropzone">
              <input type="file" :accept="accept" :disabled="busy" aria-label="选择合同原件" @change="chooseSource" />
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
                <path d="M12 16V4m0 0-4 4m4-4 4 4" stroke-linecap="round" stroke-linejoin="round" />
                <path d="M4 16.5v1.5A2 2 0 0 0 6 20h12a2 2 0 0 0 2-2v-1.5" stroke-linecap="round" />
              </svg>
              <strong>{{ source?.name || '点击选择或拖入合同原件' }}</strong>
              <small>{{ source ? '点击可更换原件' : '支持 PDF / DOCX / TXT / MD · 自动执行隐藏文本与注入安全扫描' }}</small>
            </label>
          </div>

          <!-- Attached Reference Files -->
          <ul v-if="attachments.length" class="fs-files" aria-label="已添加的附件">
            <li v-for="(file, index) in attachments" :key="file.name + file.lastModified + file.size">
              <span>{{ file.name }}</span>
              <button
                type="button"
                :aria-label="'移除 ' + file.name"
                :disabled="busy"
                @click="attachments = attachments.filter((_, i) => i !== index); fileNote = ''"
              >
                ×
              </button>
            </li>
          </ul>
          <p v-if="fileNote" class="fs-file-note" role="status">{{ fileNote }}</p>
        </div>

        <!-- Bottom Two-Sided Minimal Toolbar -->
        <div class="fs-toolbar">
          <div class="fs-controls-left">
            <!-- Contract Domain Skill Selector + Live Auto-Detection -->
            <div class="fs-skill-wrap">
              <button
                type="button"
                class="fs-skill-pill"
                :class="{ active: Boolean(activeSkill), manual: Boolean(selectedSkill) }"
                :disabled="busy"
                :aria-expanded="skillMenuOpen"
                @click="skillMenuOpen = !skillMenuOpen"
              >
                <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
                  <path d="M11.2 2.5 4.8 11h4.6l-.6 6.5 6.4-8.5h-4.6l.6-6.5Z" stroke-linejoin="round" />
                </svg>
                <span v-if="selectedSkill">{{ selectedSkill.name }} Skill</span>
                <span v-else-if="autoMatchedSkill">自动匹配 · {{ autoMatchedSkill.name }}</span>
                <span v-else>技能：自动识别</span>
                <i class="fs-caret" aria-hidden="true">⌄</i>
              </button>

              <!-- Sleek Smoked-Obsidian Skill Picker Popover -->
              <div v-if="skillMenuOpen" class="fs-skill-popover" role="dialog" aria-label="选择合同领域技能">
                <div class="fs-sp-list">
                  <button
                    type="button"
                    class="fs-sp-item"
                    :class="{ on: !skillId }"
                    @click="pickSkill('')"
                  >
                    <strong>自动识别技能</strong>
                    <small>根据输入自动路由匹配最适合的合同领域 Skill</small>
                  </button>
                  <button
                    v-for="s in skills"
                    :key="s.id"
                    type="button"
                    class="fs-sp-item"
                    :class="{ on: skillId === s.id, auto: !skillId && autoMatchedSkill?.id === s.id }"
                    @mouseenter="hoveredSkillId = s.id"
                    @click="pickSkill(s.id)"
                  >
                    <div class="fs-sp-top">
                      <strong>{{ s.name }}</strong>
                      <em>v{{ s.version }}</em>
                    </div>
                    <small>{{ s.description }}</small>
                  </button>
                </div>

                <div v-if="previewedSkill" class="fs-sp-detail">
                  <div class="fs-sp-dhead">
                    <span>{{ previewedSkill.name }} Skill</span>
                    <button
                      v-if="previewedSkill.sample_prompt"
                      type="button"
                      class="fs-sp-sample"
                      @click="trySkillSample(previewedSkill)"
                    >
                      填入示例 ↗
                    </button>
                  </div>
                  <div class="fs-sp-sec">
                    <b>必备条款骨架</b>
                    <ul>
                      <li v-for="c in previewedSkill.required_clauses.slice(0, 4)" :key="c">{{ c }}</li>
                    </ul>
                  </div>
                  <div class="fs-sp-sec">
                    <b>内置风控红线</b>
                    <ul>
                      <li v-for="r in previewedSkill.redlines.slice(0, 2)" :key="r">{{ r }}</li>
                    </ul>
                  </div>
                </div>
              </div>
            </div>

            <label class="fs-attach-pill" :title="attachments.length ? `已添加 ${attachments.length} 份附件` : '添加附件'">
              <input type="file" multiple :accept="accept" :disabled="busy" aria-label="添加附件" @change="addFiles" />
              <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
                <path d="m14.8 8.8-5.6 5.6a3 3 0 1 1-4.2-4.2l6.4-6.4a2 2 0 0 1 2.8 2.8l-6 6a1 1 0 0 1-1.4-1.4l5.2-5.2" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
              <span>添加附件</span>
              <em v-if="attachments.length">{{ attachments.length }}</em>
            </label>

            <label class="fs-stance" title="我方立场">
              <select v-model="ourRole" :disabled="busy" aria-label="我方立场">
                <option v-for="opt in roleOptions" :key="opt" :value="opt">{{ opt || '立场：中立' }}</option>
              </select>
            </label>
          </div>

          <div class="fs-controls">
            <button
              v-if="busy"
              type="button"
              class="fs-stop-btn"
              @click="$emit('stop')"
            >
              <span class="fs-stop-sq" aria-hidden="true"></span>
              <span>{{ locale === 'en' ? 'Stop' : '停止生成' }}</span>
            </button>
            <button
              v-else-if="online"
              type="submit"
              class="fs-send-btn"
              :disabled="busy || (method === 'ai' ? !brief.trim() : !source)"
              :title="method === 'ai' ? '生成合同草稿' : '整理合同'"
              :aria-label="method === 'ai' ? '生成合同草稿' : '整理合同'"
            >
              <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.1" aria-hidden="true">
                <path d="M10 15.5V4.5m0 0-4.2 4.2M10 4.5l4.2 4.2" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <button v-else type="button" class="fs-config-btn" @click="$emit('configure')">配置模型</button>
          </div>
        </div>
      </div>

      <!-- Live Execution Stepper + Streaming Preview (Bound to Real Stream State) -->
      <div v-if="busy" class="fs-stream" role="status">
        <div class="fs-exec-steps">
          <div
            v-for="(st, idx) in execSteps"
            :key="st.title"
            class="fs-exec-step"
            :class="{ done: idx < execStage, active: idx === execStage }"
          >
            <span class="fs-exec-dot" aria-hidden="true">
              <svg v-if="idx < execStage" width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.4">
                <path d="M3.5 8.5 6.5 11.5 12.5 4.8" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
              <span v-else>{{ idx + 1 }}</span>
            </span>
            <div class="fs-exec-txt">
              <strong>{{ st.title }}</strong>
              <small>{{ st.desc }}</small>
            </div>
          </div>
        </div>
        <div v-if="preview" class="fs-stream-body">
          <div class="fs-stream-head">
            <i aria-hidden="true"></i>
            <span>{{ locale === 'en' ? 'Streaming structured contract clauses…' : '智能体正在匹配公司制度并流式生成条款…' }}</span>
          </div>
          <p>{{ preview }}</p>
        </div>
      </div>

      <p class="fs-foot-note">内置三层风控防线 · 自动留存原件与公司制度出处</p>
    </div>
  </div>
</template>

<style scoped>
.fs-stage {
  position: relative;
  min-height: calc(100dvh - 134px);
  width: 100%;
  display: grid;
  place-items: center;
  padding: 18px 20px 56px;
  color: #ffffff;
  font-family: "Inter", "PingFang SC", "Microsoft YaHei UI", -apple-system, sans-serif;
}

.fs-error-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.fs-retry-btn {
  flex: none;
  padding: 5px 12px;
  border-radius: 8px;
  border: 1px solid rgba(251, 113, 133, 0.45);
  background: rgba(244, 63, 94, 0.16);
  color: #fecdd3;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

.fs-retry-btn:hover {
  background: rgba(244, 63, 94, 0.28);
}

.fs-stop-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 36px;
  padding: 0 14px;
  border-radius: 999px;
  border: 1px solid rgba(251, 113, 133, 0.45);
  background: rgba(244, 63, 94, 0.16);
  color: #fecdd3;
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
  transition: background 0.18s ease, border-color 0.18s ease;
}

.fs-stop-btn:hover {
  background: rgba(244, 63, 94, 0.28);
  border-color: rgba(251, 113, 133, 0.72);
}

.fs-stop-sq {
  width: 9px;
  height: 9px;
  border-radius: 2px;
  background: #fb7185;
}

.fs-exec-steps {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}

.fs-exec-step {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 9px 10px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.07);
  transition: border-color 0.25s ease, background 0.25s ease;
}

.fs-exec-step.active {
  background: rgba(245, 166, 35, 0.10);
  border-color: rgba(248, 196, 86, 0.42);
}

.fs-exec-step.done {
  background: rgba(16, 185, 129, 0.08);
  border-color: rgba(52, 211, 153, 0.34);
}

.fs-exec-dot {
  flex: none;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: inline-grid;
  place-items: center;
  font-size: 10.5px;
  font-weight: 800;
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.56);
}

.fs-exec-step.active .fs-exec-dot {
  background: #f59e0b;
  color: #161006;
  box-shadow: 0 0 12px rgba(245, 158, 11, 0.55);
}

.fs-exec-step.done .fs-exec-dot {
  background: rgba(16, 185, 129, 0.22);
  color: #6ee7b7;
}

.fs-exec-txt {
  min-width: 0;
  display: grid;
  gap: 2px;
}

.fs-exec-txt strong {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.9);
  font-weight: 700;
}

.fs-exec-txt small {
  font-size: 10px;
  color: rgba(255, 255, 255, 0.5);
  line-height: 1.35;
}

.fs-stream-body {
  padding-top: 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

@media (max-width: 720px) {
  .fs-exec-steps {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

/* ==========================================================================
   Centered Fastshot Hero & Smoked Obsidian Glass Composer
   ========================================================================== */
.fs-center {
  position: relative;
  z-index: 2;
  width: min(780px, 100%);
  display: grid;
  gap: 20px;
  justify-items: center;
}

.fs-hero-copy {
  text-align: center;
  display: grid;
  gap: 8px;
}

.fs-hero-copy h1 {
  margin: 0;
  font-size: clamp(28px, 3.2vw, 42px);
  font-weight: 680;
  letter-spacing: -0.02em;
  line-height: 1.2;
  color: #ffffff;
  text-shadow: 0 6px 28px rgba(0, 0, 0, 0.45);
}

.fs-hero-copy p {
  margin: 0;
  font-size: 14px;
  color: rgba(255, 255, 255, 0.88);
  text-shadow: 0 2px 14px rgba(10, 20, 38, 0.52);
}

.fs-error {
  width: 100%;
  padding: 11px 16px;
  border-radius: 12px;
  background: rgba(180, 35, 24, 0.85);
  backdrop-filter: blur(12px);
  border: 1px solid rgba(254, 202, 202, 0.35);
  color: #ffffff;
  font-size: 13px;
  font-weight: 560;
}

@keyframes fsCometTravel {
  from {
    stroke-dashoffset: 0;
  }
  to {
    stroke-dashoffset: -100;
  }
}

/* Smoked Obsidian Frosted Glass Composer (Pure Warm Neutral Charcoal) */
.fs-composer {
  position: relative;
  width: 100%;
  border-radius: 20px;
  background: linear-gradient(180deg, rgba(22, 22, 27, 0.78) 0%, rgba(13, 14, 18, 0.88) 100%);
  backdrop-filter: blur(24px) saturate(135%);
  -webkit-backdrop-filter: blur(24px) saturate(135%);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow:
    0 28px 64px -20px rgba(0, 0, 0, 0.65),
    0 1px 0 rgba(255, 255, 255, 0.1) inset;
  overflow: visible;
  transition: border-color 0.24s ease, box-shadow 0.24s ease;
}

/* True Constant-Speed Perimeter Light Comet (SVG pathLength=100) */
.fs-perimeter-svg {
  position: absolute;
  inset: -1px;
  width: calc(100% + 2px);
  height: calc(100% + 2px);
  pointer-events: none;
  overflow: visible;
  z-index: 2;
}
.fs-comet-line,
.fs-comet-glow {
  fill: none;
  stroke-linecap: round;
  stroke-dasharray: 16 84;
  animation: fsCometTravel 5.4s linear infinite;
  transition: opacity 0.25s ease, stroke-width 0.25s ease;
}
.fs-comet-line {
  stroke: url(#fsCometGrad);
  stroke-width: 1.75;
  opacity: 0.78;
}
.fs-comet-glow {
  stroke: url(#fsCometGrad);
  stroke-width: 5.5;
  opacity: 0.26;
  filter: blur(4px);
}

.fs-composer:focus-within {
  border-color: rgba(248, 196, 86, 0.26);
  box-shadow:
    0 34px 78px -18px rgba(0, 0, 0, 0.8),
    0 1px 0 rgba(255, 255, 255, 0.12) inset;
}
.fs-composer:focus-within .fs-comet-line {
  opacity: 1;
  stroke-width: 2;
}
.fs-composer:focus-within .fs-comet-glow {
  opacity: 0.44;
}

/* Faster Dual-Tone Comet while AI is Generating */
.fs-stage.busy .fs-composer {
  border-color: rgba(248, 196, 86, 0.36);
}
.fs-stage.busy .fs-comet-line {
  stroke: url(#fsCometBusyGrad);
  stroke-dasharray: 22 78;
  animation-duration: 2.2s;
  opacity: 1;
}
.fs-stage.busy .fs-comet-glow {
  stroke: url(#fsCometBusyGrad);
  stroke-dasharray: 22 78;
  animation-duration: 2.2s;
  opacity: 0.55;
}

/* Keep foreground controls interactive & above */
.fs-tabs,
.fs-body,
.fs-toolbar {
  position: relative;
  z-index: 1;
}

/* Top Hairline Mode Switch */
.fs-tabs {
  display: flex;
  align-items: center;
  gap: 22px;
  padding: 0 22px;
  height: 48px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.fs-tabs button {
  position: relative;
  height: 100%;
  padding: 0 2px !important;
  border: 0 !important;
  border-radius: 0 !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.52) !important;
  font-size: 13.5px;
  font-weight: 600;
  transition: color 0.18s ease;
}

.fs-tabs button:hover:not(.on) {
  color: rgba(255, 255, 255, 0.82) !important;
}

.fs-tabs button.on {
  color: #ffffff !important;
}

.fs-tabs button.on::after {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  bottom: -1px;
  height: 2px;
  border-radius: 2px;
  background: linear-gradient(90deg, #f8c456, #f59a08);
}

/* Composer Input Area */
.fs-body {
  padding: 16px 22px 10px;
  display: grid;
  gap: 10px;
}

.fs-textarea {
  width: 100%;
  min-height: 112px;
  border: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  padding: 2px 0 !important;
  resize: vertical;
  color: #f6f5f0 !important;
  font-size: 14.5px;
  line-height: 1.72;
}

.fs-textarea::placeholder {
  color: rgba(255, 255, 255, 0.36);
}

.fs-textarea:focus {
  outline: none;
  box-shadow: none !important;
}

/* Upload Mode */
.fs-upload-area {
  display: grid;
  gap: 12px;
}

.fs-dropzone {
  position: relative;
  display: grid;
  justify-items: center;
  gap: 6px;
  padding: 24px 16px;
  border-radius: 14px;
  border: 1px dashed rgba(255, 255, 255, 0.22);
  background: rgba(255, 255, 255, 0.04);
  cursor: pointer;
  text-align: center;
  transition: border-color 0.18s, background 0.18s;
}

.fs-dropzone:hover {
  border-color: rgba(248, 196, 86, 0.55);
  background: rgba(248, 196, 86, 0.06);
}

.fs-dropzone input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.fs-dropzone svg {
  width: 26px;
  height: 26px;
  color: #f8c456;
}

.fs-dropzone strong {
  font-size: 14px;
  color: #ffffff;
}

.fs-dropzone small {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.54);
}

.fs-context-input {
  width: 100%;
  min-height: 54px;
  padding: 10px 12px !important;
  border-radius: 10px !important;
  border: 1px solid rgba(255, 255, 255, 0.10) !important;
  background: rgba(255, 255, 255, 0.04) !important;
  color: #f6f5f0 !important;
  font-size: 13px;
  line-height: 1.55;
}

.fs-context-input::placeholder {
  color: rgba(255, 255, 255, 0.36);
}

/* Attached File Pills */
.fs-files {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.fs-files li {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(248, 196, 86, 0.14);
  border: 1px solid rgba(248, 196, 86, 0.28);
  color: #ffe2a4;
  font-size: 12px;
}

.fs-files button {
  padding: 0 2px !important;
  border: 0 !important;
  background: transparent !important;
  color: #ffe2a4 !important;
  font-size: 14px;
  line-height: 1;
}

.fs-file-note {
  margin: 0;
  font-size: 12px;
  color: #f8c456;
}

/* Bottom Two-Sided Fastshot Toolbar */
.fs-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 12px 18px 14px 20px;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  background: rgba(255, 255, 255, 0.02);
}

.fs-controls-left {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

/* Contract Skill Selector Pill & Smoked-Glass Popover */
.fs-skill-wrap {
  position: relative;
}

.fs-skill-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 36px;
  padding: 0 13px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  background: rgba(255, 255, 255, 0.06) !important;
  color: rgba(255, 255, 255, 0.86) !important;
  font-size: 12.5px;
  font-weight: 580;
  transition: background 0.16s, border-color 0.16s, color 0.16s, box-shadow 0.16s;
}

.fs-skill-pill svg {
  width: 14px;
  height: 14px;
  color: #f8c456;
}

.fs-skill-pill.active {
  background: rgba(245, 154, 8, 0.16) !important;
  border-color: rgba(248, 196, 86, 0.48) !important;
  color: #ffe4a8 !important;
  box-shadow: 0 0 18px -6px rgba(245, 154, 8, 0.55);
}

.fs-skill-pill:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.12) !important;
  border-color: rgba(248, 196, 86, 0.55) !important;
  color: #ffffff !important;
}

.fs-caret {
  font-style: normal;
  font-size: 12px;
  opacity: 0.72;
  margin-top: -2px;
}

.fs-skill-popover {
  position: absolute;
  left: 0;
  bottom: calc(100% + 10px);
  width: min(580px, 88vw);
  border-radius: 18px;
  background: rgba(16, 17, 22, 0.94);
  backdrop-filter: blur(28px);
  -webkit-backdrop-filter: blur(28px);
  border: 1px solid rgba(255, 255, 255, 0.14);
  box-shadow: 0 28px 64px -16px rgba(0, 0, 0, 0.82);
  display: grid;
  grid-template-columns: 1fr 1.05fr;
  overflow: hidden;
  z-index: 40;
}

.fs-sp-list {
  padding: 10px;
  border-right: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 4px;
  max-height: 310px;
  overflow-y: auto;
}

.fs-sp-item {
  width: 100%;
  padding: 9px 11px !important;
  border-radius: 11px !important;
  border: 1px solid transparent !important;
  background: transparent !important;
  text-align: left;
  display: grid;
  gap: 2px;
  color: rgba(255, 255, 255, 0.86) !important;
  transition: background 0.14s, border-color 0.14s;
}

.fs-sp-item:hover {
  background: rgba(255, 255, 255, 0.07) !important;
}

.fs-sp-item.on,
.fs-sp-item.auto {
  background: rgba(245, 154, 8, 0.14) !important;
  border-color: rgba(248, 196, 86, 0.36) !important;
}

.fs-sp-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.fs-sp-item strong {
  font-size: 13px;
  font-weight: 680;
  color: #ffffff;
}

.fs-sp-item em {
  font-style: normal;
  font-size: 10.5px;
  color: #f8c456;
  font-family: ui-monospace, Consolas, monospace;
}

.fs-sp-item small {
  font-size: 11px;
  line-height: 1.4;
  color: rgba(255, 255, 255, 0.54);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.fs-sp-detail {
  padding: 14px 16px;
  display: grid;
  align-content: start;
  gap: 12px;
  background: rgba(255, 255, 255, 0.02);
}

.fs-sp-dhead {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.fs-sp-dhead span {
  font-size: 13px;
  font-weight: 720;
  color: #f8c456;
}

.fs-sp-sample {
  padding: 4px 10px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(248, 196, 86, 0.42) !important;
  background: rgba(248, 196, 86, 0.14) !important;
  color: #ffe4a8 !important;
  font-size: 11px;
  font-weight: 650;
}

.fs-sp-sample:hover {
  background: rgba(248, 196, 86, 0.24) !important;
}

.fs-sp-sec {
  display: grid;
  gap: 5px;
}

.fs-sp-sec b {
  font-size: 11px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.58);
  letter-spacing: 0.04em;
}

.fs-sp-sec ul {
  margin: 0;
  padding-left: 15px;
  display: grid;
  gap: 4px;
  font-size: 11.5px;
  line-height: 1.48;
  color: rgba(255, 255, 255, 0.84);
}

.fs-attach-pill {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 36px;
  padding: 0 13px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.84);
  font-size: 12.5px;
  font-weight: 560;
  cursor: pointer;
  transition: background 0.16s, border-color 0.16s, color 0.16s;
}

.fs-attach-pill:hover {
  background: rgba(255, 255, 255, 0.12);
  border-color: rgba(255, 255, 255, 0.26);
  color: #ffffff;
}

.fs-attach-pill input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.fs-attach-pill svg {
  width: 15px;
  height: 15px;
  color: rgba(248, 196, 86, 0.85);
}

.fs-attach-pill em {
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background: #f59a08;
  color: #141518;
  font-style: normal;
  font-size: 10.5px;
  font-weight: 800;
  display: grid;
  place-items: center;
}

.fs-controls {
  display: flex;
  align-items: center;
  gap: 8px;
}

.fs-stance {
  display: inline-flex;
  align-items: center;
}

.fs-stance select {
  height: 36px;
  padding: 0 26px 0 12px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  background: rgba(255, 255, 255, 0.06) !important;
  color: rgba(255, 255, 255, 0.86) !important;
  font-size: 12px !important;
  font-weight: 560;
  cursor: pointer;
}

.fs-stance select option {
  background: #18191d;
  color: #ffffff;
}

.fs-attach-btn {
  position: relative;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.82);
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: background 0.16s, border-color 0.16s, color 0.16s;
}

.fs-attach-btn:hover {
  background: rgba(255, 255, 255, 0.12);
  border-color: rgba(255, 255, 255, 0.28);
  color: #ffffff;
}

.fs-attach-btn input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.fs-attach-btn svg {
  width: 16px;
  height: 16px;
}

.fs-attach-btn em {
  position: absolute;
  top: -4px;
  right: -4px;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background: #f59a08;
  color: #141518;
  font-style: normal;
  font-size: 10px;
  font-weight: 800;
  display: grid;
  place-items: center;
}

/* Signature Warm Amber Circular Submit Button (1:1 Fastshot) */
.fs-send-btn {
  width: 38px;
  height: 38px;
  padding: 0 !important;
  border-radius: 50% !important;
  border: 0 !important;
  background: linear-gradient(180deg, #f9b234 0%, #ea8a0e 100%) !important;
  color: #141518 !important;
  display: grid;
  place-items: center;
  box-shadow: 0 6px 20px -4px rgba(245, 154, 8, 0.65);
  transition: transform 0.18s ease, box-shadow 0.18s ease, filter 0.18s ease;
}

.fs-send-btn:hover:not(:disabled) {
  transform: translateY(-1px) scale(1.04);
  filter: brightness(1.05);
  box-shadow: 0 10px 26px -4px rgba(245, 154, 8, 0.78);
}

.fs-send-btn:disabled {
  opacity: 0.42;
  box-shadow: none;
}

.fs-send-btn svg {
  width: 17px;
  height: 17px;
}

.fs-spinner {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 2px solid rgba(20, 21, 24, 0.28);
  border-top-color: #141518;
  animation: fsSpin 0.7s linear infinite;
}

@keyframes fsSpin {
  to { transform: rotate(360deg); }
}

.fs-config-btn {
  height: 36px;
  padding: 0 14px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(248, 196, 86, 0.45) !important;
  background: rgba(248, 196, 86, 0.14) !important;
  color: #ffe2a4 !important;
  font-size: 12.5px;
  font-weight: 650;
}

/* Live Streaming Strip */
.fs-stream {
  width: 100%;
  padding: 16px 20px;
  border-radius: 16px;
  background: rgba(18, 19, 24, 0.80);
  backdrop-filter: blur(20px);
  border: 1px solid rgba(248, 196, 86, 0.28);
  display: grid;
  gap: 8px;
}

.fs-stream-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  font-weight: 650;
  color: #f8c456;
}

.fs-stream-head i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #f59a08;
  box-shadow: 0 0 0 4px rgba(245, 154, 8, 0.28);
}

.fs-stream p {
  margin: 0;
  font-size: 13px;
  line-height: 1.65;
  color: rgba(255, 255, 255, 0.84);
  white-space: pre-wrap;
  max-height: 200px;
  overflow-y: auto;
}

.fs-foot-note {
  margin: 2px 0 0;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.42);
  letter-spacing: 0.03em;
}

@media (max-width: 680px) {
  .fs-toolbar {
    flex-direction: column;
    align-items: stretch;
  }
  .fs-controls {
    justify-content: flex-end;
  }
}
</style>
