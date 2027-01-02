<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from './Icon.vue'
import { skins } from '../styles/skins/registry'
import { setSkin, skinClass, skinVars } from '../styles/skins/state'

const props = defineProps({ open: Boolean })
const emit = defineEmits(['close'])
const router = useRouter()
const q = ref('')
const input = ref(null)
const cursor = ref(0)

const NAV = [
  { label: '总览', icon: 'today', to: '/today' },
  { label: '日记', icon: 'diary', to: '/diary' },
  { label: '收藏', icon: 'bookmark', to: '/favorites' },
  { label: '文件', icon: 'folder', to: '/favorites?tab=files' },
  { label: '账本', icon: 'rows', to: '/ledger' },
  { label: '代办', icon: 'check', to: '/todos' },
  { label: '聊天', icon: 'chat', to: '/chat' },
  { label: '设置', icon: 'palette', to: '/settings' },
  { label: '导入', icon: 'download', to: '/import' },
  { label: '屏幕时间', icon: 'clock', to: '/screen-time' },
]

const groups = computed(() => {
  const kw = q.value.trim().toLowerCase()
  const pages = NAV.map((n) => ({ ...n, kind: '页面', hint: '' }))
  const looks = skins.map((s) => ({ label: `风格：${s.name}`, icon: 'palette', kind: '外观', skin: s.id, hint: s.no }))
  const all = [
    { name: '页面', items: pages },
    { name: '外观', items: looks },
  ]
  if (!kw) return all
  return all
    .map((g) => ({ ...g, items: g.items.filter((x) => x.label.toLowerCase().includes(kw)) }))
    .filter((g) => g.items.length)
})

// 展平后用于上下键选择
const flat = computed(() => groups.value.flatMap((g) => g.items))

watch(() => props.open, async (v) => {
  if (v) {
    q.value = ''
    cursor.value = 0
    await nextTick()
    input.value?.focus()
  }
})
watch(q, () => { cursor.value = 0 })

function run(item) {
  if (!item) return
  if (item.skin) setSkin(item.skin)
  else router.push(item.to)
  emit('close')
}

function move(delta) {
  const n = flat.value.length
  if (!n) return
  cursor.value = (cursor.value + delta + n) % n
}

function onKey(e) {
  if (e.key === 'ArrowDown') { e.preventDefault(); move(1) }
  else if (e.key === 'ArrowUp') { e.preventDefault(); move(-1) }
  else if (e.key === 'Enter') { e.preventDefault(); run(flat.value[cursor.value]) }
  else if (e.key === 'Escape') { e.preventDefault(); emit('close') }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="ax-portal" :class="skinClass" :style="skinVars">
      <div class="ax-backdrop" @click="emit('close')" />
      <div class="ax-palette" role="dialog" aria-label="命令面板">
        <div class="ax-palette-head">
          <div class="ax-palette-input">
            <Icon name="search" :size="17" />
            <input
              ref="input"
              v-model="q"
              placeholder="搜索页面、切换风格…"
              @keydown="onKey"
            />
            <kbd class="ax-kbd">ESC</kbd>
          </div>
        </div>
        <div class="ax-palette-list">
          <template v-for="g in groups" :key="g.name">
            <div class="ax-palette-group">{{ g.name }}</div>
            <button
              v-for="item in g.items"
              :key="item.label"
              type="button"
              class="ax-palette-item"
              :class="{ 'is-on': flat[cursor] === item }"
              @click="run(item)"
              @mouseenter="cursor = flat.indexOf(item)"
            >
              <Icon :name="item.icon" :size="17" />
              <span class="ax-palette-text">
                {{ item.label }}
                <small v-if="item.kind === '外观'">只改变量与字体</small>
              </span>
              <span class="ax-palette-hint">{{ item.hint || item.kind }}</span>
            </button>
          </template>
          <div v-if="!flat.length" class="ax-palette-none">没有匹配项</div>
        </div>
        <div class="ax-palette-foot">
          <span><kbd class="ax-kbd">↑</kbd><kbd class="ax-kbd">↓</kbd> 选择</span>
          <span><kbd class="ax-kbd">Enter</kbd> 打开</span>
          <span><kbd class="ax-kbd">[</kbd><kbd class="ax-kbd">]</kbd> 换风格</span>
        </div>
      </div>
    </div>
  </Teleport>
</template>
