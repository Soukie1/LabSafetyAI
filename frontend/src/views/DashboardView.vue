<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { ChatLineRound, Clock, DataAnalysis, Refresh, TrendCharts, Trophy } from '@element-plus/icons-vue'
import { api, type OverviewResponse } from '../api'
import { modeLabel, typeLabel } from '../utils/format'

const INTENT_COLORS: Record<string, string> = {
  hazard: '#ef8a3e',
  ppe: '#0ea5e9',
  storage: '#0f9b8e',
  emergency: '#e85b8a',
  waste: '#76a83a',
  equipment: '#8b5cf6',
  regulation: '#64748b',
  out_of_scope: '#ef4444',
}

const overview = ref<OverviewResponse | null>(null)
const loading = ref(true)
const refreshedAt = ref('')
const intentChartEl = ref<HTMLElement | null>(null)
const trendChartEl = ref<HTMLElement | null>(null)
let intentChart: echarts.ECharts | null = null
let trendChart: echarts.ECharts | null = null
let resizeObserver: ResizeObserver | null = null

const usage = computed(() => overview.value?.usage)
const knowledge = computed(() => overview.value?.knowledge)
const system = computed(() => overview.value?.system)

const intentData = computed(() =>
  (overview.value?.intent_distribution || []).map((item) => ({
    name: typeLabel(item.intent),
    value: item.count,
    itemStyle: { color: INTENT_COLORS[item.intent] || '#64748b' },
  })),
)
const intentTotal = computed(() => intentData.value.reduce((sum, item) => sum + item.value, 0))
const intentLegend = computed(() => {
  const total = intentTotal.value || 1
  return (overview.value?.intent_distribution || []).map((item) => ({
    ...item,
    name: typeLabel(item.intent),
    percent: Math.round((item.count / total) * 100),
    color: INTENT_COLORS[item.intent] || '#64748b',
  }))
})
const maxTopCount = computed(() => Math.max(1, ...(overview.value?.top_questions || []).map((item) => item.count)))

const kpis = computed(() => {
  const u = usage.value
  return [
    {
      key: 'questions', label: '累计问答', value: u?.total_questions ?? 0, unit: '次', icon: ChatLineRound, tone: 'teal',
      note: `今日新增 ${u?.today_questions ?? 0} 次 · 已回答 ${u?.answered ?? 0} 次`, foot: '每一次提问都在沉淀安全知识服务',
    },
    {
      key: 'latency', label: '平均响应时间', value: u?.avg_latency_ms ? Math.round(u.avg_latency_ms) : 0, unit: 'ms', icon: Clock, tone: 'amber',
      note: '端到端耗时 · 本地离线可复现', foot: '图谱推理 + 双通道检索 + 受约束生成',
    },
    {
      key: 'coverage', label: '回答覆盖率', value: u?.coverage_rate ?? 0, unit: '%', icon: TrendCharts, tone: 'violet',
      note: `拒答 ${u?.refused ?? 0} 次 · 证据不足 ${u?.insufficient ?? 0} 次`, foot: '宁可诚实拒答，也不编造安全结论',
    },
    {
      key: 'positive', label: '用户满意度', value: u?.positive_rate ?? 0, unit: '%', icon: Trophy, tone: 'rose',
      note: `好评 ${u?.feedback_up ?? 0} · 待改进 ${u?.feedback_down ?? 0}`, foot: '来自问答页面的人工反馈信号',
    },
  ]
})

function renderIntentChart() {
  if (!intentChartEl.value || !intentChart) return
  const data = intentData.value.length ? intentData.value : [{ name: '暂无数据', value: 1, itemStyle: { color: '#e7efeb' } }]
  intentChart.setOption(
    {
      animationDuration: 700,
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(10,40,36,.94)',
        borderWidth: 0,
        padding: [8, 11],
        textStyle: { color: '#eefdf8', fontSize: 11 },
        formatter: (params: any) => `${params.marker} ${params.name}<br/><b>${params.value}</b> 次 · ${params.percent}%`,
        extraCssText: 'border-radius:9px;',
      },
      series: [
        {
          type: 'pie',
          radius: ['61%', '82%'],
          center: ['50%', '50%'],
          startAngle: 104,
          padAngle: 2.2,
          minAngle: 4,
          avoidLabelOverlap: true,
          itemStyle: { borderRadius: 5, borderColor: '#ffffff', borderWidth: 2 },
          label: { show: false },
          labelLine: { show: false },
          emphasis: { scale: true, scaleSize: 4 },
          data,
        },
      ],
    },
    true,
  )
}

function renderTrendChart() {
  if (!trendChartEl.value || !trendChart) return
  const trend = overview.value?.trend || []
  const labels = trend.map((item) => item.date.slice(5).replace('-', '/'))
  const questions = trend.map((item) => item.questions)
  const positive = trend.map((item) => item.positive)
  trendChart.setOption(
    {
      animationDuration: 700,
      grid: { left: 34, right: 18, top: 26, bottom: 27 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'rgba(10,40,36,.94)',
        borderWidth: 0,
        padding: [8, 11],
        textStyle: { color: '#eefdf8', fontSize: 11 },
        axisPointer: { type: 'line', lineStyle: { color: '#a8d8cc', type: 'dashed' } },
        formatter: (params: any) => {
          const rows = params.map((p: any) => `${p.marker} ${p.seriesName}：<b>${p.value}</b>`)
          return `<div style="margin-bottom:4px;color:#9edacc">${params[0]?.axisValue}</div>${rows.join('<br/>')}`
        },
        extraCssText: 'border-radius:9px;',
      },
      legend: {
        right: 6, top: 1, icon: 'circle', itemWidth: 7, itemHeight: 7, itemGap: 13,
        textStyle: { color: '#718981', fontSize: 9 },
      },
      xAxis: {
        type: 'category', boundaryGap: false, data: labels,
        axisLine: { lineStyle: { color: '#dce8e2' } }, axisTick: { show: false },
        axisLabel: { color: '#899e97', fontSize: 9, margin: 10 },
      },
      yAxis: {
        type: 'value', minInterval: 1, splitNumber: 4,
        axisLabel: { color: '#96aaa3', fontSize: 9 },
        splitLine: { lineStyle: { color: '#edf3f0', type: 'dashed' } },
      },
      series: [
        {
          name: '提问次数', type: 'line', data: questions, smooth: 0.4, symbol: 'circle', symbolSize: 6, showSymbol: true,
          lineStyle: { color: '#0f9181', width: 2.4, shadowColor: 'rgba(15,145,129,.2)', shadowBlur: 7, shadowOffsetY: 5 },
          itemStyle: { color: '#0f9181', borderColor: '#fff', borderWidth: 1.6 },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(28,184,157,.26)' },
              { offset: 0.65, color: 'rgba(107,215,190,.08)' },
              { offset: 1, color: 'rgba(107,215,190,.01)' },
            ]),
          },
          emphasis: { focus: 'series' },
        },
        {
          name: '有效好评', type: 'line', data: positive, smooth: 0.4, symbol: 'circle', symbolSize: 5,
          lineStyle: { color: '#e8a23d', width: 1.8, type: 'solid' },
          itemStyle: { color: '#e8a23d', borderColor: '#fff', borderWidth: 1.4 },
          areaStyle: { color: 'rgba(243,182,89,.035)' },
          emphasis: { focus: 'series' },
        },
      ],
    },
    true,
  )
}

async function load(showMessage = false) {
  loading.value = true
  try {
    overview.value = await api.overview()
    refreshedAt.value = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false })
    await nextTick()
    renderIntentChart()
    renderTrendChart()
    if (showMessage) ElMessage.success('看板数据已刷新')
  } catch (error: any) {
    ElMessage.error(error.message || '看板加载失败')
  } finally {
    loading.value = false
  }
}

function initCharts() {
  if (intentChartEl.value) intentChart = echarts.init(intentChartEl.value)
  if (trendChartEl.value) trendChart = echarts.init(trendChartEl.value)
  resizeObserver = new ResizeObserver(() => {
    intentChart?.resize()
    trendChart?.resize()
  })
  if (intentChartEl.value) resizeObserver.observe(intentChartEl.value)
  if (trendChartEl.value) resizeObserver.observe(trendChartEl.value)
}

onMounted(async () => {
  await nextTick()
  initCharts()
  await load()
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  intentChart?.dispose()
  trendChart?.dispose()
})
</script>

<template>
  <div class="dashboard-page">
    <div class="page-heading">
      <div>
        <div class="eyebrow">OBSERVABILITY · 运行洞察</div>
        <h1 class="page-title">看见知识服务的运行脉搏</h1>
        <p class="page-subtitle">
          实时统计问答记录、意图分布、反馈与知识资产。所有指标均来自本地 SQLite；界面演示数据由可复现的种子脚本生成，仅用于展示系统能力，不作为模型性能证据。
        </p>
      </div>
      <div class="heading-actions">
        <span class="demo-flag"><i></i>演示运行数据</span>
        <button class="soft-button" :disabled="loading" @click="load(true)"><el-icon><Refresh /></el-icon>刷新数据</button>
      </div>
    </div>

    <div class="kpi-grid">
      <div v-for="(kpi, index) in kpis" :key="kpi.key" class="kpi-card panel" :class="`tone-${kpi.tone}`" :style="{ '--delay': `${index * 45}ms` }">
        <div class="kpi-top">
          <span class="kpi-label">{{ kpi.label }}</span>
          <span class="kpi-icon"><el-icon><component :is="kpi.icon" /></el-icon></span>
        </div>
        <div class="kpi-value"><strong>{{ loading && !overview ? '—' : kpi.value }}</strong><span>{{ kpi.unit }}</span></div>
        <div class="kpi-note">{{ kpi.note }}</div>
        <div class="kpi-foot">{{ kpi.foot }}</div>
        <div class="kpi-ornament"></div>
      </div>
    </div>

    <div class="charts-grid">
      <section class="panel chart-card intent-panel">
        <div class="card-head">
          <div><div class="card-kicker">INTENT ANALYTICS</div><h3>安全提问意图分布</h3></div>
          <span class="card-note">共 {{ intentTotal }} 次回答 · 8 类意图</span>
        </div>
        <div class="intent-body">
          <div class="donut-wrap">
            <div ref="intentChartEl" class="donut-canvas"></div>
            <div class="donut-center"><strong>{{ intentTotal }}</strong><span>累计回答</span></div>
          </div>
          <div class="intent-legend">
            <div v-for="item in intentLegend" :key="item.intent" class="legend-row">
              <span class="legend-name"><i :style="{ background: item.color }"></i>{{ item.name }}</span>
              <span class="legend-bar"><i :style="{ width: `${item.percent}%`, background: item.color }"></i></span>
              <strong>{{ item.count }}</strong><small>{{ item.percent }}%</small>
            </div>
            <div v-if="!intentLegend.length" class="legend-empty">暂无问答记录，先在「安全问答」提出第一个问题吧。</div>
          </div>
        </div>
      </section>

      <section class="panel chart-card trend-panel">
        <div class="card-head">
          <div><div class="card-kicker">7-DAY TREND</div><h3>近 7 日问答趋势</h3></div>
          <span class="card-note">提问次数与有效好评</span>
        </div>
        <div ref="trendChartEl" class="trend-canvas"></div>
        <div class="trend-foot"><span class="pulse-dot"></span>数据更新于 {{ refreshedAt || '—' }} · 最近 7 个自然日</div>
      </section>
    </div>

    <div class="lower-grid">
      <section class="panel topq-panel">
        <div class="card-head">
          <div><div class="card-kicker">TOP QUESTIONS</div><h3>高频安全关切</h3></div>
          <span class="card-note">按累计提问次数排序</span>
        </div>
        <div v-if="overview?.top_questions?.length" class="topq-list">
          <div v-for="(item, index) in overview.top_questions" :key="item.content" class="topq-row">
            <span class="topq-rank" :class="{ first: index === 0 }">{{ String(index + 1).padStart(2, '0') }}</span>
            <span class="topq-text" :title="item.content">{{ item.content }}</span>
            <span class="topq-bar"><i :style="{ width: `${Math.max(9, (item.count / maxTopCount) * 100)}%` }"></i></span>
            <strong>{{ item.count }}</strong>
          </div>
        </div>
        <div v-else class="topq-empty">暂无提问记录。系统的每一次问答都会自动汇总到这里。</div>
      </section>

      <section class="panel assets-panel">
        <div class="card-head">
          <div><div class="card-kicker">SYSTEM & ASSETS</div><h3>知识资产与服务构成</h3></div>
          <span class="online-tag"><i></i>服务在线</span>
        </div>
        <div class="assets-grid">
          <div><span>安全资料</span><strong>{{ knowledge?.documents || '—' }}</strong><small>份文档</small></div>
          <div><span>检索片段</span><strong>{{ knowledge?.chunks || '—' }}</strong><small>个语义片段</small></div>
          <div><span>图谱实体</span><strong>{{ knowledge?.nodes || '—' }}</strong><small>个实体</small></div>
          <div><span>推理闭包</span><strong>{{ knowledge?.closure_edges || '—' }}</strong><small>条事实边</small></div>
        </div>
        <div class="service-stack">
          <div class="stack-line"><span class="stack-dot"></span>当前生成模式<strong>{{ system?.generation_mode_label || modeLabel(system?.generation_mode) }}</strong></div>
          <div class="stack-line"><span class="stack-dot amber"></span>检索策略<strong>{{ system?.retrieval || 'BM25 + TF-IDF 余弦相似度 · RRF 融合' }}</strong></div>
          <div class="stack-line"><span class="stack-dot violet"></span>意图分类器<strong>{{ system?.intent_model || 'char_lr' }} · {{ system?.intent_dataset_size || 160 }} 条标注样本</strong></div>
        </div>
        <div class="pipeline-mini">
          <span>意图识别</span><i>→</i><span>实体链接</span><i>→</i><span>图谱推理</span><i>→</i><span>混合检索</span><i>→</i><span>受控生成</span>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.dashboard-page { padding-top: 1px; }
.heading-actions { display: flex; align-items: center; gap: 9px; flex: none; }
.demo-flag { display: inline-flex; align-items: center; gap: 5px; color: #8c651f; font-size: 9px; font-weight: 650; white-space: nowrap; }.demo-flag i { width: 5px; height: 5px; border-radius: 50%; background: #e5a437; }
.kpi-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 13px; }
.kpi-card { position: relative; min-width: 0; padding: 14px 16px 12px; overflow: hidden; animation: kpiIn .38s ease both; animation-delay: var(--delay); }
@keyframes kpiIn { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }
.kpi-ornament { position: absolute; width: 120px; height: 120px; right: -55px; top: -65px; border: 1px solid rgba(15,118,110,.08); border-radius: 50%; box-shadow: 0 0 0 18px rgba(15,118,110,.03); pointer-events: none; }
.tone-amber .kpi-ornament { border-color: rgba(225,144,48,.12); box-shadow: 0 0 0 18px rgba(225,144,48,.035); }.tone-violet .kpi-ornament { border-color: rgba(124,58,237,.1); box-shadow: 0 0 0 18px rgba(124,58,237,.03); }.tone-rose .kpi-ornament { border-color: rgba(224,79,128,.1); box-shadow: 0 0 0 18px rgba(224,79,128,.03); }
.kpi-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }.kpi-label { color: #688179; font-size: 10.5px; font-weight: 650; letter-spacing: .015em; }
.kpi-icon { width: 29px; height: 29px; display: inline-flex; align-items: center; justify-content: center; border-radius: 9px; color: #0f766e; background: #e3f5ef; font-size: 15px; }.tone-amber .kpi-icon { color: #b26c18; background: #fff1dc; }.tone-violet .kpi-icon { color: #6d42cc; background: #f0e9fe; }.tone-rose .kpi-icon { color: #c33a68; background: #fce9f0; }
.kpi-value { display: flex; align-items: baseline; gap: 4px; margin-top: 7px; }.kpi-value strong { color: #133a32; font-family: Georgia, "Times New Roman", serif; font-size: 35px; font-weight: 700; line-height: 1; letter-spacing: -0.045em; }.kpi-value span { color: #637d75; font-family: Georgia, serif; font-size: 12px; font-weight: 600; }
.kpi-note { margin-top: 8px; color: #4f756a; font-size: 9.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }.kpi-foot { margin-top: 5px; padding-top: 7px; border-top: 1px solid #edf3f0; color: #98aaa4; font-size: 8.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.charts-grid { display: grid; grid-template-columns: minmax(0, 1.02fr) minmax(0, 1fr); gap: 13px; margin-bottom: 13px; }
.chart-card { min-width: 0; padding: 15px 16px 11px; background: rgba(255,255,255,.88); }.card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }.card-kicker { margin-bottom: 4px; color: #8ea59e; font-size: 8px; font-weight: 800; letter-spacing: .15em; }.card-head h3 { margin: 0; color: #21483f; font-family: "STZhongsong", "Microsoft YaHei", serif; font-size: 16px; font-weight: 700; letter-spacing: -0.01em; }.card-note { padding-top: 2px; color: #96a9a3; font-size: 8.5px; white-space: nowrap; }
.intent-body { display: flex; align-items: center; gap: 8px; height: 214px; }.donut-wrap { position: relative; flex: 0 0 43%; height: 100%; min-width: 0; }.donut-canvas { width: 100%; height: 100%; }.donut-center { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; pointer-events: none; }.donut-center strong { color: #1a4e43; font-family: Georgia, serif; font-size: 27px; line-height: 1; letter-spacing: -0.04em; }.donut-center span { margin-top: 4px; color: #8da29b; font-size: 8.5px; }
.intent-legend { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 8px; padding-right: 2px; }.legend-row { display: grid; grid-template-columns: 78px 1fr 23px 30px; align-items: center; gap: 6px; min-width: 0; }.legend-name { display: flex; align-items: center; gap: 5px; color: #5d7a72; font-size: 9px; font-weight: 600; white-space: nowrap; }.legend-name i { width: 5px; height: 5px; border-radius: 50%; flex: none; }.legend-bar { height: 4px; background: #edf4f0; border-radius: 4px; overflow: hidden; }.legend-bar i { display: block; height: 100%; border-radius: 4px; opacity: .76; }.legend-row strong { color: #355d53; font-family: Georgia, serif; font-size: 10px; text-align: right; }.legend-row small { color: #99aba6; font-family: Georgia, serif; font-size: 8.5px; text-align: right; }.legend-empty { padding: 20px 0; color: #96aaa4; font-size: 10px; line-height: 1.8; }
.trend-canvas { height: 200px; width: 100%; margin-top: 4px; }.trend-foot { display: flex; align-items: center; gap: 5px; padding-top: 6px; color: #96aaa3; font-size: 8.5px; }.pulse-dot { width: 5px; height: 5px; border-radius: 50%; background: #10b981; box-shadow: 0 0 0 3px rgba(16,185,129,.11); }
.lower-grid { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr); gap: 13px; }.topq-panel, .assets-panel { min-width: 0; padding: 15px 16px 13px; background: rgba(255,255,255,.88); }
.topq-list { margin-top: 12px; display: flex; flex-direction: column; gap: 5px; }.topq-row { display: flex; align-items: center; gap: 8px; min-height: 27px; }.topq-rank { width: 21px; flex: none; color: #9eb0aa; font-family: Georgia, serif; font-size: 9px; font-weight: 700; font-style: italic; }.topq-rank.first { color: #c78122; }.topq-text { flex: 0 1 51%; min-width: 0; color: #496961; font-size: 9.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }.topq-bar { flex: 1; height: 5px; border-radius: 4px; background: #eff5f2; overflow: hidden; }.topq-bar i { display: block; height: 100%; border-radius: 4px; background: linear-gradient(90deg, #61c8b5, #0f9181); }.topq-row:nth-child(2) .topq-bar i { background: linear-gradient(90deg, #8dcdbf, #2ca391); }.topq-row strong { flex: 0 0 19px; color: #355f54; font-family: Georgia, serif; font-size: 10px; text-align: right; }.topq-empty { padding: 25px 0; color: #96aaa4; font-size: 10px; }
.online-tag { display: inline-flex; align-items: center; gap: 5px; padding: 4px 7px; color: #277c6d; background: #e9f8f3; border: 1px solid #d4eee4; border-radius: 6px; font-size: 8px; font-weight: 700; white-space: nowrap; }.online-tag i { width: 5px; height: 5px; border-radius: 50%; background: #10b981; }
.assets-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-top: 12px; }.assets-grid div { display: flex; flex-direction: column; gap: 3px; padding: 8px 9px; background: #f6faf8; border: 1px solid #e7f0ec; border-radius: 9px; }.assets-grid span { color: #829a93; font-size: 8.5px; }.assets-grid strong { color: #1d5649; font-family: Georgia, serif; font-size: 20px; line-height: 1; letter-spacing: -.03em; }.assets-grid small { color: #9fb1ab; font-size: 7.5px; }
.service-stack { display: flex; flex-direction: column; gap: 6px; margin-top: 11px; }.stack-line { display: flex; align-items: center; gap: 5px; min-width: 0; color: #899e97; font-size: 8.5px; }.stack-line strong { color: #52766b; font-size: 8.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }.stack-dot { width: 5px; height: 5px; flex: none; border-radius: 50%; background: #1cae97; }.stack-dot.amber { background: #e7a33e; }.stack-dot.violet { background: #8d6bdc; }
.pipeline-mini { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; margin-top: 11px; padding-top: 9px; border-top: 1px solid #edf3f0; }.pipeline-mini span { padding: 3px 6px; color: #346d60; background: #eaf7f2; border-radius: 5px; font-size: 8px; font-weight: 650; }.pipeline-mini i { color: #9dbfb4; font-style: normal; font-size: 10px; }
@media (max-width: 1150px) { .kpi-grid { grid-template-columns: 1fr 1fr; }.charts-grid, .lower-grid { grid-template-columns: 1fr; }.chart-card, .topq-panel, .assets-panel { min-height: auto; } }
@media (max-width: 760px) { .dashboard-page .page-heading { align-items: flex-start; flex-direction: column; }.heading-actions { flex-wrap: wrap; }.kpi-grid { grid-template-columns: 1fr 1fr; gap: 7px; }.kpi-card { padding: 11px 12px 9px; }.kpi-value strong { font-size: 29px; }.kpi-foot { display: none; }.intent-body { height: auto; flex-direction: column; padding: 8px 0; }.donut-wrap { width: 100%; flex-basis: 190px; height: 190px; }.intent-legend { width: 100%; }.legend-row { grid-template-columns: 85px 1fr 23px 30px; }.assets-grid { grid-template-columns: 1fr 1fr; } }
</style>
