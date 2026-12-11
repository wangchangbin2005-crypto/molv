<script setup lang="ts">
import {computed, nextTick, onMounted, onUnmounted, ref, watch} from 'vue'
import PolicySources from './PolicySources.vue'
import type {Clause, PolicySource} from './types'

type Advice = {policy_sources?:PolicySource[];question:string;clause?:string;before?:string;after?:string}
export type PlaceholderFocus = {
  clauseId: string
  heading: string
  placeholder: string
  sentence: string
  whatToFill: string
  requirement: string
  matchedIssue: string
  nonce: number
}
const props=defineProps<{
  clauses:Clause[];missing:string[];busy:boolean;preview:string
  focus?: PlaceholderFocus | null
  suggest:(issue:string,facts:string)=>Promise<Advice>
}>()
const emit=defineEmits<{apply:[id:string,before:string,after:string,issue:string];pending:[issue:string]}>()
const reviewing=defineModel<boolean>('reviewing',{required:true})
onMounted(()=>{reviewing.value=false})
const boxRef=ref<HTMLElement|null>(null)
const activeFocus=ref<PlaceholderFocus|null>(null)
const chosen=ref('')
const advice=ref<Advice>()
const edited=ref('')
const facts=ref('')
const loading=ref(false)
const error=ref('')
const resolved=ref('')

watch(() => props.focus?.nonce, async () => {
  if (!props.focus) return
  activeFocus.value = props.focus
  resolved.value = ''
  error.value = ''
  facts.value = ''
  clear()
  chosen.value = ''
  await nextTick()
  boxRef.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
})

function generateFromFocus() {
  const f = activeFocus.value
  if (!f) return
  chosen.value = `第${f.clauseId}条「${f.heading}」中的${f.placeholder}（原文：${f.sentence}）。需补充：${f.whatToFill}`
  void generate()
}

function exitFocus() {
  activeFocus.value = null
  clear()
  chosen.value = ''
}
const target=computed(()=>props.clauses.find(c=>c.id===advice.value?.clause))
const pending=computed(()=>/【[^】]*(?:待核实|待确认|待填写|待补充)[^】]*】/.test(edited.value))
const canApply=computed(()=>!props.busy&&Boolean(edited.value.trim())&&edited.value.trim()!==advice.value?.before?.trim())
const cache=new Map<string,{suggestion:Advice;text:string}>()
let requestNumber=0
onUnmounted(()=>{requestNumber++})
function clear(){
  advice.value=undefined;edited.value='';error.value='';reviewing.value=false
}
function selectIssue(value:string){
  if(advice.value)cache.set(chosen.value,{suggestion:advice.value,text:edited.value})
  clear();chosen.value=value;resolved.value='';facts.value=''
  const saved=cache.get(value)
  if(saved&&props.clauses.some(c=>c.id===saved.suggestion.clause&&saved.suggestion.before&&c.text.split(saved.suggestion.before).length===2)){
    advice.value=saved.suggestion;edited.value=saved.text;reviewing.value=true
  }else if(value)void generate()
}
async function generate(){
  if(!chosen.value||props.busy)return
  const number=++requestNumber
  clear();loading.value=true;reviewing.value=true
  try{
    const result=await props.suggest(chosen.value,facts.value.trim())
    if(number!==requestNumber)return
    if(result.question?.trim()){advice.value=result;return}
    if(!result.before||!result.after||!props.clauses.some(c=>c.id===result.clause&&c.text.split(result.before!).length===2))
      throw new Error('未能生成与当前原文匹配的建议，请重试或保留给法务核对。')
    advice.value=result;edited.value=result.after
  }catch(e){
    if(number===requestNumber){error.value=e instanceof Error?e.message:'建议生成失败，请重试。';reviewing.value=false}
  }finally{if(number===requestNumber)loading.value=false}
}
function apply(){
  const change=advice.value
  if(!canApply.value)return
  if(!change?.before||!target.value||target.value.text.split(change.before).length!==2){
    clear();error.value='原文已变化，请重新生成建议。';return
  }
  const heading=target.value.heading
  const keep=pending.value
  emit('apply',target.value.id,change.before,edited.value.trim(),activeFocus.value?.matchedIssue || chosen.value)
  if(keep && (activeFocus.value?.matchedIssue || chosen.value))emit('pending',activeFocus.value?.matchedIssue || chosen.value)
  cache.delete(chosen.value);clear();chosen.value='';activeFocus.value=null
  resolved.value='已更新「'+heading+'」。'+(keep?'未核实字段已保留在待办中。':'可继续点击右侧【待确认】或选择其他事项。')
}
</script>
<template>
  <section v-if="missing.length||resolved||activeFocus" ref="boxRef" class="refine-box" aria-label="完善待确认事项">
    <header>
      <h3>完善待确认事项</h3>
      <button v-if="activeFocus && missing.length" type="button" class="fg-switch" @click="exitFocus">查看全部 {{missing.length}} 项 ▾</button>
      <span v-else>{{missing.length}} 项待办</span>
    </header>

    <p v-if="resolved" role="status" class="saved">{{resolved}}</p>

    <!-- Mode A: Direct Placeholder Focus (When User Clicked a 【待确认】 on the Right) -->
    <div v-if="activeFocus" class="focus-guide">
      <div class="fg-head">
        <span class="fg-clause">第 {{activeFocus.clauseId}} 条 · {{activeFocus.heading}}</span>
        <button type="button" class="fg-close" aria-label="关闭定位" @click="exitFocus">×</button>
      </div>
      <p class="fg-quote">原文：{{activeFocus.sentence}}</p>
      <div class="fg-rows">
        <div><b>需补充内容</b><span>{{activeFocus.whatToFill}}</span></div>
        <div><b>合规与填写要求</b><span>{{activeFocus.requirement}}</span></div>
      </div>
      <div v-if="!advice" class="fg-input-row">
        <textarea v-model="facts" rows="2" maxlength="3000" placeholder="直接输入你要补充的具体信息（或留空让 AI 生成标准建议）…" />
        <div class="fg-actions">
          <button type="button" class="primary" :disabled="busy||loading" @click="generateFromFocus">
            {{loading?'正在生成改文…':facts.trim()?'填入并生成改文 →':'生成标准条款建议 →'}}
          </button>
        </div>
      </div>
    </div>

    <!-- Mode B: Classic Missing-Item Selector (Only Shown When Not Focused on a Clicked Placeholder) -->
    <template v-else-if="missing.length">
      <label for="draft-issue">选择待办事项（或直接点击右侧正文中的【待确认】）</label>
      <select id="draft-issue" :value="chosen" :disabled="busy||loading" @change="selectIssue(($event.target as HTMLSelectElement).value)">
        <option value="">选择事项，自动生成条款建议</option>
        <option v-for="(m,i) in missing" :key="i" :value="m">{{i+1}}. {{m}}</option>
      </select>
    </template>

    <!-- Unified AI Refinement Output (Shared by Both Modes, Zero Duplication) -->
    <p v-if="loading" :class="{'model-preview':preview}" role="status">{{preview||'正在对照草稿与制度库生成建议…'}}</p>
    <div v-if="advice?.question" class="question"><label for="business-answer">{{advice.question}}</label>
      <textarea id="business-answer" v-model="facts" rows="2" maxlength="3000" placeholder="填写已经确认的业务事实" />
      <button type="button" class="primary" :disabled="busy||!facts.trim()" @click="generate">根据补充生成改文</button>
      <button type="button" class="plain" @click="activeFocus ? exitFocus() : selectIssue('')">保留待核实</button></div>
    <template v-else-if="advice">
      <p><strong>拟修改「{{target?.heading}}」</strong></p>
      <PolicySources :sources="advice.policy_sources||[]" />
      <div class="refine-diff"><div><b>当前原文</b><p>{{advice.before}}</p></div>
        <div><label for="draft-proposal">建议条款 · 可直接编辑</label><textarea id="draft-proposal" v-model="edited" rows="4" maxlength="6000" /></div></div>
      <p v-if="pending">带有【待核实】的字段可稍后补齐，采纳后仍会保留在待办中。</p>
      <div class="actions"><button type="button" class="primary" :disabled="!canApply" @click="apply">采纳并更新草稿</button><button type="button" class="plain" @click="activeFocus ? (clear()) : selectIssue('')">暂不采纳</button></div>
    </template>
    <p v-if="error" role="alert" class="error">{{error}}</p>
    <button v-if="error" type="button" class="secondary" :disabled="busy" @click="activeFocus ? generateFromFocus() : generate()">重新生成建议</button>
  </section>
</template>
<style scoped>
.refine-box {
  margin: 12px 0 16px;
  padding: 16px 18px;
  background: #111216;
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-radius: 12px;
  color: #edf0f5;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06);
}
header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
header strong, header h3 { color: #f5f6f9; }
header span { font-size: 12px; color: rgba(255, 255, 255, 0.52); }
.refine-box label { display: block; margin: 10px 0 5px; font-size: 12px; color: rgba(255, 255, 255, 0.68); }
select {
  width: 100%;
  text-overflow: ellipsis;
  background: #0b0c10;
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: #f3f4f8;
  border-radius: 8px;
}
.refine-box textarea {
  display: block;
  padding: 9px 11px;
  background: #0b0c10;
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: #f3f4f8;
  border-radius: 8px;
}
.refine-box textarea:focus,
.refine-box select:focus {
  outline: none;
  border-color: rgba(244, 198, 104, 0.52);
}
.refine-box button { margin-top: 8px; }
.refine-diff {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0;
  margin-top: 10px;
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-radius: 10px;
  overflow: hidden;
  background: #0c0d11;
}
.refine-diff > div {
  padding: 12px 14px;
  background: transparent;
}
.refine-diff > div + div {
  border-left: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(52, 211, 153, 0.03);
}
.refine-diff b { font-size: 12px; color: rgba(255, 255, 255, 0.62); }
.refine-diff p { color: #d6dae2; font-size: 13px; line-height: 1.65; }
.refine-diff label { font-weight: 650; margin: 0 0 6px; color: #7ee7c0; }
.refine-diff textarea { width: 100%; field-sizing: content; min-height: 6em; max-height: 22em; line-height: 1.6; }
.refine-box .saved { color: #6ee7b7; }
.refine-box .error {
  padding: 9px 12px;
  border-radius: 8px;
  background: rgba(248, 113, 113, 0.10);
  border: 1px solid rgba(248, 113, 113, 0.28);
  color: #fca5a5;
}
.focus-guide { margin:10px 0 12px; padding:12px 13px; border-radius:12px; background:rgba(245,154,8,.10); border:1px solid rgba(248,196,86,.35); display:grid; gap:8px; }
.fg-head { display:flex; align-items:center; justify-content:space-between; gap:8px; }
.fg-switch { margin:0!important; padding:2px 8px!important; border-radius:999px!important; border:1px solid rgba(255,255,255,.16)!important; background:rgba(255,255,255,.06)!important; color:rgba(255,255,255,.78)!important; font-size:11.5px; }
.fg-switch:hover { color:#fff!important; border-color:rgba(248,196,86,.45)!important; }
.fg-clause { font-size:12px; font-weight:750; color:#f8c456; }
.fg-close { margin:0!important; padding:0 5px!important; border:0!important; background:transparent!important; color:rgba(255,255,255,.55)!important; font-size:15px; line-height:1; }
.fg-close:hover { color:#fff!important; }
.fg-quote { margin:0; font-size:12px; line-height:1.55; color:rgba(255,255,255,.76); padding:6px 9px; border-radius:8px; background:rgba(0,0,0,.22); }
.fg-rows { display:grid; gap:6px; font-size:12px; line-height:1.5; }
.fg-rows>div { display:grid; gap:2px; }
.fg-rows b { font-size:11px; color:#f8c456; opacity:.9; }
.fg-rows span { color:rgba(255,255,255,.88); }
.fg-input-row { display:grid; gap:6px; margin-top:2px; }
.fg-actions { display:flex; justify-content:flex-end; }
@media(max-width:700px){
  .refine-diff { grid-template-columns: 1fr; }
  .refine-diff > div + div { border-left: 0; border-top: 1px solid rgba(255, 255, 255, 0.08); }
}
</style>
