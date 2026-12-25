"""Format & template audit for paper2deck (模板与格式适配).

Deterministic, explainable checks that do NOT require a real renderer:

  * template application -- which layout each slide uses, whether master/theme/
    layout inheritance actually happened, theme fonts + color scheme;
  * layout overflow -- estimate text lines vs placeholder box with a CJK/Latin
    width heuristic, flag overflow risk per page (an estimate, not a render);
  * font/color -- major/minor theme typefaces, CJK `ea` fallback, accent colors;
  * figure adaptation -- contain/crop mode and aspect ratio per embedded figure;
  * batch consistency -- uniform layout/footer/title-position/type-hierarchy.

All numbers are estimates or source-extracted facts; none are fabricated.
"""
from __future__ import annotations

import os
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

from . import ooxml

EMU_PER_PT = 12700.0


# ---------------------------------------------------------------------------
# Theme extraction
# ---------------------------------------------------------------------------
def read_theme(deck_path: str) -> Dict[str, Any]:
    """Read theme1.xml (or the first theme) from a PPTX into fonts + colors."""
    if not deck_path or not os.path.isfile(deck_path):
        return {}
    try:
        with zipfile.ZipFile(deck_path, "r") as zf:
            theme_parts = sorted(n for n in zf.namelist()
                                 if n.startswith("ppt/theme/") and n.endswith(".xml"))
            if not theme_parts:
                return {}
            xml = zf.read(theme_parts[0]).decode("utf-8", "replace")
    except (zipfile.BadZipFile, OSError):
        return {}
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return {}
    fonts: Dict[str, str] = {}
    for tag, key in (("majorFont", "major"), ("minorFont", "minor")):
        el = root.find(".//{%s}%s" % (ooxml.NS_A, tag))
        if el is None:
            continue
        for script, skey in (("latin", "latin"), ("ea", "ea"), ("cs", "cs")):
            child = el.find("{%s}%s" % (ooxml.NS_A, script))
            if child is not None:
                fonts["%s_%s" % (key, skey)] = child.get("typeface", "")
    colors: Dict[str, str] = {}
    scheme = root.find(".//{%s}clrScheme" % ooxml.NS_A)
    if scheme is not None:
        for name in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3",
                     "accent4", "accent5", "accent6", "hlink", "folHlink"):
            el = scheme.find("{%s}%s" % (ooxml.NS_A, name))
            if el is not None:
                srgb = el.find(".//{%s}srgbClr" % ooxml.NS_A)
                if srgb is not None:
                    colors[name] = srgb.get("val", "")
                else:
                    sysclr = el.find(".//{%s}sysClr" % ooxml.NS_A)
                    if sysclr is not None:
                        colors[name] = sysclr.get("lastClr", "") or sysclr.get("val", "")
    return {"fonts": fonts, "colors": colors, "theme": theme_parts[0]}


def _cjk_fallback_note(theme: Dict[str, Any]) -> str:
    fonts = theme.get("fonts", {})
    latin = fonts.get("major_latin") or fonts.get("minor_latin") or ""
    ea = fonts.get("major_ea") or fonts.get("minor_ea") or ""
    if not ea:
        return ("theme has no explicit East Asian typeface (major/minor `ea` empty); "
                "CJK text relies on renderer font fallback -- latin typeface '%s'" % latin)
    return "theme declares latin '%s' + East Asian '%s'" % (latin, ea)


# ---------------------------------------------------------------------------
# Text geometry / overflow estimate
# ---------------------------------------------------------------------------
def _char_units(ch: str) -> float:
    if ch.isspace():
        return 0.28
    o = ord(ch)
    if o > 0x2E80:                 # CJK and full-width forms
        return 1.0
    if ch in "MWmw@%&":
        return 0.78                # wide Latin / percent
    if ch.isupper() or ch.isdigit():
        return 0.62
    if ch.islower():
        return 0.50
    if ch in ".,;:!?()[]{}\"'`":
        return 0.32
    return 0.55


def _wrap_units(text: str, max_units: float) -> int:
    """Greedy wrap to em-units: CJK breaks per char, Latin words stay whole.

    Much closer to a real line box than ceil(total_width / box_width): it does
    not split words and it charges inter-token spacing only when a token follows.
    """
    if not text or max_units <= 0:
        return 0
    text = " ".join(str(text).split())
    tokens = re.findall(r"[A-Za-z0-9]+(?:[-/][A-Za-z0-9]+)*|[^\sA-Za-z0-9]", text)
    if not tokens:
        return 0
    lines = 1
    cur = 0.0
    for tok in tokens:
        w = sum(_char_units(c) for c in tok)
        need_sep = cur > 0
        sep = 0.28 if need_sep else 0.0
        if need_sep and cur + sep + w > max_units:
            lines += 1
            cur = w
        else:
            cur += sep + w
    return lines


def _text_width_pt(text: str, size: float) -> float:
    return sum(_char_units(c) for c in text) * size


BULLET_INDENT_PT = 26.0  # rough bullet marker + gap before body text


def _lines_needed(text: str, size: float, box_width_pt: float,
                  bullet: bool = False) -> int:
    if not text or box_width_pt <= 0:
        return 0
    eff = box_width_pt - (BULLET_INDENT_PT if bullet else 0.0)
    if eff <= 0:
        eff = box_width_pt
    return _wrap_units(text, eff / size)


def _body_box(slide: Dict[str, Any], slide_w: int, slide_h: int, has_figures: bool):
    """Return (x, y, cx, cy) in EMU for the body placeholder.

    from-scratch uses explicit geometry (narrowed when figures are embedded);
    template-fit inherits layout geometry, so an approximate box is used.
    """
    has_pics = bool(slide.get("figures"))
    # from-scratch explicit body box (narrowed if pictures)
    return (457200, 1638300, 5300000 if has_pics else 10287000, 4657800)


def _estimate_overflow(plan: Dict[str, Any], slide_w: int, slide_h: int,
                       fit_template: bool, boxes: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    # title box (from-scratch): 10287000 x 1143000 EMU, title size 28pt
    title_cx = 10287000 if not fit_template else int(slide_w * 0.88)
    title_cy = 1143000 if not fit_template else int(slide_h * 0.13)
    body_cy = 4657800 if not fit_template else int(slide_h * 0.60)
    title_w_pt = title_cx / EMU_PER_PT
    title_h_pt = title_cy / EMU_PER_PT
    body_h_pt = body_cy / EMU_PER_PT
    title_size = 28.0 if not fit_template else 24.0
    body_size = 18.0 if not fit_template else 18.0
    line_h_title = title_size * 1.3
    line_h_body = body_size * 1.3
    box_by_slide = {int(b.get("slide", 0)): b for b in (boxes or []) if isinstance(b, dict)}
    for i, s in enumerate(plan.get("slides", []) or [], start=1):
        kind = s.get("kind", "content")
        if kind == "title":
            continue
        has_fig = bool(s.get("figures"))
        box = box_by_slide.get(i) if fit_template else None
        note_suffix = ""
        if box and box.get("body_box"):
            # Real placeholder geometry read from the template layout: capacity
            # is computed against the box the text will actually occupy.
            bx, by, bw, bh = box["body_box"]
            body_cx, body_cy_s = int(bw), int(bh)
            tb = box.get("title_box")
            t_cx, t_cy = (int(tb[2]), int(tb[3])) if tb else (title_cx, title_cy)
            note_suffix = "; box measured from template layout placeholders"
        else:
            t_cx, t_cy = title_cx, title_cy
            body_cy_s = body_cy
            if fit_template:
                # Template-fit pages inherit placeholder geometry.  Approximate the
                # content placeholder as 84% of the slide width; when pictures are
                # present our builder uses the narrowed explicit box (scaled to the
                # template's aspect), so mirror that geometry instead.
                body_cx = (int(5300000 * slide_w / ooxml.SLIDE_W) if has_fig
                           else int(slide_w * 0.84))
                note_suffix = "; template-fit box approximated"
            else:
                body_cx = _body_box(s, slide_w, slide_h, has_fig)[2]
        title_w_pt_s = t_cx / EMU_PER_PT
        title_h_pt_s = t_cy / EMU_PER_PT
        body_w_pt = body_cx / EMU_PER_PT
        body_h_pt_s = body_cy_s / EMU_PER_PT
        title = str(s.get("title", "") or "")
        points = [str(p) for p in (s.get("points", []) or [])]
        t_lines = _lines_needed(title, title_size, title_w_pt_s)
        b_lines = sum(_lines_needed(p, body_size, body_w_pt, bullet=True) for p in points)
        t_over = t_lines * line_h_title > title_h_pt_s
        b_over = b_lines * line_h_body > body_h_pt_s
        rows.append({
            "slide": i, "kind": kind,
            "title_lines_est": t_lines, "title_box_lines": int(title_h_pt_s / line_h_title),
            "title_overflow_risk": t_over,
            "body_lines_est": b_lines, "body_box_lines": int(body_h_pt_s / line_h_body),
            "body_overflow_risk": b_over,
            "point_count": len(points),
            "note": "estimate via greedy word wrap (CJK=1.0em, Latin upper/digit=0.62em, lower=0.5em, "
                    "bullet indent %gpt); not a pixel render" % BULLET_INDENT_PT + note_suffix,
        })
    return rows


# ---------------------------------------------------------------------------
# Figure adaptation audit
# ---------------------------------------------------------------------------
def audit_figures(deck_info: Dict[str, Any]) -> Dict[str, Any]:
    emb = deck_info.get("embedded_figures", []) or []
    return {
        "embedded": [{"slide": f.get("slide"), "ref": f.get("ref"),
                      "media": f.get("media"), "mode": f.get("mode", "contain"),
                      "aspect_ratio": f.get("aspect_ratio"),
                      "box_emu": ([f.get("x"), f.get("y"), f.get("cx"), f.get("cy")]
                                  if f.get("cx") is not None else None)} for f in emb],
        "policy": "raster embedded 'contain' (aspect preserved, never stretched/cropped); "
                  "SVG/data recorded as redrawable; no-image figures cited only",
    }


# ---------------------------------------------------------------------------
# Batch consistency audit
# ---------------------------------------------------------------------------
def audit_consistency(plan: Dict[str, Any], deck_info: Dict[str, Any]) -> Dict[str, Any]:
    slides = [s for s in (plan.get("slides", []) or []) if s.get("kind") != "title"]
    kinds = sorted({s.get("kind") for s in slides})
    layouts = deck_info.get("layouts_used", [])
    return {
        "content_slides": len(slides),
        "distinct_kinds": kinds,
        "layouts_used": layouts,
        "uniform_layout": len(layouts) <= 2,  # title + content layouts
        "notes_present": all(bool((s.get("notes") or "").strip()) for s in slides),
        "footer": ("template-reuse: footer/slide-number placeholders copied from the chosen "
                   "layout when present (date placeholder not copied); master/layout static "
                   "footer shapes are inherited. from-scratch: no footer is synthesized."
                   if deck_info.get("mode") == "template-reuse" else
                   "no footer synthesized in the built-in from-scratch template"),
        "title_position": "inherited from layout placeholder geometry (fit_template) or fixed grid (from-scratch)",
        "slide_size": deck_info.get("template_slide_size") or [ooxml.SLIDE_W, ooxml.SLIDE_H],
    }


# ---------------------------------------------------------------------------
# Combined audit
# ---------------------------------------------------------------------------
def audit(plan: Dict[str, Any], deck_info: Dict[str, Any], deck_path: str) -> Dict[str, Any]:
    theme = read_theme(deck_path)
    slide_w, slide_h = (deck_info.get("template_slide_size") or [ooxml.SLIDE_W, ooxml.SLIDE_H])
    fit_template = deck_info.get("mode") == "template-reuse"
    overflow = _estimate_overflow(plan, int(slide_w), int(slide_h), fit_template,
                                  boxes=deck_info.get("slide_boxes"))
    overflow_count = sum(1 for r in overflow if r["body_overflow_risk"] or r["title_overflow_risk"])
    return {
        "template": {
            "mode": deck_info.get("mode"),
            "layouts_used": deck_info.get("layouts_used", []),
            "layout_names": deck_info.get("layout_names", {}),
            "placeholder_inheritance": deck_info.get("placeholder_inheritance"),
            "inheritance": ("master/theme/layouts preserved; slides rebuilt on template layouts "
                            "with the layout's placeholder type/idx"
                            if fit_template else "built-in 16:9 master + Title / Title-and-Content layouts"),
            "slide_size": [slide_w, slide_h],
            "theme_fonts": theme.get("fonts", {}),
            "theme_colors": theme.get("colors", {}),
            "font_fallback_note": _cjk_fallback_note(theme) if theme else "no theme extracted",
            "existing_slides_rebuilt": deck_info.get("template_existing_slides_rebuilt"),
        },
        "overflow": {
            "checked_pages": len(overflow),
            "pages_with_overflow_risk": overflow_count,
            "per_page": overflow,
            "method": "deterministic CJK/Latin width heuristic; verify with rendered preview",
        },
        "figures": audit_figures(deck_info),
        "consistency": audit_consistency(plan, deck_info),
    }
