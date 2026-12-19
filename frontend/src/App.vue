<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import {
  ChatDotRound,
  DataAnalysis,
  Document,
  Plus,
  Reading,
  Share,
} from '@element-plus/icons-vue'
import { api, type Conversation } from './api'

const route = useRoute()
const conversations = ref<Conversation[]>([])

const navItems = [
  { path: '/chat', label: '安全问答', caption: 'ASK · 有据可查', icon: ChatDotRound },
  { path: '/graph', label: '知识图谱', caption: 'GRAPH · 关系推理', icon: Share },
  { path: '/documents', label: '安全知识库', caption: 'CORPUS · 语料与索引', icon: Reading },
  { path: '/dashboard', label: '数据看板', caption: 'INSIGHT · 运行洞察', icon: DataAnalysis },
]

const pageTitle = computed(() => String(route.meta.title || '安全问答'))
const todayLabel = computed(() =>
  new Date().toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'short' }),
)
const recentConversations = computed(() => conversations.value.slice(0, 3))

async function refreshConversations() {
  try {
    const res = await api.conversations()
    conversations.value = res.items
  } catch {
    conversations.value = []
  }
}

onMounted(() => {
  refreshConversations()
  window.addEventListener('labsafety:conversation-updated', refreshConversations)
})
</script>

<template>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 48 48" fill="none">
            <path d="M24 4.5 40 10v12.2c0 9.8-6.4 17.2-16 21.3-9.6-4.1-16-11.5-16-21.3V10L24 4.5Z" fill="rgba(255,255,255,.1)" stroke="#B9F6DB" stroke-width="1.8"/>
            <path d="M24 14.2c5.7 2.2 8.8 5.4 8.8 10.2 0 3.3-1.6 6.2-4.2 8.5" stroke="#D9F99D" stroke-width="2.2" stroke-linecap="round"/>
            <path d="M15.2 25.4c4.6-5.8 10.2-8.2 16.9-7.2-1.8 5.5-4.8 9.2-9.1 11.1-2.8 1.2-5.4 1.2-7.8-3.9Z" fill="#A7F3D0" fill-opacity=".92"/>
            <path d="M17 26c3.4-2.2 6.8-3.9 10.4-5.1" stroke="#0B5C55" stroke-width="1.2" stroke-linecap="round"/>
          </svg>
        </div>
        <div>
          <div class="brand-name">LabSafety<span>AI</span></div>
          <div class="brand-sub">实验室安全智能体</div>
        </div>
      </div>

      <button class="new-chat" @click="$router.push('/chat?new=' + Date.now())">
        <el-icon><Plus /></el-icon>
        <span>发起新问答</span>
        <kbd>NEW</kbd>
      </button>

      <div class="nav-caption">工作空间</div>
      <nav class="nav-list">
        <router-link
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ active: route.path === item.path }"
        >
          <span class="nav-icon"><el-icon><component :is="item.icon" /></el-icon></span>
          <span class="nav-text">
            <strong>{{ item.label }}</strong>
            <small>{{ item.caption }}</small>
          </span>
          <span class="nav-dot"></span>
        </router-link>
      </nav>

      <div v-if="recentConversations.length" class="recent-block">
        <div class="nav-caption">最近问答</div>
        <router-link
          v-for="item in recentConversations"
          :key="item.id"
          :to="{ path: '/chat', query: { conversation: item.id } }"
          class="recent-item"
        >
          <el-icon><Document /></el-icon>
          <span>{{ item.title }}</span>
        </router-link>
      </div>

      <div class="sidebar-spacer"></div>

      <div class="engine-card">
        <div class="engine-orb"><span></span></div>
        <div class="engine-copy">
          <strong>AI 引擎已就绪</strong>
          <small>KG · Hybrid RAG · Traceable</small>
        </div>
        <span class="engine-live">LIVE</span>
      </div>
      <div class="sidebar-foot">
        <span>课程设计作品 · v1.0.0</span>
        <span>本地知识 · 可解释 · 可复现</span>
      </div>
    </aside>

    <div class="main-area">
      <header class="topbar">
        <div class="topbar-left">
          <div class="mobile-logo">LabSafety<span>AI</span></div>
          <span class="crumb-root">安全教育工作台</span>
          <span class="crumb-sep">/</span>
          <span class="crumb-current">{{ pageTitle }}</span>
        </div>
        <div class="topbar-right">
          <div class="local-chip"><span class="status-dot"></span>本地知识库 · 引用可溯源</div>
          <span class="today">{{ todayLabel }}</span>
          <a class="api-link" href="/docs" target="_blank" rel="noopener">API 文档 <span>↗</span></a>
        </div>
      </header>
      <main class="content-area">
        <router-view />
      </main>
    </div>
  </div>
</template>

<style scoped>
.sidebar {
  position: relative;
  display: flex;
  flex-direction: column;
  width: 252px;
  flex: 0 0 252px;
  height: 100vh;
  padding: 28px 18px 18px;
  overflow-y: auto;
  color: #e8f4ef;
  background:
    radial-gradient(circle at 0% 0%, rgba(44, 159, 137, 0.25), transparent 34%),
    radial-gradient(circle at 100% 96%, rgba(190, 242, 100, 0.1), transparent 32%),
    linear-gradient(172deg, #0c322e 0%, #082622 58%, #061e1c 100%);
  border-right: 1px solid rgba(255, 255, 255, 0.05);
}
.sidebar::after {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0.25;
  background-image: radial-gradient(rgba(255, 255, 255, 0.28) 0.6px, transparent 0.6px);
  background-size: 15px 15px;
  mask-image: linear-gradient(to bottom, black, transparent 68%);
}
.sidebar > * { position: relative; z-index: 1; }
.brand { display: flex; align-items: center; gap: 11px; padding: 1px 8px 25px; }
.brand-mark { width: 43px; height: 43px; flex: 0 0 43px; }
.brand-mark svg { width: 100%; height: 100%; display: block; }
.brand-name { color: #f5fcfa; font-size: 22px; font-weight: 850; letter-spacing: -0.035em; line-height: 1.1; }
.brand-name span { color: #bef264; margin-left: 2px; font-weight: 800; }
.brand-sub { margin-top: 5px; color: rgba(216, 241, 233, 0.6); font-size: 10px; letter-spacing: 0.16em; }
.new-chat {
  display: flex; align-items: center; gap: 9px; width: 100%; height: 45px; padding: 0 13px;
  border: 1px solid rgba(190, 242, 100, 0.24); border-radius: 13px;
  color: #102e27; background: linear-gradient(135deg, #d9f99d, #a7f3d0);
  box-shadow: 0 10px 25px rgba(0, 0, 0, 0.14);
  font-size: 13px; font-weight: 800; text-align: left; transition: transform 0.18s ease, box-shadow 0.18s ease;
}
.new-chat:hover { transform: translateY(-1px); box-shadow: 0 13px 27px rgba(0, 0, 0, 0.2); }
.new-chat .el-icon { font-size: 16px; }
.new-chat kbd {
  margin-left: auto; padding: 3px 5px; color: #285d4c; font-family: inherit;
  font-size: 8px; font-weight: 800; letter-spacing: 0.08em; border: 1px solid rgba(16, 70, 56, 0.15); border-radius: 5px; background: rgba(255, 255, 255, 0.35);
}
.nav-caption { padding: 26px 11px 9px; color: rgba(210, 236, 228, 0.4); font-size: 10px; font-weight: 700; letter-spacing: 0.15em; }
.nav-list { display: flex; flex-direction: column; gap: 4px; }
.nav-item {
  position: relative; display: flex; align-items: center; gap: 11px; min-height: 56px; padding: 8px 10px;
  color: rgba(221, 239, 233, 0.7); border-radius: 13px; transition: all 0.18s ease;
}
.nav-item:hover { background: rgba(255, 255, 255, 0.055); color: #fff; }
.nav-item.active { color: #f7fffc; background: linear-gradient(90deg, rgba(114, 211, 187, 0.19), rgba(255, 255, 255, 0.045)); box-shadow: inset 0 0 0 1px rgba(178, 240, 214, 0.11); }
.nav-item.active::before { content: ''; position: absolute; left: -18px; width: 3px; height: 23px; border-radius: 0 3px 3px 0; background: #bef264; box-shadow: 0 0 14px rgba(190, 242, 100, 0.55); }
.nav-icon { width: 33px; height: 33px; display: inline-flex; align-items: center; justify-content: center; border-radius: 10px; background: rgba(255, 255, 255, 0.055); font-size: 17px; }
.nav-item.active .nav-icon { color: #102e27; background: #a7f3d0; }
.nav-text { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.nav-text strong { font-size: 13px; font-weight: 700; letter-spacing: 0.01em; }
.nav-text small { color: rgba(213, 239, 230, 0.38); font-size: 8.5px; letter-spacing: 0.06em; }
.nav-dot { margin-left: auto; width: 4px; height: 4px; border-radius: 50%; background: transparent; }
.nav-item.active .nav-dot { background: #bef264; box-shadow: 0 0 7px #bef264; }
.recent-block { margin-top: 5px; }
.recent-item { display: flex; align-items: center; gap: 8px; padding: 8px 11px; color: rgba(219, 239, 231, 0.55); font-size: 11px; border-radius: 9px; }
.recent-item:hover { color: #effff9; background: rgba(255, 255, 255, 0.05); }
.recent-item span { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.recent-item .el-icon { font-size: 13px; flex: none; opacity: 0.65; }
.sidebar-spacer { flex: 1; min-height: 20px; }
.engine-card {
  display: flex; align-items: center; gap: 9px; padding: 11px 1px 12px; margin: 0 2px;
  border-top: 1px solid rgba(215, 242, 233, 0.1);
}
.engine-orb { width: 27px; height: 27px; flex: 0 0 27px; display: flex; align-items: center; justify-content: center; border: 1px solid rgba(190, 242, 100, 0.4); border-radius: 50%; background: rgba(190, 242, 100, 0.08); }
.engine-orb span { width: 8px; height: 8px; border-radius: 50%; background: #bef264; box-shadow: 0 0 8px #bef264; animation: breathe 2.8s ease-in-out infinite; }
@keyframes breathe { 50% { opacity: 0.55; transform: scale(0.72); } }
.engine-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.engine-copy strong { font-size: 11px; color: #e0f7ef; font-weight: 700; }
.engine-copy small { font-size: 8px; color: rgba(216, 242, 234, 0.4); letter-spacing: 0.025em; white-space: nowrap; }
.engine-live { margin-left: auto; font-size: 7.5px; letter-spacing: 0.1em; color: #bef264; font-weight: 800; }
.sidebar-foot { display: flex; flex-direction: column; gap: 3px; padding: 3px 1px 0; color: rgba(207, 235, 227, 0.3); font-size: 9px; letter-spacing: 0.02em; }
.topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 16px; flex: none; height: 70px; padding: 0 30px;
}
.topbar-left { display: flex; align-items: center; gap: 10px; min-width: 0; font-size: 12px; }
.crumb-root { color: #80918e; font-weight: 500; }
.crumb-sep { color: #b4c1bd; }
.crumb-current { color: var(--ink); font-weight: 800; }
.mobile-logo { display: none; }
.topbar-right { display: flex; align-items: center; gap: 18px; flex: none; }
.local-chip { display: inline-flex; align-items: center; gap: 7px; padding: 6px 10px; color: #34675d; font-size: 10px; font-weight: 700; background: rgba(230, 247, 240, 0.85); border: 1px solid #d2ebe1; border-radius: 999px; }
.status-dot { width: 6px; height: 6px; border-radius: 50%; background: #10b981; box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.13); }
.today { color: #7a8b88; font-size: 11px; font-weight: 500; }
.api-link { display: inline-flex; align-items: center; gap: 4px; padding: 6px 10px; color: var(--teal); font-size: 11px; font-weight: 700; border-radius: 9px; transition: all 0.18s ease; }
.api-link:hover { background: rgba(255, 255, 255, 0.8); }
.api-link span { font-size: 12px; }
@media (max-width: 1120px) {
  .today { display: none; }
  .topbar { padding: 0 20px; }
}
@media (max-width: 760px) {
  .sidebar { width: 100%; flex: none; height: auto; padding: 13px 14px; overflow: visible; }
  .brand { padding: 0 2px 10px; }
  .brand-mark { width: 32px; height: 32px; flex-basis: 32px; }
  .brand-name { font-size: 18px; }
  .brand-sub { display: none; }
  .new-chat { display: none; }
  .nav-caption, .recent-block, .sidebar-spacer, .engine-card, .sidebar-foot { display: none; }
  .nav-list { flex-direction: row; gap: 5px; }
  .nav-item { flex: 1; min-height: 40px; justify-content: center; padding: 6px 3px; gap: 5px; }
  .nav-item.active::before { display: none; }
  .nav-icon { width: 26px; height: 26px; font-size: 14px; background: none; }
  .nav-item.active .nav-icon { background: rgba(167, 243, 208, 0.15); color: #bef264; }
  .nav-text small { display: none; }
  .nav-text strong { font-size: 11px; }
  .nav-dot { display: none; }
  .topbar { height: 53px; padding: 0 14px; }
  .crumb-root, .crumb-sep { display: none; }
  .local-chip { font-size: 9px; }
  .api-link { display: none; }
}
</style>
