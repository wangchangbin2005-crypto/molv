import { createApp } from 'vue'
import App from './App.vue'
import { bentoGlowDirective, rowSpotDirective } from './bentoGlow'
import { installDomI18n } from './i18n'
import './style.css'
import './owner-workspace.css'
import './workbench-ui.css'
import './theme-polish.css'
import './bento-fusion.css'

const app = createApp(App)
app.directive('bento-glow', bentoGlowDirective)
app.directive('row-spot', rowSpotDirective)
app.mount('#app')
installDomI18n()
