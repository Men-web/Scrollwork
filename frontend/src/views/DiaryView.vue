<script setup>
import { computed, ref, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import Icon from '../components/Icon.vue'
import EmptyState from '../components/EmptyState.vue'
import Sheet from '../components/Sheet.vue'
import CalGrid from '../components/CalGrid.vue'
import { recordsApi, imagesApi } from '../api/client'
import { dayLabel, todayStr, summary } from '../composables/utils'
import { pushToast, notifyError } from '../composables/toast'
import { confirmDialog } from '../composables/confirm'
import { openLightbox } from '../composables/lightbox'
import { useRefresh } from '../composables/refresh'
import { charCount, highlightParts, snippet } from '../composables/fuzzy'
import { status as offlineStatus } from '../composables/offline'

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

// 详情页（整天整屏视图）独立状态
const dayEntries = ref([])
const dayLoading = ref(false)
const editOpen = ref(false)
const editId = ref('')
const saving = ref(false)

// 搜索（列表页，按正文匹配）
const searchOpen = ref(false)
const searchQ = ref('')
const searchInput = ref(null)
let searchTimer = null

// 日历筛选
const calendarOpen = ref(false)
const selectedDay = ref('')
const markedDays = ref(new Set())
const WEEKDAY_FULL = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

const dayNum = (day) => Number(String(day).slice(8)) || ''
const weekday = (day) => WEEKDAY_FULL[new Date(day + 'T00:00:00').getDay()] || ''

async function openCalendar() {
  calendarOpen.value = true
  try {
    const res = await recordsApi.list({ limit: 5000 })
    markedDays.value = new Set(res.items.map((r) => r.day))
  } catch { /* 标记失败不影响日历选择 */ }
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

function imagesOf(content) {
  return [...String(content || '').matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)].map((m) => m[1])
}
function textOf(content) {
  return String(content || '').replace(/!\[[^\]]*\]\([^)]+\)/g, '').trim()
}

// 详情阅读：把正文和 ![](url) 按原文先后顺序拆成段落块与图片块
function blocksOf(content) {
  const s = String(content || '')
  const re = /!\[[^\]]*\]\(([^)]+)\)/g
  const out = []
  let last = 0
  let m
  while ((m = re.exec(s))) {
    const t = s.slice(last, m.index).trim()
    if (t) out.push({ type: 'text', value: t })
    out.push({ type: 'img', value: m[1] })
    last = re.lastIndex
  }
  const tail = s.slice(last).trim()
  if (tail) out.push({ type: 'text', value: tail })
  return out
}

async function onPickImage(e) {
  const files = [...(e.target.files || [])]
  if (!files.length) return
  uploading.value = true
  try {
    for (const file of files) {
      const url = await imagesApi.upload(file)
      if (editOpen.value) {
        insertBlockImage(url)
      } else {
        form.value.content += (form.value.content ? '\n\n' : '') + `![](${url})`
      }
    }
    pushToast(`已插入 ${files.length} 张图片`, 'success')
  } catch (err) { notifyError(err) } finally { e.target.value = ''; uploading.value = false }
}

async function load(reset = true) {
  if (reset) loading.value = true
  else loadingMore.value = true
  try {
    const offset = reset ? 0 : list.value.length
    const res = await recordsApi.list({ limit: PAGE, offset, day: selectedDay.value || undefined, q: searchQ.value.trim() || undefined })
    list.value = reset ? res.items : list.value.concat(res.items)
    total.value = res.total
  } catch (e) { notifyError(e) } finally {
    loading.value = false
    loadingMore.value = false
  }
}

function openSearch() {
  searchOpen.value = true
  nextTick(() => searchInput.value?.focus())
}

function closeSearch() {
  clearTimeout(searchTimer)
  searchOpen.value = false
  searchQ.value = ''
  load()
}

function onSearchInput() {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => load(), 300)
}

function openNew(day) {
  const target = day || selectedDay.value || todayStr()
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
    if (isDayView.value) await loadDayList(dayParam.value)
    else await load()
  } catch (e) { notifyError(e) }
}

// ---- 详情页：整屏阅读与原地编辑 ----
async function loadDayList(day) {
  dayLoading.value = true
  try {
    const res = await recordsApi.list({ limit: 200, day })
    dayEntries.value = res.items || []
  } catch (e) { notifyError(e) } finally { dayLoading.value = false }
}

// 图文块编辑：文字块是输入框，图片块直接显示图片，保存时再拼回 ![](url) 格式
const editBlocks = ref([])
const blockTas = []
let activeBlockIdx = -1

function setBlockTa(el, i) {
  blockTas[i] = el
}

function scrollParentOf(el) {
  let p = el?.parentElement
  while (p) {
    if (/(auto|scroll)/.test(getComputedStyle(p).overflowY)) return p
    p = p.parentElement
  }
  return document.scrollingElement || document.documentElement
}

// 用镜像 div 量出光标在 textarea 内的纵向偏移，避免长文本编辑时视口停在半截
function caretOffsetInTa(ta) {
  const cs = getComputedStyle(ta)
  const mirror = document.createElement('div')
  const props = [
    'boxSizing', 'width', 'fontFamily', 'fontSize', 'fontWeight', 'fontStyle',
    'lineHeight', 'letterSpacing', 'paddingTop', 'paddingRight', 'paddingBottom',
    'paddingLeft', 'borderTopWidth', 'borderLeftWidth', 'whiteSpace', 'wordWrap',
    'overflowWrap', 'textIndent',
  ]
  props.forEach((p) => { mirror.style[p] = cs[p] })
  mirror.style.position = 'absolute'
  mirror.style.visibility = 'hidden'
  mirror.style.top = '0'
  mirror.style.left = '-9999px'
  mirror.style.height = 'auto'
  mirror.style.overflow = 'hidden'
  const pos = typeof ta.selectionStart === 'number' ? ta.selectionStart : ta.value.length
  mirror.textContent = ta.value.slice(0, pos)
  const marker = document.createElement('span')
  marker.textContent = ta.value.slice(pos) || '.'
  mirror.appendChild(marker)
  document.body.appendChild(mirror)
  const lineH = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.5
  const y = marker.offsetTop + lineH / 2
  document.body.removeChild(mirror)
  return y
}

function keepCaretVisible(ta) {
  if (!ta || !editOpen.value) return
  const box = scrollParentOf(ta)
  const viewH = window.visualViewport?.height || window.innerHeight
  const topSafe = 64
  const bottomSafe = Math.min(140, viewH * 0.22)
  const caretY = ta.getBoundingClientRect().top + caretOffsetInTa(ta) - (ta.scrollTop || 0)
  let delta = 0
  if (caretY > viewH - bottomSafe) delta = caretY - (viewH - bottomSafe)
  else if (caretY < topSafe) delta = caretY - topSafe
  if (!delta) return
  if (box === document.scrollingElement || box === document.documentElement || box === document.body) {
    window.scrollBy(0, delta)
  } else {
    box.scrollTop += delta
  }
}

function growBlockTa(el) {
  if (!el) return
  const box = scrollParentOf(el)
  const prevTop = box.scrollTop
  el.style.height = 'auto'
  el.style.height = Math.max(el.scrollHeight, 44) + 'px'
  // 高度重算时别让浏览器把视口拽回中段
  if (box.scrollTop !== prevTop) box.scrollTop = prevTop
  if (el === blockTas[activeBlockIdx]) keepCaretVisible(el)
}

function growAllBlocks() {
  nextTick(() => {
    document.querySelectorAll('.dd-editor .dd-ta').forEach(growBlockTa)
  })
}

function parseEditBlocks(content) {
  const out = []
  for (const b of blocksOf(content)) {
    if (b.type === 'img' && (!out.length || out[out.length - 1].type !== 'text')) {
      out.push({ type: 'text', value: '' })
    }
    out.push({ type: b.type, value: b.value })
  }
  if (!out.length || out[out.length - 1].type !== 'text') out.push({ type: 'text', value: '' })
  return out
}

function serializeBlocks(blocks) {
  return blocks
    .map((b) => (b.type === 'text' ? b.value.trim() : `![](${b.value})`))
    .filter(Boolean)
    .join('\n\n')
}

const dayCharCount = computed(() => charCount(
  editOpen.value
    ? serializeBlocks(editBlocks.value)
    : dayEntries.value.map((r) => r.content || '').join('\n')
))

function onBlockFocus(i) {
  activeBlockIdx = i
  nextTick(() => keepCaretVisible(blockTas[i]))
}

// ---- 自动保存 + 未保存离开提醒 ----
const lastSavedContent = ref('')
const autoState = ref('') // '' | 'saving' | 'saved' | 'error'
let autoTimer = null
let editToken = 0
let autoChain = Promise.resolve()

const autoTipText = computed(() => {
  if (!editOpen.value) return ''
  if (autoState.value === 'saving') return '自动保存中…'
  if (autoState.value === 'error') return '自动保存失败，请点保存'
  if (offlineStatus.pending > 0 && !offlineStatus.syncing) return '已存本机，联网后自动同步'
  return '已自动保存 · 改动即存'
})

function isDirty() {
  return serializeBlocks(editBlocks.value) !== lastSavedContent.value
}

function clearAutoTimer() {
  if (autoTimer) { clearTimeout(autoTimer); autoTimer = null }
}

function resetEditSession(content) {
  clearAutoTimer()
  editToken++
  autoState.value = ''
  lastSavedContent.value = content || ''
}

function scheduleAutoSave() {
  if (!editOpen.value) return
  autoState.value = ''
  clearAutoTimer()
  autoTimer = setTimeout(() => { autoTimer = null; flushAutoSave() }, 1000)
}

function onBlockInput(el) {
  growBlockTa(el)
  scheduleAutoSave()
}

function flushAutoSave() {
  clearAutoTimer()
  if (!editOpen.value) return autoChain
  const content = serializeBlocks(editBlocks.value)
  if (!content || content === lastSavedContent.value) return autoChain
  const token = editToken
  const day = form.value.day
  if (isFutureDay(day)) return autoChain
  autoState.value = 'saving'
  autoChain = autoChain.then(async () => {
    if (token !== editToken || !editOpen.value) return
    const body = { content, day }
    try {
      const res = editId.value
        ? await recordsApi.update(editId.value, body)
        : await recordsApi.create(body)
      if (token !== editToken || !editOpen.value) return
      if (!editId.value && res && res.id) editId.value = res.id
      lastSavedContent.value = content
      autoState.value = 'saved'
      if (serializeBlocks(editBlocks.value) !== lastSavedContent.value) scheduleAutoSave()
    } catch (e) {
      if (token === editToken) { autoState.value = 'error'; notifyError(e) }
    }
  })
  return autoChain
}

function insertBlockImage(url) {
  const blocks = editBlocks.value
  let idx = activeBlockIdx >= 0 && blocks[activeBlockIdx] ? activeBlockIdx : blocks.length - 1
  const b = blocks[idx]
  if (b && b.type === 'text') {
    const ta = blockTas[idx]
    const pos = ta && typeof ta.selectionStart === 'number' ? ta.selectionStart : b.value.length
    const before = b.value.slice(0, pos).replace(/\s+$/, '')
    const after = b.value.slice(pos).replace(/^\s+/, '')
    const afterBlock = { type: 'text', value: after }
    const next = []
    if (before) next.push({ type: 'text', value: before })
    next.push({ type: 'img', value: url })
    next.push(afterBlock)
    blocks.splice(idx, 1, ...next)
    activeBlockIdx = blocks.indexOf(afterBlock)
  } else {
    blocks.splice(idx, 0, { type: 'img', value: url })
  }
  growAllBlocks()
  nextTick(() => keepCaretVisible(blockTas[activeBlockIdx]))
  scheduleAutoSave()
}

function removeBlockImage(i) {
  editBlocks.value.splice(i, 1)
  // 合并相邻文字块，避免出现两块紧挨着的输入框
  for (let k = editBlocks.value.length - 2; k >= 0; k--) {
    const a = editBlocks.value[k]
    const b = editBlocks.value[k + 1]
    if (a.type === 'text' && b.type === 'text') {
      a.value = [a.value, b.value].filter(Boolean).join('\n\n')
      editBlocks.value.splice(k + 1, 1)
    }
  }
  activeBlockIdx = -1
  if (!editBlocks.value.some((b) => b.type === 'text')) editBlocks.value.push({ type: 'text', value: '' })
  growAllBlocks()
  scheduleAutoSave()
}

function focusEditorStart() {
  nextTick(() => {
    growAllBlocks()
    const ta = blockTas[0]
    activeBlockIdx = 0
    if (ta) {
      ta.focus({ preventScroll: true })
      keepCaretVisible(ta)
    }
  })
}

function startEdit(r) {
  editId.value = r.id
  form.value = { content: r.content, day: r.day }
  editBlocks.value = parseEditBlocks(r.content)
  resetEditSession(serializeBlocks(editBlocks.value))
  blockTas.length = 0
  editOpen.value = true
  focusEditorStart()
}

function startNew(day) {
  const target = day || dayParam.value || todayStr()
  if (isFutureDay(target)) return pushToast('不能写未来的日记', 'error')
  editId.value = ''
  form.value = { content: '', day: target }
  editBlocks.value = [{ type: 'text', value: '' }]
  resetEditSession('')
  blockTas.length = 0
  editOpen.value = true
  focusEditorStart()
}

async function confirmDiscardUnsaved() {
  if (!editOpen.value || !isDirty()) return true
  return confirmDialog({
    title: '有修改还没保存',
    message: '这些内容还没来得及自动保存，确定不保存吗？',
    confirmText: '放弃修改',
    cancelText: '继续编辑',
    danger: true,
    icon: 'x',
  })
}

async function cancelEdit() {
  if (!(await confirmDiscardUnsaved())) return
  resetEditSession('')
  editOpen.value = false
  editId.value = null
  editBlocks.value = []
  await loadDayList(dayParam.value)
}

async function saveInline() {
  if (saving.value) return
  const content = serializeBlocks(editBlocks.value)
  if (!content) {
    if (lastSavedContent.value) {
      // 已存在的日记被清空了：交给确认而不是静默丢弃
      return pushToast('正文不能为空，如需删除请点下方「删除这篇」', 'error')
    }
    return pushToast('正文不能为空', 'error')
  }
  if (isFutureDay(form.value.day)) return pushToast('不能写未来的日记', 'error')
  clearAutoTimer()
  saving.value = true
  try {
    await autoChain
    if (serializeBlocks(editBlocks.value) !== lastSavedContent.value || !editId.value) {
      const body = { content: serializeBlocks(editBlocks.value), day: form.value.day }
      if (editId.value) await recordsApi.update(editId.value, body)
      else {
        const res = await recordsApi.create(body)
        if (res && res.id) editId.value = res.id
      }
      lastSavedContent.value = body.content
    }
    pushToast('已保存', 'success')
    resetEditSession('')
    editOpen.value = false
    editId.value = null
    editBlocks.value = []
    await loadDayList(dayParam.value)
  } catch (e) { notifyError(e) } finally { saving.value = false }
}

function editAt(r, b, ev) {
  if (isFutureDay(r.day)) return
  // 计算点击处在大段落文本里的字符偏移，进去后光标落在原位置，页面不跳动
  let offset = null
  try {
    const node = ev.currentTarget
    const range = document.caretRangeFromPoint && document.caretRangeFromPoint(ev.clientX, ev.clientY)
    if (range && node.contains(range.startContainer)) {
      const pre = document.createRange()
      pre.selectNodeContents(node)
      pre.setEnd(range.startContainer, range.startOffset)
      offset = pre.toString().length
    }
  } catch { offset = null }

  editId.value = r.id
  form.value = { content: r.content, day: r.day }
  const blocks = parseEditBlocks(r.content)
  editBlocks.value = blocks
  resetEditSession(serializeBlocks(editBlocks.value))
  blockTas.length = 0
  editOpen.value = true

  // 找到被点击的那个文字块在 editBlocks 中的位置（空文字块不计入序号）
  let textSeen = -1
  let targetOrd = -1
  const readerBlocks = blocksOf(r.content)
  for (let i = 0; i < readerBlocks.length; i++) {
    if (readerBlocks[i].type === 'text') {
      textSeen++
      if (readerBlocks[i] === b || (readerBlocks[i].value === b.value && targetOrd < 0)) targetOrd = textSeen
    }
  }
  let ord = 0
  let targetIdx = blocks.findIndex((x) => {
    if (x.type !== 'text') return false
    if (ord === targetOrd) return true
    ord++
    return false
  })
  if (targetIdx < 0) targetIdx = blocks.findIndex((x) => x.type === 'text')
  activeBlockIdx = targetIdx

  nextTick(() => {
    growAllBlocks()
    const ta = blockTas[targetIdx]
    if (!ta) return
    ta.style.height = 'auto'
    ta.style.height = Math.max(ta.scrollHeight, 44) + 'px'
    ta.focus({ preventScroll: true })
    const pos = offset != null ? Math.min(offset, ta.value.length) : ta.value.length
    ta.setSelectionRange(pos, pos)
    keepCaretVisible(ta)
  })
}

function backFromDay() {
  router.push('/diary')
}

async function loadDay(day) {
  resetEditSession('')
  editOpen.value = false
  editId.value = null
  editBlocks.value = []
  selectedDay.value = day || ''
  if (day) {
    await loadDayList(day)
    if (!dayEntries.value.length && !isFutureDay(day)) startNew(day)
  } else {
    dayEntries.value = []
    await load()
  }
}

async function guardRouteLeave() {
  if (!editOpen.value || !isDirty()) {
    resetEditSession('')
    return true
  }
  const ok = await confirmDialog({
    title: '有修改还没保存',
    message: '自动保存还没完成，确定要离开吗？',
    confirmText: '离开',
    cancelText: '留下',
    danger: true,
    icon: 'x',
  })
  if (ok) resetEditSession('')
  return ok
}
onBeforeRouteLeave(guardRouteLeave)
onBeforeRouteUpdate(guardRouteLeave)

function onBeforeUnload(e) {
  if (editOpen.value && isDirty()) { e.preventDefault(); e.returnValue = '' }
}

watch(dayParam, loadDay)
onMounted(() => {
  window.addEventListener('beforeunload', onBeforeUnload)
  loadDay(dayParam.value)
})
onBeforeUnmount(() => {
  clearAutoTimer()
  clearTimeout(searchTimer)
  window.removeEventListener('beforeunload', onBeforeUnload)
})
useRefresh(() => (isDayView.value ? loadDayList(dayParam.value) : load()))
</script>

<template>
  <!-- 详情页：整屏纯阅读 / 原地编辑，不用卡片框和侧抽屉 -->
  <div v-if="isDayView" class="dd-shell">
    <header class="dd-bar">
      <div class="dd-bar-left">
        <button type="button" class="dd-back" aria-label="返回日记列表" @click="backFromDay">
          <Icon name="left" :size="18" />
        </button>
        <div class="dd-date">
          <b>{{ dayParam }}</b>
          <span>{{ editOpen ? autoTipText : `${dayLabel(dayParam)} · ${weekday(dayParam)}` }} · 本日 {{ dayCharCount }} 字</span>
        </div>
      </div>

      <div v-if="editOpen" class="dd-bar-actions">
        <button
          type="button" class="ax-btn is-sm"
          :disabled="uploading"
          aria-label="插入图片"
          @click="imageInput.click()"
        >
          <Icon name="image" :size="15" />{{ uploading ? '上传中…' : '图片' }}
        </button>
        <input ref="imageInput" type="file" accept="image/*" multiple class="ax-hidden" @change="onPickImage" />
        <button type="button" class="ax-btn is-sm" @click="cancelEdit">取消</button>
        <button type="button" class="ax-btn is-sm is-primary" :disabled="saving" @click="saveInline">
          {{ saving ? '保存中…' : '保存' }}
        </button>
      </div>
      <div v-else class="dd-bar-actions">
        <button type="button" class="ax-btn is-sm is-ghost" @click="openCalendar">
          <Icon name="today" :size="15" />日历
        </button>
        <button
          v-if="dayEntries.length && !editOpen"
          type="button" class="ax-btn is-sm is-primary"
          @click="startEdit(dayEntries[0])"
        >
          <Icon name="edit" :size="14" />编辑
        </button>
      </div>
    </header>

    <!-- 原地编辑：文字块直接写，图片块直接看图；可点任意文字块后在顶部插图到光标处 -->
    <div v-if="editOpen" class="dd-editor">
      <template v-for="(b, i) in editBlocks" :key="i">
        <div v-if="b.type === 'img'" class="dd-eimg">
          <img :src="b.value" alt="日记图片" @click="openLightbox([b.value], 0, dayParam)" />
          <button type="button" class="dd-eimg-del" aria-label="移除这张图片" @click="removeBlockImage(i)">
            <Icon name="x" :size="14" />
          </button>
        </div>
        <textarea
          v-else
          :ref="(el) => setBlockTa(el, i)"
          v-model="b.value"
          class="dd-ta"
          :class="{ 'is-only': editBlocks.length === 1 }"
          placeholder="写下这一天…"
          rows="1"
          @focus="onBlockFocus(i)"
          @input="onBlockInput($event.target)"
        />
      </template>
    </div>

    <!-- 阅读态：全文按原顺序整屏铺开，图片不裁切不套框 -->
    <div v-else-if="dayEntries.length" class="dd-reader">
      <template v-for="(r, idx) in dayEntries" :key="r.id">
        <article class="dd-entry">
          <template v-for="(b, i) in blocksOf(r.content)" :key="i">
            <p
              v-if="b.type === 'text'"
              class="dd-text is-editable"
              title="点击直接编辑"
              @click="editAt(r, b, $event)"
            >{{ b.value }}</p>
            <img
              v-else
              :src="b.value"
              alt="日记图片"
              class="dd-img"
              @click="openLightbox(imagesOf(r.content), imagesOf(r.content).indexOf(b.value), r.day)"
            />
          </template>
          <div v-if="dayEntries.length > 1" class="dd-entry-tools">
            <button type="button" class="ax-btn is-sm is-ghost" @click="startEdit(r)">编辑此段</button>
          </div>
        </article>
        <hr v-if="idx < dayEntries.length - 1" class="dd-sep" />
      </template>
      <div class="dd-foot">
        <button type="button" class="dd-text-btn is-danger" @click="remove(dayEntries[0])">删除这篇</button>
      </div>
    </div>

    <div v-else class="dd-empty">
      <p v-if="isFutureDay(dayParam)" class="ax-sub">未来日期不能写日记</p>
      <template v-else>
        <p class="ax-sub">这一天还没有日记</p>
        <button type="button" class="ax-btn is-sm is-primary" @click="startNew(dayParam)">写这一天的日记</button>
      </template>
    </div>

    <Sheet :open="calendarOpen" title="按日期查看日记" side="center" @close="calendarOpen = false">
      <CalGrid :value="selectedDay" :marked="[...markedDays]" @pick="pickDay" />
      <div class="toolbar" style="justify-content:flex-end;margin-top:10px">
        <button type="button" class="ax-btn" @click="clearDay">查看全部日记</button>
      </div>
    </Sheet>
  </div>

  <!-- 列表页：保持原有卡片列表 -->
  <div v-else class="ax-page">
    <div class="ax-page-head">
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
        <h1 class="ax-h1">日记</h1>
      </div>
      <div class="ax-head-actions">
        <div class="ax-head-sub">
          <button type="button" class="ax-btn" :class="{ 'is-on': searchOpen }" aria-label="搜索日记" @click="openSearch"><Icon name="search" :size="16" /></button>
          <button type="button" class="ax-btn" @click="openCalendar"><Icon name="today" :size="16" />日历</button>
        </div>
        <button type="button" class="ax-btn is-primary" @click="openNew()"><Icon name="plus" />写日记</button>
      </div>
    </div>

    <div v-if="searchOpen" class="toolbar dx-search">
      <input
        ref="searchInput"
        v-model="searchQ"
        placeholder="搜索正文（空格分隔多词，模糊匹配）"
        style="flex:1;min-width:0"
        @input="onSearchInput"
        @keyup.esc="closeSearch"
      />
      <button v-if="searchQ" type="button" class="ax-icon-btn" aria-label="清空搜索" @click="searchQ='';load()"><Icon name="x" :size="15" /></button>
      <button type="button" class="ax-btn is-sm" @click="closeSearch">取消</button>
    </div>

    <div v-if="selectedDay" class="toolbar">
      <span class="chip on">{{ dayLabel(selectedDay) }} · {{ selectedDay }}</span>
      <span class="grow" />
      <button type="button" class="ax-btn is-sm" @click="clearDay">查看全部</button>
    </div>

    <div v-if="list.length" class="cards ax-stagger">
      <article
        v-for="r in list" :key="r.id" class="card dx-card is-clickable"
        role="button" tabindex="0" :aria-label="`查看 ${r.day} 的日记`"
        @click="router.push('/diary/' + r.day)"
        @keydown.enter.self="router.push('/diary/' + r.day)"
      >
        <div class="dx-date">
          <b>{{ dayNum(r.day) }}</b>
          <small>{{ weekday(r.day) }}</small>
        </div>
        <div class="dx-main">
          <div class="dx-head">
            <span class="ax-label">{{ dayLabel(r.day) }} · {{ r.day }}</span>
            <div class="card-actions">
              <button type="button" class="ax-icon-btn" aria-label="编辑" @click.stop="openEdit(r)"><Icon name="edit" :size="16" /></button>
              <button type="button" class="ax-icon-btn" aria-label="删除" @click.stop="remove(r)"><Icon name="trash" :size="16" /></button>
            </div>
          </div>
          <div v-if="imagesOf(r.content).length" class="img-grid">
            <img
              v-for="(img, i) in imagesOf(r.content)"
              :key="i"
              :src="img"
              alt="日记图片"
              @click.stop="openLightbox(imagesOf(r.content), i, r.day)"
            />
          </div>
          <p v-if="textOf(r.content)" class="dx-body"><template v-for="(p, i) in highlightParts(snippet(textOf(r.content), searchQ, 100), searchQ)" :key="i"><mark v-if="p.hit">{{ p.text }}</mark><template v-else>{{ p.text }}</template></template></p>
        </div>
      </article>
      <div v-if="list.length < total" class="load-more-row">
        <button type="button" class="ax-btn" :disabled="loadingMore" @click="load(false)">
          {{ loadingMore ? '加载中…' : `加载更多（剩余 ${total - list.length} 条）` }}
        </button>
      </div>
    </div>
    <EmptyState v-else-if="!loading" icon="diary" :title="searchQ.trim() ? '没有找到匹配的日记' : '还没有日记'" :hint="searchQ.trim() ? '换个关键词，或取消搜索' : '记下今天，或补写任意过去的日子'">
      <button v-if="searchQ.trim()" type="button" class="ax-btn" @click="closeSearch">取消搜索</button>
      <button v-else type="button" class="ax-btn is-primary" @click="openNew()">写第一篇</button>
    </EmptyState>

    <Sheet :open="calendarOpen" title="按日期查看日记" side="center" @close="calendarOpen = false">
      <CalGrid :value="selectedDay" :marked="[...markedDays]" @pick="pickDay" />
      <div class="toolbar" style="justify-content:flex-end;margin-top:10px">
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
          <label>正文（支持插入图片） · {{ charCount(form.content) }} 字</label>
          <textarea v-model="form.content" placeholder="今天发生了什么…" class="diary-body" style="min-height:220px" />
          <div class="toolbar" style="margin:8px 0 0">
            <button type="button" class="ax-btn" :disabled="uploading" @click="imageInput.click()">
              <Icon name="image" :size="15" />{{ uploading ? '上传中…' : '插入图片' }}
            </button>
            <input ref="imageInput" type="file" accept="image/*" multiple class="ax-hidden" @change="onPickImage" />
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
.diary-body {
  font-family: var(--ax-font-read);
  line-height: 1.85;
  letter-spacing: .01em;
}
.dx-body {
  margin: 0;
  font-family: var(--ax-font-read);
  line-height: 1.85;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: var(--ax-fg);
}

/* 列表卡片 */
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

/* ---------- 详情页：整屏无框阅读与原地编辑 ---------- */
.dd-shell {
  width: 100%;
  min-height: 100%;
  padding: 0 clamp(20px, 4.5vw, 56px) 56px;
}
.dd-bar {
  position: sticky;
  top: 0;
  z-index: 15;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding: 14px 0 12px;
  background: color-mix(in srgb, var(--ax-bg) 90%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--ax-line);
}
.dd-bar-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
.dd-back {
  display: inline-grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--ax-fg);
  cursor: pointer;
}
.dd-back:hover { background: var(--ax-sunken); }
.dd-date { display: grid; gap: 1px; }
.dd-date b {
  font-family: var(--ax-font-mono);
  font-size: 18px;
  font-weight: 600;
  letter-spacing: .01em;
  color: var(--ax-fg);
}
.dd-date span { font-size: 12px; color: var(--ax-faint); }
.dd-bar-actions { display: flex; align-items: center; gap: 8px; }

.dd-reader { padding-top: clamp(20px, 4vw, 36px); }
.dd-entry { display: block; }
.dd-text {
  margin: 0 0 1.15em;
  font-family: var(--ax-font-read);
  font-size: clamp(17px, 2.2vw, 20px);
  line-height: 1.95;
  letter-spacing: .02em;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: var(--ax-fg);
}
.dd-text.is-editable { cursor: text; }
.dd-img {
  display: block;
  width: 100%;
  max-width: 100%;
  height: auto;
  margin: 4px 0 22px;
  border-radius: 4px;
  cursor: zoom-in;
}
.dd-entry-tools { margin: 4px 0 12px; }
.dd-sep {
  border: 0;
  border-top: 1px solid var(--ax-line);
  margin: 28px 0;
}
.dd-foot {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  margin-top: 44px;
  padding-top: 14px;
  border-top: 1px solid var(--ax-line);
}
.dd-text-btn {
  border: 0;
  background: none;
  padding: 4px 0;
  font: inherit;
  font-size: 13px;
  color: var(--ax-faint);
  cursor: pointer;
}
.dd-text-btn:hover { color: var(--ax-accent); }
.dd-text-btn.is-danger:hover { color: var(--ax-danger); }
.dd-empty { padding: 64px 0; text-align: center; color: var(--ax-muted); }

/* 原地图文块编辑器：文字输入框无框，图片块直接显示图片 */
.dd-editor { padding-top: 20px; display: grid; gap: 6px; }
.dd-ta {
  display: block;
  width: 100%;
  min-height: 44px;
  border: 0;
  outline: none;
  resize: none;
  background: transparent;
  color: var(--ax-fg);
  font-family: var(--ax-font-read);
  font-size: clamp(17px, 2.2vw, 20px);
  line-height: 1.95;
  letter-spacing: .02em;
  padding: 0;
  margin: 0;
  box-shadow: none;
  overflow: hidden;
}
.dd-ta.is-only { min-height: 58vh; }
.dd-ta::placeholder { color: var(--ax-faint); }
.dd-eimg { position: relative; margin: 6px 0 16px; }
.dd-eimg img {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 4px;
  cursor: zoom-in;
}
.dd-eimg-del {
  position: absolute;
  top: 8px;
  right: 8px;
  width: 30px;
  height: 30px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: rgba(0, 0, 0, .48);
  color: #fff;
  cursor: pointer;
}

@media (max-width: 600px) {
  .dx-card { gap: 10px; }
  .dx-date { width: 44px; }
  .dd-shell { padding: 0 18px calc(36px + env(safe-area-inset-bottom)); }
  .dd-bar { padding: 10px 0; flex-wrap: nowrap; gap: 6px; }
  .dd-bar-left { flex: 1; min-width: 0; gap: 4px; }
  .dd-bar-actions { gap: 4px; flex: none; }
  .dd-bar-actions .ax-btn { padding: 6px 9px; font-size: 12.5px; }
  .dd-date b { font-size: 15.5px; }
  .dd-date span { font-size: 11px; }
}
</style>

<style>
/* 详情整屏阅读时隐藏右下角悬浮换肤按钮，避免遮挡正文 */
.ax-head-sub .ax-btn.is-on { border-color: var(--ax-accent); color: var(--ax-accent); }
.ax-root:has(.dd-shell) .ax-fab { display: none; }
/* 编辑时关闭滚动锚定，避免输入框长高时浏览器把视口拽回中段 */
.ax-root:has(.dd-editor) .ax-main { overflow-anchor: none; }
</style>
