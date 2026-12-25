"""Entity–relation table for a built deck (1.8.0).

The table makes the deck's structure explicit and machine-checkable: which slide
states which claim, which claim is supported by which evidence locator, which
slide shows which figure, where each figure came from, which layout each slide
uses, and which numbers on a slide occur verbatim in the source text. Everything
is derived from the plan / evidence map / figure map that the deck was actually
built from; nothing is inferred from the deck's appearance.
"""
from __future__ import annotations

import csv
import re
from typing import Any, Dict, List, Optional

from .contract import sha256_file

SCHEMA = "paper2deck-entity-relation/1"
_UNIT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(%|°C|µL|mL|L|mg|g|kg|s|min|h|mm|cm|m|nm|µm|Pa|kPa|MPa|M|mM|µM|nM|Hz|kHz|MHz)")


def _src_text(paper: Any) -> str:
    try:
        return re.sub(r"\s+", "", paper.full_text or "")
    except Exception:  # noqa: BLE001
        return ""


def build_entity_relation_table(plan: Dict[str, Any], evidence_map: Dict[str, Any], paper: Any,
                                deck_info: Dict[str, Any], deck_path: Optional[str] = None) -> Dict[str, Any]:
    entities: List[Dict[str, Any]] = []
    relations: List[Dict[str, Any]] = []
    content_source = plan.get("content_source", "paper")
    src_id = "source:starting_deck" if content_source == "starting_deck" else "source:paper"
    entities.append({"id": src_id, "type": "source_document",
                     "label": "starting deck text" if content_source == "starting_deck" else "paper",
                     "role": "content_text"})
    entities.append({"id": "source:template", "type": "source_document", "label": "template", "role": "template"})
    entities.append({"id": "deck:presentation", "type": "deliverable", "label": "presentation.pptx",
                     "sha256": sha256_file(deck_path) if deck_path and __import__("os").path.isfile(deck_path) else None,
                     "slide_count": len(plan.get("slides", []) or [])})
    rel = lambda t, a, b, **kw: relations.append(dict({"type": t, "from": a, "to": b}, **kw))  # noqa: E731
    rel("built_from", "deck:presentation", "source:template",
        detail={"mode": deck_info.get("mode"), "layouts_used": deck_info.get("layouts_used")})
    fmap = (plan.get("figure_map") or {})
    fig_entities = {**(fmap.get("figures") or {}), **(fmap.get("tables") or {})}
    for label, info in fig_entities.items():
        kind = "figure" if label in (fmap.get("figures") or {}) else "table"
        eid = "%s:%s" % (kind, label)
        entities.append({"id": eid, "type": kind, "label": label, "path": info.get("path"),
                         "classify": info.get("classify"), "aspect_ratio": info.get("aspect_ratio")})
        rel("extracted_from", eid, src_id, detail={"page": info.get("page"), "caption": info.get("caption")})
    text = _src_text(paper)
    ev_by_slide = {int(e.get("slide", i)): e for i, e in enumerate(evidence_map.get("slides", []) or [], start=1)}
    for i, s in enumerate(plan.get("slides", []) or [], start=1):
        sid, cid = "slide:%d" % i, "claim:%d" % i
        title = str(s.get("title", "") or "")
        entities.append({"id": sid, "type": "slide", "label": title, "kind": s.get("kind"),
                         "layout": s.get("layout"), "notes_present": bool((s.get("notes") or "").strip())})
        entities.append({"id": cid, "type": "claim", "label": title})
        rel("contains", "deck:presentation", sid)
        rel("states", sid, cid)
        if i > 1:
            rel("follows", sid, "slide:%d" % (i - 1))
        if s.get("source_slide") is not None:
            rel("migrated_from", sid, "source:starting_deck", detail={"source_slide": s.get("source_slide"),
                                                                        "source_layout": s.get("source_layout")})
        for k, p in enumerate(s.get("points", []) or [], start=1):
            pid = "point:%d.%d" % (i, k)
            entities.append({"id": pid, "type": "point", "label": str(p)})
            rel("supported_by", cid, pid, detail={"order": k})
            for m in _UNIT_RE.finditer(str(p)):
                token = re.sub(r"\s+", "", m.group(0))
                if token and text:
                    rel("number_verbatim_in" if token in text else "number_not_found_in", pid, src_id,
                        detail={"value": m.group(0).strip()})
        for k, ev in enumerate((ev_by_slide.get(i, {}) or {}).get("evidence", []) or [], start=1):
            eid = "evidence:%d.%d" % (i, k)
            entities.append({"id": eid, "type": str(ev.get("type", "evidence")), "label": str(ev.get("ref", "")),
                             "caption": ev.get("caption"), "section": ev.get("section"), "page": ev.get("page")})
            rel("supported_by", cid, eid, locator={"ref": ev.get("ref"), "page": ev.get("page"), "section": ev.get("section")})
            label = str(ev.get("ref", ""))
            for kind in ("figure", "table"):
                if str(ev.get("type", "")).lower() == kind and ("%s:%s" % (kind, label)) in {e["id"] for e in entities}:
                    rel("depicts", sid, "%s:%s" % (kind, label))
        for f in s.get("figures", []) or []:
            label = str(f.get("label") or f.get("ref") or f.get("path") or "")
            fid = "figure:%s" % label if ("figure:%s" % label) in {e["id"] for e in entities} else None
            if fid:
                rel("depicts", sid, fid, detail={"path": f.get("path"), "mode": f.get("mode")})
            else:
                entities.append({"id": "image:%d.%s" % (i, label or "img"), "type": "image", "label": label, "path": f.get("path")})
                rel("depicts", sid, "image:%d.%s" % (i, label or "img"), detail={"path": f.get("path"), "mode": f.get("mode")})
                if content_source == "starting_deck":
                    rel("extracted_from", "image:%d.%s" % (i, label or "img"), "source:starting_deck",
                        detail={"source_slide": s.get("source_slide")})
    for n, rid in enumerate(relations, start=1):
        rid["id"] = "r%04d" % n
    ent_types: Dict[str, int] = {}
    rel_types: Dict[str, int] = {}
    for e in entities:
        ent_types[e["type"]] = ent_types.get(e["type"], 0) + 1
    for r in relations:
        rel_types[r["type"]] = rel_types.get(r["type"], 0) + 1
    return {"schema": SCHEMA, "entities": entities, "relations": relations,
            "summary": {"entities": len(entities), "relations": len(relations),
                        "entity_types": ent_types, "relation_types": rel_types,
                        "note": "derived from the plan/evidence map the deck was built from; "
                                "number_not_found_in relations mirror the cross-check warnings"}}


def write_entity_relation_files(table: Dict[str, Any], out_dir: str) -> Dict[str, Any]:
    import json
    import os
    json_path = os.path.join(out_dir, "entity_relation_table.json")
    csv_path = os.path.join(out_dir, "entity_relation_table.csv")
    with open(json_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(table, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["relation_id", "type", "from_entity", "to_entity", "locator", "detail"])
        for r in table.get("relations", []):
            loc = r.get("locator") or {}
            w.writerow([r.get("id"), r.get("type"), r.get("from"), r.get("to"),
                        "; ".join("%s=%s" % (k, v) for k, v in loc.items() if v is not None),
                        json.dumps(r.get("detail") or {}, ensure_ascii=False) if r.get("detail") else ""])
    return {"json": "entity_relation_table.json", "csv": "entity_relation_table.csv",
            "entities": table["summary"]["entities"], "relations": table["summary"]["relations"],
            "entity_types": table["summary"]["entity_types"], "relation_types": table["summary"]["relation_types"],
            "schema": table["schema"]}
