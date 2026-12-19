<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { Aim, Connection, Refresh, Search, Share, Star } from '@element-plus/icons-vue'
import { api, type GraphEdge, type GraphNode, type GraphNodeDetails, type GraphPayload, type OverviewResponse } from '../api'

const TYPE_ORDER = ['category', 'chemical', 'hazard', 'ppe', 'equipment', 'waste', 'emergency', 'guideline']
const TYPE_COLORS: Record<string, string> = {
  category: '#0f766e',
  chemical: '#e58b37',
  hazard: '#ef4444',
  ppe: '#0ea5e9',
  equipment: '#8b5cf6',
  waste: '#65a30d',
  emergency: '#ec4899',
  guideline: '#64748b',
}
const TYPE_GLYPHS: Record<string, string> = {
  category: '◆', chemical: '●', hazard: '▲', ppe: '⬟', equipment: '■', waste: '⬢', emergency: '✚', guideline: '◇',
}

const graph = ref<GraphPayload | null>(null)
const overview = ref<OverviewResponse | null>(null)
const includeDerived = ref(false)
const selectedTypes = ref<string[]>([])
const selectedNodeId = ref('M01')
const detail = ref<GraphNodeDetails | null>(null)
const chartEl = ref<HTMLElement | null>(null)
const chartWrap = ref<HTMLElement | null>(null)
const loading = ref(true)
const detailLoading = ref(false)
const searchText = ref('')
const searchFocused = ref(false)
let chart: echarts.ECharts | null = null
let resizeObserver: ResizeObserver | null = null
let detailRequestId = 0

const typeCounts = computed(() => {
  const counts: Record<string, number> = {}
  graph.value?.nodes.forEach((n) => (counts[n.type] = (counts[n.type] || 0) + 1))
  return counts
})

const typeList = computed(() =>
  TYPE_ORDER.filter((key) => typeCounts.value[key]).map((key) => ({
    key,
    label: graph.value?.type_labels[key] || key,
    count: typeCounts.value[key],
    color: TYPE_COLORS[key],
  })),
)

const filteredNodes = computed(() => {
  if (!graph.value) return []
  const allowed = new Set(selectedTypes.value.length ? selectedTypes.value : TYPE_ORDER)
  return graph.value.nodes.filter((node) => allowed.has(node.type))
})

const filteredEdges = computed(() => {
  if (!graph.value) return []
  const ids = new Set(filteredNodes.value.map((n) => n.id))
  return graph.value.edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target))
})

const focusNeighborhood = computed(() => {
  const focus = selectedNodeId.value
  if (!focus) return null
  const set = new Set<string>([focus])
  for (const edge of filteredEdges.value) {
    if (edge.source === focus) set.add(edge.target)
    if (edge.target === focus) set.add(edge.source)
  }
  return set
})

const suggestions = computed(() => {
  const q = searchText.value.trim().toLowerCase()
  if (!q) return []
  return (graph.value?.nodes || [])
    .filter((node) => node.name.toLowerCase().includes(q) || node.id.toLowerCase().includes(q))
    .slice(0, 7)
})

const selectedNode = computed(() => graph.value?.nodes.find((node) => node.id === selectedNodeId.value) || null)

function deterministicNoise(seed: number): number {
  const x = Math.sin(seed * 12.9898 + 78.233) * 43758.5453
  return x - Math.floor(x)
}

/**
 * Deterministic force-directed layout (Fruchterman–Reingold style), computed locally so that the
 * graph is stable across reloads and screenshots. Coordinates are in canvas pixels.
 */
function computeLayout(nodes: GraphNode[], edges: GraphEdge[], width: number, height: number): Map<string, { x: number; y: number }> {
  const n = nodes.length
  const cx = width / 2
  const cy = height / 2
  const minDim = Math.min(width, height)
  const typeCountsLocal: Record<string, number> = {}
  nodes.forEach((node) => (typeCountsLocal[node.type] = (typeCountsLocal[node.type] || 0) + 1))
  const typeSeen: Record<string, number> = {}
  const sectorAngle: Record<string, number> = {
    hazard: -Math.PI / 2,
    ppe: -Math.PI / 5,
    equipment: Math.PI / 12,
    waste: Math.PI * 0.34,
    emergency: Math.PI * 0.66,
    guideline: Math.PI * 0.92,
  }
  const positions = nodes.map((node, index) => {
    const count = typeCountsLocal[node.type]
    const j = typeSeen[node.type] || 0
    typeSeen[node.type] = j + 1
    let angle = (j / Math.max(1, count)) * Math.PI * 2
    let radius = 0.08 * minDim
    if (node.type === 'chemical') {
      angle = (j / Math.max(1, count)) * Math.PI * 2 + 0.22
      radius = (0.22 + 0.07 * deterministicNoise(index + 9)) * minDim
    } else if (node.type !== 'category') {
      const base = sectorAngle[node.type] ?? (TYPE_ORDER.indexOf(node.type) / TYPE_ORDER.length) * Math.PI * 2
      const spread = count > 1 ? 0.24 : 0
      angle = base + (j - (count - 1) / 2) * spread
      radius = (0.37 + 0.07 * deterministicNoise(index + 21)) * minDim
    } else {
      radius = count > 1 ? (0.075 + 0.018 * (j % 2)) * minDim : 0
      angle = (j / Math.max(1, count)) * Math.PI * 2 + 0.1
    }
    return { x: cx + Math.cos(angle) * radius, y: cy + Math.sin(angle) * radius, vx: 0, vy: 0 }
  })
  const idIndex = new Map<string, number>()
  nodes.forEach((node, i) => idIndex.set(node.id, i))
  const links = edges
    .map((edge) => [idIndex.get(edge.source), idIndex.get(edge.target)] as [number | undefined, number | undefined])
    .filter((pair): pair is [number, number] => pair[0] !== undefined && pair[1] !== undefined && pair[0] !== pair[1])
  const k = Math.sqrt((width * height) / Math.max(1, n)) * 0.64
  const iterations = 220
  const margin = 44
  for (let iteration = 0; iteration < iterations; iteration++) {
    const dispX = new Array(n).fill(0)
    const dispY = new Array(n).fill(0)
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        let dx = positions[i].x - positions[j].x
        let dy = positions[i].y - positions[j].y
        let dist = Math.sqrt(dx * dx + dy * dy)
        if (dist < 0.5) {
          dx = (deterministicNoise(i * 41 + j) - 0.5) * 2
          dy = (deterministicNoise(j * 47 + i) - 0.5) * 2
          dist = Math.sqrt(dx * dx + dy * dy) || 1
        }
        const force = (k * k) / dist
        const fx = (dx / dist) * force
        const fy = (dy / dist) * force
        dispX[i] += fx
        dispY[i] += fy
        dispX[j] -= fx
        dispY[j] -= fy
      }
    }
    for (const [a, b] of links) {
      const dx = positions[b].x - positions[a].x
      const dy = positions[b].y - positions[a].y
      const dist = Math.sqrt(dx * dx + dy * dy) || 1
      const force = (dist * dist) / k * 0.68
      const fx = (dx / dist) * force
      const fy = (dy / dist) * force
      dispX[a] += fx
      dispY[a] += fy
      dispX[b] -= fx
      dispY[b] -= fy
    }
    const temperature = width * 0.075 * (1 - iteration / iterations) + 0.3
    for (let i = 0; i < n; i++) {
      // Mild gravity prevents disconnected components from drifting to the borders.
      dispX[i] += (cx - positions[i].x) * 0.042
      dispY[i] += (cy - positions[i].y) * 0.042
      const d = Math.sqrt(dispX[i] * dispX[i] + dispY[i] * dispY[i]) || 1
      const limited = Math.min(d, temperature)
      positions[i].x = Math.max(margin, Math.min(width - margin, positions[i].x + (dispX[i] / d) * limited))
      positions[i].y = Math.max(margin + 8, Math.min(height - margin, positions[i].y + (dispY[i] / d) * limited))
    }
  }
  const result = new Map<string, { x: number; y: number }>()
  nodes.forEach((node, i) => result.set(node.id, { x: positions[i].x, y: positions[i].y }))
  return result
}

function labelVisible(node: GraphNode): boolean {
  if (!focusNeighborhood.value) {
    return node.type === 'category' || node.type === 'chemical' || node.type === 'hazard'
  }
  if (!focusNeighborhood.value.has(node.id)) return false
  return node.type !== 'emergency' && node.type !== 'guideline' || node.id === selectedNodeId.value
}

function renderGraph() {
  if (!chartEl.value || !chart || !graph.value) return
  const width = chartEl.value.clientWidth
  const height = chartEl.value.clientHeight
  if (width < 50 || height < 50) return
  const nodes = filteredNodes.value
  const edges = filteredEdges.value
  const positions = computeLayout(nodes, edges, width, height)
  const focus = focusNeighborhood.value
  const relationLabels = graph.value.relation_labels
  const nodeMap = new Map(nodes.map((node) => [node.id, node]))
  const chartNodes = nodes.map((node) => {
    const isFocus = !focus || focus.has(node.id)
    const isSelected = node.id === selectedNodeId.value
    const color = TYPE_COLORS[node.type] || '#64748b'
    let size = 11
    if (node.type === 'category') size = 60 + Math.min(6, node.degree * 0.2)
    else if (node.type === 'chemical') size = 22 + Math.min(7, node.degree * 0.28)
    else if (node.type === 'hazard') size = 17 + Math.min(3, node.degree * 0.2)
    else if (node.type === 'waste') size = 15
    else if (node.type === 'emergency') size = 8.5
    else if (node.type === 'guideline') size = 10
    else if (node.type === 'ppe') size = 12
    else size = 12
    const position = positions.get(node.id) || { x: width / 2, y: height / 2 }
    return {
      id: node.id,
      name: node.name,
      type: node.type,
      type_name: node.type_name,
      degree: node.degree,
      x: position.x,
      y: position.y,
      symbol: node.type === 'category' ? 'roundRect' : node.type === 'chemical' ? 'circle' : node.type === 'hazard' ? 'diamond' : node.type === 'equipment' ? 'roundRect' : 'circle',
      symbolSize: isSelected ? size + 4 : size,
      itemStyle: {
        color,
        opacity: isFocus ? 1 : 0.13,
        borderColor: isSelected ? '#102f2a' : '#ffffff',
        borderWidth: isSelected ? 2.4 : isFocus ? 1.4 : 0.5,
        shadowBlur: isFocus ? (isSelected ? 18 : node.type === 'chemical' || node.type === 'category' ? 9 : 3) : 0,
        shadowColor: isSelected ? 'rgba(15,118,110,.45)' : 'rgba(15,70,60,.16)',
      },
      label: {
        show: labelVisible(node) || isSelected,
        position: node.type === 'category' ? 'inside' : 'right',
        distance: 4,
        formatter: '{b}',
        color: node.type === 'category' ? '#f3fffb' : isSelected ? '#0d3b34' : '#36534e',
        fontFamily: '"Microsoft YaHei UI", "Microsoft YaHei", sans-serif',
        fontSize: node.type === 'category' ? 9.5 : isSelected ? 11.5 : isFocus ? 10 : 8.5,
        fontWeight: isSelected || node.type === 'category' ? 700 : 500,
        backgroundColor: node.type === 'category' ? 'transparent' : isSelected ? 'rgba(255,247,220,.95)' : 'rgba(252,255,253,.78)',
        padding: node.type === 'category' ? [0, 0] : [1, 4],
        borderRadius: 3,
      },
    }
  })
  const chartLinks = edges.map((edge) => {
    const source = nodeMap.get(edge.source)
    const target = nodeMap.get(edge.target)
    const active = focus ? source && target && focus.has(edge.source) && focus.has(edge.target) && (edge.source === selectedNodeId.value || edge.target === selectedNodeId.value) : true
    const relationColor = relationColorMap[edge.relation] || '#94a3b8'
    return {
      source: edge.source,
      target: edge.target,
      relation: edge.relation,
      relationLabel: relationLabels[edge.relation] || edge.relation,
      sourceName: source?.name,
      targetName: target?.name,
      value: edge.relation,
      lineStyle: {
        color: active ? relationColor : '#9db4ad',
        opacity: active ? (edge.derived ? 0.28 : 0.58) : 0.045,
        width: active ? (edge.derived ? 0.9 : 1.15) : 0.45,
        type: edge.derived ? 'dashed' : 'solid',
        curveness: edge.relation === 'incompatible_with' ? 0.13 : 0.04,
      },
    }
  })
  chart.setOption(
    {
      animation: true,
      animationDuration: 420,
      animationEasingUpdate: 'cubicOut',
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'item',
        confine: true,
        backgroundColor: 'rgba(10, 40, 36, 0.94)',
        borderWidth: 0,
        padding: [9, 12],
        textStyle: { color: '#eefdf8', fontSize: 11, fontFamily: '"Microsoft YaHei UI", sans-serif' },
        extraCssText: 'border-radius:10px; box-shadow:0 10px 26px rgba(7,31,26,.22); max-width:300px; white-space:normal;',
        formatter: (params: any) => {
          if (params.dataType === 'edge') {
            const d = params.data
            return `<span style="color:#9ddacc;font-size:10px">${d.relationLabel}</span><br/><b>${d.sourceName}</b> <span style="color:#a7f3d0">→</span> <b>${d.targetName}</b>`
          }
          const d = params.data
          if (!d) return ''
          return `<div style="font-size:13px;font-weight:700;margin-bottom:3px">${d.name}</div><div style="color:#a7c6bd;font-size:10px">${d.id} · ${d.type_name} · 关联度 ${d.degree}</div><div style="color:#8fd9c8;font-size:9px;margin-top:5px">点击查看节点详情</div>`
        },
      },
      series: [
        {
          type: 'graph',
          layout: 'none',
          coordinateSystem: undefined,
          data: chartNodes,
          links: chartLinks,
          roam: true,
          scaleLimit: { min: 0.55, max: 3.5 },
          draggable: true,
          cursor: 'pointer',
          edgeSymbol: ['none', 'arrow'],
          edgeSymbolSize: [0, 4.5],
          emphasis: { focus: 'adjacency', scale: 1.18, lineStyle: { width: 2, opacity: 0.9 }, label: { show: true } },
          blur: { itemStyle: { opacity: 0.16 }, lineStyle: { opacity: 0.035 }, label: { show: false } },
          animationDurationUpdate: 360,
        },
      ],
    },
    true,
  )
}

const relationColorMap: Record<string, string> = {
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

async function loadDetail(id: string) {
  const requestId = ++detailRequestId
  detailLoading.value = true
  try {
    const res = await api.graphNode(id)
    if (requestId === detailRequestId) detail.value = res
  } catch (error: any) {
    if (requestId === detailRequestId) {
      detail.value = null
      ElMessage.error(error.message || '加载节点详情失败')
    }
  } finally {
    if (requestId === detailRequestId) detailLoading.value = false
  }
}

function selectNode(id: string) {
  selectedNodeId.value = id
  searchText.value = ''
  detail.value = null
  loadDetail(id)
  nextTick(() => renderGraph())
}

function pickSuggestion(node: GraphNode) {
  searchFocused.value = false
  selectNode(node.id)
}

function handleSearch() {
  const q = searchText.value.trim()
  if (!q) return
  const node = (graph.value?.nodes || []).find(
    (item) => item.name.includes(q) || item.id.toLowerCase() === q.toLowerCase(),
  )
  if (!node) {
    ElMessage.warning(`未找到“${q}”相关实体，试试：浓硫酸、氢氟酸、通风橱、洗眼器`)
    return
  }
  // Make sure the type of the found node is visible.
  if (selectedTypes.value.length && !selectedTypes.value.includes(node.type)) {
    selectedTypes.value = [...selectedTypes.value, node.type]
  }
  searchFocused.value = false
  selectNode(node.id)
}

function toggleType(key: string) {
  if (selectedTypes.value.includes(key)) {
    selectedTypes.value = selectedTypes.value.filter((item) => item !== key)
  } else {
    selectedTypes.value = [...selectedTypes.value, key]
  }
}

async function loadGraph() {
  loading.value = true
  try {
    graph.value = await api.graph(includeDerived.value)
    if (!graph.value.nodes.some((node) => node.id === selectedNodeId.value)) selectedNodeId.value = 'M01'
    await nextTick()
    renderGraph()
  } catch (error: any) {
    ElMessage.error(error.message || '图谱加载失败')
  } finally {
    loading.value = false
  }
}

async function toggleDerived() {
  selectedTypes.value = []
  await loadGraph()
}

function resetFocus() {
  selectedTypes.value = []
  selectedNodeId.value = ''
  detail.value = null
  nextTick(() => renderGraph())
}

watch([filteredNodes, filteredEdges, selectedNodeId], () => nextTick(() => renderGraph()))

onMounted(async () => {
  try {
    overview.value = await api.overview()
  } catch {
    /* metrics are also derivable once graph loads */
  }
  await loadGraph()
  await loadDetail('M01')
  chart = echarts.init(chartEl.value as HTMLElement, undefined, { renderer: 'canvas' })
  chart.on('click', (params: any) => {
    if (params.dataType === 'node' && params.data?.id) selectNode(params.data.id)
  })
  renderGraph()
  resizeObserver = new ResizeObserver(() => {
    if (!chart) return
    chart.resize()
    renderGraph()
  })
  if (chartWrap.value) resizeObserver.observe(chartWrap.value)
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div class="graph-page">
    <div class="page-heading">
      <div>
        <div class="eyebrow">KNOWLEDGE GRAPH · 可解释推理</div>
        <h1 class="page-title">让安全知识彼此连接</h1>
        <p class="page-subtitle">
          88 个实体、10 类语义关系构成实验室安全知识网络。系统在显式三元组上进行类别继承与对称性前向推理，让“浓硫酸和氢氧化钠为什么不能放一起”有了一条可检验的推理链。
        </p>
      </div>
      <div class="heading-actions">
        <button class="soft-button" @click="resetFocus"><el-icon><Aim /></el-icon>查看全景</button>
        <button class="soft-button" :disabled="loading" @click="loadGraph"><el-icon><Refresh /></el-icon>重新布局</button>
      </div>
    </div>

    <div class="graph-metrics">
      <div class="metric-card panel">
        <div class="metric-icon teal"><el-icon><Share /></el-icon></div>
        <div><span>图谱实体</span><strong>{{ graph?.nodes.length || overview?.graph.nodes || '—' }}</strong><small>{{ typeList.length }} 类实体 · 覆盖化学品、防护、设备与应急</small></div>
      </div>
      <div class="metric-card panel">
        <div class="metric-icon amber"><el-icon><Connection /></el-icon></div>
        <div><span>显式三元组</span><strong>{{ graph && !graph.include_derived ? graph.edges.length : overview?.graph.base_edges || '—' }}</strong><small>人工校核 · 每条事实关联原始语料</small></div>
      </div>
      <div class="metric-card panel">
        <div class="metric-icon violet"><el-icon><Star /></el-icon></div>
        <div><span>推理闭包</span><strong>{{ overview?.graph.closure_edges || '—' }}</strong><small>新增 {{ overview?.graph.derived_edges || '—' }} 条继承 / 对称推理边</small></div>
      </div>
      <div class="metric-card panel">
        <div class="metric-icon rose"><span class="rel-count">R</span></div>
        <div><span>语义关系</span><strong>{{ Object.keys(graph?.relation_labels || {}).length || 10 }}</strong><small>禁配、危害、防护、急救、废物等</small></div>
      </div>
    </div>

    <div class="graph-workspace">
      <section class="graph-card panel">
        <div class="graph-toolbar">
          <div class="search-box">
            <el-icon><Search /></el-icon>
            <input
              v-model="searchText"
              placeholder="搜索实体：浓硫酸、氢氟酸、通风橱、洗眼器…"
              @focus="searchFocused = true"
              @input="searchFocused = true"
              @keydown.enter="handleSearch"
              @keydown.esc="searchFocused = false"
            />
            <button v-if="searchText" class="search-go" @click="handleSearch">定位</button>
            <div v-if="searchFocused && suggestions.length" class="search-suggestions">
              <button v-for="node in suggestions" :key="node.id" @click="pickSuggestion(node)">
                <span class="suggestion-dot" :style="{ background: TYPE_COLORS[node.type] }"></span>
                <span>{{ node.name }}</span>
                <small>{{ node.type_name }}</small>
                <em>{{ node.id }}</em>
              </button>
            </div>
          </div>
          <div class="type-filters">
            <button
              v-for="item in typeList"
              :key="item.key"
              class="type-chip"
              :class="{ active: selectedTypes.includes(item.key), dimmed: selectedTypes.length && !selectedTypes.includes(item.key) }"
              @click="toggleType(item.key)"
            >
              <i :style="{ background: item.color }"></i>{{ item.label }}<small>{{ item.count }}</small>
            </button>
          </div>
          <label class="derived-switch" title="显示类别继承与对称性规则推导出的边">
            <input v-model="includeDerived" type="checkbox" @change="toggleDerived" />
            <span class="switch-track"><span></span></span>
            <span>推理闭包</span>
          </label>
        </div>

        <div ref="chartWrap" class="graph-canvas-wrap">
          <div class="graph-paper-grid"></div>
          <div ref="chartEl" class="graph-canvas"></div>
          <div v-if="loading" class="graph-loading"><span class="graph-spinner"></span>正在构建知识网络…</div>
          <div class="graph-instruction"><span class="mouse-icon"></span>拖拽平移 · 滚轮缩放 · 点击节点切换推理视角</div>
          <div class="graph-cluster-caption top-left"><span>关系越密，知识越近</span><small>1-hop 邻域聚焦 · {{ includeDerived ? `推理闭包 ${overview?.graph.closure_edges || 427} 条边` : `显式三元组 ${graph?.edges.length || overview?.graph.base_edges || 143} 条边` }}</small></div>
          <div class="graph-legend">
            <span v-for="key in ['has_hazard','requires_ppe','incompatible_with','uses_equipment','first_aid']" :key="key"><i :style="{ background: relationColorMap[key] }"></i>{{ graph?.relation_labels[key] }}</span>
            <span class="dashed-legend"><i></i>推理边（开启闭包后）</span>
          </div>
        </div>
      </section>

      <aside class="node-detail panel">
        <div v-if="selectedNode" class="detail-top">
          <div class="detail-kicker"><span class="detail-type-dot" :style="{ background: TYPE_COLORS[selectedNode.type] }"></span>{{ selectedNode.type_name }} <em>{{ selectedNode.id }}</em></div>
          <h2>{{ selectedNode.name }}</h2>
          <div class="detail-tags">
            <span v-if="detail?.aliases?.length" v-for="alias in detail.aliases" :key="alias" class="pill">{{ alias }}</span>
            <span class="pill teal">度数 {{ selectedNode.degree }}</span>
          </div>
        </div>
        <div v-else class="detail-top">
          <div class="detail-kicker">GRAPH OVERVIEW</div>
          <h2>全景视图</h2>
          <p class="detail-desc">所有节点均以原本颜色显示，点击任意节点可聚焦 1-hop 邻域并查看可解释事实。</p>
        </div>

        <div v-if="selectedNode" class="detail-body">
          <div v-if="detailLoading" class="detail-skeleton"><span></span><span></span><span></span><span></span></div>
          <template v-else-if="detail">
            <div class="fact-summary">
              <div><strong>{{ detail.outgoing_total }}</strong><span>向外关联事实</span></div>
              <i></i>
              <div><strong>{{ detail.incoming_total }}</strong><span>被引用关联事实</span></div>
            </div>
            <div class="detail-section-title"><span>关联事实</span><small>含继承与对称推导</small></div>
            <div class="fact-list">
              <div v-for="fact in detail.outgoing.slice(0, 9)" :key="`out-${fact.relation}-${fact.node_id}`" class="fact-row">
                <span class="fact-relation" :style="{ color: relationColorMap[fact.relation], backgroundColor: relationColorMap[fact.relation] + '14' }">{{ fact.relation_label }}</span>
                <span class="fact-node">{{ fact.node_name }}</span>
                <small v-if="fact.derived">推理</small>
              </div>
              <div v-if="!detail.outgoing.length" class="fact-empty">该节点暂无以它为起点的语义关系。</div>
            </div>
            <div v-if="detail.incoming.length" class="detail-section-title incoming-title"><span>被什么指向</span><small>{{ detail.incoming_total }} 条</small></div>
            <div v-if="detail.incoming.length" class="incoming-chips">
              <span v-for="fact in detail.incoming.slice(0, 6)" :key="`in-${fact.relation}-${fact.node_id}`">{{ fact.node_name }} <small>{{ fact.relation_label }}</small></span>
            </div>
            <div class="detail-evidence">
              <div class="evidence-icon">§</div>
              <div><strong>可追溯的来源</strong><small>节点关联事实均标注证据文档编号，可在「安全知识库」中查阅原文。</small></div>
            </div>
          </template>
        </div>
        <div v-else class="detail-empty-art">
          <div class="orbit"><span></span><span></span><span></span></div>
          <p>点击图中节点，查看它的危险特性、防护要求与应急处置。</p>
        </div>
        <div v-if="!selectedNodeId" class="detail-footer">
          <span class="pill">当前：全景</span>
          <button class="soft-button" @click="selectNode('M01')">聚焦示例节点</button>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.graph-page { padding-top: 1px; }
.heading-actions { display: flex; gap: 8px; flex: none; }
.graph-metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }
.metric-card { display: flex; align-items: center; gap: 12px; padding: 13px 15px; border-radius: 16px; background: rgba(255, 255, 255, 0.82); }
.metric-icon { width: 39px; height: 39px; flex: 0 0 39px; display: inline-flex; align-items: center; justify-content: center; border-radius: 12px; font-size: 18px; }
.metric-icon.teal { color: #0f766e; background: #e4f6ef; }.metric-icon.amber { color: #b76a16; background: #fff2dd; }.metric-icon.violet { color: #6d42cc; background: #f1eafe; }.metric-icon.rose { color: #b83266; background: #fcebf1; }
.rel-count { font-family: Georgia, serif; font-size: 21px; font-weight: 700; }
.metric-card > div:last-child { min-width: 0; display: grid; grid-template-columns: auto 1fr; align-items: baseline; column-gap: 8px; }
.metric-card span { color: #6d827c; font-size: 10px; font-weight: 650; }
.metric-card strong { color: #163c35; font-family: Georgia, "Times New Roman", serif; font-size: 25px; font-weight: 700; letter-spacing: -0.035em; line-height: 1; }
.metric-card small { grid-column: 1 / -1; margin-top: 5px; color: #93a5a0; font-size: 8.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.graph-workspace { display: grid; grid-template-columns: minmax(0, 1fr) 292px; gap: 14px; height: calc(100vh - 303px); min-height: 538px; }
.graph-card { display: flex; flex-direction: column; min-width: 0; overflow: hidden; }
.graph-toolbar { position: relative; z-index: 10; flex: none; display: flex; align-items: center; gap: 10px; padding: 11px 13px; border-bottom: 1px solid #e8efeb; background: rgba(255, 255, 255, 0.84); }
.search-box { position: relative; flex: 0 0 220px; display: flex; align-items: center; gap: 6px; height: 34px; padding: 0 9px; border: 1px solid #dbe8e2; border-radius: 10px; color: #8aa099; background: #f9fcfb; transition: all 0.18s ease; }
.search-box:focus-within { color: #0f766e; border-color: #88cbbb; background: #fff; box-shadow: 0 0 0 3px rgba(16,185,129,.07); }
.search-box input { flex: 1; min-width: 0; border: none; outline: none; color: #2c5148; background: transparent; font-size: 10.5px; }
.search-box input::placeholder { color: #99aaa5; }
.search-go { flex: none; padding: 1px 5px; border: none; border-radius: 5px; color: #0f766e; background: #e4f6ef; font-size: 9px; font-weight: 700; }
.search-suggestions { position: absolute; left: 0; right: 0; top: 38px; padding: 5px; border: 1px solid #dbeae4; border-radius: 11px; background: #fff; box-shadow: 0 12px 28px rgba(15, 60, 50, 0.13); }
.search-suggestions button { display: flex; align-items: center; gap: 7px; width: 100%; padding: 7px 7px; border: none; border-radius: 7px; color: #36564f; background: transparent; text-align: left; font-size: 10.5px; }
.search-suggestions button:hover { background: #f0faf6; }
.suggestion-dot { width: 6px; height: 6px; border-radius: 50%; }.search-suggestions small { color: #90a39d; font-size: 8.5px; }.search-suggestions em { margin-left: auto; color: #a5b7b1; font-family: Georgia, serif; font-size: 9px; font-style: normal; }
.type-filters { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; flex: 1; min-width: 0; }
.type-chip { display: inline-flex; align-items: center; gap: 4px; height: 26px; padding: 0 7px; color: #526f67; background: transparent; border: 1px solid transparent; border-radius: 7px; font-size: 9px; font-weight: 600; transition: all 0.16s ease; white-space: nowrap; }
.type-chip:hover { background: #f1f9f6; }
.type-chip.active { color: #234e45; background: #f5fbf8; border-color: #d9ebe4; }
.type-chip.dimmed { opacity: 0.42; }
.type-chip i { width: 5px; height: 5px; border-radius: 50%; }.type-chip small { color: #9aaca7; font-family: Georgia, serif; font-size: 8px; }
.derived-switch { display: inline-flex; align-items: center; gap: 5px; flex: none; color: #688078; font-size: 9px; font-weight: 600; cursor: pointer; white-space: nowrap; }
.derived-switch input { position: absolute; opacity: 0; pointer-events: none; }
.switch-track { position: relative; width: 26px; height: 15px; border-radius: 999px; background: #d5e2dd; transition: background 0.18s ease; }
.switch-track span { position: absolute; top: 2px; left: 2px; width: 11px; height: 11px; border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.15); transition: transform 0.18s ease; }
.derived-switch input:checked + .switch-track { background: #14a08c; }.derived-switch input:checked + .switch-track span { transform: translateX(11px); }
.graph-canvas-wrap { position: relative; flex: 1; min-height: 0; overflow: hidden; background: radial-gradient(circle at 50% 48%, #fbfefd 0%, #f5faf7 58%, #eef6f2 100%); }
.graph-paper-grid { position: absolute; inset: 0; opacity: 0.55; pointer-events: none; background-image: radial-gradient(#c9ddd5 0.75px, transparent 0.75px); background-size: 22px 22px; mask-image: radial-gradient(ellipse at center, black 20%, transparent 82%); }
.graph-canvas { position: absolute; inset: 0; z-index: 1; }
.graph-loading { position: absolute; inset: 0; z-index: 5; display: flex; align-items: center; justify-content: center; gap: 9px; color: #55766e; background: rgba(246, 252, 249, 0.82); font-size: 11px; font-weight: 600; backdrop-filter: blur(2px); }
.graph-spinner { width: 17px; height: 17px; border: 2px solid #d5ebe3; border-top-color: #169682; border-radius: 50%; animation: spinSlow 0.8s linear infinite; }
.graph-instruction { position: absolute; bottom: 12px; left: 14px; z-index: 2; display: flex; align-items: center; gap: 5px; padding: 5px 8px; color: #7d9690; font-size: 8.5px; background: rgba(255,255,255,.78); border: 1px solid rgba(219,234,227,.9); border-radius: 7px; backdrop-filter: blur(4px); pointer-events: none; }
.mouse-icon { width: 8px; height: 11px; border: 1px solid #8eaaa2; border-radius: 5px; position: relative; }.mouse-icon::after { content: ''; position: absolute; left: 3px; top: 2px; width: 1px; height: 3px; background: #8eaaa2; }
.graph-cluster-caption { position: absolute; top: 14px; left: 16px; z-index: 2; display: flex; flex-direction: column; gap: 4px; pointer-events: none; }
.graph-cluster-caption span { color: #3e5f57; font-family: "STZhongsong", "Microsoft YaHei", serif; font-size: 15px; font-weight: 700; letter-spacing: -0.01em; }.graph-cluster-caption small { color: #91a7a0; font-size: 8.5px; }
.graph-legend { position: absolute; right: 14px; bottom: 11px; z-index: 2; display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 5px 9px; max-width: 68%; padding: 5px 8px; color: #7b928b; font-size: 8px; background: rgba(255,255,255,.82); border: 1px solid rgba(219,234,227,.9); border-radius: 7px; backdrop-filter: blur(4px); pointer-events: none; }
.graph-legend span { display: inline-flex; align-items: center; gap: 3px; white-space: nowrap; }.graph-legend i { width: 10px; height: 2px; border-radius: 2px; }.graph-legend .dashed-legend i { height: 0; border-top: 1px dashed #9db4ad; background: transparent; }

.node-detail { display: flex; flex-direction: column; min-height: 0; overflow: hidden; padding: 18px 17px 14px; background: linear-gradient(165deg, #fcfefd, #f5faf7); }
.detail-top { flex: none; }
.detail-kicker { display: flex; align-items: center; gap: 5px; color: #6c8980; font-size: 9px; font-weight: 700; letter-spacing: 0.025em; }.detail-kicker em { margin-left: auto; color: #9ab0a9; font-family: Georgia, serif; font-size: 9px; font-style: normal; letter-spacing: 0.03em; }
.detail-type-dot { width: 7px; height: 7px; border-radius: 50%; box-shadow: 0 0 0 3px rgba(15,118,110,.08); }
.node-detail h2 { margin: 10px 0 9px; color: #163d35; font-family: "STZhongsong", "Microsoft YaHei", serif; font-size: 27px; font-weight: 700; letter-spacing: -0.025em; line-height: 1.2; }
.detail-tags { display: flex; flex-wrap: wrap; gap: 4px; }.detail-tags .pill { min-height: 21px; padding: 2px 7px; font-size: 8.5px; }
.detail-desc { margin: 6px 0 0; color: #839993; font-size: 10.5px; line-height: 1.8; }
.detail-body { flex: 1; min-height: 0; display: flex; flex-direction: column; margin-top: 15px; overflow: hidden; }
.fact-summary { display: flex; align-items: center; gap: 12px; padding: 9px 10px; border: 1px solid #deede7; border-radius: 10px; background: rgba(255,255,255,.72); }
.fact-summary div { display: flex; flex-direction: column; gap: 2px; flex: 1; }.fact-summary strong { color: #194d42; font-family: Georgia, serif; font-size: 19px; line-height: 1; }.fact-summary span { color: #8da29c; font-size: 8px; }.fact-summary i { width: 1px; height: 24px; background: #deebe6; }
.detail-section-title { display: flex; align-items: baseline; gap: 7px; margin-top: 15px; margin-bottom: 7px; }.detail-section-title span { color: #315a51; font-size: 11px; font-weight: 800; }.detail-section-title small { color: #99aea8; font-size: 8.5px; }
.fact-list { flex: 1; min-height: 0; overflow-y: auto; margin-right: -7px; padding-right: 7px; }
.fact-row { display: flex; align-items: center; gap: 6px; min-height: 29px; padding: 3px 2px; border-bottom: 1px solid rgba(223,236,230,.68); }
.fact-relation { flex: 0 0 70px; text-align: center; padding: 2px 4px; border-radius: 5px; font-size: 8px; font-weight: 700; white-space: nowrap; }
.fact-node { flex: 1; min-width: 0; color: #405e57; font-size: 10px; line-height: 1.4; }.fact-row small { color: #98aaa4; font-size: 7.5px; white-space: nowrap; }
.fact-empty { padding: 15px 2px; color: #95aaa3; font-size: 9.5px; }
.incoming-title { margin-top: 12px; }
.incoming-chips { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 8px; }
.incoming-chips span { padding: 3px 6px; color: #52736b; font-size: 8.5px; background: #fff; border: 1px solid #dfede8; border-radius: 6px; }.incoming-chips small { color: #9aada7; font-size: 7.5px; }
.detail-evidence { flex: none; display: flex; align-items: center; gap: 8px; margin-top: 11px; padding: 9px 10px; border: 1px solid #d9ede5; border-radius: 10px; background: #ecf8f4; }
.evidence-icon { width: 24px; height: 24px; flex: 0 0 24px; display: flex; align-items: center; justify-content: center; color: #158775; background: #d8f2e9; border-radius: 7px; font-family: Georgia, serif; font-size: 16px; font-weight: 700; }
.detail-evidence strong { display: block; color: #36675b; font-size: 9px; }.detail-evidence small { display: block; margin-top: 3px; color: #78958c; font-size: 8px; line-height: 1.55; }
.detail-skeleton { display: flex; flex-direction: column; gap: 10px; margin-top: 4px; }.detail-skeleton span { display: block; height: 13px; border-radius: 5px; background: linear-gradient(90deg, #e5f0eb 25%, #f4faf7 50%, #e5f0eb 75%); background-size: 200% 100%; animation: shimmer 1.3s infinite; }
.detail-skeleton span:nth-child(1) { width: 100%; height: 48px; }.detail-skeleton span:nth-child(2) { width: 88%; }.detail-skeleton span:nth-child(3) { width: 72%; }.detail-skeleton span:nth-child(4) { width: 94%; }
@keyframes shimmer { to { background-position: -200% 0; } }
.detail-empty-art { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; color: #8ea39d; font-size: 10px; line-height: 1.8; }
.orbit { position: relative; width: 108px; height: 75px; margin-bottom: 12px; }.orbit span { position: absolute; width: 45px; height: 45px; border: 1px solid #c9e4da; border-radius: 50%; background: rgba(231,247,240,.75); }.orbit span:nth-child(1) { top: 14px; left: 3px; }.orbit span:nth-child(2) { top: 5px; left: 32px; border-color: #e9d5a9; background: #fff6e5; }.orbit span:nth-child(3) { top: 19px; left: 60px; }.orbit::before, .orbit::after { content: ''; position: absolute; height: 1px; background: #d1e7df; transform-origin: left; }.orbit::before { left: 35px; top: 32px; width: 38px; transform: rotate(-14deg); }.orbit::after { left: 47px; top: 36px; width: 35px; transform: rotate(16deg); }
.detail-footer { display: flex; align-items: center; justify-content: space-between; margin-top: 10px; }

@media (max-width: 1220px) {
  .graph-workspace { grid-template-columns: minmax(0, 1fr) 260px; }
  .graph-toolbar { flex-wrap: wrap; }
  .search-box { flex-basis: 190px; }
  .type-filters { order: 3; flex-basis: 100%; }
  .metric-card small { font-size: 8px; }
}
@media (max-width: 980px) {
  .graph-page .page-heading { align-items: flex-start; flex-direction: column; }
  .graph-workspace { grid-template-columns: 1fr; height: auto; }
  .graph-card { height: 590px; }
  .node-detail { height: auto; max-height: 520px; }
  .graph-metrics { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 760px) {
  .graph-metrics { grid-template-columns: 1fr 1fr; gap: 7px; }
  .metric-card { padding: 10px; gap: 8px; }.metric-icon { width: 31px; height: 31px; flex-basis: 31px; font-size: 14px; }.metric-card strong { font-size: 21px; }.metric-card small { display: none; }
  .graph-card { height: 530px; }
  .search-box { flex-basis: 100%; }
  .graph-toolbar { padding: 9px; gap: 6px; }.type-filters { flex-wrap: nowrap; overflow-x: auto; }
}
</style>
