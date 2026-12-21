import { computed, watch } from 'vue'
import { ui } from '../../stores/ui'
import { findSkin, skins } from './registry'

export const activeSkin = computed(() => findSkin(ui.skin) ?? skins[0])
export const skinClass = computed(() => `skin-${activeSkin.value.id}`)
export const skinVars = computed(() => ({
  ...activeSkin.value.vars,
  '--ax-scale': ui.density === 'compact' ? '0.85' : '1',
}))

export function setSkin(id) {
  if (findSkin(id)) ui.skin = id
}

export function cycleSkin(step) {
  const index = skins.findIndex((s) => s.id === activeSkin.value.id)
  ui.skin = skins[(index + step + skins.length) % skins.length].id
}

export function setDensity(value) {
  ui.density = value === 'compact' ? 'compact' : 'cozy'
}

// 皮肤的结构性 CSS 补丁（个别皮肤自定义按钮/辉光）单独注入
let patch = null
watch(
  activeSkin,
  (skin) => {
    if (!patch) {
      patch = document.createElement('style')
      patch.dataset.axSkin = ''
      document.head.appendChild(patch)
    }
    patch.textContent = skin.css || ''
  },
  { immediate: true },
)
