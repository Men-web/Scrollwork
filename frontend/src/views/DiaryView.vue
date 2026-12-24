<script setup>
import { computed, ref, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import EmptyState from '../components/EmptyState.vue'
import Sheet from '../components/Sheet.vue'
import { recordsApi, imagesApi } from '../api/client'
import { dayLabel, todayStr, summary } from '../composables/utils'
import { pushToast, notifyError } from '../composables/toast'
import { confirmDialog } from '../composables/confirm'
import { openLightbox } from '../composables/lightbox'
import { useRefresh } from '../composables/refresh'

const route = useRoute()
const router = useRouter()
const dayParam = computed(() => {
  const d = String(route.params.day || '')
  return /^\d{4}-\d{2}-\d{2}$/.test(d) ? d : ''
})
const isDayView = computed(() => !!dayParam.value)
const isFutureDay = (d) => !!d && d > todayStr()

const list = ref([])
const total = ref(0)
const loading = ref(false)
const loadingMore = ref(false)
const PAGE = 50
const editorOpen = ref(false)
const editing = ref(null)
const form = ref({ content: '', day: todayStr() })
const imageInput = ref(null)
const uploading = ref(false)

// 日历筛选
const calendarOpen = ref(false)
const selectedDay = ref('')
const calYear = ref(new Date().getFullYear())
const calMonth = ref(new Date().getMonth() + 1)
const markedDays = ref(new Set())
const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六']
const WEEKDAY_FULL = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

const calCells = computed(() => {
  const first = new Date(calYear.value, calMonth.value - 1, 1)
  const days = new Date(calYear.value, calMonth.value, 0).getDate()
  const cells = Array(first.getDay()).fill('')
  for (let d = 1; d <= days; d++) {
    cells.push(`${calYear.value}-${String(calMonth.value).padStart(2, '0')}-${String(d).padStart(2, '0')}`)
  }
  return cells
})

// 卡片左侧的日期徽标
const dayNum = (day) => Number(String(day).slice(8)) || ''
const weekday = (day) => WEEKDAY_FULL[new Date(day + 'T00:00:00').getDay()] || ''

async function openCalendar() {
  calYear.value = selectedDay.value ? Number(selectedDay.value.slice(0, 4)) : new Date().getFullYear()
  calMonth.value = selectedDay.value ? Number(selectedDay.value.slice(5, 7)) : new Date().getMonth() + 1
  calendarOpen.value = true
  try {
    const res = await recordsApi.list({ limit: 5000 })
    markedDays.value = new Set(res.items.map((r) => r.day))
  } catch { /* 标记失败不影响日历选择 */ }
}

function shiftMonth(delta) {
  const dt = new Date(calYear.value, calMonth.value - 1 + delta, 1)
  calYear.value = dt.getFullYear()
  calMonth.value = dt.getMonth() + 1
}

function pickDay(day) {
  if (!day || isFutureDay(day)) return
  calendarOpen.value = false
  router.push('/diary/' + day)
}

function clearDay() {
  calendarOpen.value = false
  if (isDayView.value) router.push('/diary')
  else { selectedDay.value = ''; load() }
}

// 从正文提取 markdown 图片 ![](url)，正文展示时过滤掉图片语法
function imagesOf(content) {
  return [...String(content || '').matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)].map((m) => m[1])
}
function textOf(content) {
  return String(content || '').replace(/!\[[^\]]*\]\([^)]+\)/g, '').trim()
}

async function onPickImage(e) {
  const files = [...(e.target.files || [])]
  if (!files.length) return
  uploading.value = true
  try {
    for (const file of files) {
      const url = await imagesApi.upload(file)
      const ta = document.querySelector('.diary-editor textarea')
      const img = `![](${url})`
      if (ta) {
        const start = ta.selectionStart ?? form.value.content.length
        const end = ta.selectionEnd ?? start
        form.value.content = form.value.content.slice(0, start) + img + '\n' + form.value.content.slice(end)
      } else {
        form.value.content += (form.value.content ? '\n' : '') + img
      }
    }
    pushToast(`已插入 ${files.length} 张图片`, 'success')
  } catch (err) { notifyError(err) } finally { uploading.value = false; e.target.value = '' }
}

async function load(reset = true) {
  if (reset) loading.value = true
  else loadingMore.value = true
  try {
    const offset = reset ? 0 : list.value.length
    const res = await recordsApi.list({ limit: PAGE, offset, day: selectedDay.value || undefined })
    list.value = reset ? res.items : list.value.concat(res.items)
    total.value = res.total
  } catch (e) { notifyError(e) } finally {
    loading.value = false
    loadingMore.value = false
  }
}

function openNew(day) {
  const target = day || dayParam.value || selectedDay.value || todayStr()
  if (isFutureDay(target)) return pushToast('不能写未来的日记', 'error')
  editing.value = null
  form.value = { content: '', day: target }
  editorOpen.value = true
}

function openEdit(r) {
  editing.value = r
  form.value = { content: r.content, day: r.day }
  editorOpen.value = true
}

async function save() {
  if (!form.value.content.trim()) return pushToast('正文不能为空', 'error')
  if (isFutureDay(form.value.day)) return pushToast('不能写未来的日记', 'error')
  try {
    const body = { content: form.value.content, day: form.value.day }
    if (editing.value) await recordsApi.update(editing.value.id, body)
    else await recordsApi.create(body)
    pushToast('已保存', 'success')
    editorOpen.value = false
    await load()
  } catch (e) { notifyError(e) }
}

async function remove(r) {
  const ok = await confirmDialog({
    title: '删除这篇日记',
    message: `${dayLabel(r.day)}（${r.day}）的日记删除后无法恢复。`,
  })
  if (!ok) return
  try {
    await recordsApi.remove(r.id)
    pushToast('已删除', 'success')
    await load()
  } catch (e) { notifyError(e) }
}

async function loadDay(day) {
  selectedDay.value = day
  await load()
  if (day && !list.value.length && !editorOpen.value) openNew(day)
}

watch(dayParam, loadDay)
onMounted(() => loadDay(dayParam.value))
useRefresh(() => load())
</script>

<template>
  <div class="ax-page">
    <div class="ax-page-head">
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
        <button v-if="isDayView" type="button" class="ax-btn is-ghost" @click="router.push('/diary')">
          <Icon name="left" :size="16" />返回
        </button>
        <h1 class="ax-h1">{{ isDayView ? `${dayLabel(dayParam)} · ${dayParam}` : '日记' }}</h1>
      </div>
      <div class="ax-head-actions">
        <button type="button" class="ax-btn" @click="openCalendar"><Icon name="today" :size="16" />日历</button>
        <button type="button" class="ax-btn is-primary" @click="openNew(dayParam)"><Icon name="plus" />写日记</button>
      </div>
    </div>

    <div v-if="selectedDay && !isDayView" class="toolbar">
      <span class="chip on">{{ dayLabel(selectedDay) }} · {{ selectedDay }}</span>
      <span class="grow" />
      <button type="button" class="ax-btn is-sm" @click="clearDay">查看全部</button>
    </div>

    <div v-if="list.length" class="cards ax-stagger">
      <article v-for="r in list" :key="r.id" class="card dx-card">
        <div class="dx-date">
          <b>{{ dayNum(r.day) }}</b>
          <small>{{ weekday(r.day) }}</small>
        </div>
        <div class="dx-main">
          <div class="dx-head">
            <span class="ax-label">{{ dayLabel(r.day) }} · {{ r.day }}</span>
            <div class="card-actions">
              <button v-if="!isDayView" type="button" class="ax-btn is-sm is-ghost" @click="router.push('/diary/' + r.day)">详情</button>
              <button type="button" class="ax-icon-btn" aria-label="编辑" @click="openEdit(r)"><Icon name="edit" :size="16" /></button>
              <button type="button" class="ax-icon-btn" aria-label="删除" @click="remove(r)"><Icon name="trash" :size="16" /></button>
            </div>
          </div>
          <div v-if="imagesOf(r.content).length" class="img-grid">
            <img
              v-for="(img, i) in imagesOf(r.content)"
              :key="i"
              :src="img"
              alt="日记图片"
              @click="openLightbox(imagesOf(r.content), i, r.day)"
            />
          </div>
          <p v-if="textOf(r.content)" class="dx-body">{{ isDayView ? textOf(r.content) : summary(textOf(r.content), 100) }}</p>
        </div>
      </article>
      <div v-if="list.length < total" class="load-more-row">
        <button type="button" class="ax-btn" :disabled="loadingMore" @click="load(false)">
          {{ loadingMore ? '加载中…' : `加载更多（剩余 ${total - list.length} 条）` }}
        </button>
      </div>
    </div>
    <EmptyState v-else-if="!loading" :icon="isDayView ? 'today' : 'diary'"
                :title="isDayView ? '这一天还没有日记' : '还没有日记'"
                :hint="isDayView ? '可以补写这一天的记录' : '记下今天，或补写任意过去的日子'">
      <button type="button" class="ax-btn is-primary" @click="openNew(dayParam)">{{ isDayView ? '写这一天的日记' : '写第一篇' }}</button>
    </EmptyState>

    <Sheet :open="calendarOpen" title="按日期查看日记" side="center" @close="calendarOpen = false">
      <div class="cal-head">
        <button type="button" class="ax-icon-btn" aria-label="上个月" @click="shiftMonth(-1)"><Icon name="left" :size="16" /></button>
        <b>{{ calYear }} 年 {{ calMonth }} 月</b>
        <button type="button" class="ax-icon-btn" aria-label="下个月" @click="shiftMonth(1)"><Icon name="right" :size="16" /></button>
      </div>
      <div class="cal-grid">
        <div v-for="w in WEEKDAYS" :key="w" class="cal-wd">{{ w }}</div>
        <button v-for="(day, i) in calCells" :key="i" type="button" class="cal-cell"
                :class="{ 'is-on': selectedDay === day, 'is-future': isFutureDay(day), 'is-today': day === todayStr() }"
                :disabled="!day || isFutureDay(day)" @click="pickDay(day)">
          <span>{{ day ? Number(day.slice(8)) : '' }}</span>
          <i v-if="day && markedDays.has(day)" class="cal-dot" />
        </button>
      </div>
      <div class="toolbar" style="justify-content:flex-end;margin-top:12px">
        <button type="button" class="ax-btn" @click="clearDay">查看全部日记</button>
      </div>
    </Sheet>

    <Sheet :open="editorOpen" :title="editing ? '编辑日记' : '写日记'" side="right" @close="editorOpen = false">
      <div class="diary-editor">
        <div class="field">
          <label>日期（不可修改）</label>
          <div class="ax-hint">{{ dayLabel(form.day) }} · {{ form.day }}</div>
        </div>
        <div class="field">
          <label>正文（支持插入图片）</label>
          <textarea v-model="form.content" placeholder="今天发生了什么…" class="diary-body" style="min-height:220px" />
          <div class="toolbar" style="margin:8px 0 0">
            <button type="button" class="ax-btn" :disabled="uploading" @click="imageInput.click()">
              <Icon name="image" :size="15" />{{ uploading ? '上传中…' : '插入图片' }}
            </button>
            <input ref="imageInput" type="file" accept="image/*" multiple class="ax-hidden" @change="onPickImage" />
            <span class="ax-hint">图片以 Markdown 语法插入正文</span>
          </div>
        </div>
        <div class="toolbar" style="justify-content:flex-end">
          <button type="button" class="ax-btn" @click="editorOpen = false">取消</button>
          <button type="button" class="ax-btn is-primary" @click="save">保存</button>
        </div>
      </div>
    </Sheet>
  </div>
</template>

<style scoped>
/* 日记正文使用衬线体，与界面无衬线字体区分，长文阅读更沉静 */
.diary-body, .dx-body {
  font-family: var(--ax-font-read);
  line-height: 1.85;
  letter-spacing: .01em;
}
.dx-body { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; color: var(--ax-fg); }

/* 卡片：左侧日期徽标 + 右侧正文 */
.dx-card { display: flex; gap: 14px; align-items: flex-start; }
.dx-date {
  flex: none;
  width: 52px;
  display: grid;
  justify-items: center;
  gap: 1px;
  padding: 8px 0;
  border: var(--line);
  border-radius: var(--ax-radius-sm);
  background: var(--ax-sunken);
}
.dx-date b { font-family: var(--ax-font-mono); font-size: 20px; line-height: 1.1; }
.dx-date small { font-size: 11px; color: var(--ax-faint); }
.dx-main { flex: 1; min-width: 0; display: grid; gap: 8px; }
.dx-head { display: flex; align-items: center; gap: 8px; min-height: 34px; flex-wrap: wrap; }
.dx-head .card-actions { margin-left: auto; }
.cards > .load-more-row { grid-column: 1 / -1; }

.cal-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.cal-head b { font-family: var(--ax-font-display); font-size: 15px; }
.cal-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; }
.cal-wd { text-align: center; font-size: 12px; color: var(--ax-muted); padding: 4px 0; }
.cal-cell {
  position: relative;
  aspect-ratio: 1; display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 2px; border: 1px solid transparent; border-radius: var(--ax-radius-sm);
  background: transparent; color: var(--ax-fg); font: inherit; font-size: 13px; cursor: pointer;
  transition: background-color var(--ax-dur) var(--ax-ease), transform var(--ax-dur) var(--ax-ease);
}
.cal-cell:hover:not(:disabled) { background: var(--ax-accent-soft); }
.cal-cell:active:not(:disabled) { transform: scale(0.92); }
.cal-cell.is-today { border-color: var(--ax-accent); }
.cal-cell.is-on { background: var(--ax-accent); color: var(--ax-accent-fg, #fff); }
.cal-cell.is-future { opacity: .32; }
.cal-cell:disabled { cursor: default; }
.cal-dot { width: 4px; height: 4px; border-radius: 50%; background: var(--ax-accent); }
.cal-cell.is-on .cal-dot { background: currentColor; }

@media (max-width: 600px) {
  .dx-card { gap: 10px; }
  .dx-date { width: 44px; }
}
</style>
