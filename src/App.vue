<script setup lang="ts">
import {serviceMessage} from "./serviceMessage"
import {computed, nextTick, onMounted, onUnmounted, ref} from 'vue'
import {locale} from './i18n'
import type {Job, Analysis, Clause, Contract, ContractSkill, InputAlert, OwnerSection, Role, SkillUsed, SourceFileMeta, WorkItem} from './types'
import AgentChat from './AgentChat.vue'
import ApprovalDesk from './ApprovalDesk.vue'
import ApprovalCase from './ApprovalCase.vue'
import ApprovalRecord from './ApprovalRecord.vue'
import OwnerWorkbench from './OwnerWorkbench.vue'
import PolicySources from './PolicySources.vue'
import PolicyLibrary from './PolicyLibrary.vue'
import LegalRetrospective from './LegalRetrospective.vue'
import LoginPortal from './LoginPortal.vue'
import type {PolicySource} from './types'
import LegalInbox from './LegalInbox.vue'
import ContractLedger from './ContractLedger.vue'
import './legal-register.css'
import './review-materials.css'
import './contract-folio.css'
import LiveJob from './LiveJob.vue'
import {streamRequest} from './streamRequest'
import LegalCase from './LegalCase.vue'
import ReturnComparison from './ReturnComparison.vue'
import IntakeComposer from './IntakeComposer.vue'
import TwilightBackdrop from './TwilightBackdrop.vue'
import DraftReview, { type PlaceholderFocus } from './DraftReview.vue'
import BrandLogo from './BrandLogo.vue'
import ModelSettings from './ModelSettings.vue'
import ContractProgress from './ContractProgress.vue'
import SigningRegister from './SigningRegister.vue'
import FulfillmentDesk from './FulfillmentDesk.vue'
import FulfillmentCase from './FulfillmentCase.vue'
import DeskIcon from './DeskIcon.vue'
import ContractDraftEditor from './ContractDraftEditor.vue'
import ExternalCompare from './ExternalCompare.vue'
import CommandPalette from './CommandPalette.vue'
import LocaleToggle from './LocaleToggle.vue'
import './fulfillment.css'

const roles: Record<Role, string> = {owner:'业务经办人', reviewer:'法务审查', approver:'合同审批', operator:'履约负责人'}
const status: Record<string, string> = {draft:'草拟中',returned:'待修订',review:'待法务审查',approval:'待审批',approved:'待登记签署',signed:'履约中',archived:'已归档',voided:'已作废'}
const taskStatus: Record<string,string> = {candidate:'待确认',blocked:'条件未满足',ready:'待办理',active:'待办理',overdue:'已逾期',done:'已完成'}
const runStatus: Record<string,string> = {waiting:'待法务确认',ready:'待经办人采纳',accepted:'已采纳',rejected:'已驳回',stale:'版本已失效',failed:'执行失败'}
const modeName: Record<string,string> = {demo:'模拟查证',fixed:'固定修订',harness:'智能体查证'}
type Account = {id:string; username:string; name:string; org:string; role:Role}
const user = ref<Account|null>(null)
const localRoles=ref(false)
const loginForm = ref({username:'',password:''})
const setupAvailable = ref(false)
const setupForm = ref({org:'',password:''})
const newAccounts = ref<{username:string;name:string;password:string}[]>([])
const colleagues = ref<Omit<Account,'org'>[]>([])
const assigned = ref<Partial<Record<Role,string>>>({})
const brief=ref('')
const ourRole=ref('')
const skillId=ref('')
const skills=ref<ContractSkill[]>([])
const tasks = ref<WorkItem[]>([])
const jobs = ref<Job[]>([])
const role = computed<Role>(()=>user.value?.role||'owner')
const page = ref('overview')
const ownerSection=ref<OwnerSection>('review')
const ownerFilter=ref('')
const roleDesk:Record<Role,{title:string;todo:string;intro:string}> = {
  owner:{title:'经办人工作台',todo:'我的合同办理',intro:'发起合同，处理审查退回，跟进审批和签署。'},
  reviewer:{title:'法务工作台',todo:'法务审查队列',intro:'核对 AI 预审与原文证据，复核合同或确认修订口径。'},
  approver:{title:'审批人工作台',todo:'待决策合同',intro:'核对送审版本、关键商业条款和法务意见。'},
  operator:{title:'履约负责人工作台',todo:'签后执行队列',intro:'从签署版本核对候选义务，跟踪交付、验收和付款。'},
}
const jobNames:Record<string,string>={review:'AI 审查',revision:'Agent 修订',approval:'AI 审批摘要',obligations:'Agent 履约提取'}
const jobStates:Record<string,string>={queued:'已入队',running:'处理中',done:'待人工查看',failed:'未完成',stale:'已结束当前阶段'}
const assigneeRoles:Role[]=['reviewer','approver','operator']
const showAssignees=computed(()=>!localRoles.value||assigneeRoles.some(key=>!assigned.value[key]))
let timer:number|undefined
const preferredContract = ref<{id:string;version?:number;task?:'review'}|null>(null)
const online = ref(false)
const activeAiLabel = ref('DeepSeek')
const list = ref<Contract[]>([])
const detail = ref<Contract|null>(null)
const types = ref<Record<string,{name:string; fields:string[]; checks:string[]}>>({})
const search = ref('')
const kind = ref('')
const filter = ref('')
const busy = ref(false)
const draftPreview=ref('')
const error = ref('')
const notice = ref('')
const loading = ref(true)
const tab = ref('body')
const pickedVersion = ref(1)
const decisionIndex = ref(-1)
const viewingRecord = computed(()=>role.value==='approver' && page.value==='decisions')
const selectedClause = ref('')
const feedback = ref('')
const returnReasons=['验收条件不明确','付款条件不明确','交付范围或期限不明确','正文与附件约定冲突','权责约定不明确','关键商业条件缺失']
const selectedRun = ref('')
const currentReview = computed(() => detail.value?.reviews.filter(x=>x.version===version.value?.number).at(-1))
const revisions = computed(() => detail.value?.runs.filter(x=>x.purpose!=='assessment')||[])
const activeRun = computed(() => revisions.value.find(x=>x.id===selectedRun.value) || revisions.value.at(-1))
const assessments = computed(() => detail.value?.runs.filter(x=>x.purpose==='assessment'&&x.version===version.value?.number).slice().reverse()||[])
const version = computed(() => detail.value?.versions.at(-1))
const shownVersion = computed(() => detail.value?.versions.find(x=>x.number===pickedVersion.value) || version.value)
const originalClause = computed(() => detail.value?.versions.find(v=>v.number===activeRun.value?.version)?.clauses.find(x=>x.id===activeRun.value?.clause))
const analysis = ref<Analysis|null>(null)
type DraftCandidate = {
  attachment_citations?:{id:string;heading:string;quote:string}[]
  policy_sources?:PolicySource[]
  skill_used?:SkillUsed|null
  title:string;party:string;kind:string;our_role?:string;deal_context?:string
  source_file?:SourceFileMeta|null;input_alerts?:InputAlert[]
  clauses:Clause[];attachments:Clause[];missing:string[]
}
type DraftTask = {
  id:string
  seq:number
  label:string
  method:'upload'|'ai'
  brief:string
  ourRole:string
  skillId:string
  sourceFile?:File
  attachments:File[]
  status:'idle'|'generating'|'ready'|'submitting'|'error'
  preview:string
  error:string
  candidate:DraftCandidate|null
  draftReviewing:boolean
  carryMissing:boolean
  submissionId:string
}
function nextDraftSeq(existing: DraftTask[] = []): number {
  const used = new Set(existing.map(t => t.seq))
  let n = 1
  while (used.has(n)) n++
  return n
}
function makeDraftTask(method:'upload'|'ai'='ai', existing: DraftTask[] = []):DraftTask {
  const seq = nextDraftSeq(existing)
  return {
    id: crypto.randomUUID(),
    seq,
    label: `起草任务 ${seq}`,
    method,
    brief: '',
    ourRole: '',
    skillId: '',
    sourceFile: undefined,
    attachments: [],
    status: 'idle',
    preview: '',
    error: '',
    candidate: null,
    draftReviewing: false,
    carryMissing: false,
    submissionId: '',
  }
}
const draftTasks = ref<DraftTask[]>([makeDraftTask('ai')])
const activeDraftId = ref<string>(draftTasks.value[0].id)
const draftSidebarOpen = ref(true)
const activeDraftTask = computed<DraftTask>(() => draftTasks.value.find(t => t.id === activeDraftId.value) ?? draftTasks.value[0])
const hasGeneratingDraft = computed(() => draftTasks.value.some(t => t.status === 'generating'))

function createDraftTask(method:'upload'|'ai'='ai') {
  const next = makeDraftTask(method, draftTasks.value)
  draftTasks.value.push(next)
  activeDraftId.value = next.id
}
function closeDraftTask(id:string) {
  if (draftTasks.value.length <= 1) {
    const fresh = makeDraftTask('ai', [])
    draftTasks.value = [fresh]
    activeDraftId.value = fresh.id
    return
  }
  const idx = draftTasks.value.findIndex(t => t.id === id)
  draftTasks.value = draftTasks.value.filter(t => t.id !== id)
  if (activeDraftId.value === id) {
    activeDraftId.value = draftTasks.value[Math.max(0, idx - 1)].id
  }
}
function draftTaskTitle(t:DraftTask) {
  if (t.candidate?.title) return t.candidate.title
  if (t.brief.trim()) return t.brief.trim().slice(0, 14) + (t.brief.trim().length > 14 ? '…' : '')
  if (t.sourceFile?.name) return t.sourceFile.name.slice(0, 14)
  return t.label
}

const createMethod=ref<'upload'|'ai'>('ai')
const policySeed=ref<{title:string;section:string;body:string;applicability:string}|null>(null)
const draftPaperMode=ref(true)
const draftFocusReader=ref(false)
const draftSplitPx=ref(440)
const draftDragging=ref(false)
const recentlyUpdatedClauseId=ref('')
let updatedFlashTimer: ReturnType<typeof setTimeout> | null = null
const draftControllers = new Map<string, AbortController>()
const draftPlaceholderFocus=ref<PlaceholderFocus|null>(null)
let placeholderNonce = 1

function startDraftResize(e: PointerEvent) {
  e.preventDefault()
  draftDragging.value = true
  const startX = e.clientX
  const startW = draftSplitPx.value
  const onMove = (ev: PointerEvent) => {
    const next = Math.min(640, Math.max(320, startW + (ev.clientX - startX)))
    draftSplitPx.value = Math.round(next)
  }
  const onUp = () => {
    draftDragging.value = false
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
  }
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}

function focusDraftClause(clauseId: string) {
  nextTick(() => {
    const el = document.querySelector(`[data-draft-clause-id="${clauseId}"]`)
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  })
}

function locateMissingItem(issue: string) {
  const clauses = activeDraftTask.value.candidate?.clauses || []
  const hit =
    clauses.find(c => issue.includes(`第${c.id}条`) || issue.includes(`第 ${c.id} 条`) || (c.heading && issue.includes(c.heading))) ||
    clauses.find(c => /【[^】]*(?:待确认|待核实|待填写|待补充)[^】]*】|\[TBD\]/i.test(c.text))
  if (!hit) return
  const m = hit.text.match(/【[^】]*(?:待确认|待核实|待填写|待补充)[^】]*】|\[TBD\]/i)
  inspectPlaceholderGuidance(hit, m?.[0] || '【待确认】', sentenceForPlaceholder(hit.text, m?.[0] || ''))
  focusDraftClause(hit.id)
}

function stopDraftGeneration() {
  const task = activeDraftTask.value
  const ctrl = draftControllers.get(task.id)
  if (ctrl) {
    ctrl.abort()
    draftControllers.delete(task.id)
  }
  task.status = 'idle'
  task.preview = ''
  task.error = locale.value === 'en' ? 'Drafting stopped. You can refine your prompt or click Retry.' : '已停止生成，可补充需求后点击重试。'
}

function inspectPlaceholderGuidance(clause: Clause, placeholder: string, sentence: string) {
  const head = `${clause.heading} ${placeholder}`
  const ctx = `${clause.heading} ${sentence} ${placeholder}`
  let whatToFill = `补齐「${clause.heading}」中的具体商业约定`
  let requirement = '需填写双方真实确认的具体事实或数值，避免使用“尽快”“另行协商”等模糊措辞。'

  if (/知识产权|权属|授权|许可|既有素材|通用工具|侵权/.test(head) || /知识产权|使用许可|既有素材/.test(sentence)) {
    whatToFill = '定制成果权属边界及既有素材/通用工具的授权使用范围（地域、期限、商用及转授权限制）'
    requirement = '须明确区分项目定制成果归属与既有工具许可范围，确保甲方正常商用交付成果不构成侵权。'
  } else if (/保密/.test(head)) {
    whatToFill = '保密期限（如合同终止后 2–3 年）及资料返还/销毁时限'
    requirement = '应同时明确除外情形（已公开/合法第三方/司法要求）与终止后销毁证明义务。'
  } else if (/账户|账号|开户行|银行|收款|付款方式/.test(ctx)) {
    whatToFill = '收款账户户名、开户银行全称及银行账号'
    requirement = '户名须与签约相对方名称严格一致；如为个人劳务，请核对实名银行卡及个税代扣口径。'
  } else if (/身份证|统一社会信用代码|住所|地址|联系方式|送达|电话|邮箱/.test(ctx)) {
    whatToFill = '主体证件号/信用代码、有效送达地址及常用联系方式'
    requirement = '须与营业执照或身份证一致，确保法律文书及变更通知能够有效送达。'
  } else if (/期限|起止|日期|前完成|节点|工作日|时间/.test(ctx)) {
    whatToFill = '具体的起止年月日、交付节点日期或明确的天数周期'
    requirement = '建议使用明确公历日期（如 2026年X月X日）或明确触发事件后的工作日天数。'
  } else if (/交付|成果|清单|格式|源文件|范围|附件|验收/.test(ctx)) {
    whatToFill = '具体交付物清单、文件格式/规格及书面验收标准'
    requirement = '需写清可核验的量化交付标准与书面验收确认方式，避免“逾期默认验收通过”。'
  } else if (/保险|意外|安全/.test(ctx)) {
    whatToFill = '商业意外伤害保险的投保方、最低保额及安全责任划分'
    requirement = '涉及现场或外部劳务作业时，建议明确由劳务方或甲方购买商业意外险并留存保单。'
  } else if (/违约|赔偿|解除|争议|管辖|法院|仲裁/.test(ctx)) {
    whatToFill = '违约金计算比例/上限、合同解除条件及争议管辖机构'
    requirement = '违约金建议设合理上限（如不超过合同总额 20%）；管辖写明具体人民法院或仲裁委员会全称。'
  } else if (/税率|发票|金额|价格|费用/.test(ctx)) {
    whatToFill = '含税口径、增值税发票类型及具体税率/金额'
    requirement = '金额须同时核对阿拉伯数字与中文大写一致，明确收票作为付款前提条件。'
  }

  const missing = activeDraftTask.value.candidate?.missing || []
  const matchedIssue =
    missing.find(m => m.includes(clause.heading) || m.includes(`第${clause.id}条`) || m.includes(`第 ${clause.id} 条`)) || ''

  draftPlaceholderFocus.value = {
    clauseId: clause.id,
    heading: clause.heading,
    placeholder,
    sentence: sentence.trim().slice(0, 120),
    whatToFill,
    requirement,
    matchedIssue,
    nonce: placeholderNonce++,
  }
}

function splitPlaceholders(text:string){
  return text.split(/(【[^】]*(?:待确认|待核实|待填写|待补充)[^】]*】)/g).filter(Boolean).map(part=>({
    text:part,
    mark:/^【[^】]*(?:待确认|待核实|待填写|待补充)[^】]*】$/.test(part),
  }))
}

function sentenceForPlaceholder(fullText: string, placeholder: string) {
  const lines = fullText.split(/\n+/)
  for (const line of lines) {
    if (line.includes(placeholder)) return line
  }
  return fullText.slice(0, 100)
}
const ownerNav:{id:'intake'|OwnerSection;name:string}[]=[
  {id:'intake',name:'AI 合同起草'},
  {id:'review',name:'合同审查与修改'},
  {id:'progress',name:'查看审批进度'},
  {id:'signing',name:'签署登记'},
]
const approverNav = [{id:'overview',name:'待我审批'},{id:'decisions',name:'审批与签署记录'},{id:'ledger',name:'审批台账'}]
const reviewerNav = [{id:'overview',name:'审查待办'},{id:'retrospective',name:'复盘与风控'},{id:'ledger',name:'合同台账'},{id:'policies',name:'公司制度库'}]
const nav = [
  {id:'overview',name:'履约工作台',icon:'clock'},
  {id:'fulfillment',name:'履约任务台账',icon:'fulfillment'},
  {id:'archives',name:'合同归档库',icon:'archive'},
]
const editingDraft = ref(false)
const ownerBodyDrawer = ref<'' | 'context' | 'rules' | 'missing'>('')
const detailTabs = computed(() => {
  const d = detail.value
  if (!d) return []
  const items: {id: string; label: string}[] = []
  const hasRevision = !['approved', 'signed', 'archived', 'voided'].includes(d.status) && (d.status === 'returned' || Boolean(d.return_batches?.length) || Boolean(d.reviews.length) || Boolean(revisions.value.length))
  if (role.value === 'owner' && ownerSection.value === 'review') {
    if (hasRevision) items.push({id: 'revision', label: '修订工作区'})
    items.push({id: 'body', label: '合同正文'})
    if (['draft', 'returned', 'review'].includes(d.status)) {
      items.push({id: 'compare', label: '外部比对'})
    }
    return items
  }
  if (role.value === 'owner') items.push({id: 'progress', label: '流转与记录'})
  items.push({id: 'body', label: '合同正文'})
  if (hasRevision) {
    items.push({id: 'revision', label: '修订工作区'})
  }
  if (['draft', 'returned', 'review'].includes(d.status)) {
    items.push({id: 'compare', label: '外部比对'})
  }
  if (['signed', 'archived'].includes(d.status)) {
    items.push({id: 'obligations', label: '履约事项'})
  }
  if (role.value !== 'owner') items.push({id: 'history', label: '流转记录'})
  return items
})
const activeOwnerNav=computed(()=>page.value==='intake'?'intake':page.value==='agent'?'review':page.value==='model'?'model':ownerSection.value)
const inSigningRegister=computed(()=>role.value==='owner'&&page.value==='overview'&&ownerSection.value==='signing'&&(!detail.value||tab.value==='sign'))
const pageName=computed(()=>page.value==='model'?'模型状态':role.value==='owner'
  ?ownerNav.find(n=>n.id===activeOwnerNav.value)?.name:(role.value==='reviewer'?reviewerNav:role.value==='approver'?approverNav:nav).find(n=>n.id===page.value)?.name)


async function proofAction(action:'sign'|'complete',event:Event,id?:string) {
  const form=event.currentTarget
  const contract=detail.value
  if(!(form instanceof HTMLFormElement)||!contract||busy.value)return
  const file=new FormData(form).get('proof')
  if(!(file instanceof File)||!file.name){
    if(action==='complete')await act('complete',{id,version:contract.submitted})
    return
  }
  if(!file.size){error.value='所选文件为空，请重新选择。';return}
  busy.value=true;error.value=''
  let uploaded:{id:string}|undefined
  try {
    const response=await fetch('/api/contracts/'+contract.id+'/proof-files?filename='+encodeURIComponent(file.name),
      {method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file})
    const result=await response.json()
    if(!response.ok)throw new Error(result.detail||'凭证上传失败')
    uploaded=result
  }catch(e){displayError(e)}finally{busy.value=false}
  if(uploaded&&detail.value?.id===contract.id)await act(action,{id,version:contract.submitted,file_id:uploaded.id})
}

async function api<T>(url:string, body?: unknown): Promise<T> {
  const response = await fetch('/api'+url, body===undefined ? undefined : {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body),
  })
  const result = await response.json()
  if(!response.ok) throw new Error(typeof result.detail==='string'?serviceMessage(result.detail):'表单内容无效')
  return result as T
}
function displayError(e:unknown) { error.value=e instanceof Error?e.message:String(e); window.scrollTo({top:0,behavior:'smooth'}) }
function navigate(target:string) {
  page.value=target; detail.value=null; search.value=''; kind.value=''; filter.value=''; error.value='';notice.value=''
  if(target==='agent')preferredContract.value=null
  window.scrollTo(0,0)
}
function beginContract(method:'upload'|'ai'='upload'){
  createMethod.value=method;navigate('intake')
}
function selectOwner(section:'intake'|OwnerSection, filter=''){
  ownerFilter.value=filter
  if(section==='intake')beginContract('ai')
  else{ownerSection.value=section;navigate('overview')}
}
function showOwnerStep(section:OwnerSection, focus:string) {
  page.value='overview';ownerSection.value=section;tab.value=focus
  window.scrollTo(0,0)
}
function ownerDestination(contract:Contract) {
  if(contract.status==='approved')return {section:'signing',focus:'sign'} as const
  if(contract.status==='draft'||contract.status==='returned')return {section:'review',focus:contract.status==='draft'?'body':'revision'} as const
  return {section:'progress',focus:'progress'} as const
}
function contractChat(contract:Contract, task?:'review', bound=contract.versions.at(-1)?.number){
  navigate('agent')
  preferredContract.value={id:contract.id,version:bound,task}
}
function returnToContract(){
  const context=preferredContract.value
  const contract=list.value.find(item=>item.id===context?.id)
  selectOwner('review')
  if(contract){
    const next=ownerDestination(contract)
    ownerSection.value=next.section
    void openContract(contract,next.focus)
  }
}
function configure(){
  navigate('model')
}
async function loadDesk() {
  const scope=detail.value?.id
  const account=user.value?.id
  const result=await api<{tasks:WorkItem[];jobs:Job[]}>('/workbench'+(scope?'?contract='+encodeURIComponent(scope):''))
  if(user.value?.id!==account)return
  tasks.value=result.tasks
  jobs.value=scope?[...result.jobs,...jobs.value.filter(j=>j.contract!==scope)]:result.jobs
}
async function loadList() {
  const [contracts]=await Promise.all([api<Contract[]>('/contracts'),loadDesk()])
  list.value=contracts
}
async function refreshDetail(){
  const contract=detail.value
  if(!contract)return
  if(viewingRecord.value){
    const fresh=await api<Contract>('/contracts/'+contract.id)
    if(detail.value===contract && fresh.rev!==contract.rev)detail.value=fresh
    return
  }
  if(role.value==='reviewer'||role.value==='approver'||role.value==='operator'||role.value==='owner'&&['returned','approved'].includes(contract.status)){
    const [fresh]=await Promise.all([api<Contract>('/contracts/'+contract.id),loadDesk()])
    if(!busy.value&&detail.value===contract&&fresh.rev!==contract.rev){
      detail.value=fresh
      if(role.value==='owner'&&contract.status==='approved'&&fresh.status==='signed'&&tab.value==='sign'){
        showOwnerStep('signing','sign')
        notice.value='双方已完成线上签署，合同已移交履约。'
        await loadList()
      }
    }
    return
  }
  if(role.value!=='owner'||tab.value!=='progress'){await loadDesk();return}
  const fresh=await api<Contract>('/contracts/'+contract.id)
  if(!busy.value&&detail.value===contract&&tab.value==='progress')detail.value=fresh
}
async function enter(account:Account) {
  page.value=account.role==='owner'?'intake':'overview'
  if(account.role==='owner')createMethod.value='ai'
  types.value=(await api<{types:typeof types.value}>('/catalog')).types
  skills.value=await api<ContractSkill[]>('/skills').catch(()=>[])
  if(account.role==='owner'){
    const [people,settings]=await Promise.all([api<Omit<Account,'org'>[]>('/auth/colleagues'),api<{online:boolean;provider_name?:string;model?:string}>('/model')])
    colleagues.value=people;online.value=settings.online
    if(settings.provider_name)activeAiLabel.value=settings.provider_name.replace(/（.*?）/g,'').trim()||settings.model||'AI'
    for(const key of assigneeRoles){
      const matching=colleagues.value.filter(row=>row.role===key)
      if(matching.length===1)assigned.value[key]=matching[0]?.id
    }
  } else {
    const summary=await api<{online:boolean;provider_name?:string;model?:string}>('/model/summary').catch(()=>null)
    if(summary){
      online.value=summary.online
      if(summary.provider_name)activeAiLabel.value=summary.provider_name.replace(/（.*?）/g,'').trim()||summary.model||'AI'
    }
  }
  await loadList()
  user.value=account
}
onMounted(async()=>{
  try {
    localRoles.value=(await api<{enabled:boolean}>('/auth/local-role')).enabled
    const response=await fetch('/api/auth/me')
    if(response.ok)await enter(await response.json())
    else if(response.status===401&&!localRoles.value)setupAvailable.value=(await api<{available:boolean}>('/auth/setup')).available
    else if(response.status!==401)throw new Error('后端服务暂不可用')
  }
  catch(e){displayError(e)} finally{loading.value=false}
  timer=window.setInterval(()=>{
    if(user.value&&!busy.value)void (detail.value?refreshDetail():(page.value==='overview'||role.value==='operator')?loadList():Promise.resolve()).catch(()=>{})
  },5000)
})
onUnmounted(()=>window.clearInterval(timer))
async function signIn(){
  busy.value=true; error.value=''
  try { await enter(await api<Account>('/auth/login',loginForm.value)) }
  catch(e){displayError(e)}finally{busy.value=false;loginForm.value.password=''}
}
async function initialize(){
  busy.value=true;error.value=''
  try{
    const result=await api<{user:Account;credentials:typeof newAccounts.value}>('/auth/setup',setupForm.value)
    newAccounts.value=result.credentials
    setupAvailable.value=false
    await enter(result.user)
  }catch(e){displayError(e)}finally{busy.value=false;setupForm.value.password=''}
}
async function switchRole(next:Role){
  busy.value=true;error.value=''
  try{
    const account=await api<Account>('/auth/local-role',{role:next})
    detail.value=null;preferredContract.value=null;notice.value='';online.value=false
    colleagues.value=[];assigned.value={};tasks.value=[];jobs.value=[];list.value=[];newAccounts.value=[]
    const freshTask = makeDraftTask('ai')
    draftTasks.value = [freshTask]; activeDraftId.value = freshTask.id
    brief.value='';ourRole.value=''
    if(next==='owner'){ownerSection.value='review';ownerFilter.value=''}
    await enter(account)
  }catch(e){displayError(e)}finally{busy.value=false}
}
function selectRole(event:Event){
  void switchRole((event.target as HTMLSelectElement).value as Role)
}
async function signOut(){
  try { await api('/auth/logout',{}); user.value=null;detail.value=null;list.value=[];tasks.value=[];jobs.value=[];
    colleagues.value=[];assigned.value={};preferredContract.value=null;notice.value='';error.value='';newAccounts.value=[];online.value=false }
  catch(e){displayError(e)}
}
async function openTask(task:WorkItem) {
  let contract=list.value.find(item=>item.id===task.contract)
  if(!contract){await loadList();contract=list.value.find(item=>item.id===task.contract)}
  if(contract)await openContract(contract,task.stage==='review'?'analysis':task.stage==='clarify'||task.stage==='returned'?'revision':task.stage==='signed'?'obligations':'body')
  
}
async function retry(job:Job){
  try{await api('/jobs/'+job.id+'/retry',{});await loadDesk()}catch(e){displayError(e)}
}
const approvalLedgerStates = {approval:status.approval, approved:status.approved, signed:status.signed, archived:status.archived}
const ledgerStates = computed(()=>role.value==='approver' ? approvalLedgerStates : status)
const ledgerContracts = computed(()=>role.value==='approver'
  ? list.value.filter(c=>c.status in approvalLedgerStates)
  : list.value)
const rows = computed(()=>(page.value==='ledger' ? ledgerContracts.value : list.value).filter(c=>{
  if (page.value==='fulfillment' && !['signed','archived'].includes(c.status)) return false
  if (kind.value && kind.value!==c.kind || filter.value && filter.value!==c.status) return false
  return [c.title,c.party,c.id].some(v=>v.toLowerCase().includes(search.value.trim().toLowerCase()))
}))
const currentJobs=computed(()=>jobs.value.filter(j=>j.kind!=='preflight'&&j.contract===detail.value?.id&&j.version===shownVersion.value?.number))
const latestJobs=computed(()=>jobs.value.filter(j=>j.contract===detail.value?.id&&j.version===version.value?.number))
const returnBatch=computed(()=>detail.value?.status==='returned'&&detail.value.return_batches?.find(b=>b.version===detail.value?.submitted))
const returnJob=computed(()=>jobs.value.find(j=>j.contract===detail.value?.id&&j.kind==='revision'&&j.version===detail.value?.submitted))
const showReturnComparison=computed(()=>role.value==='owner'&&detail.value?.status==='returned'&&(
  returnBatch.value||returnJob.value?.result?.proposal||version.value!.number>detail.value.submitted!||
  revisions.value.some(r=>r.version===detail.value?.submitted&&r.status==='ready')))
const canOwnerEditCurrent = computed(() =>
  role.value === 'owner' && !!detail.value && (
    detail.value.status === 'draft' ||
    (detail.value.status === 'returned' && (version.value?.number || 0) > (detail.value.submitted || 0))
  )
)
function saveReturnClause(kind: 'clauses' | 'attachments', clauseId: string, text: string) {
  if (!detail.value || !version.value) return
  const updated = version.value[kind].map(row => row.id === clauseId ? {...row, text} : row)
  void act('save_draft', {
    title: detail.value.title, party: detail.value.party, kind: detail.value.kind, our_role: detail.value.our_role || '',
    clauses: kind === 'clauses' ? updated : version.value.clauses,
    attachments: kind === 'attachments' ? updated : version.value.attachments,
  })
}
type Guide = {title:string; text:string; action?:{label:string; run:()=>void|Promise<void>}}
const ownerGuide=computed<Guide|null>(()=>{
  const c=detail.value
  if(role.value!=='owner'||!c)return null
  const currentVersion=version.value?.number
  const view=(section:OwnerSection, focus:string)=>()=>showOwnerStep(section,focus)
  const submit=(label:string)=>({label,run:()=>act('submit')})
  const retryAction=(job:Job,label:string)=>({label,run:()=>retry(job)})
  if(c.status==='draft'){
    return {title:'提交法务审查',text:'法务将收到当前版本和保留的待确认事项。',action:submit('提交 V'+currentVersion+' 法务审查')}
  }
  if(c.status==='returned'){
    if((currentVersion||0)>(c.submitted||0))return {title:'下一步：重新送审',text:'修订已保存为新版本。确认后，系统会把新版本送给法务。',action:submit('重新送审 V'+currentVersion)}
    if(returnBatch.value && returnBatch.value.owner_edit){
      const batch = returnBatch.value
      const beforeSigning = c.reviews.some(r => batch.reviews.includes(r.id) && r.source === 'owner_reopen')
      return {title:beforeSigning?'签前调整 · 待修订条款':'审批退回 · 待补充条款',
        text:beforeSigning?'填写与相对方确认后的条款，保存新版本后重新送审。':'按审批意见填写已与相对方核实的完整条款，保存新版本后重新送审。',
        action:tab.value==='revision'?undefined:{label:'办理商务修订',run:view('review','revision')}}
    }
    if(returnBatch.value)return {title:(returnBatch.value.attachment?'审批已退回附件 · V':'法务已退回 V')+currentVersion,text:'本轮共 '+returnBatch.value.reviews.length+' 项修改意见。请对照送审原版，核对后一次采纳。'}
    const run=revisions.value.filter(item=>item.version===currentVersion&&['ready','waiting'].includes(item.status)).at(-1)
    if(run?.status==='ready')return {title:'下一步：核对修订',text:'查看原条款和 Agent 建议的差异，确认后生成新版本。'}
    if(run?.status==='waiting')return {title:'等待法务确认修订依据',text:'确认以哪份原文为准后，Agent 会重新生成修订。'}
    const job=latestJobs.value.find(item=>item.kind==='revision')
    if(job?.status==='failed')return {title:'Agent 修订未完成',text:serviceMessage(job.error||'')||'可以重试这次修订。',action:retryAction(job,'重新生成修订')}
    if(job?.status==='done'&&job.result?.target)return {title:'Agent 已准备修订结果',text:'打开修订工作区，核对条款变更或待确认的依据。',
      action:{label:'打开待确认修订',run:()=>act('open_prepared_revision',{id:job.id})}}
    if(job?.status==='done')return {title:'待补充修订依据',text:'Agent 尚未定位可修改的条款，可展开执行结果查看原因。'}
    if(!job&&currentReview.value)return {title:'下一步：生成修订',text:'Agent 会根据退回意见准备候选条款。',action:{label:'让 Agent 生成修订',run:()=>act('queue_revision')}}
    return {title:'Agent 正在准备修订',text:'修订结果完成后，可以在这里直接打开。'}
  }
  if(c.status==='review')return {title:'等待法务审查',text:'V'+c.submitted+' 已送达法务。复核通过后，合同会转给审批人。',action:{label:'撤回送审',run:()=>act('withdraw',{version:c.submitted})}}
  if(c.status==='approval')return {title:'等待审批',text:'法务已复核 V'+c.submitted+'。审批通过后，就可以办理合同签署。'}
  if(c.status==='approved')return {title:'下一步：办理合同签署',text:'V'+c.submitted+' 已通过审批。可邀请双方线上签署，也可登记已在线下签好的文件。',
    action:tab.value==='sign'?undefined:{label:'去办理合同签署',run:view('signing','sign')}}
  if(c.status==='signed')return {title:'签署已登记，已移交履约',text:'履约负责人可以核对 Agent 提取的事项，并确认后续交付、验收或付款。',
    action:(tab.value==='obligations'?undefined:{label:'查看履约事项',run:view('progress','obligations')})}
  if(c.status==='voided')return {title:'合同已作废',text:c.voided?.reason?'作废原因：'+c.voided.reason:'此合同已终止办理，仅供查阅历史记录。'}
  return {title:'合同已归档',text:'可在流转进度和履约事项中查阅办理记录。'}
})
const deskTasks=computed(()=>tasks.value.map(task=>({task,contract:list.value.find(c=>c.id===task.contract)})))

async function openApprovalRecord(c:Contract,index:number) {
  decisionIndex.value=index
  detail.value=c
  window.scrollTo(0,0)
  try {
    const fresh=await api<Contract>('/contracts/'+c.id)
    if(viewingRecord.value && detail.value?.id===c.id)detail.value=fresh
  } catch(e){displayError(e)}
}
async function openContract(c:Contract, focus = c.status==='returned'?'revision':c.status==='signed'||c.status==='archived'?'obligations':'body') {
  error.value=''; notice.value=''; busy.value=true
  try {
    detail.value=await api<Contract>('/contracts/'+c.id)
    const requested=role.value==='approver'&&focus.startsWith('approval-')?Number(focus.slice(9)):undefined
    pickedVersion.value=detail.value.versions.find(v=>v.number===requested)?.number??(role.value==='approver'?detail.value.submitted:null)??detail.value.versions.at(-1)?.number??1
    selectedClause.value=detail.value.versions.at(-1)?.clauses[0]?.id||''
    tab.value=focus; selectedRun.value=''; feedback.value=''; analysis.value=null; editingDraft.value=false; ownerBodyDrawer.value=''
    if(role.value==='reviewer'&&['review','returned'].includes(detail.value.status)){
      await api('/contracts/'+c.id+'/legal-preparation',{})
    }
    await loadDesk()
    if(role.value==='owner'&&['approved','signed','archived'].includes(detail.value.status)&&focus==='sign')showOwnerStep('signing','sign')
    else if(focus==='sign')tab.value='body'
    kind.value=detail.value.kind
    window.scrollTo(0,0)
  } catch(e){displayError(e)} finally{busy.value=false}
}
async function afterChatRevision(contract:Contract){
  if(role.value!=='owner')return
  selectOwner('review')
  await openContract(contract,contract.status==='returned'?'revision':'body')
  notice.value='修订已采纳，新版本已保存。'
}
async function act(action:string,value:Record<string,unknown>={}) {
  if(!detail.value||busy.value)return
  const id=detail.value.id
  busy.value=true;error.value='';notice.value=''
  try {
    const result=await api<Contract>('/contracts/'+id+'/command',{action,value,role:role.value,rev:detail.value.rev})
    detail.value=await api<Contract>('/contracts/'+id)
    await loadList()
    pickedVersion.value=result.versions.at(-1)?.number||1
    if(action==='run'||action==='open_prepared_revision'){selectedRun.value=result.runs.at(-1)?.id||'';tab.value='revision'}
    if(action==='review') tab.value=result.status==='returned'?'revision':'body'
    if(role.value==='owner'&&action==='submit')showOwnerStep('progress','progress')
    if(role.value==='owner'&&action==='withdraw')showOwnerStep('review','body')
    if(role.value==='owner'&&action==='reopen_approved')showOwnerStep('review','revision')
    if(role.value==='owner'&&action==='void_contract')showOwnerStep('progress','progress')
    if(role.value==='owner'&&action==='sign')showOwnerStep('signing','sign')
    if(role.value==='owner'&&action==='accept')showOwnerStep('review',result.status==='draft'?'body':'revision')
    if(action==='classify') analysis.value=null
    if(action==='save_draft') editingDraft.value=false
    notice.value=action==='save_review_clause'?'本条已保存，合同仍在法务审核中。':action==='manual_review'?(result.status==='approval'?'人工复核通过，已送审批。':'人工复核完成，已将整版修订退回经办人。'):action==='approve'?'审批已通过，经办人已收到签署登记待办。':action==='return_approval'?'已将送审版本和审批意见退回经办人。':action==='handoff_suggestions'?'法务已确认修改，经办人已收到整版对比。':action==='submit'?'已提交法务审查。':action==='withdraw'?'已撤回送审，可继续完善草稿。':action==='reopen_approved'?'已退回修订，请更新条款后重新送审。':action==='void_contract'?'合同已作废。':action==='sign'?'已登记签署，待办已交给履约负责人。':action==='save_draft'?'草稿已保存。':'已更新'
    return true
  }catch(e){displayError(e);return false}finally{busy.value=false}
}
async function inspect(){
  if(!detail.value)return
  busy.value=true;error.value=''
  try {analysis.value=await api<Analysis>('/contracts/'+detail.value.id+'/analysis');tab.value='analysis'}
  catch(e){displayError(e)}finally{busy.value=false}
}
async function parseUploaded(file:File){
  const response=await fetch('/api/parse?filename='+encodeURIComponent(file.name),{method:'POST',
    headers:{'Content-Type':'application/octet-stream'},body:file})
  const result=await response.json()
  if(!response.ok)throw new Error(result.detail||'文件解析失败')
  return result as {text:string;alerts?:InputAlert[];source_file?:SourceFileMeta}
}
async function suggestDraftFix(issue:string,facts:string){
  const task=activeDraftTask.value
  const draft=task.candidate
  if(!draft||task.status==='submitting')throw new Error('请重新打开当前草稿。')
  task.preview=''
  return await streamRequest<{question:string;clause?:string;before?:string;after?:string}>('/contracts/intake/refine',{
    issue,facts,brief:task.brief,our_role:draft.our_role||task.ourRole,clauses:draft.clauses,attachments:draft.attachments,
  },text=>task.preview=text)
}
function applyDraftFix(id:string,before:string,after:string,issue:string){
  const task=activeDraftTask.value
  const draft=task.candidate
  const clause=draft?.clauses.find(item=>item.id===id)
  if(!draft||!clause||clause.text.split(before).length!==2)return
  clause.text=clause.text.replace(before,()=>after)
  draft.missing=draft.missing.filter(item=>item!==issue)
  task.carryMissing=false
  recentlyUpdatedClauseId.value = id
  if (updatedFlashTimer) clearTimeout(updatedFlashTimer)
  updatedFlashTimer = setTimeout(() => { recentlyUpdatedClauseId.value = '' }, 3800)
  focusDraftClause(id)
}
async function saveNew(){
  const task=activeDraftTask.value
  if(!task.candidate||task.status==='submitting'||task.draftReviewing||(task.candidate.missing.length&&!task.carryMissing))return
  task.status='submitting';task.error=''
  try{
    const c=await api<Contract>('/contracts/submit',{
      ...task.candidate,
      our_role:task.candidate.our_role||task.ourRole,
      skill_id:task.candidate.skill_used?.id||task.skillId,
      skill_name:task.candidate.skill_used?.name||'',
      assignees:assigned.value,agent_intake:true,request_id:task.submissionId
    })
    closeDraftTask(task.id)
    await loadList()
    selectOwner('progress')
    await openContract(c,'progress')
    notice.value='V1 已提交法务审查。'
  }catch(e){
    task.status='ready'
    task.error=e instanceof Error?e.message:String(e)
  }
}
async function prepareNew(){
  const task=activeDraftTask.value
  if(task.status==='generating')return
  const controller = new AbortController()
  draftControllers.set(task.id, controller)
  task.preview='';task.status='generating';task.error=''
  try {
    let source=''
    let mainSourceFile:SourceFileMeta|null=null
    const allAlerts:InputAlert[]=[]
    if(task.method==='upload'&&task.sourceFile){
      const parsed=await parseUploaded(task.sourceFile)
      source=parsed.text
      mainSourceFile=parsed.source_file||null
      if(parsed.alerts?.length)allAlerts.push(...parsed.alerts)
    }
    const attached:Clause[]=[]
    for(const [index,file] of task.attachments.entries()){
      const parsed=await parseUploaded(file)
      const aid=String.fromCharCode(65+index)
      attached.push({id:aid,heading:file.name.slice(0,200),text:parsed.text})
      if(parsed.alerts?.length){
        allAlerts.push(...parsed.alerts.map(a=>({...a,detail:`[附件 ${aid} · ${file.name}] ${a.detail}`})))
      }
    }
    const result=await streamRequest<Omit<DraftCandidate,'attachments'>>('/contracts/intake',
       {source,attachments:attached,brief:task.brief,our_role:task.ourRole,skill_id:task.skillId},text=>task.preview=text, controller.signal)
    task.carryMissing=false;task.draftReviewing=false;task.submissionId=crypto.randomUUID()
    task.candidate={...result,attachments:attached,deal_context:task.brief.trim(),source_file:mainSourceFile,input_alerts:allAlerts}
    task.status='ready'
    if(activeDraftId.value===task.id)window.scrollTo(0,0)
  }catch(e){
    if (controller.signal.aborted) return
    task.status='error'
    task.error=e instanceof Error?e.message:String(e)
  }finally{
    draftControllers.delete(task.id)
  }
}
const diff = computed(()=> {
  const before=originalClause.value?.text||'', after=activeRun.value?.proposal||''
  let start=0,end=0
  while(start<Math.min(before.length,after.length)&&before[start]===after[start])start++
  while(end<Math.min(before.length,after.length)-start&&before[before.length-end-1]===after[after.length-end-1])end++
  return {head:before.slice(0,start),old:before.slice(start,before.length-end),new:after.slice(start,after.length-end),tail:end?before.slice(-end):''}
})

const paletteOpen = ref(false)
const paletteContracts = computed(() => {
  if (role.value === 'operator') {
    return list.value.filter(c => ['signed', 'archived'].includes(c.status))
  }
  if (role.value === 'approver') {
    return list.value.filter(c => c.status in approvalLedgerStates || c.approvals.length > 0)
  }
  if (role.value === 'reviewer') {
    return list.value.filter(c => c.status !== 'draft')
  }
  return list.value
})
const paletteScopeHint = computed(() => {
  if (role.value === 'operator') return '仅已签署 / 已归档'
  if (role.value === 'approver') return '仅送审 / 已批 / 已签署'
  if (role.value === 'reviewer') return '仅已送审及后续合同'
  return '我发起的全部合同'
})
function openPaletteContract(c: Contract) {
  if (role.value === 'owner') {
    const dest = ownerDestination(c)
    ownerSection.value = dest.section
    void openContract(c, dest.focus)
    return
  }
  if (role.value === 'operator') {
    void openContract(c, 'obligations')
    return
  }
  if (role.value === 'approver') {
    void openContract(c, 'approval-' + (c.submitted || c.versions.at(-1)?.number || 1))
    return
  }
  void openContract(c, 'body')
}
const paletteNavItems = computed(() => {
  if (role.value === 'owner') {
    return [
      ...ownerNav.map(i => ({ id: i.id, label: i.name, hint: '业务经办人' })),
      { id: '__model__', label: '模型配置（DeepSeek）', hint: '系统设置' },
    ]
  }
  if (role.value === 'reviewer') return reviewerNav.map(i => ({ id: i.id, label: i.name, hint: '法务审查' }))
  if (role.value === 'approver') return approverNav.map(i => ({ id: i.id, label: i.name, hint: '合同审批' }))
  return nav.map(i => ({ id: i.id, label: i.name, hint: '履约负责人' }))
})
function runPaletteNav(id: string) {
  if (id === '__model__') {
    configure()
    return
  }
  if (role.value === 'owner') selectOwner(id as 'intake' | OwnerSection)
  else navigate(id)
}
function onGlobalKeydown(e: KeyboardEvent) {
  if (!user.value) return
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    paletteOpen.value = !paletteOpen.value
  }
}
onMounted(() => window.addEventListener('keydown', onGlobalKeydown))
onUnmounted(() => window.removeEventListener('keydown', onGlobalKeydown))
</script>

<template>
  <LoginPortal v-if="!user" :local-roles="localRoles" :setup-available="setupAvailable" :loading="loading" :busy="busy"
    :error="error" :login-form="loginForm" :setup-form="setupForm" @enter-role="switchRole" @sign-in="signIn" @initialize="initialize" />
  <div v-else class="app owner-shell" :class="{
    'reviewer-studio-shell': role==='reviewer' || role==='owner' || role==='approver' || role==='operator',
    'owner-intake-immersive': role==='owner' && page==='intake',
    'owner-revision-dark': role==='owner' && page==='overview' && !detail && ownerSection==='review',
    'owner-progress-dark': role==='owner' && page==='overview' && !detail && ownerSection==='progress',
    'owner-signing-dark': inSigningRegister,
    'owner-detail-dark': role==='owner' && Boolean(detail) && !inSigningRegister,
    'reviewer-inbox-spatial': role==='reviewer' && page==='overview' && !detail,
    'reviewer-retro-dark': role==='reviewer' && page==='retrospective' && !detail,
    'reviewer-ledger-dark': (role==='reviewer' || role==='approver') && page==='ledger' && !detail,
    'reviewer-policy-shelf': role==='reviewer' && page==='policies' && !detail,
    'reviewer-inbox-immersive': role==='reviewer' && Boolean(detail),
    'approver-desk-dark': role==='approver' && !detail && ['overview','decisions'].includes(page),
    'approver-case-dark': role==='approver' && Boolean(detail) && !viewingRecord,
    'approver-record-dark': role==='approver' && Boolean(detail) && viewingRecord,
    'operator-desk-dark': role==='operator' && !detail,
    'operator-case-dark': role==='operator' && Boolean(detail),
    'owner-utility-dark': ['model','agent'].includes(page) && !detail,
  }">
    <aside v-if="!['reviewer','owner','approver','operator'].includes(role)" class="sidebar">
      <div class="brand"><BrandLogo :size="36" /><div><strong>墨律</strong><small>智能合同风控中枢</small></div></div>
      <div class="side-label">{{role==='approver'?'审批工作台':'履约工作台'}}</div>
      <nav v-if="role==='approver'" class="owner-nav" aria-label="审批人导航"><button v-for="n in approverNav" :key="n.id" :class="{on:page===n.id}" @click="navigate(n.id)"><DeskIcon :name="n.id==='overview'?'review':n.id==='decisions'?'progress':n.id" />{{n.name}}</button></nav>
      <nav v-else class="owner-nav" aria-label="履约导航">
        <button v-for="n in nav" :key="n.id" :disabled="busy" :aria-current="page===n.id?'page':undefined" :class="{on:page===n.id}" @click="navigate(n.id)"><DeskIcon :name="n.icon" />{{n.name}}</button>
      </nav>
      <div class="side-foot"><i></i>{{user.org}}</div>
    </aside>
    <main>
      <header v-if="role==='reviewer' || role==='owner' || role==='approver' || role==='operator'" class="lw-topbar-wrap">
        <div class="lw-topbar">
          <div class="lw-brand" @click="role==='owner'?selectOwner('intake'):navigate('overview')">
            <BrandLogo :size="28" />
            <strong class="fx-shiny-brand">墨律</strong>
          </div>
          <nav v-if="role==='reviewer'" class="lw-nav" aria-label="法务导航">
            <button v-for="n in reviewerNav" :key="n.id" type="button" :class="{on:page===n.id}" @click="navigate(n.id)">{{n.name}}</button>
          </nav>
          <nav v-else-if="role==='approver'" class="lw-nav" aria-label="审批人导航">
            <button v-for="n in approverNav" :key="n.id" type="button" :class="{on:page===n.id}" @click="navigate(n.id)">{{n.name}}</button>
          </nav>
          <nav v-else-if="role==='operator'" class="lw-nav" aria-label="履约导航">
            <button v-for="n in nav" :key="n.id" type="button" :disabled="busy" :class="{on:page===n.id}" @click="navigate(n.id)">{{n.name}}</button>
          </nav>
          <nav v-else class="lw-nav" aria-label="经办人导航">
            <button v-for="item in ownerNav" :key="item.id" type="button" :class="{on:activeOwnerNav===item.id}" :disabled="busy" @click="selectOwner(item.id)">{{item.name}}</button>
          </nav>
          <div class="lw-right">
            <button type="button" class="lw-cmd-trigger" title="快捷指令面板 (Ctrl+K)" @click="paletteOpen = true">
              <svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
                <circle cx="7" cy="7" r="4.8" />
                <path d="m10.8 10.8 3 3" stroke-linecap="round" />
              </svg>
              <kbd>Ctrl K</kbd>
            </button>
            <button v-if="role==='owner'" type="button" class="lw-status lw-status-btn" @click="configure"><i aria-hidden="true"></i>{{activeAiLabel}} {{online?'在线':'配置'}}</button>
            <span v-else class="lw-status" :class="{ offline: !online }"><i aria-hidden="true"></i>{{activeAiLabel}} {{online?'在线':'未配置'}}</span>
            <template v-if="localRoles">
              <label class="lw-role-select">
                <select aria-label="当前角色" :value="role" :disabled="busy" @change="selectRole">
                  <option v-for="(name,key) in roles" :key="key" :value="key">{{name}}</option>
                </select>
              </label>
              <button type="button" class="lw-login-btn" :disabled="busy" @click="signOut">退出登录</button>
            </template>
            <div v-else class="lw-user">
              <span>{{user.name}}</span>
              <button type="button" class="lw-login-btn" @click="signOut">退出登录</button>
            </div>
            <LocaleToggle />
          </div>
        </div>
      </header>
      <header v-else class="top"><span>合同管理 <b>/</b> {{inSigningRegister?'签署登记':detail?(viewingRecord?'审批记录详情':role==='operator'?(detail.status==='archived'?'履约档案':'履约办理'):'合同详情'):pageName}}</span>
        <div v-if="localRoles" class="actions">
          <label class="actions role-switcher"><i class="role-dot" :data-role="role" aria-hidden="true"></i><span>当前角色</span>
            <select aria-label="当前角色" :value="role" :disabled="busy" @change="selectRole">
              <option v-for="(name,key) in roles" :key="key" :value="key">{{name}}</option>
            </select>
          </label>
          <button type="button" class="plain" :disabled="busy" @click="signOut">登录页</button>
        </div>
        <div v-else class="actions"><i class="role-dot" :data-role="role" aria-hidden="true"></i><span class="badge">{{roles[role]}}</span><strong>{{user.name}}</strong><button class="plain" @click="signOut">退出登录</button></div>
      </header>
      <div class="container">
        <section v-if="newAccounts.length" class="panel section">
          <div class="between"><h2>保存其余角色的初始账号</h2><button class="plain" @click="newAccounts=[]">已保存</button></div>
          <p v-for="account in newAccounts" :key="account.username">{{account.name}} · <code>{{account.username}}</code> · <code>{{account.password}}</code></p>
        </section>
        <div v-if="loading" class="empty">正在读取工作区…</div>
        <div v-if="error&&page!=='intake'" class="message error" role="alert">{{error}}<button class="plain" @click="error=''">关闭</button></div>
        <div v-if="notice" class="message notice" role="status">{{notice}}<button class="plain" @click="notice=''">关闭</button></div>
        <div v-if="!loading&&page==='agent'&&!detail">
          <AgentChat :contracts="list" :role="role" :preferred="preferredContract" @create="beginContract()" @detail="openContract"
            @refresh="loadList" @back="returnToContract" @applied="afterChatRevision" />
        </div>
        <ModelSettings v-if="page==='model'&&role==='owner'" @changed="(ok, label)=>{online=ok; if(label)activeAiLabel=label}" />
        <section v-else-if="page==='intake'&&role==='owner'" class="owner-intake intake-immersive-wrap">
          <!-- Always-On 60fps Calm Twilight Glass Atrium Backdrop -->
          <TwilightBackdrop :dimmed="Boolean(activeDraftTask.candidate)" :active-pulse="hasGeneratingDraft" />

          <div class="fs-workspace-main fs-workspace-clean">
              <!-- Multi-Task Draft Session Tabs -->
              <div v-if="draftTasks.length > 1 || activeDraftTask.candidate || activeDraftTask.status === 'generating'" class="fs-task-bar">
                <div class="fs-task-tabs" role="tablist">
                  <button
                    v-for="t in draftTasks"
                    :key="t.id"
                    type="button"
                    class="fs-task-tab"
                    :class="{ active: t.id === activeDraftId }"
                    @click="activeDraftId = t.id"
                  >
                    <i class="fs-task-dot" :class="t.status" aria-hidden="true"></i>
                    <span>{{ draftTaskTitle(t) }}</span>
                    <em v-if="t.candidate?.missing?.length" class="fs-task-badge">{{ t.candidate.missing.length }}</em>
                    <span
                      v-if="draftTasks.length > 1"
                      class="fs-task-x"
                      :title="locale === 'en' ? 'Close task' : '关闭任务'"
                      @click.stop="closeDraftTask(t.id)"
                    >×</span>
                  </button>
                </div>
                <button type="button" class="fs-task-new" @click="createDraftTask('ai')">
                  + {{ locale === 'en' ? 'New Draft' : '新建起草' }}
                </button>
              </div>

              <form v-if="!activeDraftTask.candidate" :key="activeDraftTask.id" class="intake-fastshot-form" @submit.prevent="prepareNew()">
                <IntakeComposer
                  v-model:method="activeDraftTask.method"
                  v-model:brief="activeDraftTask.brief"
                  v-model:our-role="activeDraftTask.ourRole"
                  v-model:skill-id="activeDraftTask.skillId"
                  v-model:source="activeDraftTask.sourceFile"
                  v-model:attachments="activeDraftTask.attachments"
                  :skills="skills"
                  :busy="activeDraftTask.status === 'generating'"
                  :online="online"
                  :error="activeDraftTask.error"
                  :preview="activeDraftTask.preview"
                  @configure="configure"
                  @stop="stopDraftGeneration"
                  @retry="prepareNew"
                />
              </form>

              <!-- Unified Cursor x Claude Split Workspace (Resizable Co-Pilot | Live Editorial Contract Paper) -->
              <div v-else :key="'draft-' + activeDraftTask.id" class="fs-draft-stage" :class="{ 'is-focus-reader': draftFocusReader, 'is-dragging': draftDragging }">
            <form
              class="fs-draft-grid fs-draft-resizable"
              :style="!draftFocusReader ? { gridTemplateColumns: `${draftSplitPx}px 10px minmax(0, 1fr)` } : { gridTemplateColumns: 'minmax(0, 1fr)' }"
              @submit.prevent="saveNew()"
            >
              <!-- Left Smoked Obsidian Co-Pilot Panel -->
              <aside v-show="!draftFocusReader" class="fs-draft-left">
                <div class="fs-dl-top">
                  <button type="button" class="fs-back-pill" :disabled="activeDraftTask.status==='submitting'" @click="activeDraftTask.candidate=null; activeDraftTask.status='idle'">← 重新起草</button>
                  <span v-if="activeDraftTask.candidate.skill_used" class="fs-skill-badge">
                    ⚡ {{activeDraftTask.candidate.skill_used.name}} Skill v{{activeDraftTask.candidate.skill_used.version}}
                    <i>{{activeDraftTask.candidate.skill_used.route_mode==='manual'?'手动':'自动'}}</i>
                  </span>
                </div>

                <div v-if="activeDraftTask.error" role="alert" class="fs-dl-error">{{activeDraftTask.error}}</div>

                <!-- Skill Redlines (Compact Collapsible) -->
                <details v-if="activeDraftTask.candidate.skill_used?.redlines?.length" class="fs-dl-box" open>
                  <summary><span>技能红线已生效</span><small>{{activeDraftTask.candidate.skill_used.redlines.length}} 条</small></summary>
                  <ul class="fs-dl-list">
                    <li v-for="r in activeDraftTask.candidate.skill_used.redlines" :key="r">{{r}}</li>
                  </ul>
                </details>

                <!-- Guard Alerts if any -->
                <section v-if="activeDraftTask.candidate.input_alerts?.length" class="fs-dl-alert" role="alert">
                  <strong>⚠ 输入安全扫描发现 {{activeDraftTask.candidate.input_alerts.length}} 项异常（已清洗）</strong>
                  <ul>
                    <li v-for="(a,idx) in activeDraftTask.candidate.input_alerts" :key="idx">
                      <span class="guard-pill" :class="a.level">{{a.category}}</span> {{a.detail}}
                    </li>
                  </ul>
                </section>

                <!-- Compact Prompt Recap -->
                <details v-if="activeDraftTask.candidate.deal_context" class="fs-dl-box">
                  <summary><span>本轮起草需求</span><small>展开查看</small></summary>
                  <p class="fs-dl-brief">{{activeDraftTask.candidate.deal_context}}</p>
                </details>

                <details v-if="activeDraftTask.candidate.attachment_citations?.length" class="fs-dl-box">
                  <summary><span>起草引用的附件</span><small>{{activeDraftTask.candidate.attachment_citations.length}} 处</small></summary>
                  <div v-for="r in activeDraftTask.candidate.attachment_citations" :key="r.id+r.quote" class="fs-dl-cite">
                    <b>附件 {{r.id}} · {{r.heading}}</b>
                    <p>{{r.quote}}</p>
                  </div>
                </details>

                <div v-if="activeDraftTask.candidate.policy_sources?.length" class="fs-dl-policy">
                  <PolicySources :sources="activeDraftTask.candidate.policy_sources||[]" />
                </div>

                <!-- Quick Click-to-Locate Missing [TBD] Strip -->
                <div v-if="activeDraftTask.candidate.missing.length" class="fs-tbd-strip">
                  <div class="fs-tbd-head">
                    <span>{{ locale === 'en' ? 'Click to locate [TBD] in contract' : '待补充信息 · 点击定位正文' }}</span>
                    <em>{{ activeDraftTask.candidate.missing.length }}</em>
                  </div>
                  <div class="fs-tbd-chips">
                    <button
                      v-for="m in activeDraftTask.candidate.missing"
                      :key="m"
                      type="button"
                      class="fs-tbd-chip"
                      @click="locateMissingItem(m)"
                    >
                      {{ m }}
                    </button>
                  </div>
                </div>

                <!-- Interactive Draft Refinement (Dark Smoked Glass Styled) -->
                <div class="fs-dl-refine">
                  <DraftReview :clauses="activeDraftTask.candidate.clauses" :missing="activeDraftTask.candidate.missing" :busy="activeDraftTask.status==='submitting'" :preview="activeDraftTask.preview" :focus="draftPlaceholderFocus" :suggest="suggestDraftFix"
                    v-model:reviewing="activeDraftTask.draftReviewing" @apply="applyDraftFix"
                    @pending="item=>{if(activeDraftTask.candidate&&!activeDraftTask.candidate.missing.includes(item))activeDraftTask.candidate.missing.push(item)}" />
                </div>

                <div v-if="showAssignees" class="fs-dl-assignees">
                  <label v-for="key in assigneeRoles" :key="key">
                    <span>{{roles[key]}}</span>
                    <select v-model="assigned[key]" required>
                      <option value="">选择负责人</option>
                      <option v-for="person in colleagues.filter(item=>item.role===key)" :value="person.id" :key="person.id">{{person.name}} · {{person.username}}</option>
                    </select>
                  </label>
                </div>

                <!-- Bottom Submit Action Bar -->
                <div class="fs-dl-foot">
                  <label v-if="activeDraftTask.candidate.missing.length" class="fs-carry-check">
                    <input v-model="activeDraftTask.carryMissing" type="checkbox" :disabled="activeDraftTask.status==='submitting'||activeDraftTask.draftReviewing" />
                    <span>将剩余 {{activeDraftTask.candidate.missing.length}} 项待确认随合同交给法务核对</span>
                  </label>
                  <button type="submit" class="fs-submit-cta" :disabled="activeDraftTask.status==='submitting'||activeDraftTask.draftReviewing||Boolean(activeDraftTask.candidate.missing.length&&!activeDraftTask.carryMissing)">
                    {{activeDraftTask.status==='submitting'?'正在提交…':'确认并提交法务审查 →'}}
                  </button>
                </div>
              </aside>

              <!-- Draggable Split Pane Handle -->
              <div
                v-show="!draftFocusReader"
                class="fs-split-handle"
                role="separator"
                aria-orientation="vertical"
                :title="locale === 'en' ? 'Drag to resize (double-click to reset)' : '拖动调整左右宽度（双击恢复默认）'"
                @pointerdown="startDraftResize"
                @dblclick="draftSplitPx = 440"
              >
                <span class="fs-split-grip" aria-hidden="true"></span>
              </div>

              <!-- Right Editorial Contract Reader (Default Warm Paper, Focus Reader Toggle) -->
              <section class="fs-draft-right" aria-label="合同草稿正文">
                <div class="fs-a4-shell" :class="{ paper: draftPaperMode, 'is-focus': draftFocusReader }">
                  <header class="fs-a4-head">
                    <div class="fs-a4-top">
                      <div class="fs-a4-meta">
                        <span class="fs-a4-kind">{{types[activeDraftTask.candidate.kind]?.name || activeDraftTask.candidate.kind}}</span>
                        <span v-if="activeDraftTask.candidate.our_role" class="fs-a4-role">我方 · {{activeDraftTask.candidate.our_role}}</span>
                        <span class="fs-a4-count">共 {{activeDraftTask.candidate.clauses.length}} 条正文</span>
                      </div>
                      <div class="fs-a4-tools">
                        <button type="button" class="fs-mode-toggle" @click="draftFocusReader = !draftFocusReader">
                          {{ draftFocusReader ? (locale === 'en' ? 'Split View' : '退出专注') : (locale === 'en' ? 'Focus Read' : '专注阅读') }}
                        </button>
                        <button type="button" class="fs-mode-toggle" @click="draftPaperMode = !draftPaperMode">
                          {{ draftPaperMode ? '深色阅读' : '纸面视图' }}
                        </button>
                      </div>
                    </div>
                    <h1>{{activeDraftTask.candidate.title}}</h1>
                    <p>相对方：{{activeDraftTask.candidate.party || '相对方待确认'}}</p>
                  </header>

                  <div class="fs-a4-body">
                    <article
                      v-for="clause in activeDraftTask.candidate.clauses"
                      :key="clause.id"
                      :data-draft-clause-id="clause.id"
                      class="fs-a4-clause"
                      :class="{ focused: draftPlaceholderFocus?.clauseId === clause.id, updated: recentlyUpdatedClauseId === clause.id }"
                    >
                      <h3>
                        <span v-if="clause.id!=='0'" class="fs-cl-tag">第 {{clause.id}} 条</span>
                        <span>{{clause.heading}}</span>
                        <span v-if="recentlyUpdatedClauseId === clause.id" class="fs-cl-updated-badge">
                          {{ locale === 'en' ? 'Updated' : '已实时更新' }}
                        </span>
                      </h3>
                      <p>
                        <template v-for="(seg, idx) in splitPlaceholders(clause.text)" :key="idx">
                          <button
                            v-if="seg.mark"
                            type="button"
                            class="fs-blank-pill"
                            title="点击在左侧查看需补充内容与填写要求"
                            @click="inspectPlaceholderGuidance(clause, seg.text, sentenceForPlaceholder(clause.text, seg.text))"
                          >{{seg.text}}</button>
                          <template v-else>{{seg.text}}</template>
                        </template>
                      </p>
                    </article>
                  </div>
                </div>
              </section>
            </form>
          </div>
          </div>
        </section>
        <template v-else-if="!loading && role==='operator'">
          <FulfillmentDesk v-if="!detail" :contracts="list" :jobs="jobs" :page="page" :busy="busy" @open="openContract" @refresh="loadList().catch(displayError)" />
          <FulfillmentCase v-else :key="detail.id" :contract="detail" :jobs="jobs" :initial="tab" :back-label="pageName||'履约工作台'" :busy="busy"
            :command="act" :upload="proofAction" :retry="retry" @back="navigate(page)" @refresh="loadDesk().catch(displayError)" />
        </template>
        <SigningRegister v-else-if="!loading&&inSigningRegister" :contracts="list" :contract="detail" :busy="busy"
          @open="contract=>openContract(contract,'sign')" @back="navigate('overview')" @refresh="refreshDetail().catch(displayError)"
          @register="proofAction('sign',$event)" @action="act" />
        <OwnerWorkbench v-else-if="!loading&&!detail&&page==='overview'&&role==='owner'"
          :key="ownerSection" :contracts="list" :section="ownerSection" :filter="ownerFilter"
          @select="selectOwner" @open="openContract" @history="contract=>{ownerSection='progress';ownerFilter='';openContract(contract,'progress')}" />
        <LegalRetrospective v-else-if="!loading&&!detail&&role==='reviewer'&&page==='retrospective'" @promote="draft=>{policySeed=draft;page='policies'}" />
        <PolicyLibrary v-else-if="!loading&&!detail&&role==='reviewer'&&page==='policies'" :seed="policySeed" @consumed="policySeed=null" />
        <LegalInbox v-else-if="!loading&&!detail&&page==='overview'&&role==='reviewer'" :tasks="tasks" :contracts="list" :jobs="jobs" @open="openTask" @refresh="loadList().catch(displayError)" />
        <ContractLedger v-else-if="!loading&&!detail&&page==='ledger'" :rows="rows" :total="ledgerContracts.length" :types="types" :states="ledgerStates" :approval="role==='approver'"
          v-model:search="search" v-model:kind="kind" v-model:filter="filter" :can-create="role==='owner'" @create="beginContract()" @open="openContract" />
        <ApprovalDesk v-else-if="!loading&&!detail&&role==='approver'&&['overview','decisions'].includes(page)" :key="page" :history="page==='decisions'" :contracts="list" :tasks="tasks" :jobs="jobs" @open="openContract" @record="openApprovalRecord" @refresh="loadList().catch(displayError)" />
        <ApprovalRecord v-else-if="detail&&viewingRecord" :contract="detail" :index="decisionIndex" @back="navigate('decisions')" />
        <ApprovalCase :initial="pickedVersion||1" v-else-if="detail&&role==='approver'" :key="detail.id+'-'+detail.submitted+'-'+detail.status" :contract="detail" :jobs="jobs" :busy="busy" :retry-job="retry" @action="act" @refresh="loadDesk" @back="navigate(page)" />
        <LegalCase v-else-if="detail&&role==='reviewer'" :key="detail.id+'-'+detail.versions.at(-1)?.number" :contract="detail" :jobs="jobs" :busy="busy" :account="user?.id||''" :from-ledger="page==='ledger'" :save-clause="value=>act('save_review_clause',value)" :checks="types[detail.kind]?.checks||[]" @action="act" @retry="retry" @refresh="loadDesk" @back="navigate(page==='ledger'?'ledger':'overview')" />
        <template v-else-if="!loading&&!detail&&page!=='agent'&&page!=='intake'">
          <div class="heading">
            <div><div class="overline">{{page==='overview'?'CONTRACT OPERATIONS':'OBLIGATIONS'}}</div>
              <h1>{{page==='overview'?roleDesk[role].title:nav.find(n=>n.id===page)?.name}}</h1>
              <p>{{page==='overview'?roleDesk[role].intro:'查看签署版本对应的交付、验收和收付款事项。'}}</p></div>
            <div class="actions"><button v-if="role==='owner'" class="primary" @click="beginContract()">＋ 新建合同</button></div>
          </div>
          <div v-if="page==='overview'" class="desk-grid" :class="'desk-'+role">
            <section class="panel desk-tasks">
              <div class="panel-head"><h2>{{roleDesk[role].todo}} <small>{{tasks.length}}</small></h2><button class="plain" @click="loadList().catch(displayError)">刷新</button></div>
              <div v-if="!tasks.length" class="empty">当前没有待办。</div>
              <article v-for="{task,contract} in deskTasks" :key="task.id" class="clause">
                <div class="between"><strong>{{contract?.title||task.contract}}</strong><span class="badge">V{{task.version}}</span></div>
                <p v-if="role==='owner'">{{task.label}} · {{contract?.party}}</p>
                <p v-else-if="role==='reviewer'">{{task.label}} · {{types[contract?.kind||'']?.name}}</p>
                <p v-else-if="role==='approver'">{{task.label}} · 相对方 {{contract?.party}}</p>
                <p v-else>{{task.label}} · {{contract?.obligations.filter(x=>x.status==='done').length||0}} / {{contract?.obligations.length||0}} 项已完成</p>
                <button class="plain" @click="openTask(task)">{{task.label}} →</button>
              </article>
            </section>
            <section class="panel desk-side">
              <div class="panel-head"><h2>{{role==='reviewer'?'AI 预审材料':role==='approver'?'AI 审批材料':'AI 签后准备'}}</h2></div>
              <div v-if="!jobs.length" class="empty">待办到达后，系统会自动准备材料。</div>
              <article v-for="job in jobs.slice(0,8)" :key="job.id" class="clause">
                <div class="between"><strong>{{list.find(c=>c.id===job.contract)?.title||job.contract}}</strong><span class="badge">{{jobStates[job.status]}}</span></div>
                <p>{{jobNames[job.kind]}} · V{{job.version}}</p><p v-if="job.error">{{serviceMessage(job.error)}}</p><p v-if="job.result">{{job.result.summary}}</p>
                <button v-if="job.status==='failed'" class="plain" @click="retry(job)">重新执行</button>
              </article>
            </section>
          </div>
          <section v-else class="panel">
            <div class="filters"><input v-model="search" placeholder="搜索合同名称、编号或相对方" aria-label="搜索合同"><select v-model="kind" aria-label="合同类型"><option value="">所有类型</option><option v-for="(info,id) in types" :value="id" :key="id">{{info.name}}</option></select></div>
            <div v-if="rows.length" class="table-wrap"><table><thead><tr><th>合同名称</th><th>合同类型</th><th>当前版本</th><th>业务状态</th><th>相对方</th><th>操作</th></tr></thead>
              <tbody><tr v-for="c in rows" :key="c.id"><td><strong>{{c.title}}</strong><small class="block mono">{{c.id}} <span v-if="c.demo" class="muted">· 模拟</span></small></td><td>{{types[c.kind]?.name}}</td><td class="mono">V{{c.versions.at(-1)?.number}}</td><td><span class="badge" :class="c.status">{{status[c.status]}}</span></td><td>{{c.party}}</td><td><button class="plain" @click="openContract(c)">{{page==='overview'?'办理':'查看'}} →</button></td></tr></tbody></table></div>
            <div v-else class="empty">当前没有符合条件的记录。</div>
          </section>
        </template>
        <template v-else-if="detail">
          <header v-if="role==='owner'" class="owner-cmd-bar">
            <div class="owner-cmd-left">
              <button type="button" class="owner-cmd-back" title="返回合同列表" aria-label="返回合同列表" @click="navigate('overview')">
                <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                  <path d="M10 3.5 5.5 8 10 12.5" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
              </button>
              <div class="owner-cmd-id">
                <div class="owner-cmd-title-row">
                  <h1 class="owner-cmd-title">{{detail.title}}</h1>
                  <span class="owner-cmd-status" :class="detail.status"><i aria-hidden="true"></i>{{status[detail.status]}}</span>
                  <span class="owner-cmd-ver">V{{version?.number}}</span>
                </div>
                <span class="owner-cmd-meta">
                  <template v-if="detail.our_role">我方 {{detail.our_role}} · </template>{{types[detail.kind]?.name}} · {{detail.party}}
                </span>
              </div>
            </div>
            <div v-if="tab!=='sign'" class="owner-cmd-tabs">
              <button v-for="item in detailTabs" :key="item.id" type="button" :class="{on:tab===item.id}" @click="tab=item.id">{{item.label}}</button>
            </div>
            <div class="owner-cmd-right">
              <button v-if="ownerGuide?.action" type="button" class="owner-cmd-cta" :disabled="busy" @click="ownerGuide.action.run()"><span>{{ownerGuide.action.label}}</span> →</button>
              <a v-if="detail.source_file" class="owner-cmd-ghost" :href="'/api/contracts/'+encodeURIComponent(detail.id)+'/source-file'">上传原件</a>
              <a class="owner-cmd-ghost" :href="'/api/contracts/'+encodeURIComponent(detail.id)+'/export-docx?version='+(shownVersion?.number||version?.number||1)">导出 Word</a>
            </div>
          </header>
          <template v-else>
            <button class="plain back" @click="navigate(page)">← 返回{{pageName}}</button>
            <div class="heading detail-heading"><div><div class="overline mono">{{detail.id}} <span v-if="detail.demo">· 模拟合同</span></div><h1>{{detail.title}}</h1><p>{{types[detail.kind]?.name}} · {{detail.party}}</p></div><span class="badge" :class="detail.status">{{status[detail.status]}}</span></div>
          </template>
          <div v-if="role==='owner'&&!returnBatch&&detail.status==='returned'&&['body','analysis','revision'].includes(tab)" class="actions contract-actions">
            <button class="secondary" @click="contractChat(detail,undefined,shownVersion?.number)">与智能体讨论修订</button>
          </div>
          <template v-for="job in role==='owner'?currentJobs.filter(j=>j.status==='failed'):currentJobs" :key="job.id">
          <details class="panel section" :open="role!=='owner'&&job.status!=='stale'||role==='owner'&&job.status==='failed'">
            <summary>{{jobNames[job.kind]}} · V{{job.version}} · {{jobStates[job.status]}}
              <small v-if="role==='owner'&&job.result" class="muted"> · {{job.result.issues?.length||0}} 项风险 · {{job.result.evidence?.length||0}} 处依据</small>
            </summary>
            <LiveJob v-if="['queued','running','failed'].includes(job.status)" :job="job" @finished="loadDesk"/>
            <p v-if="job.error">{{serviceMessage(job.error)}}</p><button v-if="job.status==='failed'" class="plain" @click="retry(job)">重新执行</button>
            <template v-if="job.result"><p>{{job.result.summary}}</p>
              <article v-for="issue,i in job.result.issues" :key="i" class="clause">
                <strong>{{issue.issue}}</strong><p>{{issue.impact}} · {{issue.advice}}</p>
                <button v-if="role==='reviewer'&&detail.status==='review'&&job.kind==='review'&&issue.clause"
                  class="secondary" :disabled="busy" @click="act('review',{decision:'return',clause:issue.clause,text:issue.issue+'。'+issue.advice})">确认此风险并退回</button>
              </article>
              <blockquote v-for="source in job.result.evidence" :key="source.kind+source.id">{{source.title}} · {{source.text}}</blockquote>
              <p v-for="item in job.result.obligations" :key="item.id">{{item.kind}} · 第 {{item.clause}} 条</p>
              <article v-for="(item,index) in job.result.extracted" :key="index" class="clause"><strong>{{item.kind}} · {{item.source_kind==='attachment'?'附件 '+item.clause:'第 '+item.clause+' 条'}}</strong><p>{{item.quote}}</p></article>
              <details><summary>工具记录</summary><p v-for="call,i in job.result.calls" :key="i">{{call.tool}} · {{call.outcome}}</p></details>
            </template>
          </details>
          </template>
          <div v-if="tab!=='sign' && role!=='owner'" class="owner-tabs-row">
            <div class="tabs">
              <button v-for="item in detailTabs" :key="item.id" :class="{on:tab===item.id}" @click="tab=item.id">{{item.label}}</button>
            </div>
          </div>
          <ContractProgress v-if="tab==='progress'" :contract="detail" :viewer-role="role" @navigate="t => { if (t === 'sign' && role === 'owner') showOwnerStep('signing', 'sign'); else tab = t }" />
          <ExternalCompare v-if="tab==='compare'" :contract="detail" :version-number="shownVersion?.number||version?.number||1" :can-import="role==='owner'&&detail.status==='draft'" :busy="busy"
            @adopt="clauses=>act('save_draft',{title:detail!.title,party:detail!.party,kind:detail!.kind,our_role:detail!.our_role||'',clauses,attachments:version!.attachments})" />
          <ContractDraftEditor v-if="tab==='body'&&canOwnerEditCurrent&&editingDraft" :key="detail.id+'-edit-'+detail.rev" :contract="detail" :types="types" :busy="busy"
            @save="draft=>act('save_draft',draft)" @submit="act('submit')" @review="contractChat(detail,'review',version?.number)" />
          <section v-if="tab==='body'&&!(canOwnerEditCurrent&&editingDraft)" class="panel section">
            <div class="between"><h2>合同正文</h2><div class="actions">
              <button v-if="canOwnerEditCurrent" type="button" class="secondary" :disabled="busy" @click="editingDraft=true">编辑 V{{version?.number}} 条款</button>
              <a v-if="role!=='owner'" class="secondary export-btn" :href="'/api/contracts/'+encodeURIComponent(detail.id)+'/export-docx?version='+(shownVersion?.number||1)">导出 Word</a>
              <select v-model.number="pickedVersion" aria-label="查看版本"><option v-for="v in detail.versions" :key="v.number" :value="v.number">V{{v.number}}</option></select>
            </div></div>
            <section v-if="detail.input_alerts?.length" class="guard-alert-box" role="alert">
              <div class="guard-alert-head"><strong>⚠ 输入安全扫描告警（{{detail.input_alerts.length}} 项）</strong><a v-if="detail.source_file" :href="'/api/contracts/'+encodeURIComponent(detail.id)+'/source-file'">下载原件核对 →</a></div>
              <ul><li v-for="(a,idx) in detail.input_alerts" :key="idx"><span class="guard-pill" :class="a.level">{{a.category}}</span><span>{{a.detail}}</span><code v-if="a.sample">「{{a.sample}}」</code></li></ul>
            </section>
            <div v-if="detail.deal_context || shownVersion?.rule_alerts?.length || shownVersion?.intake_missing?.length" class="ctx-strip">
              <div class="ctx-pills">
                <button v-if="detail.deal_context" type="button" class="ctx-pill" :class="{on:ownerBodyDrawer==='context'}" @click="ownerBodyDrawer=ownerBodyDrawer==='context'?'':'context'">交易背景与底线 <i aria-hidden="true">{{ownerBodyDrawer==='context'?'▴':'▾'}}</i></button>
                <button v-if="shownVersion?.rule_alerts?.length" type="button" class="ctx-pill warn" :class="{on:ownerBodyDrawer==='rules'}" @click="ownerBodyDrawer=ownerBodyDrawer==='rules'?'':'rules'">规则预检 · {{shownVersion.rule_alerts.length}} 项 <i aria-hidden="true">{{ownerBodyDrawer==='rules'?'▴':'▾'}}</i></button>
                <button v-if="shownVersion?.intake_missing?.length" type="button" class="ctx-pill" :class="{on:ownerBodyDrawer==='missing'}" @click="ownerBodyDrawer=ownerBodyDrawer==='missing'?'':'missing'">待确认事项 · {{shownVersion.intake_missing.length}} 项 <i aria-hidden="true">{{ownerBodyDrawer==='missing'?'▴':'▾'}}</i></button>
              </div>
              <div v-if="ownerBodyDrawer==='context'&&detail.deal_context" class="ctx-drawer"><p class="ctx-text">{{detail.deal_context}}</p></div>
              <ul v-else-if="ownerBodyDrawer==='rules'&&shownVersion?.rule_alerts?.length" class="ctx-drawer ctx-list">
                <li v-for="(ra,idx) in shownVersion.rule_alerts" :key="idx"><span class="guard-pill" :class="ra.level">{{ra.rule}}</span><b>{{ra.clause==='0'?'合同前文':'第 '+ra.clause+' 条'}}</b><span>{{ra.detail}}</span></li>
              </ul>
              <ul v-else-if="ownerBodyDrawer==='missing'&&shownVersion?.intake_missing?.length" class="ctx-drawer ctx-bullets">
                <li v-for="m in shownVersion.intake_missing" :key="m">{{m}}</li>
              </ul>
            </div>
            <div v-if="role==='owner'" class="owner-a4-desk">
              <div class="owner-a4-paper">
                <div class="owner-a4-topmeta">
                  <span>合同编号：{{detail.id}}</span>
                  <span>版本：V{{shownVersion?.number||version?.number||1}}</span>
                </div>
                <h1 class="owner-a4-title">{{detail.title}}</h1>
                <div class="owner-a4-sub">
                  <span>{{types[detail.kind]?.name}}</span>
                  <span>·</span>
                  <span>相对方：{{detail.party||'待确认'}}</span>
                </div>
                <div class="owner-a4-rule"></div>

                <div class="owner-a4-body">
                  <article v-for="clause in shownVersion?.clauses" :key="clause.id" class="owner-a4-clause">
                    <h3><span v-if="clause.id!=='0'">第 {{clause.id}} 条　</span>{{clause.heading}}</h3>
                    <p>{{clause.text}}</p>
                  </article>
                </div>

                <div v-if="shownVersion?.attachments?.length" class="owner-a4-attach">
                  <div class="owner-a4-attach-sep"><span>合 同 附 件</span></div>
                  <article v-for="attachment in shownVersion.attachments" :key="attachment.id" class="owner-a4-clause">
                    <h3>附件 {{attachment.id}}　{{attachment.heading}}</h3>
                    <p>{{attachment.text}}</p>
                  </article>
                </div>

                <div class="owner-a4-sign">
                  <div class="owner-a4-sign-note">（以下无正文，为本合同签署页）</div>
                  <div class="owner-a4-sign-grid">
                    <div>
                      <p><b>甲方（盖章）：</b></p>
                      <p>法定代表人 / 授权代表：</p>
                      <p>签署日期：　　年　　月　　日</p>
                    </div>
                    <div>
                      <p><b>乙方（签字 / 盖章）：</b></p>
                      <p>法定代表人 / 授权代表：</p>
                      <p>签署日期：　　年　　月　　日</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <template v-else>
              <div class="compact-document"><article v-for="clause in shownVersion?.clauses" :key="clause.id"><h3><small v-if="clause.id!=='0'">第 {{clause.id}} 条</small>{{clause.heading}}</h3><p>{{clause.text}}</p></article></div>
              <div v-for="attachment in shownVersion?.attachments" :key="attachment.id" class="clause"><strong>附件 {{attachment.id}} · {{attachment.heading}}</strong><p>{{attachment.text}}</p></div>
            </template>
            <div v-if="role==='reviewer'&&detail.status==='review'&&shownVersion?.number===version?.number" class="action-area">
              <label>选择需修订的条款<select v-model="selectedClause"><option v-for="row in version?.clauses" :key="row.id" :value="row.id">{{row.heading}}</option></select></label>
              <label>退回原因<select v-model="feedback"><option value="">选择原因</option><option v-for="reason in returnReasons" :key="reason">{{reason}}</option></select></label>
              <div class="actions"><button class="secondary" :disabled="busy||!feedback" @click="act('review',{decision:'return',clause:selectedClause,text:feedback})">退回给 Agent 修订</button><button class="primary" :disabled="busy" @click="act('review',{decision:'pass'})">法务复核通过</button></div>
            </div>

          </section>
          <section v-if="tab==='analysis'" class="panel section">
            <h2>审查清单</h2><p>按合同类型生成 · {{types[detail.kind]?.name}} · V{{analysis?.version}} · 配置 {{analysis?.config}}</p>
            <details v-if="analysis?.fields.length"><summary>查看业务字段与候选原文</summary><dl class="fields"><template v-for="field in analysis.fields" :key="field.name"><dt>{{field.name}}</dt><dd>{{field.clause?'第 '+field.clause+' 条 · '+field.value:'待补充'}}</dd></template></dl></details>
            <div v-for="item in analysis?.items" :key="item.check" class="clause"><div class="between"><strong>{{item.check}}</strong><span class="badge">{{item.status}}</span></div><p v-for="source in item.sources" :key="source.id">V{{item.version}} · 第 {{source.id}} 条 {{source.excerpt}}</p><p v-if="!item.sources.length">未匹配到候选条款，请人工核对。</p></div>
            <div v-if="detail.status==='review'&&role==='reviewer'" class="action-area">
              <label>选择需要辅助审查的条款<select v-model="selectedClause"><option v-for="row in version?.clauses" :key="row.id" :value="row.id">{{row.heading}}</option></select></label>
              <button class="secondary" :disabled="busy" @click="act('assess',{clause:selectedClause})">辅助审查条款</button>
            </div>
            <article v-for="run in assessments" :key="run.id" class="clause">
              <div class="between"><strong>AI 审查建议 · V{{run.version}} 第 {{run.clause}} 条</strong><span class="badge">{{run.status==='failed'?'执行失败':'待人工核实'}}</span></div>
              <p v-if="run.error">{{serviceMessage(run.error)}}</p><p v-if="run.proposal">{{run.proposal}}</p>
              <p v-for="source in run.evidence" :key="source.kind+source.id">{{source.title}} · {{source.text}}</p>
            </article>
          </section>
          <ReturnComparison v-if="tab==='revision'&&showReturnComparison" :contract="detail" :job="returnJob" :busy="busy" @refresh="loadDesk" @accept="(id,business_texts,edits)=>act('accept_return',{id,business_texts,edits})" @save-clause="saveReturnClause" @legacy-accept="id=>act('accept',{id})" @open-legacy="id=>act('open_prepared_revision',{id})" @retry="retry" />
          <section v-else-if="tab==='revision'" class="panel section">
            <div class="between"><h2>修订工作区</h2><span class="mono">当前 V{{version?.number}}</span></div>
            <div v-if="currentReview" class="callout"><strong>{{currentReview.source==='approval'?'审批退回':'法务退回'}} · V{{currentReview.version}} 第 {{currentReview.clause}} 条</strong><p>{{currentReview.text}}</p></div>
            <div v-if="revisions.length" class="action-area"><label>查看运行记录<select v-model="selectedRun"><option value="">最新记录</option><option v-for="r in [...revisions].reverse()" :key="r.id" :value="r.id">{{modeName[r.mode]}} · V{{r.version}} · {{runStatus[r.status]}}</option></select></label></div>
            <div v-if="activeRun" class="run">
              <div class="between"><h3>{{modeName[activeRun.mode]}}</h3><span class="badge">{{runStatus[activeRun.status]}}</span></div>
              <p v-if="activeRun.error">{{serviceMessage(activeRun.error)}}</p><p v-if="activeRun.session" class="mono">运行会话 {{activeRun.session}}</p>
              <div v-if="activeRun.evidence.length" class="evidence"><article v-for="item in activeRun.evidence" :key="item.kind+item.id"><div class="overline">V{{activeRun.version}} · {{item.kind==='attachment'?'附件 '+item.id:'第 '+item.id+' 条'}}</div><strong>{{item.title}}</strong><p>{{item.text}}</p></article></div>
              <details v-if="activeRun.events.length"><summary>查看{{activeRun.mode==='demo'?'模拟':''}}工具记录</summary><ol><li v-for="(event,i) in activeRun.events" :key="i">{{event.tool}} · {{event.outcome}}</li></ol></details>
              <div v-if="activeRun.proposal&&originalClause" class="evidence diff"><article><strong>原条款 · V{{activeRun.version}}</strong><p>{{diff.head}}<del>{{diff.old}}</del>{{diff.tail}}</p></article><article><strong>拟修订条款</strong><p>{{diff.head}}<ins>{{diff.new}}</ins>{{diff.tail}}</p></article></div>
              <div v-if="role==='reviewer'&&activeRun.status==='waiting'" class="action-area">
                <h3>选择修订依据</h3>
                <button v-for="evidence in activeRun.evidence" :key="evidence.kind+evidence.id" class="secondary" :disabled="busy"
                  @click="act('resolve_source',{id:activeRun.id,kind:evidence.kind,source:evidence.id})">按{{evidence.kind==='attachment'?'附件 '+evidence.id:'第 '+evidence.id+' 条'}}重新生成</button>
              </div>
              <div v-if="role==='owner'&&detail.status==='returned'&&['ready','waiting'].includes(activeRun.status)" class="actions pad-top"><button class="secondary" :disabled="busy" @click="act('reject',{id:activeRun.id})">驳回</button><button v-if="activeRun.status==='ready'" class="primary" :disabled="busy" @click="act('accept',{id:activeRun.id})">采纳并生成新版本</button></div>
            </div>
            <div v-if="!activeRun&&!currentReview" class="empty">暂无修订记录。法务退回具体条款后可发起修订。</div>
          </section>
          <section v-if="tab==='obligations'" class="panel section owner-ob-panel">
            <header class="owner-ob-head">
              <div class="owner-ob-title-wrap">
                <h2>履约事项</h2>
                <span v-if="detail.obligations.length" class="owner-ob-progress">
                  已完成 {{detail.obligations.filter(o=>o.status==='done'||o.display_status==='done').length}} / {{detail.obligations.length}} 项
                </span>
              </div>
              <div class="owner-ob-head-right">
                <a v-if="detail.signature?.proof_id" class="owner-ob-proof-pill" :href="'/api/contracts/'+encodeURIComponent(detail.id)+'/proof-files/'+encodeURIComponent(detail.signature.proof_id)" :download="detail.signature.proof">
                  签署凭证：{{detail.signature.proof}} ↓
                </a>
                <span v-else-if="detail.signature" class="owner-ob-proof-pill">签署凭证：{{detail.signature.proof}}</span>
                <span v-if="detail.signature" class="owner-ob-ver-pill">签署版 V{{detail.signature.version}}</span>
              </div>
            </header>

            <div v-if="!detail.signature" class="empty">登记签署后可以确认合同义务。</div>

            <div v-else-if="detail.obligations.length" class="owner-ob-grid">
              <article
                v-for="item in detail.obligations"
                :key="item.id"
                class="owner-ob-card"
                :class="'st-' + (item.display_status || item.status)"
              >
                <div class="owner-ob-card-top">
                  <div class="owner-ob-card-title">
                    <span class="owner-ob-cl-tag">{{item.source_kind==='attachment'?'附件 '+item.clause:'第 '+item.clause+' 条'}}</span>
                    <strong>{{item.kind}}</strong>
                    <span v-if="item.amount" class="owner-ob-amount">¥{{item.amount}}</span>
                  </div>
                  <span class="owner-ob-status" :class="item.display_status||item.status">
                    <i aria-hidden="true"></i>{{taskStatus[item.display_status||item.status]}}
                  </span>
                </div>

                <p class="owner-ob-source">{{item.source}}</p>

                <div class="owner-ob-meta">
                  <span>负责人：{{roles.operator}}</span>
                  <span v-if="item.deadline||item.due">· 到期 {{item.deadline||item.due}}</span>
                  <span v-if="item.offset!==null&&!item.deadline">· 前置完成后 {{item.offset}} 日内</span>
                  <span v-if="item.after">· 前置 {{detail.obligations.find(x=>x.id===item.after)?.kind}}</span>
                </div>

                <div v-if="item.proof" class="owner-ob-proof-row">
                  <span>完成凭证：</span>
                  <a v-if="item.proof_id" :href="'/api/contracts/'+encodeURIComponent(detail.id)+'/proof-files/'+encodeURIComponent(item.proof_id)" :download="item.proof">{{item.proof}} ↓</a>
                  <span v-else>{{item.proof}}</span>
                </div>
                <p v-for="entry in item.history.filter(x=>x.event!=='确认完成')" :key="entry.at+entry.proof" class="owner-ob-hist">
                  {{entry.event}} · {{entry.proof}} <span v-if="entry.new_due"> · {{entry.old_due||'原到期日待定'}} → {{entry.new_due}}</span>
                </p>
              </article>
            </div>
            <div v-else class="empty">当前合同暂无待跟踪的履约义务。</div>
          </section>
          <section v-if="tab==='history'" class="panel section">
            <div class="between"><h2>流转记录</h2><span class="badge">{{detail.events.length}} 条留痕</span></div>
            <ol class="history-trail">
              <li v-for="(e,i) in [...detail.events].reverse()" :key="i">
                <div class="history-main"><strong>{{({create:'创建合同',submit:'提交送审',withdraw:'撤回送审',reopen_approved:'签前退回修订',void_contract:'作废合同',review:'法务复核',manual_review:'法务人工复核',save_review_clause:'保存人工核对条款',check_previous_issue:'复核上轮问题',run:'发起修订任务',resolve:'确认改写口径',resolve_source:'确认修订依据',accept:'采纳修订',accept_return:'采纳整版修订',handoff_suggestions:'确认 AI 修改并退回',complete_return:'补充本轮法务意见',reject:'驳回建议',approve:'审批通过',return_approval:'审批退回',sign:'登记签署',cancel_signing:'撤销签署邀请',import_obligations:'核对 AI 履约义务',confirm_empty_plan:'确认无需跟踪义务',confirm_manual_plan:'人工核对签署版',submit_rectification:'提交复验',activate:'确认履约义务',complete:'确认完成',record_ticket:'登记工单响应',amend_due:'补充协议变更期限',exclude_obligation:'排除候选义务',return_proof:'验收退回',archive:'合同归档',classify:'更新合同类型',save_draft:'保存草稿修订',add_obligation:'补充履约义务',agent_draft:'生成修订草稿'} as Record<string,string>)[e.event]||e.event}} <small v-if="e.version">· V{{e.version}}</small></strong>
                  <p v-if="e.reason" class="history-reason">{{e.reason}}</p></div>
                <span class="history-meta">{{e.name||roles[e.role]}} · {{new Date(e.at).toLocaleString('zh-CN')}}</span>
              </li>
            </ol>
          </section>
        </template>
      </div>
    </main>

    <CommandPalette
      :open="paletteOpen"
      :role="role"
      :roles="roles"
      :contracts="paletteContracts"
      :scope-hint="paletteScopeHint"
      :status-labels="status"
      :nav-items="paletteNavItems"
      @close="paletteOpen = false"
      @navigate="runPaletteNav"
      @open-contract="openPaletteContract"
    />
  </div>
</template>
