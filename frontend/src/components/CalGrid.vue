<script setup>
// 月历：日记按日期查看、日期选择框共用。
// 周一起始，补齐相邻月的日期；左右滑动切月；有记录的日期打点。
import { computed, ref, watch } from 'vue'
import Icon from './Icon.vue'

const props = defineProps({
  value: { type: String, default: '' },
  marked: { type: Array, default: () => [] }, // ['2026-12-24', ...]
  disableFuture: { type: Boolean, default: true },
})
const emit = defineEmits(['pick'])

const WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日']
const pad = (n) => String(n).padStart(2, '0')
const fmt = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
const today = fmt(new Date())

const year = ref(new Date().getFullYear())
const month = ref(new Date().getMonth() + 1)

watch(
  () => props.value,
  (v) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(v || '')) return
    year.value = Number(v.slice(0, 4))
    month.value = Number(v.slice(5, 7))
  },
  { immediate: true },
)

const markedSet = computed(() => new Set(props.marked))
const isOff = (day) => props.disableFuture && day > today

const cells = computed(() => {
  const first = new Date(year.value, month.value - 1, 1)
  const lead = (first.getDay() + 6) % 7 // 周一起始
  const days = new Date(year.value, month.value, 0).getDate()
  const count = Math.ceil((lead + days) / 7) * 7
  const start = new Date(year.value, month.value - 1, 1 - lead)
  return Array.from({ length: count }, (_, i) => {
    const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i)
    return {
      day: fmt(d),
      num: d.getDate(),
      outside: d.getMonth() !== month.value - 1,
      weekend: d.getDay() === 0 || d.getDay() === 6,
    }
  })
})

function shiftMonth(delta) {
  const dt = new Date(year.value, month.value - 1 + delta, 1)
  year.value = dt.getFullYear()
  month.value = dt.getMonth() + 1
}

function goToday() {
  const now = new Date()
  year.value = now.getFullYear()
  month.value = now.getMonth() + 1
  emit('pick', today) // 今天永远可选，disableFuture 只挡未来
}

function pick(c) {
  if (isOff(c.day)) return
  if (c.outside) {
    const d = new Date(c.day + 'T00:00:00')
    year.value = d.getFullYear()
    month.value = d.getMonth() + 1
  }
  emit('pick', c.day)
}

// 触摸：左右滑切月，纵向留给页面滚动
let start = null
function onDown(e) {
  if (e.pointerType === 'mouse') return
  start = { x: e.clientX, y: e.clientY, id: e.pointerId }
}
function onUp(e) {
  if (!start || start.id !== e.pointerId) return
  const dx = e.clientX - start.x
  const dy = e.clientY - start.y
  start = null
  if (Math.abs(dx) > 44 && Math.abs(dx) > Math.abs(dy) * 1.4) shiftMonth(dx < 0 ? 1 : -1)
}
</script>

<template>
  <div class="ax-cal">
    <div class="ax-cal-head">
      <button type="button" class="ax-icon-btn" aria-label="上个月" @click="shiftMonth(-1)">
        <Icon name="left" :size="16" />
      </button>
      <b class="ax-cal-title">{{ year }} 年 {{ month }} 月</b>
      <button type="button" class="ax-icon-btn" aria-label="下个月" @click="shiftMonth(1)">
        <Icon name="right" :size="16" />
      </button>
      <button type="button" class="ax-btn is-sm is-ghost" @click="goToday">今天</button>
    </div>

    <div class="ax-cal-wds">
      <span v-for="(w, i) in WEEKDAYS" :key="w" class="ax-cal-wd" :class="{ 'is-weekend': i >= 5 }">{{ w }}</span>
    </div>

    <div class="ax-cal-grid" @pointerdown="onDown" @pointerup="onUp" @pointercancel="onUp">
      <button
        v-for="c in cells"
        :key="c.day"
        type="button"
        class="ax-cal-cell"
        :class="{
          'is-out': c.outside,
          'is-weekend': c.weekend,
          'is-today': c.day === today,
          'is-on': c.day === value,
        }"
        :disabled="isOff(c.day)"
        :aria-label="c.day"
        @click="pick(c)"
      >
        <span>{{ c.num }}</span>
        <i v-if="markedSet.has(c.day)" class="ax-cal-dot" />
      </button>
    </div>
  </div>
</template>
