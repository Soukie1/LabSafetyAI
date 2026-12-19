<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CirclePlus, Delete, Document, FolderOpened, Reading, Refresh, Search, UploadFilled } from '@element-plus/icons-vue'
import { api, type DocumentDetail, type DocumentSummary, type OverviewResponse } from '../api'

const CATEGORY_COLORS: Record<string, string> = {
  通用规则: '#0f766e',
  个体防护: '#0ea5e9',
  工程控制: '#7c3aed',
  化学品储存: '#e58b37',
  压缩气体: '#0284c7',
  设备安全: '#8b5cf6',
  酸碱安全: '#dc2626',
  应急处置: '#e04f85',
  有机溶剂: '#d97706',
  废物处置: '#65a30d',
  生物安全: '#0d9488',
  补充资料: '#64748b',
}

const documents = ref<DocumentSummary[]>([])
const categories = ref<{ name: string; count: number }[]>([])
const overview = ref<OverviewResponse | null>(null)
const loading = ref(true)
const search = ref('')
const activeCategory = ref('全部')
const visibleCount = ref(8)
const drawerVisible = ref(false)
const detailLoading = ref(false)
const activeDoc = ref<DocumentDetail | null>(null)
const addDialog = ref(false)
const addMode = ref<'text' | 'file'>('text')
const submitting = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const selectedFile = ref<File | null>(null)
const dragOver = ref(false)
const form = reactive({ title: '', category: '补充资料', source: '', content: '' })

const filteredDocs = computed(() => {
  const q = search.value.trim().toLowerCase()
  return documents.value.filter((doc) => {
    if (activeCategory.value !== '全部' && doc.category !== activeCategory.value) return false
    if (!q) return true
    return `${doc.title} ${doc.preview} ${doc.id} ${doc.category} ${doc.source}`.toLowerCase().includes(q)
  })
})
const visibleDocs = computed(() => filteredDocs.value.slice(0, visibleCount.value))
const remainingCount = computed(() => Math.max(0, filteredDocs.value.length - visibleCount.value))

function colorFor(category: string): string {
  return CATEGORY_COLORS[category] || '#0f766e'
}

function categoryOptions(): string[] {
  const base = categories.value.map((item) => item.name)
  return Array.from(new Set([...base, '补充资料', '实验室制度', '应急处理', '设备操作']))
}

async function loadData(showMessage = false) {
  loading.value = true
  try {
    const [docs, ov] = await Promise.all([api.documents(), api.overview()])
    documents.value = docs.items
    categories.value = docs.categories
    overview.value = ov
    if (showMessage) ElMessage.success('知识库列表已刷新')
  } catch (error: any) {
    ElMessage.error(error.message || '知识库加载失败')
  } finally {
    loading.value = false
  }
}

async function openDocument(doc: DocumentSummary) {
  drawerVisible.value = true
  detailLoading.value = true
  activeDoc.value = null
  try {
    activeDoc.value = await api.document(doc.id)
  } catch (error: any) {
    ElMessage.error(error.message || '文档加载失败')
    drawerVisible.value = false
  } finally {
    detailLoading.value = false
  }
}

function resetForm() {
  form.title = ''
  form.category = '补充资料'
  form.source = ''
  form.content = ''
  selectedFile.value = null
  addMode.value = 'text'
  if (fileInput.value) fileInput.value.value = ''
}

function openAddDialog() {
  resetForm()
  addDialog.value = true
}

function chooseFile() {
  fileInput.value?.click()
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] || null
  setFile(file)
}

function setFile(file: File | null) {
  if (!file) return
  const allowed = ['.txt', '.md', '.markdown', '.pdf', '.docx']
  const lower = file.name.toLowerCase()
  if (!allowed.some((ext) => lower.endsWith(ext))) {
    ElMessage.warning('仅支持 .txt、.md、.pdf 或 .docx 文件')
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    ElMessage.warning('文件大小不能超过 5 MB')
    return
  }
  selectedFile.value = file
  if (!form.title) form.title = file.name.replace(/\.[^.]+$/, '').slice(0, 80)
}

function onDrop(event: DragEvent) {
  dragOver.value = false
  setFile(event.dataTransfer?.files?.[0] || null)
}

function formatSize(size: number): string {
  return size > 1024 * 1024 ? `${(size / 1024 / 1024).toFixed(2)} MB` : `${Math.ceil(size / 1024)} KB`
}

async function submitDocument() {
  if (submitting.value) return
  if (addMode.value === 'text') {
    if (form.title.trim().length < 2) return ElMessage.warning('请填写 2 个字符以上的文档标题')
    if (!form.content.trim()) return ElMessage.warning('请粘贴需要加入知识库的文本内容')
  } else if (!selectedFile.value) {
    return ElMessage.warning('请先选择需要上传的文件')
  }
  submitting.value = true
  try {
    let result: { message: string; document: DocumentDetail }
    if (addMode.value === 'text') {
      result = await api.addDocument({
        title: form.title.trim(),
        category: form.category.trim() || '补充资料',
        content: form.content.trim(),
        source: form.source.trim() || undefined,
      })
    } else {
      const formData = new FormData()
      formData.append('file', selectedFile.value as File)
      formData.append('title', form.title.trim())
      formData.append('category', form.category.trim() || '补充资料')
      if (form.source.trim()) formData.append('source', form.source.trim())
      result = await api.uploadDocument(formData)
    }
    addDialog.value = false
    ElMessage.success(result.message || '资料已加入知识库并完成索引重建')
    await loadData()
    activeCategory.value = '全部'
    search.value = ''
    visibleCount.value = 8
  } catch (error: any) {
    ElMessage.error(error.message || '资料添加失败')
  } finally {
    submitting.value = false
  }
}

async function removeDocument(doc: DocumentSummary) {
  try {
    await ElMessageBox.confirm(`确认从知识库删除《${doc.title}》？删除后将立即重建检索索引。`, '删除补充资料', {
      confirmButtonText: '确认删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await api.deleteDocument(doc.id)
    ElMessage.success('资料已删除并重建索引')
    if (activeDoc.value?.id === doc.id) drawerVisible.value = false
    await loadData()
  } catch (error: any) {
    ElMessage.error(error.message || '删除失败')
  }
}

function selectCategory(name: string) {
  activeCategory.value = name
}

watch([search, activeCategory], () => {
  visibleCount.value = 8
})

onMounted(() => loadData())
</script>

<template>
  <div class="documents-page">
    <div class="page-heading">
      <div>
        <div class="eyebrow">KNOWLEDGE BASE · 可信语料</div>
        <h1 class="page-title">一切回答，始于可信资料</h1>
        <p class="page-subtitle">
          知识库是检索增强生成的事实底座。每份资料按标题层级切分为语义片段，经中文分词 BM25 与字符 n-gram 向量双通道索引，回答中的每个引用都能回到这里的原文。
        </p>
      </div>
      <div class="heading-actions">
        <button class="soft-button" :disabled="loading" @click="loadData(true)"><el-icon><Refresh /></el-icon>刷新</button>
        <button class="soft-button primary" @click="openAddDialog"><el-icon><CirclePlus /></el-icon>添加资料</button>
      </div>
    </div>

    <div class="corpus-banner panel">
      <div class="banner-art">
        <div class="book-stack"><span></span><span></span><span></span><span></span></div>
      </div>
      <div class="banner-main">
        <div class="banner-kicker">CORPUS OVERVIEW</div>
        <div class="banner-title">高校实验室安全教育语料库 <span class="banner-dot"></span> 检索索引在线</div>
        <div class="banner-desc">以“通用规则—危害—防护—处置”为主线的人工整理教学语料，支持管理员继续补充学校制度、SOP 或培训材料。</div>
      </div>
      <div class="banner-stats">
        <div><strong>{{ documents.length }}</strong><span>份资料</span></div>
        <i></i>
        <div><strong>{{ overview?.knowledge.chunks || '—' }}</strong><span>个语义片段</span></div>
        <i></i>
        <div><strong>{{ Math.round((overview?.knowledge.characters || 0) / 100) / 10 || '—' }}k</strong><span>字知识内容</span></div>
      </div>
    </div>

    <div class="filter-row">
      <div class="doc-search">
        <el-icon><Search /></el-icon>
        <input v-model="search" placeholder="搜索资料标题、摘要、分类或编号…" />
        <button v-if="search" @click="search = ''">×</button>
      </div>
      <div class="category-tabs">
        <button :class="{ active: activeCategory === '全部' }" @click="selectCategory('全部')">全部<small>{{ documents.length }}</small></button>
        <button v-for="item in categories" :key="item.name" :class="{ active: activeCategory === item.name }" @click="selectCategory(item.name)">
          <i :style="{ background: colorFor(item.name) }"></i>{{ item.name }}<small>{{ item.count }}</small>
        </button>
      </div>
    </div>

    <div v-if="loading" class="doc-skeleton-grid">
      <div v-for="i in 6" :key="i" class="doc-skeleton panel"><span></span><span></span><span></span><span></span></div>
    </div>
    <div v-else-if="!visibleDocs.length" class="empty-docs panel">
      <div class="empty-docs-art"><el-icon><FolderOpened /></el-icon></div>
      <h3>没有找到匹配的资料</h3>
      <p>换一个关键词，或者添加一份新的安全资料到知识库。</p>
      <button class="soft-button primary" @click="openAddDialog"><el-icon><CirclePlus /></el-icon>添加资料</button>
    </div>
    <template v-else>
      <div class="docs-grid">
        <article v-for="(doc, index) in visibleDocs" :key="doc.id" class="doc-card panel" :style="{ '--accent': colorFor(doc.category), '--delay': `${index * 25}ms` }" @click="openDocument(doc)">
          <div class="doc-topline">
            <span class="doc-id">{{ doc.id }}</span>
            <span class="doc-category"><i></i>{{ doc.category }}</span>
            <span v-if="doc.custom" class="custom-flag">我的补充</span>
            <span v-else class="builtin-flag">内置语料</span>
          </div>
          <h3>{{ doc.title }}</h3>
          <p class="doc-preview">{{ doc.preview }}</p>
          <div class="doc-footer">
            <div class="doc-facts">
              <span><el-icon><Reading /></el-icon>{{ doc.section_count }} 个片段</span>
              <span>{{ doc.char_count }} 字</span>
              <span class="doc-source">{{ doc.source }}</span>
            </div>
            <button v-if="doc.custom" class="doc-delete" title="删除补充资料" @click.stop="removeDocument(doc)"><el-icon><Delete /></el-icon></button>
            <span v-else class="doc-open">阅读原文 <em>↗</em></span>
          </div>
          <div class="doc-accent"></div>
        </article>
      </div>
      <div class="docs-bottom">
        <button v-if="remainingCount" class="soft-button load-more" @click="visibleCount += 8">加载更多资料<small>还有 {{ remainingCount }} 份</small></button>
        <div v-else class="all-shown"><span></span>已显示全部 {{ filteredDocs.length }} 份资料<span></span></div>
      </div>
    </template>

    <el-drawer v-model="drawerVisible" size="560px" :with-header="false" class="doc-drawer">
      <div v-if="detailLoading" class="drawer-loading"><span class="graph-spinner"></span>正在读取原文…</div>
      <div v-else-if="activeDoc" class="drawer-content">
        <div class="drawer-top" :style="{ '--accent': colorFor(activeDoc.category) }">
          <button class="drawer-close" @click="drawerVisible = false">×</button>
          <div class="drawer-meta"><span class="doc-id">{{ activeDoc.id }}</span><span class="doc-category"><i></i>{{ activeDoc.category }}</span></div>
          <h2>{{ activeDoc.title }}</h2>
          <p>{{ activeDoc.source }}</p>
          <div class="drawer-facts"><span>{{ activeDoc.sections.length }} 个片段</span><span>{{ activeDoc.sections.reduce((sum, s) => sum + s.text.length, 0) }} 字</span><span v-if="activeDoc.created_at">收录于 {{ activeDoc.created_at.slice(0, 10) }}</span></div>
        </div>
        <div class="drawer-sections">
          <section v-for="(section, index) in activeDoc.sections" :key="index" class="drawer-section">
            <div class="drawer-section-head"><span>{{ String(index + 1).padStart(2, '0') }}</span><h4>{{ section.heading }}</h4></div>
            <p>{{ section.text }}</p>
            <div class="chunk-tag">向量片段 {{ activeDoc.id }}-{{ String(index + 1).padStart(2, '0') }} · 已进入 BM25 与 TF-IDF 索引</div>
          </section>
        </div>
        <div class="drawer-foot">以上内容作为检索证据参与 RAG 生成；引用编号与「安全问答」页面一一对应。</div>
      </div>
    </el-drawer>

    <el-dialog v-model="addDialog" width="660px" :close-on-click-modal="false" class="add-doc-dialog" destroy-on-close>
      <template #header>
        <div class="dialog-heading">
          <div class="dialog-icon"><el-icon><Document /></el-icon></div>
          <div><h3>添加安全资料</h3><p>加入知识库后会自动切分片段并重建检索索引</p></div>
        </div>
      </template>
      <div class="mode-tabs">
        <button :class="{ active: addMode === 'text' }" @click="addMode = 'text'"><span>TXT</span>粘贴文本</button>
        <button :class="{ active: addMode === 'file' }" @click="addMode = 'file'"><span>PDF</span>上传文件</button>
      </div>
      <div class="form-grid">
        <label class="form-field"><span>资料标题 <em>*</em></span><el-input v-model="form.title" maxlength="80" show-word-limit placeholder="例如：XX学院实验室气瓶管理规定" /></label>
        <label class="form-field"><span>资料分类</span><el-select v-model="form.category" filterable allow-create default-first-option placeholder="选择或输入分类"><el-option v-for="name in categoryOptions()" :key="name" :label="name" :value="name" /></el-select></label>
        <label class="form-field full"><span>来源说明</span><el-input v-model="form.source" maxlength="120" placeholder="选填，例如：2026 年实验室安全手册（节选）" /></label>
      </div>
      <div v-if="addMode === 'text'" class="content-field">
        <div class="content-label"><span>正文内容 <em>*</em></span><small>支持 Markdown 标题（## 小节名）自动分节 · 不超过 20000 字</small></div>
        <el-input v-model="form.content" type="textarea" :rows="9" maxlength="20000" show-word-limit resize="none" placeholder="粘贴安全规程、操作说明或培训资料…&#10;&#10;可用 ## 小节标题 组织内容，例如：&#10;## 气瓶存放要求&#10;气瓶应直立固定…" />
      </div>
      <div v-else class="file-field">
        <input ref="fileInput" type="file" accept=".txt,.md,.markdown,.pdf,.docx" hidden @change="onFileChange" />
        <div class="drop-zone" :class="{ over: dragOver, has: selectedFile }" @click="chooseFile" @dragover.prevent="dragOver = true" @dragleave.prevent="dragOver = false" @drop.prevent="onDrop">
          <div class="upload-orb"><el-icon><UploadFilled /></el-icon></div>
          <template v-if="selectedFile">
            <strong>{{ selectedFile.name }}</strong><small>{{ formatSize(selectedFile.size) }} · 点击可重新选择</small>
          </template>
          <template v-else>
            <strong>点击选择或拖拽文件到这里</strong><small>支持 .txt / .md / .pdf / .docx · 单个文件不超过 5 MB</small>
          </template>
        </div>
        <div class="file-note">上传后系统会提取文字内容并按小节或段落切分；扫描版 PDF 暂不支持 OCR。</div>
      </div>
      <div class="dialog-tip"><b>索引说明</b> 新资料将即时参与之后的问答检索；内置演示语料受保护，不会被误删。</div>
      <template #footer>
        <button class="soft-button" :disabled="submitting" @click="addDialog = false">取消</button>
        <button class="soft-button primary submit-doc" :disabled="submitting" @click="submitDocument"><span v-if="submitting" class="small-spinner"></span>{{ submitting ? '正在切分并重建索引…' : '加入知识库' }}</button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.documents-page { padding-top: 1px; }
.heading-actions { display: flex; gap: 8px; flex: none; }
.corpus-banner { position: relative; display: flex; align-items: center; gap: 17px; padding: 16px 21px; margin-bottom: 14px; overflow: hidden; background: linear-gradient(118deg, #f8fdfb 0%, #eef9f4 48%, #f8fbf0 100%); border-color: #d7ebe2; }
.corpus-banner::after { content: ''; position: absolute; width: 260px; height: 260px; right: 170px; top: -180px; border: 1px solid rgba(134, 196, 175, 0.2); border-radius: 50%; box-shadow: 0 0 0 28px rgba(190, 230, 213, 0.11), 0 0 0 64px rgba(190, 230, 213, 0.08); pointer-events: none; }
.banner-art { width: 57px; height: 57px; flex: none; display: flex; align-items: center; justify-content: center; border-radius: 16px; background: linear-gradient(145deg, #dff6ed, #c8ecdf); box-shadow: inset 0 0 0 1px rgba(255,255,255,.5); }
.book-stack { position: relative; width: 33px; height: 31px; }.book-stack span { position: absolute; left: 1px; width: 28px; height: 7px; border-radius: 2px 4px 4px 2px; background: #0f766e; border-left: 3px solid #d9f99d; }.book-stack span:nth-child(1) { top: 1px; }.book-stack span:nth-child(2) { top: 8px; width: 31px; background: #2c9a8b; }.book-stack span:nth-child(3) { top: 15px; width: 26px; background: #e1a04e; border-left-color: #fff7dc; }.book-stack span:nth-child(4) { top: 22px; width: 29px; background: #0f766e; }
.banner-main { flex: 1; min-width: 0; position: relative; z-index: 1; }
.banner-kicker { margin-bottom: 4px; color: #69958a; font-size: 8px; font-weight: 800; letter-spacing: 0.16em; }
.banner-title { color: #174c41; font-family: "STZhongsong", "Microsoft YaHei", serif; font-size: 18px; font-weight: 700; letter-spacing: -0.015em; }
.banner-dot { display: inline-block; width: 6px; height: 6px; margin: 0 6px 2px 5px; border-radius: 50%; background: #10b981; box-shadow: 0 0 0 3px rgba(16,185,129,.13); }
.banner-desc { max-width: 640px; margin-top: 5px; color: #77948b; font-size: 10px; line-height: 1.65; }
.banner-stats { position: relative; z-index: 1; flex: none; display: flex; align-items: center; gap: 14px; padding-left: 18px; }
.banner-stats div { display: flex; flex-direction: column; align-items: center; gap: 2px; }.banner-stats strong { color: #155d4e; font-family: Georgia, serif; font-size: 24px; font-weight: 700; line-height: 1; letter-spacing: -0.03em; }.banner-stats span { color: #88a097; font-size: 8.5px; }.banner-stats i { width: 1px; height: 27px; background: #d6e9df; }
.filter-row { display: flex; align-items: center; gap: 12px; margin-bottom: 13px; }
.doc-search { position: relative; flex: 0 0 254px; display: flex; align-items: center; gap: 7px; height: 35px; padding: 0 11px; border: 1px solid #d7e4de; border-radius: 10px; background: rgba(255,255,255,.8); color: #8aa098; transition: all .18s ease; }.doc-search:focus-within { border-color: #89cbbd; background: #fff; box-shadow: 0 0 0 3px rgba(16,185,129,.06); }.doc-search input { flex: 1; min-width: 0; border: none; outline: none; background: transparent; color: #2e5149; font-size: 10.5px; }.doc-search input::placeholder { color: #9baca7; }.doc-search button { border: none; background: transparent; color: #9aaca6; font-size: 16px; line-height: 1; }
.category-tabs { display: flex; align-items: center; gap: 4px; overflow-x: auto; min-width: 0; padding-bottom: 1px; flex: 1; }
.category-tabs button { flex: none; display: inline-flex; align-items: center; gap: 4px; height: 29px; padding: 0 9px; color: #657e77; background: transparent; border: 1px solid transparent; border-radius: 8px; font-size: 9.5px; font-weight: 600; white-space: nowrap; transition: all .16s ease; }.category-tabs button:hover { background: rgba(255,255,255,.7); }.category-tabs button.active { color: #155f54; background: #fff; border-color: #d4e7df; box-shadow: 0 2px 6px rgba(15,70,55,.04); }.category-tabs button i { width: 5px; height: 5px; border-radius: 50%; }.category-tabs button small { color: #9eafa9; font-family: Georgia, serif; font-size: 8px; font-weight: 400; }.category-tabs button.active small { color: #4a9b8c; }
.docs-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 11px; }
.doc-card { position: relative; min-width: 0; padding: 13px 15px 11px 17px; cursor: pointer; overflow: hidden; background: rgba(255,255,255,.88); animation: cardIn .35s ease both; animation-delay: var(--delay); transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease; }
@keyframes cardIn { from { opacity: 0; transform: translateY(7px); } to { opacity: 1; transform: translateY(0); } }
.doc-card:hover { transform: translateY(-2px); border-color: color-mix(in srgb, var(--accent) 28%, #dbe8e2); box-shadow: 0 8px 23px rgba(18, 68, 56, 0.075); }
.doc-accent { position: absolute; left: 0; top: 0; bottom: 0; width: 3px; background: var(--accent); opacity: .84; }
.doc-topline { display: flex; align-items: center; gap: 6px; margin-bottom: 7px; }
.doc-id { display: inline-flex; align-items: center; height: 19px; padding: 0 5px; color: #6a8078; font-family: Georgia, serif; font-size: 9px; font-weight: 700; letter-spacing: 0.03em; background: #f1f7f4; border-radius: 5px; }
.doc-category { display: inline-flex; align-items: center; gap: 4px; color: color-mix(in srgb, var(--accent) 82%, #345a50); font-size: 9px; font-weight: 650; }.doc-category i { width: 5px; height: 5px; border-radius: 50%; background: var(--accent); }
.custom-flag, .builtin-flag { margin-left: auto; font-size: 8px; letter-spacing: .02em; }.custom-flag { color: #137467; background: #e3f6ef; border: 1px solid #c5ebdf; border-radius: 5px; padding: 1px 5px; }.builtin-flag { color: #9aa9a5; }
.doc-card h3 { margin: 0 0 6px; color: #1d453d; font-size: 14px; font-weight: 750; letter-spacing: -0.005em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.doc-preview { margin: 0; min-height: 35px; color: #6e8580; font-size: 10.5px; line-height: 1.68; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.doc-footer { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 10px; padding-top: 8px; border-top: 1px solid #edf3f0; }
.doc-facts { display: flex; align-items: center; gap: 9px; min-width: 0; color: #94a7a1; font-size: 8.5px; white-space: nowrap; }.doc-facts span { display: inline-flex; align-items: center; gap: 3px; }.doc-facts .el-icon { font-size: 11px; color: #7aa598; }.doc-source { min-width: 0; overflow: hidden; text-overflow: ellipsis; max-width: 185px; color: #a1b1ac; }
.doc-open { flex: none; color: #578d81; font-size: 9px; font-weight: 650; }.doc-open em { margin-left: 2px; font-style: normal; color: #90b3a9; }
.doc-card:hover .doc-open { color: #0f766e; }
.doc-delete { flex: none; width: 24px; height: 23px; display: inline-flex; align-items: center; justify-content: center; border: none; border-radius: 6px; color: #a2b2ad; background: transparent; }.doc-delete:hover { color: #c5314e; background: #fff0f3; }
.docs-bottom { display: flex; justify-content: center; padding: 17px 0 3px; }.load-more { min-width: 205px; justify-content: center; background: rgba(255,255,255,.7); border-style: dashed; color: #597e74; }.load-more small { color: #98aca5; font-size: 8.5px; font-weight: 500; margin-left: 3px; }.all-shown { display: flex; align-items: center; gap: 10px; color: #9cafaa; font-size: 9px; }.all-shown span { width: 35px; height: 1px; background: #dce8e3; }
.doc-skeleton-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 11px; }.doc-skeleton { display: flex; flex-direction: column; gap: 10px; padding: 18px; }.doc-skeleton span { display: block; height: 11px; border-radius: 5px; background: linear-gradient(90deg, #e7f0ec 25%, #f5faf7 50%, #e7f0ec 75%); background-size: 200% 100%; animation: shimmer 1.3s infinite; }.doc-skeleton span:nth-child(1) { width: 37%; height: 9px; }.doc-skeleton span:nth-child(2) { width: 71%; height: 15px; }.doc-skeleton span:nth-child(3) { width: 94%; }.doc-skeleton span:nth-child(4) { width: 45%; height: 8px; }
@keyframes shimmer { to { background-position: -200% 0; } }
.empty-docs { display: flex; flex-direction: column; align-items: center; padding: 43px 20px; background: rgba(255,255,255,.75); }.empty-docs-art { width: 54px; height: 54px; display: flex; align-items: center; justify-content: center; margin-bottom: 12px; border-radius: 16px; color: #559d8c; background: #e9f7f2; font-size: 25px; }.empty-docs h3 { margin: 0 0 5px; color: #365b52; font-size: 14px; }.empty-docs p { margin: 0 0 14px; color: #90a49e; font-size: 10px; }

.drawer-loading { display: flex; align-items: center; justify-content: center; gap: 9px; height: 260px; color: #6e8e85; font-size: 12px; }.drawer-loading .graph-spinner { width: 17px; height: 17px; border: 2px solid #d5ebe3; border-top-color: #169682; border-radius: 50%; animation: spinSlow .8s linear infinite; }
.drawer-content { padding: 3px 3px 12px; }.drawer-top { position: relative; padding: 4px 4px 18px; border-bottom: 1px solid #e3ece8; }.drawer-close { position: absolute; right: 0; top: -4px; width: 30px; height: 30px; border: 1px solid #dbe8e3; border-radius: 9px; color: #7f9790; background: #fff; font-size: 20px; line-height: 1; }.drawer-close:hover { color: #1b6f61; background: #f1faf6; }.drawer-meta { display: flex; align-items: center; gap: 6px; padding-right: 40px; }.drawer-meta .doc-category { color: color-mix(in srgb, var(--accent) 80%, #2c554b); }
.drawer-top h2 { margin: 12px 0 7px; color: #173f36; font-family: "STZhongsong", "Microsoft YaHei", serif; font-size: 27px; line-height: 1.35; letter-spacing: -0.025em; font-weight: 700; }.drawer-top p { margin: 0; color: #809791; font-size: 10.5px; }.drawer-facts { display: flex; gap: 7px; flex-wrap: wrap; margin-top: 11px; }.drawer-facts span { padding: 3px 7px; color: #5d8076; font-size: 9px; background: #f3f9f6; border: 1px solid #e0ede7; border-radius: 6px; }
.drawer-sections { display: flex; flex-direction: column; gap: 16px; padding: 19px 4px 4px; }.drawer-section-head { display: flex; align-items: center; gap: 8px; }.drawer-section-head span { width: 24px; height: 24px; display: inline-flex; align-items: center; justify-content: center; color: #0f766e; background: #e2f5ee; border-radius: 7px; font-family: Georgia, serif; font-size: 9px; font-weight: 700; }.drawer-section h4 { margin: 0; color: #27544a; font-size: 13px; font-weight: 750; }.drawer-section p { margin: 9px 0 8px 32px; color: #425f58; font-size: 12px; line-height: 1.95; text-align: justify; }.chunk-tag { margin-left: 32px; color: #9caea8; font-size: 8.5px; letter-spacing: .01em; }.drawer-foot { margin-top: 22px; padding: 11px 13px; border: 1px dashed #cfe5dc; border-radius: 11px; color: #78948b; background: #f7fbf9; font-size: 10px; line-height: 1.7; }

.dialog-heading { display: flex; align-items: center; gap: 11px; }.dialog-icon { width: 39px; height: 39px; display: flex; align-items: center; justify-content: center; border-radius: 12px; color: #0f766e; background: #e2f5ee; font-size: 19px; }.dialog-heading h3 { margin: 0; color: #1d453d; font-size: 17px; font-weight: 800; }.dialog-heading p { margin: 4px 0 0; color: #8ca09a; font-size: 10px; }
.mode-tabs { display: flex; gap: 8px; margin: 1px 0 15px; }.mode-tabs button { flex: 1; display: flex; align-items: center; justify-content: center; gap: 7px; height: 37px; color: #68837b; background: #f6faf8; border: 1px solid #e1ede8; border-radius: 10px; font-size: 11px; font-weight: 650; transition: all .17s ease; }.mode-tabs button span { padding: 2px 5px; color: #7c9c92; font-family: Georgia, serif; font-size: 8px; font-weight: 700; background: #e6f1ed; border-radius: 4px; }.mode-tabs button.active { color: #0f695e; background: #eaf9f4; border-color: #9ad9ca; box-shadow: 0 0 0 2px rgba(16,185,129,.05); }.mode-tabs button.active span { color: #0f766e; background: #d3f0e6; }
.form-grid { display: grid; grid-template-columns: 1.3fr 1fr; gap: 11px; }.form-field { display: flex; flex-direction: column; gap: 6px; }.form-field.full { grid-column: 1 / -1; }.form-field > span, .content-label > span { color: #42665b; font-size: 10.5px; font-weight: 700; }.form-field em, .content-label em { color: #e26b4a; font-style: normal; }.form-field :deep(.el-input__wrapper), .form-field :deep(.el-select__wrapper) { min-height: 35px; border-radius: 9px; box-shadow: 0 0 0 1px #dbe8e2 inset; }.form-field :deep(.el-input__inner) { font-size: 11px; color: #284d44; }.content-field { margin-top: 12px; }.content-label { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 6px; }.content-label small { color: #98aaa4; font-size: 8.5px; }.content-field :deep(.el-textarea__inner) { color: #31554b; font-size: 11.5px; line-height: 1.8; border-radius: 10px; box-shadow: 0 0 0 1px #dbe8e2 inset; padding: 9px 11px; }.content-field :deep(.el-input__count) { color: #9eb0aa; background: transparent; font-size: 8px; }
.file-field { margin-top: 12px; }.drop-zone { display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 164px; gap: 6px; border: 1.5px dashed #b9dacf; border-radius: 13px; background: #f9fcfa; cursor: pointer; transition: all .18s ease; }.drop-zone:hover, .drop-zone.over { border-color: #36a996; background: #f0fbf7; }.drop-zone.has { background: #effaf6; border-color: #69c7b2; }.upload-orb { width: 44px; height: 44px; display: flex; align-items: center; justify-content: center; margin-bottom: 2px; border-radius: 13px; color: #16917c; background: #dcf5ec; font-size: 21px; }.drop-zone strong { color: #36685b; font-size: 11.5px; font-weight: 700; }.drop-zone small { color: #91a7a0; font-size: 9px; }.file-note { margin-top: 7px; color: #97a9a3; font-size: 8.5px; }
.dialog-tip { margin-top: 13px; padding: 8px 10px; color: #7e958c; font-size: 9px; line-height: 1.65; background: #fffaf0; border: 1px solid #f2e4c6; border-radius: 8px; }.dialog-tip b { margin-right: 5px; color: #9b6a21; }
.small-spinner { width: 12px; height: 12px; border: 1.6px solid rgba(255,255,255,.35); border-top-color: #fff; border-radius: 50%; animation: spinSlow .8s linear infinite; }
@media (max-width: 1100px) {
  .corpus-banner { flex-wrap: wrap; }.banner-stats { width: 100%; justify-content: flex-start; padding: 9px 0 0; border-top: 1px solid #ddece5; }.banner-stats div { flex-direction: row; align-items: baseline; gap: 5px; }.banner-stats i { height: 18px; }.filter-row { align-items: flex-start; flex-direction: column; }.doc-search { flex-basis: 100%; width: 100%; }.category-tabs { width: 100%; }
}
@media (max-width: 760px) {
  .documents-page .page-heading { align-items: flex-start; flex-direction: column; }.docs-grid, .doc-skeleton-grid { grid-template-columns: 1fr; }.corpus-banner { padding: 13px; gap: 10px; }.banner-art { width: 43px; height: 43px; }.banner-title { font-size: 15px; }.banner-desc { font-size: 9px; }.doc-source { max-width: 120px; }.form-grid { grid-template-columns: 1fr; }.form-field.full { grid-column: auto; }
}
</style>
