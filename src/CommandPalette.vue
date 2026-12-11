<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { Contract, Role } from './types'

type NavItem = { id: string; label: string; hint?: string }
type PaletteItem =
  | { key: string; group: '导航'; label: string; meta: string; kind: 'nav'; id: string }
  | { key: string; group: '合同直达'; label: string; meta: string; badge: string; kind: 'contract'; contract: Contract }

const props = defineProps<{
  open: boolean
  role: Role
  roles: Record<Role, string>
  contracts: Contract[]
  scopeHint?: string
  statusLabels: Record<string, string>
  navItems: NavItem[]
}>()

const emit = defineEmits<{
  close: []
  navigate: [id: string]
  openContract: [contract: Contract]
}>()

const query = ref('')
const activeIdx = ref(0)
const inputRef = ref<HTMLInputElement | null>(null)

const allItems = computed<PaletteItem[]>(() => {
  const q = query.value.trim().toLowerCase()
  const out: PaletteItem[] = []

  // 1. Navigation items
  for (const n of props.navItems) {
    if (!q || `${n.label} ${n.hint || ''}`.toLowerCase().includes(q)) {
      out.push({
        key: 'nav:' + n.id,
        group: '导航',
        label: n.label,
        meta: n.hint || '切换视图',
        kind: 'nav',
        id: n.id,
      })
    }
  }

  // 2. Contracts (limit 8 when browsing, up to 12 when searching)
  const matchedContracts = props.contracts.filter(c => {
    if (!q) return true
    return [c.title, c.party, c.id, props.statusLabels[c.status] || c.status].join(' ').toLowerCase().includes(q)
  })
  for (const c of matchedContracts.slice(0, q ? 12 : 6)) {
    out.push({
      key: 'c:' + c.id,
      group: '合同直达',
      label: c.title,
      meta: `${c.party || '相对方待确认'} · ${c.id}`,
      badge: props.statusLabels[c.status] || c.status,
      kind: 'contract',
      contract: c,
    })
  }

  return out
})

const grouped = computed(() => {
  const map = new Map<string, { item: PaletteItem; flatIdx: number }[]>()
  allItems.value.forEach((item, flatIdx) => {
    const arr = map.get(item.group)
    if (arr) arr.push({ item, flatIdx })
    else map.set(item.group, [{ item, flatIdx }])
  })
  return map
})

watch(
  () => props.open,
  async val => {
    if (val) {
      query.value = ''
      activeIdx.value = 0
      await nextTick()
      inputRef.value?.focus()
    }
  },
)

watch(query, () => {
  activeIdx.value = 0
})

function runItem(item: PaletteItem) {
  if (item.kind === 'nav') emit('navigate', item.id)
  else if (item.kind === 'contract') emit('openContract', item.contract)
  emit('close')
}

function onKeydown(e: KeyboardEvent) {
  const len = allItems.value.length
  if (e.key === 'Escape') {
    e.preventDefault()
    emit('close')
    return
  }
  if (!len) return
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    activeIdx.value = (activeIdx.value + 1) % len
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    activeIdx.value = (activeIdx.value - 1 + len) % len
  } else if (e.key === 'Enter') {
    e.preventDefault()
    const current = allItems.value[activeIdx.value]
    if (current) runItem(current)
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="cp-overlay" role="dialog" aria-modal="true" aria-label="快捷指令面板" @click.self="emit('close')" @keydown="onKeydown">
      <div class="cp-modal">
        <div class="cp-top-sheen" aria-hidden="true"></div>

        <!-- Search Input Row -->
        <div class="cp-input-row">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
            <circle cx="7" cy="7" r="4.8" />
            <path d="m10.8 10.8 3 3" stroke-linecap="round" />
          </svg>
          <input
            ref="inputRef"
            v-model="query"
            type="text"
            placeholder="搜索合同或跳转页面…"
            aria-label="搜索指令或合同"
          />
          <kbd class="cp-kbd">Esc</kbd>
        </div>

        <!-- Results Body -->
        <div class="cp-body">
          <template v-if="grouped.size">
            <section v-for="[groupName, rows] in grouped" :key="groupName" class="cp-group">
              <header class="cp-group-title">
                <span>{{ groupName }}</span>
                <small v-if="groupName === '合同直达' && scopeHint">{{ roles[role] }}权限 · {{ scopeHint }}</small>
              </header>
              <button
                v-for="{ item, flatIdx } in rows"
                :key="item.key"
                type="button"
                class="cp-row"
                :class="{ active: activeIdx === flatIdx }"
                @mouseenter="activeIdx = flatIdx"
                @click="runItem(item)"
              >
                <span class="cp-row-icon" :class="item.kind" aria-hidden="true">
                  <template v-if="item.kind === 'nav'">⌘</template>
                  <template v-else>律</template>
                </span>
                <div class="cp-row-copy">
                  <strong>{{ item.label }}</strong>
                  <small>{{ item.meta }}</small>
                </div>
                <span v-if="item.kind === 'contract'" class="cp-badge">{{ item.badge }}</span>
                <span class="cp-enter" aria-hidden="true">↵</span>
              </button>
            </section>
          </template>
          <div v-else class="cp-empty">未找到匹配的合同或指令。</div>
        </div>

        <!-- Footer Hints -->
        <footer class="cp-foot">
          <span><kbd class="cp-kbd">↑</kbd><kbd class="cp-kbd">↓</kbd> 选择</span>
          <span><kbd class="cp-kbd">↵</kbd> 确认打开</span>
          <span><kbd class="cp-kbd">Esc</kbd> 关闭</span>
        </footer>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.cp-overlay {
  position: fixed;
  inset: 0;
  z-index: 9999;
  display: grid;
  place-items: start center;
  padding: min(14vh, 110px) 16px 24px;
  background: rgba(5, 6, 10, 0.72);
  backdrop-filter: blur(8px);
}
.cp-modal {
  position: relative;
  width: 100%;
  max-width: 620px;
  border-radius: 16px;
  overflow: hidden;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.11);
  box-shadow: 0 32px 80px -20px rgba(0, 0, 0, 0.88), 0 0 0 1px rgba(255, 255, 255, 0.04);
  color: #f4f5f7;
}
.cp-top-sheen {
  position: absolute;
  top: 0;
  left: 12%;
  right: 12%;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(245, 184, 78, 0.52), transparent);
  pointer-events: none;
}

.cp-input-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 15px 18px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.075);
  color: rgba(255, 255, 255, 0.5);
}
.cp-input-row input {
  flex: 1;
  min-width: 0;
  border: 0 !important;
  padding: 0 !important;
  margin: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  color: #ffffff !important;
  font-size: 14.5px !important;
  outline: none !important;
}
.cp-input-row input::placeholder {
  color: rgba(255, 255, 255, 0.4) !important;
}

.cp-body {
  max-height: min(56vh, 420px);
  overflow-y: auto;
  padding: 8px;
  display: grid;
  gap: 8px;
}
.cp-group {
  display: grid;
  gap: 2px;
}
.cp-group-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 10px 4px;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: rgba(255, 255, 255, 0.42);
}
.cp-group-title small {
  font-weight: 500;
  letter-spacing: 0;
  color: rgba(255, 255, 255, 0.32);
}
.cp-row {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 9px 10px;
  border-radius: 10px;
  border: 0;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
  transition: background 0.12s ease;
}
.cp-row.active {
  background: rgba(255, 255, 255, 0.065);
}
.cp-row-icon {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  display: grid;
  place-items: center;
  font-size: 12px;
  font-weight: 700;
  flex-shrink: 0;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.09);
  color: rgba(255, 255, 255, 0.72);
}
.cp-row-icon.contract {
  font-family: "Songti SC", SimSun, serif;
  background: rgba(245, 176, 56, 0.11);
  border-color: rgba(245, 176, 56, 0.26);
  color: #fde09b;
}
.cp-row-icon.role {
  background: rgba(52, 211, 153, 0.11);
  border-color: rgba(52, 211, 153, 0.24);
  color: #6ee7b7;
}
.cp-row-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 2px;
}
.cp-row-copy strong {
  font-size: 13.5px;
  font-weight: 600;
  color: #ffffff;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cp-row-copy small {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.44);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cp-badge {
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.1);
  font-size: 11px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.72);
  white-space: nowrap;
}
.cp-badge.emerald {
  background: rgba(34, 197, 94, 0.12);
  border-color: rgba(52, 211, 153, 0.28);
  color: #86efac;
}
.cp-enter {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.3);
  opacity: 0;
}
.cp-row.active .cp-enter {
  opacity: 1;
  color: #fde09b;
}
.cp-empty {
  padding: 32px 16px;
  text-align: center;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.46);
}

.cp-foot {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 10px 16px;
  background: rgba(255, 255, 255, 0.02);
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.44);
}
.cp-foot span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.cp-kbd {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 5px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.12);
  font: 600 10.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.72);
}
</style>
