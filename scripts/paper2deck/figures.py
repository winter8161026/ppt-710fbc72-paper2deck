"""Figure/table image discovery and redraw-vs-cite classification.

The "图表插入" breakthrough direction requires distinguishing:
  * redraw        -- an editable vector (SVG) or data source is provided, so the
                     figure can be re-generated faithfully;
  * raster_embed  -- a real raster image (PNG/JPEG) is provided, so it is embedded
                     as-is (never fabricated, never up-scaled);
  * cite          -- no image/data is provided, so the slide only cites "Figure N"
                     textually and records that no image was available.

Nothing is invented: a figure without a provided image is cited, not drawn.
"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional

from .paper import PaperRecord
from .redraw import discover_data_files, redraw_from_data

_IMG_EXTS = (".png", ".jpg", ".jpeg", ".svg", ".gif")
_NUM = r"(\d{1,3})"


def _candidate_names(num: int, kind: str = "figure") -> List[str]:
    n = str(num)
    if kind == "table":
        return ["table%s" % n, "tab%s" % n, "table_%s" % n, "table-%s" % n,
                "table %s" % n, "tbl%s" % n]
    return ["figure%s" % n, "fig%s" % n, "figure_%s" % n, "fig_%s" % n,
            "figure-%s" % n, "fig-%s" % n, "figure %s" % n, "Fig%s" % n, "Fig.%s" % n,
            "f%s" % n]


def _stem(name: str) -> str:
    s = os.path.splitext(os.path.basename(name))[0]
    return s.replace("_", " ").replace("-", " ").lower().strip()


def discover_image_files(base_dir: str) -> List[str]:
    found: List[str] = []
    for root, _dirs, files in os.walk(base_dir):
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() in _IMG_EXTS:
                found.append(os.path.join(root, name))
    return found


def match_figures(paper: PaperRecord, base_dir: str) -> Dict[str, Any]:
    """Map each figure/table label to a real image file (or a data source).

    Data files (CSV/TSV/JSON) named after a figure are classified as "redraw"
    with a ``data`` path; image files keep raster_embed/redraw classification.
    """
    files = discover_image_files(base_dir)
    stems = {_stem(f): f for f in files}
    by_stem: Dict[str, List[str]] = {}
    for f in files:
        by_stem.setdefault(_stem(f), []).append(f)

    data_files = discover_data_files(base_dir)
    data_stems = {_stem(f): f for f in data_files}

    def _find(num: int, label: str, kind: str = "figure") -> Optional[str]:
        for cand in _candidate_names(num, kind):
            if cand in stems:
                return stems[cand]
        # Bare numeric files are only used inside a type-named directory to
        # avoid confusing figure1.png with Table 1 (or vice versa).
        kind_dir = "tables" if kind == "table" else "figures"
        for f in files:
            s = _stem(f)
            parent = os.path.basename(os.path.dirname(f)).lower()
            if s == str(num) and kind_dir in parent:
                return f
            if s == label.lower().replace(" ", "") and kind in label.lower():
                return f
        return None

    def _find_data(num: int, label: str, kind: str = "figure") -> Optional[str]:
        for cand in _candidate_names(num, kind):
            if cand in data_stems:
                return data_stems[cand]
        for f in data_files:
            s = _stem(f)
            parent = os.path.basename(os.path.dirname(f)).lower()
            kind_dir = "tables" if kind == "table" else "figures"
            if s == str(num) and kind_dir in parent:
                return f
        return None

    out: Dict[str, Any] = {"figures": {}, "tables": {}}
    for fig in paper.figures:
        p = _find(fig.number, fig.label, "figure")
        if p:
            out["figures"][fig.label] = {"path": os.path.relpath(p, base_dir).replace("\\", "/"),
                                         "classify": _classify(p)}
        else:
            d = _find_data(fig.number, fig.label, "figure")
            if d:
                out["figures"][fig.label] = {
                    "path": os.path.relpath(d, base_dir).replace("\\", "/"),
                    "classify": "redraw", "data": os.path.relpath(d, base_dir).replace("\\", "/")}
    for tab in paper.tables:
        p = _find(tab.number, tab.label, "table")
        if p:
            out["tables"][tab.label] = {"path": os.path.relpath(p, base_dir).replace("\\", "/"),
                                        "classify": _classify(p)}
        else:
            d = _find_data(tab.number, tab.label, "table")
            if d:
                out["tables"][tab.label] = {
                    "path": os.path.relpath(d, base_dir).replace("\\", "/"),
                    "classify": "redraw", "data": os.path.relpath(d, base_dir).replace("\\", "/")}
    return out


def generate_redraws(matched: Dict[str, Any], base_dir: str, out_dir: str) -> Dict[str, Any]:
    """Redraw data-bound figures with matplotlib; return per-label results.

    On success the classification is promoted to ``raster_embed`` (the redrawn
    PNG is embedded); on failure the figure stays cited/redraw and the reason is
    recorded -- never a fake chart.
    """
    results: Dict[str, Any] = {}
    redraw_dir = os.path.join(out_dir, "figure_redraws")
    for label, info in {**(matched.get("figures", {}) or {}),
                        **(matched.get("tables", {}) or {})}.items():
        if info.get("classify") != "redraw" or not info.get("data"):
            continue
        data_path = os.path.join(base_dir, str(info["data"]).replace("/", os.sep))
        safe = re.sub(r"[^\w-]", "_", str(label))
        out_png = os.path.join(redraw_dir, safe + ".png")
        ok, detail = redraw_from_data(data_path, out_png, str(label))
        rel = os.path.relpath(out_png, out_dir).replace("\\", "/") if ok else None
        results[label] = {"ok": ok, "detail": detail, "png": rel}
        if ok:
            info["redraw_png"] = rel
            info["path"] = rel
            info["abs_path"] = out_png
            info["classify"] = "raster_embed"   # now a real embedded PNG
    return results


def _classify(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".svg":
        return "redraw"          # editable vector source available
    if ext in (".png", ".jpg", ".jpeg", ".gif"):
        return "raster_embed"    # real raster to embed as-is
    return "cite"                # unknown -> cite only


def attach_figures_to_plan(plan: Dict[str, Any], matched: Dict[str, Any], base_dir: str) -> None:
    """Annotate result slides with real figure files and their classification."""
    fmap = matched.get("figures", {})
    tmap = matched.get("tables", {})
    for s in plan.get("slides", []) or []:
        refs = []
        for ev in (s.get("evidence", []) or []):
            if ev.get("type") in ("figure", "table"):
                refs.append(str(ev.get("ref", "")))
        for fr in (s.get("figure_refs", []) or []):
            if fr not in refs:
                refs.append(str(fr))
        figs = []
        for ref in refs:
            hit = fmap.get(ref) or tmap.get(ref)
            if hit:
                abs_p = hit.get("abs_path") or os.path.join(base_dir, hit["path"].replace("/", os.sep))
                figs.append({"ref": ref, "path": hit["path"], "abs_path": abs_p,
                             "classify": hit["classify"]})
        if figs:
            s["figures"] = figs
        else:
            # explicit citation-only marker so "no image" is honest, not an omission
            s.setdefault("figures", [])
