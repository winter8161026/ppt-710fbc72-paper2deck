"""Baseline comparison (base-vs-skill evidence).

A reproducible stand-in for "an Agent without this Skill": from the same paper
(or starting deck) build a deck the plain way -- paragraphs grouped into pages,
first line as the title, no storyline, no evidence, no speaker notes, no figure
files -- and measure it with the *same* metrics as the Skill's deck
(`contract.compute_quality`, `format.audit`).  When python-pptx is installed a
second baseline is built with the standard template approach
(`Presentation(template).slide_layouts[1]`, title + bullets), which is how most
quick scripts and base Agents reuse a PPTX template.

The baselines are proxies, not the platform's base Agent; `baseline_comparison.json`
says so explicitly and records every number so a reviewer can re-run it.
"""
from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Optional

from . import deck as deck_mod
from . import format as format_mod
from .contract import compute_quality


def _paragraphs(text: str) -> List[str]:
    out: List[str] = []
    for chunk in text.split("\n"):
        chunk = chunk.strip()
        if not chunk or chunk.startswith("#"):
            continue
        out.append(chunk)
    # merge very short lines (pdftotext wraps) up to ~400 chars per paragraph
    merged: List[str] = []
    for p in out:
        if merged and len(merged[-1]) < 400 and not merged[-1].endswith((".", "。", "!", "?", "！", "？")):
            merged[-1] = merged[-1] + " " + p
        else:
            merged.append(p)
    return merged


def baseline_plan(text: str, title: str, slide_limit: Optional[int] = None,
                  source_slides: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Paragraph-splitting pages: first sentence of a group as title, the group as bullets."""
    slides: List[Dict[str, Any]] = [{"kind": "title", "title": title or "论文汇报", "subtitle": "",
                                     "points": [], "notes": "", "evidence": []}]
    if source_slides:
        for s in source_slides:
            body = [str(x) for x in (s.get("body") or []) if str(x).strip()]
            slides.append({"kind": "content", "title": (s.get("title") or (body[0][:40] if body else "第 %d 页" % s.get("index", 0))),
                           "points": body[:6], "notes": "", "evidence": []})
    else:
        paras = _paragraphs(text)
        groups: List[List[str]] = []
        cur: List[str] = []
        size = 0
        for p in paras:
            cur.append(p)
            size += len(p)
            if size >= 420 or len(cur) >= 3:
                groups.append(cur)
                cur, size = [], 0
        if cur:
            groups.append(cur)
        for g in groups:
            first = g[0]
            cut = max(first.find(". "), first.find("。"))
            head = first[:cut + 1].strip() if 0 < cut < 60 else first[:40].strip()
            slides.append({"kind": "content", "title": head or "内容", "points": g[:4], "notes": "", "evidence": []})
    if slide_limit and len(slides) > int(slide_limit):
        slides = slides[:int(slide_limit)]
    return {"title": title, "slides": slides, "content_source": "baseline"}


def python_pptx_baseline(plan: Dict[str, Any], out_path: str, template_path: Optional[str] = None) -> Dict[str, Any]:
    """Build the baseline with python-pptx and the template's stock layouts (the common
    quick-script approach).  Returns {"ok": bool, ...}; never required."""
    try:
        from pptx import Presentation  # type: ignore
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": "python-pptx not importable: %s" % exc}
    try:
        prs = Presentation(template_path) if template_path and os.path.isfile(template_path) else Presentation()
        # drop the template's own slides (python-pptx has no API for this; do it via the id list)
        sldIdLst = prs.slides._sldIdLst  # type: ignore[attr-defined]
        for sldId in list(sldIdLst):
            rId = sldId.rId
            prs.part.drop_rel(rId)
            sldIdLst.remove(sldId)
        layouts = list(prs.slide_layouts)
        title_layout = next((l for l in layouts if "title slide" in l.name.lower() or "标题幻灯片" in l.name), layouts[0] if layouts else None)
        content_layout = next((l for l in layouts if "title and content" in l.name.lower() or "标题和内容" in l.name), layouts[1] if len(layouts) > 1 else title_layout)
        for i, s in enumerate(plan.get("slides", [])):
            layout = title_layout if (i == 0 and s.get("kind") == "title") else content_layout
            if layout is None:
                break
            slide = prs.slides.add_slide(layout)
            title = slide.shapes.title
            if title is not None and s.get("title"):
                title.text = str(s.get("title"))
            body = None
            for sh in slide.placeholders:
                if sh != title and sh.placeholder_format.idx != 0:
                    body = sh
                    break
            if body is not None and hasattr(body, "text_frame"):
                tf = body.text_frame
                tf.text = ""
                for j, pt in enumerate(s.get("points", []) or []):
                    p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
                    p.text = str(pt)
                    p.level = 0
        prs.save(out_path)
        return {"ok": True, "path": out_path, "slides": len(prs.slides),
                "layouts": [title_layout.name if title_layout else None, content_layout.name if content_layout else None]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": "python-pptx baseline failed: %s" % exc}


def _measure(plan: Dict[str, Any], deck_path: str, deck_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    info = deck_info or {"mode": "from-scratch", "slides": len(plan.get("slides", [])), "template": None}
    try:
        fa = format_mod.audit(plan, info, deck_path)
    except Exception as exc:  # noqa: BLE001
        fa = {"overflow": {"per_page": []}, "error": str(exc)}
    q = compute_quality(plan, {}, fa)
    q["pages_with_overflow_risk"] = sum(1 for r in (fa.get("overflow") or {}).get("per_page", []) or []
                                        if r.get("body_overflow_risk") or r.get("title_overflow_risk"))
    return q


def compare(skill_plan: Dict[str, Any], skill_deck: str, text: str, title: str,
            out_dir: str, template_path: Optional[str] = None,
            source_slides: Optional[List[Dict[str, Any]]] = None,
            skill_seconds: Optional[float] = None) -> Dict[str, Any]:
    """Build the baselines next to the Skill deck and measure both with the same metrics."""
    base_dir = os.path.join(out_dir, "baseline")
    os.makedirs(base_dir, exist_ok=True)
    limit = skill_plan.get("slide_limit")
    bplan = baseline_plan(text, title, limit, source_slides)
    t0 = time.time()
    bdeck = os.path.join(base_dir, "baseline_paragraphs.pptx")
    binfo = deck_mod.build_deck(bplan, bdeck, template_path=template_path)
    b_seconds = round(time.time() - t0, 2)
    result: Dict[str, Any] = {
        "note": "Baselines are reproducible proxies for an Agent without this Skill (same input, same metrics); "
                "they are not the platform's base Agent and not an official comparison.",
        "input": {"template": bool(template_path), "content_source": skill_plan.get("content_source", "paper")},
        "skill": _measure(skill_plan, skill_deck),
        "baseline_paragraph_split": dict(_measure(bplan, bdeck), build_seconds=b_seconds,
                                          slides=binfo.get("slides"), mode=binfo.get("mode")),
    }
    if skill_seconds is not None:
        result["skill"]["run_seconds"] = skill_seconds
    # deltas: skill - baseline for the metrics where higher/lower is better
    higher_better = ("evidence_coverage", "notes_coverage")
    lower_better = ("overflow_risk_rate", "pages_with_overflow_risk")
    deltas: Dict[str, Any] = {}
    for k in higher_better:
        deltas[k] = round(result["skill"].get(k, 0) - result["baseline_paragraph_split"].get(k, 0), 3)
    for k in lower_better:
        deltas[k] = round(result["skill"].get(k, 0) - result["baseline_paragraph_split"].get(k, 0), 3)
    deltas["figure_handling"] = {
        "skill_embedded": (result["skill"].get("figure_handling") or {}).get("embedded", 0),
        "baseline_embedded": 0,
    }
    result["deltas_skill_minus_baseline"] = deltas
    result["manual_review_pages"] = {
        "skill": result["skill"].get("pages_with_overflow_risk", 0),
        "baseline": result["baseline_paragraph_split"].get("pages_with_overflow_risk", 0),
    }
    # second baseline: python-pptx stock-layout approach (only when available)
    pp = os.path.join(base_dir, "baseline_python_pptx.pptx")
    t1 = time.time()
    ppinfo = python_pptx_baseline(bplan, pp, template_path)
    ppinfo["build_seconds"] = round(time.time() - t1, 2)
    if ppinfo.get("ok"):
        ppinfo["metrics"] = _measure(bplan, pp)
        ppinfo["metrics_note"] = "overflow measured with the Skill's from-scratch box assumptions, not python-pptx's slide size"
    result["baseline_python_pptx"] = ppinfo
    return result
