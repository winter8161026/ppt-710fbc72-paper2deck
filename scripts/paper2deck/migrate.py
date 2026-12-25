"""Starting-deck migration (起始演示稿迁移).

When a case supplies BOTH an existing deck ("starting deck" / "source deck")
and a target template, the task is to re-lay the *existing* content out on the
new template -- not to regenerate a storyline from the paper.  This module
reads the real slide content of the starting deck (title, body paragraphs,
speaker notes, embedded pictures, layout names) in presentation order and
turns it into a plan that the normal builder then lays out on the target
template.  Nothing is paraphrased: slide text is carried over verbatim, so
the migrated deck can be cross-checked against its source.
"""
from __future__ import annotations

import os
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

from .ooxml import NS_A, NS_P

NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_TITLE_TYPES = ("ctrTitle", "title")
_BODY_TYPES = ("body", "obj")
_IMG_CT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif"}


def _rels_path(part: str) -> str:
    d, b = posixpath.split(part)
    return posixpath.join(d, "_rels", b + ".rels")


def _rel_map(zf: zipfile.ZipFile, part: str) -> Dict[str, Dict[str, str]]:
    """{rId: {type, target}} for one part's relationships (targets normalised to package paths)."""
    rp = _rels_path(part)
    if rp not in zf.namelist():
        return {}
    out: Dict[str, Dict[str, str]] = {}
    try:
        root = ET.fromstring(zf.read(rp))
    except ET.ParseError:
        return {}
    base = posixpath.dirname(part)
    for rel in root.findall("{%s}Relationship" % REL_NS):
        target = rel.get("Target", "")
        if rel.get("TargetMode", "") == "External":
            continue
        if target.startswith("/"):
            norm = target.lstrip("/")
        else:
            norm = posixpath.normpath(posixpath.join(base, target))
        out[rel.get("Id", "")] = {"type": rel.get("Type", "").rsplit("/", 1)[-1], "target": norm}
    return out


def _shape_text(sp: ET.Element) -> List[str]:
    """Paragraph texts of one shape (verbatim runs, one entry per paragraph)."""
    paras: List[str] = []
    for p in sp.iter("{%s}p" % NS_A):
        runs = [t.text or "" for t in p.iter("{%s}t" % NS_A)]
        txt = "".join(runs).strip()
        if txt:
            paras.append(txt)
    return paras


def _ph_info(sp: ET.Element) -> Optional[Dict[str, str]]:
    ph = sp.find(".//{%s}ph" % NS_P)
    if ph is None:
        return None
    return {"type": ph.get("type", ""), "idx": ph.get("idx", "")}


def read_deck(path: str, media_dir: Optional[str] = None) -> Dict[str, Any]:
    """Extract ordered slide content from a .pptx without python-pptx.

    Returns {"path", "title", "slides": [...], "warnings": [...]}; each slide has
    index, layout, title, subtitle, body (paragraph list), notes, title_ph_type,
    pictures ([{name, path, abs_path, media}]).
    """
    warnings: List[str] = []
    slides_out: List[Dict[str, Any]] = []
    tables_carried = 0
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        pres = "ppt/presentation.xml"
        if pres not in names:
            raise ValueError("not a pptx package: %s" % path)
        pres_root = ET.fromstring(zf.read(pres))
        prel = _rel_map(zf, pres)
        ordered: List[str] = []
        for sld in pres_root.iter("{%s}sldId" % NS_P):
            rid = sld.get("{%s}id" % NS_R, "")
            rel = prel.get(rid)
            if rel and rel["target"] in names:
                ordered.append(rel["target"])
        if not ordered:  # fallback: lexical slide parts
            ordered = sorted(n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
        if media_dir:
            os.makedirs(media_dir, exist_ok=True)
        for i, part in enumerate(ordered, start=1):
            root = ET.fromstring(zf.read(part))
            rels = _rel_map(zf, part)
            layout = ""
            for rel in rels.values():
                if rel["type"] == "slideLayout" and rel["target"] in names:
                    try:
                        lroot = ET.fromstring(zf.read(rel["target"]))
                        cs = lroot.find("{%s}cSld" % NS_P)
                        layout = (cs.get("name", "") if cs is not None else "") or posixpath.basename(rel["target"])
                    except ET.ParseError:
                        layout = posixpath.basename(rel["target"])
            title, subtitle, title_ph_type = "", "", ""
            body: List[str] = []
            other: List[str] = []
            for sp in root.iter("{%s}sp" % NS_P):
                ph = _ph_info(sp)
                texts = _shape_text(sp)
                if not texts:
                    continue
                ptype = (ph or {}).get("type", "")
                if ptype in _TITLE_TYPES and not title:
                    title, title_ph_type = texts[0], ptype
                    if len(texts) > 1:
                        other.extend(texts[1:])
                elif ptype == "subTitle" and not subtitle:
                    subtitle = texts[0]
                elif ptype in _BODY_TYPES:
                    body.extend(texts)
                else:
                    other.extend(texts)
            if not body and other:
                body, other = other, []
            elif other:
                body.extend(other)
            # Table text (graphicFrame/a:tbl) becomes one point per row, cells
            # joined with " | "; the table itself is not re-created as a table.
            for gf in root.iter("{%s}graphicFrame" % NS_P):
                tbl = gf.find(".//{%s}tbl" % NS_A)
                if tbl is None:
                    continue
                for tr in tbl.iter("{%s}tr" % NS_A):
                    cells = [" ".join((t.text or "") for t in tc.iter("{%s}t" % NS_A)).strip()
                             for tc in tr.iter("{%s}tc" % NS_A)]
                    row = " | ".join(c for c in cells if c)
                    if row and row not in body:
                        body.append(row)
                        tables_carried += 1
            # speaker notes
            notes = ""
            for rel in rels.values():
                if rel["type"] == "notesSlide" and rel["target"] in names:
                    nroot = ET.fromstring(zf.read(rel["target"]))
                    ntxt: List[str] = []
                    for sp in nroot.iter("{%s}sp" % NS_P):
                        ph = _ph_info(sp)
                        if ph and ph.get("type") == "sldImg":
                            continue
                        ntxt.extend(_shape_text(sp))
                    notes = "\n".join(ntxt).strip()
            # embedded pictures (real media bytes)
            pictures: List[Dict[str, Any]] = []
            for pic in root.iter("{%s}pic" % NS_P):
                blip = pic.find(".//{%s}blip" % NS_A)
                if blip is None:
                    continue
                rid = blip.get("{%s}embed" % NS_R, "") or blip.get("{%s}link" % NS_R, "")
                rel = rels.get(rid)
                if not rel or rel["target"] not in names:
                    warnings.append("slide %d: picture relationship %s has no readable media part" % (i, rid))
                    continue
                ext = posixpath.splitext(rel["target"])[1].lower()
                if ext not in _IMG_CT:
                    warnings.append("slide %d: picture %s is not a supported raster type (%s)" % (i, rel["target"], ext))
                    continue
                cnv = pic.find(".//{%s}cNvPr" % NS_P)
                name = (cnv.get("name", "") if cnv is not None else "") or ("Picture %d" % (len(pictures) + 1))
                data = zf.read(rel["target"])
                rec: Dict[str, Any] = {"name": name, "source_media": rel["target"], "bytes": len(data)}
                if media_dir:
                    out_name = "migrated_s%02d_%d%s" % (i, len(pictures) + 1, ext)
                    with open(os.path.join(media_dir, out_name), "wb") as fh:
                        fh.write(data)
                    rec["abs_path"] = os.path.join(media_dir, out_name)
                    rec["path"] = posixpath.join("migrated_media", out_name)
                pictures.append(rec)
            slides_out.append({"index": i, "part": part, "layout": layout, "title": title,
                               "subtitle": subtitle, "body": body, "notes": notes,
                               "title_ph_type": title_ph_type, "pictures": pictures})
    if not slides_out:
        warnings.append("starting deck contains no readable slides")
    return {"path": path, "title": slides_out[0]["title"] if slides_out else "",
            "slides": slides_out, "warnings": warnings, "table_rows_carried": tables_carried}


def deck_text(deck: Dict[str, Any]) -> str:
    """All verbatim text of the starting deck (for number cross-checks)."""
    chunks: List[str] = []
    for s in deck.get("slides", []):
        for txt in [s.get("title", ""), s.get("subtitle", "")] + list(s.get("body", []) or []) + [s.get("notes", "")]:
            if txt:
                chunks.append(str(txt))
    return "\n".join(chunks)


_LABEL_ONLY = re.compile(r"^[\s\d.%()（）．、.．\-—:：]*$")   # "01", "2.", "（一）" -- numbering, not a title


def plan_from_deck(deck: Dict[str, Any], task: Any = None) -> Dict[str, Any]:
    """Build a plan that carries every starting-deck slide over verbatim."""
    slides: List[Dict[str, Any]] = []
    for i, s in enumerate(deck.get("slides", []), start=1):
        points = [p for p in (s.get("body") or []) if str(p).strip()]
        title = s.get("title") or ""
        title_from_body = False
        # Real decks often put the page title in a plain text box (no title
        # placeholder).  A short first paragraph is promoted to the title; the
        # text itself is unchanged and the promotion is recorded.
        if not title and len(points) >= 2 and len(points[0]) <= 40 and len(points[0]) <= max(1, len(points[1]) // 2) \
                and not _LABEL_ONLY.match(points[0]):
            title, points, title_from_body = points[0], points[1:], True
        is_title = i == 1 and (s.get("title_ph_type") == "ctrTitle" or not points)
        kind = "title" if is_title else "content"
        subtitle = s.get("subtitle") or (points[0] if (is_title and points) else "")
        if is_title and points and not s.get("subtitle"):
            points = points[1:]
        figures = [{"ref": p["name"], "path": p.get("path", ""), "abs_path": p.get("abs_path"),
                    "classify": "raster_embed", "source_media": p.get("source_media")}
                   for p in s.get("pictures", []) if p.get("abs_path")]
        # A text-less page that only carries pictures stays a content page so its
        # images are really embedded (the title page builder places no pictures).
        if not points and figures:
            is_title, kind = False, "content"
        rec = {
            "kind": kind,
            "title": title or (("（源稿第 %d 页：图片页）" % i) if (figures and not points)
                               else ("（源稿第 %d 页无标题）" % i)),
            "subtitle": subtitle if is_title else None,
            "points": points,
            "notes": s.get("notes", ""),
            "figures": figures,
            "source_slide": i,
            "source_layout": s.get("layout", ""),
            "evidence": [{"type": "slide", "ref": "starting deck slide %d" % i,
                          "detail": "carried over verbatim from %s" % (s.get("layout") or s.get("part", ""))}],
        }
        if title_from_body:
            rec["title_from_body"] = True
        slides.append(rec)
    plan: Dict[str, Any] = {
        "case_id": getattr(task, "case_id", "") or "",
        "title": deck.get("title") or (slides[0]["title"] if slides else ""),
        "slides": slides,
        "content_source": "starting_deck",
        "starting_deck": {"path": deck.get("path", ""), "source_slide_count": len(deck.get("slides", [])),
                          "migrated_slide_count": len(slides),
                          "pictures_carried": sum(len(s["figures"]) for s in slides),
                          "table_rows_carried": deck.get("table_rows_carried", 0),
                          "slides_titled_from_body": sum(1 for s in slides if s.get("title_from_body"))},
        "slide_limit": getattr(task, "slide_limit", None),
    }
    warns = list(deck.get("warnings", []) or [])
    limit = getattr(task, "slide_limit", None)
    if limit and len(slides) > int(limit):
        warns.append("starting deck has %d slides but slide_limit=%s; migration keeps every source slide "
                     "(content is not dropped) -- merge pages with `edit` to meet the limit" % (len(slides), limit))
    if warns:
        plan["warnings"] = warns
    return plan
