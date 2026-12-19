export const TYPE_LABELS: Record<string, string> = {
  hazard: '危害特性',
  ppe: '个体防护',
  storage: '储存与相容性',
  emergency: '应急处置',
  waste: '废物处置',
  equipment: '设备与操作',
  regulation: '通用规则',
  out_of_scope: '超出范围',
}

export function typeLabel(key: string): string {
  return TYPE_LABELS[key] || key
}

export function formatTime(iso?: string | null): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

export function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}

export function richAnswer(text: string): string {
  // Escape model/user-derived text before adding the few display-only spans.
  return escapeHtml(text)
    .replace(/\[(\d+)\]/g, '<span class="citation-ref">[$1]</span>')
    .replace(/\n/g, '<br>')
}

export function modeLabel(mode?: string): string {
  switch (mode) {
    case 'kg_hybrid_extractive':
      return '知识图谱 + 混合 RAG'
    case 'hybrid_extractive':
      return '混合 RAG · 抽取式'
    case 'kg_hybrid_llm':
      return '知识图谱 + RAG + LLM'
    case 'kg_hybrid_extractive_fallback':
      return 'LLM 回退 · 受控抽取式'
    case 'guardrail_refusal':
      return '安全护栏拒答'
    case 'insufficient_evidence':
      return '证据不足 · 保守拒答'
    default:
      return mode || '未知模式'
  }
}

export function truncate(text: string, length: number): string {
  return text.length > length ? text.slice(0, length) + '…' : text
}

export const RELATION_COLORS: Record<string, string> = {
  is_a: '#94a3b8',
  has_hazard: '#f97316',
  requires_ppe: '#0ea5e9',
  uses_equipment: '#8b5cf6',
  incompatible_with: '#ef4444',
  first_aid: '#ec4899',
  spill_action: '#f59e0b',
  fire_action: '#dc2626',
  dispose_as: '#84cc16',
  has_guideline: '#14b8a6',
}
