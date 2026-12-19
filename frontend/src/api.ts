export interface IntentInfo {
  label: string
  name: string
  confidence: number
  top: { label: string; name: string; confidence: number }[]
  model?: string
  dataset_size?: number
}

export interface EntityInfo {
  id: string
  name: string
  type: string
  type_name: string
}

export interface ReasoningItem {
  id: string
  name: string
  type: string
  type_name: string
  derived: boolean
  evidence: string[]
  via?: string[] | string
}

export interface ReasoningResult {
  kind: string
  title: string
  relation: string
  relation_label: string
  subject: { id: string; name: string; type: string }
  items: ReasoningItem[]
  verdict: string | null
  explanation: string | null
  evidence: string[]
  derived: boolean
}

export interface SourceItem {
  index: number
  chunk_id: string
  doc_id: string
  title: string
  category: string
  heading: string
  text: string
  source: string
  scores: { bm25?: number; vector?: number; hybrid?: number }
}

export interface AskResponse {
  message_id: number
  conversation_id: string
  question: string
  answer: string
  created_at: string
  latency_ms: number
  disclaimer: string
  intent: IntentInfo
  entities: EntityInfo[]
  reasoning: ReasoningResult[]
  sources: SourceItem[]
  retrieval_scores: { bm25: number; vector: number; hybrid: number }
  mode: string
  insufficient: boolean
  refused: boolean
  fallback_reason: string | null
}

export interface AssistantMeta {
  intent: IntentInfo
  entities: EntityInfo[]
  reasoning: ReasoningResult[]
  sources: SourceItem[]
  retrieval_scores: { bm25: number; vector: number; hybrid: number }
  mode: string
  insufficient: boolean
  refused: boolean
  latency_ms: number
  fallback_reason?: string | null
  disclaimer?: string
}

export interface ChatMessage {
  id: number | string
  role: 'user' | 'assistant'
  content: string
  created_at: string
  feedback?: number | null
  meta?: AssistantMeta | null
  pending?: boolean
}

export interface Conversation {
  id: string
  title: string
  created_at: string
  updated_at: string
  message_count?: number
  last_question?: string | null
}

export interface QuickQuestion {
  text: string
  tag: string
}

export interface SystemInfo {
  name: string
  version: string
  generation_mode: string
  generation_mode_label: string
  llm_configured: boolean
  llm_model: string | null
  intent_model: string
  intent_dataset_size: number
  embedding_or_vector_method: string
  retrieval: string
  disclaimer: string
}

export interface OverviewResponse {
  knowledge: {
    documents: number
    chunks: number
    characters: number
    nodes: number
    base_edges: number
    derived_edges: number
    closure_edges: number
    categories: { name: string; count: number }[]
  }
  graph: {
    nodes: number
    base_edges: number
    derived_edges: number
    closure_edges: number
    nodes_by_type: Record<string, number>
    base_edges_by_relation: Record<string, number>
    closure_edges_by_relation: Record<string, number>
  }
  usage: {
    total_questions: number
    today_questions: number
    feedback_up: number
    feedback_down: number
    positive_rate: number
    refused: number
    insufficient: number
    avg_latency_ms: number
    answered: number
    coverage_rate: number
  }
  intent_distribution: { intent: string; count: number }[]
  trend: { date: string; questions: number; positive: number }[]
  top_questions: { content: string; count: number }[]
  system: SystemInfo
}

export interface DocumentSummary {
  id: string
  title: string
  category: string
  source: string
  section_count: number
  char_count: number
  preview: string
  custom: boolean
}

export interface DocumentDetail extends Omit<DocumentSummary, 'preview' | 'section_count' | 'char_count'> {
  sections: { heading: string; text: string }[]
  created_at?: string
}

export interface GraphNode {
  id: string
  name: string
  type: string
  type_name: string
  degree: number
  aliases?: string[]
}

export interface GraphEdge {
  id: string
  source: string
  target: string
  relation: string
  evidence: string[]
  derived: boolean
  via?: string[]
}

export interface GraphPayload {
  nodes: GraphNode[]
  edges: GraphEdge[]
  type_labels: Record<string, string>
  relation_labels: Record<string, string>
  include_derived: boolean
}

export interface GraphNodeDetails {
  id: string
  name: string
  type: string
  type_name: string
  aliases: string[]
  outgoing: {
    node_id: string
    node_name: string
    relation: string
    relation_label: string
    derived: boolean
    evidence: string[]
  }[]
  incoming: {
    node_id: string
    node_name: string
    relation: string
    relation_label: string
    derived: boolean
    evidence: string[]
  }[]
  outgoing_total: number
  incoming_total: number
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, options)
  } catch {
    throw new Error('无法连接后端服务，请确认 FastAPI 已在 8000 端口启动。')
  }
  if (!response.ok) {
    let message = `请求失败（${response.status}）`
    try {
      const data = await response.json()
      if (typeof data.detail === 'string') message = data.detail
      else if (Array.isArray(data.detail)) message = data.detail.map((item: any) => item.msg).join('；')
    } catch {
      // Keep the HTTP status message.
    }
    throw new Error(message)
  }
  return response.json() as Promise<T>
}

const jsonOptions = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  quickQuestions: () => request<{ items: QuickQuestion[] }>('/api/quick-questions'),
  system: () => request<SystemInfo>('/api/system'),
  overview: () => request<OverviewResponse>('/api/overview'),
  ask: (question: string, conversationId?: string | null, topK = 5) =>
    request<AskResponse>('/api/ask', jsonOptions('POST', { question, conversation_id: conversationId, top_k: topK })),
  conversations: () => request<{ items: Conversation[] }>('/api/conversations'),
  conversation: (id: string) => request<{ conversation: Conversation; messages: ChatMessage[] }>(`/api/conversations/${id}`),
  deleteConversation: (id: string) => request<{ deleted: boolean }>(`/api/conversations/${id}`, { method: 'DELETE' }),
  feedback: (messageId: number, rating: -1 | 0 | 1) =>
    request<{ message_id: number; feedback: number }>(`/api/messages/${messageId}/feedback`, jsonOptions('POST', { rating })),
  documents: () => request<{ items: DocumentSummary[]; total: number; categories: { name: string; count: number }[] }>('/api/documents'),
  document: (id: string) => request<DocumentDetail>(`/api/documents/${id}`),
  addDocument: (payload: { title: string; category: string; content: string; source?: string }) =>
    request<{ document: DocumentDetail; message: string }>('/api/documents', jsonOptions('POST', payload)),
  uploadDocument: (formData: FormData) =>
    request<{ document: DocumentDetail; message: string }>('/api/documents/upload', { method: 'POST', body: formData }),
  deleteDocument: (id: string) => request<{ deleted: boolean }>(`/api/documents/${id}`, { method: 'DELETE' }),
  graph: (includeDerived = false) => request<GraphPayload>(`/api/graph?include_derived=${includeDerived}`),
  graphNode: (id: string) => request<GraphNodeDetails>(`/api/graph/nodes/${id}`),
}
