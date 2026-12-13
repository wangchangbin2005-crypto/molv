<script setup lang="ts">
import {computed, ref} from 'vue'
import type {Clause, Contract} from './types'
import {locale} from './i18n'

type DiffRow = {
  id: string; heading: string; status: 'same' | 'modified' | 'added' | 'removed'
  base_heading: string; ext_heading: string; base_text: string; ext_text: string
  prefix: string; removed: string; added: string; suffix: string
}
type CompareResult = {
  base_version: number
  summary: {total: number; modified: number; added: number; removed: number; same: number}
  clauses: DiffRow[]
  parsed_clauses: Clause[]
}

const props = defineProps<{contract: Contract; versionNumber: number; canImport: boolean; busy: boolean}>()
const emit = defineEmits<{adopt: [clauses: Clause[]]}>()

const text = ref('')
const filename = ref('')
const loading = ref(false)
const error = ref('')
const result = ref<CompareResult | null>(null)
const onlyChanged = ref(true)
const statusLabel: Record<DiffRow['status'], string> = {modified: '已修改', added: '新增条款', removed: '被删除', same: '未改动'}

const visibleRows = computed(() => (result.value?.clauses || []).filter(r => !onlyChanged.value || r.status !== 'same'))

async function pickFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  loading.value = true; error.value = ''; filename.value = file.name
  try {
    const res = await fetch('/api/parse?filename=' + encodeURIComponent(file.name), {
      method: 'POST', headers: {'Content-Type': 'application/octet-stream'}, body: file,
    })
    const data = await res.json()
    if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '文件解析失败')
    text.value = data.text
    await runCompare()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '文件解析失败'
  } finally {
    loading.value = false
  }
}

async function runCompare() {
  if (!text.value.trim()) return
  loading.value = true; error.value = ''
  try {
    const res = await fetch('/api/contracts/' + encodeURIComponent(props.contract.id) + '/compare-external', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({text: text.value, version: props.versionNumber}),
    })
    const data = await res.json()
    if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '比对失败')
    result.value = data
  } catch (e) {
    error.value = e instanceof Error ? e.message : '比对失败'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="panel section ext-compare">
    <div class="ext-top">
      <div class="ext-title-block">
        <h2>相对方回传版本比对（防暗改）</h2>
        <p>{{ locale === 'en' ? `Upload the counterparty's returned DOCX / PDF / TXT or paste the full text to compare clause-by-clause against current V${versionNumber}.` : `上传对方发回的 DOCX / PDF / TXT，或粘贴回传正文，自动与当前 V${versionNumber} 逐条比对差异。` }}</p>
      </div>
      <label class="ext-upload-btn" :class="{ disabled: loading || busy }">
        <input type="file" accept=".docx,.pdf,.txt,.md" :disabled="loading || busy" @change="pickFile">
        <span>{{ loading ? '解析比对中…' : '上传回传文件' }}</span>
      </label>
    </div>

    <div v-if="filename" class="ext-file-bar">
      <span class="ext-file-dot" aria-hidden="true"></span>
      <span>已载入文件：{{ filename }}</span>
    </div>

    <p v-if="error" class="ext-error" role="alert">{{ error }}</p>

    <div class="ext-input">
      <textarea
        v-model="text"
        rows="4"
        maxlength="100000"
        :disabled="loading || busy"
        placeholder="也可直接粘贴相对方发回的合同全文，点击开始比对…"
      ></textarea>
      <div class="ext-actions">
        <div class="ext-actions-left">
          <button type="button" class="ext-btn-primary" :disabled="loading || busy || !text.trim()" @click="runCompare">
            {{ loading ? '逐条比对中…' : '开始逐条比对' }}
          </button>
          <button
            v-if="result || text || filename"
            type="button"
            class="ext-btn-ghost"
            :disabled="loading || busy"
            @click="result = null; text = ''; filename = ''; error = ''"
          >
            清空内容
          </button>
        </div>
        <span v-if="text.trim()" class="ext-char-count">{{ text.trim().length.toLocaleString() }} 字</span>
      </div>
    </div>

    <div v-if="result" class="ext-result">
      <div class="ext-bar">
        <div class="ext-stats">
          <span class="ext-pill ext-pill-base">基准 V{{ result.base_version }}</span>
          <span v-if="result.summary.modified" class="ext-pill ext-pill-modified">修改 <b>{{ result.summary.modified }}</b></span>
          <span v-if="result.summary.added" class="ext-pill ext-pill-added">新增 <b>{{ result.summary.added }}</b></span>
          <span v-if="result.summary.removed" class="ext-pill ext-pill-removed">删除 <b>{{ result.summary.removed }}</b></span>
          <span v-if="result.summary.same" class="ext-pill ext-pill-same">未变 <b>{{ result.summary.same }}</b></span>
        </div>
        <label class="ext-toggle">
          <input type="checkbox" v-model="onlyChanged">
          <span>只看有变动的条款</span>
        </label>
      </div>

      <div v-if="!visibleRows.length" class="ext-empty">
        {{ onlyChanged ? '相对方回传版本与当前 V' + result.base_version + ' 完全一致，未发现改动。' : '无可展示条款。' }}
      </div>

      <div v-else class="ext-sheets">
        <div class="ext-head">
          <div class="ext-head-cell">
            <span class="ext-col-dot ext-col-dot-base" aria-hidden="true"></span>
            <span>我方基准 · V{{ result.base_version }}</span>
          </div>
          <div class="ext-head-cell">
            <span class="ext-col-dot ext-col-dot-ext" aria-hidden="true"></span>
            <span>相对方回传版本</span>
          </div>
        </div>

        <article v-for="row in visibleRows" :key="row.id" class="ext-row" :class="'is-' + row.status">
          <header class="ext-row-head">
            <h3>{{ row.status === 'added' ? '新增 · ' + row.heading : row.id === '0' ? row.heading : '第 ' + row.id + ' 条 · ' + row.heading }}</h3>
            <span class="ext-tag" :class="'ext-tag-' + row.status">{{ statusLabel[row.status] }}</span>
          </header>
          <div class="ext-pair">
            <p v-if="row.base_text">{{ row.prefix }}<del v-if="row.removed">{{ row.removed }}</del>{{ row.suffix }}</p>
            <p v-else class="ext-placeholder">（我方基准版本无此条款）</p>
            <p v-if="row.ext_text">{{ row.prefix }}<ins v-if="row.added">{{ row.added }}</ins>{{ row.suffix }}</p>
            <p v-else class="ext-placeholder">（相对方已删除此条款）</p>
          </div>
        </article>
      </div>

      <div v-if="canImport && (result.summary.modified || result.summary.added || result.summary.removed)" class="ext-adopt">
        <p>确认对方回传版本可作为下一轮修订基线后，可一键导入为新的草稿版本继续送审。</p>
        <button type="button" class="ext-btn-adopt" :disabled="busy" @click="emit('adopt', result.parsed_clauses)">
          将回传正文保存为新草稿版本
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.ext-compare {
  background: #111216 !important;
  border: 1px solid rgba(255, 255, 255, 0.09) !important;
  border-radius: 14px !important;
  padding: 22px 24px !important;
  color: #e8eaef !important;
  box-shadow: none !important;
}

.ext-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.ext-title-block h2 {
  margin: 0 !important;
  font-size: 16px !important;
  font-weight: 650 !important;
  color: #f4f5f8 !important;
  letter-spacing: 0.01em;
}

.ext-title-block p {
  margin: 5px 0 0 !important;
  font-size: 13px !important;
  line-height: 1.55 !important;
  color: rgba(255, 255, 255, 0.56) !important;
}

.ext-upload-btn {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 8px 14px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.04);
  color: #eef0f4 !important;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
}

.ext-upload-btn:hover:not(.disabled) {
  background: rgba(244, 198, 104, 0.10);
  border-color: rgba(244, 198, 104, 0.36);
  color: #f9dfa4 !important;
}

.ext-upload-btn.disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.ext-upload-btn input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.ext-file-bar {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding: 5px 11px;
  border-radius: 6px;
  background: rgba(52, 211, 153, 0.09);
  border: 1px solid rgba(52, 211, 153, 0.24);
  color: #7ee7c0;
  font-size: 12.5px;
}

.ext-file-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #34d399;
  flex: none;
}

.ext-error {
  margin: 12px 0 0 !important;
  padding: 10px 13px;
  border-radius: 8px;
  background: rgba(248, 113, 113, 0.10);
  border: 1px solid rgba(248, 113, 113, 0.28);
  color: #fca5a5 !important;
  font-size: 13px;
}

.ext-input {
  display: grid;
  gap: 12px;
  margin-top: 14px;
}

.ext-input textarea {
  width: 100%;
  min-height: 104px;
  padding: 12px 14px !important;
  border-radius: 10px !important;
  background: #0b0c10 !important;
  border: 1px solid rgba(255, 255, 255, 0.10) !important;
  color: #edf0f5 !important;
  font-size: 13.5px;
  line-height: 1.65;
  resize: vertical;
  box-shadow: none !important;
  transition: border-color 0.16s ease;
}

.ext-input textarea::placeholder {
  color: rgba(255, 255, 255, 0.34) !important;
}

.ext-input textarea:focus {
  outline: none !important;
  border-color: rgba(244, 198, 104, 0.48) !important;
}

.ext-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.ext-actions-left {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.ext-btn-primary {
  padding: 8px 16px;
  border-radius: 8px;
  border: 1px solid rgba(245, 200, 112, 0.42);
  background: linear-gradient(180deg, #e7b556 0%, #cf9532 100%);
  color: #151108;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  transition: filter 0.16s ease, opacity 0.16s ease;
}

.ext-btn-primary:hover:not(:disabled) {
  filter: brightness(1.06);
}

.ext-btn-primary:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.ext-btn-ghost {
  padding: 8px 13px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.10);
  background: transparent;
  color: rgba(255, 255, 255, 0.68);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.16s ease, color 0.16s ease, border-color 0.16s ease;
}

.ext-btn-ghost:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.05);
  border-color: rgba(255, 255, 255, 0.18);
  color: #f4f5f8;
}

.ext-char-count {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: rgba(255, 255, 255, 0.42);
}

.ext-result {
  margin-top: 18px;
  padding-top: 18px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

.ext-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.ext-stats {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
}

.ext-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 9px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  border: 1px solid rgba(255, 255, 255, 0.10);
}

.ext-pill b {
  font-weight: 700;
}

.ext-pill-base {
  background: rgba(255, 255, 255, 0.05);
  color: #d6dae2;
}

.ext-pill-modified {
  background: rgba(245, 184, 72, 0.11);
  border-color: rgba(245, 184, 72, 0.28);
  color: #f5c973;
}

.ext-pill-added {
  background: rgba(52, 211, 153, 0.11);
  border-color: rgba(52, 211, 153, 0.28);
  color: #6ee7b7;
}

.ext-pill-removed {
  background: rgba(248, 113, 113, 0.11);
  border-color: rgba(248, 113, 113, 0.28);
  color: #fca5a5;
}

.ext-pill-same {
  background: rgba(255, 255, 255, 0.03);
  border-color: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.56);
}

.ext-toggle {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.68) !important;
  cursor: pointer;
  user-select: none;
}

.ext-toggle input {
  width: 14px;
  height: 14px;
  margin: 0;
  accent-color: #e4b152;
  cursor: pointer;
}

.ext-empty {
  padding: 28px 16px;
  text-align: center;
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  background: #0d0e12;
  color: rgba(255, 255, 255, 0.54);
  font-size: 13.5px;
}

.ext-sheets {
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-radius: 10px;
  overflow: hidden;
  background: #0d0e12;
}

.ext-head,
.ext-pair {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.ext-head {
  background: #16181f;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.ext-head-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  font-size: 12.5px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.72);
  font-variant-numeric: tabular-nums;
}

.ext-head-cell + .ext-head-cell {
  border-left: 1px solid rgba(255, 255, 255, 0.08);
}

.ext-col-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex: none;
}

.ext-col-dot-base {
  background: rgba(255, 255, 255, 0.42);
}

.ext-col-dot-ext {
  background: #e7b556;
}

.ext-row + .ext-row {
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

.ext-row-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 16px;
  background: #13151b;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.ext-row-head h3 {
  margin: 0 !important;
  font-size: 13.5px !important;
  font-weight: 600 !important;
  color: #f2f4f8 !important;
  line-height: 1.4;
}

.ext-tag {
  flex: none;
  padding: 2px 8px;
  border-radius: 5px;
  font-size: 11.5px;
  font-weight: 600;
  border: 1px solid transparent;
}

.ext-tag-modified {
  background: rgba(245, 184, 72, 0.12);
  border-color: rgba(245, 184, 72, 0.28);
  color: #f5c973;
}

.ext-tag-added {
  background: rgba(52, 211, 153, 0.12);
  border-color: rgba(52, 211, 153, 0.28);
  color: #6ee7b7;
}

.ext-tag-removed {
  background: rgba(248, 113, 113, 0.12);
  border-color: rgba(248, 113, 113, 0.28);
  color: #fca5a5;
}

.ext-tag-same {
  background: rgba(255, 255, 255, 0.05);
  border-color: rgba(255, 255, 255, 0.10);
  color: rgba(255, 255, 255, 0.56);
}

.ext-pair p {
  margin: 0 !important;
  padding: 12px 16px 14px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  line-height: 1.75;
  font-size: 13.5px;
  color: #d6d9e2 !important;
}

.ext-pair p + p {
  border-left: 1px solid rgba(255, 255, 255, 0.07);
}

.ext-pair p.ext-placeholder {
  color: rgba(255, 255, 255, 0.34) !important;
  font-style: italic;
}

.ext-pair del {
  background: rgba(248, 113, 113, 0.16);
  color: #fca5a5;
  text-decoration: line-through;
  text-decoration-color: rgba(252, 165, 165, 0.65);
  border-radius: 3px;
  padding: 1px 3px;
}

.ext-pair ins {
  background: rgba(52, 211, 153, 0.15);
  color: #6ee7b7;
  text-decoration: none;
  border-bottom: 1px solid rgba(110, 231, 183, 0.45);
  border-radius: 3px;
  padding: 1px 3px;
}

.ext-adopt {
  margin-top: 14px;
  padding: 13px 16px;
  border-radius: 10px;
  background: rgba(244, 198, 104, 0.06);
  border: 1px solid rgba(244, 198, 104, 0.22);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.ext-adopt p {
  margin: 0 !important;
  font-size: 13px;
  color: #e6d8b9 !important;
  line-height: 1.5;
}

.ext-btn-adopt {
  padding: 8px 14px;
  border-radius: 8px;
  border: 1px solid rgba(244, 198, 104, 0.38);
  background: rgba(244, 198, 104, 0.12);
  color: #fae1aa;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.16s ease, border-color 0.16s ease;
}

.ext-btn-adopt:hover:not(:disabled) {
  background: rgba(244, 198, 104, 0.20);
  border-color: rgba(244, 198, 104, 0.56);
}

.ext-btn-adopt:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

@media (max-width: 720px) {
  .ext-compare {
    padding: 16px !important;
  }
  .ext-head,
  .ext-pair {
    grid-template-columns: 1fr;
  }
  .ext-head-cell + .ext-head-cell,
  .ext-pair p + p {
    border-left: 0;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
  }
}
</style>
