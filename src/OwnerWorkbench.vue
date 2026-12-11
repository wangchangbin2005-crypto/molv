<script setup lang="ts">
import {computed, ref} from 'vue'
import type {Contract, OwnerSection} from './types'
import DeskIcon from './DeskIcon.vue'
import './owner-task-pages.css'

const props=defineProps<{contracts:Contract[]; section:OwnerSection; filter:string}>()
const emit=defineEmits<{
  open:[contract:Contract,focus:string]
  select:[section:OwnerSection|'intake',filter?:string]
  history:[contract:Contract]
}>()
const query=ref('')
const sections = {
  review:{title:'合同审查与修改', states:['draft','returned'], empty:'暂无待审查或修订的合同', hint:'新建的草稿和退回的合同会出现在这里。'},
  progress:{title:'查看审批进度', states:['review','returned','approval','approved','signed','archived'], empty:'暂无审批记录', hint:'提交送审后，可在这里跟踪法务复核和审批进度。'},
  signing:{title:'办理合同签署', states:['approved'], empty:'暂无待签署登记的合同', hint:'审批通过后，即可在这里发起线上签署或登记线下凭证。'},
}
const metrics:{label:string;id:string;section:OwnerSection;states:string[];icon:string}[]=[
  {label:'待送审草稿',id:'draft',section:'review',states:['draft'],icon:'\uE8A5'},
  {label:'退回待修订',id:'returned',section:'review',states:['returned'],icon:'\uE7A7'},
  {label:'审查审批中',id:'pending',section:'progress',states:['review','approval'],icon:'\uE823'},
  {label:'待登记签署',id:'approved',section:'signing',states:['approved'],icon:'\uE8B7'},
]
const labels:Record<string,string>={draft:'草稿',returned:'待修订',review:'法务审查中',approval:'审批中',approved:'待登记签署',signed:'已签署',archived:'已归档',voided:'已作废'}
const current=computed(()=>sections[props.section])
const filterMetric=computed(()=>metrics.find(m=>m.section===props.section&&m.id===props.filter))
const awaitingSignature=computed(()=>props.contracts.filter(c=>c.status==='approved').length)
const events=computed(()=>props.contracts.flatMap(contract=>contract.events.map(event=>({contract,event})))
  .sort((a,b)=>b.event.at.localeCompare(a.event.at)).slice(0,4))
const eventNames:Record<string,string>={create:'创建合同',submit:'提交送审',withdraw:'撤回送审',reopen_approved:'签前退回修订',void_contract:'作废合同',review:'法务复核',run:'发起修订',resolve:'确认修订口径',accept:'采纳修订',accept_return:'采纳整版修订',handoff_suggestions:'法务退回修订',complete_return:'补充本次退回意见',reject:'驳回建议',approve:'审批通过',return_approval:'审批退回',sign:'登记签署',cancel_signing:'撤销签署邀请',archive:'合同归档',agent_draft:'生成修订草稿',complete:'完成履约事项',activate:'确认履约义务',classify:'更新合同类型',add_obligation:'补充义务',return_proof:'验收退回',import_obligations:'登记履约义务'}
const rows=computed(()=>props.contracts.filter(c=>(filterMetric.value?.states||current.value.states).includes(c.status))
  .sort((a,b)=>Number(b.status==='returned')-Number(a.status==='returned')||
    (b.events.at(-1)?.at||b.created||'').localeCompare(a.events.at(-1)?.at||a.created||'')))
const visible=computed(()=>rows.value.filter(c=>[c.title,c.party,c.id].some(v=>v.toLowerCase().includes(query.value.trim().toLowerCase()))))
const dateFormat=new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false})
function when(value:string){const date=new Date(value);return Number.isNaN(date.getTime())?'':dateFormat.format(date)}
function open(c:Contract) {
  emit('open',c,props.section==='progress'?'progress':c.status==='returned'?'revision':'body')
}
const groups=[
  {id:'revision',name:'退回修订',states:['returned'],icon:'returned'},
  {id:'pending',name:'审查与审批中',states:['review','approval'],icon:'clock'},
  {id:'cleared',name:'审批通过与履约',states:['approved','signed','archived'],icon:'archive'},
]
const activeStageFilter = ref<'' | 'revision' | 'pending' | 'approved' | 'fulfill'>('')
const board=computed(()=>groups.map(g=>{
  let list = visible.value.filter(c=>g.states.includes(c.status))
  if (g.id === 'cleared') {
    if (activeStageFilter.value === 'approved') list = list.filter(c => c.status === 'approved')
    else if (activeStageFilter.value === 'fulfill') list = list.filter(c => ['signed', 'archived'].includes(c.status))
  }
  return {...g, items: list}
}))
const fulfilledCount = computed(() => visible.value.filter(c => ['signed', 'archived'].includes(c.status)).length)
const approvedCount = computed(() => visible.value.filter(c => c.status === 'approved').length)
const revisionFiles=computed(()=>visible.value.map(contract=>{
  const batch=contract.return_batches?.filter(b=>b.version===contract.submitted).at(-1)
  const notes=contract.reviews.filter(r=>r.version===contract.submitted&&(!batch||batch.reviews.includes(r.id)))
  return {contract,notes,total:batch?.reviews.length??notes.length}
}))
function latestActivity(c:Contract){
  const last=c.events.at(-1)
  return last?(eventNames[last.event]||'更新合同记录')+' · '+when(last.at):''
}

const stageStepMap: Record<string, number> = {
  draft: 1, returned: 1, review: 2, approval: 3, approved: 4, signed: 5, archived: 5,
}
function stageStep(status: string) {
  return stageStepMap[status] ?? 1
}

const revisionCount = computed(() => visible.value.filter(c => c.status === 'returned').length)
const pendingCount = computed(() => visible.value.filter(c => ['review', 'approval'].includes(c.status)).length)
const reviewOnlyCount = computed(() => visible.value.filter(c => c.status === 'review').length)
const approvalOnlyCount = computed(() => visible.value.filter(c => c.status === 'approval').length)

function cardMilestones(c: Contract) {
  const step = stageStep(c.status)
  const isReturned = c.status === 'returned'
  return [
    {
      label: isReturned ? '退回修订中' : '法务审查',
      state: isReturned ? 'current' : step > 2 ? 'done' : step === 2 ? 'current' : 'pending',
      tag: isReturned ? '待修改' : step > 2 ? '已通过' : step === 2 ? '审查中' : '待提交',
      em: false,
    },
    {
      label: '合同审批',
      state: step > 3 ? 'done' : step === 3 ? 'current' : 'pending',
      tag: step > 3 ? '已批准' : step === 3 ? '审批中' : '未开始',
      em: false,
    },
    {
      label: '签署与履约归档',
      state: step >= 5 ? 'done' : step === 4 ? 'current' : 'pending',
      tag: c.status === 'archived' ? '已归档' : c.status === 'signed' ? '履约中' : step === 4 ? '待签署' : '未开始',
      em: step >= 4,
    },
  ]
}

function toggleStage(stage: 'revision' | 'pending' | 'approved' | 'fulfill') {
  activeStageFilter.value = activeStageFilter.value === stage ? '' : stage
}
function isLaneDimmed(laneId: string) {
  if (!activeStageFilter.value) return false
  if (activeStageFilter.value === 'approved' || activeStageFilter.value === 'fulfill') return laneId !== 'cleared'
  return laneId !== activeStageFilter.value
}
</script>

<template>
  <div v-if="section==='progress'" class="ow-prog-page">
    <!-- Full-Bleed 3D Spatial Obsidian Studio Backdrop -->
    <Teleport to="body">
      <div class="ow-prog-backdrop" aria-hidden="true">
        <div class="ow-prog-aurora-l"></div>
        <div class="ow-prog-aurora-r"></div>
        <div class="ow-prog-3d-floor"></div>
      </div>
    </Teleport>

    <!-- Single Unified Control Bar (1288px Aligned with Top Nav, Zero Redundant Sign CTA) -->
    <header class="ow-prog-bar">
      <div class="ow-prog-bar-left">
        <span class="ow-prog-live-pill"><i aria-hidden="true"></i>实时流转追踪</span>
        <span class="ow-prog-total">共 <strong>{{ rows.length }}</strong> 份合同</span>
        <button v-if="activeStageFilter" type="button" class="ow-prog-filter-tag" @click="activeStageFilter = ''">
          清除阶段筛选 ×
        </button>
        <button v-if="filterMetric" type="button" class="ow-prog-filter-tag" @click="emit('select', 'progress')">
          {{ filterMetric.label }} ×
        </button>
      </div>
      <div class="ow-prog-bar-right">
        <div class="ow-rev-search-wrap">
          <svg width="14" height="14" class="ow-rev-search-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            v-model="query"
            type="search"
            class="ow-rev-search"
            aria-label="搜索我的合同"
            placeholder="搜索合同名称、相对方或编号..."
          />
          <button v-if="query" type="button" class="ow-rev-search-clear" @click="query = ''">×</button>
        </div>
      </div>
    </header>

    <!-- Magic Bento + Glowing Effect 4-Stage KPI Strip (Zero 3px flat lines!) -->
    <section v-bento-glow class="ow-pipe-ribbon bu-pipe-strip ow-fusion-kpis" aria-label="合同全生命周期节点概览">
      <button
        type="button"
        class="ow-pipe-node tone-amber fx-glow-card fx-tone-gold"
        :class="{ focused: activeStageFilter === 'revision' }"
        @click="toggleStage('revision')"
      >
        <div class="bu-kpi-top">
          <span class="bu-kpi-label"><i class="bu-pipe-dot amber" aria-hidden="true"></i>退回修订</span>
          <span class="bu-kpi-pct">{{ visible.length ? Math.round((revisionCount / visible.length) * 100) : 0 }}%</span>
        </div>
        <div class="bu-kpi-val">
          <b>{{ revisionCount }}</b>
          <small>份</small>
        </div>
        <div class="fx-micro-bars" aria-hidden="true">
          <i style="height: 36%"></i>
          <i style="height: 54%"></i>
          <i style="height: 44%"></i>
          <i style="height: 68%"></i>
          <i :class="{ 'hi-amber': revisionCount > 0 }" :style="{ height: revisionCount > 0 ? '92%' : '40%' }"></i>
          <i style="height: 52%"></i>
        </div>
      </button>

      <button
        type="button"
        class="ow-pipe-node tone-slate fx-glow-card fx-tone-slate"
        :class="{ focused: activeStageFilter === 'pending' }"
        @click="toggleStage('pending')"
      >
        <div class="bu-kpi-top">
          <span class="bu-kpi-label"><i class="bu-pipe-dot slate" aria-hidden="true"></i>审查与审批中</span>
          <span class="bu-kpi-pct">{{ visible.length ? Math.round((pendingCount / visible.length) * 100) : 0 }}%</span>
        </div>
        <div class="bu-kpi-val">
          <b>{{ pendingCount }}</b>
          <small>份</small>
        </div>
        <svg class="fx-micro-spark" viewBox="0 0 140 36" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="owSparkSlate" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#94a3b8" stop-opacity="0.30" />
              <stop offset="100%" stop-color="#94a3b8" stop-opacity="0" />
            </linearGradient>
          </defs>
          <path d="M0 30 L24 25 L48 27 L74 18 L104 20 L140 10 L140 36 L0 36 Z" fill="url(#owSparkSlate)" />
          <path d="M0 30 L24 25 L48 27 L74 18 L104 20 L140 10" fill="none" stroke="#cbd5e1" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>

      <button
        type="button"
        class="ow-pipe-node tone-gold fx-glow-card fx-tone-champagne"
        :class="{ focused: activeStageFilter === 'approved' }"
        @click="toggleStage('approved')"
      >
        <div class="bu-kpi-top">
          <span class="bu-kpi-label"><i class="bu-pipe-dot gold" aria-hidden="true"></i>审批通过 · 待签署</span>
          <span class="bu-kpi-pct">{{ visible.length ? Math.round((approvedCount / visible.length) * 100) : 0 }}%</span>
        </div>
        <div class="bu-kpi-val">
          <b>{{ approvedCount }}</b>
          <small>份</small>
        </div>
        <div class="fx-mini-status-stack" aria-hidden="true">
          <div class="fx-mini-status-row">
            <span>审查 / 审批队列</span>
            <b>{{ reviewOnlyCount }} / {{ approvalOnlyCount }}</b>
          </div>
        </div>
      </button>

      <button
        type="button"
        class="ow-pipe-node tone-emerald fx-glow-card fx-tone-emerald"
        :class="{ focused: activeStageFilter === 'fulfill' }"
        @click="toggleStage('fulfill')"
      >
        <div class="bu-kpi-top">
          <span class="bu-kpi-label"><i class="bu-pipe-dot emerald" aria-hidden="true"></i>已签署与归档</span>
          <span class="bu-kpi-pct">{{ visible.length ? Math.round((fulfilledCount / visible.length) * 100) : 0 }}%</span>
        </div>
        <div class="bu-kpi-val">
          <b>{{ fulfilledCount }}</b>
          <small>份</small>
        </div>
        <svg class="fx-micro-spark" viewBox="0 0 140 36" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="owSparkEm" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#34d399" stop-opacity="0.34" />
              <stop offset="100%" stop-color="#34d399" stop-opacity="0" />
            </linearGradient>
          </defs>
          <path d="M0 31 L26 27 L52 24 L80 17 L110 12 L140 5 L140 36 L0 36 Z" fill="url(#owSparkEm)" />
          <path d="M0 31 L26 27 L52 24 L80 17 L110 12 L140 5" fill="none" stroke="#5eead4" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>
    </section>

    <!-- Equal-Height BoardUI Project Board Kanban with Double-Hairline Glowing Frames -->
    <div v-bento-glow class="ow-prog-board">
      <section
        v-for="g in board"
        :key="g.id"
        class="ow-prog-lane fx-glow-card"
        :class="[g.id, g.id === 'cleared' ? 'fx-tone-emerald' : g.id === 'pending' ? 'fx-tone-slate' : 'fx-tone-gold', { dimmed: isLaneDimmed(g.id) }]"
      >
        <header class="ow-lane-head">
          <div class="ow-lane-title">
            <i class="ow-lane-dot" :class="g.id" aria-hidden="true"></i>
            <h2>{{ g.name }}</h2>
          </div>
          <span class="ow-lane-count">{{ g.items.length }}</span>
        </header>

        <div v-if="g.items.length" class="ow-lane-scroll">
          <article
            v-for="c in g.items"
            :key="c.id"
            class="ow-3d-card bu-kanban-card"
            :class="['lane-' + g.id, 'st-' + c.status]"
            @click="open(c)"
          >
            <div class="ow-3d-top">
              <div class="ow-3d-badges">
                <span class="ow-3d-status" :class="g.id">
                  <i aria-hidden="true"></i>{{ labels[c.status] }}
                </span>
                <span class="ow-3d-ver">V{{ c.submitted || c.versions.at(-1)?.number }}</span>
              </div>
              <span class="ow-3d-arrow" aria-hidden="true">→</span>
            </div>

            <h3 class="ow-3d-title">{{ c.title }}</h3>
            <p class="ow-3d-party">{{ c.party || '相对方待确认' }}<span v-if="c.demo"> · 模拟</span></p>

            <!-- React Bits Automation-style Recessed Step Trail (Zero 5-segment horizontal bars!) -->
            <div class="fx-step-trail">
              <div
                v-for="step in cardMilestones(c)"
                :key="step.label"
                class="fx-step-node"
                :class="[step.state, { em: step.em }]"
              >
                <span class="fx-step-left">
                  <span class="fx-step-ico" aria-hidden="true">{{ step.state === 'done' ? '✓' : step.state === 'current' ? '•' : '' }}</span>
                  <span>{{ step.label }}</span>
                </span>
                <span class="fx-step-meta">{{ step.tag }}</span>
              </div>
            </div>

            <footer class="ow-3d-foot">
              <small>{{ latestActivity(c) || '流转记录已同步' }}</small>
            </footer>
          </article>
        </div>

        <div v-else class="ow-lane-empty">
          <div class="ow-empty-radar" aria-hidden="true">
            <span></span>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <circle cx="12" cy="12" r="8" />
              <path d="M12 8v4l2.5 2.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </div>
          <strong>{{ query.trim() || filterMetric ? '没有匹配的合同' : '本环节暂无在审合同' }}</strong>
          <p>{{ query.trim() ? '可清空搜索词查看全部记录' : '提交送审后将实时显示流转状态' }}</p>
          <button v-if="query.trim()" type="button" class="ow-rev-ghost-btn" @click="query = ''">清除搜索</button>
        </div>
      </section>
    </div>

    <!-- Sleek Dark-Glass Live Activity Bar -->
    <details v-if="events.length" class="ow-prog-ticker">
      <summary>
        <div class="ow-ticker-left">
          <span class="ow-ticker-dot" aria-hidden="true"></span>
          <strong>最近流转动态</strong>
          <span class="ow-ticker-preview">
            {{ eventNames[events[0].event.event] || '更新合同记录' }} · {{ events[0].contract.title }} ({{ when(events[0].event.at) }})
          </span>
        </div>
        <small>展开全部 {{ events.length }} 条 ▾</small>
      </summary>
      <ol class="ow-ticker-list">
        <li v-for="({ contract, event }, i) in events" :key="contract.id + event.at + i" @click="emit('history', contract)">
          <time>{{ when(event.at) }}</time>
          <span class="ow-ticker-ev">{{ eventNames[event.event] || '更新合同记录' }}</span>
          <span class="ow-ticker-ct">{{ contract.title }}</span>
          <span class="ow-ticker-go">查看 →</span>
        </li>
      </ol>
    </details>
  </div>
  <div v-else-if="section==='review'" class="ow-rev-page">
    <!-- Full-bleed Obsidian Architectural Backdrop -->
    <Teleport to="body">
      <div class="ow-rev-backdrop" aria-hidden="true">
        <div class="ow-rev-glow-left"></div>
        <div class="ow-rev-glow-right"></div>
        <div class="ow-rev-grid"></div>
      </div>
    </Teleport>

    <!-- Single Unified Sleek Control Bar (Pixel-Aligned 1288px with Top Nav) -->
    <header class="ow-rev-bar">
      <div class="ow-rev-bar-left">
        <div class="ow-rev-tabs" role="tablist" aria-label="筛选修订任务">
          <button
            v-for="f in [{id:'',label:'全部'},{id:'returned',label:'退回待修订'},{id:'draft',label:'待送审草稿'}]"
            :key="f.id"
            type="button"
            class="ow-rev-tab"
            :class="{ on: filter === f.id }"
            :aria-pressed="filter === f.id"
            @click="emit('select', 'review', f.id)"
          >
            <span>{{ f.label }}</span>
            <span class="ow-rev-tab-num">{{ contracts.filter(c => f.id ? c.status === f.id : sections.review.states.includes(c.status)).length }}</span>
          </button>
        </div>
      </div>

      <div class="ow-rev-bar-right">
        <div class="ow-rev-search-wrap">
          <svg class="ow-rev-search-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            v-model="query"
            type="search"
            class="ow-rev-search"
            aria-label="搜索我的合同"
            placeholder="搜索合同名称或相对方..."
          />
          <button v-if="query" type="button" class="ow-rev-search-clear" @click="query = ''">×</button>
        </div>
      </div>
    </header>

    <!-- Two-Zone Revision Dossier Cards -->
    <section v-if="revisionFiles.length" class="ow-rev-list">
      <article
        v-for="{ contract: c, notes, total } in revisionFiles"
        :key="c.id"
        class="ow-rev-card"
        :class="c.status === 'draft' ? 'is-draft' : 'is-returned'"
        @click="open(c)"
      >
        <!-- Left Identity & Meta Column -->
        <div class="ow-rev-card-left">
          <div class="ow-rev-status-row">
            <span class="ow-rev-status-pill" :class="c.status === 'draft' ? 'emerald' : 'amber'">
              <i aria-hidden="true"></i>{{ labels[c.status] }}
            </span>
            <span class="ow-rev-ver-chip">V{{ c.versions.at(-1)?.number || 1 }}</span>
            <span v-if="c.demo" class="ow-rev-demo-chip">模拟</span>
          </div>

          <h2 class="ow-rev-card-title">{{ c.title }}</h2>
          <p class="ow-rev-card-party">{{ c.party || '相对方待确认' }}</p>

          <div class="ow-rev-card-meta">
            <span>{{ c.versions.at(-1)?.clauses.length || 0 }} 条款</span>
            <span class="ow-rev-dot">·</span>
            <span>{{ latestActivity(c) || '待处理' }}</span>
          </div>
        </div>

        <!-- Right Return Notes / Draft Summary Column -->
        <div class="ow-rev-card-right">
          <div class="ow-rev-right-head">
            <div class="ow-rev-right-title">
              <template v-if="c.status === 'returned'">
                <h3>法务退回意见</h3>
                <span class="ow-rev-count-badge amber">共 {{ total }} 项</span>
              </template>
              <template v-else>
                <h3>送审草稿就绪</h3>
                <span class="ow-rev-count-badge emerald">待核对送审</span>
              </template>
            </div>
            <button type="button" class="ow-rev-cta" @click.stop="open(c)">
              <span>{{ c.status === 'returned' ? '进入修订' : '核对并送审' }}</span>
              <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                <path d="M3.5 8h9m0 0-3.5-3.5M12.5 8 9 11.5" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
          </div>

          <template v-if="c.status === 'returned'">
            <ul v-if="notes.length" class="ow-rev-notes">
              <li v-for="note in notes.slice(0, 2)" :key="note.id" class="ow-rev-note-row">
                <span v-if="note.clause" class="ow-rev-clause-tag">第 {{ note.clause }} 条</span>
                <p class="ow-rev-note-text">{{ note.text }}</p>
              </li>
            </ul>
            <div v-else class="ow-rev-note-empty">打开修订工作区核对本轮法务退回意见与修改建议。</div>
            <div v-if="total > 2" class="ow-rev-more-hint">
              其余 {{ total - 2 }} 项意见 · 点击进入逐条核对
            </div>
          </template>

          <template v-else>
            <div class="ow-rev-draft-box">
              <span>正文 <strong>{{ c.versions.at(-1)?.clauses.length || 0 }}</strong> 条</span>
              <span class="ow-rev-dot">·</span>
              <span>附件 <strong>{{ c.versions.at(-1)?.attachments.length || 0 }}</strong> 项</span>
              <span class="ow-rev-dot">·</span>
              <span>可核对关键占位符后一键提交法务审查</span>
            </div>
          </template>
        </div>
      </article>
    </section>

    <!-- Refined Empty State -->
    <section v-else class="ow-rev-empty">
      <div class="ow-rev-empty-orb" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <path d="M9 12.5 11.2 14.7 15.5 9.8" stroke-linecap="round" stroke-linejoin="round" />
          <path d="M12 3.2 19 6v5.4c0 4.5-3 8.1-7 9.4-4-1.3-7-4.9-7-9.4V6l7-2.8Z" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </div>
      <strong>{{ query.trim() ? '没有匹配的合同' : filterMetric ? '暂无' + filterMetric.label + '的合同' : current.empty }}</strong>
      <p>{{ query.trim() ? '可以换个合同名称或相对方关键词再试。' : current.hint }}</p>
      <div class="ow-rev-empty-actions">
        <button v-if="query.trim()" type="button" class="ow-rev-ghost-btn" @click="query = ''">清除搜索</button>
        <button v-else type="button" class="ow-rev-new-btn" @click="emit('select', 'intake')">＋ 发起新合同</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.sign-link{display:flex;align-items:center;justify-content:space-between;gap:1rem;width:100%;padding:.8rem 1rem;background:#edf3ec;color:#205845;border:1px solid #cfded1;border-radius:8px;text-align:left;font-weight:650}
.sign-link span{font-size:.9em}.sign-link:hover{background:#e3ede1}
.compact-history{padding:0!important;overflow:hidden}
.compact-history>summary{display:flex;align-items:center;justify-content:space-between;padding:12px 18px;cursor:pointer;list-style:none;font-size:13.5px;font-weight:600;color:#2b4b3e}
.compact-history>summary::-webkit-details-marker{display:none}
.compact-history>summary span::before{content:"▸ ";color:#5e8471}
.compact-history[open]>summary span::before{content:"▾ "}
.compact-history>summary small{color:#62756b;font-weight:500;font-size:12px}
.compact-history>ol{margin:0;padding:8px 18px 14px;border-top:1px solid #e4eae2}

/* ==========================================================================
   Owner Revision & Submission Page — Obsidian × Champagne-Gold Studio
   ========================================================================== */
.ow-rev-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background: radial-gradient(circle at 18% 14%, #1f1b17 0%, #12141a 46%, #0c0d11 100%);
  overflow: hidden;
}

.ow-rev-glow-left {
  position: absolute;
  left: -8%;
  top: -10%;
  width: 52vw;
  height: 52vh;
  background: radial-gradient(ellipse at center, rgba(245, 166, 35, 0.14) 0%, rgba(245, 166, 35, 0.03) 45%, transparent 72%);
  filter: blur(42px);
}

.ow-rev-glow-right {
  position: absolute;
  right: -6%;
  bottom: -12%;
  width: 48vw;
  height: 50vh;
  background: radial-gradient(ellipse at center, rgba(52, 211, 153, 0.08) 0%, rgba(52, 211, 153, 0.02) 45%, transparent 72%);
  filter: blur(48px);
}

.ow-rev-grid {
  position: absolute;
  inset: 0;
  opacity: 0.045;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.45) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.45) 1px, transparent 1px);
  background-size: 64px 64px;
  mask-image: radial-gradient(ellipse at 50% 35%, black 20%, transparent 80%);
}

.ow-rev-page {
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

/* Unified Floating Control Bar (Aligned 1:1 with Top Nav Pill) */
.ow-rev-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 54px;
  padding: 8px 12px;
  border-radius: 999px;
  background: linear-gradient(180deg, rgba(30, 32, 40, 0.84) 0%, rgba(20, 22, 28, 0.90) 100%);
  border: 1px solid rgba(255, 255, 255, 0.11);
  box-shadow: 0 18px 40px -16px rgba(0, 0, 0, 0.52), inset 0 1px 0 rgba(255, 255, 255, 0.10);
  backdrop-filter: blur(20px);
  flex-wrap: wrap;
}

.ow-rev-bar-left {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}

.ow-rev-title {
  margin: 0;
  font-size: 16.5px;
  font-weight: 750;
  letter-spacing: 0.02em;
  color: #ffffff;
  white-space: nowrap;
}

.ow-rev-tabs {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.30);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.ow-rev-tab {
  display: inline-flex !important;
  align-items: center;
  gap: 6px;
  padding: 6px 12px !important;
  border-radius: 999px !important;
  border: 1px solid transparent !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.60) !important;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.18s, color 0.18s, border-color 0.18s;
}

.ow-rev-tab:hover:not(.on) {
  color: rgba(255, 255, 255, 0.90) !important;
}

.ow-rev-tab.on {
  background: rgba(245, 166, 35, 0.18) !important;
  border-color: rgba(248, 196, 86, 0.42) !important;
  color: #ffe2a4 !important;
}

.ow-rev-tab-num {
  font-size: 11px;
  font-weight: 700;
  opacity: 0.85;
  font-variant-numeric: tabular-nums;
}

.ow-rev-bar-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.ow-rev-search-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.ow-rev-search-ico {
  position: absolute;
  left: 13px;
  width: 14px;
  height: 14px;
  color: rgba(255, 255, 255, 0.45);
  pointer-events: none;
  z-index: 2;
}

.ow-rev-search {
  width: 246px;
  height: 36px !important;
  padding: 0 28px 0 36px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.13) !important;
  background: rgba(11, 12, 16, 0.78) !important;
  color: #f4f5f7 !important;
  font-size: 12.5px !important;
  box-shadow: inset 0 1px 4px rgba(0, 0, 0, 0.45) !important;
  outline: none !important;
  transition: border-color 0.2s, width 0.24s, box-shadow 0.2s;
}

.ow-rev-search::placeholder {
  color: rgba(255, 255, 255, 0.40) !important;
}

.ow-rev-search:focus {
  width: 286px;
  border-color: rgba(248, 196, 86, 0.56) !important;
  box-shadow: 0 0 0 3px rgba(248, 196, 86, 0.12), inset 0 1px 4px rgba(0, 0, 0, 0.45) !important;
}

.ow-rev-search-clear {
  position: absolute;
  right: 10px;
  border: none !important;
  background: transparent !important;
  color: rgba(255, 255, 255, 0.55) !important;
  font-size: 15px;
  padding: 0 4px !important;
  cursor: pointer;
}

.ow-rev-new-btn {
  height: 36px;
  padding: 0 16px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 228, 168, 0.42) !important;
  background: linear-gradient(135deg, #f8bc50 0%, #e08d16 100%) !important;
  color: #161006 !important;
  font-size: 12.5px;
  font-weight: 750;
  display: inline-flex !important;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
  cursor: pointer;
  box-shadow: 0 8px 20px -8px rgba(245, 154, 8, 0.52), inset 0 1px 0 rgba(255, 255, 255, 0.42);
  transition: transform 0.18s, filter 0.18s, box-shadow 0.18s;
}

.ow-rev-new-btn:hover {
  transform: translateY(-1px);
  filter: brightness(1.06);
  box-shadow: 0 10px 24px -6px rgba(245, 154, 8, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.5);
}

/* Two-Zone Obsidian Revision Dossier Cards */
.ow-rev-list {
  display: grid;
  gap: 16px;
}

.ow-rev-card {
  position: relative;
  display: grid;
  grid-template-columns: minmax(270px, 0.34fr) minmax(0, 1fr);
  border-radius: 20px;
  background: linear-gradient(166deg, rgba(30, 32, 40, 0.84) 0%, rgba(19, 20, 26, 0.90) 100%);
  border: 1px solid rgba(255, 255, 255, 0.10);
  box-shadow: 0 24px 52px -22px rgba(0, 0, 0, 0.58), inset 0 1px 0 rgba(255, 255, 255, 0.09);
  backdrop-filter: blur(18px);
  overflow: hidden;
  cursor: pointer;
  transition: transform 0.22s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.22s, box-shadow 0.22s;
}

.ow-rev-card::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0.7;
  transition: opacity 0.22s;
}

.ow-rev-card.is-returned::before {
  background: radial-gradient(circle at 8% 12%, rgba(245, 166, 35, 0.12) 0%, transparent 44%);
}

.ow-rev-card.is-draft::before {
  background: radial-gradient(circle at 8% 12%, rgba(52, 211, 153, 0.11) 0%, transparent 44%);
}

.ow-rev-card:hover {
  transform: translateY(-2px);
  border-color: rgba(248, 196, 86, 0.38);
  box-shadow: 0 30px 60px -20px rgba(0, 0, 0, 0.68), 0 0 0 1px rgba(248, 196, 86, 0.14), inset 0 1px 0 rgba(255, 232, 184, 0.20);
}

.ow-rev-card-left {
  position: relative;
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  border-right: 1px solid rgba(255, 255, 255, 0.07);
  background: rgba(255, 255, 255, 0.018);
}

.ow-rev-status-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}

.ow-rev-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 700;
}

.ow-rev-status-pill i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.ow-rev-status-pill.amber {
  background: rgba(245, 166, 35, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.34);
  color: #fcd388;
}

.ow-rev-status-pill.amber i {
  background: #f59e0b;
  box-shadow: 0 0 8px rgba(245, 158, 11, 0.8);
}

.ow-rev-status-pill.emerald {
  background: rgba(52, 211, 153, 0.14);
  border: 1px solid rgba(52, 211, 153, 0.32);
  color: #6ee7b7;
}

.ow-rev-status-pill.emerald i {
  background: #34d399;
  box-shadow: 0 0 8px rgba(52, 211, 153, 0.8);
}

.ow-rev-ver-chip {
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.84);
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.ow-rev-demo-chip {
  padding: 2px 7px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.10);
  color: rgba(255, 255, 255, 0.52);
  font-size: 10.5px;
}

.ow-rev-card-title {
  margin: 0;
  font-size: 18px;
  font-weight: 760;
  line-height: 1.35;
  color: #ffffff;
  letter-spacing: -0.01em;
}

.ow-rev-card-party {
  margin: 0;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.62);
}

.ow-rev-card-meta {
  margin-top: auto;
  padding-top: 12px;
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.44);
  flex-wrap: wrap;
}

.ow-rev-dot {
  opacity: 0.45;
}

/* Right Actionable Notes Column */
.ow-rev-card-right {
  padding: 20px 26px 22px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.ow-rev-right-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.ow-rev-right-title {
  display: flex;
  align-items: center;
  gap: 10px;
}

.ow-rev-right-title h3 {
  margin: 0;
  font-size: 13px;
  font-weight: 650;
  letter-spacing: 0.03em;
  color: rgba(255, 255, 255, 0.72);
}

.ow-rev-count-badge {
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}

.ow-rev-count-badge.amber {
  background: rgba(244, 63, 94, 0.14);
  border: 1px solid rgba(251, 113, 133, 0.28);
  color: #fda4af;
}

.ow-rev-count-badge.emerald {
  background: rgba(52, 211, 153, 0.14);
  border: 1px solid rgba(52, 211, 153, 0.28);
  color: #6ee7b7;
}

.ow-rev-cta {
  display: inline-flex !important;
  align-items: center;
  gap: 6px;
  padding: 7px 16px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(248, 196, 86, 0.40) !important;
  background: rgba(245, 166, 35, 0.14) !important;
  color: #ffe2a4 !important;
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
  transition: background 0.18s, color 0.18s, transform 0.18s, box-shadow 0.18s;
}

.ow-rev-cta svg {
  width: 13px;
  height: 13px;
  transition: transform 0.18s;
}

.ow-rev-card:hover .ow-rev-cta {
  background: linear-gradient(135deg, #f8bc50 0%, #e08d16 100%) !important;
  color: #161006 !important;
  box-shadow: 0 6px 18px -6px rgba(245, 154, 8, 0.55);
}

.ow-rev-card:hover .ow-rev-cta svg {
  transform: translateX(2px);
}

.ow-rev-notes {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 8px;
}

.ow-rev-note-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 11px 14px;
  border-radius: 12px;
  background: rgba(0, 0, 0, 0.24);
  border: 1px solid rgba(255, 255, 255, 0.06);
}

.ow-rev-clause-tag {
  flex: none;
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(245, 178, 68, 0.14);
  border: 1px solid rgba(248, 196, 86, 0.30);
  color: #fcd388;
  font-size: 11.5px;
  font-weight: 700;
  line-height: 1.45;
  margin-top: 1px;
}

.ow-rev-note-text {
  margin: 0;
  font-size: 13px;
  line-height: 1.62;
  color: rgba(255, 255, 255, 0.80);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.ow-rev-note-empty,
.ow-rev-draft-box {
  padding: 14px 16px;
  border-radius: 12px;
  background: rgba(0, 0, 0, 0.22);
  border: 1px dashed rgba(255, 255, 255, 0.12);
  font-size: 13px;
  color: rgba(255, 255, 255, 0.68);
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.ow-rev-draft-box strong {
  color: #ffffff;
}

.ow-rev-more-hint {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.45);
  padding-left: 2px;
}

/* Refined Empty State */
.ow-rev-empty {
  padding: 72px 24px;
  border-radius: 22px;
  background: linear-gradient(166deg, rgba(30, 32, 40, 0.78) 0%, rgba(19, 20, 26, 0.86) 100%);
  border: 1px solid rgba(255, 255, 255, 0.10);
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 10px;
}

.ow-rev-empty-orb {
  width: 56px;
  height: 56px;
  border-radius: 50%;
  background: linear-gradient(145deg, rgba(52, 211, 153, 0.18), rgba(248, 196, 86, 0.12));
  border: 1px solid rgba(110, 231, 183, 0.34);
  color: #6ee7b7;
  display: grid;
  place-items: center;
  margin-bottom: 4px;
  box-shadow: 0 0 28px rgba(52, 211, 153, 0.16);
}

.ow-rev-empty-orb svg {
  width: 24px;
  height: 24px;
}

.ow-rev-empty strong {
  font-size: 16px;
  color: #ffffff;
}

.ow-rev-empty p {
  margin: 0;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.56);
}

.ow-rev-empty-actions {
  margin-top: 8px;
}

.ow-rev-ghost-btn {
  height: 36px;
  padding: 0 16px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 255, 255, 0.18) !important;
  background: rgba(255, 255, 255, 0.06) !important;
  color: #ffffff !important;
  font-size: 12.5px;
  cursor: pointer;
}

@media (max-width: 960px) {
  .ow-rev-bar {
    border-radius: 20px;
    padding: 12px 16px;
  }
  .ow-rev-card {
    grid-template-columns: 1fr;
  }
  .ow-rev-card-left {
    border-right: 0;
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  }
}

/* ==========================================================================
   Owner Approval Progress Page — 3D Spatial Pipeline & Interactive Tilt Cards
   ========================================================================== */
.ow-prog-backdrop {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background: radial-gradient(circle at 18% 12%, #201a14 0%, #101218 48%, #090a0e 100%);
  overflow: hidden;
}

.ow-prog-aurora-l {
  position: absolute;
  left: -10%;
  top: -12%;
  width: 55vw;
  height: 54vh;
  background: radial-gradient(ellipse at center, rgba(245, 166, 35, 0.16) 0%, rgba(245, 166, 35, 0.03) 48%, transparent 74%);
  filter: blur(44px);
}

.ow-prog-aurora-r {
  position: absolute;
  right: -8%;
  bottom: -10%;
  width: 54vw;
  height: 54vh;
  background: radial-gradient(ellipse at center, rgba(52, 211, 153, 0.12) 0%, rgba(52, 211, 153, 0.02) 46%, transparent 72%);
  filter: blur(50px);
}

/* Subtle 3D Perspective Architectural Floor Grid */
.ow-prog-3d-floor {
  position: absolute;
  left: -20%;
  right: -20%;
  bottom: -18%;
  height: 58vh;
  opacity: 0.14;
  background-image:
    linear-gradient(rgba(248, 196, 86, 0.28) 1px, transparent 1px),
    linear-gradient(90deg, rgba(248, 196, 86, 0.28) 1px, transparent 1px);
  background-size: 56px 56px;
  transform: perspective(680px) rotateX(68deg);
  transform-origin: center bottom;
  mask-image: linear-gradient(180deg, transparent 0%, rgba(0, 0, 0, 0.85) 55%, transparent 100%);
}

.ow-prog-page {
  position: relative;
  z-index: 2;
  width: 100%;
  max-width: 1288px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
  color: #f4f5f7;
  font-family: "Inter", "PingFang SC", "Microsoft YaHei UI", -apple-system, sans-serif;
}

/* Unified Control Bar (1288px Locked) */
.ow-prog-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  min-height: 56px;
  padding: 8px 14px 8px 18px;
  border-radius: 999px;
  background: linear-gradient(180deg, rgba(30, 32, 40, 0.84) 0%, rgba(20, 22, 28, 0.90) 100%);
  border: 1px solid rgba(255, 255, 255, 0.11);
  box-shadow: 0 18px 40px -16px rgba(0, 0, 0, 0.52), inset 0 1px 0 rgba(255, 255, 255, 0.09);
  backdrop-filter: blur(20px);
  flex-wrap: wrap;
}

.ow-prog-bar-left {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.ow-prog-live-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 11px;
  border-radius: 999px;
  background: rgba(52, 211, 153, 0.13);
  border: 1px solid rgba(52, 211, 153, 0.30);
  color: #6ee7b7;
  font-size: 12px;
  font-weight: 700;
}

.ow-prog-live-pill i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #34d399;
  box-shadow: 0 0 8px rgba(52, 211, 153, 0.9);
}

.ow-prog-total {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.68);
}

.ow-prog-total strong {
  color: #ffffff;
  font-weight: 750;
}

.ow-prog-filter-tag {
  padding: 4px 10px !important;
  border-radius: 999px !important;
  background: rgba(248, 196, 86, 0.16) !important;
  border: 1px solid rgba(248, 196, 86, 0.36) !important;
  color: #ffe2a4 !important;
  font-size: 12px;
  cursor: pointer;
}

.ow-prog-bar-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.ow-prog-sign-pill {
  height: 36px;
  padding: 0 15px !important;
  border-radius: 999px !important;
  border: 1px solid rgba(255, 228, 168, 0.45) !important;
  background: linear-gradient(135deg, #f8bc50 0%, #e08d16 100%) !important;
  color: #161006 !important;
  font-size: 12.5px;
  font-weight: 750;
  display: inline-flex !important;
  align-items: center;
  gap: 7px;
  cursor: pointer;
  box-shadow: 0 8px 22px -8px rgba(245, 154, 8, 0.56);
  transition: transform 0.18s, filter 0.18s;
}

.ow-prog-sign-pill:hover {
  transform: translateY(-1px);
  filter: brightness(1.06);
}

.ow-sign-pulse {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #161006;
}

/* 3D Animated 4-Stage Luminous Pipeline Ribbon */
.ow-pipe-ribbon {
  display: grid;
  grid-template-columns: 1fr 40px 1fr 40px 1fr 40px 1fr;
  align-items: center;
  padding: 14px 18px;
  border-radius: 20px;
  background: linear-gradient(166deg, rgba(28, 30, 38, 0.84) 0%, rgba(18, 19, 25, 0.90) 100%);
  border: 1px solid rgba(255, 255, 255, 0.10);
  box-shadow: 0 22px 48px -20px rgba(0, 0, 0, 0.60), inset 0 1px 0 rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(18px);
}

.ow-pipe-node {
  display: flex !important;
  align-items: center;
  gap: 12px;
  padding: 10px 14px !important;
  border-radius: 14px !important;
  background: rgba(255, 255, 255, 0.03) !important;
  border: 1px solid rgba(255, 255, 255, 0.07) !important;
  color: #f4f5f7 !important;
  text-align: left;
  cursor: pointer;
  transition: transform 0.22s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.22s, background 0.22s, box-shadow 0.22s;
}

.ow-pipe-node:hover,
.ow-pipe-node.focused {
  transform: translateY(-2px);
  background: rgba(255, 255, 255, 0.065) !important;
  border-color: rgba(248, 196, 86, 0.38) !important;
  box-shadow: 0 12px 26px -12px rgba(0, 0, 0, 0.6);
}

.ow-pipe-orb {
  flex: none;
  width: 38px;
  height: 38px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  font-size: 12px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.tone-amber .ow-pipe-orb {
  background: linear-gradient(145deg, rgba(245, 166, 35, 0.24), rgba(245, 166, 35, 0.06));
  border: 1px solid rgba(248, 196, 86, 0.42);
  color: #fcd388;
  box-shadow: 0 0 16px rgba(245, 166, 35, 0.22);
}

.tone-slate .ow-pipe-orb {
  background: linear-gradient(145deg, rgba(148, 163, 184, 0.20), rgba(148, 163, 184, 0.06));
  border: 1px solid rgba(203, 213, 225, 0.28);
  color: #e2e8f0;
}

.tone-gold .ow-pipe-orb {
  background: linear-gradient(145deg, #f8bc50, #d98212);
  border: 1px solid rgba(255, 232, 184, 0.55);
  color: #161006;
  box-shadow: 0 0 18px rgba(245, 166, 35, 0.36);
}

.tone-emerald .ow-pipe-orb {
  background: linear-gradient(145deg, rgba(52, 211, 153, 0.22), rgba(52, 211, 153, 0.06));
  border: 1px solid rgba(52, 211, 153, 0.38);
  color: #6ee7b7;
  box-shadow: 0 0 16px rgba(52, 211, 153, 0.20);
}

.ow-pipe-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.ow-pipe-copy small {
  font-size: 10px;
  letter-spacing: 0.08em;
  color: rgba(255, 255, 255, 0.44);
  font-weight: 700;
}

.ow-pipe-copy strong {
  font-size: 13.5px;
  font-weight: 750;
  color: #ffffff;
  white-space: nowrap;
}

.ow-pipe-num {
  margin-left: auto;
  font-size: 22px;
  font-weight: 800;
  color: #ffffff;
  font-variant-numeric: tabular-nums;
}

/* Flowing Light Pulse Beam Between Pipeline Nodes */
.ow-pipe-beam {
  position: relative;
  height: 2px;
  margin: 0 4px;
  background: rgba(255, 255, 255, 0.10);
  overflow: hidden;
  border-radius: 999px;
}

.ow-pipe-beam span {
  position: absolute;
  top: 0;
  left: -40%;
  width: 45%;
  height: 100%;
  background: linear-gradient(90deg, transparent, #f8c456, transparent);
  animation: pipeFlow 2.6s linear infinite;
}

@keyframes pipeFlow {
  0% { left: -45%; }
  100% { left: 105%; }
}

/* Equal-Height 3-Column Glass Kanban Board */
.ow-prog-board {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 18px;
  align-items: stretch;
}

.ow-prog-lane {
  height: clamp(460px, 58vh, 560px);
  border-radius: 20px;
  background: linear-gradient(170deg, rgba(28, 30, 38, 0.80) 0%, rgba(17, 18, 24, 0.88) 100%);
  border: 1px solid rgba(255, 255, 255, 0.10);
  box-shadow: 0 24px 52px -22px rgba(0, 0, 0, 0.60), inset 0 1px 0 rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(18px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  transition: opacity 0.25s, transform 0.25s, border-color 0.25s;
}

.ow-prog-lane.dimmed {
  opacity: 0.42;
}

.ow-lane-head {
  padding: 15px 18px 13px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.ow-lane-title {
  display: flex;
  align-items: center;
  gap: 9px;
}

.ow-lane-title h2 {
  margin: 0;
  font-size: 14.5px;
  font-weight: 750;
  color: #ffffff;
}

.ow-lane-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.ow-lane-dot.revision {
  background: #f59e0b;
  box-shadow: 0 0 10px rgba(245, 158, 11, 0.8);
}

.ow-lane-dot.pending {
  background: #94a3b8;
  box-shadow: 0 0 8px rgba(148, 163, 184, 0.6);
}

.ow-lane-dot.cleared {
  background: #34d399;
  box-shadow: 0 0 10px rgba(52, 211, 153, 0.8);
}

.ow-lane-count {
  min-width: 24px;
  height: 22px;
  padding: 0 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.86);
  font-size: 12px;
  font-weight: 750;
  display: inline-grid;
  place-items: center;
  font-variant-numeric: tabular-nums;
}

.ow-lane-scroll {
  display: block !important;
  flex: 1 1 0;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 14px;
  scrollbar-width: thin;
  scrollbar-color: rgba(255, 255, 255, 0.16) transparent;
}

/* Tactile 3D Tilt Contract Card (Block Flow = Physically Impossible to Squish!) */
.ow-3d-card {
  position: relative;
  display: block;
  margin-bottom: 12px;
  padding: 16px 18px 14px;
  border-radius: 16px;
  background: linear-gradient(158deg, rgba(34, 37, 47, 0.90) 0%, rgba(18, 20, 26, 0.96) 100%);
  border: 1px solid rgba(255, 255, 255, 0.09);
  box-shadow: 0 14px 28px -14px rgba(0, 0, 0, 0.68), inset 0 1px 0 rgba(255, 255, 255, 0.10);
  cursor: pointer;
  overflow: hidden;
  transform-style: preserve-3d;
  will-change: transform;
  transition: transform 0.18s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.2s, box-shadow 0.2s;
}

.ow-3d-card:last-child {
  margin-bottom: 0;
}

.ow-3d-card::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0.85;
}

.ow-3d-card.lane-revision::before {
  background: radial-gradient(circle at 12% 10%, rgba(245, 166, 35, 0.14) 0%, transparent 56%);
}

.ow-3d-card.lane-cleared::before {
  background: radial-gradient(circle at 12% 10%, rgba(52, 211, 153, 0.12) 0%, transparent 56%);
}

.ow-3d-card.st-approved::before {
  background: radial-gradient(circle at 12% 10%, rgba(248, 196, 86, 0.16) 0%, transparent 56%);
}

.ow-3d-card:hover {
  border-color: rgba(248, 196, 86, 0.44);
  box-shadow: 0 20px 38px -14px rgba(0, 0, 0, 0.80), 0 0 24px -8px rgba(245, 166, 35, 0.26), inset 0 1px 0 rgba(255, 232, 184, 0.22);
}

.ow-3d-glare {
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: var(--glare-op, 0);
  background: radial-gradient(240px circle at var(--mx, 50%) var(--my, 50%), rgba(248, 196, 86, 0.18), transparent 65%);
  transition: opacity 0.25s ease;
}

.ow-3d-top {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 11px;
}

.ow-3d-badges {
  display: flex;
  align-items: center;
  gap: 7px;
}

.ow-3d-arrow {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.10);
  color: rgba(255, 255, 255, 0.62);
  font-size: 13px;
  display: inline-grid;
  place-items: center;
  transition: background 0.18s, border-color 0.18s, color 0.18s, transform 0.18s;
}

.ow-3d-card:hover .ow-3d-arrow {
  background: rgba(245, 166, 35, 0.20);
  border-color: rgba(248, 196, 86, 0.50);
  color: #ffe2a4;
  transform: translateX(2px);
}

.ow-3d-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}

.ow-3d-status i {
  width: 5.5px;
  height: 5.5px;
  border-radius: 50%;
}

.ow-3d-status.revision {
  background: rgba(245, 166, 35, 0.16);
  border: 1px solid rgba(248, 196, 86, 0.32);
  color: #fcd388;
}

.ow-3d-status.revision i {
  background: #f59e0b;
}

.ow-3d-status.pending {
  background: rgba(148, 163, 184, 0.14);
  border: 1px solid rgba(148, 163, 184, 0.30);
  color: #cbd5e1;
}

.ow-3d-status.pending i {
  background: #94a3b8;
}

.ow-3d-status.cleared {
  background: rgba(52, 211, 153, 0.14);
  border: 1px solid rgba(52, 211, 153, 0.30);
  color: #6ee7b7;
}

.ow-3d-status.cleared i {
  background: #34d399;
}

.ow-3d-card.st-approved .ow-3d-status {
  background: rgba(245, 166, 35, 0.16);
  border-color: rgba(248, 196, 86, 0.36);
  color: #ffe2a4;
}

.ow-3d-card.st-approved .ow-3d-status i {
  background: #f5b444;
}

.ow-3d-ver {
  padding: 2px 7px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.78);
  font-size: 11px;
  font-weight: 700;
}

.ow-3d-title {
  margin: 0 0 4px;
  font-size: 15px;
  font-weight: 750;
  line-height: 1.38;
  color: #ffffff;
}

.ow-3d-party {
  margin: 0 0 12px;
  font-size: 12.5px;
  color: rgba(255, 255, 255, 0.56);
}

/* Mini 5-Step Lifecycle Progress Bar inside Card */
.ow-3d-progress {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 11px;
}

.ow-3d-steps {
  flex: 1;
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 4px;
}

.ow-3d-step-num {
  font-size: 11px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.48);
  font-variant-numeric: tabular-nums;
}

.ow-step-seg {
  height: 4px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.10);
}

.ow-step-seg.done {
  background: linear-gradient(90deg, #10b981, #34d399);
}

.ow-step-seg.curr {
  background: linear-gradient(90deg, #34d399, #6ee7b7);
  box-shadow: 0 0 8px rgba(52, 211, 153, 0.7);
}

.ow-step-seg.curr.amber {
  background: linear-gradient(90deg, #f59e0b, #fcd388);
  box-shadow: 0 0 8px rgba(245, 166, 35, 0.8);
}

.ow-step-seg.curr.gold {
  background: linear-gradient(90deg, #f8bc50, #ffe2a4);
  box-shadow: 0 0 8px rgba(248, 196, 86, 0.8);
}

.ow-3d-foot {
  position: relative;
  z-index: 1;
  padding-top: 9px;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.ow-3d-foot small {
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.46);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Animated Radar Empty State inside Lane */
.ow-lane-empty {
  flex: 1;
  padding: 28px 20px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 8px;
}

.ow-empty-radar {
  position: relative;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.56);
  display: grid;
  place-items: center;
  margin-bottom: 4px;
}

.ow-empty-radar span {
  position: absolute;
  inset: -8px;
  border-radius: 50%;
  border: 1px solid rgba(248, 196, 86, 0.18);
  animation: radarPulse 3s ease-in-out infinite;
}

@keyframes radarPulse {
  0%, 100% { transform: scale(1); opacity: 0.65; }
  50% { transform: scale(1.12); opacity: 0.15; }
}

.ow-lane-empty strong {
  font-size: 13.5px;
  color: rgba(255, 255, 255, 0.82);
}

.ow-lane-empty p {
  margin: 0;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.44);
}

/* Live Activity Ticker Bar at Bottom */
.ow-prog-ticker {
  border-radius: 16px;
  background: linear-gradient(180deg, rgba(28, 30, 38, 0.84) 0%, rgba(19, 20, 26, 0.90) 100%);
  border: 1px solid rgba(255, 255, 255, 0.10);
  overflow: hidden;
}

.ow-prog-ticker > summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 13px 20px;
  cursor: pointer;
  list-style: none;
}

.ow-prog-ticker > summary::-webkit-details-marker {
  display: none;
}

.ow-ticker-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  font-size: 13px;
}

.ow-ticker-dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #f5a623;
  box-shadow: 0 0 8px rgba(245, 166, 35, 0.8);
}

.ow-ticker-left strong {
  flex: none;
  color: #ffffff;
}

.ow-ticker-preview {
  color: rgba(255, 255, 255, 0.56);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ow-prog-ticker > summary small {
  flex: none;
  font-size: 12px;
  color: #fcd388;
  font-weight: 600;
}

.ow-ticker-list {
  margin: 0;
  padding: 6px 20px 14px;
  list-style: none;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  display: grid;
  gap: 6px;
}

.ow-ticker-list li {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 8px 12px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.03);
  font-size: 12.5px;
  cursor: pointer;
  transition: background 0.15s;
}

.ow-ticker-list li:hover {
  background: rgba(248, 196, 86, 0.10);
}

.ow-ticker-list time {
  color: rgba(255, 255, 255, 0.44);
  font-variant-numeric: tabular-nums;
  width: 96px;
  flex-shrink: 0;
}

.ow-ticker-ev {
  color: #fcd388;
  font-weight: 650;
  width: 116px;
  flex-shrink: 0;
}

.ow-ticker-ct {
  flex: 1;
  color: rgba(255, 255, 255, 0.86);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ow-ticker-go {
  color: rgba(255, 255, 255, 0.50);
  font-size: 12px;
}

/* ==========================================================================
   BoardUI Split-Cell Pipeline Strip & Project Board Kanban Refinement
   ========================================================================== */
.bu-pipe-strip {
  display: grid !important;
  grid-template-columns: repeat(4, minmax(0, 1fr)) !important;
  gap: 12px !important;
  padding: 0 !important;
  border-radius: 0;
  overflow: visible;
  background: transparent;
  border: 0;
  box-shadow: none;
}
.bu-pipe-strip .ow-pipe-node {
  border-radius: 14px !important;
  padding: 16px 18px !important;
  display: flex !important;
  flex-direction: column !important;
  align-items: stretch !important;
  justify-content: space-between !important;
  gap: 10px !important;
  text-align: left;
  transform: none !important;
  cursor: pointer;
}
.bu-pipe-strip .ow-pipe-node.focused {
  border-color: rgba(var(--fx-glow-rgb, 245, 201, 115), 0.52) !important;
}
.bu-kpi-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.bu-kpi-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.62);
}
.bu-kpi-pct {
  font: 600 11.5px/1 ui-monospace, Consolas, monospace;
  color: rgba(255, 255, 255, 0.38);
}
.bu-pipe-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
}
.bu-pipe-dot.amber { background: #fb923c; }
.bu-pipe-dot.slate { background: #94a3b8; }
.bu-pipe-dot.gold { background: #f5b038; }
.bu-pipe-dot.emerald { background: #34d399; }
.bu-kpi-val {
  display: flex;
  align-items: baseline;
  gap: 5px;
}
.bu-kpi-val b {
  font: 700 26px/1 ui-monospace, Consolas, monospace;
  font-variant-numeric: tabular-nums;
  color: #ffffff;
}
.bu-kpi-val small {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.42);
}
.bu-kpi-track {
  height: 3px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.06);
  overflow: hidden;
}
.bu-kpi-track i {
  display: block;
  height: 100%;
  border-radius: 999px;
}
.bu-kpi-track i.amber { background: #fb923c; }
.bu-kpi-track i.slate { background: #94a3b8; }
.bu-kpi-track i.gold { background: #f5b038; }
.bu-kpi-track i.emerald { background: #34d399; }

.ow-prog-lane {
  background: #0e1014 !important;
  border: 1px solid rgba(255, 255, 255, 0.075) !important;
  border-radius: 16px !important;
  box-shadow: none !important;
}
.bu-kanban-card {
  background: #15171d !important;
  border: 1px solid rgba(255, 255, 255, 0.075) !important;
  border-radius: 12px !important;
  box-shadow: none !important;
  transform: none !important;
  transition: border-color 0.16s ease, background 0.16s ease !important;
}
.bu-kanban-card:hover {
  transform: none !important;
  background: #191b22 !important;
  border-color: rgba(245, 184, 78, 0.34) !important;
}

@media (max-width: 1080px) {
  .bu-pipe-strip {
    grid-template-columns: repeat(2, 1fr) !important;
  }
  .ow-prog-board {
    grid-template-columns: 1fr;
  }
  .ow-prog-lane {
    height: auto;
    max-height: 460px;
  }
}
</style>
