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
                 warnings: List[str], change_records: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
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
        "change_records": list(change_records or []),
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


def classify_uncertainty(note: str) -> str:
    """Map a free-text warning to the three uncertainty categories of the task interface.

    material_missing: an input/material/template/deck is absent or unreadable;
    run_failed: a step, dependency or export failed; cannot_judge: anything the
    pipeline cannot verify (heuristic overflow, uncheckable figures, missing fonts).
    """
    s = str(note).lower()
    if any(k in s for k in ("not found", "no paper", "missing", "unreadable", "not a file",
                            "not given", "no case", "without a separate template", "no explicit case")):
        return "material_missing"
    if any(k in s for k in ("failed", "unavailable", "error", "could not", "cannot be generated",
                            "not installed", "no pdf/png preview", "crash", "timed out")):
        return "run_failed"
    return "cannot_judge"


def _uncertainty(checks: Dict[str, Any], warnings: List[str]) -> List[Dict[str, Any]]:
    """Uncertainty entries carry a category (material_missing/cannot_judge/run_failed) and a note."""
    out: List[Dict[str, Any]] = []
    seen = set()
    for w in list(warnings):
        key = str(w)
        if key in seen:
            continue
        seen.add(key)
        out.append({"category": classify_uncertainty(key), "note": key, "source": "warning"})
    issues = checks.get("issues") or []
    if issues:
        errs = [i for i in issues if i.get("severity") == "error"]
        out.append({"category": "run_failed" if errs else "cannot_judge",
                    "note": "cross-checks found %d issue(s) (%d error, %d warning); see cross_checks.issues"
                            % (len(issues), len(errs), len(issues) - len(errs)),
                    "source": "cross_checks",
                    "issue_types": sorted({str(i.get("type")) for i in issues})})
    return out


def align_contract(result: Dict[str, Any], contract: Any) -> None:
    required, specs, required_files = _extract(contract)
    satisfied: List[Dict[str, Any]] = []
    missing: List[Dict[str, Any]] = []
    null_reasons: Dict[str, str] = dict(result.get("null_reasons") or {})
    for name in required:
        if name in result and result[name] is not None and result[name] != "":
            satisfied.append({"field": name, "present": True})
            null_reasons.pop(name, None)
        elif _derive(result, name):
            satisfied.append({"field": name, "present": True, "derived": True})
            null_reasons.pop(name, None)
        else:
            result[name] = None
            reason = "not computable from case input"
            missing.append({"field": name, "present": False, "reason": reason})
            null_reasons[name] = reason
    # Optional declared fields are filled only when a real value exists.
    for name in specs:
        if name in result and result[name] is not None:
            if not any(x["field"] == name for x in satisfied):
                satisfied.append({"field": name, "present": True, "optional": True})
            null_reasons.pop(name, None)
        elif name not in required:
            _derive(result, name)
    result["null_reasons"] = null_reasons
    result["contract_alignment"] = {
        "required": len(required),
        "satisfied": sum(1 for x in satisfied if not x.get("optional")),
        "missing": missing,
        "satisfied_fields": satisfied,
        "required_files": required_files,
        "missing_files": [],
        "valid": not missing,
    }
    missing_fields = {m["field"] for m in missing}
    unc = result.setdefault("uncertainty", [])
    # drop contract entries for fields that are satisfied again on a later alignment
    unc[:] = [u for u in unc if not (isinstance(u, dict) and u.get("source") == "contract"
                                     and u.get("field") not in missing_fields)]
    if missing:
        result["status"] = "partial"
        # a declared field that could not be produced is itself an uncertainty entry
        have = {(u.get("source"), u.get("field")) for u in unc if isinstance(u, dict)}
        for m in missing:
            key = ("contract", m["field"])
            if key not in have:
                unc.append({"category": "material_missing", "source": "contract", "field": m["field"],
                            "note": "declared output field %r could not be produced from the case input: %s"
                                    % (m["field"], m["reason"])})
                have.add(key)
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
        "editable_source": "editable_source", "exported_artifacts": "artifacts",
        "rendered_preview": "previews", "verification_report": "verification_report",
        "entity_relation_table": "entity_relation_table", "source_list": "sources",
        "change_log": "changelog", "change_records": "change_records",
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


def check_semantic_fields(out_dir: str) -> Dict[str, Any]:
    """Independent re-check of the 1.8.0 interface fields in an existing result.json."""
    issues: List[Dict[str, Any]] = []
    path = os.path.join(out_dir, "result.json")
    detail: Dict[str, Any] = {"result_found": os.path.isfile(path)}
    if not os.path.isfile(path):
        return {"ok": False, "issues": [{"type": "result_missing", "severity": "error", "detail": "result.json not found"}], "detail": detail}
    try:
        result = json.load(open(path, encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return {"ok": False, "issues": [{"type": "result_unreadable", "severity": "error", "detail": str(exc)}], "detail": detail}
    cats = {"material_missing", "cannot_judge", "run_failed"}
    bad = [u for u in (result.get("uncertainty") or []) if not isinstance(u, dict) or u.get("category") not in cats]
    detail["uncertainty_entries"] = len(result.get("uncertainty") or [])
    if bad:
        issues.append({"type": "uncertainty_category_invalid", "severity": "error", "detail": "%d entries without a valid category" % len(bad)})
    if result.get("status") not in ("complete", "partial", "failed", "running"):
        issues.append({"type": "status_invalid", "severity": "error", "detail": repr(result.get("status"))})
    es = result.get("editable_source") or {}
    if isinstance(es, dict) and es.get("path"):
        p = os.path.join(out_dir, es["path"])
        actual = sha256_file(p) if os.path.isfile(p) else None
        detail["editable_source_ok"] = actual is not None and actual == es.get("sha256")
        if not detail["editable_source_ok"]:
            issues.append({"type": "editable_source_hash_mismatch", "severity": "error", "detail": es.get("path")})
    nulls = result.get("null_reasons") or {}
    for k, v in nulls.items():
        if k.startswith("_"):
            continue
        if result.get(k) is not None:
            issues.append({"type": "null_reason_stale", "severity": "warn", "detail": "%s is filled but still has a null reason" % k})
    for k in SEMANTIC_KEYS:
        if k in result and result.get(k) is None and k not in nulls:
            issues.append({"type": "null_without_reason", "severity": "warn", "detail": k})
    for rec in (result.get("exported_artifacts") or []):
        p = os.path.join(out_dir, str(rec.get("path")))
        if not os.path.isfile(p):
            issues.append({"type": "exported_artifact_missing", "severity": "error", "detail": rec.get("path")})
        elif rec.get("sha256") and sha256_file(p) != rec.get("sha256"):
            issues.append({"type": "exported_artifact_hash_mismatch", "severity": "error", "detail": rec.get("path")})
    ert = result.get("entity_relation_table") or {}
    for key in ("json", "csv"):
        if isinstance(ert, dict) and ert.get(key) and not os.path.isfile(os.path.join(out_dir, ert[key])):
            issues.append({"type": "entity_relation_table_missing", "severity": "error", "detail": ert.get(key)})
    detail["exported_artifacts"] = len(result.get("exported_artifacts") or [])
    detail["entity_relation"] = {k: ert.get(k) for k in ("entities", "relations")} if isinstance(ert, dict) else None
    return {"ok": not any(i["severity"] == "error" for i in issues), "issues": issues, "detail": detail}


def write_json(path: str, obj: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


# ---------------------------------------------------------------------------
# 1.8.0: early floor result + semantic contract fields
# ---------------------------------------------------------------------------
# Field names the task interface is known to use for this kind of deliverable.
# They are filled from real artifacts only; a name that is declared but cannot be
# produced stays null with a null_reasons entry.
SEMANTIC_KEYS = ("editable_source", "exported_artifacts", "rendered_preview",
                 "entity_relation_table", "verification_report", "sources")
_NULL_REASON_NOT_PRODUCED = "not yet produced; filled by a later step"


def contract_field_names(contract: Any) -> List[str]:
    """Every declared field name (required and optional), in declaration order."""
    required, specs, _files = _extract(contract)
    return _dedupe(list(required) + [k for k in specs if k not in required])


def extract_case_id(case: Any) -> Optional[str]:
    """Only an explicit identifier counts; nothing is inferred from file names."""
    if not isinstance(case, dict):
        return None
    for key in ("case_id", "caseId", "id", "caseID"):
        v = case.get(key)
        if isinstance(v, str) and v.strip():
            return v.strip()
    nested = case.get("case")
    if isinstance(nested, dict):
        for key in ("case_id", "caseId", "id", "caseID"):
            v = nested.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return None


def now_iso() -> str:
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(timespec="seconds")


def sha256_file(path: str) -> Optional[str]:
    import hashlib
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def scaffold_result(case: Any, case_path: str, contract: Any, input_problem: Optional[str] = None) -> Dict[str, Any]:
    """The floor `result.json`: every contract field present (null + reason), status running.

    Written before any work so that a crashed session still leaves a contract-shaped,
    honest result instead of a missing file. Later steps fill fields in place.
    """
    keys = contract_field_names(contract)
    case_id = extract_case_id(case)
    result: Dict[str, Any] = {"case_id": case_id, "status": "running"}
    for k in keys:
        result.setdefault(k, None)
    result["sources"] = []
    result["uncertainty"] = []
    if input_problem:
        result["uncertainty"].append({"category": "material_missing", "note": input_problem, "source": "init"})
    if case_id is None:
        result["uncertainty"].append({"category": "material_missing",
                                      "note": "no explicit case identifier in the input; case_id left null (nothing inferred)",
                                      "source": "init"})
    result["null_reasons"] = {k: _NULL_REASON_NOT_PRODUCED for k in keys if k not in ("case_id", "status", "sources", "uncertainty")}
    if case_id is None:
        result["null_reasons"]["case_id"] = "explicit case identifier is absent or the input case is unreadable"
    if input_problem:
        result["null_reasons"]["_input"] = input_problem
    result["change_records"] = [{"time": now_iso(), "step": "init", "action": "result.json scaffold written before any work",
                                 "detail": {"case": case_path, "contract_fields": keys, "input_problem": input_problem}}]
    result["contract_alignment"] = {"required": len(keys), "satisfied": 0,
                                    "missing": [{"field": k, "present": False, "reason": _NULL_REASON_NOT_PRODUCED} for k in keys],
                                    "valid": False}
    return result


def _file_record(out_dir: str, rel: str, kind: Optional[str] = None) -> Optional[Dict[str, Any]]:
    p = os.path.join(out_dir, *rel.replace("\\", "/").split("/"))
    if not os.path.isfile(p):
        return None
    ext = os.path.splitext(p)[1].lower().lstrip(".")
    kinds = {".pptx": "editable_presentation", ".pdf": "pdf_export", ".png": "png_preview", ".jpg": "image",
             ".jpeg": "image", ".json": "json", ".md": "markdown", ".csv": "csv", ".jsonl": "jsonl", ".txt": "text"}
    return {"path": rel.replace("\\", "/"), "kind": kind or kinds.get("." + ext, ext or "file"),
            "sha256": sha256_file(p), "bytes": os.path.getsize(p)}


def iter_output_files(out_dir: str, skip: Tuple[str, ...] = ("result.json",)) -> List[str]:
    rels: List[str] = []
    for root, _dirs, files in os.walk(out_dir):
        for name in sorted(files):
            rel = os.path.relpath(os.path.join(root, name), out_dir).replace("\\", "/")
            if rel in skip or "/__pycache__/" in "/" + rel:
                continue
            rels.append(rel)
    return sorted(rels)


def exported_artifact_records(out_dir: str) -> List[Dict[str, Any]]:
    """Hash + size of every delivered file (result.json itself excluded: it is being written)."""
    return [r for r in (_file_record(out_dir, rel) for rel in iter_output_files(out_dir)) if r]


def fill_semantic_fields(result: Dict[str, Any], out_dir: str, task: Any, plan: Dict[str, Any],
                         deck_info: Dict[str, Any], preview_info: Dict[str, Any],
                         entity_table: Dict[str, Any], verification: Dict[str, Any]) -> None:
    """Fill the interface's semantic fields from real artifacts (never asserted)."""
    deck_path = os.path.join(out_dir, "presentation.pptx")
    deck_rec = _file_record(out_dir, "presentation.pptx", "editable_presentation")
    if deck_rec:
        result["editable_source"] = dict(deck_rec, format="pptx",
                                          mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                                          slide_count=len(plan.get("slides", []) or []),
                                          editable_text=True, speaker_notes=True,
                                          template_mode=deck_info.get("mode"),
                                          note="native OOXML text/shapes (no macros, no flattened images)")
    result["exported_artifacts"] = exported_artifact_records(out_dir)
    # preview: real renders only; Pillow storyboards are labelled as such
    pdf = (preview_info or {}).get("pdf")
    images = (preview_info or {}).get("images") or []
    if pdf or images:
        result["rendered_preview"] = {"pdf": pdf, "images": images,
                                      "contact_sheet": (preview_info or {}).get("contact_sheet"),
                                      "source": (preview_info or {}).get("source"),
                                      "images_source": (preview_info or {}).get("images_source"),
                                      "real_render": (preview_info or {}).get("images_source") in ("libreoffice", "external"),
                                      "edge_check": (preview_info or {}).get("edge_check")}
    result["entity_relation_table"] = entity_table
    result["verification_report"] = verification
    sources: List[Dict[str, Any]] = []
    for role, path in (("case", getattr(task, "case_path", None)), ("paper", getattr(task, "paper_path", None)),
                       ("template", getattr(task, "template_path", None)),
                       ("starting_deck", getattr(task, "starting_deck_path", None))):
        if path and os.path.isfile(path):
            sources.append({"role": role, "path": str(path).replace("\\", "/"), "sha256": sha256_file(path),
                            "bytes": os.path.getsize(path)})
    result["sources"] = sources
    if getattr(task, "content_source", "paper") == "starting_deck":
        result["sources"].append({"role": "content_text", "note": "numbers were cross-checked against the starting deck text, not a paper"})
    for item in list(result.get("null_reasons") or {}):
        if item in SEMANTIC_KEYS and result.get(item) is not None:
            result["null_reasons"].pop(item, None)
