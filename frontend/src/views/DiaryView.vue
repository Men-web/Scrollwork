<script setup>
import { ref, onMounted } from 'vue'
import Icon from '../components/Icon.vue'
import EmptyState from '../components/EmptyState.vue'
import Sheet from '../components/Sheet.vue'
import { recordsApi, imagesApi } from '../api/client'
import { dayLabel, todayStr, summary } from '../composables/utils'
import { pushToast, notifyError } from '../composables/toast'

const list = ref([])
const total = ref(0)
const loading = ref(false)
const loadingMore = ref(false)
const PAGE = 50
const editorOpen = ref(false)
const editing = ref(null)
const form = ref({ content: '', day: todayStr(), title: '' })
const imageInput = ref(null)
const uploading = ref(false)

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
    const res = await recordsApi.list({ limit: PAGE, offset })
    list.value = reset ? res.items : list.value.concat(res.items)
    total.value = res.total
  } catch (e) { notifyError(e) } finally {
    loading.value = false
    loadingMore.value = false
  }
}

function openNew() {
  editing.value = null
  form.value = { content: '', day: todayStr(), title: '' }
  editorOpen.value = true
}

function openEdit(r) {
  editing.value = r
  form.value = { content: r.content, day: r.day, title: r.title || '' }
  editorOpen.value = true
}

async function save() {
  if (!form.value.content.trim()) return pushToast('正文不能为空', 'error')
  try {
    const body = { content: form.value.content, day: form.value.day, title: form.value.title || null }
    if (editing.value) await recordsApi.update(editing.value.id, body)
    else await recordsApi.create(body)
    pushToast('已保存', 'success')
    editorOpen.value = false
    await load()
  } catch (e) { notifyError(e) }
}

async function remove(r) {
  if (!confirm(`删除「${r.title || dayLabel(r.day)}」？`)) return
  try {
    await recordsApi.remove(r.id)
    pushToast('已删除', 'success')
    await load()
  } catch (e) { notifyError(e) }
}

onMounted(load)
</script>

<template>
  <div class="ax-page">
    <div class="ax-page-head">
      <h1 class="ax-h1">日记</h1>
      <button type="button" class="ax-btn is-primary" @click="openNew"><Icon name="plus" />写日记</button>
    </div>

    <div v-if="list.length" class="cards">
      <div v-for="r in list" :key="r.id" class="card">
        <div class="ax-label">{{ dayLabel(r.day) }} · {{ r.day }}</div>
        <div class="card-title">{{ r.title || '无标题' }}</div>
        <div v-if="imagesOf(r.content).length" class="img-grid" style="margin-bottom:8px">
          <img v-for="(img, i) in imagesOf(r.content)" :key="i" :src="img" alt="日记图片" />
        </div>
        <p v-if="textOf(r.content)" class="ax-sub" style="white-space:pre-wrap">{{ summary(textOf(r.content), 100) }}</p>
        <div class="card-actions">
          <button type="button" class="ax-icon-btn" aria-label="编辑" @click="openEdit(r)"><Icon name="edit" :size="16" /></button>
          <button type="button" class="ax-icon-btn" aria-label="删除" @click="remove(r)"><Icon name="trash" :size="16" /></button>
        </div>
      </div>
      <div v-if="list.length < total" class="load-more-row">
        <button type="button" class="ax-btn" :disabled="loadingMore" @click="load(false)">
          {{ loadingMore ? '加载中…' : `加载更多（剩余 ${total - list.length} 条）` }}
        </button>
      </div>
    </div>
    <EmptyState v-else-if="!loading" icon="diary" title="还没有日记" hint="记下今天，或补写任意过去的日子">
      <button type="button" class="ax-btn is-primary" @click="openNew">写第一篇</button>
    </EmptyState>

    <Sheet :open="editorOpen" :title="editing ? '编辑日记' : '写日记'" side="right" @close="editorOpen = false">
      <div class="diary-editor">
      <div class="field">
        <label>日期（可补写过去）</label>
        <input type="date" v-model="form.day" />
      </div>
      <div class="field">
        <label>标题（可选）</label>
        <input v-model="form.title" placeholder="给这一天起个标题" />
      </div>
      <div class="field">
        <label>正文（支持插入图片）</label>
        <textarea v-model="form.content" placeholder="今天发生了什么…" style="min-height:220px" />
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
