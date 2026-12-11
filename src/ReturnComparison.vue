<script setup lang="ts">
import LiveJob from './LiveJob.vue'
import { computed, ref, watch } from 'vue'
import { locale, translateString } from './i18n'
import type { Contract, Job } from './types'
import { serviceMessage } from './serviceMessage'

const props = defineProps<{ contract: Contract; job?: Job; busy: boolean }>()
const emit = defineEmits<{
  refresh: []
  accept: [id: string, facts: Record<string, string>, edits: Record<string, string>]
  saveClause: [kind: 'clauses' | 'attachments', clauseId: string, text: string]
  legacyAccept: [id: string]
  openLegacy: [id: string]
  retry: [job: Job]
}>()

const base = computed(() => props.contract.versions.find(v => v.number === props.contract.submitted)!)
const batch = computed(() => props.contract.return_batches?.find(b => b.version === base.value.number))
const notes = computed(() => props.contract.reviews.filter(n => (batch.value ? batch.value.reviews.includes(n.id) : n.version === base.value.number)))
const business = computed(() => notes.value.filter(n => batch.value?.owner_edit || n.source === 'business_fact'))

const answers = ref<Record<string, string>>({})
const customEdits = ref<Record<string, string>>({})
const editingId = ref('')
const editingText = ref('')
const onlyChanges = ref(false)
const activeMode = ref<'overview' | 'clause' | 'attachments'>('clause')
const activeId = ref('')
const noteFilter = ref<'all' | 'fill' | 'negotiate' | 'legal'>('all')

type NoteCategory = 'fill' | 'negotiate' | 'legal'

function classifyNote(text: string): NoteCategory {
  if (/验收|安全责任|意外险|人身伤害|知识产权|既有成果|权属|违约|解除|停摆|费用分担/.test(text)) return 'negotiate'
  if (/地址|联系人|电话|邮箱|收款账户|账号|起止日|交付节点|管辖|行政区划|住所地/.test(text)) return 'fill'
  if (/保密|优先顺序|补充约定|冲突|适用顺序/.test(text)) return 'legal'
  if (/待确认|待核实|占位符|空白/.test(text)) return 'fill'
  return 'legal'
}

const categoryMeta: Record<NoteCategory, { label: string; tone: string }> = {
  fill: { label: '补业务信息', tone: 'amber' },
  negotiate: { label: '商业确认', tone: 'slate' },
  legal: { label: '合规衔接', tone: 'emerald' },
}

const validFacts = computed(() =>
  business.value.every(n => {
    const text = answers.value[n.clause]?.trim()
    return !!text && text !== base.value.clauses.find(c => c.id === n.clause)?.text.trim()
  }),
)

const legacyRun = computed(() => [...props.contract.runs].reverse().find(r => r.version === base.value.number && r.purpose !== 'assessment' && r.status === 'ready'))
const saved = computed(() => props.contract.versions.find(v => v.number === base.value.number + 1))
const result = computed(() => (props.job?.result?.batch === batch.value?.id ? props.job?.result : null))

const changes = computed(() => {
  const mapped = new Map(result.value?.changes?.map(c => [c.clause, c]) || [])
  if (!batch.value) {
    const target = legacyRun.value?.clause || props.job?.result?.target
    const text = legacyRun.value?.proposal || props.job?.result?.proposal
    if (target && text) mapped.set(target, { clause: target, text, reviews: notes.value.map(n => n.id) })
  }
  return mapped
})

const ready = computed(() => !!batch.value?.owner_edit || !!saved.value || !!changes.value.size)
const canEditClauses = computed(() => props.contract.status === 'returned' && (!!saved.value || (!!batch.value && ready.value)))

function diff(old: string, next: string) {
  let i = 0
  let j = 0
  while (i < Math.min(old.length, next.length) && old[i] === next[i]) i++
  while (j < Math.min(old.length, next.length) - i && old[old.length - 1 - j] === next[next.length - 1 - j]) j++
  return {
    prefix: old.slice(0, i),
    left: old.slice(i, old.length - j),
    right: next.slice(i, next.length - j),
    suffix: old.slice(old.length - j),
  }
}

const rows = computed(() =>
  (batch.value?.attachment ? base.value.attachments : base.value.clauses).map(c => {
    const change = changes.value.get(c.id)
    const next =
      saved.value?.[batch.value?.attachment ? 'attachments' : 'clauses'].find(x => x.id === c.id)?.text ??
      customEdits.value[c.id] ??
      answers.value[c.id] ??
      change?.text ??
      c.text
    const itemNotes = notes.value.filter(n => change?.reviews.includes(n.id) || n.clause === c.id)
    return {
      c,
      next,
      changed: c.text !== next,
      editedByOwner: !!customEdits.value[c.id],
      diff: locale.value === 'en' ? diff(translateString(c.text), translateString(next)) : diff(c.text, next),
      notes: itemNotes,
    }
  }),
)

const visibleRows = computed(() => rows.value.filter(r => !onlyChanges.value || r.changed))
const changedCount = computed(() => rows.value.filter(r => r.changed).length)

const classifiedNotes = computed(() =>
  notes.value.map(n => ({
    ...n,
    category: classifyNote(n.text),
  })),
)

const filteredNotes = computed(() =>
  noteFilter.value === 'all'
    ? classifiedNotes.value
    : classifiedNotes.value.filter(n => n.category === noteFilter.value),
)

const aiGuide = computed(() => {
  const fill = classifiedNotes.value.filter(n => n.category === 'fill')
  const negotiate = classifiedNotes.value.filter(n => n.category === 'negotiate')
  const legal = classifiedNotes.value.filter(n => n.category === 'legal')
  const uniqClauses = (list: typeof classifiedNotes.value) =>
    Array.from(new Set(list.map(n => n.clause).filter(Boolean)))
  const placeholderCount = rows.value.reduce((sum, r) => {
    const matches = r.next.match(/【(?:待确认|待核实|待业务确认)[^】]*】/g)
    return sum + (matches ? matches.length : 0)
  }, 0)

  const bullets: { key: NoteCategory; tag: string; tone: string; title: string; desc: string; clauses: string[] }[] = []
  if (fill.length) {
    bullets.push({
      key: 'fill',
      tag: '补业务信息',
      tone: 'amber',
      title: `补齐 ${fill.length} 处缺失的实体与履约信息`,
      desc: '核实并填入双方送达地址/联系方式、交付起止日期、收款账户及管辖地名等关键信息。',
      clauses: uniqClauses(fill),
    })
  }
  if (negotiate.length) {
    bullets.push({
      key: 'negotiate',
      tag: '商业确认',
      tone: 'slate',
      title: `确认 ${negotiate.length} 项核心商业与权责边界`,
      desc: '重点核对验收与付款条件、安全/保险责任归属、知识产权权属及违约解除处理是否符合商务共识。',
      clauses: uniqClauses(negotiate),
    })
  }
  if (legal.length) {
    bullets.push({
      key: 'legal',
      tag: '合规衔接',
      tone: 'emerald',
      title: `核对 ${legal.length} 项合规与条款优先级完善`,
      desc: 'AI 已按法务口径补全保密期限及补充协议优先顺序等兜底措辞，无异议可直接采纳。',
      clauses: uniqClauses(legal),
    })
  }

  return {
    bullets,
    placeholderCount,
  }
})

watch(
  visibleRows,
  list => {
    if (!list.length) {
      activeId.value = ''
      return
    }
    if (!list.some(r => r.c.id === activeId.value)) {
      const firstChanged = list.find(r => r.changed) || list[0]
      activeId.value = firstChanged.c.id
    }
  },
  { immediate: true },
)

const activeRow = computed(() => visibleRows.value.find(r => r.c.id === activeId.value) ?? visibleRows.value[0] ?? null)
const activeIdx = computed(() => visibleRows.value.findIndex(r => r.c.id === activeRow.value?.c.id))
const activeBusinessNotes = computed(() => (activeRow.value ? business.value.filter(n => n.clause === activeRow.value!.c.id) : []))

function selectClause(id: string) {
  if (editingId.value && editingId.value !== id) cancelEdit()
  activeId.value = id
  activeMode.value = 'clause'
}

function stepClause(delta: number) {
  const next = visibleRows.value[activeIdx.value + delta]
  if (next) selectClause(next.c.id)
}

function startEdit(id: string, currentText: string) {
  editingId.value = id
  editingText.value = currentText
}

function cancelEdit() {
  editingId.value = ''
  editingText.value = ''
}

function saveInline(id: string) {
  const text = editingText.value.trim()
  if (!text) return
  if (saved.value) {
    emit('saveClause', batch.value?.attachment ? 'attachments' : 'clauses', id, text)
  } else {
    customEdits.value = { ...customEdits.value, [id]: text }
  }
  cancelEdit()
}
</script>

<template>
  <section class="compare-return rc-shell-wrap">
    <!-- Loading / Failure Notice -->
    <div v-if="!ready" role="status" class="rc-status-banner">
      <template v-if="job?.status === 'failed'">
        <span>{{ serviceMessage(job.error || '修订生成失败') }}</span>
        <button type="button" class="rc-paper-btn" :disabled="busy" @click="emit('retry', job)">重新生成整版建议</button>
      </template>
      <LiveJob v-else-if="job" :job="job" @finished="$emit('refresh')" />
      <template v-else>正在加载本轮修订任务…</template>
    </div>

    <!-- Unified Obsidian × Champagne-Gold × Warm-Ivory 2-Column Revision Workbench -->
    <div class="rc-window">
      <!-- LEFT OBSIDIAN DIRECTORY SIDEBAR (uses <div> instead of <nav> to avoid style.css global nav button span width:27px!) -->
      <aside class="rc-sidebar">
        <div class="rc-side-head">
          <div class="rc-side-title-row">
            <strong>修订目录</strong>
            <span class="rc-side-badge">{{ changedCount }}/{{ rows.length }} 有改动</span>
          </div>
          <!-- Filter switch logically placed right above the clause list it filters -->
          <div v-if="ready" class="rc-side-filter">
            <button
              type="button"
              class="rc-filter-chip"
              :class="{ on: !onlyChanges }"
              @click="onlyChanges = false"
            >
              全部 ({{ rows.length }})
            </button>
            <button
              type="button"
              class="rc-filter-chip"
              :class="{ on: onlyChanges }"
              @click="onlyChanges = true"
            >
              仅看改动 ({{ changedCount }})
            </button>
          </div>
        </div>

        <div class="rc-side-scroll">
          <!-- AI Summary & Return Notes Entry -->
          <button
            type="button"
            class="rc-side-item rc-side-overview"
            :class="{ active: activeMode === 'overview' }"
            @click="activeMode = 'overview'"
          >
            <svg width="15" height="15" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
              <path d="M10 2.5 11.8 7.5 16.8 9.3 11.8 11.1 10 16.1 8.2 11.1 3.2 9.3 8.2 7.5 10 2.5Z" stroke-linejoin="round" />
            </svg>
            <span class="rc-item-text">AI 修订要点总结</span>
            <span class="rc-item-count">{{ notes.length }}</span>
          </button>

          <div class="rc-side-divider">{{ batch?.attachment ? '退回附件列表' : '合同条款列表' }}</div>

          <div class="rc-clause-list">
            <button
              v-for="row in visibleRows"
              :key="row.c.id"
              type="button"
              class="rc-side-item"
              :class="{ active: activeMode === 'clause' && activeRow?.c.id === row.c.id }"
              @click="selectClause(row.c.id)"
            >
              <span class="rc-item-num">{{ batch?.attachment ? '附' + row.c.id : String(row.c.id).padStart(2, '0') }}</span>
              <span class="rc-item-text">{{ row.c.heading }}</span>
              <i
                class="rc-dot"
                :class="row.editedByOwner ? 'emerald' : row.changed ? 'amber' : 'muted'"
                :title="row.editedByOwner ? '已手动微调' : row.changed ? '有修订建议' : '未改动'"
                aria-hidden="true"
              ></i>
            </button>
          </div>

          <!-- Attachments -->
          <button
            v-if="base.attachments.length && !batch?.attachment"
            type="button"
            class="rc-side-item rc-side-attach"
            :class="{ active: activeMode === 'attachments' }"
            @click="activeMode = 'attachments'"
          >
            <svg width="15" height="15" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
              <rect x="4" y="3" width="12" height="14" rx="2" />
              <path d="M7.5 8h5M7.5 11.5h5" stroke-linecap="round" />
            </svg>
            <span class="rc-item-text">沿用送审版附件</span>
            <span class="rc-item-count">{{ base.attachments.length }}</span>
          </button>
        </div>

        <!-- Compact Legend -->
        <div class="rc-side-legend">
          <span><i class="rc-dot amber"></i>有修订</span>
          <span><i class="rc-dot emerald"></i>已微调</span>
          <span><i class="rc-dot muted"></i>未改动</span>
        </div>
      </aside>

      <!-- RIGHT WARM-IVORY READING & REVISION WORKSPACE -->
      <div class="rc-workspace">
        <!-- Workspace Header (Clean, Zero Redundant Subtitles) -->
        <header class="rc-ws-head">
          <div class="rc-ws-title-area">
            <h2 class="rc-ws-title">
              <template v-if="activeMode === 'overview'">
                <span class="rc-ai-spark-tag">AI 辅助总结</span>
                <span>法务修改意见与行动清单</span>
              </template>
              <template v-else-if="activeMode === 'attachments'">沿用送审版附件</template>
              <template v-else-if="activeRow">
                <span class="rc-ws-cl-tag">{{ batch?.attachment ? '附件 ' + activeRow.c.id : '第 ' + activeRow.c.id + ' 条' }}</span>
                <span>{{ activeRow.c.heading }}</span>
                <span
                  class="rc-ws-state-pill"
                  :class="activeRow.editedByOwner ? 'emerald' : activeRow.changed ? 'amber' : 'neutral'"
                >
                  {{ activeRow.editedByOwner ? '已微调' : activeRow.changed ? '有修订' : '无改动' }}
                </span>
              </template>
              <template v-else>合同修订工作台</template>
            </h2>
          </div>

          <div class="rc-ws-actions">
            <button
              v-if="!batch && !saved && ready"
              type="button"
              class="rc-gold-btn"
              :disabled="busy"
              @click="legacyRun ? emit('legacyAccept', legacyRun.id) : job && emit('openLegacy', job.id)"
            >
              {{ legacyRun ? '采纳修订，生成 V' + (base.number + 1) : '核对修订建议' }} →
            </button>
            <button
              v-if="batch && !saved && ready && (batch.owner_edit || job)"
              type="button"
              class="rc-gold-btn"
              :disabled="busy || !validFacts || !!editingId"
              @click="emit('accept', batch.owner_edit ? batch.id : job!.id, answers, customEdits)"
            >
              {{ batch.owner_edit ? '保存修订' : '采纳整版修订' }} · 生成 V{{ base.number + 1 }} →
            </button>
          </div>
        </header>

        <!-- Saved Notice Strip -->
        <div v-if="saved && contract.status === 'returned'" class="rc-saved-strip">
          已采纳生成 <strong>V{{ saved.number }}</strong>。如仍有【待确认】需按沟通结果微调，可在下方「修订后定稿」点击「编辑本条」保存后再重新送审。
        </div>

        <!-- VIEW 1: Concise AI Revision Summary & Categorized Notes -->
        <div v-if="activeMode === 'overview'" class="rc-ws-body">
          <!-- 01: Distilled 3-Point AI Action Brief (Zero Fluff / Zero Duplication) -->
          <section class="rc-sec">
            <div class="rc-sec-head">
              <span class="rc-sec-num">01</span>
              <h3>AI 修订要点提炼</h3>
              <span v-if="aiGuide.placeholderCount > 0" class="rc-ph-badge">
                拟稿剩余 {{ aiGuide.placeholderCount }} 处待补占位符
              </span>
              <span v-else class="rc-ph-badge ok">占位符已全部补齐</span>
            </div>

            <div class="rc-ai-brief-card">
              <div v-for="b in aiGuide.bullets" :key="b.key" class="rc-ai-brief-row">
                <span class="rc-ov-cat" :class="b.tone">{{ b.tag }}</span>
                <div class="rc-ai-brief-main">
                  <strong>{{ b.title }}</strong>
                  <p>{{ b.desc }}</p>
                </div>
                <div class="rc-ai-brief-links">
                  <button v-for="cid in b.clauses" :key="b.key + '-' + cid" type="button" class="rc-clause-chip" @click="selectClause(cid)">
                    第 {{ cid }} 条
                  </button>
                </div>
              </div>
            </div>
          </section>

          <!-- 02: Categorized Legal Return Notes List -->
          <section class="rc-sec">
            <div class="rc-sec-head">
              <span class="rc-sec-num">02</span>
              <h3>逐条法务退回明细（{{ filteredNotes.length }} 项）</h3>
              <div class="rc-note-filters">
                <button type="button" :class="{ on: noteFilter === 'all' }" @click="noteFilter = 'all'">全部</button>
                <button type="button" :class="{ on: noteFilter === 'fill' }" @click="noteFilter = 'fill'">补业务信息</button>
                <button type="button" :class="{ on: noteFilter === 'negotiate' }" @click="noteFilter = 'negotiate'">商业确认</button>
                <button type="button" :class="{ on: noteFilter === 'legal' }" @click="noteFilter = 'legal'">合规衔接</button>
              </div>
            </div>
            <div class="rc-overview-list">
              <div v-for="(n, idx) in filteredNotes" :key="n.id" class="rc-overview-row">
                <div class="rc-ov-top">
                  <div class="rc-ov-left">
                    <span class="rc-ov-idx">{{ String(idx + 1).padStart(2, '0') }}</span>
                    <span class="rc-ov-cat" :class="categoryMeta[n.category].tone">{{ categoryMeta[n.category].label }}</span>
                  </div>
                  <button v-if="n.clause" type="button" class="rc-ov-jump" @click="selectClause(n.clause)">
                    去修改第 {{ n.clause }} 条 →
                  </button>
                </div>
                <p class="rc-ov-text">{{ n.text }}</p>
              </div>
            </div>
          </section>
        </div>

        <!-- VIEW 2: Attachments -->
        <div v-else-if="activeMode === 'attachments'" class="rc-ws-body">
          <div v-for="(a, idx) in base.attachments" :key="a.id" class="rc-sec">
            <div class="rc-sec-head">
              <span class="rc-sec-num">{{ String(idx + 1).padStart(2, '0') }}</span>
              <h3>附件 {{ a.id }} · {{ a.heading }}</h3>
            </div>
            <div class="rc-card-box">{{ a.text }}</div>
          </div>
        </div>

        <!-- VIEW 3: Streamlined Clause Revision Flow -->
        <div v-else-if="activeRow" class="rc-ws-body">
          <!-- 01: Legal Return Feedback & Citations -->
          <section v-if="activeRow.notes.length" class="rc-sec">
            <div class="rc-sec-head">
              <span class="rc-sec-num">01</span>
              <h3>法务退回意见与依据</h3>
            </div>
            <div class="rc-points-card">
              <div v-for="n in activeRow.notes" :key="n.id" class="rc-point-item">
                <div class="rc-point-row">
                  <span class="rc-point-tag amber">退回原因</span>
                  <p class="rc-point-text">{{ n.text }}</p>
                </div>
                <div v-for="s in n.sources" :key="s.kind + s.id + s.text" class="rc-point-row">
                  <span class="rc-point-tag sage">参考依据</span>
                  <p class="rc-point-text">
                    <b>{{ s.kind === 'attachment' ? '附件' : '条款' }} {{ s.id }} · {{ s.title }}：</b>{{ s.text }}
                  </p>
                </div>
              </div>
            </div>
          </section>

          <!-- Business Fact Completion (if required on this clause) -->
          <section v-if="activeBusinessNotes.length && !saved" class="rc-sec">
            <div class="rc-sec-head">
              <span class="rc-sec-num warn">!</span>
              <h3>需经办人补全业务事实</h3>
            </div>
            <div class="rc-card-box rc-fact-box">
              <label v-for="n in activeBusinessNotes" :key="n.id">
                <span>{{ n.text }}</span>
                <textarea
                  rows="3"
                  maxlength="100000"
                  :value="answers[n.clause] ?? base.clauses.find(c => c.id === n.clause)?.text"
                  @input="answers[n.clause] = ($event.target as HTMLTextAreaElement).value"
                />
              </label>
            </div>
          </section>

          <!-- 02: Inline Redline -->
          <section class="rc-sec">
            <div class="rc-sec-head">
              <span class="rc-sec-num">{{ activeRow.notes.length ? '02' : '01' }}</span>
              <h3>修订痕迹对比</h3>
              <div class="rc-redline-legend">
                <span><i class="leg-dot del"></i>删除原文</span>
                <span><i class="leg-dot ins"></i>新增 / 修改</span>
              </div>
            </div>
            <div class="rc-card-box rc-redline-box">
              <template v-if="ready">
                {{ activeRow.diff.prefix }}<del v-if="activeRow.diff.left">{{ activeRow.diff.left }}</del><ins v-if="activeRow.diff.right">{{ activeRow.diff.right }}</ins>{{ activeRow.diff.suffix }}
              </template>
              <span v-else class="rc-wait-text">等待智能体生成本条修订建议…</span>
            </div>
          </section>

          <!-- 03: Clean Final Text + Single Edit Entry -->
          <section class="rc-sec">
            <div class="rc-sec-head">
              <span class="rc-sec-num">{{ activeRow.notes.length ? '03' : '02' }}</span>
              <h3>{{ saved ? '修订后定稿（V' + saved.number + '）' : '修订后定稿' }}</h3>
              <button
                v-if="canEditClauses && editingId !== activeRow.c.id"
                type="button"
                class="rc-edit-pill"
                :disabled="busy"
                @click="startEdit(activeRow.c.id, activeRow.next)"
              >
                编辑本条
              </button>
            </div>
            <div v-if="editingId === activeRow.c.id" class="rc-inline-edit-box">
              <textarea v-model="editingText" rows="5" maxlength="100000" :disabled="busy" aria-label="编辑修订条款正文" />
              <div class="rc-inline-edit-bar">
                <button type="button" class="rc-gold-btn" :disabled="busy || !editingText.trim()" @click="saveInline(activeRow.c.id)">
                  {{ saved ? '保存至 V' + saved.number : '暂存本条修改' }}
                </button>
                <button type="button" class="rc-paper-btn" :disabled="busy" @click="cancelEdit">取消</button>
              </div>
            </div>
            <div v-else class="rc-card-box rc-clean-box">
              {{ ready ? activeRow.next : activeRow.c.text }}
            </div>
          </section>

          <!-- Clean Bottom Clause Stepper -->
          <footer class="rc-ws-foot">
            <button type="button" class="rc-paper-btn" :disabled="activeIdx <= 0" @click="stepClause(-1)">← 上一条</button>
            <span class="rc-foot-pos">{{ activeIdx + 1 }} / {{ visibleRows.length }}</span>
            <button type="button" class="rc-paper-btn" :disabled="activeIdx >= visibleRows.length - 1" @click="stepClause(1)">下一条 →</button>
          </footer>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.rc-shell-wrap {
  background: transparent !important;
  border: 0 !important;
  box-shadow: none !important;
  padding: 0 !important;
  font-family: "Inter", "PingFang SC", "Microsoft YaHei UI", -apple-system, sans-serif;
}

.rc-status-banner {
  margin-bottom: 12px;
  padding: 12px 18px;
  border-radius: 12px;
  background: rgba(245, 166, 35, 0.12);
  border: 1px solid rgba(248, 196, 86, 0.34);
  color: #fde68a;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
}

/* Unified 2-Column Window Aligned 1:1 with Top Nav (1288px) */
.rc-window {
  display: grid;
  grid-template-columns: 252px minmax(0, 1fr);
  min-height: 600px;
  border-radius: 18px;
  overflow: hidden;
  background: #f8f9fb;
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: 0 28px 64px -20px rgba(0, 0, 0, 0.65);
}

/* =========================================================
   LEFT OBSIDIAN SIDEBAR
   ========================================================= */
.rc-sidebar {
  background: linear-gradient(180deg, #1b1c22 0%, #131419 100%);
  color: #e8e6e1;
  display: flex;
  flex-direction: column;
  padding: 16px 12px 12px;
  border-right: 1px solid rgba(255, 255, 255, 0.08);
}

.rc-side-head {
  padding: 2px 6px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  margin-bottom: 10px;
  display: grid;
  gap: 10px;
}

.rc-side-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.rc-side-title-row strong {
  font-size: 14px;
  font-weight: 750;
  color: #ffffff;
}

.rc-side-badge {
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(245, 166, 35, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.34);
  color: #fcd388;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}

/* Segmented Filter inside Sidebar (logically paired with the list) */
.rc-side-filter {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  padding: 2px;
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.32);
  border: 1px solid rgba(255, 255, 255, 0.07);
  gap: 2px;
}

.rc-filter-chip {
  padding: 5px 4px !important;
  border-radius: 6px !important;
  border: 0 !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.56) !important;
  font-size: 11.5px !important;
  font-weight: 600 !important;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.15s, color 0.15s;
}

.rc-filter-chip.on {
  background: rgba(245, 166, 35, 0.20) !important;
  color: #ffe2a4 !important;
}

.rc-side-scroll {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
  overflow-y: auto;
  overflow-x: hidden;
  max-height: calc(100vh - 310px);
}

.rc-side-divider {
  padding: 10px 8px 4px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.05em;
  color: rgba(255, 255, 255, 0.42);
}

.rc-clause-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.rc-side-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px !important;
  border-radius: 9px !important;
  border: 1px solid transparent !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.74) !important;
  font-size: 12.8px !important;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
  transition: background 0.15s, color 0.15s, border-color 0.15s;
}

.rc-side-item svg {
  width: 15px;
  height: 15px;
  opacity: 0.74;
  flex-shrink: 0;
}

.rc-side-overview {
  background: rgba(255, 255, 255, 0.04) !important;
  border-color: rgba(255, 255, 255, 0.08) !important;
}

.rc-side-attach {
  margin-top: 6px;
}

.rc-item-num {
  flex: none;
  font-size: 11px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.38);
  font-variant-numeric: tabular-nums;
  width: 18px;
}

.rc-item-text {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.rc-item-count {
  flex: none;
  font-size: 11px;
  padding: 1px 7px;
  border-radius: 999px;
  background: rgba(245, 166, 35, 0.16);
  color: #fcd388;
  font-weight: 700;
}

.rc-side-item:hover:not(.active) {
  background: rgba(255, 255, 255, 0.06) !important;
  color: #ffffff !important;
}

.rc-side-item.active {
  background: linear-gradient(135deg, rgba(245, 166, 35, 0.18) 0%, rgba(255, 255, 255, 0.05) 100%) !important;
  border-color: rgba(248, 196, 86, 0.44) !important;
  color: #ffe2a4 !important;
  font-weight: 700;
}

.rc-side-item.active .rc-item-num {
  color: #f8c456;
}

.rc-dot {
  flex: none;
  width: 6.5px;
  height: 6.5px;
  border-radius: 50%;
}

.rc-dot.amber {
  background: #f59e0b;
  box-shadow: 0 0 6px rgba(245, 158, 11, 0.72);
}

.rc-dot.emerald {
  background: #34d399;
  box-shadow: 0 0 6px rgba(52, 211, 153, 0.72);
}

.rc-dot.muted {
  background: rgba(255, 255, 255, 0.22);
}

.rc-side-legend {
  margin-top: 8px;
  padding-top: 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  display: flex;
  align-items: center;
  justify-content: space-around;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.52);
}

.rc-side-legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

/* =========================================================
   RIGHT CRISP ALABASTER READING WORKSPACE (Calm & Harmonious)
   ========================================================= */
.rc-workspace {
  background: #f8f9fb !important;
  color: #181a20 !important;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.rc-ws-head {
  padding: 16px 26px;
  background: #ffffff;
  border-bottom: 1px solid #e7eaf0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.rc-ws-title {
  margin: 0 !important;
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 17.5px !important;
  font-weight: 800 !important;
  color: #14171f !important;
  flex-wrap: wrap;
}

.rc-ws-cl-tag {
  padding: 2px 9px;
  border-radius: 6px;
  background: #eef0f5;
  border: 1px solid #dfe3ec;
  color: #3a4150;
  font-size: 12px;
  font-weight: 700;
}

.rc-ws-state-pill {
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 650;
}

.rc-ws-state-pill.amber {
  background: #fef5e7;
  color: #9a5b0c;
  border: 1px solid #f5dfb8;
}

.rc-ws-state-pill.emerald {
  background: #eaf8f0;
  color: #14633e;
  border: 1px solid #bce6cf;
}

.rc-ws-state-pill.neutral {
  background: #f1f3f7;
  color: #667085;
}

.rc-ws-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.rc-paper-btn {
  height: 34px;
  padding: 0 14px !important;
  border-radius: 999px !important;
  background: #ffffff !important;
  border: 1px solid #d7dce5 !important;
  color: #344054 !important;
  font-size: 12.5px !important;
  font-weight: 600 !important;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s;
}

.rc-paper-btn:hover:not(:disabled) {
  background: #f2f4f8 !important;
  border-color: #bfc7d5 !important;
}

.rc-paper-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.rc-gold-btn {
  height: 36px;
  padding: 0 18px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(212, 137, 38, 0.32) !important;
  background: linear-gradient(135deg, #f5b444 0%, #d98212 100%) !important;
  color: #181106 !important;
  font-size: 12.5px !important;
  font-weight: 750 !important;
  cursor: pointer;
  box-shadow: 0 6px 18px -6px rgba(217, 130, 18, 0.46);
  transition: filter 0.15s, transform 0.15s;
}

.rc-gold-btn:hover:not(:disabled) {
  filter: brightness(1.05);
  transform: translateY(-1px);
}

.rc-gold-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.rc-saved-strip {
  margin: 14px 26px 0;
  padding: 10px 14px;
  border-radius: 10px;
  background: #eefaf3;
  border: 1px solid #bce6cf;
  color: #145c38;
  font-size: 13px;
}

/* Streamlined Sections */
.rc-ws-body {
  padding: 20px 26px 22px;
  display: flex;
  flex-direction: column;
  gap: 18px;
  flex: 1;
}

.rc-sec {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.rc-sec-head {
  display: flex;
  align-items: center;
  gap: 9px;
}

.rc-sec-num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  height: 20px;
  padding: 0 6px;
  border-radius: 6px;
  background: #eaeef5;
  color: #344054;
  font-size: 11px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.rc-sec-num.warn {
  background: #feecef;
  color: #c81e3a;
}

.rc-sec-head h3 {
  margin: 0 !important;
  font-size: 13.8px !important;
  font-weight: 750 !important;
  color: #1d222e !important;
}

.rc-redline-legend {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 12px;
  font-size: 11.5px;
  color: #6b7280;
}

.rc-redline-legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.leg-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.leg-dot.del {
  background: #d9465c;
}

.leg-dot.ins {
  background: #1f9d63;
}

.rc-edit-pill {
  margin-left: auto;
  height: 28px;
  padding: 0 12px !important;
  border-radius: 999px !important;
  background: #ffffff !important;
  border: 1px solid #d5dbe4 !important;
  color: #344054 !important;
  font-size: 12px !important;
  font-weight: 650 !important;
  cursor: pointer;
}

.rc-edit-pill:hover {
  background: #f2f4f8 !important;
  border-color: #b4becd !important;
  color: #14171f !important;
}

/* 01 Clean Editorial Legal Feedback Callout */
.rc-points-card {
  padding: 14px 18px;
  border-radius: 12px;
  background: #ffffff;
  border: 1px solid #e5e8ef;
  border-left: 3px solid #d98212;
  display: flex;
  flex-direction: column;
  gap: 10px;
  box-shadow: 0 2px 6px rgba(16, 24, 40, 0.03);
}

.rc-point-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.rc-point-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.rc-point-tag {
  flex: none;
  margin-top: 2px;
  padding: 2px 8px;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}

.rc-point-tag.amber {
  background: #fef4e2;
  color: #9a5808;
}

.rc-point-tag.sage {
  background: #eef1f6;
  color: #475467;
}

.rc-point-text {
  margin: 0;
  font-size: 13.6px;
  line-height: 1.72;
  color: #2f3542 !important;
}

.rc-point-text b {
  color: #14171f;
}

.rc-card-box {
  padding: 16px 18px;
  border-radius: 12px;
  background: #ffffff;
  border: 1px solid #e5e8ef;
  font-size: 14.2px;
  line-height: 1.9;
  color: #1f2430 !important;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  box-shadow: 0 2px 6px rgba(16, 24, 40, 0.025);
}

.rc-redline-box del {
  background: #fdf0f2;
  color: #b42336;
  text-decoration: line-through;
  text-decoration-color: rgba(180, 35, 54, 0.72);
  padding: 1px 3px;
  border-radius: 3px;
  margin-right: 2px;
}

.rc-redline-box ins {
  background: #edf9f2;
  color: #145c38;
  text-decoration: none;
  padding: 1px 4px;
  border-radius: 4px;
  font-weight: 500;
}

.rc-clean-box {
  background: #ffffff;
}

.rc-wait-text {
  color: #7c8594;
}

/* Inline Editor */
.rc-inline-edit-box {
  padding: 14px;
  border-radius: 12px;
  background: #ffffff;
  border: 1.5px solid #d98212;
  display: grid;
  gap: 10px;
}

.rc-inline-edit-box textarea,
.rc-fact-box textarea {
  width: 100%;
  padding: 10px 12px !important;
  border-radius: 8px !important;
  border: 1px solid #d5dbe4 !important;
  background: #fafbfc !important;
  color: #181a20 !important;
  font-size: 14px !important;
  line-height: 1.8;
  font-family: inherit;
}

.rc-inline-edit-bar {
  display: flex;
  align-items: center;
  gap: 8px;
}

.rc-fact-box label {
  display: grid;
  gap: 6px;
  font-size: 13.5px;
  color: #344054;
}

/* =========================================================
   AI Revision Summary & Action Checklist (Calm High-Craft UI)
   ========================================================= */
.rc-ai-spark-tag {
  padding: 2px 9px;
  border-radius: 6px;
  background: linear-gradient(135deg, #fef5e2 0%, #f9e8c3 100%);
  border: 1px solid #edd29d;
  color: #8f5609;
  font-size: 11.5px;
  font-weight: 750;
}

.rc-ph-badge {
  margin-left: auto;
  padding: 2px 10px;
  border-radius: 999px;
  background: #fef5e7;
  border: 1px solid #f4dbb2;
  color: #9a5808;
  font-size: 11.5px;
  font-weight: 650;
}

.rc-ph-badge.ok {
  background: #eaf8f0;
  border-color: #bce6cf;
  color: #14633e;
}

.rc-ai-brief-card {
  border-radius: 14px;
  background: #ffffff;
  border: 1px solid #e4e7ef;
  border-top: 2.5px solid #e09a2b;
  box-shadow: 0 4px 14px -6px rgba(16, 24, 40, 0.05);
  overflow: hidden;
}

.rc-ai-brief-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 14px;
  padding: 13px 18px;
}

.rc-ai-brief-row + .rc-ai-brief-row {
  border-top: 1px solid #edf0f5;
}

.rc-ai-brief-main {
  min-width: 0;
}

.rc-ai-brief-main strong {
  display: block;
  font-size: 13.5px;
  font-weight: 750;
  color: #14171f !important;
  margin-bottom: 2px;
}

.rc-ai-brief-main p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.55;
  color: #647082 !important;
}

.rc-ai-brief-links {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  flex-wrap: wrap;
  max-width: 240px;
}

.rc-clause-chip {
  padding: 3px 9px !important;
  border-radius: 999px !important;
  background: #f3f5f9 !important;
  border: 1px solid #dce1eb !important;
  color: #344054 !important;
  font-size: 11.5px !important;
  font-weight: 650 !important;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.14s, border-color 0.14s, color 0.14s;
}

.rc-clause-chip:hover {
  background: #fef5e2 !important;
  border-color: #e2b25c !important;
  color: #8f5609 !important;
}

.rc-note-filters {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px;
  border-radius: 999px;
  background: #eef0f5;
}

.rc-note-filters button {
  padding: 3px 10px !important;
  border-radius: 999px !important;
  border: 0 !important;
  background: transparent !important;
  color: #5c6676 !important;
  font-size: 11.5px !important;
  font-weight: 600 !important;
  cursor: pointer;
}

.rc-note-filters button.on {
  background: #ffffff !important;
  color: #14171f !important;
  box-shadow: 0 1px 3px rgba(16, 24, 40, 0.08);
}

.rc-ov-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.rc-ov-cat {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 5px;
}

.rc-ov-cat.amber {
  background: #fef4e2;
  color: #9a5808;
}

.rc-ov-cat.slate {
  background: #eef1f6;
  color: #475467;
}

.rc-ov-cat.emerald {
  background: #eaf8f0;
  color: #14633e;
}

/* Overview List */
.rc-overview-list {
  display: grid;
  gap: 10px;
}

.rc-overview-row {
  padding: 14px 16px;
  border-radius: 12px;
  background: #ffffff;
  border: 1px solid #e5e8ef;
}

.rc-ov-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.rc-ov-idx {
  font-size: 11px;
  font-weight: 800;
  color: #344054;
  background: #eaeef5;
  padding: 2px 7px;
  border-radius: 5px;
}

.rc-ov-jump {
  border: 0 !important;
  background: transparent !important;
  color: #b46509 !important;
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
  padding: 0 !important;
}

.rc-ov-jump:hover {
  text-decoration: underline;
}

.rc-ov-text {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.72;
  color: #2f3542 !important;
}

/* Footer Stepper */
.rc-ws-foot {
  margin-top: auto;
  padding-top: 14px;
  border-top: 1px solid #e7eaf0;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}

.rc-foot-pos {
  font-size: 12.5px;
  font-weight: 600;
  color: #667085;
  min-width: 48px;
  text-align: center;
  font-variant-numeric: tabular-nums;
}

@media (max-width: 900px) {
  .rc-window {
    grid-template-columns: 1fr;
  }
  .rc-side-scroll {
    max-height: 240px;
  }
}
</style>
