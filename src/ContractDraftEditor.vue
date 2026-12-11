<script setup lang="ts">
import {computed, ref} from 'vue'
import type {Contract, Clause} from './types'

const props=defineProps<{contract:Contract; types:Record<string,{name:string}>; busy:boolean}>()
const emit=defineEmits<{save:[draft:{title:string; party:string; kind:string; our_role:string; clauses:Clause[]; attachments:Clause[]}]; submit:[]; review:[]}>()
const saved=props.contract.versions.at(-1)!
const roleOptions=['','甲方（采购/发包方）','乙方（供应/服务方）','许可方','被许可方']
const draft=ref({
  title:props.contract.title, party:props.contract.party, kind:props.contract.kind, our_role:props.contract.our_role||'',
  clauses:saved.clauses.map(item=>({...item})), attachments:saved.attachments.map(item=>({...item})),
})
const changed=computed(()=>draft.value.title!==props.contract.title||draft.value.party!==props.contract.party||
  draft.value.kind!==props.contract.kind||draft.value.our_role!==(props.contract.our_role||'')||JSON.stringify(draft.value.clauses)!==JSON.stringify(saved.clauses)||
  JSON.stringify(draft.value.attachments)!==JSON.stringify(saved.attachments))
const savedVersion=saved.number

function append(rows:Clause[], attachment=false) {
  let next=rows.length+1
  while(rows.some(item=>item.id===(attachment?'A'+next:String(next))))next++
  rows.push({id:attachment?'A'+next:String(next),heading:'',text:''})
}
</script>

<template>
  <section class="panel section">
    <div class="between"><h2>完善合同草稿</h2><span class="badge">已保存 V{{savedVersion}}</span></div>
    <form class="action-area draft-editor" @submit.prevent="emit('save',draft)">
      <div class="assign-grid">
        <label>合同名称<input v-model="draft.title" required maxlength="160"></label>
        <label>相对方<input v-model="draft.party" required maxlength="160"></label>
        <label>合同类型<select v-model="draft.kind"><option v-for="(info,id) in types" :key="id" :value="id">{{info.name}}</option></select></label>
        <label>我方立场<select v-model="draft.our_role"><option v-for="opt in roleOptions" :key="opt" :value="opt">{{opt||'未指定（中立）'}}</option></select></label>
      </div>
      <div class="between"><h3>合同正文</h3><button type="button" class="plain" :disabled="busy||draft.clauses.length>=300" @click="append(draft.clauses)">添加条款</button></div>
      <fieldset v-for="(row,index) in draft.clauses" :key="row.id" class="draft-block">
        <legend>第 {{row.id}} 条</legend>
        <label>标题<input v-model="row.heading" maxlength="200" required></label>
        <label>正文<textarea v-model="row.text" rows="3" maxlength="100000" required></textarea></label>
        <button v-if="draft.clauses.length>1" type="button" class="plain" :disabled="busy" @click="draft.clauses.splice(index,1)">移除此条款</button>
      </fieldset>
      <div class="between"><h3>附件</h3><button type="button" class="plain" :disabled="busy||draft.attachments.length>=30" @click="append(draft.attachments,true)">添加附件</button></div>
      <fieldset v-for="(row,index) in draft.attachments" :key="index" class="draft-block">
        <legend>附件 {{index+1}}</legend>
        <label>附件编号<input v-model="row.id" maxlength="40" required></label>
        <label>附件标题<input v-model="row.heading" maxlength="200" required></label>
        <label>附件正文<textarea v-model="row.text" rows="3" maxlength="100000" required></textarea></label>
        <button type="button" class="plain" :disabled="busy" @click="draft.attachments.splice(index,1)">移除此附件</button>
      </fieldset>
      <div class="actions">
        <button class="secondary" :disabled="busy||!changed">保存草稿</button>
        <button type="button" class="secondary" :disabled="busy||changed" @click="emit('review')">智能预审</button>
        <button type="button" class="primary" :disabled="busy||changed" @click="emit('submit')">提交 V{{savedVersion}} 法务审查</button>
      </div>
      <p v-if="changed" role="status">有未保存的变更，请先保存再送审或预审。</p>
    </form>
  </section>
</template>

<style scoped>
.draft-editor h3,.draft-editor p { margin:0; }
.draft-block { min-width:0; border:1px solid #dbe5dc; border-radius:7px; padding:13px; display:grid; gap:9px; }
.draft-block legend { padding:0 5px; color:#42594c; }
.draft-block button { justify-self:start; }
</style>
