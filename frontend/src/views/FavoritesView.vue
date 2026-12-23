<script setup>
import { ref, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import EmptyState from '../components/EmptyState.vue'
import Sheet from '../components/Sheet.vue'
import { favoritesApi, filesApi, imagesApi } from '../api/client'
import { formatSize, formatTime } from '../composables/utils'
import { pushToast, notifyError } from '../composables/toast'

const route = useRoute()
const router = useRouter()
const tab = ref(route.query.tab === 'files' ? 'files' : 'favorites')
watch(() => route.query.tab, (v) => { tab.value = v === 'files' ? 'files' : 'favorites' })
function setTab(t) {
  tab.value = t
  router.replace({ path: '/favorites', query: t === 'files' ? { tab: 'files' } : {} })
}

const list = ref([])
const tags = ref([])
const filterTag = ref('')
const filterKind = ref('')
const editorOpen = ref(false)
const editing = ref(null)
const tagOpen = ref(false)
const newTag = ref('')
const form = ref({ kind: 'text', content: '', title: '', tag_ids: [], images: [] })
const lightbox = ref('')

// 把用户输入补成可打开的绝对 URL；相对/裸域名一律补 https，避免被当成站内路由
function normalizeUrl(raw) {
  const s = (raw || '').trim()
  if (!s) return ''
  if (/^https?:\/\//i.test(s)) return s
  return 'https://' + s.replace(/^\/+/, '')
}

const KINDS = [
  { v: 'text', label: '文字', icon: 'text' },
  { v: 'link', label: '链接', icon: 'link' },
  { v: 'image', label: '图片', icon: 'image' },
]

async function load() {
  try {
    const [f, t] = await Promise.all([
      favoritesApi.list({ tag_id: filterTag.value, kind: filterKind.value, limit: 100 }),
      favoritesApi.tags(),
    ])
    list.value = f.items
    tags.value = t
  } catch (e) { notifyError(e) }
}

function openNew() {
  editing.value = null
  form.value = { kind: 'text', content: '', title: '', tag_ids: [], images: [] }
  editorOpen.value = true
}

function openEdit(f) {
  editing.value = f
  form.value = { kind: f.kind, content: f.content, title: f.title || '', tag_ids: f.tag_ids || [], images: [...(f.images || [])] }
  editorOpen.value = true
}

async function onImagesPick(e) {
  const files = [...(e.target.files || [])]
  if (!files.length) return
  try {
    for (const file of files) form.value.images.push(await imagesApi.upload(file))
    pushToast(`已添加 ${files.length} 张图片`, 'success')
  } catch (err) { notifyError(err) } finally { e.target.value = '' }
}

function removeImage(i) { form.value.images.splice(i, 1) }

function toggleTag(id) {
  const i = form.value.tag_ids.indexOf(id)
  if (i >= 0) form.value.tag_ids.splice(i, 1)
  else form.value.tag_ids.push(id)
}

async function save() {
  try {
    let content = form.value.content
    if (form.value.kind === 'link') content = normalizeUrl(content)
    if (form.value.kind === 'image' && form.value.images.length) content = form.value.images[0]  // 兼容旧版首图字段
    const body = {
      kind: form.value.kind, content,
      images: form.value.kind === 'image' ? form.value.images : [],
      title: form.value.title || null, tag_ids: form.value.tag_ids,
    }
    if (editing.value) await favoritesApi.update(editing.value.id, body)
    else await favoritesApi.create(body)
    pushToast('已保存', 'success')
    editorOpen.value = false
    await load()
  } catch (e) { notifyError(e) }
}

async function remove(f) {
  if (!confirm('删除这条收藏？')) return
  try { await favoritesApi.remove(f.id); pushToast('已删除', 'success'); await load() }
  catch (e) { notifyError(e) }
}

async function addTag() {
  if (!newTag.value.trim()) return
  try { await favoritesApi.addTag(newTag.value.trim()); newTag.value = ''; await load() }
  catch (e) { notifyError(e) }
}

async function removeTag(t) {
  if (!confirm(`删除标签「${t.name}」？收藏本身不会被删除。`)) return
  try { await favoritesApi.removeTag(t.id); await load() }
  catch (e) { notifyError(e) }
}

function tagName(id) { return tags.value.find((t) => t.id === id)?.name || id }

// 文件（原「文件」页合并进来）
const fileList = ref([])
const uploading = ref(false)
const fileInput = ref(null)
const renaming = ref(null)
const newName = ref('')

async function loadFiles() {
  try { const res = await filesApi.list({ limit: 100 }); fileList.value = res.items }
  catch (e) { notifyError(e) }
}

async function onFilePick(e) {
  const file = e.target.files?.[0]
  if (!file) return
  uploading.value = true
  try {
    await filesApi.upload(file)
    pushToast('上传成功', 'success')
    await loadFiles()
  } catch (err) { notifyError(err) } finally {
    uploading.value = false
    e.target.value = ''
  }
}

function openRename(f) { renaming.value = f.id; newName.value = f.name }

async function saveRename() {
  if (!newName.value.trim()) return pushToast('文件名不能为空', 'error')
  try {
    await filesApi.rename(renaming.value, newName.value.trim())
    pushToast('已重命名', 'success')
    renaming.value = null
    await loadFiles()
  } catch (e) { notifyError(e) }
}

async function removeFile(f) {
  if (!confirm(`删除文件「${f.name}」？`)) return
  try { await filesApi.remove(f.id); pushToast('已删除', 'success'); await loadFiles() }
  catch (e) { notifyError(e) }
}

onMounted(() => { load(); loadFiles() })
</script>

<template>
  <div class="ax-page">
    <div class="ax-page-head">
      <h1 class="ax-h1">{{ tab === 'files' ? '文件' : '收藏' }}</h1>
      <div class="ax-head-actions">
        <template v-if="tab === 'files'">
          <button type="button" class="ax-btn is-primary" :disabled="uploading" @click="fileInput.click()">
            <Icon name="plus" />{{ uploading ? '上传中…' : '上传文件' }}
          </button>
          <input ref="fileInput" type="file" class="ax-hidden" @change="onFilePick" />
        </template>
        <template v-else>
          <button type="button" class="ax-btn" @click="tagOpen = true"><Icon name="rows" :size="16" />管理标签</button>
          <button type="button" class="ax-btn is-primary" @click="openNew"><Icon name="plus" />加收藏</button>
        </template>
      </div>
    </div>

    <div class="chips" style="margin-bottom:14px">
      <button type="button" class="chip" :class="{ on: tab === 'favorites' }" @click="setTab('favorites')">收藏</button>
      <button type="button" class="chip" :class="{ on: tab === 'files' }" @click="setTab('files')">文件</button>
    </div>

    <template v-if="tab === 'favorites'">
    <div class="toolbar">
      <button type="button" class="chip" :class="{ on: !filterTag && !filterKind }" @click="filterTag='';filterKind='';load()">全部</button>
      <button v-for="t in tags" :key="t.id" type="button" class="chip" :class="{ on: filterTag === t.id }" @click="filterTag = filterTag===t.id?'':t.id;load()">{{ t.name }}</button>
      <span class="grow" />
      <select v-model="filterKind" @change="load" class="ax-btn" style="padding:6px 10px">
        <option value="">所有类型</option>
        <option v-for="k in KINDS" :key="k.v" :value="k.v">{{ k.label }}</option>
      </select>
    </div>

    <div v-if="list.length" class="cards">
      <div v-for="f in list" :key="f.id" class="card">
        <div class="ax-label">{{ KINDS.find(k=>k.v===f.kind)?.label || f.kind }}</div>
        <div v-if="f.kind === 'image'" class="img-grid">
          <div v-for="(img, i) in (f.images?.length ? f.images : [f.content])" :key="i" class="img-cell">
            <img :src="img" alt="收藏图片" @click="lightbox = img" />
          </div>
        </div>
        <a v-else-if="f.kind === 'link'" :href="normalizeUrl(f.content)" target="_blank" rel="noopener noreferrer" class="card-title" style="text-decoration:none">{{ f.title || f.content }}</a>
        <p v-else class="ax-sub" style="white-space:pre-wrap">{{ f.content }}</p>
        <div class="chips">
          <span v-for="tid in f.tag_ids" :key="tid" class="chip on">{{ tagName(tid) }}</span>
        </div>
        <div class="card-actions">
          <button type="button" class="ax-icon-btn" aria-label="编辑" @click="openEdit(f)"><Icon name="edit" :size="16" /></button>
          <button type="button" class="ax-icon-btn" aria-label="删除" @click="remove(f)"><Icon name="trash" :size="16" /></button>
        </div>
      </div>
    </div>
    <EmptyState v-else icon="bookmark" title="还没有收藏" hint="把有用的图片、链接、文字收进来，打上标签">
      <button type="button" class="ax-btn is-primary" @click="openNew">加第一条</button>
    </EmptyState>
    </template>

    <template v-else>
      <div v-if="fileList.length" class="cards">
        <div v-for="f in fileList" :key="f.id" class="card">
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
            <button type="button" class="ax-icon-btn" aria-label="删除" @click="removeFile(f)"><Icon name="trash" :size="16" /></button>
          </div>
        </div>
      </div>
      <EmptyState v-else icon="folder" title="还没有文件" hint="上传后就能在聊天里点名让 AI 读">
        <button type="button" class="ax-btn is-primary" @click="fileInput.click()">上传第一个文件</button>
      </EmptyState>
    </template>

    <Sheet :open="editorOpen" :title="editing ? '编辑收藏' : '加收藏'" side="right" @close="editorOpen = false">
      <div class="field">
        <label>类型</label>
        <div class="chips">
          <button v-for="k in KINDS" :key="k.v" type="button" class="chip" :class="{ on: form.kind===k.v }" @click="form.kind=k.v">{{ k.label }}</button>
        </div>
      </div>
      <div v-if="form.kind==='image'" class="field">
        <label>图片（可多选，已选 {{ form.images.length }} 张）</label>
        <input type="file" accept="image/*" multiple @change="onImagesPick" />
        <div v-if="form.images.length" class="img-grid" style="margin-top:8px">
          <div v-for="(img, i) in form.images" :key="i" class="img-cell">
            <img :src="img" alt="预览" />
            <button type="button" class="ax-icon-btn" @click="removeImage(i)"><Icon name="x" :size="12" /></button>
          </div>
        </div>
      </div>
      <div v-if="form.kind!=='image'" class="field">
        <label>{{ form.kind==='link' ? '网址（自动补全 https）' : '内容' }}</label>
        <input v-model="form.content" :placeholder="form.kind==='link'?'example.com 或 https://…':'写点什么…'" />
      </div>
      <div class="field">
        <label>标题 / 备注（可选）</label>
        <input v-model="form.title" />
      </div>
      <div class="field">
        <label>标签（可多选）</label>
        <div class="chips">
          <button v-for="t in tags" :key="t.id" type="button" class="chip" :class="{ on: form.tag_ids.includes(t.id) }" @click="toggleTag(t.id)">{{ t.name }}</button>
          <button type="button" class="chip" @click="tagOpen=true">+ 新建标签</button>
        </div>
      </div>
      <div class="toolbar" style="justify-content:flex-end">
        <button type="button" class="ax-btn" @click="editorOpen=false">取消</button>
        <button type="button" class="ax-btn is-primary" @click="save">保存</button>
      </div>
    </Sheet>

    <Teleport to="body">
      <div v-if="lightbox" class="ax-backdrop" style="position:fixed;z-index:95;display:flex;align-items:center;justify-content:center" @click="lightbox=''">
        <img :src="lightbox" alt="大图" style="max-width:92vw;max-height:86vh;border-radius:var(--ax-radius);box-shadow:var(--ax-shadow-pop)" />
      </div>
    </Teleport>

    <Sheet :open="tagOpen" title="管理标签" side="right" @close="tagOpen=false">
      <div class="field">
        <label>新建标签</label>
        <div class="toolbar">
          <input v-model="newTag" placeholder="标签名" @keyup.enter="addTag" />
          <button type="button" class="ax-btn is-primary" @click="addTag">添加</button>
        </div>
      </div>
      <div class="chips">
        <span v-for="t in tags" :key="t.id" class="chip">{{ t.name }}
          <button type="button" class="ax-icon-btn" style="width:18px;height:18px" @click="removeTag(t)"><Icon name="x" :size="12" /></button>
        </span>
      </div>
    </Sheet>
  </div>
</template>
