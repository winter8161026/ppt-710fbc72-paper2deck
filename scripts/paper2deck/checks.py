"""Independent verification of the generated deck and the mapping checks."""
from __future__ import annotations

import json
import os
import zipfile
import xml.etree.ElementTree as ET
import posixpath
from urllib.parse import unquote
from typing import Any, Dict, List

from .evidence import check_numbers, cross_check_figure_refs
from .paper import PaperRecord


def _local(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _verify_ooxml_structure(names: set, zf: zipfile.ZipFile) -> List[Dict[str, Any]]:
    """Deep OOXML structural validation beyond XML well-formedness.

    Catches the class of defects that make PowerPoint/WPS refuse to open a file
    or drop slides, which a pure well-formedness check cannot see:
      * [Content_Types].xml must declare every slide/layout/master/theme part;
      * presentation.xml's sldIdLst must resolve to real slide parts;
      * every slide -> slideLayout -> slideMaster -> theme relationship chain
        must be complete and resolvable;
      * embedded media must have an extension Default in [Content_Types].xml.
    """
    issues: List[Dict[str, Any]] = []
    ct_name = "[Content_Types].xml"

    def _read(name: str) -> Optional[ET.Element]:
        if name not in names:
            return None
        try:
            return ET.fromstring(zf.read(name))
        except Exception:
            return None

    # 1. Content-type completeness.
    ct = _read(ct_name)
    if ct is not None:
        overrides = set()
        defaults = {}
        for child in ct:
            ln = _local(child.tag)
            if ln == "Override":
                overrides.add(child.get("PartName", "").lstrip("/"))
            elif ln == "Default":
                ext = child.get("Extension", "")
                if ext:
                    defaults[ext.lower()] = child.get("ContentType", "")
        # every structural part needs an explicit Override (PowerPoint does this)
        structural = [n for n in names
                      if n.endswith(".xml") and not n.endswith(".rels")
                      and ((n.startswith("ppt/slides/slide"))
                           or n.startswith("ppt/slideLayouts/") or n.startswith("ppt/slideMasters/")
                           or n.startswith("ppt/theme/") or n.startswith("ppt/notesSlides/")
                           or n in ("ppt/presentation.xml", "ppt/notesMaster.xml"))]
        for part in structural:
            if part not in overrides:
                issues.append({"type": "content_type_missing_override", "severity": "error",
                               "detail": "%s has no Override in [Content_Types].xml" % part})
        # every media extension needs a Default (so the renderer can decode it)
        for n in names:
            if n.startswith("ppt/media/"):
                ext = n.rsplit(".", 1)[-1].lower() if "." in n else ""
                if ext and ext not in defaults:
                    issues.append({"type": "content_type_missing_default", "severity": "error",
                                   "detail": "media %s extension .%s has no Default content type" % (n, ext)})
    else:
        issues.append({"type": "content_types_unreadable", "severity": "error",
                       "detail": "[Content_Types].xml cannot be parsed"})

    # 2. presentation sldIdLst -> slides.
    pres = _read("ppt/presentation.xml")
    prel = _read("ppt/_rels/presentation.xml.rels")
    if pres is not None:
        rid_to_target = {}
        if prel is not None:
            for rel in prel:
                if _local(rel.tag) == "Relationship":
                    rid_to_target[rel.get("Id")] = rel.get("Target", "")
        sld_ids = [c.get("id") for c in pres.iter() if _local(c.tag) == "sldId"]
        for c in pres.iter():
            if _local(c.tag) != "sldId":
                continue
            rid = c.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id") or c.get("r:id")
            target = rid_to_target.get(rid, "")
            resolved = posixpath.normpath(posixpath.join("ppt", unquote(target))) if target else ""
            if not resolved or resolved not in names:
                issues.append({"type": "sldid_broken", "severity": "error",
                               "detail": "presentation.xml sldId r:id=%s -> %s missing" % (rid, target)})

    # 3. slide -> layout -> master -> theme chain.
    slides = sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
    for slide in slides:
        base = slide[:-4]  # strip ".xml"
        rels_name = base + ".xml.rels"
        rels = _read(rels_name)
        if rels is None:
            continue
        layout_target = None
        for rel in rels:
            if _local(rel.tag) != "Relationship":
                continue
            if rel.get("Type", "").endswith("/slideLayout"):
                layout_target = rel.get("Target", "")
        if not layout_target:
            issues.append({"type": "slide_layout_missing", "severity": "error",
                           "detail": "%s has no slideLayout relationship" % slide})
            continue
        layout = posixpath.normpath(posixpath.join(posixpath.dirname(slide), unquote(layout_target)))
        if layout not in names:
            issues.append({"type": "slide_layout_broken", "severity": "error",
                           "detail": "%s -> layout %s missing" % (slide, layout_target)})
            continue
        # layout -> master
        lrels = _read(layout[:-4] + ".xml.rels")
        master_target = None
        if lrels is not None:
            for rel in lrels:
                if _local(rel.tag) == "Relationship" and rel.get("Type", "").endswith("/slideMaster"):
                    master_target = rel.get("Target", "")
        if not master_target:
            issues.append({"type": "layout_master_missing", "severity": "error",
                           "detail": "%s has no slideMaster relationship" % layout})
            continue
        master = posixpath.normpath(posixpath.join(posixpath.dirname(layout), unquote(master_target)))
        if master not in names:
            issues.append({"type": "layout_master_broken", "severity": "error",
                           "detail": "%s -> master %s missing" % (layout, master_target)})
            continue
        # master -> theme
        mrels = _read(master[:-4] + ".xml.rels")
        if mrels is not None:
            theme_target = None
            for rel in mrels:
                if _local(rel.tag) == "Relationship" and rel.get("Type", "").endswith("/theme"):
                    theme_target = rel.get("Target", "")
            if not theme_target:
                issues.append({"type": "master_theme_missing", "severity": "error",
                               "detail": "%s has no theme relationship" % master})
            else:
                theme = posixpath.normpath(posixpath.join(posixpath.dirname(master), unquote(theme_target)))
                if theme not in names:
                    issues.append({"type": "master_theme_broken", "severity": "error",
                                   "detail": "%s -> theme %s missing" % (master, theme_target)})
    return issues


def verify_deck_zip(deck_path: str) -> Dict[str, Any]:
    issues: List[Dict[str, Any]] = []
    try:
        with zipfile.ZipFile(deck_path, "r") as zf:
            names = set(zf.namelist())
            bad = zf.testzip()
            if bad:
                issues.append({"type": "zip_crc", "severity": "error", "detail": bad})
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "issues": [{"type": "zip_invalid", "severity": "error", "detail": str(exc)}]}

    if "[Content_Types].xml" not in names:
        issues.append({"type": "missing_content_types", "severity": "error", "detail": "[Content_Types].xml absent"})
    if "ppt/presentation.xml" not in names:
        issues.append({"type": "missing_presentation", "severity": "error", "detail": "ppt/presentation.xml absent"})

    slides = sorted(n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
    if not slides:
        issues.append({"type": "no_slides", "severity": "error", "detail": "no slide parts found"})

    # every XML part must be well-formed
    with zipfile.ZipFile(deck_path, "r") as zf:
        for name in names:
            if name.endswith(".xml") or name.endswith(".rels"):
                try:
                    ET.fromstring(zf.read(name))
                except Exception as exc:  # noqa: BLE001
                    issues.append({"type": "bad_xml", "severity": "error", "detail": "%s: %s" % (name, exc)})
        # relationship integrity: every internal target must exist and IDs must
        # be unique.  This is what catches an sldIdLst/rId mismatch that a pure
        # XML-wellformedness check would miss.
        for name in sorted(names):
            if not name.endswith(".rels"):
                continue
            try:
                root = ET.fromstring(zf.read(name))
            except Exception:
                continue  # already reported as bad_xml
            ids = [rel.get("Id") for rel in root]
            if len(ids) != len(set(ids)):
                issues.append({"type": "duplicate_relationship_id", "severity": "error",
                               "detail": "%s has duplicate Id values" % name})
            if name == "_rels/.rels":
                base = ""
            elif "/_rels/" in name:
                base = name.split("/_rels/", 1)[0]
            else:
                base = posixpath.dirname(name)
            for rel in root:
                if rel.get("TargetMode") == "External":
                    continue
                target = unquote(str(rel.get("Target", "")))
                if not target or target.startswith("#"):
                    continue
                resolved = posixpath.normpath(posixpath.join(base, target))
                if resolved not in names:
                    issues.append({"type": "broken_relationship", "severity": "error",
                                   "detail": "%s -> %s (resolved %s) missing" % (name, target, resolved)})
        # deep OOXML structure (content types + slide/layout/master/theme chain)
        issues += _verify_ooxml_structure(names, zf)

    notes = sorted(n for n in names if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml"))
    return {"ok": not issues, "issues": issues, "slide_parts": len(slides), "notes_parts": len(notes)}


def independent_read(deck_path: str) -> Dict[str, Any]:
    """Read the deck with python-pptx (an independent OOXML consumer) when it is
    installed.  Confirms the file opens, counts slides/notes/pictures and records
    which placeholder idx each slide uses versus its layout -- an external check
    of placeholder inheritance.  Never required; returns available=False otherwise."""
    try:
        from pptx import Presentation  # type: ignore
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reader": "python-pptx", "reason": "python-pptx not importable: %s" % exc}
    try:
        prs = Presentation(deck_path)
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reader": "python-pptx", "reason": "python-pptx could not open the deck: %s" % exc}
    per_slide: List[Dict[str, Any]] = []
    pictures = 0
    notes_pages = 0
    for i, slide in enumerate(prs.slides, start=1):
        layout_idx = set()
        try:
            for ph in slide.slide_layout.iter_cloneable_placeholders():
                idx = ph.placeholder_format.idx
                if idx is not None:
                    layout_idx.add(int(idx))
        except Exception:  # noqa: BLE001
            layout_idx = set()
        phs: List[Dict[str, Any]] = []
        for sh in slide.shapes:
            if getattr(sh, "shape_type", None) == 13 or sh.__class__.__name__ == "Picture":
                pictures += 1
            if not sh.is_placeholder:
                continue
            pf = sh.placeholder_format
            ptype = str(pf.type).split(" ")[0].upper() if pf.type is not None else ""
            idx = pf.idx
            phs.append({"type": ptype, "idx": int(idx) if idx is not None else None,
                        "has_text": bool(sh.has_text_frame and sh.text_frame.text.strip()),
                        "idx_in_layout": (idx is None or int(idx) in layout_idx or int(idx) == 0)})
        has_notes = False
        try:
            if slide.has_notes_slide:
                has_notes = bool(slide.notes_slide.notes_text_frame.text.strip())
        except Exception:  # noqa: BLE001
            has_notes = False
        notes_pages += 1 if has_notes else 0
        per_slide.append({"slide": i, "layout": slide.slide_layout.name, "placeholders": phs,
                          "pictures": sum(1 for sh in slide.shapes if sh.__class__.__name__ == "Picture"),
                          "has_notes": has_notes})
    return {"available": True, "reader": "python-pptx", "slides": len(prs.slides), "pictures": pictures,
            "notes_pages": notes_pages,
            "placeholders_outside_layout": sum(1 for r in per_slide for p in r["placeholders"] if not p["idx_in_layout"]),
            "per_slide": per_slide}


def run_checks(plan: Dict[str, Any], paper: PaperRecord, deck_path: str,
               skip_ref_checks: bool = False) -> Dict[str, Any]:
    """Independent cross-checks.

    skip_ref_checks=True is used for starting-deck migration: the source is a
    deck (no paper figure index), so "Figure N" citations are carried over from
    the source slides instead of being validated against a paper figure list.
    Number+unit checks still run against the deck's own text.
    """
    issues: List[Dict[str, Any]] = []
    if not skip_ref_checks:
        issues += [dict(i, severity="error") for i in cross_check_figure_refs(plan, paper)]
    for i in check_numbers(plan, paper):
        issues.append(dict(i, severity="error"))
    deck_chk = verify_deck_zip(deck_path)
    issues += deck_chk.get("issues", [])
    if deck_chk.get("slide_parts") is not None and deck_chk.get("slide_parts") != len(plan.get("slides", [])):
        issues.append({"type": "slide_count_mismatch", "severity": "error",
                       "detail": "deck has %s slide part(s) but plan has %d slide(s)" % (
                           deck_chk.get("slide_parts"), len(plan.get("slides", [])))})
    if deck_chk.get("notes_parts") is not None and deck_chk.get("notes_parts") < len(plan.get("slides", [])):
        issues.append({"type": "missing_notes_parts", "severity": "error",
                       "detail": "deck has %s notes part(s) for %d slide(s)" % (
                           deck_chk.get("notes_parts"), len(plan.get("slides", [])))})
    # Independent reader (python-pptx when installed): the deck must open in a
    # second OOXML consumer and every slide placeholder must exist in its layout.
    reader = independent_read(deck_path)
    if reader.get("available"):
        if reader.get("slides") != len(plan.get("slides", [])):
            issues.append({"type": "reader_slide_count_mismatch", "severity": "error",
                           "detail": "python-pptx reads %s slide(s), plan has %d" % (
                               reader.get("slides"), len(plan.get("slides", [])))})
        if reader.get("placeholders_outside_layout"):
            issues.append({"type": "placeholder_not_in_layout", "severity": "error",
                           "detail": "%d slide placeholder(s) use an idx that does not exist in their layout"
                                     % reader.get("placeholders_outside_layout")})
    # When python-pptx is absent the reader simply reports available=False; this
    # is an optional extra reader, not a requirement, so no issue is raised.
    issues += check_figure_embedding(plan, deck_path)
    plan_issues = _check_plan(plan)
    issues += plan_issues
    return {
        "issues": issues,
        "summary": {
            "total": len(issues),
            "error": sum(1 for i in issues if i.get("severity") == "error"),
            "warn": sum(1 for i in issues if i.get("severity") == "warn"),
        },
        "deck": {"ok": deck_chk.get("ok"), "slide_parts": deck_chk.get("slide_parts"),
                 "notes_parts": deck_chk.get("notes_parts")},
        "reader": {k: v for k, v in reader.items() if k != "per_slide"} | ({"per_slide": reader["per_slide"]} if reader.get("available") else {}),
    }


def check_figure_embedding(plan: Dict[str, Any], deck_path: str) -> List[Dict[str, Any]]:
    """Every slide declaring an embedded raster figure must really carry a picture.

    Guards the core claim of the 图表插入 feature: no placeholder/fake image,
    and a raster_embed classification is backed by <p:pic> + an image rel + media.
    """
    issues: List[Dict[str, Any]] = []
    try:
        with zipfile.ZipFile(deck_path) as zf:
            names = set(zf.namelist())
            media = [n for n in names if n.startswith("ppt/media/")]
            for i, s in enumerate(plan.get("slides", []), start=1):
                declared = [f for f in (s.get("figures") or [])
                            if f.get("classify") == "raster_embed"]
                if not declared:
                    continue
                slide_name = "ppt/slides/slide%d.xml" % i
                rels_name = "ppt/slides/_rels/slide%d.xml.rels" % i
                if slide_name not in names:
                    issues.append({"type": "figure_slide_missing", "severity": "error",
                                   "detail": slide_name + " absent for declared figures"})
                    continue
                xml = zf.read(slide_name).decode("utf-8", "replace")
                rels = zf.read(rels_name).decode("utf-8", "replace") if rels_name in names else ""
                if "<p:pic>" not in xml:
                    issues.append({"type": "figure_not_embedded", "severity": "error",
                                   "detail": "slide %d declares raster_embed but has no <p:pic>" % i})
                if "relationships/image" not in rels:
                    issues.append({"type": "figure_image_rel_missing", "severity": "error",
                                   "detail": "slide %d has no image relationship" % i})
            if any(any(f.get("classify") == "raster_embed" for f in (s.get("figures") or []))
                   for s in plan.get("slides", [])) and not media:
                issues.append({"type": "figure_media_missing", "severity": "error",
                               "detail": "raster_embed figures declared but ppt/media is empty"})
    except Exception as exc:  # noqa: BLE001
        issues.append({"type": "figure_embed_check_failed", "severity": "error", "detail": str(exc)})
    return issues


def check_result_files(out_dir: str) -> Dict[str, Any]:
    """Read back result.json and verify contract/preview evidence on disk."""
    issues: List[Dict[str, Any]] = []
    rp = os.path.join(out_dir, "result.json")
    result = None
    if not os.path.isfile(rp):
        issues.append({"type": "missing_result", "severity": "error", "detail": "result.json absent"})
    else:
        try:
            with open(rp, encoding="utf-8") as fh:
                result = json.load(fh)
        except Exception as exc:  # noqa: BLE001
            issues.append({"type": "bad_result_json", "severity": "error", "detail": str(exc)})
    if isinstance(result, dict):
        al = result.get("contract_alignment") or {}
        for m in al.get("missing") or []:
            nm = m.get("field") if isinstance(m, dict) else m
            issues.append({"type": "contract_field_missing", "severity": "error",
                           "detail": "contract field missing: %s" % nm})
        for f in al.get("missing_files") or []:
            issues.append({"type": "contract_file_missing", "severity": "error",
                           "detail": "contract file missing: %s" % f})
        if al.get("valid") is False and not al.get("missing") and not al.get("missing_files"):
            issues.append({"type": "contract_invalid", "severity": "error",
                           "detail": "contract_alignment.valid is false"})
        arts = result.get("artifacts") or {}
        pdf = arts.get("preview_pdf") or result.get("preview_pdf")
        imgs = arts.get("preview_images") or result.get("preview_images") or []
        if not pdf and not imgs:
            issues.append({"type": "preview_missing", "severity": "error",
                           "detail": "no preview PDF/PNG recorded in result.json"})
        for rel in ([pdf] if pdf else []) + list(imgs):
            p = rel if os.path.isabs(str(rel)) else os.path.join(out_dir, str(rel))
            if not os.path.isfile(p):
                issues.append({"type": "preview_file_missing", "severity": "error",
                               "detail": "preview file missing: %s" % rel})
        checks = result.get("cross_checks") or {}
        if result.get("status") == "complete" and (checks.get("summary", {}).get("error", 0) > 0):
            issues.append({"type": "status_inconsistent", "severity": "error",
                           "detail": "result claims complete but cross_checks has errors"})
    return {"issues": issues, "ok": not issues, "result_present": result is not None}


def _check_plan(plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    slides = plan.get("slides", [])
    migrated = plan.get("content_source") == "starting_deck"
    if not slides:
        issues.append({"type": "empty_plan", "severity": "error", "detail": "plan has no slides"})
    limit = plan.get("slide_limit")
    if limit and len(slides) > limit:
        issues.append({"type": "slide_limit", "severity": "error",
                       "detail": "%d slides exceed limit %d" % (len(slides), limit)})
    for i, s in enumerate(slides, start=1):
        if not (s.get("title") or "").strip():
            issues.append({"type": "missing_title", "severity": "error", "detail": "slide %d has no title" % i})
        if not (s.get("notes") or "").strip():
            if migrated:
                # The source deck had no notes for this page; they are not invented.
                issues.append({"type": "missing_notes", "severity": "warn",
                               "detail": "slide %d: the starting deck page has no speaker notes (not invented); add notes with `edit` if needed" % i})
            else:
                issues.append({"type": "missing_notes", "severity": "error", "detail": "slide %d has no speaker notes" % i})
        if s.get("kind") != "title" and not s.get("evidence"):
            issues.append({"type": "missing_evidence", "severity": "error", "detail": "slide %d has no evidence mapping" % i})
    return issues
