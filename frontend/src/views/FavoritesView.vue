<script>
// 模块级内存缓存：切走再回来先显示旧数据，再后台静默刷新（刷新页面后清空）
const favCache = { byFilter: {}, tags: null, files: null }
</script>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import EmptyState from '../components/EmptyState.vue'
import Sheet from '../components/Sheet.vue'
import Picker from '../components/Picker.vue'
import { favoritesApi, filesApi, imagesApi } from '../api/client'
import { formatSize, formatTime } from '../composables/utils'
import { pushToast, notifyError } from '../composables/toast'
import { confirmDialog } from '../composables/confirm'
import { openLightbox } from '../composables/lightbox'
import { useRefresh } from '../composables/refresh'
import { highlightParts } from '../composables/fuzzy'
import { previewUrl } from '../composables/offline'
import { normalizeUrl, normalizeUrlList, linkUrls, linkHost } from '../composables/links'

const route = useRoute()
const router = useRouter()
const tab = ref(route.query.tab === 'files' ? 'files' : 'favorites')
watch(() => route.query.tab, (v) => { tab.value = v === 'files' ? 'files' : 'favorites' })
function setTab(t) {
  tab.value = t
  if (t === 'files') closeSearch()
  router.replace({ path: '/favorites', query: t === 'files' ? { tab: 'files' } : {} })
}

const ARCHIVE_NAME = '归档'
const showArchive = ref(false)
const filterTag = ref('')
const filterKind = ref('')
// 搜索（收藏 tab，按标题/文字/链接匹配，跟随当前归档视图）
const searchOpen = ref(false)
const searchQ = ref('')
const searchInput = ref(null)
let searchTimer = null
function cacheKey() { return `${showArchive.value}|${filterTag.value}|${filterKind.value}` }
const visibleTags = computed(() => tags.value.filter((t) => t.name !== ARCHIVE_NAME))
const initialCache = favCache.byFilter[cacheKey()]
const list = ref(initialCache || [])
const tags = ref(favCache.tags || [])
const sortMode = ref('recent')
const randomKey = ref({})
const sortOptions = [{ value: 'recent', label: '时间排序' }, { value: 'random', label: '随机排序' }]
function reshuffle() { randomKey.value = Object.fromEntries(list.value.map((f) => [f.id, Math.random()])) }
function onSortChange() { if (sortMode.value === 'random') reshuffle() }
const displayList = computed(() => {
  if (sortMode.value !== 'random') return list.value
  return [...list.value].sort((a, b) => (randomKey.value[a.id] ?? 0) - (randomKey.value[b.id] ?? 0))
})
const editorOpen = ref(false)
const saving = ref(false)
const imagesUploading = ref(0) // 正在上传的图片数，上传未全部完成前禁止保存
const editing = ref(null)
const tagOpen = ref(false)
const newTag = ref('')
const form = ref({ kind: 'text', content: '', title: '', tag_ids: [], images: [] })

// 把用户输入补成可打开的绝对 URL；相对/裸域名一律补 https，避免被当成站内路由
function hostLabel(raw) {
  const h = linkHost(raw)
  const n = linkUrls(raw).length
  return n > 1 ? `${h} +${n - 1}` : h
}

const KINDS = [
  { v: 'text', label: '文字', icon: 'text' },
  { v: 'link', label: '链接', icon: 'link' },
  { v: 'image', label: '图片', icon: 'image' },
]
const kindIcon = (v) => KINDS.find((k) => k.v === v)?.icon || 'dot'
const kindLabel = (v) => KINDS.find((k) => k.v === v)?.label || v
const kindOptions = [{ value: '', label: '所有类型' }, ...KINDS.map((k) => ({ value: k.v, label: k.label }))]
const imagesOfFav = (f) => (f.images?.length ? f.images : (f.kind === 'image' && f.content ? [f.content] : [])).map(previewUrl)

async function load({ silent = false } = {}) {
  const key = cacheKey()
  try {
    const kw = searchQ.value.trim()
    const [f, t] = await Promise.all([
      favoritesApi.list({ tag_id: filterTag.value, kind: filterKind.value, archived: showArchive.value, q: kw || undefined, limit: 100 }),
      favoritesApi.tags(),
    ])
    if (!kw) favCache.byFilter[key] = f.items
    favCache.tags = t
    // 防止请求期间用户切换了筛选，把别的筛选结果盖到当前列表上
    if (key === cacheKey()) {
      list.value = f.items
      if (sortMode.value === 'random') reshuffle()
    }
    tags.value = t
  } catch (e) { if (!silent) notifyError(e) }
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

function toggleArchive() {
  showArchive.value = !showArchive.value
  filterTag.value = ''
  load()
}

function openNew() {
  editing.value = null
  form.value = { kind: 'text', content: '', title: '', tag_ids: [], images: [] }
  editorOpen.value = true
}

function openEdit(f) {
  editing.value = f
  const imgs = imagesOfFav(f)
  form.value = {
    kind: f.kind,
    content: f.kind === 'image' && imgs.length && f.content === imgs[0] ? '' : f.content,
    title: f.title || '', tag_ids: f.tag_ids || [], images: [...imgs],
  }
  editorOpen.value = true
}

function openDetail(f) { router.push(`/favorites/${f.id}`) }

async function onImagesPick(e) {
  const files = [...(e.target.files || [])]
  if (!files.length) return
  imagesUploading.value += files.length
  try {
    let ok = 0
    const failed = []
    for (const file of files) {
      try { form.value.images.push(await imagesApi.upload(file)); ok++ }
      catch (err) { failed.push(`${file.name}：${err?.message || '上传失败'}`) }
      finally { imagesUploading.value = Math.max(0, imagesUploading.value - 1) }
    }
    if (ok) {
      pushToast(failed.length ? `已添加 ${ok} 张，${failed.length} 张失败（${failed[0]}）` : `已添加 ${ok} 张图片`, failed.length ? 'info' : 'success', 5000)
    } else if (failed.length) notifyError(new Error(failed[0]))
  } finally { e.target.value = '' }
}

function removeImage(i) { form.value.images.splice(i, 1) }

function toggleTag(id) {
  const i = form.value.tag_ids.indexOf(id)
  if (i >= 0) form.value.tag_ids.splice(i, 1)
  else form.value.tag_ids.push(id)
}

async function save() {
  if (saving.value || imagesUploading.value > 0) return
  saving.value = true
  try {
    let content = form.value.content
    if (form.value.kind === 'link') content = normalizeUrlList(content)
    if (form.value.kind === 'image' && form.value.images.length) content = form.value.images[0]  // 兼容旧版首图字段
    const body = {
      kind: form.value.kind, content,
      images: form.value.images,
      title: form.value.title || null, tag_ids: form.value.tag_ids,
    }
    if (editing.value) await favoritesApi.update(editing.value.id, body)
    else await favoritesApi.create(body)
    pushToast('已保存', 'success')
    editorOpen.value = false
    load()
  } catch (e) { notifyError(e) }
  finally { saving.value = false }
}

async function remove(f) {
  const ok = await confirmDialog({ title: '删除这条收藏', message: '删除后无法恢复。' })
  if (!ok) return
  try { await favoritesApi.remove(f.id); pushToast('已删除', 'success'); await load() }
  catch (e) { notifyError(e) }
}

async function addTag() {
  if (!newTag.value.trim()) return
  try { await favoritesApi.addTag(newTag.value.trim()); newTag.value = ''; await load() }
  catch (e) { notifyError(e) }
}

async function removeTag(t) {
  const ok = await confirmDialog({
    title: '删除标签',
    message: `标签「${t.name}」会从所有收藏上摘掉，收藏本身不会被删除。`,
  })
  if (!ok) return
  try {
    await favoritesApi.removeTag(t.id)
    if (filterTag.value === t.id) filterTag.value = ''
    await load()
  }
  catch (e) { notifyError(e) }
}

function tagName(id) { return tags.value.find((t) => t.id === id)?.name || id }

// 文件（原「文件」页合并进来）
const fileList = ref(favCache.files || [])
const uploading = ref(false)
const fileInput = ref(null)
const renaming = ref(null)
const newName = ref('')

async function loadFiles({ silent = false } = {}) {
  try {
    const res = await filesApi.list({ limit: 100 })
    favCache.files = res.items
    fileList.value = res.items
  } catch (e) { if (!silent) notifyError(e) }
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
  const ok = await confirmDialog({ title: '删除文件', message: `文件「${f.name}」删除后无法恢复。` })
  if (!ok) return
  try { await filesApi.remove(f.id); pushToast('已删除', 'success'); await loadFiles() }
  catch (e) { notifyError(e) }
}

const extOf = (name) => (String(name).split('.').pop() || '').slice(0, 4).toUpperCase() || 'FILE'

onMounted(() => {
  const hit = !!favCache.byFilter[cacheKey()]
  if (favCache.files) fileList.value = favCache.files
  load({ silent: hit })
  loadFiles({ silent: hit })
})
onBeforeUnmount(() => clearTimeout(searchTimer))
useRefresh(() => Promise.all([load({ silent: true }), loadFiles({ silent: true })]))
</script>

<template>
  <div class="ax-page">
    <div class="ax-page-head">
      <div>
        <h1 class="ax-h1">{{ tab === 'files' ? '文件' : '收藏' }}</h1>
      </div>
      <div class="ax-head-actions">
        <template v-if="tab === 'files'">
          <button type="button" class="ax-btn is-primary" :disabled="uploading" @click="fileInput.click()">
            <Icon name="plus" />{{ uploading ? '上传中…' : '上传文件' }}
          </button>
          <input ref="fileInput" type="file" class="ax-hidden" @change="onFilePick" />
        </template>
        <template v-else>
          <div class="ax-head-sub">
            <button type="button" class="ax-btn" :class="{ 'is-on': searchOpen }" aria-label="搜索收藏" @click="openSearch"><Icon name="search" :size="16" /></button>
            <button type="button" class="ax-btn" :class="{ 'is-on': showArchive }" @click="toggleArchive">
              <Icon name="eye" :size="16" />{{ showArchive ? '返回收藏' : '展示归档' }}
            </button>
            <button type="button" class="ax-btn" @click="tagOpen = true"><Icon name="rows" :size="16" />管理标签</button>
          </div>
          <button type="button" class="ax-btn is-primary" @click="openNew"><Icon name="plus" />加收藏</button>
        </template>
      </div>
    </div>

    <div class="fv-tabs">
      <div class="ax-seg">
        <button type="button" class="ax-seg-item" :class="{ 'is-on': tab === 'favorites' }" @click="setTab('favorites')">
          <Icon name="bookmark" :size="15" />收藏
        </button>
        <button type="button" class="ax-seg-item" :class="{ 'is-on': tab === 'files' }" @click="setTab('files')">
          <Icon name="folder" :size="15" />文件
        </button>
      </div>
    </div>

    <template v-if="tab === 'favorites'">
      <div v-if="searchOpen" class="toolbar fv-search">
        <input
          ref="searchInput"
          v-model="searchQ"
          :placeholder="showArchive ? '搜索归档（空格分隔多词，模糊匹配）' : '搜索标题、文字或链接（模糊匹配）'"
          style="flex:1;min-width:0"
          @input="onSearchInput"
          @keyup.esc="closeSearch"
        />
        <button v-if="searchQ" type="button" class="ax-icon-btn" aria-label="清空搜索" @click="searchQ='';load()"><Icon name="x" :size="15" /></button>
        <button type="button" class="ax-btn is-sm" @click="closeSearch">取消</button>
      </div>
      <div class="toolbar">
        <button type="button" class="chip" :class="{ on: !filterTag && !filterKind }" @click="filterTag='';filterKind='';load()">全部</button>
        <button v-for="t in visibleTags" :key="t.id" type="button" class="chip" :class="{ on: filterTag === t.id }" @click="filterTag = filterTag===t.id?'':t.id;load()">{{ t.name }}</button>
        <span class="grow" />
        <Picker v-model="sortMode" size="sm" :options="sortOptions" aria-label="排序方式" @change="onSortChange" />
        <Picker v-model="filterKind" size="sm" :options="kindOptions" aria-label="按类型筛选" @change="load" />
      </div>

      <div v-if="displayList.length" class="cards ax-stagger">
        <article v-for="f in displayList" :key="f.id" class="card fv-card" @click="openDetail(f)">
          <div class="fv-head">
            <span class="badge"><Icon :name="kindIcon(f.kind)" :size="13" />{{ kindLabel(f.kind) }}</span>
            <span v-if="f.kind === 'link' && hostLabel(f.content)" class="ax-meta fv-host">{{ hostLabel(f.content) }}</span>
            <div class="card-actions">
              <button type="button" class="ax-icon-btn" aria-label="编辑" @click.stop="openEdit(f)"><Icon name="edit" :size="16" /></button>
              <button type="button" class="ax-icon-btn" aria-label="删除" @click.stop="remove(f)"><Icon name="trash" :size="16" /></button>
            </div>
          </div>

          <h3 v-if="f.title" class="card-title fv-card-title"><template v-for="(p, i) in highlightParts(f.title, searchQ)" :key="i"><mark v-if="p.hit">{{ p.text }}</mark><template v-else>{{ p.text }}</template></template></h3>
          <div v-if="imagesOfFav(f).length" class="thumb-grid">
            <div v-for="(img, i) in imagesOfFav(f).slice(0, 9)" :key="i" class="img-cell">
              <img :src="img" alt="收藏图片" @click.stop="openLightbox(imagesOfFav(f), i, f.title || '')" />
            </div>
            <div
              v-if="imagesOfFav(f).length > 9"
              class="img-cell img-more"
              @click.stop="openLightbox(imagesOfFav(f), 9, f.title || '')"
            >+{{ imagesOfFav(f).length - 9 }}</div>
          </div>
          <div v-if="f.kind === 'link' && linkUrls(f.content).length" class="fv-links">
            <a v-for="(u, ui) in linkUrls(f.content)" :key="ui" :href="u" target="_blank" rel="noopener noreferrer" class="card-title fv-link" @click.stop>
              <span class="fv-link-text"><template v-for="(p, i) in highlightParts(u, searchQ)" :key="i"><mark v-if="p.hit">{{ p.text }}</mark><template v-else>{{ p.text }}</template></template></span>
              <Icon name="link" :size="14" />
            </a>
          </div>
          <p v-else-if="f.kind !== 'image' && f.content" class="ax-sub fv-text"><template v-for="(p, i) in highlightParts(f.content, searchQ)" :key="i"><mark v-if="p.hit">{{ p.text }}</mark><template v-else>{{ p.text }}</template></template></p>

          <div v-if="f.tag_ids?.length" class="chips">
            <span v-for="tid in f.tag_ids" :key="tid" class="chip on">{{ tagName(tid) }}</span>
          </div>
        </article>
      </div>
      <EmptyState
        v-else icon="bookmark"
        :title="searchQ.trim() ? '没有找到匹配的收藏' : (showArchive ? '归档里还是空的' : '还没有收藏')"
        :hint="searchQ.trim() ? '换个关键词，或取消搜索' : (showArchive ? '给收藏打上「归档」标签后，就会收纳到这里' : '把有用的图片、链接、文字收进来，打上标签')"
      >
        <button v-if="searchQ.trim()" type="button" class="ax-btn" @click="closeSearch">取消搜索</button>
        <button v-else-if="!showArchive" type="button" class="ax-btn is-primary" @click="openNew">加第一条</button>
        <button v-else type="button" class="ax-btn" @click="toggleArchive">返回收藏</button>
      </EmptyState>
    </template>

    <template v-else>
      <div v-if="fileList.length" class="cards ax-stagger">
        <article v-for="f in fileList" :key="f.id" class="card fv-file">
          <span class="fv-ext">{{ extOf(f.name) }}</span>
          <div class="fv-file-main">
            <div class="card-title fv-file-name">{{ f.name }}</div>
            <div class="ax-meta">{{ formatSize(f.size) }} · {{ formatTime(f.created_at) }}</div>
          </div>
          <div v-if="renaming === f.id" class="toolbar" style="margin:0">
            <input v-model="newName" @keyup.enter="saveRename" />
            <button type="button" class="ax-btn is-primary is-sm" @click="saveRename">保存</button>
            <button type="button" class="ax-btn is-sm" @click="renaming = null">取消</button>
          </div>
          <div v-else class="card-actions">
            <a class="ax-btn is-sm" :href="filesApi.downloadUrl(f.id)" target="_blank"><Icon name="download" :size="15" />下载</a>
            <button type="button" class="ax-icon-btn" aria-label="重命名" title="重命名" @click="openRename(f)"><Icon name="edit" :size="16" /></button>
            <button type="button" class="ax-icon-btn" aria-label="删除" @click="removeFile(f)"><Icon name="trash" :size="16" /></button>
          </div>
        </article>
      </div>
      <EmptyState v-else icon="folder" title="还没有文件" hint="上传后就能在聊天里点名让 AI 读">
        <button type="button" class="ax-btn is-primary" @click="fileInput.click()">上传第一个文件</button>
      </EmptyState>
    </template>

    <Sheet :open="editorOpen" :title="editing ? '编辑收藏' : '加收藏'" side="right" @close="editorOpen = false">
      <div class="field">
        <label>类型</label>
        <div class="ax-seg">
          <button v-for="k in KINDS" :key="k.v" type="button" class="ax-seg-item" :class="{ 'is-on': form.kind===k.v }" @click="form.kind=k.v">
            <Icon :name="k.icon" :size="14" />{{ k.label }}
          </button>
        </div>
      </div>
      <div v-if="form.kind!=='image'" class="field">
        <label>{{ form.kind==='link' ? '网址（每行一个，自动补全 https）' : '内容（可多行）' }}</label>
        <textarea v-model="form.content" :rows="form.kind==='link' ? 4 : 5" :placeholder="form.kind==='link' ? 'example.com（每行一个网址）' : '写点什么…'" />
      </div>
      <div class="field">
        <label>图片（可多选，已选 {{ form.images.length }} 张<span v-if="imagesUploading"> · 上传中 {{ imagesUploading }} 张…</span>）</label>
        <input type="file" accept="image/*" multiple @change="onImagesPick" />
        <div v-if="form.images.length" class="img-grid" style="margin-top:8px">
          <div v-for="(img, i) in form.images" :key="i" class="img-cell">
            <img :src="previewUrl(img)" alt="预览" />
            <button type="button" class="ax-icon-btn" aria-label="移除这张" @click="removeImage(i)"><Icon name="x" :size="12" /></button>
          </div>
        </div>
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
        <button type="button" class="ax-btn is-primary" :disabled="saving || imagesUploading > 0" @click="save">{{ imagesUploading > 0 ? '图片上传中…' : saving ? '保存中…' : '保存' }}</button>
      </div>
    </Sheet>

    <Sheet :open="tagOpen" title="管理标签" side="right" @close="tagOpen=false">
      <div class="field">
        <label>新建标签</label>
        <div class="toolbar">
          <input v-model="newTag" placeholder="标签名" @keyup.enter="addTag" />
          <button type="button" class="ax-btn is-primary" @click="addTag">添加</button>
        </div>
      </div>
      <div class="chips">
        <span v-for="t in tags" :key="t.id" class="chip" :class="{ 'is-fixed': t.name === ARCHIVE_NAME }">
          {{ t.name }}
          <Icon v-if="t.name === ARCHIVE_NAME" name="lock" :size="11" title="固定标签，不可删除" />
          <button v-else type="button" class="ax-chip-x" aria-label="删除标签" @click="removeTag(t)"><Icon name="x" :size="12" /></button>
        </span>
      </div>
      <p class="ax-sub" style="margin-top:10px">「归档」是固定标签：在编辑收藏时勾选它，普通列表就不显示，点「展示归档」可查看。</p>
    </Sheet>
  </div>
</template>

<style scoped>
.fv-tabs { margin-bottom: 14px; }
.ax-head-sub .ax-btn.is-on { border-color: var(--ax-accent); color: var(--ax-accent); }
.chip.is-fixed { display: inline-flex; align-items: center; gap: 4px; }
.fv-card { align-content: start; cursor: pointer; min-width: 0; grid-template-columns: minmax(0, 1fr); }
.fv-card-title { margin: 0 0 6px; }
.fv-head { display: flex; align-items: center; gap: 8px; min-height: 34px; min-width: 0; }
.fv-head .card-actions { margin-left: auto; flex: none; }
.fv-host { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fv-links { display: grid; gap: 4px; min-width: 0; }
.fv-link {
  display: flex; align-items: flex-start; gap: 6px; min-width: 0; max-width: 100%;
  text-decoration: none; line-height: 1.45;
}
.fv-link-text { min-width: 0; overflow-wrap: anywhere; word-break: break-all; }
.fv-link .ax-ico { flex: none; color: var(--ax-accent); margin-top: 3px; }
.fv-link:hover { color: var(--ax-accent); }
.fv-text { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.7; }

.fv-file { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 10px 12px; align-items: center; }
.fv-ext {
  display: grid; place-items: center;
  width: 46px; height: 46px;
  border-radius: var(--ax-radius-sm);
  background: var(--ax-accent-soft); color: var(--ax-accent);
  font-family: var(--ax-font-mono); font-size: 11px; font-weight: 700; letter-spacing: 0.04em;
}
.fv-file-main { min-width: 0; display: grid; gap: 2px; }
.fv-file-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fv-file .card-actions, .fv-file .toolbar { grid-column: 1 / -1; }
</style>
