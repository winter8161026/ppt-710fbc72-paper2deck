"""PPTX assembly: build an editable deck from a page plan.

Two modes:
  * from-scratch: no template given -> emit a minimal 16:9 deck (one master,
    "Title" + "Title and Content" layouts) using the embedded OOXML builders.
  * template-reuse: a template PPTX is given -> copy the template verbatim and
    append slides that reference its existing layouts, so masters/themes/footers
    are preserved.

The slide payload (title, bullets, subtitle, speaker notes) is identical in both
modes; only the package scaffolding differs. Text is always real `<a:t>` runs,
never images, so the deck stays editable.
"""
from __future__ import annotations

import os
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

from . import ooxml

# OOXML relationship type URIs
REL_SLIDE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"
REL_SLIDE_LAYOUT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout"
REL_SLIDE_MASTER = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster"
REL_NOTES_MASTER = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster"
REL_NOTES_SLIDE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide"
REL_THEME = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme"
REL_OFFICE_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
REL_CORE = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
REL_APP = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties"
REL_IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"

CT_PRES = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
CT_SLIDE = "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"
CT_LAYOUT = "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"
CT_MASTER = "application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"
CT_NOTES_MASTER = "application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"
CT_NOTES_SLIDE = "application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"
CT_THEME = "application/vnd.openxmlformats-officedocument.theme+xml"
CT_CORE = "application/vnd.openxmlformats-package.core-properties+xml"
CT_APP = "application/vnd.openxmlformats-officedocument.extended-properties+xml"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _content_types(parts: Dict[str, str], overrides: Dict[str, str]) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
             '<Default Extension="xml" ContentType="application/xml"/>',
             '<Default Extension="png" ContentType="image/png"/>',
             '<Default Extension="jpg" ContentType="image/jpeg"/>',
             '<Default Extension="jpeg" ContentType="image/jpeg"/>',
             '<Default Extension="gif" ContentType="image/gif"/>']
    for part in sorted(parts):
        ct = overrides.get(part)
        if ct:
            lines.append('<Override PartName="/%s" ContentType="%s"/>' % (part, ct))
    lines.append("</Types>")
    return "\n".join(lines) + "\n"


def _rels(entries: List[Dict[str, str]]) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">']
    for e in entries:
        lines.append('<Relationship Id="%s" Type="%s" Target="%s"/>' % (e["id"], e["type"], e["target"]))
    lines.append("</Relationships>")
    return "\n".join(lines) + "\n"


def _core_props(title: str) -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>%s</dc:title><cp:lastModifiedBy>paper2deck</cp:lastModifiedBy></cp:coreProperties>\n'
            % ooxml._esc(title))


def _app_props(n_slides: int) -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
            '<Application>paper2deck</Application><Slides>%d</Slides></Properties>\n' % n_slides)


def _presentation_xml(slide_ids: List[Dict[str, str]], layout_rids: List[str]) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             '<p:presentation xmlns:a="%s" xmlns:r="%s" xmlns:p="%s">' % (ooxml.NS_A, ooxml.NS_R, ooxml.NS_P)]
    lines.append('<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>')
    lines.append('<p:notesMasterIdLst><p:notesMasterId r:id="rId2"/></p:notesMasterIdLst>')
    lines.append('<p:sldIdLst>')
    for s in slide_ids:
        lines.append('<p:sldId id="%s" r:id="%s"/>' % (s["id"], s["rid"]))
    lines.append("</p:sldIdLst>")
    lines.append('<p:sldSz cx="%d" cy="%d" type="wide"/>' % (ooxml.SLIDE_W, ooxml.SLIDE_H))
    lines.append('<p:notesSz cx="6858000" cy="9144000"/>')
    lines.append("</p:presentation>")
    return "\n".join(lines) + "\n"


def _slide_rels(layout_target: str, notes_target: Optional[str],
                extra: Optional[List[Dict[str, str]]] = None) -> str:
    entries = [{"id": "rId1", "type": REL_SLIDE_LAYOUT, "target": layout_target}]
    if notes_target:
        entries.append({"id": "rId2", "type": REL_NOTES_SLIDE, "target": notes_target})
    for e in (extra or []):
        entries.append(e)
    return _rels(entries)


def build_deck(plan: Dict[str, Any], out_path: str, template_path: Optional[str] = None) -> Dict[str, Any]:
    slides = plan.get("slides", []) or []
    if template_path and _is_pptx(template_path):
        return _build_from_template(template_path, plan, slides, out_path)
    return _build_from_scratch(plan, slides, out_path)


def _is_pptx(path: str) -> bool:
    return path.lower().endswith(".pptx")


# ---------------------------------------------------------------------------
# Figure/table image embedding (raster only; SVG is classified redraw and cited)
# ---------------------------------------------------------------------------
_IMG_CT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif"}


def _image_size(path: str):
    """Return (width_px, height_px) from PNG/JPEG headers without Pillow."""
    try:
        with open(path, "rb") as fh:
            # JPEG SOF may sit after EXIF/ICC/thumbnail segments, so read a
            # generous header rather than only 64 bytes.
            head = fh.read(262144)
    except OSError:
        return None
    if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
        import struct
        w, h = struct.unpack(">II", head[16:24])
        return (w, h) if w and h else None
    if head[:2] == b"\xff\xd8":
        # walk JPEG markers to the first SOFn with dimensions
        i = 2
        data = head
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                import struct
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return (w, h) if w and h else None
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD9:
                i += 2
                continue
            length = (data[i + 2] << 8) | data[i + 3]
            i += 2 + length
        return None
    if head[:6] in (b"GIF87a", b"GIF89a") and len(head) >= 10:
        import struct
        w, h = struct.unpack("<HH", head[6:10])
        return (w, h) if w and h else None
    return None


def _picture_box(k: int, n: int, w_px: int, h_px: int, slide_w: int, slide_h: int,
                 area: Optional[Tuple[int, int, int, int]] = None):
    """Place the k-th of n figures, aspect-preserving ("contain"), inside a box.

    area=(x, y, w, h) in EMU is the picture container derived from the template
    layout's body placeholder; without it the right half of the slide is used.
    """
    margin = 457200
    if area:
        area_x, area_y, area_w, area_h = area
    else:
        area_x = int(slide_w * 0.52)
        area_w = slide_w - area_x - margin
        area_y = int(slide_h * 0.22)
        area_h = slide_h - area_y - int(slide_h * 0.10)
    if n > 1:
        area_h = area_h // n
    y = area_y + k * area_h
    aspect = (w_px / h_px) if h_px else (4.0 / 3.0)
    if area_w / aspect <= area_h:
        cx = area_w
        cy = int(area_w / aspect)
    else:
        cy = area_h
        cx = int(area_h * aspect)
    # centre the scaled picture inside its slot
    x = area_x + max(0, (area_w - cx) // 2)
    y = y + max(0, (area_h - cy) // 2)
    return x, y, cx, cy


def _embed_slide_images(parts: Dict[str, bytes], slide: Dict[str, Any], media_ctr: int,
                        slide_w: int, slide_h: int,
                        area: Optional[Tuple[int, int, int, int]] = None):
    """Embed real raster figures of one slide.

    Returns (pictures, image_rels, media_ctr, emb_records) where emb_records
    describe each embedded figure for the format audit.
    """
    pictures: List[Dict[str, Any]] = []
    image_rels: List[Dict[str, str]] = []
    emb_records: List[Dict[str, Any]] = []
    figures = slide.get("figures", []) or []
    emb = [f for f in figures if f.get("classify") == "raster_embed"]
    n = len(emb)
    for k, f in enumerate(emb):
        apath = f.get("abs_path") or f.get("path")
        if not apath or not os.path.isfile(apath):
            continue
        ext = os.path.splitext(apath)[1].lower()
        if ext not in _IMG_CT:
            continue
        # Never overwrite a media part that already exists in a template
        # (logos/photos may be named image1.png etc.).
        while True:
            media_ctr += 1
            media_name = "image%d%s" % (media_ctr, ext)
            if ("ppt/media/" + media_name) not in parts:
                break
        try:
            with open(apath, "rb") as fh:
                parts["ppt/media/" + media_name] = fh.read()
        except OSError:
            continue
        # rId1=layout, rId2=notes; images start at rId3
        rid = "rId%d" % (3 + k)
        image_rels.append({"id": rid, "type": REL_IMAGE, "target": "../media/" + media_name})
        size = _image_size(apath) or (4, 3)
        x, y, cx, cy = _picture_box(k, n, size[0], size[1], slide_w, slide_h, area)
        pictures.append({"rid": rid, "name": str(f.get("ref", "Figure")),
                         "x": x, "y": y, "cx": cx, "cy": cy})
        emb_records.append({"ref": str(f.get("ref", "Figure")), "media": media_name,
                            "mode": "contain", "aspect_ratio": round(size[0] / size[1], 4),
                            "container": "layout_body" if area else "slide_right_half",
                            "x": x, "y": y, "cx": cx, "cy": cy})
    return pictures, image_rels, media_ctr, emb_records


def _add_media_defaults(ct_xml: str) -> str:
    """Ensure image extension Defaults exist in a template's [Content_Types].xml."""
    for ext, ct in _IMG_CT.items():
        if 'Extension="%s"' % ext.lstrip(".") not in ct_xml:
            tag = '<Default Extension="%s" ContentType="%s"/>' % (ext.lstrip("."), ct)
            ct_xml = ct_xml.replace("</Types>", tag + "</Types>", 1)
    return ct_xml


# ---------------------------------------------------------------------------
# From-scratch mode
# ---------------------------------------------------------------------------
def _build_from_scratch(plan: Dict[str, Any], slides: List[Dict[str, Any]], out_path: str) -> Dict[str, Any]:
    parts: Dict[str, str] = {}
    overrides: Dict[str, str] = {}
    slide_ids: List[Dict[str, str]] = []
    title = plan.get("title", "") or "Presentation"

    # fixed parts
    parts["ppt/slideMasters/slideMaster1.xml"] = ooxml.minimal_master("rId1")
    parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = _rels([
        {"id": "rId1", "type": REL_SLIDE_LAYOUT, "target": "../slideLayouts/slideLayout1.xml"},
        {"id": "rId2", "type": REL_SLIDE_LAYOUT, "target": "../slideLayouts/slideLayout2.xml"},
        {"id": "rId3", "type": REL_THEME, "target": "../theme/theme1.xml"},
    ])
    parts["ppt/slideLayouts/slideLayout1.xml"] = ooxml.layout_title()
    parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = _rels([
        {"id": "rId1", "type": REL_SLIDE_MASTER, "target": "../slideMasters/slideMaster1.xml"}])
    parts["ppt/slideLayouts/slideLayout2.xml"] = ooxml.layout_content()
    parts["ppt/slideLayouts/_rels/slideLayout2.xml.rels"] = _rels([
        {"id": "rId1", "type": REL_SLIDE_MASTER, "target": "../slideMasters/slideMaster1.xml"}])
    parts["ppt/theme/theme1.xml"] = ooxml.minimal_theme()
    parts["ppt/notesMasters/notesMaster1.xml"] = ooxml.notes_master()
    parts["ppt/notesMasters/_rels/notesMaster1.xml.rels"] = _rels([
        {"id": "rId1", "type": REL_THEME, "target": "../theme/theme1.xml"}])

    next_rid = 4
    media_ctr = 0
    embedded_figures: List[Dict[str, Any]] = []
    for i, slide in enumerate(slides, start=1):
        kind = slide.get("kind", "content")
        rid = "rId%d" % next_rid
        next_rid += 1
        sid = str(256 * i)
        pictures, image_rels, media_ctr, emb_rec = _embed_slide_images(
            parts, slide, media_ctr, ooxml.SLIDE_W, ooxml.SLIDE_H)
        for rec in emb_rec:
            rec["slide"] = i
        embedded_figures.extend(emb_rec)
        if kind == "title":
            parts["ppt/slides/slide%d.xml" % i] = ooxml.build_title_slide(
                slide.get("title", ""), slide.get("subtitle"))
            layout = "../slideLayouts/slideLayout1.xml"
        else:
            parts["ppt/slides/slide%d.xml" % i] = ooxml.build_slide(
                slide.get("title", ""), slide.get("points", []) or [], pictures=pictures)
            layout = "../slideLayouts/slideLayout2.xml"
        parts["ppt/slides/_rels/slide%d.xml.rels" % i] = _slide_rels(
            layout, "../notesSlides/notesSlide%d.xml" % i, image_rels)
        parts["ppt/notesSlides/notesSlide%d.xml" % i] = ooxml.build_notes(rid, slide.get("notes", ""))
        parts["ppt/notesSlides/_rels/notesSlide%d.xml.rels" % i] = _rels([
            {"id": "rId1", "type": REL_SLIDE, "target": "../slides/slide%d.xml" % i},
            {"id": "rId2", "type": REL_NOTES_MASTER, "target": "../notesMasters/notesMaster1.xml"}])
        slide_ids.append({"id": sid, "rid": rid})

    # presentation + rels
    layout_rids = ["rId%d" % next_rid, "rId%d" % (next_rid + 1)]
    parts["ppt/presentation.xml"] = _presentation_xml(slide_ids, layout_rids)
    prel = [
        {"id": "rId1", "type": REL_SLIDE_MASTER, "target": "slideMasters/slideMaster1.xml"},
        {"id": "rId2", "type": REL_NOTES_MASTER, "target": "notesMasters/notesMaster1.xml"},
        {"id": "rId3", "type": REL_THEME, "target": "theme/theme1.xml"},
    ]
    for i, s in enumerate(slide_ids, start=1):
        prel.append({"id": s["rid"], "type": REL_SLIDE, "target": "slides/slide%d.xml" % i})
    prel.append({"id": layout_rids[0], "type": REL_SLIDE_LAYOUT, "target": "slideLayouts/slideLayout1.xml"})
    prel.append({"id": layout_rids[1], "type": REL_SLIDE_LAYOUT, "target": "slideLayouts/slideLayout2.xml"})
    parts["ppt/_rels/presentation.xml.rels"] = _rels(prel)

    parts["docProps/core.xml"] = _core_props(title)
    parts["docProps/app.xml"] = _app_props(len(slides))

    root_rels = _rels([
        {"id": "rId1", "type": REL_OFFICE_DOC, "target": "ppt/presentation.xml"},
        {"id": "rId2", "type": REL_CORE, "target": "docProps/core.xml"},
        {"id": "rId3", "type": REL_APP, "target": "docProps/app.xml"},
    ])
    parts["_rels/.rels"] = root_rels

    overrides = {
        "ppt/presentation.xml": CT_PRES,
        "ppt/slideMasters/slideMaster1.xml": CT_MASTER,
        "ppt/slideLayouts/slideLayout1.xml": CT_LAYOUT,
        "ppt/slideLayouts/slideLayout2.xml": CT_LAYOUT,
        "ppt/theme/theme1.xml": CT_THEME,
        "ppt/notesMasters/notesMaster1.xml": CT_NOTES_MASTER,
        "docProps/core.xml": CT_CORE,
        "docProps/app.xml": CT_APP,
    }
    for i in range(1, len(slides) + 1):
        overrides["ppt/slides/slide%d.xml" % i] = CT_SLIDE
        overrides["ppt/notesSlides/notesSlide%d.xml" % i] = CT_NOTES_SLIDE
    parts["[Content_Types].xml"] = _content_types(parts, overrides)

    _write_zip(out_path, parts)
    return {"mode": "from-scratch", "slides": len(slides), "template": None,
            "layouts_used": ["Title", "Title and Content"],
            "embedded_figures": embedded_figures}


# ---------------------------------------------------------------------------
# Template-reuse mode
# ---------------------------------------------------------------------------
def _build_from_template(template_path: str, plan: Dict[str, Any],
                         slides: List[Dict[str, Any]], out_path: str) -> Dict[str, Any]:
    with zipfile.ZipFile(template_path, "r") as zf:
        parts = {name: zf.read(name) for name in zf.namelist()}

    layouts = _inventory_layouts(parts)
    master_phs = _inventory_master(parts)
    if not layouts:
        # Template has no usable layouts; fall back to from-scratch content but keep template theme.
        return _build_from_scratch(plan, slides, out_path)

    # choose layout per slide
    title_layout = _pick_layout(layouts, ["Title Slide", "Title", "标题幻灯片", "标题", "封面"])
    content_layout = _pick_layout(layouts, ["Title and Content", "Content", "标题和内容", "两栏内容",
                                            "节标题", "Section Header", "仅标题", "Title Only",
                                            "内容与标题", "图片与标题", "比较", "Comparison"])
    # Name-independent fallback: use placeholder types when a template has
    # non-English / unconventional layout names.
    if title_layout is None:
        title_layout = next((info for info in layouts.values()
                             if any(p.get("type") in ("ctrTitle", "title")
                                    for p in info.get("placeholders", {}).values())), None)
    if content_layout is None:
        content_layout = next((info for info in layouts.values()
                               if any(p.get("type") == "body"
                                      for p in info.get("placeholders", {}).values())), None)
    fallback = title_layout or content_layout or next(iter(layouts.values()))
    # A title page needs a centred title/subtitle layout; never let a fuzzy
    # name match (e.g. "Title" -> "Title and Content") pick a body layout for it.
    ctr_layouts = [info for info in layouts.values()
                   if any(p.get("type") in ("ctrTitle", "subTitle") for p in info.get("placeholders", {}).values())]
    if ctr_layouts and not any(p.get("type") in ("ctrTitle", "subTitle")
                               for p in (title_layout or {}).get("placeholders", {}).values()):
        title_layout = ctr_layouts[0]

    pres_part = "ppt/presentation.xml"
    prel_path = "ppt/_rels/presentation.xml.rels"
    pres_xml = parts.get(pres_part, b"").decode("utf-8", "replace")
    prel_xml = parts.get(prel_path, b"").decode("utf-8", "replace")
    slide_w, slide_h = _slide_size(pres_xml)

    # Existing slide instances are rebuilt from the same template layouts: the
    # master, theme, layouts, media and package metadata are preserved, while
    # the slide list matches plan.slides exactly (no stale old slides, no
    # duplicated sldId entries, no overwritten slide1.xml still referenced by
    # the old sldIdLst).  Record how many template slide instances were rebuilt.
    old_slide_parts = sorted(n for n in parts if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
    old_n = len(old_slide_parts)

    def _is_old_slide_or_notes(name: str) -> bool:
        return bool(
            re.fullmatch(r"ppt/slides/(?:_rels/)?slide\d+\.xml(?:\.rels)?", name)
            or re.fullmatch(r"ppt/notesSlides/(?:_rels/)?notesSlide\d+\.xml(?:\.rels)?", name)
        )

    parts = {k: v for k, v in parts.items() if not _is_old_slide_or_notes(k)}
    prel_xml = _drop_rel_type(prel_xml, REL_SLIDE)

    # Ensure a notes master exists.  Many valid templates (e.g. the stock
    # python-pptx template) contain no notesMaster until notes are used; in that
    # case add the minimal one and register it in presentation.xml + content
    # types.  If the template has one, reuse it and only ensure the rel/id.
    notes_masters = sorted(n for n in parts if re.fullmatch(r"ppt/notesMasters/notesMaster\d+\.xml", n))
    if notes_masters:
        notes_master_part = notes_masters[0]
    else:
        notes_master_part = "ppt/notesMasters/notesMaster1.xml"
        parts[notes_master_part] = ooxml.notes_master().encode("utf-8")
        theme_target = _rel_target(prel_xml, REL_THEME) or "theme/theme1.xml"
        parts["ppt/notesMasters/_rels/notesMaster1.xml.rels"] = _rels([
            {"id": "rId1", "type": REL_THEME, "target": "../" + theme_target.lstrip("/")}
        ]).encode("utf-8")
    prel_xml, notes_master_rid = _ensure_rel(prel_xml, REL_NOTES_MASTER, notes_master_part[len("ppt/"):])
    pres_xml = _ensure_notes_master_id(pres_xml, notes_master_rid)
    notes_master_target = "../" + notes_master_part[len("ppt/"):]

    next_rid = _next_rid(prel_xml)
    slide_ids: List[Dict[str, str]] = []
    used_layouts = set()
    media_ctr = 0
    embedded_figures: List[Dict[str, Any]] = []

    slide_boxes: List[Dict[str, Any]] = []
    inheritance = {"slides_with_layout_title_ph": 0, "slides_with_layout_body_ph": 0,
                   "slides_with_layout_body_box": 0, "slides_with_picture_container": 0}
    for i, slide in enumerate(slides, start=1):
        kind = slide.get("kind", "content")
        layout = (title_layout if kind == "title" else content_layout) or fallback
        layout_override = slide.get("layout")
        if layout_override:
            named = _pick_layout(layouts, [str(layout_override)])
            if named:
                layout = named
        layout_file = layout["file"]
        rid = "rId%d" % next_rid
        next_rid += 1
        sid = str(256 * i)
        # Identity and geometry of the layout placeholders this slide inherits
        # (geometry falls back to the master when the layout placeholder has no xfrm).
        title_ph = _with_master_geometry(_ph_by_type(layout, ("ctrTitle", "title")), master_phs)
        body_ph = _with_master_geometry(_ph_by_type(layout, ("body", "obj")), master_phs)
        sub_ph = _with_master_geometry(_ph_by_type(layout, ("subTitle",)), master_phs)
        body_box = (body_ph or {}).get("xfrm")
        title_box = (title_ph or {}).get("xfrm")
        has_pics = any(f.get("classify") == "raster_embed"
                       and os.path.isfile(str(f.get("abs_path") or f.get("path") or ""))
                       for f in (slide.get("figures") or []))
        pic_area = None
        text_box = body_box
        if body_box and has_pics and kind != "title":
            text_box, pic_area = ooxml.split_body_box(body_box)
        pictures, image_rels, media_ctr, emb_rec = _embed_slide_images(
            parts, slide, media_ctr, slide_w, slide_h, area=pic_area)
        for rec in emb_rec:
            rec["slide"] = i
        embedded_figures.extend(emb_rec)
        if kind == "title":
            slide_xml = ooxml.build_title_slide(slide.get("title", ""), slide.get("subtitle"),
                                                 fit_template=True, title_ph=title_ph or {},
                                                 sub_ph=sub_ph or {})
        else:
            slide_xml = ooxml.build_slide(slide.get("title", ""), slide.get("points", []) or [],
                                           fit_template=True, pictures=pictures,
                                           title_ph=title_ph or {}, body_ph=body_ph or {},
                                           body_box=body_box)
        # Layout-derived explicit geometry is already in template EMU; only the
        # hard-coded fallback boxes (16:9 builder units) need scaling.
        if not (has_pics and body_box):
            slide_xml = ooxml.scale_slide(slide_xml, slide_w / ooxml.SLIDE_W, slide_h / ooxml.SLIDE_H)
        layout_bytes = parts.get(layout_file)
        if isinstance(layout_bytes, (bytes, bytearray)):
            slide_xml = ooxml.inherit_footer_placeholders(
                slide_xml, bytes(layout_bytes).decode("utf-8", "replace"))
        inheritance["slides_with_layout_title_ph"] += 1 if title_ph else 0
        inheritance["slides_with_layout_body_ph"] += 1 if body_ph else 0
        inheritance["slides_with_layout_body_box"] += 1 if body_box else 0
        inheritance["slides_with_picture_container"] += 1 if pic_area else 0
        slide_boxes.append({"slide": i, "layout": layout.get("name") or layout_file,
                            "title_box": title_box, "body_box": text_box,
                            "picture_area": pic_area,
                            "placeholder_ids": {"title": title_ph, "body": body_ph}})
        slide_part = "ppt/slides/slide%d.xml" % i
        parts[slide_part] = slide_xml.encode("utf-8")
        parts["ppt/slides/_rels/slide%d.xml.rels" % i] = _slide_rels(
            "../slideLayouts/%s" % layout_file.rsplit("/", 1)[-1],
            "../notesSlides/notesSlide%d.xml" % i, image_rels).encode("utf-8")
        parts["ppt/notesSlides/notesSlide%d.xml" % i] = ooxml.build_notes(rid, slide.get("notes", "")).encode("utf-8")
        parts["ppt/notesSlides/_rels/notesSlide%d.xml.rels" % i] = _rels([
            {"id": "rId1", "type": REL_SLIDE, "target": "../slides/slide%d.xml" % i},
            {"id": "rId2", "type": REL_NOTES_MASTER, "target": notes_master_target}]).encode("utf-8")
        slide_ids.append({"id": sid, "rid": rid})
        used_layouts.add(layout_file)

    # Replace (not append to) the slide list; the old slide instances are gone.
    pres_xml = _set_sld_ids(pres_xml, slide_ids)
    parts[pres_part] = pres_xml.encode("utf-8")

    # presentation rels: add one relationship per new slide, using exactly the
    # rIds referenced from sldIdLst (the old code allocated different ids here).
    extra_rels = [{"id": s["rid"], "type": REL_SLIDE, "target": "slides/slide%d.xml" % i}
                  for i, s in enumerate(slide_ids, start=1)]
    parts[prel_path] = _append_rels(prel_xml, extra_rels).encode("utf-8")

    # update content types (drop stale slide/notes overrides, add current ones,
    # and register the injected notes master when needed)
    ct_path = "[Content_Types].xml"
    ct_xml = parts.get(ct_path, b"").decode("utf-8", "replace")
    ct_xml = re.sub(r'<Override PartName="/ppt/slides/slide\d+\.xml"[^>]*/>', "", ct_xml)
    ct_xml = re.sub(r'<Override PartName="/ppt/notesSlides/notesSlide\d+\.xml"[^>]*/>', "", ct_xml)
    ct_xml = _append_override(ct_xml, "/" + notes_master_part, CT_NOTES_MASTER)
    for i in range(1, len(slides) + 1):
        ct_xml = _append_override(ct_xml, "/ppt/slides/slide%d.xml" % i, CT_SLIDE)
        ct_xml = _append_override(ct_xml, "/ppt/notesSlides/notesSlide%d.xml" % i, CT_NOTES_SLIDE)
    ct_xml = _add_media_defaults(ct_xml)
    parts[ct_path] = ct_xml.encode("utf-8")

    # Keep extended properties honest about the rebuilt slide count.
    if "docProps/app.xml" in parts:
        app_xml = parts["docProps/app.xml"].decode("utf-8", "replace")
        app_xml = re.sub(r"<Slides>\d+</Slides>", "<Slides>%d</Slides>" % len(slides), app_xml)
        parts["docProps/app.xml"] = app_xml.encode("utf-8")

    _write_zip(out_path, {k: v if isinstance(v, bytes) else v.encode("utf-8") for k, v in parts.items()})
    return {"mode": "template-reuse", "slides": len(slides),
            "template": template_path, "layouts_used": sorted(used_layouts),
            "layout_names": {f: layouts[f].get("name", "") for f in sorted(used_layouts)},
            "template_slide_size": [slide_w, slide_h],
            "template_existing_slides_rebuilt": old_n,
            "embedded_figures": embedded_figures,
            "slide_boxes": slide_boxes,
            "placeholder_inheritance": inheritance,
            "template_fit": "slide placeholders carry the chosen layout's ph type/idx (geometry/typography inherited); "
                            "figures are placed inside the layout body box when it has an xfrm"}


def _ph_xfrm(sp: ET.Element) -> Optional[Tuple[int, int, int, int]]:
    """Return (x, y, cx, cy) of a layout placeholder shape in EMU, if it has an xfrm."""
    spPr = sp.find(q_p("p", "spPr"))
    if spPr is None:
        return None
    xfrm = spPr.find(q_p("a", "xfrm"))
    if xfrm is None:
        return None
    off, ext = xfrm.find(q_p("a", "off")), xfrm.find(q_p("a", "ext"))
    if off is None or ext is None:
        return None
    try:
        return (int(off.get("x", "0")), int(off.get("y", "0")),
                int(ext.get("cx", "0")), int(ext.get("cy", "0")))
    except ValueError:
        return None


def q_p(ns: str, tag: str) -> str:
    return "{%s}%s" % (ooxml.NS_P if ns == "p" else ooxml.NS_A, tag)


def _inventory_master(parts: Dict[str, bytes]) -> Dict[Tuple[str, Optional[str]], Dict[str, Any]]:
    """Master placeholders {(type, idx): {type, idx, xfrm}} -- the geometry fallback
    for layout placeholders that carry no xfrm of their own (common in PowerPoint)."""
    for name in parts:
        if re.fullmatch(r"ppt/slideMasters/slideMaster\d+\.xml", name):
            try:
                root = ET.fromstring(parts[name].decode("utf-8", "replace"))
            except ET.ParseError:
                return {}
            out: Dict[Tuple[str, Optional[str]], Dict[str, Any]] = {}
            for sp in root.iter("{%s}sp" % ooxml.NS_P):
                for ph in sp.iter("{%s}ph" % ooxml.NS_P):
                    ptype = ph.get("type") or "obj"
                    out[(ptype, ph.get("idx"))] = {"type": ptype, "idx": ph.get("idx"), "xfrm": _ph_xfrm(sp)}
            return out
    return {}


def _inventory_layouts(parts: Dict[str, bytes]) -> Dict[str, Dict[str, Any]]:
    """Map layout file -> {file, name, placeholders: {name: {type, idx, xfrm}}}."""
    layouts: Dict[str, Dict[str, Any]] = {}
    for name in parts:
        if name.startswith("ppt/slideLayouts/") and name.endswith(".xml") and "/_rels/" not in name:
            xml = parts[name].decode("utf-8", "replace")
            root = ET.fromstring(xml)
            cSld = root.find("{%s}cSld" % ooxml.NS_P)
            layout_name = cSld.get("name", "") if cSld is not None else ""
            phs: Dict[str, Dict[str, Any]] = {}
            for sp in root.iter("{%s}sp" % ooxml.NS_P):
                for ph in sp.iter("{%s}ph" % ooxml.NS_P):
                    ptype = ph.get("type") or "obj"   # OOXML default for <p:ph idx="n"/>
                    pidx = ph.get("idx")
                    nm = _sp_name(sp) or ptype
                    phs[nm] = {"type": ptype, "idx": pidx, "xfrm": _ph_xfrm(sp)}
            layouts[name] = {"file": name, "name": layout_name, "placeholders": phs}
    return layouts


def _with_master_geometry(ph: Optional[Dict[str, Any]], master: Dict[Tuple[str, Optional[str]], Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Resolve a layout placeholder's geometry through the master when it has none.

    Layout placeholders correspond to master placeholders by idx (PowerPoint
    keeps idx stable while the type may differ, e.g. master 'body' vs layout 'obj');
    an idx-less placeholder (title/subTitle) matches by type."""
    if not ph or ph.get("xfrm"):
        return ph
    ptype, pidx = ph.get("type"), ph.get("idx")
    ordered: List[Dict[str, Any]] = []
    if pidx:
        ordered += [m for m in master.values() if m.get("idx") == pidx]
    ordered += [m for m in master.values() if m.get("type") == ptype and m.get("idx") == pidx]
    ordered += [m for m in master.values() if m.get("type") == ptype]
    for mp in ordered:
        if mp.get("xfrm"):
            return dict(ph, xfrm=mp["xfrm"], xfrm_from="master")
    return ph


def _ph_by_type(layout: Optional[Dict[str, Any]], types: Tuple[str, ...]) -> Optional[Dict[str, Any]]:
    """First placeholder of a layout whose type is in `types` (preferring an xfrm)."""
    if not layout:
        return None
    cands = [p for p in layout.get("placeholders", {}).values() if p.get("type") in types]
    cands.sort(key=lambda p: p.get("xfrm") is None)
    return cands[0] if cands else None


def _sp_name(sp: ET.Element) -> str:
    for nv in sp.iter("{%s}cNvPr" % ooxml.NS_P):
        return nv.get("name", "")
    return ""


def _pick_layout(layouts: Dict[str, Dict[str, Any]], names: List[str]) -> Optional[Dict[str, Any]]:
    for n in names:
        for lf, info in layouts.items():
            if info.get("name") == n:
                return info
    # fuzzy: name contains any candidate
    for n in names:
        for lf, info in layouts.items():
            if n.lower() in (info.get("name", "") or "").lower():
                return info
    return None


def _next_rid(rels_xml: str) -> int:
    ids = [int(m) for m in re.findall(r'Id="rId(\d+)"', rels_xml)]
    return (max(ids) + 1) if ids else 1


def _rel_target(rels_xml: str, rel_type: str) -> Optional[str]:
    try:
        root = ET.fromstring(rels_xml)
    except ET.ParseError:
        return None
    for rel in root:
        if rel.get("Type") == rel_type:
            return rel.get("Target")
    return None


def _drop_rel_type(rels_xml: str, rel_type: str) -> str:
    """Remove relationships of one Type (used to drop template slide refs)."""
    return re.sub(r'<Relationship\b[^>]*\bType="%s"[^>]*/>' % re.escape(rel_type), "", rels_xml)


def _ensure_rel(rels_xml: str, rel_type: str, target: str):
    """Return (rels_xml, rId): reuse a matching Type or append a relationship."""
    try:
        root = ET.fromstring(rels_xml)
        for rel in root:
            if rel.get("Type") == rel_type:
                return rels_xml, rel.get("Id")
    except ET.ParseError:
        pass
    rid = "rId%d" % _next_rid(rels_xml)
    tag = '<Relationship Id="%s" Type="%s" Target="%s"/>' % (rid, rel_type, target)
    return rels_xml.replace("</Relationships>", tag + "</Relationships>", 1), rid


def _ensure_notes_master_id(pres_xml: str, rid: str) -> str:
    block = '<p:notesMasterIdLst><p:notesMasterId r:id="%s"/></p:notesMasterIdLst>' % rid
    if "<p:notesMasterIdLst>" in pres_xml:
        return re.sub(r"<p:notesMasterIdLst>.*?</p:notesMasterIdLst>", block, pres_xml,
                      count=1, flags=re.S)
    if "</p:sldMasterIdLst>" in pres_xml:
        return pres_xml.replace("</p:sldMasterIdLst>", "</p:sldMasterIdLst>" + block, 1)
    return pres_xml.replace("</p:presentation>", block + "</p:presentation>", 1)


def _set_sld_ids(pres_xml: str, slide_ids: List[Dict[str, str]]) -> str:
    """Replace the slide list (not append) with exactly slide_ids."""
    inner = "".join('<p:sldId id="%s" r:id="%s"/>' % (s["id"], s["rid"]) for s in slide_ids)
    if "<p:sldIdLst>" in pres_xml:
        return re.sub(r"<p:sldIdLst>.*?</p:sldIdLst>", "<p:sldIdLst>" + inner + "</p:sldIdLst>",
                      pres_xml, count=1, flags=re.S)
    block = "<p:sldIdLst>" + inner + "</p:sldIdLst>"
    for marker in ("<p:sldSz", "<p:notesSz", "<p:defaultTextStyle", "</p:presentation>"):
        if marker in pres_xml:
            return pres_xml.replace(marker, block + marker, 1)
    return pres_xml


def _slide_size(pres_xml: str):
    m = re.search(r"<p:sldSz\b([^>]*)/?>", pres_xml)
    if m:
        cx = re.search(r'\bcx="(\d+)"', m.group(1))
        cy = re.search(r'\bcy="(\d+)"', m.group(1))
        if cx and cy:
            return int(cx.group(1)), int(cy.group(1))
    return ooxml.SLIDE_W, ooxml.SLIDE_H


def _append_sld_ids(pres_xml: str, slide_ids: List[Dict[str, str]]) -> str:
    if "<p:sldIdLst>" in pres_xml:
        for s in slide_ids:
            pres_xml = pres_xml.replace(
                "</p:sldIdLst>",
                '<p:sldId id="%s" r:id="%s"/></p:sldIdLst>' % (s["id"], s["rid"]), 1)
        return pres_xml
    # no sldIdLst: insert before </p:presentation>
    lst = "<p:sldIdLst>" + "".join(
        '<p:sldId id="%s" r:id="%s"/>' % (s["id"], s["rid"]) for s in slide_ids) + "</p:sldIdLst>"
    return pres_xml.replace("</p:presentation>", lst + "</p:presentation>")


def _append_rels(rels_xml: str, extra: List[Dict[str, str]]) -> str:
    for e in extra:
        tag = '<Relationship Id="%s" Type="%s" Target="%s"/>' % (e["id"], e["type"], e["target"])
        rels_xml = rels_xml.replace("</Relationships>", tag + "</Relationships>", 1)
    return rels_xml


def _append_override(ct_xml: str, partname: str, ct: str) -> str:
    if partname in ct_xml:
        return ct_xml
    tag = '<Override PartName="%s" ContentType="%s"/>' % (partname, ct)
    return ct_xml.replace("</Types>", tag + "</Types>", 1)


def _write_zip(out_path: str, parts: Dict[str, bytes]) -> None:
    import os
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(parts):
            zf.writestr(name, parts[name])
