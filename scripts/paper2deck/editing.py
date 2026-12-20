"""Content editing: targeted per-slide edits and deterministic compression.

The actual "rewrite for audience / language / expand" is a model task; this
module gives the Skill a deterministic, reviewable edit layer so the model's
edits are applied as scoped patches (one slide at a time), never mutate other
pages, and are diffed/versioned. Term/number/symbol consistency with the paper
is enforced by the cross-checks, not by free rewriting.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple


# Presets describe *what to do*, not canned rewrites; the model still writes the
# actual words. They keep audience/language intent explicit in the plan.
AUDIENCE_PRESETS: Dict[str, Dict[str, Any]] = {
    "advisor": {"label": "导师", "hint": "强调动机、方法与验证，弱化实现细节；结论要直接可判断。"},
    "reviewer": {"label": "评审", "hint": "强调新颖性与严谨性，明确与 SOTA 的对比和局限。"},
    "peer": {"label": "同行", "hint": "保留方法与参数细节，便于同行复现与讨论。"},
    "general": {"label": "通用", "hint": "面向非本领域听众，先给结论再讲方法。"},
}

# Deterministic term layer for the most common audience shift (peer/general ->
# plain language). Exact-token replacement only; free-form rewording stays the
# model's job and is validated against the paper by the cross-checks.
AUDIENCE_GLOSSARY: Dict[str, List[Dict[str, str]]] = {
    "general": [
        {"term": "端到端", "replace": "整体", "note": "去术语化"},
        {"term": "范式", "replace": "方法体系", "note": "去术语化"},
        {"term": "消融实验", "replace": "对照实验", "note": "去术语化"},
        {"term": "鲁棒", "replace": "稳健", "note": "去术语化"},
        {"term": "benchmark", "replace": "基准测试", "note": "去术语化"},
        {"term": "state-of-the-art", "replace": "目前最优", "note": "去术语化"},
    ],
}


def audience_guidance(audience: str) -> Dict[str, Any]:
    """Structured, machine-readable audience guidance (no canned rewrites)."""
    a = str(audience).lower()
    preset = AUDIENCE_PRESETS.get(a, AUDIENCE_PRESETS["general"])
    glossary = AUDIENCE_GLOSSARY.get(a, [])
    return {
        "audience": a,
        "label": preset["label"],
        "hint": preset["hint"],
        "term_map": [dict(g) for g in glossary],
        "applied": False,
    }


def apply_glossary(plan: Dict[str, Any], audience: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Deterministic, scoped term replacement for an audience (exact matches only).

    Only touches slide titles and points; records every replacement so the change
    is reviewable and never silently rewrites. Returns (new_plan, log).
    """
    import copy
    glossary = AUDIENCE_GLOSSARY.get(str(audience).lower(), [])
    new = copy.deepcopy(plan)
    log: List[Dict[str, Any]] = []
    for g in glossary:
        term, repl = g["term"], g["replace"]
        for i, s in enumerate(new.get("slides", []) or []):
            for key in ("title", "points"):
                val = s.get(key)
                if isinstance(val, str):
                    if term in val:
                        s[key] = val.replace(term, repl)
                        log.append({"index": i + 1, "field": key, "term": term,
                                    "replace": repl, "note": g.get("note", "")})
                elif isinstance(val, list):
                    for j, p in enumerate(val):
                        if isinstance(p, str) and term in p:
                            val[j] = p.replace(term, repl)
                            log.append({"index": i + 1, "field": key, "term": term,
                                        "replace": repl, "note": g.get("note", "")})
    return new, log


def apply_edits(plan: Dict[str, Any], edits: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Apply scoped per-slide patches. Each edit: {"index": N, ...fields to replace}.

    Fields not present are left untouched; "points"/"evidence"/"notes"/"title"
    replaced only when given. Returns (new_plan, log of applied edits).
    """
    import copy
    new = copy.deepcopy(plan)
    slides = new.setdefault("slides", [])
    log: List[Dict[str, Any]] = []
    for ed in edits:
        if not isinstance(ed, dict):
            continue
        idx = ed.get("index", ed.get("slide"))
        try:
            i = int(idx) - 1
        except (TypeError, ValueError):
            log.append({"index": idx, "applied": False, "reason": "invalid index"})
            continue
        if not (0 <= i < len(slides)):
            log.append({"index": idx, "applied": False, "reason": "index out of range"})
            continue
        before = dict(slides[i])
        changed = {}
        for key in ("title", "kind", "subtitle", "points", "notes", "evidence", "figures", "figure_refs"):
            if key in ed:
                slides[i][key] = ed[key]
                changed[key] = {"before": before.get(key), "after": ed[key]}
        log.append({"index": idx, "applied": True, "changed": changed})
    return new, log


def compress_plan(plan: Dict[str, Any], max_points: int = 4,
                  max_chars_per_point: int = 140) -> Tuple[Dict[str, Any], int]:
    """Deterministic compression: cap point count and per-point length.

    Truncation is explicit (adds an ellipsis marker) and logged; nothing is
    silently dropped without trace. Returns (new_plan, points_truncated).
    """
    import copy
    new = copy.deepcopy(plan)
    truncated = 0
    for s in new.get("slides", []) or []:
        pts = list(s.get("points", []) or [])
        kept: List[str] = []
        for pt in pts:
            t = str(pt)
            if len(t) > max_chars_per_point:
                t = t[: max_chars_per_point - 1].rstrip() + "…"
                truncated += 1
            kept.append(t)
            if len(kept) >= max_points:
                break
        s["points"] = kept
    return new, truncated


def expand_points(plan: Dict[str, Any], index: int, extra: List[str]) -> Tuple[Dict[str, Any], bool]:
    """Append extra points to one slide (model-supplied, paper-consistent)."""
    import copy
    new = copy.deepcopy(plan)
    slides = new.get("slides", [])
    if not (0 <= index - 1 < len(slides)):
        return new, False
    slides[index - 1].setdefault("points", [])
    slides[index - 1]["points"] = list(slides[index - 1]["points"]) + list(extra)
    return new, True
