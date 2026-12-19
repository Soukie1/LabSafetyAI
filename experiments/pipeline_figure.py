"""A clean re-draw of the KG-augmented RAG pipeline for the report."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

INK = "#173b35"
MUTED = "#617d74"
TEAL = "#0f766e"


def _rounded(ax, x, y, w, h, fc="#ffffff", ec="#cfe3dc", color="#178e7a", title="", subtitle="", title_size=10.8, sub_size=7.5):
    patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.16,rounding_size=1.5", facecolor=fc, edgecolor=ec, linewidth=1.2, zorder=3)
    ax.add_patch(patch)
    ax.add_patch(FancyBboxPatch((x + 0.15, y + h - 0.95), w - 0.3, 0.78, boxstyle="round,pad=0.02,rounding_size=0.3", facecolor=color, edgecolor="none", alpha=0.92, zorder=4))
    if subtitle:
        ax.text(x + w / 2, y + h / 2 + 1.9, title, ha="center", va="center", color=INK, fontsize=title_size, fontweight="bold", zorder=5)
        ax.text(x + w / 2, y + h / 2 - 2.65, subtitle, ha="center", va="center", color=MUTED, fontsize=sub_size, linespacing=1.55, zorder=5)
    else:
        ax.text(x + w / 2, y + h / 2 + 0.2, title, ha="center", va="center", color=INK, fontsize=title_size, fontweight="bold", zorder=5)


def _arrow(ax, start, end, color=TEAL, rad=0.0, lw=1.65, ms=12, ls="-"):
    ax.add_patch(
        FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=ms, linewidth=lw, color=color, linestyle=ls,
                        connectionstyle=f"arc3,rad={rad}", zorder=6)
    )


def draw_pipeline(fig_dir: Path, bg="#f5f8f5") -> None:
    fig, ax = plt.subplots(figsize=(14.2, 6.7), dpi=190)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    ax.text(3.0, 95.5, "知识图谱增强 RAG 问答流程", color="#0b2f2c", fontsize=18.5, fontweight="bold", va="center")
    ax.text(3.0, 90.2, "先识别问题，再获取“结构化事实”与“非结构化证据”，最后在约束下生成可溯源回答", color=MUTED, fontsize=9.7, va="center")

    # Top row: question understanding.
    _rounded(ax, 2.5, 71.0, 12.5, 16.0, fc="#f5faf8", color="#708984", title="用户问题", subtitle="自然语言\n实验室安全场景", title_size=10.6, sub_size=7.8)
    _rounded(ax, 19.8, 71.0, 13.5, 16.0, fc="#fff7f2", color="#dc7a5e", title="安全护栏", subtitle="危险 / 违规请求\n越界意图检测", title_size=10.6, sub_size=7.8)
    _rounded(ax, 38.0, 71.0, 15.0, 16.0, fc="#faf6fe", color="#7b5cb5", title="意图识别", subtitle="校准 LinearSVC\n8 类问题路由", title_size=10.6, sub_size=7.8)
    _rounded(ax, 57.5, 71.0, 14.0, 16.0, fc="#f2f9fd", color="#3b8fb7", title="实体链接", subtitle="最长 Span 优先\n图谱别名消歧", title_size=10.6, sub_size=7.8)
    _arrow(ax, (15.2, 79.0), (19.6, 79.0), color=TEAL)
    _arrow(ax, (33.5, 79.0), (37.8, 79.0), color=TEAL)
    _arrow(ax, (53.2, 79.0), (57.3, 79.0), color=TEAL)

    # Refusal outlet from the guardrail.
    _rounded(ax, 4.0, 47.5, 12.4, 9.6, fc="#fff4ef", ec="#f0cfc2", color="#d8846c", title="安全拒答", title_size=9.8)
    _arrow(ax, (23.0, 70.8), (11.8, 57.5), color="#cf775d", rad=0.12, lw=1.35, ms=11, ls=(0, (4, 3)))
    ax.text(11.2, 63.0, "危险 / 越界", color="#b46751", fontsize=7.7, ha="center", va="center", rotation=29)

    # Two evidence channels.
    _rounded(ax, 20.0, 42.0, 31.0, 23.0, fc="#effbf7", color="#178e7a", title="知识图谱符号推理", subtitle="类别继承：has_hazard / requires_ppe / dispose_as …\n对称规则：incompatible_with；前向链得到 427 条闭包边\n输出：可检验的结论 + 推理链 + 证据文档编号", title_size=11.3, sub_size=8.1)
    _rounded(ax, 55.5, 42.0, 41.0, 23.0, fc="#fffaf0", color="#c08a3b", title="混合证据检索", subtitle="BM25：中文领域分词，k1=1.5，b=0.75\n字符 2–4 gram TF-IDF 余弦相似度（稀疏向量）\n加权 RRF：0.25/(60+rank_BM25) + 0.75/(60+rank_Vec)", title_size=11.3, sub_size=8.1)
    _arrow(ax, (60.5, 70.8), (36.0, 65.4), color="#178e7a", rad=-0.10, lw=1.7, ms=13)
    _arrow(ax, (68.5, 70.8), (76.0, 65.4), color="#c08a3b", rad=0.08, lw=1.7, ms=13)

    # Answer generator and final response.
    _rounded(ax, 23.5, 8.0, 54.0, 23.0, fc="#f0fbf8", color="#0b6d64", title="受约束生成器 GroundedGenerator", subtitle="优先陈述图谱核验事实；补充最相关的证据句，或由可选 LLM 在相同证据下生成\n每个结论映射 [n] 引用；证据不足 → 保守拒答；危险请求 → 安全护栏\n离线抽取式（默认、可复现）；OpenAI 兼容模型（可选，异常自动回退）", title_size=11.8, sub_size=8.0)
    _arrow(ax, (32.0, 41.8), (41.5, 31.4), color="#178e7a", rad=-0.08, lw=1.7, ms=13)
    _arrow(ax, (77.0, 41.8), (61.0, 31.4), color="#c08a3b", rad=0.08, lw=1.7, ms=13)
    ax.text(33.7, 36.2, "结构化事实 F", color="#177c6c", fontsize=8.3, fontweight="bold", ha="center", va="center", rotation=-23)
    ax.text(69.0, 36.2, "非结构化证据 C", color="#a8742e", fontsize=8.3, fontweight="bold", ha="center", va="center", rotation=23)

    _rounded(ax, 84.3, 12.0, 13.7, 15.5, fc="#effaf6", color="#0b6d64", title="回答与溯源", subtitle="结论 + [n] 引用\n推理链 · 反馈", title_size=10.0, sub_size=7.6)
    _arrow(ax, (77.8, 19.7), (84.0, 19.7), color=TEAL, lw=1.7, ms=12)
    ax.text(50, 3.0, "默认离线链路公开全部评测结果；可选 LLM 适配器仅改变生成器，不改变图谱事实与检索证据。", ha="center", va="center", color="#78928a", fontsize=8.3)
    plt.tight_layout(pad=0.3)
    fig.savefig(Path(fig_dir) / "fig_pipeline.png", bbox_inches="tight", facecolor=bg)
    plt.close(fig)
