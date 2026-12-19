"""Generate architecture diagrams and quantitative charts used in the course report."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Circle

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments" / "results"
FIG = ROOT / "docs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DengXian"]
plt.rcParams["axes.unicode_minus"] = False

BG = "#f5f8f5"
FOREST = "#0b2f2c"
TEAL = "#0f766e"
TEAL_BRIGHT = "#10b981"
INK = "#173b35"
MUTED = "#6d847d"
LINE = "#d8e6df"


def rounded(ax, x, y, w, h, fc="#ffffff", ec=LINE, lw=1.2, radius=1.4, alpha=1, z=2):
    patch = FancyBboxPatch(
        (x, y), w, h, boxstyle=f"round,pad=0.15,rounding_size={radius}", facecolor=fc,
        edgecolor=ec, linewidth=lw, alpha=alpha, zorder=z,
    )
    ax.add_patch(patch)
    return patch


def arrow(ax, start, end, color=TEAL, lw=1.6, style="-|>", rad=0.0, ms=12, ls="-", z=5, alpha=1):
    ax.add_patch(
        FancyArrowPatch(
            start, end, arrowstyle=style, mutation_scale=ms, linewidth=lw, color=color,
            connectionstyle=f"arc3,rad={rad}", linestyle=ls, zorder=z, alpha=alpha,
        )
    )


def architecture() -> None:
    fig, ax = plt.subplots(figsize=(14.2, 8.3), dpi=190)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    # Title strip
    ax.text(3.0, 96.4, "LabSafetyAI 总体架构", color=FOREST, fontsize=19, fontweight="bold", va="center")
    ax.text(3.0, 92.9, "知识图谱增强的检索生成 · 前后端分离 · 本地可复现", color=MUTED, fontsize=10.2, va="center")
    ax.text(97.0, 95.0, "v1.0.0  ·  COURSE PROJECT", color="#73988d", fontsize=8.5, ha="right", va="center")

    # Layer backplates
    for y, h in [(75.0, 14.8), (42.0, 27.5), (5.2, 29.8)]:
        rounded(ax, 2.2, y, 95.6, h, fc="#ffffff", ec="#dce9e3", lw=1.0, radius=2.0, alpha=0.63, z=1)

    # Layer labels
    def layer_label(y, h, cn, en, color):
        rounded(ax, 3.3, y + 1.4, 10.4, h - 2.8, fc=color, ec=color, lw=0.8, radius=1.5, z=3)
        ax.text(8.5, y + h / 2 + 1.5, cn, ha="center", va="center", color="white", fontsize=12.2, fontweight="bold", zorder=4)
        ax.text(8.5, y + h / 2 - 1.4, en, ha="center", va="center", color="white", fontsize=7.2, alpha=0.76, zorder=4)

    layer_label(75.0, 14.8, "交互层", "PRESENTATION", FOREST)
    layer_label(42.0, 27.5, "服务层", "FASTAPI", TEAL)
    layer_label(5.2, 29.8, "知识与模型层", "KNOWLEDGE & MODELS", "#93703b")

    # Presentation layer
    ui_cards = [
        ("安全问答", "对话 · 意图徽章 · 推理链\n证据卡片 · 引用 [n] · 反馈", "01", "#0f9181"),
        ("知识图谱", "确定性力导向布局\n类型筛选 · 闭包开关 · 节点详情", "02", "#4b8bc8"),
        ("安全知识库", "文档浏览 · 原文抽屉\n新增资料 · TXT/MD/PDF/DOCX", "03", "#a37a38"),
        ("数据看板", "意图分布 · 7 日趋势\n满意度 · 知识资产 · 运行状态", "04", "#a85a8d"),
    ]
    x0, w, gap = 15.2, 19.3, 1.0
    for i, (name, desc, num, color) in enumerate(ui_cards):
        x = x0 + i * (w + gap)
        rounded(ax, x, 77.2, w, 10.0, fc="#fcfefd", ec="#d5e7df", radius=1.5, z=3)
        ax.add_patch(FancyBboxPatch((x + 0.65, 77.85), 6.0, 8.6, boxstyle="round,pad=0.05,rounding_size=1.0", facecolor=color, edgecolor="none", alpha=0.1, zorder=3))
        ax.text(x + 1.0, 85.0, name, color=INK, fontsize=11.0, fontweight="bold", va="center", zorder=4)
        ax.text(x + w - 1.0, 85.0, num, ha="right", color=color, fontsize=8.0, fontweight="bold", va="center", zorder=4, alpha=0.8)
        ax.text(x + 1.0, 80.6, desc, color=MUTED, fontsize=7.2, va="center", linespacing=1.5, zorder=4)

    ax.text(50, 72.8, "Vue 3 · TypeScript · Vite · Element Plus · ECharts      │      HTTP / JSON", ha="center", va="center", fontsize=8.2, color="#658078")

    # Service layer: API gateway
    rounded(ax, 15.0, 44.6, 17.0, 22.0, fc="#f8fcfb", ec="#cfe4dc", radius=1.5, z=3)
    ax.text(23.5, 63.7, "REST API", ha="center", color="#225b4f", fontsize=10.5, fontweight="bold", zorder=4)
    ax.plot([16.3, 30.7], [61.7, 61.7], color="#deece6", lw=0.9, zorder=4)
    endpoints = [
        ("POST /api/ask", "问答主链路"),
        ("GET  /api/graph", "图谱与节点详情"),
        ("GET/POST /api/documents", "语料管理与上传"),
        ("POST /api/messages/{id}/feedback", ""),
        ("GET  /api/overview", "运行看板聚合"),
    ]
    for i, (path, note) in enumerate(endpoints):
        y = 58.9 - i * 3.1
        ax.text(16.3, y, path, color="#286f64", fontsize=7.0, fontweight="bold", family="Consolas", va="center", zorder=4)
        ax.text(30.0, y - 0.3, note, color=MUTED, fontsize=6.7, ha="right", va="center", zorder=4)

    # Service layer: orchestrator
    rounded(ax, 33.4, 44.6, 41.2, 22.0, fc="#fcfefd", ec="#b9dbd0", lw=1.25, radius=1.6, z=3)
    ax.text(35.0, 64.0, "问答编排器", color="#194f44", fontsize=10.4, fontweight="bold", va="center", zorder=4)
    ax.text(41.0, 64.0, "QaOrchestrator · 安全、推理与生成协同", color="#7d978f", fontsize=7.3, va="center", zorder=4)

    def chip(x, y, w, h, title, sub, color, fc):
        rounded(ax, x, y, w, h, fc=fc, ec=color, lw=0.9, radius=1.0, z=4)
        ax.text(x + w / 2, y + h * 0.63, title, ha="center", va="center", fontsize=8.1, color=INK, fontweight="bold", zorder=5)
        ax.text(x + w / 2, y + h * 0.27, sub, ha="center", va="center", fontsize=6.3, color="#6b887e", zorder=5)

    # row 1
    chip(34.8, 54.4, 8.5, 6.7, "输入护栏", "危险/越界识别", "#e17a5b", "#fff5ef")
    chip(45.4, 54.4, 8.5, 6.7, "意图识别", "校准 SVC", "#249784", "#effaf6")
    chip(56.0, 54.4, 8.5, 6.7, "实体链接", "最长 Span", "#3d91b8", "#f0f8fc")
    chip(66.6, 54.4, 7.3, 6.7, "图谱推理", "继承/对称", "#6a8a4d", "#f4f9ec")
    arrow(ax, (43.4, 57.75), (45.25, 57.75), color="#7da99d", lw=1.1, ms=8)
    arrow(ax, (54.0, 57.75), (55.85, 57.75), color="#7da99d", lw=1.1, ms=8)
    arrow(ax, (64.6, 57.75), (66.45, 57.75), color="#7da99d", lw=1.1, ms=8)

    # row 2
    chip(36.1, 46.3, 10.0, 6.3, "BM25 检索", "中文领域分词", "#d5983f", "#fff9ef")
    chip(47.6, 46.3, 9.3, 6.3, "字符向量", "2–4 gram TF-IDF", "#3d91b8", "#f0f8fc")
    chip(58.4, 46.3, 7.0, 6.3, "加权 RRF", "0.25 / 0.75", "#9b7b3e", "#fdf8eb")
    chip(66.9, 46.3, 6.9, 6.3, "受控生成", "抽取式/LLM", "#8a5ca8", "#f9f3fd")
    arrow(ax, (46.3, 49.45), (47.5, 49.45), color="#7da99d", lw=1.1, ms=8)
    arrow(ax, (57.1, 49.45), (58.3, 49.45), color="#7da99d", lw=1.1, ms=8)
    arrow(ax, (65.6, 49.45), (66.8, 49.45), color="#7da99d", lw=1.1, ms=8)
    # connect rows with arrow
    arrow(ax, (70.2, 54.35), (70.2, 52.65), color="#88aaa0", lw=1.1, ms=8)

    # Service layer: state/admin
    rounded(ax, 76.0, 44.6, 19.6, 22.0, fc="#f8fcfb", ec="#cfe4dc", radius=1.5, z=3)
    ax.text(85.8, 63.7, "状态与管理", ha="center", color="#225b4f", fontsize=10.5, fontweight="bold", zorder=4)
    ax.plot([77.2, 94.4], [61.7, 61.7], color="#deece6", lw=0.9, zorder=4)
    states = [
        ("SQLite 会话与消息", "可回溯多轮问答"),
        ("用户反馈", "赞 / 踩 · 看板聚合"),
        ("自定义资料", "即时重建双通道索引"),
        ("系统配置", "离线 / OpenAI 兼容 LLM"),
    ]
    for i, (title, note) in enumerate(states):
        y = 59.0 - i * 4.0
        ax.add_patch(Circle((78.3, y), 0.42, facecolor=TEAL_BRIGHT if i < 3 else "#e6a23c", edgecolor="none", zorder=4))
        ax.text(79.5, y + 0.45, title, color="#2f6257", fontsize=7.9, fontweight="bold", va="center", zorder=4)
        ax.text(79.5, y - 1.05, note, color=MUTED, fontsize=6.6, va="center", zorder=4)

    arrow(ax, (32.1, 55.5), (33.3, 55.5), color=TEAL, lw=1.35, ms=10)
    arrow(ax, (74.7, 55.5), (75.9, 55.5), color=TEAL, lw=1.35, ms=10)
    ax.text(50, 39.1, "检索查询 · 图推理 · 意图模型 · 受控生成        <->        文档与反馈落地", ha="center", va="center", fontsize=8.0, color="#658078")

    # Knowledge layer
    assets = [
        ("安全教育语料库", "32 份 · 64 片段\n8.1k 字 · 11 类主题", "#0f9181", "#f0fbf7"),
        ("安全知识图谱", "88 实体 · 143 显式三元组\n427 闭包边 · 284 推理新增", "#4b8bc8", "#f1f8fd"),
        ("双通道检索索引", "BM25(Okapi)\n字符 2–4gram TF-IDF", "#b58140", "#fff9ef"),
        ("意图识别模型", "校准 LinearSVC\n160 条人工标注 · 8 类", "#8a5ca8", "#f9f4fd"),
        ("受约束答案生成器", "离线抽取式（默认）\nOpenAI 兼容 LLM（可选）", "#c0657e", "#fff4f7"),
        ("本地持久化", "SQLite\n会话 · 反馈 · 自定义文档", "#708984", "#f3f8f6"),
    ]
    widths = [13.1, 14.2, 12.2, 12.0, 13.6, 12.0]
    x = 15.0
    for i, ((title, desc, color, fc), w) in enumerate(zip(assets, widths)):
        rounded(ax, x, 8.6, w, 21.2, fc=fc, ec="#d7e7e0", radius=1.4, z=3)
        ax.add_patch(FancyBboxPatch((x + 1.0, 25.6), w - 2.0, 1.5, boxstyle="round,pad=0.02,rounding_size=0.55", facecolor=color, edgecolor="none", alpha=0.85, zorder=4))
        ax.text(x + w / 2, 22.4, title, ha="center", va="center", color=INK, fontsize=9.1, fontweight="bold", zorder=4)
        ax.text(x + w / 2, 15.2, desc, ha="center", va="center", color="#58736a", fontsize=7.25, linespacing=1.75, zorder=4)
        ax.text(x + w / 2, 10.4, f"0{i+1}", ha="center", va="center", color=color, fontsize=7.5, fontweight="bold", alpha=0.55, zorder=4)
        x += w + 1.35

    plt.tight_layout(pad=0.3)
    fig.savefig(FIG / "fig_architecture.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def pipeline() -> None:
    fig, ax = plt.subplots(figsize=(14.2, 6.2), dpi=190)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    ax.text(3.0, 95.0, "知识图谱增强 RAG 问答流程", color=FOREST, fontsize=18, fontweight="bold", va="center")
    ax.text(3.0, 89.5, "先识别问题，再并行获取“结构化事实”与“非结构化证据”，最后在受约束条件下生成可溯源回答", color=MUTED, fontsize=9.6, va="center")

    def box(x, y, w, h, title, subtitle="", color=TEAL, fc="#ffffff", title_size=10.5, sub_size=8.0, tc=INK):
        rounded(ax, x, y, w, h, fc=fc, ec="#cfe3dc", lw=1.25, radius=1.6, z=3)
        ax.add_patch(FancyBboxPatch((x, y + h - 0.9), w, 0.9, boxstyle="round,pad=0.0,rounding_size=0.35", facecolor=color, edgecolor="none", alpha=0.9, zorder=4))
        ax.text(x + w / 2, y + h / 2 + (1.3 if subtitle else 0.0), title, ha="center", va="center", color=tc, fontsize=title_size, fontweight="bold", zorder=4)
        if subtitle:
            ax.text(x + w / 2, y + h / 2 - 2.3, subtitle, ha="center", va="center", color=MUTED, fontsize=sub_size, linespacing=1.55, zorder=4)

    box(2.5, 42, 11, 21, "用户问题", "自然语言\n实验室安全场景", "#708984", "#f5faf8", 10.0, 8.0)
    box(17.0, 42, 12.5, 21, "安全护栏", "危险/违规请求\n越界意图检测", "#dc7a5e", "#fff7f2", 10.5, 7.8)
    box(33.0, 42, 15.0, 21, "意图识别", "校准 LinearSVC\n8 类问题路由", "#7b5cb5", "#faf6fe", 10.5, 7.8)
    box(51.5, 42, 14.0, 21, "实体链接", "最长 Span 优先\n图谱别名消歧", "#3b8fb7", "#f2f9fd", 10.5, 7.8)

    # Branches
    box(30.0, 71.0, 29.0, 17.5, "知识图谱符号推理", "类别继承：has_hazard / requires_ppe / dispose_as …\n对称规则：incompatible_with；前向链闭包（427 条）\n输出：可检验的结论 + 推理链 + 证据文档", "#178e7a", "#effbf7", 11.0, 7.3)
    box(66.0, 71.0, 31.0, 17.5, "混合证据检索", "BM25（中文领域分词，k1=1.5, b=0.75）\n字符 2–4 gram TF-IDF 余弦（稀疏向量）\n加权 RRF：0.25/(60+rank_bm25)+0.75/(60+rank_vec)", "#c08a3b", "#fffaf0", 11.0, 7.3)
    box(30.0, 10.0, 29.0, 18.0, "结构化事实 F", "图谱结论、推导类别与证据编号\n仅在意图相关时注入（可开关的消融变量）", "#178e7a", "#effbf7", 10.5, 7.5)
    box(66.0, 10.0, 31.0, 18.0, "非结构化证据 C", "Top-k 片段 + 原文标题/小节\n每条证据分配稳定引用编号 [n]", "#c08a3b", "#fffaf0", 10.5, 7.5)
    box(36.0, 37.5, 46.5, 23.0, "受约束生成器 GroundedGenerator", "优先陈述图谱核验事实；补充与问题最相关的证据句/LLM 生成\n每个结论映射到原文引用；证据不足 → 保守拒答；危险请求 → 安全护栏\n离线抽取式（默认，可复现）或 OpenAI 兼容模型（可选，失败自动回退）", "#0b6d64", "#f0fbf8", 11.4, 7.5)
    box(85.0, 42, 12.5, 21, "回答与溯源", "结论 + [n] 引用\n推理链 · 反馈", "#0b6d64", "#effaf6", 10.2, 7.8)

    # arrows main flow
    arrow(ax, (13.7, 52.5), (16.9, 52.5), color=TEAL, lw=1.8, ms=12)
    arrow(ax, (29.6, 52.5), (32.9, 52.5), color=TEAL, lw=1.8, ms=12)
    arrow(ax, (48.1, 52.5), (51.4, 52.5), color=TEAL, lw=1.8, ms=12)
    # branch arrows
    arrow(ax, (58.5, 63.1), (51.0, 70.8), color="#178e7a", lw=1.6, ms=12, rad=-0.08)
    arrow(ax, (58.5, 63.1), (74.0, 70.8), color="#c08a3b", lw=1.6, ms=12, rad=0.08)
    arrow(ax, (44.5, 70.8), (44.5, 63.6), color="#178e7a", lw=1.5, ms=12, rad=-0.1)
    arrow(ax, (81.5, 70.8), (81.5, 63.6), color="#c08a3b", lw=1.5, ms=12, rad=0.1)
    arrow(ax, (44.5, 37.3), (44.5, 28.3), color=TEAL, lw=1.5, ms=12)
    arrow(ax, (81.5, 37.3), (81.5, 28.3), color=TEAL, lw=1.5, ms=12)
    arrow(ax, (82.6, 52.0), (84.9, 52.0), color=TEAL, lw=1.8, ms=12)
    # guardrail refuse shortcut dashed
    arrow(ax, (23.2, 41.8), (23.2, 31.5), color="#c56a53", lw=1.35, ms=11, rad=0.0, ls=(0, (4, 3)))
    arrow(ax, (23.2, 31.5), (35.7, 46.0), color="#c56a53", lw=1.35, ms=11, rad=-0.2, ls=(0, (4, 3)))
    ax.text(24.3, 33.2, "危险 / 越界 → 直接拒答", color="#b06a54", fontsize=7.7, va="center")

    ax.text(50, 3.0, "默认离线链路公开全部评测结果；可选 LLM 适配器仅改变生成器，不改变检索与图谱证据。", ha="center", va="center", color="#78928a", fontsize=8.2)
    plt.tight_layout(pad=0.3)
    fig.savefig(FIG / "fig_pipeline.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def intent_figure() -> None:
    data = json.loads((RESULTS / "intent_metrics.json").read_text(encoding="utf-8"))
    order = ["char_lr", "char_svc", "char_svc_cal", "char_nb", "word_lr"]
    names = ["字符 LR", "字符 LinearSVC", "校准 LinearSVC\n（最终）", "字符 ComplementNB", "领域分词 LR"]
    acc = [data["models"][k]["accuracy"] for k in order]
    f1 = [data["models"][k]["macro_f1"] for k in order]
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.6), gridspec_kw={"width_ratios": [1.05, 1.0]})
    fig.patch.set_facecolor(BG)
    ax = axes[0]
    ax.set_facecolor("#ffffff")
    x = np.arange(len(order))
    w = 0.35
    b1 = ax.bar(x - w / 2, acc, w, label="Accuracy", color="#0f9181", edgecolor="none")
    b2 = ax.bar(x + w / 2, f1, w, label="Macro-F1", color="#e6a950", edgecolor="none")
    for bars in (b1, b2):
        for bar in bars:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.012, f"{bar.get_height():.3f}", ha="center", va="bottom", fontsize=7.5, color="#355a51")
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=8.2, color="#31584f")
    ax.set_ylim(0, 0.9)
    ax.set_ylabel("5 折交叉验证得分", fontsize=9, color="#46685e")
    ax.set_title("意图识别模型对比（n=160）", fontsize=12.5, color=INK, fontweight="bold", loc="left", pad=12)
    ax.legend(frameon=False, fontsize=8.5, loc="upper right", ncol=2)
    ax.grid(axis="y", color="#e5eeea", lw=0.8)
    ax.set_axisbelow(True)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color("#cfdfd8")
    ax.spines["bottom"].set_color("#cfdfd8")

    ax = axes[1]
    labels_cn = ["危害", "防护", "储存", "应急", "废物", "设备", "规则", "越界"]
    cm = np.array(data["confusion_matrix"])
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("lab_teal", ["#f6fbf9", "#b9e7db", "#42a997", "#0b6158"])
    ax.imshow(cm, cmap=cmap, vmin=0, vmax=max(20, cm.max()))
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            value = cm[i, j]
            ax.text(j, i, str(value), ha="center", va="center", fontsize=8.0, color="white" if value >= 11 else "#365f55", fontweight="bold" if i == j else "normal")
    ax.set_xticks(range(8)); ax.set_yticks(range(8))
    ax.set_xticklabels(labels_cn, fontsize=8); ax.set_yticklabels(labels_cn, fontsize=8)
    ax.set_xlabel("预测类别", fontsize=9, color="#46685e", labelpad=8)
    ax.set_ylabel("真实类别", fontsize=9, color="#46685e", labelpad=8)
    ax.set_title("最终模型混淆矩阵（out-of-fold）", fontsize=12.5, color=INK, fontweight="bold", loc="left", pad=12)
    ax.set_xticks(np.arange(-.5, 8, 1), minor=True); ax.set_yticks(np.arange(-.5, 8, 1), minor=True)
    ax.grid(which="minor", color="white", lw=1.2)
    ax.tick_params(which="minor", bottom=False, left=False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    plt.tight_layout(pad=1.5)
    fig.savefig(FIG / "fig_intent_results.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def retrieval_figure() -> None:
    data = json.loads((RESULTS / "retrieval_metrics.json").read_text(encoding="utf-8"))["metrics"]
    modes = ["bm25", "vector", "hybrid"]
    names = ["BM25", "字符向量 TF-IDF", "加权混合 RRF\n（0.25 / 0.75）"]
    colors = ["#e2a24c", "#5794c6", "#0f9181"]
    metric_keys = ["recall@3", "recall@5", "hit@1", "mrr@5", "ndcg@5"]
    metric_names = ["Recall@3", "Recall@5", "Hit@1", "MRR@5", "nDCG@5"]
    fig, ax = plt.subplots(figsize=(11.2, 5.15), dpi=190)
    fig.patch.set_facecolor(BG); ax.set_facecolor("#ffffff")
    x = np.arange(len(metric_keys)); w = 0.24
    for i, mode in enumerate(modes):
        vals = [data[mode][k] for k in metric_keys]
        bars = ax.bar(x + (i - 1) * w, vals, w, label=names[i], color=colors[i], edgecolor="none")
        for bar in bars:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.0012, f"{bar.get_height():.3f}", ha="center", va="bottom", fontsize=6.8, color="#47675e")
    ax.set_xticks(x); ax.set_xticklabels(metric_names, fontsize=9, color="#31584f")
    ax.set_ylim(0.89, 1.005)
    ax.set_ylabel("文档级检索得分", fontsize=9.5, color="#46685e")
    ax.set_title("检索通道消融实验（58 道标注问题，Top-5）", fontsize=13.0, color=INK, fontweight="bold", loc="left", pad=13)
    ax.legend(frameon=False, fontsize=8.3, loc="upper right", ncol=3, bbox_to_anchor=(1.0, 1.015))
    ax.grid(axis="y", color="#e5eeea", lw=0.8); ax.set_axisbelow(True)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color("#cfdfd8"); ax.spines["bottom"].set_color("#cfdfd8")
    plt.tight_layout(pad=0.8)
    fig.savefig(FIG / "fig_retrieval_results.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def ablation_figure() -> None:
    qa = json.loads((RESULTS / "qa_metrics.json").read_text(encoding="utf-8"))
    kg, rag = qa["kg_rag"], qa["rag_only"]
    metrics = ["behavior_accuracy", "keypoint_coverage_micro", "full_keypoint_pass_rate", "citation_hit_rate"]
    names = ["行为正确率", "关键要点覆盖率", "全要点通过率", "引用命中率"]
    kgv = [kg[k] * 100 for k in metrics]
    ragv = [rag[k] * 100 for k in metrics]
    fig, ax = plt.subplots(figsize=(10.8, 5.0), dpi=190)
    fig.patch.set_facecolor(BG); ax.set_facecolor("#ffffff")
    x = np.arange(len(metrics)); w = 0.32
    b1 = ax.bar(x - w / 2, kgv, w, label="KG + Hybrid RAG（完整系统）", color="#0f9181", edgecolor="none")
    b2 = ax.bar(x + w / 2, ragv, w, label="RAG-only（去除符号推理）", color="#b7c7c1", edgecolor="none")
    for bars in (b1, b2):
        for bar in bars:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.25, f"{bar.get_height():.1f}%", ha="center", va="bottom", fontsize=8.1, color="#355a51", fontweight="bold" if bars is b1 else "normal")
    ax.set_xticks(x); ax.set_xticklabels(names, fontsize=10, color="#31584f")
    ax.set_ylim(0, 113)
    ax.set_ylabel("评测得分（%）", fontsize=9.5, color="#46685e")
    ax.set_title("端到端消融：知识图谱推理带来的增益（38 题）", fontsize=13.0, color=INK, fontweight="bold", loc="left", pad=13)
    ax.legend(frameon=False, fontsize=8.6, loc="upper right", ncol=2, bbox_to_anchor=(1.0, 1.015))
    ax.grid(axis="y", color="#e5eeea", lw=0.8); ax.set_axisbelow(True)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color("#cfdfd8"); ax.spines["bottom"].set_color("#cfdfd8")
    plt.tight_layout(pad=0.8)
    fig.savefig(FIG / "fig_qa_ablation.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    architecture()
    from pipeline_figure import draw_pipeline

    draw_pipeline(FIG, BG)
    intent_figure()
    retrieval_figure()
    ablation_figure()
    print("Generated figures in", FIG)
