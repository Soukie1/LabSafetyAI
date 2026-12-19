# LabSafetyAI · 高校实验室安全智能问答系统

> 2026 秋《人工智能》选修课期末课程论文与系统实现（选题一）  
> **知识图谱 + 混合检索增强生成（RAG）+ 可追溯引用 + 全栈实现**

> 按作者要求：**当前没有执行任何 Git 初始化、远程添加或 GitHub 上传操作**，全部源代码、实验数据与报告仅保存在本地。

![安全问答界面](docs/figures/fig_ui_qa.png)

## 1. 项目简介

LabSafetyAI 面向高校实验室安全教育，回答化学品危害、个体防护、储存相容性、应急处置、废物处置、设备操作与通用规则等问题。系统默认完全离线运行，不需要 GPU 或云端大模型 API，所有结论都尽量给出知识图谱推理链或可回查的原文引用。

| 项目 | 数据 |
|---|---|
| 安全教育语料 | 32 份文档 / 64 个语义片段 / 约 8100 字 |
| 领域知识图谱 | 88 个实体、143 条显式三元组、10 类语义关系 |
| 前向链闭包 | 427 条事实边（新增 284 条推理边） |
| 意图分类数据 | 160 条人工标注问句、8 类意图（每类 20 条） |
| 最终意图模型 | 字符 1–4gram TF-IDF + Sigmoid 校准 LinearSVC，5 折准确率 71.25%、Macro-F1 71.45% |
| 检索消融（58 题） | Recall@5：BM25 96.55%、字符向量 97.41%、加权 RRF 97.41% |
| 端到端评测（38 题） | 完整 KG+RAG 关键要点覆盖/行为/引用 100%，RAG-only 为 73.86%/86.84%/83.33% |

> 评测集与关键要点匹配规则均由课程作者自建，规模小，结果仅用于课程内方法对比，不代表真实场景的普遍性能；详见报告第五章。

## 2. 核心特性

- **领域知识图谱与显式推理**：8 类实体、10 类关系；类别继承、对称规则、传递与前向链闭包；回答展示“为什么”及继承/推理标记。
- **意图路由**：危害、防护、储存、应急、废物、设备、规则、越界 8 类；提供置信度并在前端展示。
- **双通道混合检索**：Jieba 领域分词 BM25 + 字符 2–4gram TF-IDF 余弦，加权 RRF（0.25/0.75，k=60），支持口语查询改写。
- **受约束生成**：默认抽取式生成；可选 OpenAI 兼容 LLM 适配（`LABSAFETY_LLM_MODE=openai_compatible`），调用失败自动回退离线。
- **安全护栏**：危险/越界请求拒答；证据不足时保守拒答；每条回答有 `[n]` 引用、来源卡片与免责声明。
- **全流程知识库管理**：查看原文、分类筛选、搜索、粘贴新增、上传 `.txt/.md/.pdf/.docx`、删除补充资料并即时重建索引。
- **知识图谱探索器**：确定性力导向布局、类型筛选、实体搜索、节点详情、1-hop 邻域聚焦、推理闭包开关。
- **可观测看板**：问答量、平均响应、覆盖率、满意度、意图分布、7 日趋势、高频问题与知识资产统计。
- **完整可复现产物**：训练/实验/种子/截图脚本，JSON 指标与逐题明细，14 个 pytest 自动化测试，25 页课程论文 DOCX/PDF。

## 3. 界面预览

| 安全问答：图谱推理 + 引用 | 知识图谱：可解释关系 |
|---|---|
| ![问答](docs/figures/fig_ui_qa.png) | ![图谱](docs/figures/fig_ui_graph.png) |
| **知识库管理** | **运行数据看板（演示数据）** |
| ![知识库](docs/figures/fig_ui_documents.png) | ![看板](docs/figures/fig_ui_dashboard.png) |

更多图见 [docs/figures](docs/figures/)，包括首页、原文阅读抽屉、推理闭包开启视图、架构图、流程图与实验结果图。

## 4. 目录结构

```text
LabSafetyAI/
├── backend/
│   ├── app/                 # FastAPI 服务与 AI 模块
│   │   ├── main.py          # REST API + 前端静态托管
│   │   ├── qa.py            # 问答编排、证据门控、AppRuntime
│   │   ├── graph.py         # 知识图谱加载、闭包推理、实体链接
│   │   ├── retriever.py     # 分词、查询改写、BM25、TF-IDF、加权 RRF
│   │   ├── intent.py        # 意图数据加载、模型构建/预测
│   │   ├── generator.py     # 引用注册表、受约束抽取式生成、可选 LLM
│   │   ├── corpus.py        # 语料与自定义文档切分
│   │   ├── database.py      # SQLite 会话/反馈/自定义文档/统计
│   │   └── config.py
│   ├── data/                # corpus.json、graph.json、意图/评测标注、快捷问题
│   ├── artifacts/           # intent_model.joblib、演示数据库 labsafety.db
│   ├── scripts/             # 训练、实验、演示数据种子
│   └── tests/               # pytest 服务与 API 测试
├── frontend/                # Vue 3 + TypeScript + Vite + Element Plus + ECharts
│   ├── src/views/           # ChatView / GraphView / DocumentsView / DashboardView
│   ├── src/api.ts           # 类型化 REST 客户端
│   ├── src/styles.css
│   ├── dist/                # 最终生产构建（由 FastAPI 托管）
│   └── package.json
├── experiments/
│   ├── results/             # intent_metrics、retrieval_metrics、qa_metrics 等原始结果
│   ├── generate_figures.py  # 架构/流程/统计图
│   ├── pipeline_figure.py
│   ├── capture_screenshots.py
│   └── build_report.py      # 基于官方模板与真实指标生成报告
├── docs/figures/            # 所有报告图与界面截图
├── report/                  # 论文 DOCX / PDF
├── requirements.txt         # Python 依赖（AI、后台、评测、报告）
├── pytest.ini
└── .gitignore
```

## 5. 快速运行

### 5.1 环境

- Windows 11（同样适用于 Linux/macOS，命令自行替换）
- Python 3.12；Node.js 20+（仅重新构建前端时需要）；无需 GPU
- 浏览器：Microsoft Edge / Chrome（仅截图脚本使用 Playwright 的 `channel="msedge"`）

### 5.2 安装依赖并启动（生产构建已包含在 `frontend/dist`）

PowerShell：

```powershell
cd LabSafetyAI
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

浏览器访问：

- 应用首页：<http://127.0.0.1:8000>
- Swagger API 文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/health>

> 首次启动时，如果 `backend/artifacts/intent_model.joblib` 缺失，系统会自动从 `backend/data/intent_dataset.json` 重新训练；如果要恢复干净的演示数据库，运行 `python backend/scripts/seed_demo.py`。

### 5.3 前端开发模式（可选）

后台保持 8000 端口运行，另开终端：

```powershell
cd LabSafetyAI\frontend
npm install
npm run dev
```

访问 <http://127.0.0.1:5173>；Vite 已将 `/api` 代理到 8000。生产构建：`npm run build`。

### 5.4 测试

```powershell
cd LabSafetyAI
python -m pytest
```

覆盖：图谱闭包与推理、实体链接、意图预测、问答引用、拒答/证据不足、反馈持久化、动态文档索引重建、主要 REST API 与上传校验。交付时结果：**14 passed**。

### 5.5 复现实验与报告

```powershell
cd LabSafetyAI
python backend/scripts/train_intent.py      # 5 折意图评测 + 重训最终模型
python backend/scripts/run_experiments.py   # 检索消融 + 端到端消融，写 experiments/results
python backend/scripts/seed_demo.py         # 重建界面演示数据库（可选；会清空原演示会话）
python experiments/generate_figures.py      # 重新生成架构/流程/统计图
python experiments/build_report.py          # 重新生成报告 DOCX（需课程模板路径存在）
```

截图复现需启动后台并保持演示数据库已种子化，然后：`python experiments/capture_screenshots.py`。PDF 可用 Word/WPS 另存，或用 LibreOffice 转换。论文数据仅取自 `experiments/results/summary.json` 等离线实验结果；看板截图使用的是 `seed_demo.py` 生成的**演示运行数据**，不是评测结果。

## 6. 主要 REST API

| 方法 / 路径 | 说明 |
|---|---|
| `POST /api/ask` | 问答主入口：`{question, conversation_id?, top_k?}` → 回答、意图、实体、推理链、引用来源、耗时 |
| `GET /api/conversations` / `GET /api/conversations/{id}` | 会话列表 / 历史消息 |
| `DELETE /api/conversations/{id}` | 删除会话 |
| `POST /api/messages/{id}/feedback` | 反馈：`{rating: 1 | -1 | 0}` |
| `GET /api/graph?include_derived=true|false` | 基础/闭包知识图谱 |
| `GET /api/graph/nodes/{id}` | 节点详情、出边/入边及证据 |
| `GET/POST /api/documents` | 列出 / 新增粘贴文本 |
| `POST /api/documents/upload` | 上传 `.txt/.md/.pdf/.docx` 并解析 |
| `DELETE /api/documents/{id}` | 删除补充资料（内置资料受保护） |
| `GET /api/overview`、`/api/system`、`/api/quick-questions` | 看板、运行模式、快捷问题 |

## 7. 可选 LLM 配置

默认 `LABSAFETY_LLM_MODE=offline`。如需 DeepSeek 等 OpenAI 兼容服务（会向服务商发送问题、图谱事实与检索片段，请自行确认数据合规）：

```powershell
$env:LABSAFETY_LLM_MODE="openai_compatible"
$env:LABSAFETY_LLM_BASE_URL="https://api.deepseek.com/v1"
$env:LABSAFETY_LLM_MODEL="deepseek-chat"
$env:LABSAFETY_LLM_API_KEY="你的密钥"
```

重启后台即可。所有课程报告里的量化结果均来自离线模式；可选 LLM 模式未纳入实验结论。

## 8. 安全与诚实使用声明

1. 本项目是课程教学原型，**不是官方制度库、不是医疗器械/安全认证产品**；实际实验必须以学校制度、实验 SOP、教师指导与化学品 SDS 为准。
2. 语料与知识图谱为自建教学资料，参考公开实验室安全通用知识整理，并非学校正式制度条文。
3. 系统宁可拒答或返回“证据不足”，也不应被当作对未覆盖问题的安全保证；“未发现禁配规则”不等于可以混存。
4. 默认无登录/权限/限流设计，不应直接部署到公网处理真实用户数据；新增资料与反馈接口在生产使用前应加鉴权与审计。
5. 评测为作者自建小样本、自动要点匹配，结果仅用于课程内方法比较。界面演示数据库由脚本生成，仅用于展示。

## 9. 报告与提交信息

- 最终课程论文：`report/学号_姓名_基于知识图谱与检索增强生成的高校实验室安全智能问答系统.docx`
- 同内容 PDF：同目录 `.pdf`（25 页，9 幅图、9 张表、17 条参考文献、附录 A）
- 封面中的**专业、姓名、学号**因未提供个人信息而保留“（请填写）”；填好后按学校要求重命名为 `学号_姓名_论文名.doc（PDF）` 提交。指导教师已按模板保留为“王美华 副教授”；Github 网址栏按作者要求写明“暂未上传（完整源代码随报告本地提交）”。
- 当前未执行任何 Git 推送/上传；后续如需上传，可先在 `LabSafetyAI` 内初始化 Git 仓库，并确保 `.gitignore` 排除依赖、数据库与本地环境。
