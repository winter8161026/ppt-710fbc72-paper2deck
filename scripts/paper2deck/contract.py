"""result.json builder and output_contract alignment.

Tolerant by design: the official contract shape is not public, so we support
flat field maps, field/required lists, ``fields`` dicts, JSON-Schema-like
``properties`` + ``required``, and required output-file lists.  Missing
required values/files are reported honestly and lower the aggregate status;
nothing is invented.  Known real artifacts may be materialised under a
contract-declared equivalent filename (e.g. deck.pptx -> presentation.pptx)
and the copy is recorded.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from typing import Any, Dict, List, Optional, Tuple

_META_KEYS = {
    "required", "required_fields", "required_outputs", "required_files",
    "fields", "schema", "properties", "type", "$schema", "title",
    "description", "additionalProperties", "deliverables", "outputs",
    "file_map", "version", "schema_version", "required_artifacts",
}
_FILE_EXT = (".json", ".pptx", ".pdf", ".png", ".jpg", ".jpeg", ".md", ".txt", ".svg", ".csv", ".html")


def _dedupe(items: List[str]) -> List[str]:
    out: List[str] = []
    for x in items:
        if x and x not in out:
            out.append(x)
    return out


def _looks_file(name: str) -> bool:
    s = str(name).strip()
    return ("/" in s or "\\" in s or s.lower().endswith(_FILE_EXT)
            or bool(re.search(r"\.[A-Za-z0-9]{1,8}$", s)))


def _as_name_list(v: Any) -> List[str]:
    out: List[str] = []
    if isinstance(v, str):
        out.append(v)
    elif isinstance(v, list):
        for x in v:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict):
                nm = x.get("name") or x.get("field") or x.get("path") or x.get("file") or x.get("id")
                if nm:
                    out.append(str(nm))
    elif isinstance(v, dict):
        out.extend(str(k) for k in v.keys())
    return out


def _file_list(contract: Any) -> List[str]:
    files: List[str] = []
    if isinstance(contract, list):
        for x in contract:
            if isinstance(x, str) and _looks_file(x):
                files.append(x)
            elif isinstance(x, dict):
                p = x.get("path") or x.get("file") or x.get("name")
                if isinstance(p, str) and _looks_file(p):
                    files.append(p)
        return _dedupe(files)
    if not isinstance(contract, dict):
        return files
    for key in ("required_outputs", "required_files", "required_artifacts", "outputs", "files"):
        v = contract.get(key)
        if isinstance(v, list):
            files += [str(x) for x in v if isinstance(x, str) and _looks_file(x)]
            for x in v:
                if isinstance(x, dict):
                    p = x.get("path") or x.get("file") or x.get("name")
                    if isinstance(p, str) and _looks_file(p):
                        files.append(p)
        elif isinstance(v, dict):
            files += [str(k) for k in v.keys() if _looks_file(str(k))]
    deliv = contract.get("deliverables")
    if isinstance(deliv, dict):
        rv = deliv.get("required")
        if isinstance(rv, list):
            files += [str(x) for x in rv if isinstance(x, str) and _looks_file(x)]
    fm = contract.get("file_map")
    if isinstance(fm, dict):
        files += [str(k) for k in fm.keys() if _looks_file(str(k))]
    return _dedupe(files)


def _extract(contract: Any) -> Tuple[List[str], Dict[str, Any], List[str]]:
    """Return (required_field_names, field_specs, required_file_paths)."""
    required: List[str] = []
    specs: Dict[str, Any] = {}
    files = _file_list(contract)

    if isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                if _looks_file(item):
                    continue
                required.append(item)
            elif isinstance(item, dict):
                nm = item.get("name") or item.get("field") or item.get("path")
                if nm and not _looks_file(str(nm)):
                    required.append(str(nm))
                    specs[str(nm)] = item
        return _dedupe(required), specs, files

    if not isinstance(contract, dict):
        return required, specs, files

    # Explicit required-field lists.
    for key in ("required", "required_fields"):
        for nm in _as_name_list(contract.get(key)):
            if _looks_file(nm):
                if nm not in files:
                    files.append(nm)
            else:
                required.append(nm)

    structural = any(k in contract for k in ("required", "required_fields", "fields", "schema", "properties"))

    def _consume_fields(d: Any, default_required: bool) -> None:
        if isinstance(d, str) and isinstance(contract.get(d), (dict, list)):
            d = contract.get(d)
        if isinstance(d, list):
            for nm in _as_name_list(d):
                if _looks_file(nm):
                    continue
                required.append(nm) if default_required else None
                specs.setdefault(nm, {"required": default_required})
            return
        if not isinstance(d, dict):
            return
        for nm, spec in d.items():
            if str(nm) in _META_KEYS or str(nm).startswith("$"):
                continue
            if str(nm) in ("required", "type", "properties", "additionalProperties"):
                continue
            specs[str(nm)] = spec
            req = default_required if not isinstance(spec, dict) or "required" not in spec else bool(spec.get("required"))
            if req:
                required.append(str(nm))

    if "fields" in contract:
        _consume_fields(contract.get("fields"), True)
    if "properties" in contract:
        _consume_fields(contract.get("properties"), False)
    if "schema" in contract:
        sc = contract.get("schema")
        if isinstance(sc, dict):
            # JSON-Schema-like nested schema: required + properties.
            for nm in _as_name_list(sc.get("required")):
                required.append(nm)
            _consume_fields(sc.get("properties"), False)
            _consume_fields(sc.get("fields"), True)
            for nm in _as_name_list(sc.get("required_fields")):
                required.append(nm)

    if not structural:
        # Flat map of field -> type/spec (excluding metadata and file paths).
        for nm, spec in contract.items():
            if str(nm) in _META_KEYS or str(nm).startswith("$"):
                continue
            if _looks_file(str(nm)):
                continue
            specs[str(nm)] = spec
            if isinstance(spec, dict) and spec.get("required") is False:
                continue
            required.append(str(nm))

    return _dedupe(required), specs, _dedupe(files)


def build_result(plan: Dict[str, Any], deck_info: Dict[str, Any],
                 evidence_map: Dict[str, Any], checks: Dict[str, Any],
                 contract: Dict[str, Any], artifacts: Dict[str, Any],
                 warnings: List[str]) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "case_id": plan.get("case_id", ""),
        "status": _status(checks),
        "deck": artifacts.get("deck"),
        "presentation": artifacts.get("deck"),
        "pptx": artifacts.get("deck"),
        "title": plan.get("title", ""),
        "slide_count": len(plan.get("slides", [])),
        "slides": [
            {"index": i, "kind": s.get("kind"), "title": s.get("title"),
             "point_count": len(s.get("points", []) or []),
             "evidence": s.get("evidence", []),
             "has_notes": bool((s.get("notes") or "").strip())}
            for i, s in enumerate(plan.get("slides", []), start=1)
        ],
        "evidence_map": evidence_map,
        "evidence": evidence_map,
        "cross_checks": checks,
        "checks": checks,
        "template": deck_info,
        "warnings": warnings,
        "artifacts": artifacts,
        "report": artifacts.get("report"),
        "plan_file": artifacts.get("plan"),
        "evidence_file": artifacts.get("evidence"),
        "uncertainty": _uncertainty(checks, warnings),
        "reproducibility": {"engine": "paper2deck", "deterministic": True},
    }
    # Figure/table image handling: which are embedded (raster), redrawable
    # (vector/data), or cited only (no image) -- honest, never fabricated.
    _fig_map = plan.get("figure_map", {}) or {}
    _figs = _fig_map.get("figures", {})
    _tabs = _fig_map.get("tables", {})
    _all = {**_figs, **_tabs}
    if _all or plan.get("paper_figures") or plan.get("paper_tables"):
        result["figures"] = {"figures": _figs, "tables": _tabs}
        result["figure_handling"] = {
            "embedded": sorted(l for l, v in _all.items() if v.get("classify") == "raster_embed"),
            "redrawable": sorted(l for l, v in _all.items() if v.get("classify") == "redraw"),
            "cited_only": sorted(set(plan.get("paper_figures", []) + plan.get("paper_tables", [])) - set(_all)),
        }
    # Add optional preview/export artifact keys only when actually produced.
    if artifacts.get("preview_pdf"):
        result["preview_pdf"] = artifacts["preview_pdf"]
        result["pdf"] = artifacts["preview_pdf"]
    if artifacts.get("preview_images"):
        result["preview_images"] = artifacts["preview_images"]
        result["previews"] = artifacts["preview_images"]
    if artifacts.get("preview_info"):
        result["preview"] = artifacts["preview_info"]
        result["preview_source"] = artifacts["preview_info"].get("source")
    align_contract(result, contract)
    if result.get("contract_alignment", {}).get("missing"):
        result["status"] = "partial"
    return result


def _status(checks: Dict[str, Any]) -> str:
    issues = checks.get("issues", [])
    if any(i.get("severity") == "error" for i in issues):
        return "partial"
    return "complete"


def _uncertainty(checks: Dict[str, Any], warnings: List[str]) -> List[str]:
    out = list(warnings)
    if checks.get("issues"):
        out.append("cross-checks found %d issue(s); see cross_checks.issues" % len(checks["issues"]))
    return out


def align_contract(result: Dict[str, Any], contract: Any) -> None:
    required, specs, required_files = _extract(contract)
    satisfied: List[Dict[str, Any]] = []
    missing: List[Dict[str, Any]] = []
    for name in required:
        if name in result and result[name] is not None and result[name] != "":
            satisfied.append({"field": name, "present": True})
        elif _derive(result, name):
            satisfied.append({"field": name, "present": True, "derived": True})
        else:
            result[name] = None
            missing.append({"field": name, "present": False, "reason": "not computable from case input"})
    # Optional declared fields are filled only when a real value exists.
    for name in specs:
        if name in result and result[name] is not None:
            if not any(x["field"] == name for x in satisfied):
                satisfied.append({"field": name, "present": True, "optional": True})
        elif name not in required:
            _derive(result, name)
    result["contract_alignment"] = {
        "required": len(required),
        "satisfied": sum(1 for x in satisfied if not x.get("optional")),
        "missing": missing,
        "satisfied_fields": satisfied,
        "required_files": required_files,
        "missing_files": [],
        "valid": not missing,
    }
    if missing:
        result["status"] = "partial"
    elif result.get("status") == "partial":
        # Re-alignment can resolve fields that were added after the first pass
        # (e.g. version/changelog).  Restore complete only when no independent
        # check error is blocking; missing files are handled separately.
        errs = ((result.get("cross_checks") or {}).get("summary") or {}).get("error", 0)
        if not errs:
            result["status"] = "complete"


def _derive(result: Dict[str, Any], key: str) -> bool:
    aliases = {
        "id": "case_id", "caseId": "case_id",
        "presentation": "deck", "pptx": "deck", "deck_file": "deck",
        "presentation_file": "deck", "output_deck": "deck", "slides_file": "deck",
        "slides": "slides", "slide_count": "slide_count", "page_count": "slide_count",
        "evidence": "evidence_map", "evidence_mapping": "evidence_map",
        "source_map": "evidence_map", "traceability": "evidence_map",
        "title": "title", "template": "template",
        "checks": "cross_checks", "verification": "cross_checks",
        "cross_checks": "cross_checks", "preview": "previews", "previews": "previews",
        "preview_pdf": "preview_pdf", "pdf": "preview_pdf", "rendered_pdf": "preview_pdf",
        "rendered_preview": "previews", "report": "report",
        "artifacts": "artifacts", "files": "artifacts", "outputs": "artifacts",
        "warnings": "warnings", "uncertainty": "uncertainty", "limitations": "uncertainty",
        "reproducibility": "reproducibility", "engine": "reproducibility",
        "template_mode": "template", "template_info": "template",
    }
    src = aliases.get(key)
    if src and src in result:
        result[key] = result[src]
        return True
    return False


# ---------------------------------------------------------------------------
# Contract-declared output files: check after real artifacts exist, and
# materialise known equivalents where that is honest and useful.
# ---------------------------------------------------------------------------
def _find_file(out_dir: str, rel: str) -> Optional[str]:
    if not out_dir:
        return None
    cleaned = rel.replace("\\", "/").lstrip("/")
    for prefix in ("app/output/", "output/", "results/", "outputs/"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):]
    cand = os.path.join(out_dir, *cleaned.split("/"))
    if os.path.isfile(cand):
        return cand
    # tolerant basename search (contracts sometimes use a different folder)
    base = os.path.basename(cleaned).lower()
    for root, _dirs, files in os.walk(out_dir):
        for name in files:
            if name.lower() == base:
                return os.path.join(root, name)
    return None


def _materialise(out_dir: str, rel: str, artifacts: Dict[str, Any]) -> Optional[str]:
    """Copy an equivalent real artifact to a contract-declared filename when safe."""
    if not out_dir:
        return None
    base = os.path.basename(rel.replace("\\", "/")).lower()
    src: Optional[str] = None
    if base.endswith(".pptx"):
        src = artifacts.get("deck")
    elif base.endswith(".pdf"):
        src = artifacts.get("preview_pdf")
    elif base.endswith(".png") and "preview" in base:
        imgs = artifacts.get("preview_images") or []
        if imgs:
            # pick contact sheet or first preview
            src = next((x for x in imgs if "contact" in os.path.basename(str(x)).lower()), imgs[0])
    elif base.endswith(".json"):
        if "evidence" in base:
            src = artifacts.get("evidence")
        elif "plan" in base:
            src = artifacts.get("plan")
        elif base in ("result.json",) or "result" in base:
            src = artifacts.get("result")
    elif base.endswith(".md") and ("report" in base or "submission" not in base):
        src = artifacts.get("report")
    if not src:
        return None
    src = src if os.path.isabs(str(src)) else os.path.join(out_dir, str(src))
    if not os.path.isfile(src):
        return None
    dest = os.path.join(out_dir, *rel.replace("\\", "/").lstrip("/").split("/"))
    if os.path.abspath(src) == os.path.abspath(dest):
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copyfile(src, dest)
    return dest


def apply_contract_files(result: Dict[str, Any], contract: Any, out_dir: str,
                         artifacts: Dict[str, Any]) -> Dict[str, Any]:
    """Verify materialise contract-declared files after outputs are written."""
    _required_fields, _specs, required_files = _extract(contract)
    present: List[str] = []
    missing: List[str] = []
    materialised: List[Dict[str, str]] = []
    for rel in required_files:
        found = _find_file(out_dir, rel)
        if not found:
            found = _materialise(out_dir, rel, artifacts)
            if found:
                materialised.append({"contract_path": rel,
                                     "actual": os.path.relpath(found, out_dir).replace("\\", "/")})
        if found:
            if rel not in present:
                present.append(rel)
        else:
            missing.append(rel)
    al = result.setdefault("contract_alignment", {})
    al["required_files"] = required_files
    al["satisfied_files"] = len(present)
    al["missing_files"] = missing
    al["materialized_files"] = materialised
    al["valid"] = not al.get("missing") and not missing
    if missing:
        result["status"] = "partial"
    return result


def compute_quality(plan: Dict[str, Any], checks: Dict[str, Any],
                    format_audit: Dict[str, Any]) -> Dict[str, Any]:
    """Measurable quality/quality-gain hooks for a fair base-vs-skill comparison.

    These are computed from the plan + real file audit (not asserted from thin
    air): evidence/notes coverage, overflow risk rate, point density, and how
    figures were actually handled. They give a baseline the same numbers to be
    compared against.
    """
    slides = [s for s in (plan.get("slides", []) or [])]
    non_title = [s for s in slides if s.get("kind") != "title"]
    n = len(non_title)
    ev_cov = sum(1 for s in non_title if s.get("evidence")) / n if n else 1.0
    notes_cov = sum(1 for s in non_title if (s.get("notes") or "").strip()) / n if n else 1.0
    pts = [len(s.get("points", []) or []) for s in non_title]
    avg_pts = sum(pts) / n if n else 0.0
    ov = (format_audit.get("overflow") or {}).get("per_page", []) or []
    ov_risk = sum(1 for r in ov if r.get("body_overflow_risk") or r.get("title_overflow_risk"))
    ov_rate = ov_risk / len(ov) if ov else 0.0
    fmap = plan.get("figure_map", {}) or {}
    all_f = {**(fmap.get("figures", {}) or {}), **(fmap.get("tables", {}) or {})}
    embedded = sum(1 for v in all_f.values() if v.get("classify") == "raster_embed")
    redraw = sum(1 for v in all_f.values() if v.get("classify") == "redraw")
    total_declared = len(set(plan.get("paper_figures", []) + plan.get("paper_tables", [])))
    cited_only = max(0, total_declared - embedded - redraw)
    return {
        "evidence_coverage": round(ev_cov, 3),
        "notes_coverage": round(notes_cov, 3),
        "avg_points_per_slide": round(avg_pts, 2),
        "overflow_risk_rate": round(ov_rate, 3),
        "figure_handling": {"embedded": embedded, "redrawable": redraw, "cited_only": cited_only},
        "slide_count": len(slides),
        "slide_limit": plan.get("slide_limit"),
        "check_errors": (checks.get("summary") or {}).get("error", 0),
        "note": ("computed from plan + real file audit; use the same fields on a "
                 "baseline run to evidence quality gain"),
    }


def write_json(path: str, obj: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
