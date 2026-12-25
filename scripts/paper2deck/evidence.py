"""Evidence mapping and cross-checks.

Two checks protect against the classic failure modes this task names:
  * every figure/table number cited on a slide must exist in the paper;
  * every number-with-unit on a slide should be traceable to the paper text
    (a mismatch is reported, never silently corrected).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from .paper import PaperRecord


def _ref_numbers(plan: Dict[str, Any], kind: str) -> set:
    out = set()
    # English "Figure 3" / "Fig. 3" and Chinese "图3" / "图 3" citations
    pat = re.compile(r"\b%s\.?\s*(\d+)" % re.escape(kind), re.IGNORECASE)
    cn = {"figure": "图", "table": "表"}.get(kind.lower())
    pat_cn = re.compile(r"%s\s*(\d+)" % cn) if cn else None
    for s in plan.get("slides", []):
        for txt in [s.get("title", "")] + list(s.get("points", []) or []) + list(s.get("figure_refs", []) or []):
            for rx in (pat, pat_cn):
                if rx is None:
                    continue
                for m in rx.finditer(str(txt)):
                    out.add(int(m.group(1)))
        for ev in s.get("evidence", []) or []:
            if ev.get("type", "").lower() == kind.lower():
                m = re.search(r"(\d+)", str(ev.get("ref", "")))
                if m:
                    out.add(int(m.group(1)))
    return out


def cross_check_figure_refs(plan: Dict[str, Any], paper: PaperRecord) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    paper_figs = {f.number for f in paper.figures}
    paper_tabs = {t.number for t in paper.tables}
    for n in sorted(_ref_numbers(plan, "figure")):
        if n not in paper_figs:
            issues.append({"type": "figure_ref_missing", "ref": "Figure %d" % n,
                           "detail": "cited on a slide but not found in paper figure list"
                                     + (" (paper figure index is empty)" if not paper_figs else "")})
    for n in sorted(_ref_numbers(plan, "table")):
        if n not in paper_tabs:
            issues.append({"type": "table_ref_missing", "ref": "Table %d" % n,
                           "detail": "cited on a slide but not found in paper table list"
                                     + (" (paper table index is empty)" if not paper_tabs else "")})
    return issues


def check_numbers(plan: Dict[str, Any], paper: PaperRecord) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    paper_text = re.sub(r"\s+", "", paper.full_text)
    unit_re = re.compile(r"(\d+(?:\.\d+)?)\s*(%|°C|µL|mL|L|mg|g|kg|s|min|h|mm|cm|m|nm|µm|Pa|kPa|MPa|M|mM|µM|nM|Hz|kHz|MHz)")
    for s in plan.get("slides", []):
        for txt in [s.get("title", "")] + list(s.get("points", []) or []):
            for m in unit_re.finditer(str(txt)):
                token = re.sub(r"\s+", "", m.group(0))
                if token and token not in paper_text:
                    issues.append({
                        "type": "number_not_found",
                        "value": m.group(0),
                        "slide": s.get("title", ""),
                        "detail": "number+unit on slide not found verbatim in paper text (may be reworded)",
                    })
    return issues


def build_evidence_map(plan: Dict[str, Any], paper: PaperRecord) -> Dict[str, Any]:
    per_slide = []
    for i, s in enumerate(plan.get("slides", []), start=1):
        evs = list(s.get("evidence", []) or [])
        # attach figure/table objects with their full caption for traceability
        resolved = []
        for ev in evs:
            e = dict(ev)
            m = re.search(r"(\d+)", str(ev.get("ref", "")))
            if m:
                num = int(m.group(1))
                if ev.get("type") == "figure":
                    fig = next((f for f in paper.figures if f.number == num), None)
                    if fig:
                        e["caption"] = fig.caption
                        if fig.section:
                            e["section"] = fig.section
                        if fig.page:
                            e["page"] = fig.page
                elif ev.get("type") == "table":
                    tab = next((t for t in paper.tables if t.number == num), None)
                    if tab:
                        e["caption"] = tab.caption
                        if tab.section:
                            e["section"] = tab.section
                        if tab.page:
                            e["page"] = tab.page
            resolved.append(e)
        per_slide.append({"slide": i, "title": s.get("title", ""), "evidence": resolved})
    return {"slides": per_slide}
