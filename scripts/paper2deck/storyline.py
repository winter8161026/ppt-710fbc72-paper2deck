"""Storyline drafting and page-plan schema for paper -> deck.

The deterministic draft quotes sentences VERBATIM from the paper (never
paraphrased numbers or conclusions), maps each page to figure/table/section/page
evidence, and honours the slide-count budget. The agent may refine the draft via
a plan.json; anything the case does not provide stays missing.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .discovery import TaskSpec
from .paper import PaperRecord, _is_heading


_SENT_SPLIT = re.compile(r"(?<=[。！？!?])\s*|(?<=[;；])\s*|(?<=[.!?])\s+")
_CLAUSE_CUT = "，,、；;：:"
PHRASE_LIMIT = 110


def _sentences(text: str, n: int) -> List[str]:
    # Markdown headings are structure, not slide claims.  Strip them before
    # sentence splitting so "## Abstract" never becomes a bullet point.
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    parts = [p.strip() for p in _SENT_SPLIT.split(text.strip()) if p and p.strip()]
    out = [p for p in parts if len(p.strip()) > 6]
    return out[:n]


def _phrase(sentence: str, limit: int = PHRASE_LIMIT) -> str:
    """Shorten a verbatim sentence to a slide-sized clause WITHOUT rewording it.

    Sentences up to `limit` chars are kept whole.  Longer sentences are cut at
    the last clause boundary (，,、；;：:) before the limit and end with an
    ellipsis, so every token that remains (numbers, units, terms) is still the
    paper's own text.  The full sentence stays available in the notes/evidence.
    """
    s = sentence.strip()
    if len(s) <= limit:
        return s
    head = s[:limit]
    cut = max(head.rfind(c) for c in _CLAUSE_CUT)
    if cut < int(limit * 0.4):
        # fall back to a whitespace boundary (Latin text) or a hard cut
        ws = head.rfind(" ")
        cut = ws if ws > int(limit * 0.4) else limit - 1
    return head[:cut].rstrip("，,、；;：: ") + "…"


def _points(text: str, n: int) -> List[str]:
    """Verbatim sentences shortened to clause-level phrases for slide bodies."""
    return [_phrase(s) for s in _sentences(text, n)]


def _find_sentences(text: str, keywords: List[str], n: int) -> List[str]:
    out: List[str] = []
    for sent in _sentences(text, 1000):
        low = sent.lower()
        if any(k.lower() in low for k in keywords):
            out.append(sent)
            if len(out) >= n:
                break
    return out


# Section-name aliases: English and Chinese headings resolve to the same role.
_ALIASES = {
    "abstract": ["abstract", "摘要"],
    "introduction": ["introduction", "intro", "background", "引言", "绪论", "背景", "研究背景"],
    "method": ["method", "methods", "approach", "methodology", "material", "materials",
               "方法", "研究方法", "实验方法", "材料与方法", "材料和方法", "实验"],
    "results": ["results", "evaluation", "experiments", "结果", "实验结果", "结果与分析", "结果与讨论", "评估"],
    "discussion": ["discussion", "limitation", "limitations", "future work", "future",
                   "讨论", "局限", "局限性", "不足", "展望"],
    "conclusion": ["conclusion", "conclusions", "结论", "总结", "结论与展望", "结语"],
}
_PROBLEM_KEYS = ["problem", "however", "remains", "challenge", "question", "gap", "we propose", "we present",
                 "问题", "然而", "难以", "挑战", "局限", "不足", "本文提出", "本研究提出"]
_LIMIT_KEYS = ["limitation", "however", "future work", "cannot", "assume", "gap", "open problem",
               "局限", "不足", "然而", "未来", "尚未", "难以", "有待"]


def _section_ht(paper: PaperRecord, names: List[str]) -> Optional[tuple]:
    """Return (heading, text) of the first section whose heading matches a name."""
    for sec in paper.sections:
        low = sec.heading.lower()
        if any(n.lower() in low for n in names):
            text = sec.text
            lines = text.splitlines()
            # Drop the heading line itself (works for Markdown and plain-text
            # headings such as "1 Introduction" / "Abstract" / "一、引言").
            if lines and _is_heading(lines[0]):
                text = "\n".join(lines[1:])
            return sec.heading, text.strip()
    return None


def _section(paper: PaperRecord, names: List[str]) -> Optional[str]:
    ht = _section_ht(paper, names)
    return ht[1] if ht else None


def _short_caption(caption: str, n: int = 90) -> str:
    c = caption.strip()
    return c if len(c) <= n else c[: n - 1].rstrip() + "…"


def _evidence(paper: PaperRecord, kind: str, item) -> Dict[str, str]:
    ev = {"type": kind, "ref": item.label}
    if item.section:
        ev["section"] = item.section
    if item.page:
        ev["page"] = "p.%d" % item.page
    if item.caption:
        ev["detail"] = _short_caption(item.caption, 140)
    return ev


def _notes(title: str, evidence: List[Dict[str, str]], kind: str) -> str:
    refs = "; ".join(e.get("ref", "") for e in evidence if e.get("ref"))
    return (
        "讲解提示：先讲本页主张，再指出 %s 的关键坐标/单位与样本量；"
        "如被追问，补充其所在章节的限定条件。不要照读页面文字。" % (refs or "对应证据")
    )


def _experiment_slides(paper: PaperRecord, budget: int) -> List[Dict[str, Any]]:
    """Experiment papers: method + one slide per figure/table (current default).

    The result-page budget counts only figure/table pages; the method slide is
    a fixed role and never displaces a result slide.
    """
    slides: List[Dict[str, Any]] = []
    meth = _section_ht(paper, _ALIASES["method"])
    if meth:
        slides.append({
            "kind": "method",
            "title": meth[0] if not meth[0].lower().startswith(("method", "methods", "approach")) else "方法",
            "points": _points(meth[1], 3),
            "notes": "强调方法的可复现要点与关键参数；不逐行读步骤。",
            "evidence": [{"type": "section", "ref": meth[0]}],
        })
    result_slides: List[Dict[str, Any]] = []
    for fig in paper.figures:
        if len(result_slides) >= max(1, budget - 3):
            break
        ev = _evidence(paper, "figure", fig)
        result_slides.append({
            "kind": "result",
            "title": fig.label + (("：" + _short_caption(fig.caption, 60)) if fig.caption else ""),
            "points": [fig.caption] if fig.caption else ["（无图注）"],
            "notes": _notes(fig.label, [ev], "result"),
            "evidence": [ev],
            "figure_refs": [fig.label],
        })
    for tab in paper.tables:
        if len(result_slides) >= max(1, budget - 3):
            break
        ev = _evidence(paper, "table", tab)
        result_slides.append({
            "kind": "result",
            "title": tab.label + (("：" + _short_caption(tab.caption, 60)) if tab.caption else ""),
            "points": [tab.caption] if tab.caption else ["（无表注）"],
            "notes": _notes(tab.label, [ev], "result"),
            "evidence": [ev],
            "figure_refs": [tab.label],
        })
    slides.extend(result_slides)
    return slides


def _review_slides(paper: PaperRecord, budget: int) -> List[Dict[str, Any]]:
    """Review/survey papers: one slide per body dimension (no result figures)."""
    skip = {"abstract", "introduction", "background", "related work", "references",
            "conclusion", "conclusions", "discussion", "future work", "limitation",
            "limitations", "appendix",
            "摘要", "引言", "绪论", "背景", "相关工作", "研究现状", "参考文献", "结论", "总结",
            "讨论", "局限", "局限性", "展望", "结语", "结论与展望"}
    slides: List[Dict[str, Any]] = []
    for sec in paper.sections:
        if len(slides) >= max(1, budget - 3):
            break
        if sec.heading.lower() in skip or len(sec.text) < 80:
            continue
        pts = _points(sec.text, 3)
        if not pts:
            continue
        slides.append({
            "kind": "review",
            "title": sec.heading,
            "points": pts,
            "notes": "综述页：讲清该维度的代表性工作与关键结论，指出共识与分歧，落到对本文问题的启示。",
            "evidence": [{"type": "section", "ref": sec.heading}],
        })
    return slides


def _theory_slides(paper: PaperRecord, budget: int) -> List[Dict[str, Any]]:
    """Theory papers: setup -> main result -> implications (no empirical results)."""
    slides: List[Dict[str, Any]] = []
    setup = _section_ht(paper, ["definition", "definitions", "preliminar", "setup", "notation",
                                "assumption", "problem", "formulation", "model", "framework",
                                "定义", "设定", "记号", "假设", "问题", "模型", "框架", "预备"])
    if setup:
        slides.append({
            "kind": "method",
            "title": "问题设定与记号",
            "points": _points(setup[1], 3),
            "notes": "先给形式化设定与关键假设，说明符号含义；不必逐条念定义。",
            "evidence": [{"type": "section", "ref": setup[0]}],
        })
    main = _section_ht(paper, ["theorem", "main result", "derivation", "proof", "analysis",
                               "result", "construction", "algorithm", "method", "approach",
                               "proposition", "lemma", "定理", "主要结果", "推导", "证明", "算法", "分析"])
    if main:
        slides.append({
            "kind": "result",
            "title": "主要结果",
            "points": _points(main[1], 3),
            "notes": "陈述定理/结论及其成立条件，指出证明或构造的关键一步。",
            "evidence": [{"type": "section", "ref": main[0]}],
        })
    impl = _section_ht(paper, ["implication", "implications", "application", "applications",
                               "example", "examples", "corollar", "discussion",
                               "推论", "应用", "含义", "实例", "讨论"])
    if impl:
        slides.append({
            "kind": "discussion",
            "title": "推论与含义",
            "points": _points(impl[1], 2),
            "notes": "说明结果的含义、适用边界与可推广性。",
            "evidence": [{"type": "section", "ref": impl[0]}],
        })
    return slides


def draft_plan(paper: PaperRecord, task: TaskSpec) -> Dict[str, Any]:
    limit = task.slide_limit or 12
    slides: List[Dict[str, Any]] = []

    # 1. Title slide
    slides.append({
        "kind": "title",
        "title": paper.title or "学术汇报",
        "subtitle": "面向 %s" % task.audience + ("，约 %d 分钟" % task.time_minutes if task.time_minutes else ""),
        "points": [],
        "notes": "开场：一句话说明研究问题与结论，控制在 30 秒内。",
        "evidence": [],
    })

    budget = limit - 2  # reserve conclusion + (optionally) limitations

    # 2. Problem / motivation (introduction preferred over the abstract)
    intro_ht = _section_ht(paper, _ALIASES["introduction"]) or _section_ht(paper, _ALIASES["abstract"])
    intro = intro_ht[1] if intro_ht else paper.full_text
    problem = _find_sentences(intro, _PROBLEM_KEYS, 2)
    if not problem:
        problem = _sentences(intro, 2)
    slides.append({
        "kind": "problem",
        "title": "研究问题与动机",
        "points": [_phrase(p) for p in problem] or ["（论文未提供可提取的问题陈述）"],
        "notes": "过渡：从领域背景过渡到本文要解决的具体问题。",
        "evidence": [{"type": "section", "ref": intro_ht[0] if intro_ht else "Introduction/Abstract"}],
    })

    # 3. Body: branch by paper type (review / theory / experiment-mixed)
    if paper.paper_type == "review":
        slides.extend(_review_slides(paper, budget))
    elif paper.paper_type == "theory":
        slides.extend(_theory_slides(paper, budget))
    else:
        slides.extend(_experiment_slides(paper, budget))

    # 4. Limitations / gaps (if room)
    disc_ht = _section_ht(paper, _ALIASES["discussion"] + ["conclusion", "conclusions", "结论", "总结"])
    if disc_ht:
        limits = _find_sentences(disc_ht[1], _LIMIT_KEYS, 2)
        if limits:
            slides.append({
                "kind": "discussion",
                "title": "讨论与局限" if paper.paper_type != "review" else "开放问题与不足",
                "points": [_phrase(p) for p in limits],
                "notes": "诚实说明边界；被问及时给出可改进方向，不夸大。",
                "evidence": [{"type": "section", "ref": disc_ht[0]}],
            })

    # 5. Conclusion
    concl_ht = _section_ht(paper, _ALIASES["conclusion"]) or _section_ht(paper, _ALIASES["abstract"])
    concl_sents = _sentences(concl_ht[1], 2) if concl_ht else []
    if not concl_sents:
        concl_sents = _sentences(paper.full_text[-2000:], 1) if paper.full_text else []
    slides.append({
        "kind": "conclusion",
        "title": "结论" if paper.paper_type != "review" else "结论与展望",
        "points": [_phrase(p) for p in concl_sents] or ["（论文未提供可提取的结论）"],
        "notes": "收束：回到研究问题，给出本文贡献与可行动结论。",
        "evidence": [{"type": "section", "ref": concl_ht[0] if concl_ht else "Conclusion"}],
    })

    # enforce hard slide limit
    if limit and len(slides) > limit:
        # Trim supporting pages first; keep the title and final conclusion so a
        # tight slide budget never deletes the take-home message.
        while len(slides) > limit:
            removed = False
            for kind in ("result", "review", "discussion", "method", "problem", "content"):
                idx = next((i for i in range(len(slides) - 2, 0, -1)
                            if slides[i].get("kind") == kind), None)
                if idx is not None:
                    slides.pop(idx)
                    removed = True
                    break
            if not removed:
                if len(slides) > 2:
                    slides.pop(1)
                else:
                    slides = slides[:limit]
                    break

    return {
        "title": paper.title or "学术汇报",
        "case_id": task.case_id,
        "audience": task.audience,
        "time_minutes": task.time_minutes,
        "slide_limit": limit,
        "paper_type": paper.paper_type,
        "slides": slides,
    }


def normalize_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Fill defaults so downstream generation is safe."""
    out = dict(plan)
    out.setdefault("title", "")
    out.setdefault("slides", [])
    norm = []
    for i, s in enumerate(out["slides"]):
        if not isinstance(s, dict):
            continue
        ns = dict(s)
        ns.setdefault("kind", "content")
        ns.setdefault("title", "Slide %d" % (i + 1))
        ns.setdefault("points", [])
        ns.setdefault("notes", "")
        ns.setdefault("evidence", [])
        ns.setdefault("subtitle", None)
        if not isinstance(ns["points"], list):
            ns["points"] = [str(ns["points"])]
        norm.append(ns)
    out["slides"] = norm
    return out
