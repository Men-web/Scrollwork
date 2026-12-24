<script setup>
import { ref, onMounted } from 'vue'
import Icon from '../components/Icon.vue'
import EmptyState from '../components/EmptyState.vue'
import { filesApi } from '../api/client'
import { formatSize, formatTime } from '../composables/utils'
import { pushToast, notifyError } from '../composables/toast'
import { confirmDialog } from '../composables/confirm'

const list = ref([])
const uploading = ref(false)
const fileInput = ref(null)

async function load() {
  try { const res = await filesApi.list({ limit: 100 }); list.value = res.items }
  catch (e) { notifyError(e) }
}

async function onPick(e) {
  const file = e.target.files?.[0]
  if (!file) return
  uploading.value = true
  try {
    await filesApi.upload(file)
    pushToast('上传成功', 'success')
    await load()
  } catch (err) { notifyError(err) } finally {
    uploading.value = false
    e.target.value = ''
  }
}

const renaming = ref(null)
const newName = ref('')

function openRename(f) { renaming.value = f.id; newName.value = f.name }

async function saveRename() {
  if (!newName.value.trim()) return pushToast('文件名不能为空', 'error')
  try {
    await filesApi.rename(renaming.value, newName.value.trim())
    pushToast('已重命名', 'success')
    renaming.value = null
    await load()
  } catch (e) { notifyError(e) }
}

async function remove(f) {
  const ok = await confirmDialog({ title: '删除文件', message: `文件「${f.name}」删除后无法恢复。` })
  if (!ok) return
  try { await filesApi.remove(f.id); pushToast('已删除', 'success'); await load() }
  catch (e) { notifyError(e) }
}

onMounted(load)
</script>

<template>
  <div class="ax-page">
    <div class="ax-page-head">
      <h1 class="ax-h1">文件</h1>
      <button type="button" class="ax-btn is-primary" :disabled="uploading" @click="fileInput.click()">
        <Icon name="plus" />{{ uploading ? '上传中…' : '上传文件' }}
      </button>
      <input ref="fileInput" type="file" class="ax-hidden" @change="onPick" />
    </div>

    <div v-if="list.length" class="cards">
      <div v-for="f in list" :key="f.id" class="card">
        <Icon name="doc" :size="26" />
        <div class="card-title" style="word-break:break-all">{{ f.name }}</div>
        <div class="ax-meta">{{ formatSize(f.size) }} · {{ f.mime_type }}</div>
        <div class="ax-label">{{ formatTime(f.created_at) }}</div>
        <div v-if="renaming === f.id" class="toolbar" style="margin:0">
          <input v-model="newName" @keyup.enter="saveRename" />
          <button type="button" class="ax-btn is-primary" @click="saveRename">保存</button>
          <button type="button" class="ax-btn" @click="renaming = null">取消</button>
        </div>
        <div v-else class="card-actions">
          <a class="ax-btn" :href="filesApi.downloadUrl(f.id)" target="_blank"><Icon name="download" :size="15" />下载</a>
          <button type="button" class="ax-icon-btn" aria-label="重命名" title="重命名" @click="openRename(f)"><Icon name="edit" :size="16" /></button>
          <button type="button" class="ax-icon-btn" aria-label="删除" @click="remove(f)"><Icon name="trash" :size="16" /></button>
        </div>
      </div>
    </div>
    <EmptyState v-else icon="folder" title="还没有文件" hint="上传后就能在聊天里点名让 AI 读">
      <button type="button" class="ax-btn is-primary" @click="fileInput.click()">上传第一个文件</button>
    </EmptyState>
  </div>
</template>
