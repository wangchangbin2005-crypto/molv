<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import ApprovalOrbitBackdrop from './ApprovalOrbitBackdrop.vue'
import { serviceMessage } from './serviceMessage'

type ProviderItem = {
  id: string
  name: string
  preset: string
  base_url: string
  model: string
  configured: boolean
  key_preview: string
  source: string
  builtin: boolean
  active: boolean
}

type ModelStatus = {
  configured: boolean
  model: string
  source: string
  provider_name?: string
  base_url?: string
  active_id?: string
  providers?: ProviderItem[]
  runtime_installed: boolean
  online: boolean
  message?: string
}

const PRESETS = [
  { id: 'deepseek', label: 'DeepSeek', base_url: 'https://api.deepseek.com', model: 'deepseek-chat', keyHint: 'sk-...' },
  { id: 'openai', label: 'OpenAI', base_url: 'https://api.openai.com/v1', model: 'gpt-4o-mini', keyHint: 'sk-proj-...' },
  { id: 'qwen', label: '通义千问 Qwen', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus', keyHint: 'sk-...' },
  { id: 'kimi', label: '月之暗面 Kimi', base_url: 'https://api.moonshot.cn/v1', model: 'moonshot-v1-8k', keyHint: 'sk-...' },
  { id: 'zhipu', label: '智谱 GLM', base_url: 'https://open.bigmodel.cn/api/paas/v4', model: 'glm-4-plus', keyHint: '填写智谱 API Key' },
  { id: 'openrouter', label: 'OpenRouter', base_url: 'https://openrouter.ai/api/v1', model: 'anthropic/claude-3.7-sonnet', keyHint: 'sk-or-v1-...' },
  { id: 'ollama', label: '本地 Ollama', base_url: 'http://127.0.0.1:11434/v1', model: 'qwen2.5:14b', keyHint: '本地运行可留空' },
  { id: 'custom', label: '自定义 API', base_url: 'https://', model: '', keyHint: 'OpenAI 兼容接口密钥' },
] as const

const emit = defineEmits<{ changed: [online: boolean, label?: string] }>()
const status = ref<ModelStatus | null>(null)
const working = ref(false)
const testingId = ref('')
const error = ref('')
const notice = ref('')

const formOpen = ref(false)
const editingId = ref('')
const showKey = ref(false)
const form = ref({
  preset: 'openai',
  name: '',
  base_url: 'https://api.openai.com/v1',
  model: 'gpt-4o-mini',
  api_key: '',
  activate: true,
})

const providers = computed(() => status.value?.providers || [])
const activeProvider = computed(() => providers.value.find(p => p.active) || providers.value[0] || null)
const activePresetMeta = computed(() => PRESETS.find(p => p.id === form.value.preset) || PRESETS[PRESETS.length - 1])

function syncEmit(data: ModelStatus) {
  const label = data.provider_name ? data.provider_name.replace(/（.*?）/g, '').trim() : data.model
  emit('changed', data.online, label)
}

async function apiCall(path: string, init?: RequestInit) {
  working.value = true
  error.value = ''
  notice.value = ''
  try {
    const res = await fetch(path, init)
    const data = await res.json()
    if (!res.ok) throw new Error(typeof data.detail === 'string' ? serviceMessage(data.detail) : '操作失败，请检查模型配置。')
    status.value = data
    if (data.message) notice.value = serviceMessage(data.message)
    syncEmit(data)
    return data as ModelStatus
  } catch (e) {
    error.value = e instanceof Error ? e.message : '无法连接本地后端。'
    return null
  } finally {
    working.value = false
    testingId.value = ''
  }
}

async function load() {
  await apiCall('/api/model')
}

async function selectProvider(id: string) {
  if (working.value || status.value?.active_id === id) return
  await apiCall('/api/model/select', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id }),
  })
}

async function testProvider(id?: string) {
  if (working.value) return
  testingId.value = id || status.value?.active_id || ''
  await apiCall('/api/model/test', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(id ? { id } : {}),
  })
}

async function removeProvider(p: ProviderItem) {
  if (working.value || p.builtin) return
  if (!window.confirm(`确定删除模型配置「${p.name}」吗？`)) return
  await apiCall('/api/model/providers/' + encodeURIComponent(p.id), { method: 'DELETE' })
  if (editingId.value === p.id) closeForm()
}

function applyPreset(presetId: string) {
  const p = PRESETS.find(item => item.id === presetId)
  if (!p) return
  form.value.preset = p.id
  form.value.base_url = p.base_url
  form.value.model = p.model
  if (!editingId.value || !form.value.name.trim()) {
    form.value.name = p.id === 'custom' ? '' : p.label
  }
}

function openCreate() {
  editingId.value = ''
  showKey.value = false
  form.value = {
    preset: 'openai',
    name: 'OpenAI',
    base_url: 'https://api.openai.com/v1',
    model: 'gpt-4o-mini',
    api_key: '',
    activate: true,
  }
  formOpen.value = true
}

function openEdit(p: ProviderItem) {
  editingId.value = p.id
  showKey.value = false
  form.value = {
    preset: p.preset || 'custom',
    name: p.name,
    base_url: p.base_url,
    model: p.model,
    api_key: '',
    activate: p.active,
  }
  formOpen.value = true
}

function closeForm() {
  formOpen.value = false
  editingId.value = ''
  form.value.api_key = ''
}

async function saveForm() {
  const ok = await apiCall('/api/model/providers', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      id: editingId.value || undefined,
      preset: form.value.preset,
      name: form.value.name,
      base_url: form.value.base_url,
      model: form.value.model,
      api_key: form.value.api_key,
      activate: form.value.activate,
    }),
  })
  if (ok) closeForm()
}

onMounted(load)
</script>

<template>
  <ApprovalOrbitBackdrop :motion-enabled="true" accent="gold" />

  <div class="ms-stage">
    <!-- Top Header -->
    <header class="ms-toolbar">
      <div class="ms-toolbar-left">
        <h1>AI 模型与接口配置</h1>
        <span class="ms-sub">支持配置多套 OpenAI 兼容 API（DeepSeek / OpenAI / 千问 / Kimi / 智谱 / Ollama），随时一键切换</span>
      </div>
      <div class="ms-toolbar-right">
        <span v-if="status" class="ms-status-pill" :class="status.online ? 'emerald' : 'amber'">
          <i aria-hidden="true"></i>{{ status.online ? '当前已就绪' : '待配置密钥' }}
        </span>
        <button type="button" class="ms-primary-btn" :disabled="working" @click="openCreate">＋ 新增 AI 接口</button>
      </div>
    </header>

    <div v-if="error" class="ms-alert error" role="alert">{{ error }}</div>
    <div v-if="notice" class="ms-alert notice" role="status">{{ notice }}</div>

    <!-- Add / Edit Provider Form -->
    <section v-if="formOpen" class="ms-shell ms-form-shell">
      <header class="ms-shell-head">
        <div class="ms-head-copy">
          <h2>{{ editingId ? '编辑 AI 接口配置' : '新增 AI 接口配置' }}</h2>
          <p>密钥使用本机系统凭证库加密存储，不会以明文返回前端。</p>
        </div>
        <button type="button" class="ms-ghost-btn sm" @click="closeForm">收起</button>
      </header>

      <form class="ms-form" @submit.prevent="saveForm">
        <!-- Quick Presets -->
        <div class="ms-presets">
          <span class="ms-field-label">快捷预设</span>
          <div class="ms-preset-pills">
            <button
              v-for="p in PRESETS"
              :key="p.id"
              type="button"
              class="ms-preset-pill"
              :class="{ on: form.preset === p.id }"
              @click="applyPreset(p.id)"
            >
              {{ p.label }}
            </button>
          </div>
        </div>

        <div class="ms-form-grid">
          <label class="ms-field">
            <span>配置名称</span>
            <input v-model="form.name" required maxlength="80" placeholder="例如：OpenAI GPT-4o / 公司千问专线" />
          </label>
          <label class="ms-field">
            <span>模型名称（Model ID）</span>
            <input v-model="form.model" required maxlength="120" placeholder="例如：gpt-4o-mini / qwen-plus / deepseek-chat" />
          </label>
        </div>

        <div class="ms-form-grid">
          <label class="ms-field">
            <span>API Base URL</span>
            <input v-model="form.base_url" required type="url" placeholder="https://api.openai.com/v1" />
          </label>
          <label class="ms-field">
            <span>API Key {{ editingId ? '（留空则保留原密钥）' : form.preset === 'ollama' ? '（本地 Ollama 可留空）' : '' }}</span>
            <div class="ms-key-input">
              <input
                v-model="form.api_key"
                :type="showKey ? 'text' : 'password'"
                :required="!editingId && form.preset !== 'ollama'"
                autocomplete="new-password"
                :placeholder="editingId ? '••••••••（如需更换请输入新 Key）' : activePresetMeta.keyHint"
              />
              <button type="button" class="ms-eye-btn" @click="showKey = !showKey">{{ showKey ? '隐藏' : '显示' }}</button>
            </div>
          </label>
        </div>

        <div class="ms-form-foot">
          <label class="ms-check">
            <input type="checkbox" v-model="form.activate" />
            <span>保存后立即切换为当前使用的 AI</span>
          </label>
          <div class="ms-actions">
            <button type="button" class="ms-ghost-btn" @click="closeForm">取消</button>
            <button type="submit" class="ms-primary-btn" :disabled="working">{{ working ? '正在保存…' : '保存配置' }}</button>
          </div>
        </div>
      </form>
    </section>

    <!-- Saved AI Providers List (One-Click Switch) -->
    <section class="ms-shell">
      <header class="ms-shell-head">
        <div class="ms-head-copy">
          <h2>选择当前使用的 AI</h2>
          <p>点击任意配置即可立即切换全站起草、审查、摘要与履约提取所使用的底层模型。</p>
        </div>
        <button type="button" class="ms-ghost-btn sm" :disabled="working" @click="load">刷新状态</button>
      </header>

      <div v-if="providers.length" class="ms-provider-list">
        <article
          v-for="p in providers"
          :key="p.id"
          class="ms-provider-row"
          :class="{ active: p.active }"
          @click="selectProvider(p.id)"
        >
          <span class="ms-radio" :class="{ on: p.active }" aria-hidden="true"><i></i></span>

          <div class="ms-provider-main">
            <div class="ms-provider-top">
              <strong>{{ p.name }}</strong>
              <code class="ms-code-chip">{{ p.model }}</code>
              <span v-if="p.active" class="ms-status-pill emerald"><i aria-hidden="true"></i>当前使用中</span>
              <span v-else-if="!p.configured" class="ms-status-pill amber"><i aria-hidden="true"></i>未配置密钥</span>
            </div>
            <p class="ms-provider-meta">
              <span>{{ p.base_url }}</span>
              <template v-if="p.key_preview">
                <em>·</em>
                <code>Key {{ p.key_preview }}</code>
              </template>
              <template v-if="p.builtin">
                <em>·</em>
                <span>来自 .env</span>
              </template>
            </p>
          </div>

          <div class="ms-provider-actions" @click.stop>
            <button v-if="!p.active" type="button" class="ms-use-btn" :disabled="working || !p.configured" @click="selectProvider(p.id)">
              切换使用
            </button>
            <button type="button" class="ms-ghost-btn sm" :disabled="working || !p.configured" @click="testProvider(p.id)">
              {{ testingId === p.id ? '测试中…' : '测试连接' }}
            </button>
            <button v-if="!p.builtin" type="button" class="ms-ghost-btn sm" :disabled="working" @click="openEdit(p)">编辑</button>
            <button v-if="!p.builtin" type="button" class="ms-del-btn" :disabled="working" @click="removeProvider(p)">删除</button>
          </div>
        </article>
      </div>
      <div v-else class="ms-loading">正在读取模型配置列表…</div>
    </section>

    <!-- Active Runtime Diagnostics Strip -->
    <section v-if="status" class="ms-shell">
      <dl class="ms-diag-3">
        <div class="ms-diag-cell">
          <dt>当前生效模型</dt>
          <dd><code class="ms-code-chip">{{ status.model || '未指定' }}</code></dd>
        </div>
        <div class="ms-diag-cell">
          <dt>当前 API 端点</dt>
          <dd class="mono">{{ activeProvider?.base_url || status.base_url || 'https://api.deepseek.com' }}</dd>
        </div>
        <div class="ms-diag-cell">
          <dt>运行环境（Harness）</dt>
          <dd>
            <span class="ms-status-pill" :class="status.runtime_installed ? 'emerald' : 'amber'">
              <i aria-hidden="true"></i>{{ status.runtime_installed ? '已安装' : '未安装' }}
            </span>
          </dd>
        </div>
      </dl>
    </section>
  </div>
</template>

<style scoped>
.ms-stage {
  position: relative;
  z-index: 1;
  max-width: 1120px;
  margin: 0 auto;
  display: grid;
  gap: 18px;
  color: #f4f5f7;
  padding-bottom: 40px;
}
.ms-stage h1,
.ms-stage h2,
.ms-stage p,
.ms-stage dl,
.ms-stage dd {
  margin: 0;
}

.ms-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 16px 22px;
  border-radius: 16px;
  background: rgba(17, 18, 22, 0.86);
  border: 1px solid rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(16px);
}
.ms-toolbar-left {
  display: grid;
  gap: 4px;
}
.ms-toolbar-left h1 {
  font-size: 20px;
  font-weight: 700;
  color: #ffffff;
}
.ms-sub {
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.5);
}
.ms-toolbar-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.ms-alert {
  padding: 12px 16px;
  border-radius: 12px;
  font-size: 13px;
}
.ms-alert.error {
  background: rgba(54, 22, 22, 0.9);
  border: 1px solid rgba(248, 113, 113, 0.34);
  color: #fecaca;
}
.ms-alert.notice {
  background: rgba(18, 42, 34, 0.9);
  border: 1px solid rgba(52, 211, 153, 0.32);
  color: #bbf7d0;
}

.ms-shell {
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.08);
  box-shadow: 0 22px 48px -28px rgba(0, 0, 0, 0.78);
}
.ms-form-shell {
  border-color: rgba(245, 184, 78, 0.28);
}
.ms-shell-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 16px 22px;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.ms-head-copy {
  display: grid;
  gap: 3px;
}
.ms-head-copy h2 {
  font-size: 15.5px;
  font-weight: 700;
  color: #ffffff;
}
.ms-head-copy p {
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.48);
}

/* Provider List */
.ms-provider-list {
  display: grid;
}
.ms-provider-row {
  display: grid;
  grid-template-columns: 20px minmax(0, 1fr) auto;
  align-items: center;
  gap: 16px;
  padding: 17px 22px;
  cursor: pointer;
  transition: background 0.15s ease;
}
.ms-provider-row + .ms-provider-row {
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}
.ms-provider-row:hover {
  background: rgba(255, 255, 255, 0.028);
}
.ms-provider-row.active {
  background: rgba(245, 176, 56, 0.06);
}

.ms-radio {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 1.5px solid rgba(255, 255, 255, 0.24);
  display: grid;
  place-items: center;
}
.ms-radio.on {
  border-color: #f5b038;
}
.ms-radio.on i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #f5b038;
  box-shadow: 0 0 8px rgba(245, 176, 56, 0.7);
}

.ms-provider-main {
  display: grid;
  gap: 5px;
  min-width: 0;
}
.ms-provider-top {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}
.ms-provider-top strong {
  font-size: 15px;
  font-weight: 600;
  color: #ffffff;
}
.ms-provider-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.48);
}
.ms-provider-meta em {
  font-style: normal;
  opacity: 0.45;
}
.ms-provider-meta code {
  font: 11.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.62);
}

.ms-provider-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

/* Form */
.ms-form {
  padding: 20px 22px;
  display: grid;
  gap: 16px;
}
.ms-presets {
  display: grid;
  gap: 8px;
}
.ms-field-label {
  font-size: 12px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.56);
}
.ms-preset-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}
.ms-preset-pill {
  padding: 6px 12px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: rgba(255, 255, 255, 0.035);
  color: rgba(255, 255, 255, 0.74);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}
.ms-preset-pill:hover {
  border-color: rgba(245, 184, 78, 0.4);
  color: #ffffff;
}
.ms-preset-pill.on {
  background: rgba(245, 176, 56, 0.15);
  border-color: rgba(245, 184, 78, 0.48);
  color: #fde09b;
}

.ms-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}
.ms-field {
  display: grid;
  gap: 6px;
}
.ms-field span {
  font-size: 12px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.6);
}
.ms-field input {
  width: 100%;
  box-sizing: border-box;
  padding: 9px 12px !important;
  border-radius: 9px !important;
  border: 1px solid rgba(255, 255, 255, 0.12) !important;
  background: #0b0c10 !important;
  color: #ffffff !important;
  font-size: 13px !important;
  outline: none;
}
.ms-field input:focus {
  border-color: rgba(245, 184, 78, 0.52) !important;
}
.ms-key-input {
  display: flex;
  gap: 8px;
}
.ms-key-input input {
  flex: 1;
}
.ms-eye-btn {
  padding: 0 12px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.045);
  color: rgba(255, 255, 255, 0.72);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}

.ms-form-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}
.ms-check {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.8);
  cursor: pointer;
}
.ms-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* Buttons */
.ms-primary-btn {
  padding: 8px 18px;
  border-radius: 9px;
  border: 1px solid rgba(255, 232, 178, 0.38);
  background: linear-gradient(135deg, #f8c85c 0%, #e08d16 100%);
  color: #161005;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
}
.ms-primary-btn:hover:not(:disabled) {
  filter: brightness(1.07);
}
.ms-use-btn {
  padding: 5px 12px;
  border-radius: 8px;
  border: 1px solid rgba(245, 184, 78, 0.38);
  background: rgba(245, 176, 56, 0.13);
  color: #fde09b;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.ms-use-btn:hover:not(:disabled) {
  background: rgba(245, 176, 56, 0.22);
}
.ms-ghost-btn {
  padding: 8px 15px;
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.045);
  color: rgba(255, 255, 255, 0.86);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.ms-ghost-btn.sm {
  padding: 5px 11px;
  font-size: 12px;
  border-radius: 8px;
}
.ms-ghost-btn:hover:not(:disabled) {
  border-color: rgba(245, 184, 78, 0.42);
  background: rgba(245, 176, 56, 0.12);
  color: #fde09b;
}
.ms-del-btn {
  padding: 5px 10px;
  border-radius: 8px;
  border: 1px solid rgba(248, 113, 113, 0.24);
  background: rgba(239, 68, 68, 0.08);
  color: #fca5a5;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.ms-del-btn:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.18);
}
button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

/* Diagnostics 3-Cell Strip */
.ms-diag-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.ms-diag-cell {
  padding: 16px 22px;
  display: grid;
  gap: 8px;
}
.ms-diag-cell + .ms-diag-cell {
  border-left: 1px solid rgba(255, 255, 255, 0.07);
}
.ms-diag-cell dt {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.46);
}
.ms-diag-cell dd {
  font-size: 13.5px;
  font-weight: 600;
  color: #ffffff;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ms-diag-cell dd.mono {
  font: 500 12.5px/1.4 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.72);
}

.ms-code-chip {
  display: inline-flex;
  padding: 3px 9px;
  border-radius: 6px;
  background: rgba(245, 176, 56, 0.12);
  border: 1px solid rgba(245, 176, 56, 0.28);
  font: 600 12px/1.2 ui-monospace, Consolas, monospace;
  color: #fde09b;
}
.ms-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 9px;
  border-radius: 6px;
  font-size: 11.5px;
  font-weight: 600;
}
.ms-status-pill i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
}
.ms-status-pill.emerald {
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(52, 211, 153, 0.28);
  color: #86efac;
}
.ms-status-pill.emerald i { background: #34d399; }
.ms-status-pill.amber {
  background: rgba(245, 176, 56, 0.12);
  border: 1px solid rgba(245, 176, 56, 0.28);
  color: #fde09b;
}
.ms-status-pill.amber i { background: #f5b038; }

.ms-loading {
  padding: 36px 22px;
  text-align: center;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.48);
}

@media (max-width: 820px) {
  .ms-form-grid,
  .ms-diag-3 {
    grid-template-columns: 1fr;
  }
  .ms-diag-cell + .ms-diag-cell {
    border-left: 0;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
  }
  .ms-provider-row {
    grid-template-columns: 20px minmax(0, 1fr);
  }
  .ms-provider-actions {
    grid-column: 1 / -1;
    padding-top: 8px;
    border-top: 1px solid rgba(255, 255, 255, 0.05);
  }
}
</style>
