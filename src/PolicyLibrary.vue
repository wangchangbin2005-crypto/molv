<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import ApprovalOrbitBackdrop from './ApprovalOrbitBackdrop.vue'

async function api(url: string, init?: RequestInit) {
  const res = await fetch(url, {
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.detail || `请求失败 (${res.status})`)
  return data
}

type Policy = {
  id: number
  title: string
  version: string
  section: string
  body: string
  applicability?: string
}

type Volume = {
  index: number
  num: string
  title: string
  shortTitle: string
  scopeLine: string
  items: Policy[]
}

const props = defineProps<{
  readonly?: boolean
  seed?: { title: string; section: string; body: string; applicability?: string } | null
}>()
const emit = defineEmits<{ clearSeed: [] }>()

const items = ref<Policy[]>([])
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const search = ref('')

// Active modal volume & highlighted clause
const activeTitle = ref<string | null>(null)
const focusedClauseId = ref<number | null>(null)
const retiringId = ref<number | null>(null)
const hoveredTitle = ref<string | null>(null)
const sheenAngles = ref<Record<string, number>>({})
const readerRef = ref<HTMLElement | null>(null)

// Add-clause modal
const showAddModal = ref(false)
const form = reactive({ title: '', version: 'V1', section: '', body: '', applicability: '' })

function cleanTitle(t: string) {
  return t.replace(/（示例）|\(示例\)/g, '').trim()
}

function parseChineseNum(raw: string): number {
  const digits: Record<string, number> = {
    '零': 0, '〇': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4,
    '五': 5, '六': 6, '七': 7, '八': 8, '九': 9,
  }
  if (/^\d+$/.test(raw)) return Number(raw)
  let total = 0
  let current = 0
  for (const ch of raw) {
    if (ch in digits) {
      current = digits[ch]
    } else if (ch === '十') {
      total += (current || 1) * 10
      current = 0
    } else if (ch === '百') {
      total += (current || 1) * 100
      current = 0
    }
  }
  return total + current
}

function clauseOrderKey(p: Policy): number {
  const m = p.section.match(/第([零〇一二两三四五六七八九十百\d]+)条/)
  if (m) return parseChineseNum(m[1])
  const d = p.section.match(/^\s*(\d+)/)
  if (d) return Number(d[1])
  return 9999 + p.id
}

function deriveScopeLine(title: string, list: Policy[]): string {
  const app = list.find(c => c.applicability?.trim())?.applicability?.trim()
  if (app) {
    const parts = app
      .replace(/^适用于/, '')
      .split(/[、，,；;。]/)
      .map(s => s.trim())
      .filter(Boolean)
    if (parts.length >= 2) {
      const joined = `${parts[0]} · ${parts[1]}`
      return joined.length > 14 ? parts[0].slice(0, 12) : joined
    }
    if (parts.length === 1) return parts[0].length > 14 ? parts[0].slice(0, 14) : parts[0]
  }
  const t = cleanTitle(title)
  if (t.includes('通用')) return '通用合同规范'
  if (t.includes('采购') || t.includes('结算')) return '供应链采购 · 付款结算'
  if (t.includes('交付') || t.includes('技术服务')) return '研发外包 · 验收标准'
  if (t.includes('软件许可')) return '商业授权 · 许可合规'
  if (t.includes('数据') && t.includes('成果')) return '数据资产 · 权属交付'
  if (t.includes('知识产权') || t.includes('开源')) return '技术研发 · 开源合规'
  if (t.includes('个人信息') || t.includes('跨境')) return '隐私保护 · 跨境合规'
  if (t.includes('劳动') || t.includes('用工')) return '人力聘用 · 劳务规范'
  if (t.includes('贿赂') || t.includes('廉洁')) return '商业伦理 · 廉洁风控'
  if (t.includes('渠道') || t.includes('品牌')) return '代理分销 · 品牌授权'
  if (t.includes('违约') || t.includes('争议')) return '违约救济 · 管辖争议'
  if (t.includes('印章') || t.includes('签署')) return '用印管理 · 授权签署'
  return '企业合规审查基准'
}

const volumes = computed<Volume[]>(() => {
  const map = new Map<string, Policy[]>()
  for (const p of items.value) {
    if (!map.has(p.title)) map.set(p.title, [])
    map.get(p.title)!.push(p)
  }
  const entries = Array.from(map.entries())
    .map(([title, list]) => {
      const sortedList = [...list].sort((a, b) => {
        const diff = clauseOrderKey(a) - clauseOrderKey(b)
        return diff !== 0 ? diff : a.id - b.id
      })
      const minId = Math.min(...sortedList.map(c => c.id))
      return { title, list: sortedList, minId }
    })
    .sort((a, b) => a.minId - b.minId)

  return entries.map(({ title, list }, idx) => ({
    index: idx,
    num: String(idx + 1).padStart(2, '0'),
    title,
    shortTitle: cleanTitle(title),
    scopeLine: deriveScopeLine(title, list),
    items: list,
  }))
})

const activeVolume = computed<Volume | null>(() =>
  activeTitle.value ? volumes.value.find(v => v.title === activeTitle.value) || null : null
)

const searchMatches = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return []
  return items.value.filter(
    item =>
      item.title.toLowerCase().includes(q) ||
      item.section.toLowerCase().includes(q) ||
      item.body.toLowerCase().includes(q) ||
      (item.applicability || '').toLowerCase().includes(q)
  )
})

function openVolume(title: string, clauseId?: number) {
  activeTitle.value = title
  focusedClauseId.value = clauseId ?? null
  retiringId.value = null
  if (clauseId != null) {
    void nextTick(() => {
      const el = readerRef.value?.querySelector(`[data-policy-id="${clauseId}"]`) as HTMLElement | null
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    })
  }
}

function closeVolume() {
  activeTitle.value = null
  focusedClauseId.value = null
  retiringId.value = null
}

function stepVolume(delta: number) {
  if (!activeVolume.value || volumes.value.length <= 1) return
  const nextIdx = (activeVolume.value.index + delta + volumes.value.length) % volumes.value.length
  activeTitle.value = volumes.value[nextIdx].title
  focusedClauseId.value = null
  retiringId.value = null
}

function onPlaqueMove(title: string, e: PointerEvent) {
  const el = e.currentTarget as HTMLElement
  const r = el.getBoundingClientRect()
  const dx = e.clientX - (r.left + r.width / 2)
  const dy = e.clientY - (r.top + r.height / 2)
  const deg = (Math.atan2(dy, dx) * 180) / Math.PI
  sheenAngles.value[title] = Number((deg * 0.25 + 24).toFixed(1))
}

function openAddModal(presetTitle = '') {
  error.value = ''
  if (presetTitle) form.title = presetTitle
  else if (!form.title && activeVolume.value) form.title = activeVolume.value.title
  showAddModal.value = true
}

function closeAddModal() {
  showAddModal.value = false
  error.value = ''
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    items.value = await api('/api/company-policies')
    if (activeTitle.value && !volumes.value.some(v => v.title === activeTitle.value)) {
      activeTitle.value = null
    }
  } catch (e: any) {
    error.value = e.message || String(e)
  } finally {
    loading.value = false
  }
}

async function save() {
  saving.value = true
  error.value = ''
  try {
    await api('/api/company-policies', { method: 'POST', body: JSON.stringify(form) })
    const savedTitle = form.title.trim()
    form.section = ''
    form.body = ''
    form.applicability = ''
    showAddModal.value = false
    emit('clearSeed')
    await load()
    if (savedTitle) {
      const vol = volumes.value.find(v => v.title === savedTitle)
      if (vol) openVolume(savedTitle, vol.items[vol.items.length - 1]?.id)
    }
  } catch (e: any) {
    error.value = e.message || String(e)
  } finally {
    saving.value = false
  }
}

async function retire(item: Policy) {
  error.value = ''
  try {
    await api(`/api/company-policies/${item.id}/retire`, { method: 'POST' })
    retiringId.value = null
    await load()
  } catch (e: any) {
    error.value = e.message || String(e)
  }
}

function onKeyDown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    if (showAddModal.value) closeAddModal()
    else if (activeTitle.value) closeVolume()
    else if (search.value) search.value = ''
  }
}

watch(
  () => props.seed,
  seed => {
    if (!seed) return
    form.title = seed.title
    form.section = seed.section
    form.body = seed.body
    form.applicability = seed.applicability || ''
    showAddModal.value = true
  },
  { immediate: true }
)

onMounted(() => {
  load()
  window.addEventListener('keydown', onKeyDown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeyDown)
})
</script>

<template>
  <div class="ti-page">
    <ApprovalOrbitBackdrop tone="gold" />

    <!-- Clean Single-Row Sub-Header (1:1 Hardware Aesthetic) -->
    <header class="ti-header">
      <div class="ti-header-left">
        <h1>公司法律条款库</h1>
        <span class="ti-count-text">{{ volumes.length }} 份制度 · {{ items.length }} 条生效条款</span>
      </div>

      <div class="ti-header-right">
        <label class="ti-search-box">
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
            <circle cx="7" cy="7" r="4.8" />
            <path d="m10.8 10.8 3 3" stroke-linecap="round" />
          </svg>
          <input
            v-model="search"
            type="search"
            aria-label="搜索公司制度条款"
            placeholder="搜索制度名称、条号或关键词"
          />
          <button v-if="search" type="button" class="ti-search-clear" aria-label="清空搜索" @click="search = ''">×</button>
        </label>

        <button v-if="!readonly" type="button" class="ti-add-btn" @click="openAddModal()">
          ＋ 新增制度条款
        </button>
      </div>
    </header>

    <div v-if="error && !showAddModal" class="ti-alert" role="alert">{{ error }}</div>

    <!-- Instant Search Results -->
    <section v-if="search.trim()" class="ti-search-panel">
      <div class="ti-search-head">
        <span>检索「{{ search.trim() }}」共命中 <b>{{ searchMatches.length }}</b> 条条款</span>
        <button type="button" class="ti-ghost-btn" @click="search = ''">返回条款库</button>
      </div>
      <div v-if="!searchMatches.length" class="ti-empty">未找到匹配的公司制度条款。</div>
      <div v-else v-row-spot class="ti-search-list">
        <article
          v-for="item in searchMatches"
          :key="item.id"
          class="ti-search-row fx-spot-row"
          @click="openVolume(item.title, item.id); search = ''"
        >
          <div class="ti-sr-top">
            <span class="ti-sr-vol">{{ cleanTitle(item.title) }}</span>
            <span class="ti-sr-sec">{{ item.section }}</span>
            <span class="ti-sr-ver">{{ item.version }}</span>
          </div>
          <p class="ti-sr-body">{{ item.body }}</p>
        </article>
      </div>
    </section>

    <template v-else>
      <div v-if="loading && !volumes.length" class="ti-empty-box">正在载入公司法律条款库…</div>

      <div v-else-if="!volumes.length" class="ti-empty-box">
        <strong>暂无生效的公司制度条款</strong>
        <p>录入企业合同审查红线后，AI 起草与法务审查将自动按制度逐条校验。</p>
        <button v-if="!readonly" type="button" class="ti-add-btn" @click="openAddModal()">＋ 新增首条制度</button>
      </div>

      <!-- 3-Column Black-Titanium Conic-Sunburst Brushed Metal Plaques -->
      <section v-else class="ti-grid" aria-label="公司制度铭牌列表">
        <article
          v-for="vol in volumes"
          :key="vol.title"
          class="ti-plaque-bezel"
          :class="{ hovered: hoveredTitle === vol.title || activeTitle === vol.title }"
          :style="{ '--ti-ang': (sheenAngles[vol.title] ?? 24) + 'deg' }"
          tabindex="0"
          @mouseenter="hoveredTitle = vol.title"
          @mouseleave="hoveredTitle = null"
          @pointermove="onPlaqueMove(vol.title, $event)"
          @click="openVolume(vol.title)"
          @keydown.enter.prevent="openVolume(vol.title)"
        >
          <div class="ti-plaque-face">
            <div class="ti-plaque-top">
              <span class="ti-num-plate">{{ vol.num }}</span>
              <span class="ti-clause-count">{{ vol.items.length }} 条</span>
            </div>

            <h2 class="ti-plaque-title">{{ vol.shortTitle }}</h2>

            <div class="ti-plaque-scope">
              <i aria-hidden="true"></i>
              <span>{{ vol.scopeLine }}</span>
              <i aria-hidden="true"></i>
            </div>
          </div>
        </article>
      </section>
    </template>

    <!-- Formal Warm-Ivory Legal Codex Reader Modal -->
    <Teleport to="body">
      <div v-if="activeVolume" class="ti-modal-backdrop" @click.self="closeVolume">
        <div class="ti-codex-modal">
          <header class="ti-codex-head">
            <div class="ti-codex-head-left">
              <span class="ti-num-plate sm">{{ activeVolume.num }}</span>
              <div>
                <h3>{{ activeVolume.shortTitle }}</h3>
                <p>共 {{ activeVolume.items.length }} 条现行生效条款 · {{ activeVolume.scopeLine }}</p>
              </div>
            </div>
            <div class="ti-codex-head-right">
              <button v-if="volumes.length > 1" type="button" class="ti-ghost-btn" @click="stepVolume(-1)">上一份</button>
              <button v-if="volumes.length > 1" type="button" class="ti-ghost-btn" @click="stepVolume(1)">下一份</button>
              <button v-if="!readonly" type="button" class="ti-add-btn sm" @click="openAddModal(activeVolume.title)">
                ＋ 添加条款
              </button>
              <button type="button" class="ti-modal-close" aria-label="关闭" @click="closeVolume">×</button>
            </div>
          </header>

          <div ref="readerRef" class="ti-codex-scroll">
            <article class="ti-a4-paper">
              <header class="ti-a4-head">
                <div class="ti-a4-meta">
                  <span>企业内部法律合规基准</span>
                  <span class="pl-doc-code">编号 {{ activeVolume.num }} · 共 {{ activeVolume.items.length }} 条</span>
                </div>
                <h4>{{ activeVolume.shortTitle }}</h4>
              </header>

              <div class="ti-a4-list">
                <section
                  v-for="clause in activeVolume.items"
                  :key="clause.id"
                  :data-policy-id="clause.id"
                  class="ti-a4-clause"
                  :class="{ focused: focusedClauseId === clause.id }"
                  @click="focusedClauseId = clause.id"
                >
                  <div class="ti-a4-clause-head">
                    <div class="ti-a4-clause-left">
                      <div class="ti-a4-clause-title">
                        <strong>{{ clause.section }}</strong>
                        <span class="ti-a4-ver">{{ clause.version }}</span>
                      </div>
                      <p v-if="clause.applicability" class="ti-a4-scope">
                        {{ clause.applicability.startsWith('适用') ? clause.applicability : '适用：' + clause.applicability }}
                      </p>
                    </div>

                    <div v-if="!readonly" class="ti-a4-actions">
                      <template v-if="retiringId === clause.id">
                        <span class="ti-retire-ask">确认停用？</span>
                        <button type="button" class="ti-retire-confirm" @click.stop="retire(clause)">确认</button>
                        <button type="button" class="ti-retire-cancel" @click.stop="retiringId = null">取消</button>
                      </template>
                      <button v-else type="button" class="ti-retire-btn" title="停用并移出当前生效制度" @click.stop="retiringId = clause.id">停用此条</button>
                    </div>
                  </div>
                  <p class="ti-a4-body">{{ clause.body }}</p>
                </section>
              </div>
            </article>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Add Policy Clause Modal -->
    <Teleport to="body">
      <div v-if="showAddModal" class="ti-modal-backdrop" @click.self="closeAddModal">
        <form class="ti-add-modal" @submit.prevent="save">
          <header class="ti-modal-head">
            <div>
              <h3>新增公司制度条款</h3>
              <p>录入后立即生效，AI 起草与法务审查将自动按此条款校验合同。</p>
            </div>
            <button type="button" class="ti-modal-close" aria-label="关闭" @click="closeAddModal">×</button>
          </header>

          <div v-if="error" class="ti-alert in-modal" role="alert">{{ error }}</div>

          <div class="ti-form-grid">
            <label class="ti-field span-2">
              <span>所属制度名称</span>
              <input
                v-model.trim="form.title"
                list="policy-title-list"
                required
                maxlength="120"
                placeholder="例如：知识产权与开源合规指引"
              />
              <datalist id="policy-title-list">
                <option v-for="v in volumes" :key="v.title" :value="v.title" />
              </datalist>
            </label>

            <label class="ti-field">
              <span>条号 / 章节</span>
              <input v-model.trim="form.section" required maxlength="80" placeholder="例如：第六条" />
            </label>

            <label class="ti-field">
              <span>版本号</span>
              <input v-model.trim="form.version" required maxlength="30" placeholder="例如：V1" />
            </label>

            <label class="ti-field span-2">
              <span>适用范围（选填）</span>
              <input v-model.trim="form.applicability" maxlength="160" placeholder="例如：技术开发、委托研发及外包类合同" />
            </label>

            <label class="ti-field span-2">
              <span>条款正文与风控红线</span>
              <textarea
                v-model.trim="form.body"
                rows="5"
                required
                maxlength="4000"
                placeholder="请填写明确、可核验的公司制度要求或审核底线…"
              ></textarea>
            </label>
          </div>

          <footer class="ti-modal-foot">
            <button type="button" class="ti-ghost-btn" :disabled="saving" @click="closeAddModal">取消</button>
            <button type="submit" class="ti-add-btn" :disabled="saving">
              {{ saving ? '正在保存…' : '保存并立即生效' }}
            </button>
          </footer>
        </form>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.ti-page {
  position: relative;
  z-index: 1;
  max-width: 1288px;
  margin: 0 auto;
  display: grid;
  gap: 22px;
  color: #f3f4f7;
}

/* Single-Row Header */
.ti-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 6px 2px;
}

.ti-header-left {
  display: flex;
  align-items: baseline;
  gap: 14px;
  flex-wrap: wrap;
}

.ti-header-left h1 {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  color: #ffffff;
  letter-spacing: 0.02em;
}

.ti-count-text {
  font-size: 13.5px;
  color: #bca989;
  font-variant-numeric: tabular-nums;
}

.ti-header-right {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.ti-search-box {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 40px;
  padding: 0 14px;
  border-radius: 10px;
  background: rgba(14, 15, 20, 0.88);
  border: 1px solid rgba(226, 198, 148, 0.22);
  color: rgba(255, 255, 255, 0.45);
  transition: border-color 0.16s ease;
}

.ti-search-box:focus-within {
  border-color: rgba(232, 204, 152, 0.56);
  color: #e6cfa4;
}

.ti-search-box input {
  width: 240px;
  border: 0 !important;
  padding: 0 !important;
  background: transparent !important;
  color: #f4f5f8 !important;
  font-size: 13px;
  outline: none !important;
  box-shadow: none !important;
}

.ti-search-box input::placeholder {
  color: rgba(255, 255, 255, 0.36) !important;
}

.ti-search-clear {
  border: 0;
  background: transparent;
  color: rgba(255, 255, 255, 0.52);
  font-size: 15px;
  padding: 0 2px;
  cursor: pointer;
}

/* Brushed Champagne-Titanium Primary CTA */
.ti-add-btn {
  height: 40px;
  padding: 0 18px;
  border-radius: 10px;
  border: 1px solid rgba(244, 224, 184, 0.52);
  background: linear-gradient(135deg, #dcc8a4 0%, #a89068 48%, #e4d2b0 100%);
  color: #110f0a;
  font-size: 13.5px;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
  box-shadow:
    inset 0 1px 0 rgba(255, 250, 238, 0.68),
    0 10px 24px -14px rgba(214, 184, 130, 0.45);
  transition: filter 0.16s ease;
}

.ti-add-btn.sm {
  height: 34px;
  padding: 0 13px;
  font-size: 12.5px;
}

.ti-add-btn:hover:not(:disabled) {
  filter: brightness(1.07);
}

.ti-ghost-btn {
  height: 34px;
  padding: 0 12px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.04);
  color: rgba(255, 255, 255, 0.80);
  font-size: 12.5px;
  cursor: pointer;
}

.ti-ghost-btn:hover {
  background: rgba(255, 255, 255, 0.09);
  color: #ffffff;
}

/* ==========================================================================
   4-Column Luxury Black-Titanium Sunburst Plaques (4×3 = All 12 in One View)
   ========================================================================== */
.ti-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}

/* CNC-Chamfered Champagne-Titanium Outer Bezel */
.ti-plaque-bezel {
  --ti-ang: 24deg;
  position: relative;
  border-radius: 16px;
  padding: 2.5px;
  cursor: pointer;
  outline: none;
  background: linear-gradient(
    135deg,
    rgba(222, 198, 156, 0.56) 0%,
    rgba(116, 102, 78, 0.30) 32%,
    rgba(232, 210, 168, 0.44) 64%,
    rgba(92, 80, 60, 0.34) 100%
  );
  box-shadow:
    0 20px 44px -26px rgba(0, 0, 0, 0.92),
    inset 0 1px 0 rgba(255, 246, 226, 0.35);
  transition: background 220ms ease, box-shadow 220ms ease;
}

/* Hovered / Active Satin Champagne-Gold Highlight (Matches Card 06) */
.ti-plaque-bezel.hovered,
.ti-plaque-bezel:focus-visible {
  background: linear-gradient(
    135deg,
    #f2e2c4 0%,
    #b59c72 28%,
    #f6e9ce 54%,
    #9f865d 80%,
    #e8d5b0 100%
  );
  box-shadow:
    0 24px 52px -24px rgba(0, 0, 0, 0.95),
    0 0 28px -12px rgba(232, 204, 152, 0.32);
}

/* Recessed Conic-Sunburst Brushed Black-Titanium Face */
.ti-plaque-face {
  position: relative;
  height: 162px;
  border-radius: 13.5px;
  padding: 15px 16px 14px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background:
    conic-gradient(
      from var(--ti-ang) at 50% 48%,
      #090a0d 0deg,
      #1b1d22 36deg,
      #08090c 82deg,
      #18191e 146deg,
      #07080b 208deg,
      #1f1d1a 262deg,
      #090a0d 320deg,
      #090a0d 360deg
    );
  box-shadow:
    inset 0 0 0 1px rgba(230, 206, 162, 0.14),
    inset 0 0 0 4px rgba(6, 7, 10, 0.65),
    inset 0 0 0 5px rgba(230, 206, 162, 0.08);
  transition: background 220ms ease, box-shadow 220ms ease;
}

.ti-plaque-bezel.hovered .ti-plaque-face {
  background:
    conic-gradient(
      from var(--ti-ang) at 50% 48%,
      #111114 0deg,
      #342e25 36deg,
      #0d0e11 86deg,
      #2a251f 150deg,
      #0c0d10 212deg,
      #3d3528 266deg,
      #111114 322deg,
      #111114 360deg
    );
  box-shadow:
    inset 0 0 0 1px rgba(242, 220, 178, 0.34),
    inset 0 0 0 4px rgba(10, 10, 12, 0.55),
    inset 0 0 0 5px rgba(242, 220, 178, 0.16);
}

.ti-plaque-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

/* Engraved Brushed Champagne-Titanium Square Number Plate */
.ti-num-plate {
  width: 34px;
  height: 32px;
  border-radius: 7px;
  display: grid;
  place-items: center;
  flex: none;
  font-size: 14.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: #100e0a;
  background: linear-gradient(135deg, #dfd0b4 0%, #8f7d60 44%, #ece0c8 68%, #7a6a50 100%);
  box-shadow:
    inset 0 1px 0 rgba(255, 250, 238, 0.72),
    inset 0 -1px 1px rgba(32, 26, 16, 0.48),
    0 4px 10px -4px rgba(0, 0, 0, 0.75);
}

.ti-num-plate.sm {
  width: 34px;
  height: 34px;
  font-size: 14px;
}

.ti-clause-count {
  font-size: 12px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  color: #c7b493;
  padding-top: 2px;
}

.ti-plaque-title {
  margin: 0;
  text-align: center;
  font-size: 17px;
  font-weight: 650;
  color: #f8f7f4;
  letter-spacing: 0.02em;
  line-height: 1.38;
}

.ti-plaque-scope {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  font-size: 12px;
  color: rgba(214, 198, 170, 0.62);
}

.ti-plaque-scope i {
  flex: 1;
  max-width: 68px;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(214, 194, 156, 0.28), transparent);
}

.ti-plaque-scope span {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Search & Empty */
.ti-alert {
  padding: 11px 15px;
  border-radius: 10px;
  background: rgba(248, 113, 113, 0.12);
  border: 1px solid rgba(248, 113, 113, 0.28);
  color: #fecaca;
  font-size: 13px;
}

.ti-alert.in-modal {
  margin: 0 22px;
}

.ti-search-panel {
  border-radius: 14px;
  background: #111216;
  border: 1px solid rgba(226, 198, 148, 0.18);
  overflow: hidden;
}

.ti-search-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  font-size: 13px;
  color: rgba(255, 255, 255, 0.68);
}

.ti-search-head b {
  color: #ebd5ab;
}

.ti-search-row {
  padding: 14px 18px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  cursor: pointer;
}

.ti-search-row:first-child {
  border-top: 0;
}

.ti-sr-top {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 6px;
}

.ti-sr-vol {
  font-size: 13.5px;
  font-weight: 650;
  color: #ffffff;
}

.ti-sr-sec {
  padding: 2px 7px;
  border-radius: 5px;
  background: rgba(226, 198, 148, 0.12);
  color: #ebd5ab;
  font-size: 11.5px;
}

.ti-sr-ver {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.42);
}

.ti-sr-body {
  margin: 0;
  font-size: 13px;
  line-height: 1.65;
  color: rgba(255, 255, 255, 0.64);
}

.ti-empty,
.ti-empty-box {
  padding: 44px 20px;
  text-align: center;
  border-radius: 14px;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.56);
}

.ti-empty-box strong {
  display: block;
  color: #ffffff;
  font-size: 15px;
  margin-bottom: 6px;
}

.ti-empty-box p {
  margin: 0 0 16px;
  font-size: 13px;
}

/* ==========================================================================
   Formal Warm-Ivory Codex Reader Modal & Add Modal
   ========================================================================== */
.ti-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 60;
  background: rgba(4, 5, 8, 0.80);
  backdrop-filter: blur(10px);
  display: grid;
  place-items: center;
  padding: 20px;
}

.ti-codex-modal {
  width: min(980px, 100%);
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  border-radius: 18px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(226, 198, 148, 0.30);
  box-shadow: 0 36px 84px -24px rgba(0, 0, 0, 0.94);
}

.ti-codex-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  padding: 15px 22px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  background: #0d0e12;
}

.ti-codex-head-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.ti-codex-head-left h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 650;
  color: #ffffff;
}

.ti-codex-head-left p {
  margin: 2px 0 0;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.50);
}

.ti-codex-head-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.ti-codex-scroll {
  overflow-y: auto;
  padding: 24px clamp(16px, 3vw, 32px) 32px;
  background: #0a0b0f;
}

.ti-a4-paper {
  max-width: 840px;
  width: 100%;
  margin: 0 auto;
  padding: clamp(24px, 3.6vw, 44px) clamp(20px, 4.2vw, 52px);
  border-radius: 12px;
  background: #fdfbf7;
  color: #1c2320;
  border: 1px solid #e5dec9;
  border-top: 3px solid #c59b52;
  box-shadow: 0 24px 56px -22px rgba(0, 0, 0, 0.72);
}

.ti-a4-head {
  padding-bottom: 18px;
  margin-bottom: 18px;
  border-bottom: 1px solid #e3d9c3;
}

.ti-a4-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 12px;
  color: #7c7363;
  margin-bottom: 12px;
}

.ti-a4-meta code {
  font-family: "JetBrains Mono", "Cascadia Mono", ui-monospace, Consolas, monospace;
  letter-spacing: 0.03em;
  color: #6e6658;
}

.ti-a4-head h4 {
  margin: 0;
  text-align: center;
  font-family: "Inter", "SF Pro Display", "HarmonyOS Sans SC", "MiSans", "PingFang SC", "Microsoft YaHei UI", system-ui, sans-serif;
  font-size: 22px;
  font-weight: 700;
  line-height: 1.4;
  letter-spacing: 0.03em;
  color: #12161c;
}

.ti-a4-list {
  display: grid;
  gap: 6px;
}

.ti-a4-clause {
  padding: 14px 16px;
  border-radius: 10px;
  border: 1px solid transparent;
  border-bottom-color: #ece4d2;
  transition: background-color 0.16s ease, border-color 0.16s ease;
}

.ti-a4-clause:last-child {
  border-bottom-color: transparent;
}

.ti-a4-clause.focused {
  background: #fbf3df;
  border-color: #dfc48b;
}

.ti-a4-clause-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: nowrap;
  margin-bottom: 10px;
}

.ti-a4-clause-left {
  min-width: 0;
  display: grid;
  gap: 4px;
}

.ti-a4-clause-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.ti-a4-clause-title strong {
  font-family: "Inter", "SF Pro Text", "HarmonyOS Sans SC", "MiSans", "PingFang SC", "Microsoft YaHei UI", system-ui, sans-serif;
  font-size: 15px;
  font-weight: 650;
  line-height: 1.4;
  letter-spacing: 0.01em;
  color: #141920;
}

.ti-a4-ver {
  padding: 2px 7px;
  border-radius: 5px;
  background: #f1e9d7;
  color: #705526;
  font-size: 11px;
  font-weight: 700;
  font-family: "JetBrains Mono", "Cascadia Mono", ui-monospace, Consolas, monospace;
}

.ti-a4-scope {
  margin: 0;
  font-size: 12px;
  line-height: 1.5;
  color: #7b7263;
}

.ti-a4-body {
  margin: 0;
  font-family: "Inter", "SF Pro Text", "HarmonyOS Sans SC", "MiSans", "PingFang SC", "Microsoft YaHei UI", system-ui, sans-serif;
  font-size: 14.5px;
  font-weight: 400;
  line-height: 1.78;
  letter-spacing: 0.01em;
  color: #2c343e;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.ti-a4-actions {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
}

.ti-retire-btn {
  padding: 4px 11px;
  border-radius: 7px;
  border: 1px solid #d5c8b2;
  background: #f7f2e7;
  color: #4f4638;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: color 0.16s ease, border-color 0.16s ease, background-color 0.16s ease;
}

.ti-retire-btn:hover {
  border-color: #ce786c;
  color: #9b2c20;
  background: #fceceb;
}

.ti-retire-ask {
  font-size: 12px;
  color: #9e3127;
}

.ti-retire-confirm {
  padding: 3px 9px;
  border-radius: 6px;
  border: 1px solid #c86458;
  background: #b63b2e;
  color: #ffffff;
  font-size: 12px;
  cursor: pointer;
}

.ti-retire-cancel {
  padding: 3px 8px;
  border-radius: 6px;
  border: 1px solid #d8cfc0;
  background: #ffffff;
  color: #5b5346;
  font-size: 12px;
  cursor: pointer;
}

/* Add Modal */
.ti-add-modal {
  width: min(620px, 100%);
  max-height: 90vh;
  overflow: auto;
  border-radius: 16px;
  background: #111216;
  border: 1px solid rgba(226, 198, 148, 0.28);
  box-shadow: 0 32px 72px -24px rgba(0, 0, 0, 0.92);
  color: #f3f4f7;
}

.ti-modal-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 18px 22px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.ti-modal-head h3 {
  margin: 0;
  font-size: 16px;
  color: #ffffff;
}

.ti-modal-head p {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.52);
}

.ti-modal-close {
  border: 0;
  background: transparent;
  color: rgba(255, 255, 255, 0.56);
  font-size: 22px;
  line-height: 1;
  padding: 0 4px;
  cursor: pointer;
}

.ti-modal-close:hover {
  color: #ffffff;
}

.ti-form-grid {
  padding: 18px 22px;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.ti-field {
  display: grid;
  gap: 6px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.72);
}

.ti-field.span-2 {
  grid-column: 1 / -1;
}

.ti-field input,
.ti-field textarea {
  width: 100%;
  padding: 9px 12px;
  border-radius: 9px;
  background: #0a0b0f;
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: #f4f5f8;
  font-size: 13.5px;
}

.ti-field input:focus,
.ti-field textarea:focus {
  outline: none;
  border-color: rgba(230, 202, 148, 0.52);
}

.ti-modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 14px 22px 18px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

@media (max-width: 1120px) {
  .ti-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 820px) {
  .ti-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .ti-grid {
    grid-template-columns: 1fr;
  }
  .ti-form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
