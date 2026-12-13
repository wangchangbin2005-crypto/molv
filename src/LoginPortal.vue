<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import BrandLogo from './BrandLogo.vue'
import LoginIntroCurtain from './LoginIntroCurtain.vue'
import LocaleToggle from './LocaleToggle.vue'
import { locale, t, translateString } from './i18n'
import type { Role } from './types'

const props = defineProps<{
  localRoles: boolean
  setupAvailable: boolean
  loading: boolean
  busy: boolean
  error: string
  loginForm: { username: string; password: string }
  setupForm: { org: string; password: string }
}>()

const emit = defineEmits<{
  enterRole: [role: Role]
  signIn: []
  initialize: []
}>()
const selectedRole = ref<Role>('owner')
const rememberRole = ref(true)
const showPassword = ref(false)
const motion = !matchMedia('(prefers-reduced-motion: reduce)').matches
const showIntro = ref(motion)
const roles = {
  owner: { name:['业务经办人','Business owner'], tag:['起草与签署','Draft & sign'], steps:[0,3], color:'#f4cb85',
    label:['合同起草','Drafting'], detail:['按业务需求生成服务条款','Draft service terms from a brief'] },
  reviewer: { name:['法务审查','Legal reviewer'], tag:['审查与风控','Review risks'], steps:[1], color:'#91dfc4',
    label:['条款核查','Clause review'], detail:['验收期限尚未明确','Acceptance deadline missing'] },
  approver: { name:['合同审批','Approver'], tag:['决策与签批','Decide & approve'], steps:[2], color:'#a9ceff',
    label:['审批摘要','Decision brief'], detail:['付款条件为验收通过后 30 天','Payment due 30 days after acceptance'] },
  operator: { name:['履约负责人','Fulfillment lead'], tag:['履约与归档','Track & archive'], steps:[4,5], color:'#ffb580',
    label:['履约跟踪','Obligation tracking'], detail:['验收通过后启动付款倒计时','Payment clock starts on acceptance'] }
}
const phases = [['起草','Draft'],['审查','Review'],['审批','Approve'],['签署','Sign'],['履约','Fulfill'],['归档','Archive']]
const demoRole = computed(() => props.localRoles ? selectedRole.value : 'owner')
const active = computed(() => roles[demoRole.value])
const pick = (words:string[]) => words[locale.value === 'en' ? 1 : 0]

onMounted(() => {
  try {
    const saved = localStorage.getItem('molu-last-role') || localStorage.getItem('qixing-last-role')
    if (saved && Object.hasOwn(roles,saved)) selectedRole.value = saved as Role
    rememberRole.value = localStorage.getItem('molu-remember') !== 'no'
  } catch { /* Private browsing may disable storage. */ }
})

function enterSelected() {
  if (props.busy) return
  try {
    localStorage.setItem('molu-remember',rememberRole.value ? 'yes' : 'no')
    localStorage.removeItem('qixing-last-role')
    if (rememberRole.value) localStorage.setItem('molu-last-role',selectedRole.value)
    else localStorage.removeItem('molu-last-role')
  } catch { /* Sign-in also works without local storage. */ }
  emit('enterRole',selectedRole.value)
}
</script>

<template>
  <LoginIntroCurtain v-if="showIntro" @done="showIntro=false" />
  <main class="portal" data-no-i18n :inert="showIntro" :lang="locale" >
    <div class="ml-sky" aria-hidden="true">
      <video v-if="motion" muted autoplay playsinline poster="/cutora-plate.jpg" src="/cutora-loop.mp4" loop />
    </div>
    <div class="ml-frame">
      <header class="ml-mast">
        <div class="ml-brand"><BrandLogo :size="42"/>{{ t('墨律','MoLv') }}<small>{{ t('智能合同风控中枢','Contract AI Risk Hub') }}</small></div>
        <LocaleToggle/>
      </header>
      <div class="ml-layout">
        <section class="ml-story">
          <h1>{{ t('从一纸契约','One contract.') }}<br/><em>{{ t('到全程掌控','Every stage in focus.') }}</em></h1>
          <p>{{ t('AI 辅助起草、审查与履约，关键决策可追溯。','Draft, review and track contracts with AI.') }}</p>
          <div v-if="localRoles" class="ml-scene" :style="{'--tone':active.color}"  :key="demoRole" :class="demoRole">
            <div class="sheets" aria-hidden="true">
              <div class="ml-paper">
                <b>{{ t('技术服务合同','Service Agreement') }}</b>
                <i v-for="n in 7" :key="n" :class="{mark:n===({owner:3,reviewer:4,approver:5,operator:6})[demoRole]}"></i>
                <svg viewBox="0 0 92 32" fill="none"><path d="M1 25Q35 10 31 3T18 27Q21 29 42 7Q31 30 50 16T56 20L89 13" stroke="currentColor" stroke-width="1.6"/></svg>
              </div>
            </div>
            <div class="annotation" aria-live="polite">
              <small>{{ t('示例','Example') }} · {{ pick(active.label) }}</small>
              <strong>{{ pick(active.detail) }}</strong>
            </div>
          </div>
          <ol class="ml-track" :aria-label="t('合同流程','Contract lifecycle')">
            <li v-for="(phase,i) in phases" :key="i" :class="{lit:localRoles && active.steps.includes(i)}">{{ pick(phase) }}</li>
          </ol>
        </section>
        <section class="ml-panel" :class="{ 'ml-access': localRoles && !loading }" :aria-label="t('进入墨律','Access MoLv')" :aria-busy="busy || loading">
          <p v-if="loading" role="status">{{ t('正在连接工作区…','Connecting to your workspace…') }}</p>
          <form v-else-if="localRoles" @submit.prevent="enterSelected">
            <div class="ml-heading">
              <div>
                <span>{{ t('墨律 · 演示工作区','MoLv · Demo workspace') }}</span>
                <h2>{{ t('选择工作身份','Choose your role') }}</h2>
              </div>
              <svg class="skyline" viewBox="0 0 180 108" fill="none" aria-hidden="true">
                <g stroke="currentColor" stroke-width=".75">
                  <g v-for="([x,y,w],i) in [[1,79,30],[35,46,43],[83,9,52],[139,55,35]]" :key="i" :transform="'translate('+x+' '+y+')'">
                    <path :d="'M0 110V12L'+w*.68+' 0L'+w+' 10V110 M'+w*.68+' 0V110'"/>
                    <path v-for="n in 8" :key="n" :d="'M'+w*.068*n+' '+(12-1.2*n)+'V110'" opacity=".54"/>
                    <path v-for="n in 18" :key="n" :d="'M'+w*.68+' '+n*5+'l'+w*.32+' '+(10-n*.35)" opacity=".5"/>
                  </g>
                </g>
              </svg>
            </div>
            <div class="ml-choices" role="radiogroup" :aria-label="t('工作身份','Workspace role')">
              <label v-for="(role,key) in roles" :key="key" :class="{chosen:selectedRole===key}" >
                <input type="radio" name="role" :value="key" v-model="selectedRole" :disabled="busy"/>
                <strong>{{ pick(role.name) }}</strong><small>{{ pick(role.tag) }}</small>
              </label>
            </div>
            <label class="remember"><input type="checkbox" role="switch" v-model="rememberRole"/>{{ t('记住我的选择','Remember my role') }}</label>
            <p v-if="error" role="alert">{{ translateString(error) }}</p>
            <button class="ml-primary" :disabled="busy">{{ busy?t('正在进入…','Opening…'):t('进入工作台','Enter workspace') }}<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h16m-6-6 6 6-6 6"/></svg></button>
          </form>
          <form v-else @submit.prevent="setupAvailable?emit('initialize'):emit('signIn')">
            <h2>{{ setupAvailable?t('初始化工作区','Set up your workspace'):t('欢迎回来','Welcome back') }}</h2>
            <p>{{ setupAvailable?t('设置企业名称与经办人密码，系统将创建四个角色账号。','Enter your organization and set the owner password to create all four accounts.'):t('登录企业账号，继续处理合同。','Sign in with your work account to manage contracts.') }}</p>
            <label class="ml-field" v-if="setupAvailable">{{ t('企业名称','Organization') }}<input v-model="setupForm.org" required maxlength="100" autocomplete="organization" :placeholder="t('请输入企业名称','Organization name')"/></label>
            <label class="ml-field" v-else>{{ t('账号','Account') }}<input v-model="loginForm.username" required autocomplete="username" :placeholder="t('请输入账号','Username')"/></label>
            <div class="ml-field"><label for="portal-password">{{ setupAvailable?t('经办人密码','Owner password'):t('密码','Password') }}</label>
              <div class="password">
                <input id="portal-password" v-if="setupAvailable" v-model="setupForm.password" :type="showPassword?'text':'password'" required autocomplete="new-password" minlength="12" maxlength="256" :placeholder="t('至少 12 位','At least 12 characters')"/>
                <input id="portal-password" v-else v-model="loginForm.password" :type="showPassword?'text':'password'" required autocomplete="current-password" :placeholder="t('请输入密码','Password')"/>
                <button type="button" @click="showPassword=!showPassword">{{ showPassword?t('隐藏','Hide'):t('显示','Show') }}</button>
              </div>
            </div>
            <p v-if="error" role="alert">{{ translateString(error) }}</p>
            <button class="ml-primary" :disabled="busy">{{ setupAvailable?(busy?t('正在创建…','Creating…'):t('创建并进入','Create workspace')):(busy?t('正在登录…','Signing in…'):t('登录','Sign in')) }}</button>
          </form>
        </section>
      </div>
    </div>
  </main>
</template>
<style scoped>
.portal{position:relative;isolation:isolate;background:#090b10;color:#faf7ef;--gold:#efcc91;--soft:#b9bbc3;padding:0;min-height:100dvh}
.ml-sky{position:absolute;inset:0;z-index:-1;overflow:hidden;background:url(/cutora-plate.jpg) center/cover}
.ml-sky video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.ml-sky:after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,#080e1b66,transparent 24%,transparent 68%,#180e0666),radial-gradient(ellipse 56% 52% at 15% 52%,#060c18ac,transparent),linear-gradient(90deg,#10121a40,transparent 72%)}
.ml-frame{width:min(86%,1380px);margin:auto;min-height:100dvh;display:flex;flex-direction:column}
.ml-mast,.ml-brand,.ml-heading,.remember,.ml-primary{display:flex;align-items:center}
.ml-mast,.ml-heading{justify-content:space-between;gap:10px}
.ml-mast{padding:clamp(20px,4vh,48px) 0}
.ml-brand{gap:12px;font:600 25px Georgia,SimSun,serif;letter-spacing:.08em}
.ml-brand small{border-left:1px solid #ffffff3d;padding-left:16px;font:13px system-ui;letter-spacing:.09em;color:#e4d9c7}
.ml-layout{flex:1;display:grid;grid-template-columns:minmax(0,1fr) min(41%,472px);align-items:center;gap:9%;padding:24px 0 9vh}
.portal h1,.portal h2,.portal p{margin:0;color:inherit}
.portal h1{font:600 clamp(44px,4.45vw,74px)/1.22 'Songti SC',STZhongsong,SimSun,serif;letter-spacing:.055em}
.portal h1 em{color:#ffe2ac;font-style:normal}
.portal:lang(zh) h1 em{display:inline-flex;align-items:center;gap:.38em}
.portal:lang(zh) h1 em:before{content:"";width:.94em;height:2px;background:currentColor;opacity:.85}
.portal:lang(en) h1{font:400 clamp(42px,4.55vw,78px)/1.09 Georgia,serif;letter-spacing:-.05em}
.ml-story,.ml-brand{text-shadow:0 2px 18px #0009,0 1px 4px #0006}
.ml-story>p{margin-top:18px;font-size:clamp(15px,1.12vw,18px);color:#fff9ef;line-height:1.7;min-height:3.4em;animation:rise .4s ease-out}
.ml-scene{position:relative;height:clamp(205px,32vh,330px);display:flex;align-items:center;gap:10%;padding-left:7%;background:radial-gradient(ellipse at 29% 55%,color-mix(in srgb,var(--tone) 13%,transparent),transparent 59%);color:var(--tone)}
.sheets{position:relative;flex:none;width:min(34%,220px);transform:perspective(700px) rotateX(32deg) rotateZ(-17deg) skewX(9deg);animation:rise .35s ease-out}
.ml-paper,.sheets:before,.sheets:after{border:1px solid color-mix(in srgb,currentColor 65%,transparent);border-radius:8px;background:linear-gradient(145deg,#353638ef,#17191dfc);box-shadow:inset 0 0 24px #ffffff0b,0 14px 38px #0006}
.sheets:before,.sheets:after{content:"";position:absolute;inset:0;transform:translate(-6%,7%);opacity:.65}
.sheets:before{transform:translate(-12%,14%);opacity:.35}
.ml-paper{position:relative;z-index:1;overflow:hidden;padding:10%;font:600 clamp(12px,1.1vw,18px) Georgia,SimSun,serif}
.ml-paper i{display:block;height:2px;margin-top:5%;background:#ffffff4a}
.ml-paper i:nth-child(3n){width:69%}
.ml-paper .mark{background:currentColor;box-shadow:0 0 9px;animation:write .9s ease-out;transform-origin:left}
.ml-paper svg{display:block;margin:5% 0 0 auto;width:41%}
.reviewer .ml-paper:after{content:"";position:absolute;inset:0;background:linear-gradient(transparent 44%,#91dfc44a 49%,currentColor 50%,transparent 51%);animation:scan 2s ease both}
.operator .ml-paper i{margin-left:10%}
.operator .ml-paper i:before{content:"";display:block;width:5px;height:5px;background:currentColor;transform:translate(-11px,-2px)}
.approver .ml-paper i:nth-child(even){background:currentColor}
.annotation{position:relative;max-width:51%;padding:12px 0;animation:rise .45s ease-out}
.annotation:before{content:"";position:absolute;top:50%;right:106%;width:4vw;height:1px;background:currentColor;box-shadow:-2px 0 7px}
.annotation small{font-size:13px;letter-spacing:.05em}
.annotation strong{display:block;margin-top:6px;color:#fff;font-size:clamp(14px,1.14vw,18px);line-height:1.5;font-weight:500}

.ml-scene + .ml-track{margin-top:12px}
.ml-story:has(.ml-scene)>p{min-height:0}
.annotation{ text-shadow:0 1px 5px #000,0 1px 18px #000 }
.ml-track{
  display:flex;align-items:center;padding:0;margin:clamp(40px,8vh,120px) 0 0;
  list-style:none;max-width:590px;color:#fffaf1;
  font:500 clamp(18px,1.42vw,22px)/1.5 'Songti SC',STZhongsong,'Noto Serif CJK SC',SimSun,serif;
  letter-spacing:.065em;text-shadow:0 1px 4px #000b,0 2px 12px #0009
}
.ml-track:lang(en){font-family:Georgia,'Times New Roman',serif;font-size:clamp(17px,1.38vw,21px);letter-spacing:0}
.ml-track li{display:flex;align-items:center;flex:1 1 auto;white-space:nowrap}
.ml-track li:last-child{flex:none}
.ml-track li:not(:last-child):after{content:"";height:1px;flex:1;background:#ffeed0a6;margin:0 clamp(7px,.85vw,14px)}
.ml-track .lit{color:#ffe3a8;font-weight:700;text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:.38em}
.ml-panel{background:linear-gradient(125deg,#25262cdd,#10131ae8);backdrop-filter:blur(32px) saturate(.8);border:1px solid #fff3;box-shadow:0 24px 65px #100b0544,inset 0 1px #ffffff10;padding:clamp(26px,2.8vw,44px);border-radius:18px}
.ml-panel h2{font-size:clamp(22px,1.75vw,27px);font-weight:550;line-height:1.35;letter-spacing:.04em}
.ml-panel.ml-access{
  background:linear-gradient(145deg,#21252cdd,#11151ded 68%,#161820eb);
  border:1px solid #f9e7c435;border-radius:24px;
  box-shadow:0 28px 70px #080b1466,inset 0 1px #fff2;
  backdrop-filter:blur(34px) saturate(.65);
  padding:clamp(26px,2.5vw,40px);
}
.ml-heading{position:relative;isolation:isolate;padding-bottom:24px}
.ml-heading span{display:block;color:#e2c18b;font-size:12px;letter-spacing:.14em}
.portal:lang(en) .ml-heading span{letter-spacing:.06em}
.ml-heading h2{margin-top:9px;font:600 clamp(25px,2.1vw,33px)/1.3 Georgia,'Songti SC',STZhongsong,SimSun,serif;letter-spacing:.04em}
.portal:lang(en) .ml-heading h2{font-weight:400;letter-spacing:-.025em}
.skyline{position:absolute;right:-4%;bottom:4px;width:45%;max-height:115px;z-index:-1;color:#f6cd87;opacity:.68;mask-image:linear-gradient(transparent 0%,black 10%,#000b 60%,transparent 99%);pointer-events:none}
.ml-panel p{color:var(--soft);margin-top:10px;line-height:1.6}
.ml-panel [role=alert]{color:#ffb3aa;overflow-wrap:anywhere}
.ml-choices{display:grid;gap:10px}
.ml-choices label{
  position:relative;display:grid;grid-template-columns:1fr auto 16px;
  align-items:center;gap:16px;min-height:56px;padding:10px 17px;cursor:pointer;
  border-radius:12px;background:#ffffff05;border:1px solid #ffffff1f;
  transition:background-color .2s,border-color .2s,color .2s
}
.ml-choices label:not(.chosen):hover{background-color:#ffffff0d;border-color:#ffffff4d}
.ml-choices label:has(:focus-visible){outline:2px solid var(--gold);outline-offset:2px}
.ml-choices input{
  grid-area:1/3;appearance:none;display:grid;place-items:center;margin:0;
  width:16px;height:16px;padding:0;border-radius:50%;background:transparent;
  border:1px solid #ffffff56;cursor:pointer
}
.ml-choices input:before{content:"";width:8px;height:8px;border-radius:50%;background:#ffda97;transform:scale(0);transition:transform .22s}
.ml-choices input:checked{border-color:#ffda97}
.ml-choices input:checked:before{transform:scale(1)}
.ml-choices strong{font-size:16px;letter-spacing:.04em;font-weight:500}
.portal:lang(en) .ml-choices strong{letter-spacing:0}
.ml-choices small{color:#b7bbc4;font-size:13px}
.ml-choices .chosen{background:linear-gradient(105deg,#e7bc7124,#f1c98609);border-color:#ebc47dc4;color:#ffe1ab}
.chosen small{color:#e7d1ae}
.remember{justify-content:space-between;flex-direction:row-reverse;margin-top:18px;min-height:24px;cursor:pointer;font-size:13px;color:#d1d3da}
.remember input{appearance:none;margin:0;width:32px;height:18px;padding:2px;cursor:pointer;border-radius:20px;background:#ffffff33;border:0}
.remember input:before{content:"";display:block;width:14px;height:14px;border-radius:50%;background:#eee;transition:transform .2s}
.remember input:checked{background:#e8c58b}
.remember input:checked:before{transform:translateX(14px);background:#24252b}
.ml-primary{position:relative;width:100%;min-height:50px;justify-content:center;background:linear-gradient(110deg,#f7dfae,#deb372);border:0;border-radius:8px;color:#21190d;font-size:16px;font-weight:600;margin-top:24px;transition:filter .2s}
.ml-primary:hover{filter:brightness(1.08)}
.ml-access .ml-primary{margin-top:18px;gap:12px;border-radius:12px;background:linear-gradient(110deg,#f9e5bc,#e8c487);box-shadow:inset 0 1px #ffffff70,0 5px 20px #0002}
.ml-primary svg{transition:transform .25s}
.ml-primary:hover svg{transform:translateX(4px)}
.ml-field{display:block;margin-top:22px}
.ml-field input{display:block;margin-top:8px;width:100%;min-height:48px;background:#0c0e13;border:1px solid #ffffff30;color:white;border-radius:9px;padding:12px}
.ml-field input::placeholder{color:#93969e}
.password{position:relative}
.password input{padding-right:68px}
.password button{position:absolute;right:6px;top:0;height:100%;color:var(--gold);background:none;border:none}
.portal :focus-visible{outline:2px solid var(--gold);outline-offset:3px}
@keyframes rise{from{opacity:.45;translate:0 10px}}
@keyframes write{from{transform:scaleX(0)}}
@keyframes scan{from{transform:translateY(-51%)}to{transform:translateY(52%)}}

@media(max-width:1150px){
 .ml-frame{width:92%}.ml-layout{gap:5%;grid-template-columns:1fr 43%}
 .ml-choices label{padding:10px;gap:10px}.ml-choices strong{font-size:15px}
}
@media(min-width:901px) and (max-height:800px){
 .ml-layout{padding:8px 0 5vh}.ml-mast{padding:20px 0}.ml-panel{padding:28px}
 .ml-choices label{min-height:56px}
 .ml-scene{height:220px}.sheets{max-width:180px}
 .ml-story h1{font-size:min(4.45vw,58px)}
}
@media(max-width:900px){
 .ml-frame{width:min(92%,460px)}.ml-layout{display:flex;flex-direction:column;justify-content:center;gap:24px;padding:22px 0 36px}
 .ml-story,.ml-panel{width:100%}.portal h1,.portal:lang(en) h1{font-size:clamp(30px,8vw,42px)}
 .ml-story:has(.ml-scene)>p{display:none}
 .ml-scene{height:136px;margin:8px 0 16px;gap:12%}
 .sheets{width:35%;max-width:120px}
 .ml-paper{font-size:10px}.annotation small{font-size:12px}.annotation strong{font-size:13px}
 .ml-story>p{margin-top:12px;font-size:14px}.ml-track{margin-top:12px;font-size:clamp(16px,4.4vw,19px);letter-spacing:.025em}
 .ml-track:lang(en){font-size:clamp(14px,3.85vw,17px)}
 .ml-track li:not(:last-child):after{margin:0 4px}
 .ml-mast{padding:18px 0 6px}.ml-brand small{display:none}
 .ml-panel{padding:22px}.ml-panel.ml-access{padding:22px}.ml-heading{padding-bottom:18px}
 .ml-choices{gap:8px}.ml-choices label{min-height:48px}.remember{margin-top:12px}
 .ml-access .ml-primary{margin-top:12px}.skyline{width:38%}
 .ml-primary{margin-top:18px}.ml-sky:after{background:linear-gradient(#07101f77,#14111a44)}
}
@media(max-width:370px){
 .ml-track:lang(en){display:grid;grid-template-columns:repeat(3,1fr);row-gap:10px;font-size:16px}
 .ml-track:lang(en) li:nth-child(3):after{display:none}
 .ml-track:lang(en) li:nth-child(3n){justify-content:flex-end}
}
@media(max-width:405px){
 .ml-panel,.ml-panel.ml-access{padding:17px}.ml-choices label{gap:8px;padding:8px 12px}.skyline{width:33%}.ml-heading h2{font-size:22px}.ml-choices small{font-size:12px}
 .portal:lang(en) .ml-choices small{display:none}
 .portal:lang(en) .ml-choices strong{font-size:15px}
}
@media(min-width:901px) and (max-width:1060px){
 .portal:lang(en) .ml-choices small{font-size:12px}
 .portal:lang(en) .ml-choices strong{font-size:14px}
}
@media(prefers-reduced-motion:reduce){.portal *{animation:none!important;transition:none!important}.reviewer .ml-paper:after{display:none}}
</style>
