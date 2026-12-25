"""Minimal OOXML (PPTX) builders for paper2deck.

Pure standard library. Builds a *valid, editable* PowerPoint package: real text
runs in title/body placeholders (never text-as-image), speaker notes, a 16:9
canvas, and one slide master + two layouts (Title, Title-and-Content). All XML
is produced via xml.etree with registered namespaces so output is well-formed
and uses the conventional `a:`/`p:`/`r:` prefixes.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

# Namespace URIs
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_C = "http://schemas.openxmlformats.org/package/2006/relationships"

for _prefix, _uri in (("a", NS_A), ("p", NS_P), ("r", NS_R), ("c", NS_C)):
    ET.register_namespace(_prefix, _uri)


def q(prefix: str, tag: str) -> str:
    return "{%s}%s" % ({"a": NS_A, "p": NS_P, "r": NS_R, "c": NS_C}[prefix], tag)


def _esc(text: str) -> str:
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


def _t(parent, text: str) -> ET.Element:
    e = ET.SubElement(parent, q("a", "t"))
    e.text = text
    return e


def _run(parent, text: str, bold: bool = False, size: Optional[int] = None, color: Optional[str] = None) -> None:
    r = ET.SubElement(parent, q("a", "r"))
    if bold or size or color:
        rpr = ET.SubElement(r, q("a", "rPr"))
        rpr.set("lang", "en-US")
        rpr.set("dirty", "0")
        if bold:
            rpr.set("b", "1")
        if size:
            rpr.set("sz", str(size * 100))
        if color:
            solid = ET.SubElement(rpr, q("a", "solidFill"))
            clr = ET.SubElement(solid, q("a", "srgbClr"))
            clr.set("val", color)
    _t(r, text)


def _paragraph(parent, text: str, bullet: bool = False, level: int = 0,
               bold: bool = False, size: Optional[int] = None) -> None:
    para = ET.SubElement(parent, q("a", "p"))
    if bullet or level:
        ppr = ET.SubElement(para, q("a", "pPr"))
        if level:
            ppr.set("lvl", str(level))
        if bullet:
            bu = ET.SubElement(ppr, q("a", "buChar"))
            bu.set("char", "\u2022")
    _run(para, text, bold=bold, size=size)


def _body_props(parent, wrap: str = "square") -> None:
    bp = ET.SubElement(parent, q("a", "bodyPr"))
    bp.set("wrap", wrap)
    bp.set("rtlCol", "0")


def _sp_shape(sp_tree, idx: int, name: str, ph_type: str, ph_idx: Optional[str] = None) -> ET.Element:
    sp = ET.SubElement(sp_tree, q("p", "sp"))
    nv = ET.SubElement(sp, q("p", "nvSpPr"))
    cNvPr = ET.SubElement(nv, q("p", "cNvPr"))
    cNvPr.set("id", str(idx))
    cNvPr.set("name", name)
    cNvSpPr = ET.SubElement(nv, q("p", "cNvSpPr"))
    cNvSpPr.set("txBox", "1")
    nvPr = ET.SubElement(nv, q("p", "nvPr"))
    ph = ET.SubElement(nvPr, q("p", "ph"))
    ph.set("type", ph_type)
    if ph_idx is not None:
        ph.set("idx", ph_idx)
    spPr = ET.SubElement(sp, q("p", "spPr"))
    txBody = ET.SubElement(sp, q("p", "txBody"))
    return sp


def _xfrm(spPr, x: int, y: int, cx: int, cy: int) -> None:
    xfrm = ET.SubElement(spPr, q("a", "xfrm"))
    off = ET.SubElement(xfrm, q("a", "off")); off.set("x", str(x)); off.set("y", str(y))
    ext = ET.SubElement(xfrm, q("a", "ext")); ext.set("cx", str(cx)); ext.set("cy", str(cy))


def _sp_tree(cx: int, cy: int) -> Tuple[ET.Element, ET.Element]:
    spTree = ET.Element(q("p", "spTree"))
    nvGrp = ET.SubElement(spTree, q("p", "nvGrpSpPr"))
    ET.SubElement(nvGrp, q("p", "cNvPr")).set("id", "1")
    ET.SubElement(nvGrp, q("p", "cNvGrpSpPr"))
    ET.SubElement(nvGrp, q("p", "nvPr"))
    grpPr = ET.SubElement(spTree, q("p", "grpSpPr"))
    _xfrm(grpPr, 0, 0, cx, cy)
    return spTree, grpPr


SLIDE_W = 12192000  # 16:9, 13.333 in * 914400 EMU/in
SLIDE_H = 6858000


# ---------------------------------------------------------------------------
# Theme / master / layouts (embedded minimal template)
# ---------------------------------------------------------------------------
def minimal_theme() -> str:
    root = ET.Element(q("a", "theme"), {"name": "paper2deck"})
    elems = ET.SubElement(root, q("a", "themeElements"))
    clr = ET.SubElement(elems, q("a", "clrScheme"), {"name": "Office"})
    for name in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"):
        child = ET.SubElement(clr, q("a", name))
        if name in ("dk1", "lt1", "hlink", "folHlink"):
            ET.SubElement(child, q("a", "sysClr"), {"val": {"dk1": "windowText", "lt1": "window", "hlink": "0000FF", "folHlink": "800080"}[name], "lastClr": {"dk1": "000000", "lt1": "FFFFFF", "hlink": "0000FF", "folHlink": "800080"}[name]})
        else:
            ET.SubElement(child, q("a", "srgbClr"), {"val": {"dk2": "1F497D", "lt2": "EEECE1", "accent1": "1F77B4", "accent2": "D62728", "accent3": "2CA02C", "accent4": "9467BD", "accent5": "8C564B", "accent6": "E377C2"}[name]})
    font = ET.SubElement(elems, q("a", "fontScheme"), {"name": "Office"})
    major = ET.SubElement(font, q("a", "majorFont"))
    ET.SubElement(major, q("a", "latin"), {"typeface": "Arial"})
    ET.SubElement(major, q("a", "ea"), {"typeface": ""})
    ET.SubElement(major, q("a", "cs"), {"typeface": ""})
    minor = ET.SubElement(font, q("a", "minorFont"))
    ET.SubElement(minor, q("a", "latin"), {"typeface": "Arial"})
    ET.SubElement(minor, q("a", "ea"), {"typeface": ""})
    ET.SubElement(minor, q("a", "cs"), {"typeface": ""})
    fmt = ET.SubElement(elems, q("a", "fmtScheme"), {"name": "Office"})
    ET.SubElement(fmt, q("a", "fillStyleLst"))
    ET.SubElement(fmt, q("a", "lnStyleLst"))
    ET.SubElement(fmt, q("a", "effectStyleLst"))
    ET.SubElement(fmt, q("a", "bgFillStyleLst"))
    ET.SubElement(root, q("a", "objectDefaults"))
    ET.SubElement(root, q("a", "extraClrSchemeLst"))
    return _tostring(root)


def minimal_master(layout_rId: str = "rId1") -> str:
    root = ET.Element(q("p", "sldMaster"))
    cSld = ET.SubElement(root, q("p", "cSld"))
    spTree, _grp = _sp_tree(SLIDE_W, SLIDE_H)
    cSld.append(spTree)
    title = _sp_shape(spTree, 2, "Title Placeholder", "title")
    spPr = title.find(q("p", "spPr")); _xfrm(spPr, 457200, 274638, 10287000, 1143000)
    tb = title.find(q("p", "txBody")); _body_props(tb); ET.SubElement(tb, q("a", "lstStyle"))
    body = _sp_shape(spTree, 3, "Body Placeholder", "body", "1")
    spPr = body.find(q("p", "spPr")); _xfrm(spPr, 457200, 1638300, 10287000, 4657800)
    tb = body.find(q("p", "txBody")); _body_props(tb); ET.SubElement(tb, q("a", "lstStyle"))
    clrMap = ET.SubElement(root, q("p", "clrMap"))
    for k, v in (("bg1", "lt1"), ("tx1", "dk1"), ("bg2", "lt2"), ("tx2", "dk2"), ("accent1", "accent1"), ("accent2", "accent2"), ("accent3", "accent3"), ("accent4", "accent4"), ("accent5", "accent5"), ("accent6", "accent6"), ("hlink", "hlink"), ("folHlink", "folHlink")):
        clrMap.set(k, v)
    lst = ET.SubElement(root, q("p", "sldLayoutIdLst"))
    sid = ET.SubElement(lst, q("p", "sldLayoutId"))
    sid.set("id", "2147483649"); sid.set(q("r", "id"), layout_rId)
    txStyles = ET.SubElement(root, q("p", "txStyles"))
    for tag in ("titleStyle", "bodyStyle", "otherStyle"):
        s = ET.SubElement(txStyles, q("p", tag))
        ET.SubElement(s, q("a", "lvl1pPr"))
    return _tostring(root)


def layout_title() -> str:
    root = ET.Element(q("p", "sldLayout"))
    cSld = ET.SubElement(root, q("p", "cSld"), {"name": "Title Slide"})
    spTree, _ = _sp_tree(SLIDE_W, SLIDE_H)
    cSld.append(spTree)
    t = _sp_shape(spTree, 2, "Title", "ctrTitle")
    _xfrm(t.find(q("p", "spPr")), 914400, 2743200, 10363200, 1371600)
    tb = t.find(q("p", "txBody")); _body_props(tb, "none"); ET.SubElement(tb, q("a", "lstStyle"))
    s = _sp_shape(spTree, 3, "Subtitle", "subTitle", "1")
    _xfrm(s.find(q("p", "spPr")), 914400, 4235400, 10363200, 1097280)
    tb = s.find(q("p", "txBody")); _body_props(tb, "none"); ET.SubElement(tb, q("a", "lstStyle"))
    ovr = ET.SubElement(root, q("p", "clrMapOvr")); ET.SubElement(ovr, q("a", "overrideClrMapping"))
    return _tostring(root)


def layout_content() -> str:
    root = ET.Element(q("p", "sldLayout"))
    cSld = ET.SubElement(root, q("p", "cSld"), {"name": "Title and Content"})
    spTree, _ = _sp_tree(SLIDE_W, SLIDE_H)
    cSld.append(spTree)
    t = _sp_shape(spTree, 2, "Title", "title")
    _xfrm(t.find(q("p", "spPr")), 457200, 274638, 10287000, 1143000)
    tb = t.find(q("p", "txBody")); _body_props(tb); ET.SubElement(tb, q("a", "lstStyle"))
    b = _sp_shape(spTree, 3, "Content", "body", "1")
    _xfrm(b.find(q("p", "spPr")), 457200, 1638300, 10287000, 4657800)
    tb = b.find(q("p", "txBody")); _body_props(tb); ET.SubElement(tb, q("a", "lstStyle"))
    ovr = ET.SubElement(root, q("p", "clrMapOvr")); ET.SubElement(ovr, q("a", "overrideClrMapping"))
    return _tostring(root)


def notes_master() -> str:
    root = ET.Element(q("p", "notesMaster"))
    cSld = ET.SubElement(root, q("p", "cSld"))
    spTree, _ = _sp_tree(SLIDE_W, SLIDE_H)
    cSld.append(spTree)
    ph = _sp_shape(spTree, 2, "Slide Image Placeholder", "sldImg")
    ph = _sp_shape(spTree, 3, "Notes Placeholder", "body", "1")
    _xfrm(ph.find(q("p", "spPr")), 457200, 457200, 11277600, 5943600)
    tb = ph.find(q("p", "txBody")); _body_props(tb); ET.SubElement(tb, q("a", "lstStyle"))
    ovr = ET.SubElement(root, q("p", "clrMapOvr")); ET.SubElement(ovr, q("a", "overrideClrMapping"))
    return _tostring(root)


# ---------------------------------------------------------------------------
# Slides and notes
# ---------------------------------------------------------------------------
def split_body_box(body_box, text_ratio: float = 0.54, gap_ratio: float = 0.04):
    """Split a template body placeholder box into (text_box, picture_box).

    Both boxes stay inside the template's own content region, so a figure never
    intrudes on master/layout decorations (side bars, headers, footers).
    """
    bx, by, bw, bh = body_box
    tw = int(bw * text_ratio)
    gx = int(bw * gap_ratio)
    pw = bw - tw - gx
    return (bx, by, tw, bh), (bx + tw + gx, by, pw, bh)


def build_slide(title: str, points: List[str], subtitle: Optional[str] = None,
                title_size: int = 28, body_size: int = 18,
                fit_template: bool = False,
                pictures: Optional[List[Dict]] = None,
                title_ph: Optional[Dict[str, Any]] = None,
                body_ph: Optional[Dict[str, Any]] = None,
                body_box: Optional[Tuple[int, int, int, int]] = None) -> str:
    """A content slide: title placeholder + body placeholder with bullets.

    fit_template=True leaves placeholder geometry/typography to the chosen
    template layout (no hard-coded xfrm / run sizes), so a real template's
    master, footer, margins and type scale are not overridden.  The built-in
    from-scratch deck keeps explicit geometry and sizes.

    title_ph / body_ph carry the chosen layout's placeholder identity
    ({"type": ..., "idx": ...}); the slide placeholders are emitted with the
    same type/idx so PowerPoint/LibreOffice inherit position, size and fonts
    from the layout.  body_box is the layout body placeholder's xfrm in slide
    EMU; when pictures are present the body is split inside that box instead
    of using hard-coded slide fractions.

    pictures: optional [{rid, name, x, y, cx, cy}] in EMU, appended after the
    body placeholder (real embedded images, never placeholders).
    """
    root = ET.Element(q("p", "sld"))
    cSld = ET.SubElement(root, q("p", "cSld"))
    spTree, _ = _sp_tree(SLIDE_W, SLIDE_H)
    cSld.append(spTree)
    tph = title_ph or {}
    t = _sp_shape(spTree, 2, "Title", str(tph.get("type") or "title"), tph.get("idx"))
    if not fit_template:
        _xfrm(t.find(q("p", "spPr")), 457200, 274638, 10287000, 1143000)
    tb = t.find(q("p", "txBody")); _body_props(tb); ET.SubElement(tb, q("a", "lstStyle"))
    _paragraph(tb, title, bullet=False, bold=not fit_template,
               size=None if fit_template else title_size)
    # When pictures are present, narrow the body so the figure never overlaps
    # the text; otherwise the body inherits the layout geometry.
    has_pics = bool(pictures)
    bph = body_ph or {}
    b = _sp_shape(spTree, 3, "Content", str(bph.get("type") or "body"), str(bph.get("idx") or "1"))
    if not fit_template or has_pics:
        if has_pics and body_box:
            text_box, _pic_box = split_body_box(body_box)
            _xfrm(b.find(q("p", "spPr")), *text_box)
        else:
            _xfrm(b.find(q("p", "spPr")), 457200, 1638300,
                  5300000 if has_pics else 10287000, 4657800)
    tb = b.find(q("p", "txBody")); _body_props(tb); ET.SubElement(tb, q("a", "lstStyle"))
    for i, pt in enumerate(points):
        _paragraph(tb, pt, bullet=True, level=0,
                   size=None if fit_template else body_size)
    for pidx, pic in enumerate(pictures or [], start=10):
        spTree.append(build_picture(pic["rid"], pic.get("name", "Picture"),
                                    pic["x"], pic["y"], pic["cx"], pic["cy"], pidx))
    ovr = ET.SubElement(root, q("p", "clrMapOvr")); ET.SubElement(ovr, q("a", "overrideClrMapping"))
    return _tostring(root)


def build_picture(image_rId: str, name: str, x: int, y: int, cx: int, cy: int,
                  shape_id: int = 10) -> ET.Element:
    """A <p:pic> shape embedding an image via its relationship id."""
    pic = ET.Element(q("p", "pic"))
    nv = ET.SubElement(pic, q("p", "nvPicPr"))
    cNvPr = ET.SubElement(nv, q("p", "cNvPr"))
    cNvPr.set("id", str(shape_id))
    cNvPr.set("name", name)
    cNvPicPr = ET.SubElement(nv, q("p", "cNvPicPr"))
    locks = ET.SubElement(cNvPicPr, q("a", "picLocks"))
    locks.set("noChangeAspect", "1")
    ET.SubElement(nv, q("p", "nvPr"))
    blipFill = ET.SubElement(pic, q("p", "blipFill"))
    blip = ET.SubElement(blipFill, q("a", "blip"))
    blip.set(q("r", "embed"), image_rId)
    stretch = ET.SubElement(blipFill, q("a", "stretch"))
    ET.SubElement(stretch, q("a", "fillRect"))
    spPr = ET.SubElement(pic, q("p", "spPr"))
    _xfrm(spPr, x, y, cx, cy)
    prst = ET.SubElement(spPr, q("a", "prstGeom"))
    prst.set("prst", "rect")
    ET.SubElement(prst, q("a", "avLst"))
    return pic


def build_title_slide(title: str, subtitle: Optional[str] = None, title_size: int = 36,
                      sub_size: int = 20, fit_template: bool = False,
                      title_ph: Optional[Dict[str, Any]] = None,
                      sub_ph: Optional[Dict[str, Any]] = None) -> str:
    root = ET.Element(q("p", "sld"))
    cSld = ET.SubElement(root, q("p", "cSld"))
    spTree, _ = _sp_tree(SLIDE_W, SLIDE_H)
    cSld.append(spTree)
    tph = title_ph or {}
    t = _sp_shape(spTree, 2, "Title", str(tph.get("type") or "ctrTitle"), tph.get("idx"))
    if not fit_template:
        _xfrm(t.find(q("p", "spPr")), 914400, 2743200, 10363200, 1371600)
    tb = t.find(q("p", "txBody")); _body_props(tb, "none"); ET.SubElement(tb, q("a", "lstStyle"))
    _paragraph(tb, title, bullet=False, bold=not fit_template,
               size=None if fit_template else title_size)
    if subtitle:
        sph = sub_ph or {}
        s = _sp_shape(spTree, 3, "Subtitle", str(sph.get("type") or "subTitle"), str(sph.get("idx") or "1"))
        if not fit_template:
            _xfrm(s.find(q("p", "spPr")), 914400, 4235400, 10363200, 1097280)
        tb = s.find(q("p", "txBody")); _body_props(tb, "none"); ET.SubElement(tb, q("a", "lstStyle"))
        _paragraph(tb, subtitle, bullet=False, size=None if fit_template else sub_size)
    ovr = ET.SubElement(root, q("p", "clrMapOvr")); ET.SubElement(ovr, q("a", "overrideClrMapping"))
    return _tostring(root)


def build_notes(slide_rId: str, notes_text: str) -> str:
    root = ET.Element(q("p", "notes"))
    cSld = ET.SubElement(root, q("p", "cSld"))
    spTree, _ = _sp_tree(SLIDE_W, SLIDE_H)
    cSld.append(spTree)
    ph = _sp_shape(spTree, 2, "Slide Image Placeholder", "sldImg")
    ph = _sp_shape(spTree, 3, "Notes Placeholder", "body", "1")
    _xfrm(ph.find(q("p", "spPr")), 457200, 457200, 11277600, 5943600)
    tb = ph.find(q("p", "txBody")); _body_props(tb); ET.SubElement(tb, q("a", "lstStyle"))
    for line in notes_text.split("\n"):
        if line.strip():
            _paragraph(tb, line.strip(), bullet=False, size=14)
    ovr = ET.SubElement(root, q("p", "clrMapOvr")); ET.SubElement(ovr, q("a", "overrideClrMapping"))
    return _tostring(root)


def scale_slide(xml: str, sx: float, sy: float) -> str:
    """Scale explicit shape offsets/extents in a slide XML (for non-16:9 templates).

    Template-fit placeholders normally have no explicit xfrm and inherit their
    layout geometry; any explicit geometry that remains is scaled here.
    """
    if abs(sx - 1.0) < 1e-9 and abs(sy - 1.0) < 1e-9:
        return xml
    root = ET.fromstring(xml)
    for off in root.iter(q("a", "off")):
        off.set("x", str(int(round(float(off.get("x", "0")) * sx))))
        off.set("y", str(int(round(float(off.get("y", "0")) * sy))))
    for ext in root.iter(q("a", "ext")):
        ext.set("cx", str(int(round(float(ext.get("cx", "0")) * sx))))
        ext.set("cy", str(int(round(float(ext.get("cy", "0")) * sy))))
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(root, encoding="unicode")


def inherit_footer_placeholders(slide_xml: str, layout_xml: str,
                                kinds=("ftr", "sldNum")) -> str:
    """Copy footer/slide-number placeholder shapes from the selected layout.

    In PowerPoint a layout's footer/page-number placeholders show only when the
    slide has matching placeholders.  New slides we build do not have them by
    default, so a template's footer/page-number would silently vanish.  Copy
    only the placeholder shape shells (same ph type/idx, layout geometry
    inherited); do NOT copy a date placeholder (would show a stale date).
    """
    try:
        slide = ET.fromstring(slide_xml)
        layout = ET.fromstring(layout_xml)
    except ET.ParseError:
        return slide_xml
    s_tree = slide.find(".//{%s}spTree" % NS_P)
    l_tree = layout.find(".//{%s}spTree" % NS_P)
    if s_tree is None or l_tree is None:
        return slide_xml
    used = [int(e.get("id")) for e in slide.iter(q("p", "cNvPr")) if str(e.get("id", "")).isdigit()]
    next_id = (max(used) + 1) if used else 10
    for sp in list(l_tree.findall(q("p", "sp"))):
        ph = sp.find(".//" + q("p", "ph"))
        if ph is None or ph.get("type") not in kinds:
            continue
        # Copy the empty placeholder shell; keep its ph type/idx and any
        # inherited geometry.  Static footer text in the layout is retained.
        import copy as _copy
        new_sp = _copy.deepcopy(sp)
        cn = new_sp.find(".//" + q("p", "cNvPr"))
        if cn is not None:
            cn.set("id", str(next_id))
            next_id += 1
        s_tree.append(new_sp)
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(slide, encoding="unicode")


def _tostring(root: ET.Element) -> str:
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(root, encoding="unicode")
