/** UI 偏好存本地（皮肤/密度/动效/上次会话/后端地址），业务数据一律走后端。 */
import { reactive, watch } from 'vue'

const LS_KEY = 'voice-assistant-ui'

function load() {
  try {
    return JSON.parse(localStorage.getItem(LS_KEY) || '{}')
  } catch {
    return {}
  }
}

const saved = load()

export const ui = reactive({
  skin: saved.skin || 'mist',
  density: saved.density || 'cozy', // cozy | compact
  motion: saved.motion === 'off' ? 'off' : 'auto', // auto | off（关掉所有过渡/动画）
  lastSessionId: saved.lastSessionId || '',
  apiBase: saved.apiBase || '', // 同域留空；异机部署可填 http://IP:8000
  sidebarOpen: true,
})

watch(
  ui,
  (v) => {
    localStorage.setItem(LS_KEY, JSON.stringify({
      skin: v.skin, density: v.density, motion: v.motion,
      lastSessionId: v.lastSessionId, apiBase: v.apiBase,
    }))
  },
  { deep: true },
)

export function setLastSession(id) {
  ui.lastSessionId = id
}
