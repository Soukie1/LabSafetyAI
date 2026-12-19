<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowRight,
  ArrowUp,
  CircleCheck,
  Delete,
  Document,
  InfoFilled,
  MagicStick,
  Refresh,
  Search,
  WarningFilled,
} from '@element-plus/icons-vue'
import {
  api,
  type AskResponse,
  type AssistantMeta,
  type ChatMessage,
  type Conversation,
  type QuickQuestion,
  type SystemInfo,
} from '../api'
import { formatTime, modeLabel, richAnswer, typeLabel } from '../utils/format'

const route = useRoute()
const router = useRouter()

const messages = ref<ChatMessage[]>([])
const activeConversationId = ref<string | null>(null)
const question = ref('')
const loading = ref(false)
const historyLoading = ref(false)
const quickQuestions = ref<QuickQuestion[]>([])
const conversations = ref<Conversation[]>([])
const systemInfo = ref<SystemInfo | null>(null)
const chatScroller = ref<HTMLElement | null>(null)
const inputFocus = ref(false)

const latestAssistant = computed(() => [...messages.value].reverse().find((m) => m.role === 'assistant' && !m.pending))
const latestMeta = computed<AssistantMeta | null>(() => latestAssistant.value?.meta || null)

const pipelineSteps = computed(() => {
  const meta = latestMeta.value
  const intent = meta?.intent
  const entityNames = meta?.entities?.map((e) => e.name).slice(0, 3).join('、')
  const reasoningCount = meta?.reasoning?.length || 0
  const chunks = meta?.sources?.length || 0
  const hasAnswer = Boolean(meta)
  return [
    {
      key: 'intent',
      index: '01',
      title: '意图识别',
      caption: '字符 n-gram TF-IDF + 逻辑回归',
      done: hasAnswer,
      value: intent ? `${typeLabel(intent.label)} · ${(intent.confidence * 100).toFixed(0)}%` : '等待提问',
    },
    {
      key: 'entity',
      index: '02',
      title: '实体链接',
      caption: '最长 Span 优先 · 别名词典消歧',
      done: hasAnswer && Boolean(meta?.entities?.length),
      value: entityNames || (hasAnswer ? '未命中图谱实体' : '等待提问'),
    },
    {
      key: 'kg',
      index: '03',
      title: '知识图谱推理',
      caption: '类别继承 · 对称规则 · 前向链闭包',
      done: hasAnswer && reasoningCount > 0,
      value: hasAnswer ? (reasoningCount ? `${reasoningCount} 组推理结论` : '未触发显式符号推理') : '等待提问',
    },
    {
      key: 'rag',
      index: '04',
      title: '混合证据检索',
      caption: 'BM25 + 字符向量 · RRF 融合',
      done: hasAnswer && chunks > 0,
      value: hasAnswer ? (chunks ? `${chunks} 条被引用证据` : '无需外部证据') : '等待提问',
    },
    {
      key: 'generate',
      index: '05',
      title: '受控答案生成',
      caption: '仅依据核验事实与检索片段',
      done: hasAnswer,
      value: meta ? modeLabel(meta.mode) : '等待提问',
    },
  ]
})

function scrollToBottom(smooth = true) {
  nextTick(() => {
    const el = chatScroller.value
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: smooth ? 'smooth' : 'auto' })
  })
}

async function refreshConversations() {
  try {
    conversations.value = (await api.conversations()).items
  } catch {
    /* Sidebar history is non-critical. */
  }
}

async function loadConversation(id: string) {
  if (loading.value) return
  historyLoading.value = true
  try {
    const res = await api.conversation(id)
    activeConversationId.value = id
    messages.value = res.messages.map((m) => ({
      id: m.id,
      role: m.role,
      content: m.content,
      created_at: m.created_at,
      feedback: m.feedback ?? null,
      meta: m.meta as AssistantMeta | null | undefined,
    }))
    scrollToBottom(false)
  } catch (error: any) {
    ElMessage.error(error.message || '加载会话失败')
  } finally {
    historyLoading.value = false
  }
}

function startNewChat() {
  activeConversationId.value = null
  messages.value = []
  question.value = ''
  loading.value = false
  if (route.path !== '/chat' || route.query.conversation) router.replace('/chat')
}

function normalizeAnswer(res: AskResponse): ChatMessage {
  return {
    id: res.message_id,
    role: 'assistant',
    content: res.answer,
    created_at: res.created_at,
    feedback: null,
    meta: {
      intent: res.intent,
      entities: res.entities,
      reasoning: res.reasoning,
      sources: res.sources,
      retrieval_scores: res.retrieval_scores,
      mode: res.mode,
      insufficient: res.insufficient,
      refused: res.refused,
      latency_ms: res.latency_ms,
      fallback_reason: res.fallback_reason,
      disclaimer: res.disclaimer,
    },
  }
}

async function send(prefill?: string) {
  const text = (prefill ?? question.value).trim()
  if (!text || loading.value) return
  if (text.length > 500) {
    ElMessage.warning('问题最多输入 500 个字符')
    return
  }
  loading.value = true
  const now = new Date().toISOString()
  messages.value.push({ id: `local-user-${Date.now()}`, role: 'user', content: text, created_at: now })
  messages.value.push({ id: `pending-${Date.now()}`, role: 'assistant', content: '', created_at: now, pending: true })
  question.value = ''
  scrollToBottom()
  try {
    const res = await api.ask(text, activeConversationId.value)
    activeConversationId.value = res.conversation_id
    messages.value = messages.value.filter((m) => !m.pending)
    messages.value.push(normalizeAnswer(res))
    await refreshConversations()
    window.dispatchEvent(new Event('labsafety:conversation-updated'))
    scrollToBottom()
  } catch (error: any) {
    messages.value = messages.value.filter((m) => !m.pending)
    messages.value.push({
      id: `error-${Date.now()}`,
      role: 'assistant',
      content: `请求未能完成：${error.message || '未知错误'}\n请确认后端服务已启动，或稍后重试。`,
      created_at: new Date().toISOString(),
    })
    ElMessage.error(error.message || '发送失败')
    scrollToBottom()
  } finally {
    loading.value = false
  }
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    send()
  }
}

async function submitFeedback(message: ChatMessage, rating: -1 | 1) {
  if (!message.meta || typeof message.id !== 'number') return
  const next = message.feedback === rating ? 0 : rating
  try {
    await api.feedback(message.id, next)
    message.feedback = next
    if (next === 1) ElMessage.success('已记录：这条回答有帮助')
    else if (next === -1) ElMessage.info('已记录反馈，我们会持续改进')
    else ElMessage.info('已取消反馈')
  } catch (error: any) {
    ElMessage.error(error.message || '反馈提交失败')
  }
}

async function deleteConversation(item: Conversation) {
  try {
    await ElMessageBox.confirm(`删除会话“${item.title}”？此操作不会删除知识库内容。`, '删除会话', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await api.deleteConversation(item.id)
    await refreshConversations()
    window.dispatchEvent(new Event('labsafety:conversation-updated'))
    if (activeConversationId.value === item.id) startNewChat()
    ElMessage.success('会话已删除')
  } catch (error: any) {
    ElMessage.error(error.message || '删除失败')
  }
}

function tagClass(meta: AssistantMeta | null | undefined): string {
  if (!meta) return ''
  if (meta.refused) return 'refused'
  if (meta.insufficient) return 'caution'
  if (meta.reasoning?.length) return 'reasoned'
  return 'typical'
}

watch(
  () => route.query.conversation,
  (id) => {
    if (typeof id === 'string' && id && id !== activeConversationId.value) loadConversation(id)
  },
)
watch(
  () => route.query.new,
  (value) => {
    if (value) startNewChat()
  },
)

onMounted(async () => {
  try {
    const [q, info] = await Promise.all([api.quickQuestions(), api.system()])
    quickQuestions.value = q.items
    systemInfo.value = info
  } catch {
    /* welcome content still works without quick questions */
  }
  await refreshConversations()
  if (typeof route.query.conversation === 'string' && route.query.conversation) {
    await loadConversation(route.query.conversation)
  }
})
</script>

<template>
  <div class="chat-page">
    <section class="chat-shell panel">
      <header class="chat-header">
        <div class="assistant-identity">
          <div class="bot-mark">
            <svg viewBox="0 0 40 40" fill="none">
              <path d="M20 4.8 32.5 9v9.3c0 7.1-4.7 12.7-12.5 16.1C12.2 31 7.5 25.4 7.5 18.3V9L20 4.8Z" fill="#0c5c53"/>
              <path d="M20 12c4.4 1.6 6.8 4.1 6.8 7.8 0 2.8-1.3 5.1-3.7 7" stroke="#d9f99d" stroke-width="1.8" stroke-linecap="round"/>
              <path d="M13.3 20.3c3.5-4.4 7.8-6.2 12.9-5.5-1.4 4.2-3.7 7-7 8.5-2.1.9-4.1.8-5.9-3Z" fill="#a7f3d0"/>
            </svg>
          </div>
          <div>
            <div class="identity-name">实验室安全智能助手 <span class="online-dot"></span></div>
            <div class="identity-caption">知识图谱 × RAG · 每条回答附证据来源</div>
          </div>
        </div>
        <div class="chat-header-actions">
          <span class="header-chip"><span class="live-pip"></span>{{ activeConversationId ? '会话进行中' : '随时提问' }}</span>
          <button v-if="messages.length" class="soft-button" @click="startNewChat">
            <el-icon><MagicStick /></el-icon> 新对话
          </button>
        </div>
      </header>

      <div ref="chatScroller" class="chat-scroll" :class="{ 'is-empty': !messages.length }">
        <div v-if="!messages.length" class="welcome">
          <div class="welcome-glow glow-one"></div>
          <div class="welcome-glow glow-two"></div>
          <div class="welcome-inner">
            <div class="welcome-kicker"><span></span>LAB SAFETY · COPILOT</div>
            <h1>实验室安全，<br /><em>有问</em>必有据。</h1>
            <p class="welcome-desc">
              把分散的安全制度、化学品危害与应急处置，变成一条<strong>可推理、可检索、可溯源</strong>的回答。
              从“能不能放一起”到“溅到皮肤怎么办”，每一步都告诉你依据在哪里。
            </p>
            <div class="welcome-stats">
              <div><strong>32</strong><span>份安全资料</span></div>
              <i></i>
              <div><strong>88</strong><span>个图谱实体</span></div>
              <i></i>
              <div><strong>100%</strong><span>结论附来源</span></div>
            </div>
            <div class="quick-heading">
              <span>试试这样问</span>
              <small>点击即可开始 · 也可在下方自由输入</small>
            </div>
            <div class="quick-grid">
              <button v-for="(item, index) in quickQuestions" :key="item.text" class="quick-card" @click="send(item.text)">
                <span class="quick-num">0{{ index + 1 }}</span>
                <span class="quick-copy">
                  <strong>{{ item.text }}</strong>
                  <small>{{ item.tag }}</small>
                </span>
                <el-icon class="quick-arrow"><ArrowRight /></el-icon>
              </button>
            </div>
            <div class="welcome-domains">
              <span>化学品危害</span><i></i><span>个体防护</span><i></i><span>储存相容性</span><i></i><span>应急处置</span><i></i><span>废物处置</span><i></i><span>设备操作</span>
            </div>
          </div>
        </div>

        <div v-else class="message-list">
          <template v-for="msg in messages" :key="msg.id">
            <div v-if="msg.role === 'user'" class="msg-row user-row">
              <div class="user-bubble-wrap">
                <div class="bubble-caption">你 · {{ formatTime(msg.created_at) }}</div>
                <div class="user-bubble">{{ msg.content }}</div>
              </div>
              <div class="user-avatar">YOU</div>
            </div>

            <div v-else class="msg-row assistant-row">
              <div class="ai-avatar">
                <svg viewBox="0 0 36 36" fill="none">
                  <path d="M18 4.5 28.8 8v8.2c0 6.3-4.2 11.3-10.8 14.3-6.6-3-10.8-8-10.8-14.3V8L18 4.5Z" fill="#0c5c53"/>
                  <path d="M12.2 18.2c3.1-3.8 6.8-5.4 11.4-4.8-1.2 3.7-3.2 6.2-6.1 7.5-1.9.8-3.6.7-5.3-2.7Z" fill="#bef264"/>
                </svg>
              </div>
              <div class="assistant-column">
                <div v-if="msg.pending" class="thinking-card">
                  <div class="thinking-dots"><span></span><span></span><span></span></div>
                  <div><strong>正在检索资料并核验知识图谱…</strong><small>意图识别 → 实体链接 → 图谱推理 → 混合检索 → 受控生成</small></div>
                </div>
                <div v-else-if="!msg.meta" class="answer-card error-card">
                  <div class="answer-text">{{ msg.content }}</div>
                </div>
                <div v-else class="answer-card" :class="tagClass(msg.meta)">
                  <div class="answer-topline">
                    <div class="answer-tags">
                      <span class="pill" :class="msg.meta.refused ? 'rose' : msg.meta.insufficient ? 'amber' : 'teal'">
                        {{ msg.meta.refused ? '安全护栏已触发' : msg.meta.insufficient ? '证据不足 · 保守拒答' : msg.meta.reasoning.length ? '图谱推理 + RAG' : '混合 RAG' }}
                      </span>
                      <span v-if="msg.meta.intent && !msg.meta.refused" class="pill">{{ msg.meta.intent.name }} · {{ (msg.meta.intent.confidence * 100).toFixed(0) }}%</span>
                    </div>
                    <div class="answer-speed"><span></span>{{ msg.meta.latency_ms }} ms</div>
                  </div>

                  <div class="answer-text" v-html="richAnswer(msg.content)"></div>

                  <div v-if="msg.meta.reasoning?.length" class="reasoning-zone">
                    <div class="section-label">
                      <span class="section-icon graph-icon">
                        <svg viewBox="0 0 20 20" fill="none"><circle cx="5" cy="10" r="2.2" stroke="currentColor" stroke-width="1.5"/><circle cx="15" cy="5" r="2.2" stroke="currentColor" stroke-width="1.5"/><circle cx="15" cy="15" r="2.2" stroke="currentColor" stroke-width="1.5"/><path d="m7 9 6-3M7 11l6 3" stroke="currentColor" stroke-width="1.4"/></svg>
                      </span>
                      知识图谱推理
                      <small>{{ msg.meta.reasoning.length }} 组结论 · 由显式规则与闭包计算得出</small>
                    </div>
                    <div v-for="(res, rIndex) in msg.meta.reasoning" :key="`${msg.id}-reason-${rIndex}`" class="reasoning-result">
                      <div class="rr-head">
                        <span class="rr-relation">{{ res.relation_label }}</span>
                        <strong>{{ res.title }}</strong>
                      </div>
                      <div v-if="res.verdict" class="rr-verdict" :class="{ danger: res.kind === 'storage_conflict' }">
                        <el-icon v-if="res.kind === 'storage_conflict'"><WarningFilled /></el-icon>
                        <el-icon v-else><InfoFilled /></el-icon>
                        {{ res.verdict }}
                      </div>
                      <div v-if="res.items?.length" class="rr-chips">
                        <span v-for="item in res.items" :key="item.id" class="rr-chip" :class="{ inherited: item.derived }">
                          {{ item.name }}<small v-if="item.derived">继承</small>
                        </span>
                      </div>
                      <p v-if="res.explanation && res.explanation !== res.verdict" class="rr-explain">{{ res.explanation }}</p>
                    </div>
                  </div>

                  <div v-if="msg.meta.sources?.length" class="sources-zone">
                    <div class="section-label">
                      <span class="section-icon source-icon">
                        <svg viewBox="0 0 20 20" fill="none"><path d="M5 3.5h7l3 3v10H5v-13Z" stroke="currentColor" stroke-width="1.5"/><path d="M12 3.5v3h3M7.5 10h5M7.5 13h4" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>
                      </span>
                      证据来源
                      <small>{{ msg.meta.sources.length }} 条 · 点击卡片展开原文</small>
                    </div>
                    <div class="sources-grid">
                      <details v-for="source in msg.meta.sources" :key="source.chunk_id" class="source-card" :open="source.index === 1">
                        <summary>
                          <span class="source-index">{{ source.index }}</span>
                          <span class="source-summary">
                            <strong>{{ source.title }}</strong>
                            <small>{{ source.heading }} · {{ source.doc_id }}</small>
                          </span>
                          <span class="source-chevron">⌄</span>
                        </summary>
                        <div class="source-body">
                          <p>{{ source.text }}</p>
                          <div class="source-meta">{{ source.category }}<span v-if="source.scores?.bm25"> · BM25 {{ source.scores.bm25 }}</span><span v-if="source.scores?.vector"> · 向量 {{ source.scores.vector }}</span></div>
                        </div>
                      </details>
                    </div>
                  </div>

                  <div v-if="msg.meta.entities?.length && !msg.meta.refused" class="entity-strip">
                    <span class="entity-label">识别实体</span>
                    <span v-for="entity in msg.meta.entities" :key="entity.id" class="entity-pill">
                      <i :class="`entity-dot dot-${entity.type}`"></i>{{ entity.name }}<small>{{ entity.type_name }}</small>
                    </span>
                  </div>

                  <div class="answer-footer">
                    <div class="answer-disclaimer"><el-icon><InfoFilled /></el-icon><span>仅作安全教育参考，请以学校制度、实验 SOP 与化学品 SDS 为准。</span></div>
                    <div v-if="!msg.meta.refused" class="feedback-block">
                      <span>这条回答有帮助吗？</span>
                      <button class="feedback-btn" :class="{ active: msg.feedback === 1 }" title="有帮助" @click="submitFeedback(msg, 1)">
                        <svg viewBox="0 0 20 20" fill="none"><path d="M6.3 9.2 9.4 3c1.3 0 2 .8 1.8 2.1l-.5 2.9h3.8c1.2 0 2 1.1 1.7 2.2l-1.3 4.8c-.2.8-.9 1.3-1.8 1.3H6.3V9.2ZM6.3 9.2H3.5v7.1h2.8V9.2Z" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"/></svg>
                      </button>
                      <button class="feedback-btn" :class="{ active: msg.feedback === -1 }" title="需要改进" @click="submitFeedback(msg, -1)">
                        <svg viewBox="0 0 20 20" fill="none"><path d="m6.3 12.6 3.1 6.2c1.3 0 2-.8 1.8-2.1l-.5-2.9h3.8c1.2 0 2-1.1 1.7-2.2l-1.3-4.8c-.2-.8-.9-1.3-1.8-1.3H6.3v7.1ZM6.3 12.6H3.5V5.5h2.8v7.1Z" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"/></svg>
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </template>
        </div>
      </div>

      <div class="composer-wrap">
        <div class="composer" :class="{ focused: inputFocus }">
          <div class="composer-mark">
            <svg viewBox="0 0 24 24" fill="none"><path d="M12 3.5 18.5 6v5.2c0 4-2.7 7.2-6.5 9.2-3.8-2-6.5-5.2-6.5-9.2V6L12 3.5Z" stroke="currentColor" stroke-width="1.55"/><path d="M9.1 11.6c2-2 4.1-2.7 6.4-2.2-.7 2-1.8 3.3-3.4 4-1.1.5-2.2.4-3-1.8Z" fill="currentColor" fill-opacity=".25"/></svg>
          </div>
          <el-input
            v-model="question"
            class="composer-input"
            type="textarea"
            resize="none"
            :autosize="{ minRows: 1, maxRows: 4 }"
            maxlength="500"
            placeholder="描述你的实验室安全场景，例如：浓硫酸溅到皮肤上应该怎么处理？"
            @focus="inputFocus = true"
            @blur="inputFocus = false"
            @keydown="handleKeydown"
          />
          <button class="send-button" :disabled="loading || !question.trim()" title="发送问题" @click="send()">
            <el-icon v-if="!loading"><ArrowUp /></el-icon>
            <span v-else class="send-spinner"></span>
          </button>
        </div>
        <div class="composer-foot">
          <span><kbd>Enter</kbd> 发送 · <kbd>Shift</kbd> + <kbd>Enter</kbd> 换行</span>
          <span><span class="mini-lock"></span>本地知识库问答，回答保留引用编号</span>
        </div>
      </div>
    </section>

    <aside class="insight-column">
      <section class="side-card history-card panel">
        <div class="side-head">
          <div>
            <div class="side-kicker">HISTORY</div>
            <h3>会话记录</h3>
          </div>
          <button class="icon-button" title="刷新记录" @click="refreshConversations"><el-icon><Refresh /></el-icon></button>
        </div>
        <div v-if="conversations.length" class="history-list">
          <button
            v-for="item in conversations.slice(0, 8)"
            :key="item.id"
            class="history-item"
            :class="{ active: item.id === activeConversationId }"
            @click="loadConversation(item.id)"
          >
            <span class="history-icon"><el-icon><Document /></el-icon></span>
            <span class="history-copy">
              <strong>{{ item.title }}</strong>
              <small>{{ formatTime(item.updated_at) }} · {{ item.message_count || 0 }} 条消息</small>
            </span>
            <span class="history-delete" title="删除会话" @click.stop="deleteConversation(item)">
              <el-icon><Delete /></el-icon>
            </span>
          </button>
        </div>
        <div v-else class="empty-history">
          <div class="empty-rings"><span></span><span></span><span></span></div>
          <strong>还没有会话记录</strong>
          <p>提出第一个安全问题，这里会保存你的探索轨迹。</p>
        </div>
        <div v-if="historyLoading" class="history-loading">正在载入会话…</div>
      </section>

      <section class="side-card pipeline-card panel">
        <div class="side-head">
          <div>
            <div class="side-kicker">PIPELINE</div>
            <h3>一次回答如何诞生</h3>
          </div>
          <span class="live-label"><i></i>实时</span>
        </div>
        <ol class="pipeline-list">
          <li v-for="(step, index) in pipelineSteps" :key="step.key" class="pipeline-step" :class="{ done: step.done }">
            <span class="step-num">{{ step.index }}</span>
            <span class="step-line" v-if="index < pipelineSteps.length - 1"></span>
            <div class="step-copy">
              <div class="step-title"><strong>{{ step.title }}</strong><span v-if="step.done" class="step-check"><el-icon><CircleCheck /></el-icon></span></div>
              <small>{{ step.caption }}</small>
              <div class="step-value">{{ step.value }}</div>
            </div>
          </li>
        </ol>
        <div class="pipeline-foot">
          <el-icon><MagicStick /></el-icon>
          <span>{{ systemInfo?.generation_mode_label || '知识图谱 + 混合检索 + 受约束抽取式生成' }}</span>
        </div>
      </section>
    </aside>
  </div>
</template>

<style scoped>
.chat-page {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 306px;
  gap: 18px;
  height: calc(100vh - 100px);
  min-height: 600px;
}

.chat-shell {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.93);
}

.chat-header {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 15px 21px;
  border-bottom: 1px solid #e9f0ec;
  background: rgba(255, 255, 255, 0.84);
}

.assistant-identity { display: flex; align-items: center; gap: 10px; min-width: 0; }
.bot-mark { width: 39px; height: 39px; flex: 0 0 39px; display: flex; align-items: center; justify-content: center; border: 1px solid #dcebe4; border-radius: 12px; background: linear-gradient(145deg, #f3fbf7, #e0f3ec); box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8); }
.bot-mark svg { width: 31px; height: 31px; }
.identity-name { display: flex; align-items: center; gap: 6px; color: #173732; font-size: 13px; font-weight: 800; letter-spacing: -0.01em; }
.online-dot { width: 5px; height: 5px; border-radius: 50%; background: #10b981; box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.12); }
.identity-caption { margin-top: 4px; color: #82938f; font-size: 10px; letter-spacing: 0.005em; }
.chat-header-actions { display: flex; align-items: center; gap: 9px; }
.header-chip { display: inline-flex; align-items: center; gap: 6px; color: #537c71; font-size: 10px; font-weight: 600; white-space: nowrap; }
.live-pip { width: 5px; height: 5px; border-radius: 50%; background: #10b981; }

.chat-scroll { flex: 1; min-height: 0; overflow-y: auto; position: relative; scroll-behavior: smooth; }
.chat-scroll.is-empty { overflow: hidden; }
.welcome { position: relative; min-height: 100%; display: flex; align-items: center; padding: 25px 38px 22px; overflow: hidden; background: linear-gradient(132deg, #fcfefc 0%, #f3faf6 46%, #eef8f4 100%); }
.welcome::before { content: ''; position: absolute; width: 500px; height: 500px; right: -190px; top: -185px; border: 1px solid rgba(160, 210, 193, 0.25); border-radius: 50%; box-shadow: 0 0 0 34px rgba(203, 235, 222, 0.13), 0 0 0 80px rgba(216, 241, 231, 0.16); pointer-events: none; }
.welcome-glow { position: absolute; border-radius: 50%; pointer-events: none; filter: blur(1px); }
.glow-one { width: 280px; height: 280px; right: -80px; top: 15px; background: radial-gradient(circle, rgba(109, 222, 184, 0.22), transparent 68%); }
.glow-two { width: 220px; height: 220px; left: -100px; bottom: -110px; background: radial-gradient(circle, rgba(245, 208, 131, 0.17), transparent 68%); }
.welcome-inner { position: relative; z-index: 1; width: 100%; max-width: 700px; }
.welcome-kicker { display: flex; align-items: center; gap: 8px; color: #0f766e; font-size: 9px; font-weight: 800; letter-spacing: 0.2em; }
.welcome-kicker span { width: 19px; height: 2px; background: #10b981; border-radius: 2px; }
.welcome h1 { margin: 12px 0 13px; color: #103b34; font-family: "STZhongsong", "Microsoft YaHei", serif; font-size: clamp(36px, 3.7vw, 51px); line-height: 1.22; letter-spacing: -0.035em; font-weight: 700; }
.welcome h1 em { color: #0f8a79; font-style: normal; position: relative; }
.welcome h1 em::after { content: ''; position: absolute; left: 2px; right: -2px; bottom: 3px; height: 8px; z-index: -1; background: rgba(167, 243, 208, 0.58); border-radius: 4px; transform: rotate(-1.5deg); }
.welcome-desc { max-width: 560px; margin: 0; color: #536b67; font-size: 13px; line-height: 1.95; }
.welcome-desc strong { color: #1f5e53; font-weight: 750; }
.welcome-stats { display: flex; align-items: center; gap: 17px; margin-top: 20px; }
.welcome-stats div { display: flex; align-items: baseline; gap: 6px; }
.welcome-stats strong { color: #144e44; font-family: Georgia, "Microsoft YaHei", serif; font-size: 20px; font-weight: 700; letter-spacing: -0.03em; }
.welcome-stats span { color: #788d88; font-size: 10px; }
.welcome-stats i { width: 1px; height: 15px; background: #d6e4dd; }
.quick-heading { display: flex; align-items: baseline; gap: 9px; margin-top: 24px; margin-bottom: 9px; }
.quick-heading span { color: #173b35; font-size: 12px; font-weight: 800; }
.quick-heading small { color: #8a9b96; font-size: 9px; }
.quick-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.quick-card { display: flex; align-items: center; gap: 10px; min-height: 59px; padding: 10px 11px; color: #244c45; text-align: left; background: rgba(255, 255, 255, 0.8); border: 1px solid #dcebe4; border-radius: 13px; box-shadow: 0 2px 8px rgba(16, 70, 55, 0.025); transition: all 0.2s ease; }
.quick-card:hover { transform: translateY(-2px); border-color: #a9dcd0; background: #fff; box-shadow: 0 9px 22px rgba(15, 100, 86, 0.09); }
.quick-num { align-self: flex-start; padding-top: 1px; color: #9cb8ae; font-family: Georgia, serif; font-size: 10px; font-weight: 700; font-style: italic; }
.quick-copy { display: flex; flex-direction: column; gap: 4px; min-width: 0; flex: 1; }
.quick-copy strong { font-size: 11px; line-height: 1.45; font-weight: 650; }
.quick-copy small { color: #8a9e98; font-size: 9px; letter-spacing: 0.02em; }
.quick-arrow { flex: none; color: #9ebbb1; font-size: 13px; transition: all 0.18s ease; }
.quick-card:hover .quick-arrow { color: #0f766e; transform: translateX(2px); }
.welcome-domains { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; margin-top: 19px; color: #8a9e98; font-size: 9px; }
.welcome-domains i { width: 2px; height: 2px; background: #b5c8c1; border-radius: 50%; }

.message-list { width: 100%; max-width: 840px; margin: 0 auto; padding: 21px 23px 10px; }
.msg-row { display: flex; gap: 10px; margin-bottom: 22px; animation: riseIn 0.3s ease both; }
@keyframes riseIn { from { opacity: 0; transform: translateY(7px); } to { opacity: 1; transform: translateY(0); } }
.user-row { justify-content: flex-end; align-items: flex-start; }
.user-bubble-wrap { display: flex; flex-direction: column; align-items: flex-end; max-width: 82%; }
.bubble-caption { margin-bottom: 5px; color: #8fa09b; font-size: 9px; letter-spacing: 0.03em; }
.user-bubble { padding: 11px 15px; color: #f5fffb; background: linear-gradient(135deg, #124c44, #0b3832); border-radius: 15px 4px 15px 15px; box-shadow: 0 7px 16px rgba(15, 70, 61, 0.13); font-size: 13px; line-height: 1.7; }
.user-avatar { width: 28px; height: 28px; flex: 0 0 28px; display: flex; align-items: center; justify-content: center; margin-top: 18px; border-radius: 9px; color: #d9f99d; background: #194f46; font-family: Georgia, serif; font-size: 7px; font-weight: 700; letter-spacing: 0.06em; }
.assistant-row { align-items: flex-start; }
.ai-avatar { width: 31px; height: 31px; flex: 0 0 31px; display: flex; align-items: center; justify-content: center; margin-top: 1px; background: #e2f4ed; border: 1px solid #d3eae1; border-radius: 10px; }
.ai-avatar svg { width: 24px; height: 24px; }
.assistant-column { flex: 1; min-width: 0; }
.thinking-card { display: flex; align-items: center; gap: 12px; padding: 15px 16px; border: 1px solid #d9eee6; border-radius: 4px 16px 16px 16px; background: #f9fdfb; }
.thinking-card strong { display: block; color: #2a5e54; font-size: 12px; }
.thinking-card small { display: block; margin-top: 4px; color: #8ca29c; font-size: 9px; line-height: 1.5; }
.thinking-dots { display: flex; gap: 4px; flex: none; }
.thinking-dots span { width: 6px; height: 6px; border-radius: 50%; background: #38a895; animation: dotPulse 1.3s ease-in-out infinite; }
.thinking-dots span:nth-child(2) { animation-delay: 0.16s; }
.thinking-dots span:nth-child(3) { animation-delay: 0.32s; }
.answer-card { padding: 15px 17px 12px; border: 1px solid #dfece6; border-radius: 4px 17px 17px 17px; background: #fff; box-shadow: 0 4px 16px rgba(19, 63, 54, 0.035); }
.answer-card.reasoned { border-color: #d4e8e0; background: linear-gradient(180deg, #fff 0%, #fbfefd 100%); }
.answer-card.caution { border-color: #f1dfb7; background: #fffefa; }
.answer-card.refused { border-color: #f4dce2; background: #fffcfd; }
.error-card { background: #fff9fa; border-color: #f1dce2; }
.answer-topline { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; }
.answer-tags { display: flex; flex-wrap: wrap; gap: 5px; }
.answer-speed { display: inline-flex; align-items: center; gap: 4px; color: #93a49f; font-size: 9px; white-space: nowrap; font-variant-numeric: tabular-nums; }
.answer-speed span { width: 4px; height: 4px; border-radius: 50%; background: #6bc5b3; }
.answer-text { color: #243d39; font-size: 13px; line-height: 1.92; word-break: break-word; }
.answer-text :deep(br) { content: ''; display: block; margin: 3px 0; }
.answer-text :deep(.citation-ref) { display: inline-block; margin: 0 1px; padding: 0 4px; color: #0f766e; background: #e8f8f3; border-radius: 5px; font-family: Georgia, serif; font-size: 10px; font-weight: 700; line-height: 1.5; vertical-align: 1px; }
.section-label { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; color: #32574f; font-size: 11px; font-weight: 800; }
.section-label small { margin-left: 2px; color: #8b9e98; font-size: 9px; font-weight: 500; }
.section-icon { width: 20px; height: 20px; display: inline-flex; align-items: center; justify-content: center; border-radius: 6px; }
.section-icon svg { width: 15px; height: 15px; }
.graph-icon { color: #0f8a79; background: #e6f8f1; }
.source-icon { color: #a56614; background: #fff3dc; }
.reasoning-zone { margin-top: 13px; padding: 11px 12px 10px; border: 1px solid #dbece6; border-radius: 12px; background: linear-gradient(135deg, #f7fcfa, #fbfefd); }
.reasoning-result { margin-top: 9px; padding-top: 9px; border-top: 1px dashed #d9e9e3; }
.reasoning-result:first-of-type { border-top: none; margin-top: 8px; padding-top: 0; }
.rr-head { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; }
.rr-relation { display: inline-flex; align-items: center; padding: 2px 7px; color: #0f6b61; font-size: 9px; font-weight: 750; border-radius: 5px; background: #dff5ed; }
.rr-head strong { color: #244b43; font-size: 11px; font-weight: 750; }
.rr-verdict { display: flex; align-items: center; gap: 5px; margin-top: 7px; padding: 6px 9px; color: #6a5a2c; background: #fff8e7; border-radius: 7px; font-size: 11px; font-weight: 750; line-height: 1.5; }
.rr-verdict.danger { color: #a43a17; background: #fff1e8; }
.rr-verdict .el-icon { font-size: 13px; flex: none; }
.rr-chips { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 7px; }
.rr-chip { display: inline-flex; align-items: center; gap: 4px; padding: 4px 8px; color: #2d514a; font-size: 10px; line-height: 1.5; background: #fff; border: 1px solid #dbeae4; border-radius: 6px; }
.rr-chip small { padding: 0 3px; color: #7c958d; font-size: 8px; background: #f2f7f5; border-radius: 3px; }
.rr-chip.inherited { border-style: dashed; }
.rr-explain { margin: 7px 0 0; color: #6a817a; font-size: 10px; line-height: 1.8; }
.sources-zone { margin-top: 14px; }
.sources-grid { display: grid; gap: 6px; margin-top: 8px; }
.source-card { border: 1px solid #e2ece8; border-radius: 10px; background: #fcfefd; overflow: hidden; }
.source-card summary { display: flex; align-items: center; gap: 9px; padding: 8px 10px; list-style: none; cursor: pointer; user-select: none; }
.source-card summary::-webkit-details-marker { display: none; }
.source-index { width: 21px; height: 21px; flex: 0 0 21px; display: inline-flex; align-items: center; justify-content: center; color: #9a6415; background: #fff1d6; border-radius: 6px; font-family: Georgia, serif; font-size: 11px; font-weight: 700; }
.source-summary { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 2px; }
.source-summary strong { color: #32544d; font-size: 11px; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.source-summary small { color: #8a9e98; font-size: 9px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.source-chevron { color: #9bb0a9; font-size: 15px; transition: transform 0.18s ease; }
.source-card[open] .source-chevron { transform: rotate(180deg); }
.source-body { padding: 0 10px 9px 40px; }
.source-body p { margin: 0; color: #536b65; font-size: 10.5px; line-height: 1.78; }
.source-meta { margin-top: 6px; color: #9aaba6; font-size: 8.5px; letter-spacing: 0.015em; }
.entity-strip { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin-top: 12px; }
.entity-label { margin-right: 2px; color: #8b9c98; font-size: 9px; letter-spacing: 0.03em; }
.entity-pill { display: inline-flex; align-items: center; gap: 4px; padding: 3px 7px; color: #44635c; font-size: 9px; background: #f5faf8; border: 1px solid #e0ece8; border-radius: 6px; }
.entity-pill small { color: #96a7a2; font-size: 8px; }
.entity-dot { width: 5px; height: 5px; border-radius: 50%; background: #16a38f; }
.dot-hazard { background: #f97316; } .dot-ppe { background: #0ea5e9; } .dot-equipment { background: #8b5cf6; } .dot-waste { background: #84cc16; } .dot-category { background: #64748b; }
.answer-footer { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 7px; margin-top: 13px; padding-top: 9px; border-top: 1px solid #edf3f0; }
.answer-disclaimer { display: flex; align-items: flex-start; gap: 5px; color: #93a49f; font-size: 9px; line-height: 1.55; max-width: 80%; }
.answer-disclaimer .el-icon { flex: none; margin-top: 2px; font-size: 11px; }
.feedback-block { display: flex; align-items: center; gap: 4px; color: #9aaca6; font-size: 9px; }
.feedback-btn { width: 25px; height: 25px; display: inline-flex; align-items: center; justify-content: center; padding: 0; color: #98aaa5; background: transparent; border: 1px solid transparent; border-radius: 7px; transition: all 0.16s ease; }
.feedback-btn svg { width: 14px; height: 14px; }
.feedback-btn:hover { color: #0f766e; background: #eef9f5; }
.feedback-btn.active:first-of-type { color: #0f766e; background: #e2f7f0; border-color: #b9e8dc; }
.feedback-btn.active:last-of-type { color: #b05e12; background: #fff3e4; border-color: #f2d3ad; }

.composer-wrap { flex: none; padding: 10px 22px 12px; background: linear-gradient(to top, #fff 72%, rgba(255, 255, 255, 0)); }
.composer { display: flex; align-items: flex-end; gap: 8px; min-height: 49px; padding: 7px 8px 7px 13px; border: 1px solid #d6e4de; border-radius: 15px; background: #fbfefd; box-shadow: 0 4px 15px rgba(18, 78, 65, 0.04); transition: all 0.2s ease; }
.composer.focused { border-color: #80c7b8; background: #fff; box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.08), 0 4px 15px rgba(18, 78, 65, 0.05); }
.composer-mark { flex: none; width: 22px; height: 34px; display: flex; align-items: center; color: #69a99d; }
.composer-mark svg { width: 18px; height: 18px; }
.composer-input { flex: 1; min-width: 0; }
.composer-input :deep(.el-textarea__inner) { padding: 8px 0 7px !important; color: #203f39; background: transparent !important; box-shadow: none !important; border: none !important; font-size: 13px; line-height: 1.72; resize: none; }
.composer-input :deep(.el-textarea__inner::placeholder) { color: #9bada7; }
.composer-input :deep(.el-input__count) { display: none; }
.send-button { width: 37px; height: 37px; flex: 0 0 37px; display: inline-flex; align-items: center; justify-content: center; border: none; border-radius: 11px; color: #fff; background: linear-gradient(145deg, #159685, #0e6d64); box-shadow: 0 5px 12px rgba(15, 118, 110, 0.25); transition: all 0.18s ease; }
.send-button:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 8px 16px rgba(15, 118, 110, 0.3); }
.send-button:disabled { cursor: not-allowed; opacity: 0.38; box-shadow: none; }
.send-button .el-icon { font-size: 18px; stroke-width: 2px; }
.send-spinner { width: 15px; height: 15px; border: 2px solid rgba(255, 255, 255, 0.3); border-top-color: #fff; border-radius: 50%; animation: spinSlow 0.8s linear infinite; }
.composer-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 7px 5px 0; color: #9aaba6; font-size: 9px; }
.composer-foot kbd { padding: 1px 4px; color: #78928a; font-family: inherit; font-size: 8px; background: #f0f6f3; border: 1px solid #deebe5; border-radius: 4px; }
.mini-lock { display: inline-block; width: 6px; height: 6px; margin-right: 5px; border: 1px solid #95b6aa; border-radius: 2px; vertical-align: 1px; }

.insight-column { display: flex; flex-direction: column; gap: 13px; min-height: 0; min-width: 0; }
.side-card { padding: 15px 15px 13px; }
.side-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; margin-bottom: 10px; }
.side-kicker { margin-bottom: 4px; color: #8eaaa1; font-size: 8px; font-weight: 800; letter-spacing: 0.16em; }
.side-head h3 { margin: 0; color: #25443e; font-family: "STZhongsong", "Microsoft YaHei", serif; font-size: 16px; font-weight: 700; letter-spacing: -0.01em; }
.side-head .icon-button { width: 27px; height: 27px; border-radius: 8px; font-size: 12px; }
.history-card { flex: 1; min-height: 150px; display: flex; flex-direction: column; overflow: hidden; background: rgba(255, 255, 255, 0.83); }
.history-list { flex: 1; min-height: 0; overflow-y: auto; margin: 0 -5px; padding: 0 5px; }
.history-item { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 50px; padding: 7px 6px; margin-bottom: 3px; text-align: left; color: #45615b; background: transparent; border: 1px solid transparent; border-radius: 10px; transition: all 0.17s ease; }
.history-item:hover { background: #f5fbf8; }
.history-item.active { background: linear-gradient(135deg, #edf9f4, #f8fdfa); border-color: #d7ece4; }
.history-icon { width: 27px; height: 27px; flex: 0 0 27px; display: inline-flex; align-items: center; justify-content: center; color: #75a69a; background: #edf7f2; border-radius: 8px; font-size: 12px; }
.history-item.active .history-icon { color: #0f766e; background: #dff4ec; }
.history-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.history-copy strong { color: #36554f; font-size: 10.5px; font-weight: 650; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.history-copy small { color: #95a7a1; font-size: 8.5px; }
.history-delete { width: 23px; height: 23px; display: inline-flex; align-items: center; justify-content: center; color: #aebfba; border-radius: 6px; opacity: 0; transition: all 0.17s ease; }
.history-item:hover .history-delete { opacity: 1; }
.history-delete:hover { color: #c24155; background: #fff0f3; }
.empty-history { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; padding: 10px 12px 16px; }
.empty-rings { position: relative; width: 70px; height: 48px; margin-bottom: 8px; }
.empty-rings span { position: absolute; top: 6px; width: 34px; height: 34px; border: 1px solid #c5e4da; border-radius: 50%; background: rgba(232, 248, 242, 0.65); }
.empty-rings span:nth-child(1) { left: 1px; }.empty-rings span:nth-child(2) { left: 18px; top: 13px; border-color: #f0d9aa; background: #fff7e7; }.empty-rings span:nth-child(3) { left: 36px; border-color: #c5e4da; }
.empty-history strong { color: #54716a; font-size: 11px; }.empty-history p { max-width: 190px; margin: 6px 0 0; color: #96aaa4; font-size: 9.5px; line-height: 1.7; }
.history-loading { padding-top: 5px; color: #819992; font-size: 9px; }
.pipeline-card { flex: none; background: linear-gradient(160deg, #f9fdfb 0%, #ffffff 70%); }
.live-label { display: inline-flex; align-items: center; gap: 4px; margin-top: 3px; color: #2d927d; font-size: 9px; font-weight: 700; }
.live-label i { width: 5px; height: 5px; border-radius: 50%; background: #10b981; box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.11); }
.pipeline-list { margin: 12px 0 0; padding: 0; list-style: none; }
.pipeline-step { position: relative; display: flex; align-items: flex-start; gap: 10px; min-height: 49px; padding-bottom: 10px; }
.pipeline-step:last-child { min-height: auto; padding-bottom: 0; }
.step-num { position: relative; z-index: 1; width: 24px; height: 24px; flex: 0 0 24px; display: flex; align-items: center; justify-content: center; color: #91a8a0; background: #f2f7f4; border: 1px solid #dfeae5; border-radius: 50%; font-family: Georgia, serif; font-size: 8px; font-weight: 700; }
.step-line { position: absolute; left: 11.5px; top: 24px; bottom: 0; width: 1px; background: repeating-linear-gradient(to bottom, #d6e5df 0, #d6e5df 2px, transparent 2px, transparent 5px); }
.pipeline-step.done .step-num { color: #0f6e63; background: #dff6ee; border-color: #bce8da; }
.pipeline-step.done .step-line { background: #c5e6dc; }
.step-copy { min-width: 0; flex: 1; padding-top: 1px; }
.step-title { display: flex; align-items: center; justify-content: space-between; gap: 4px; }
.step-title strong { color: #385a52; font-size: 10.5px; font-weight: 750; }
.step-check { display: inline-flex; color: #3fb79e; font-size: 12px; }
.step-copy > small { display: block; margin-top: 2px; color: #94a7a1; font-size: 8.5px; line-height: 1.4; }
.step-value { margin-top: 3px; color: #65837b; font-size: 9px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pipeline-step.done .step-value { color: #168373; }
.pipeline-foot { display: flex; align-items: flex-start; gap: 6px; margin-top: 10px; padding: 8px 9px; color: #5c8077; font-size: 9px; line-height: 1.55; background: #edf8f4; border: 1px solid #d9ede5; border-radius: 8px; }
.pipeline-foot .el-icon { color: #1b9a84; font-size: 12px; margin-top: 1px; flex: none; }

@media (max-width: 1240px) {
  .chat-page { grid-template-columns: minmax(0, 1fr) 276px; gap: 14px; }
  .welcome { padding-left: 28px; padding-right: 28px; }
  .welcome h1 { font-size: 39px; }
}
@media (max-width: 1050px) {
  .chat-page { display: block; height: calc(100vh - 100px); }
  .chat-shell { height: 100%; }
  .insight-column { display: none; }
}
@media (max-width: 760px) {
  .chat-page { height: calc(100vh - 80px); min-height: 560px; }
  .chat-header { padding: 11px 13px; }
  .header-chip { display: none; }
  .identity-caption { font-size: 9px; }
  .welcome { align-items: flex-start; padding: 25px 17px 18px; overflow-y: auto; }
  .welcome h1 { font-size: 34px; }
  .welcome-desc { font-size: 12px; }
  .quick-grid { grid-template-columns: 1fr; }
  .welcome-domains { display: none; }
  .welcome-stats { gap: 10px; margin-top: 15px; }
  .welcome-stats strong { font-size: 17px; }
  .message-list { padding: 15px 11px 8px; }
  .assistant-column { min-width: 0; }
  .answer-card { padding: 12px 12px 10px; }
  .answer-footer { align-items: flex-start; flex-direction: column; }
  .answer-disclaimer { max-width: 100%; }
  .composer-wrap { padding: 8px 10px 9px; }
  .composer-foot span:last-child { display: none; }
}
</style>
