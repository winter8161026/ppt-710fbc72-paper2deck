"""paper2deck command-line orchestration."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from typing import Any, Dict, Optional

from . import __version__, baseline, migrate
from .checks import check_result_files, run_checks
from .contract import (align_contract, apply_contract_files, build_result, check_semantic_fields,
                       compute_quality, contract_field_names, exported_artifact_records, fill_semantic_fields,
                       now_iso, scaffold_result, write_json)
from .deck import build_deck
from .discovery import TaskSpec, discover, load_case
from .editing import apply_edits, compress_plan, expand_points
from .evidence import build_evidence_map
from .figures import attach_figures_to_plan, generate_redraws, match_figures
from .format import audit as format_audit
from .golden import build_golden, check_golden
from .paper import PaperRecord, load_paper
from .preview import _render_edge_check, generate_previews
from .relations import build_entity_relation_table, write_entity_relation_files
from .storyline import draft_plan, normalize_plan
from .versioning import diff_plans, list_versions, record_version, rollback_to


def _resolve_input(path: str) -> tuple[str, str]:
    """Return (case_json_path, base_dir)."""
    path = os.path.abspath(path)
    if os.path.isdir(path):
        return os.path.join(path, "case.json"), path
    return path, os.path.dirname(path)


def _load_task(args) -> tuple[Dict[str, Any], TaskSpec, str]:
    """Discover the task and remember the case path for the sources record."""
    case_json, base_dir = _resolve_input(args.input)
    case = load_case(case_json)
    task = discover(case, base_dir)
    task.case_path = case_json
    return case, task, base_dir


def _write_floor(args, task: TaskSpec, previous: Optional[Dict[str, Any]] = None) -> None:
    """Write the contract-shaped floor result before any work (keeps earlier change_records)."""
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "result.json")
    if previous is None and os.path.isfile(path):
        try:
            previous = json.load(open(path, encoding="utf-8-sig"))
        except (OSError, ValueError):
            previous = None
    floor = scaffold_result(task.raw, task.case_path or "", task.output_contract)
    if isinstance(previous, dict):
        kept = [c for c in (previous.get("change_records") or []) if isinstance(c, dict)]
        # keep the earlier records; the scaffold's own init entry is only added once
        floor["change_records"] = kept + ([] if kept else floor["change_records"])
        # keep the earlier honest uncertainty notes; they are re-derived at the end
        floor["_previous_status"] = previous.get("status")
    floor["change_records"].append({"time": now_iso(), "step": "run", "action": "floor result written; building deck",
                                    "detail": {"case_id": task.case_id, "content_source": task.content_source}})
    write_json(path, floor)


def _write_verification(args_out: str, result: Dict[str, Any], checks: Dict[str, Any], golden: Dict[str, Any],
                        preview_info: Dict[str, Any], plan: Dict[str, Any]) -> Dict[str, Any]:
    """A standalone verification report (json + markdown) from the real check results."""
    summary = checks.get("summary") or {}
    deck_reader = checks.get("deck") or {}
    fa = result.get("format_audit") or {}
    edge = (preview_info or {}).get("edge_check") or {}
    report = {
        "schema": "paper2deck-verification/1",
        "status": result.get("status"),
        "cross_checks": {"summary": summary, "issues": checks.get("issues", [])},
        "deck_reader": deck_reader,
        "golden": {"summary": (golden or {}).get("summary")},
        "format_audit": {"overflow": {"checked_pages": (fa.get("overflow") or {}).get("checked_pages"),
                                      "pages_with_overflow_risk": (fa.get("overflow") or {}).get("pages_with_overflow_risk")},
                         "figures": (fa.get("figures") or {}).get("embedded"),
                         "consistency": fa.get("consistency")},
        "preview_edge_check": edge,
        "quality": result.get("quality"),
        "uncertainty": result.get("uncertainty"),
        "null_reasons": result.get("null_reasons"),
        "note": "technical verification only; scientific correctness of claims is not certified",
    }
    write_json(os.path.join(args_out, "verification_report.json"), report)
    lines = ["# Verification report", "",
             "- status: `%s`" % report["status"],
             "- cross-checks: %d issues (%d error, %d warning)" % (summary.get("total", 0), summary.get("error", 0), summary.get("warn", 0)),
             "- deck reader: %s" % ("ok, %s slide parts" % deck_reader.get("slide_parts") if deck_reader.get("ok") else "unavailable/failed"),
             "- golden standard: %s" % ((golden or {}).get("summary") or {}),
             "- overflow heuristic: %s of %s pages with risk" % ((fa.get("overflow") or {}).get("pages_with_overflow_risk"), (fa.get("overflow") or {}).get("checked_pages")),
             "- preview edge check: %s of %s slides with clip risk" % (edge.get("slides_with_clip_risk"), edge.get("slides_checked")),
             "- uncertainty entries: %d" % len(result.get("uncertainty") or []),
             "", "Issues:", ""]
    for i in checks.get("issues", [])[:200]:
        lines.append("- [%s] %s: %s" % (i.get("severity"), i.get("type"), i.get("detail")))
    with open(os.path.join(args_out, "verification_report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return {"json": "verification_report.json", "markdown": "verification_report.md", "status": report["status"],
            "summary": summary, "deck_reader_ok": deck_reader.get("ok"),
            "pages_with_overflow_risk": (fa.get("overflow") or {}).get("pages_with_overflow_risk"),
            "slides_with_clip_risk": edge.get("slides_with_clip_risk")}


def _migration(task: TaskSpec, out_dir: str):
    """Starting-deck migration: (plan, paper_like) or None when not applicable."""
    if task.content_source != "starting_deck" or not task.starting_deck_path:
        return None
    deck = migrate.read_deck(task.starting_deck_path, media_dir=os.path.join(out_dir, "migrated_media"))
    plan = migrate.plan_from_deck(deck, task)
    paper_like = PaperRecord(source=task.starting_deck_path, fmt="pptx", title=deck.get("title", ""),
                             full_text=migrate.deck_text(deck), pages=[],
                             warnings=list(deck.get("warnings", []) or []))
    return plan, paper_like


def cmd_inspect(args) -> int:
    case_json, base_dir = _resolve_input(args.input)
    case = load_case(case_json) if os.path.exists(case_json) else {}
    task = discover(case, base_dir)
    out = {"case_id": task.case_id, "paper": task.paper_path, "template": task.template_path,
           "starting_deck": task.starting_deck_path, "content_source": task.content_source,
           "audience": task.audience, "time_minutes": task.time_minutes,
           "slide_limit": task.slide_limit, "warnings": task.warnings}
    if task.paper_path and task.content_source == "paper":
        paper = load_paper(task.paper_path)
        out["paper"] = {
            "path": task.paper_path, "title": paper.title, "sections": [s.heading for s in paper.sections],
            "figure_count": len(paper.figures), "table_count": len(paper.tables),
            "figures": [f.label for f in paper.figures], "tables": [t.label for t in paper.tables],
            "warnings": paper.warnings,
        }
    if task.starting_deck_path:
        deck = migrate.read_deck(task.starting_deck_path)
        out["starting_deck_summary"] = {
            "path": task.starting_deck_path, "slide_count": len(deck["slides"]),
            "slides": [{"index": s["index"], "layout": s["layout"], "title": s["title"][:80],
                        "body_paragraphs": len(s["body"]), "has_notes": bool(s["notes"]),
                        "pictures": len(s["pictures"])} for s in deck["slides"]],
            "warnings": deck["warnings"],
        }
    write_json(args.out, out)
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_plan(args) -> int:
    case_json, base_dir = _resolve_input(args.input)
    case = load_case(case_json)
    task = discover(case, base_dir)
    mig = _migration(task, args.out if getattr(args, "out", None) else base_dir)
    if mig:
        plan = mig[0]
    else:
        paper = load_paper(task.paper_path) if task.paper_path else None
        plan = draft_plan(paper, task) if paper else {"title": "", "slides": [], "case_id": task.case_id}
    write_json(args.out, plan)
    print(json.dumps({"case_id": task.case_id, "slides": len(plan.get("slides", [])),
                      "content_source": plan.get("content_source", "paper")}, ensure_ascii=False))
    return 0


def _load_plan(args, task: TaskSpec) -> Dict[str, Any]:
    if getattr(args, "plan", None) and os.path.exists(args.plan):
        with open(args.plan, "r", encoding="utf-8-sig") as fh:
            return normalize_plan(json.load(fh))
    return None


def _load_prev_plan(work_dir: str) -> Optional[Dict[str, Any]]:
    p = os.path.join(work_dir, "plan.json")
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8-sig") as fh:
                return normalize_plan(json.load(fh))
        except (ValueError, json.JSONDecodeError):
            return None
    return None


def _run_plan(plan: Dict[str, Any], args, task: TaskSpec, paper, base_dir: str, reason: str) -> int:
    t_start = time.time()
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.work, exist_ok=True)
    # 1.8.0: the contract-shaped floor result exists before any building starts.
    _write_floor(args, task)
    try:
        prev_records = json.load(open(os.path.join(args.out, "result.json"), encoding="utf-8-sig")).get("change_records") or []
    except (OSError, ValueError):
        prev_records = []
    plan.setdefault("case_id", task.case_id)
    plan.setdefault("slide_limit", task.slide_limit)

    # Figure/table images: attach real files and classify raster-embed / redraw / cite.
    # Migrated slides already carry the starting deck's own pictures.
    migrated = plan.get("content_source") == "starting_deck"
    if migrated:
        for s in plan.get("slides", []) or []:
            for f in s.get("figures", []) or []:
                if not f.get("abs_path") and f.get("path"):
                    cand = os.path.join(args.out, str(f["path"]).replace("/", os.sep))
                    if os.path.isfile(cand):
                        f["abs_path"] = cand
        matched, redraw_results = {"figures": {}, "tables": {}}, {}
    else:
        matched = match_figures(paper, base_dir) if paper else {"figures": {}, "tables": {}}
        redraw_results = generate_redraws(matched, base_dir, args.out) if paper else {}
        attach_figures_to_plan(plan, matched, base_dir)
    plan["figure_map"] = matched
    plan["figure_redraws"] = redraw_results
    plan["paper_figures"] = [f.label for f in paper.figures] if paper else []
    plan["paper_tables"] = [t.label for t in paper.tables] if paper else []

    deck_path = os.path.join(args.out, "presentation.pptx")
    deck_info = build_deck(plan, deck_path, template_path=task.template_path)
    # abs_path was only needed for image embedding; keep the portable relpath in outputs.
    for _s in plan.get("slides", []) or []:
        for _f in _s.get("figures", []) or []:
            _f.pop("abs_path", None)

    evidence_map = build_evidence_map(plan, paper) if paper else {"slides": []}
    checks = (run_checks(plan, paper, deck_path, skip_ref_checks=migrated) if paper
              else run_checks(plan, _DummyPaper(), deck_path))

    # Page-level golden standard: derive a source-anchored per-page reference and
    # self-check the plan against it. Violations are real check errors and lower
    # the aggregate status like any other failed verification.
    golden = build_golden(plan, paper)
    golden_issues = check_golden(plan, golden)
    if golden_issues:
        checks.setdefault("issues", []).extend(golden_issues)
        checks["summary"] = {
            "total": len(checks["issues"]),
            "error": sum(1 for i in checks["issues"] if i.get("severity") == "error"),
            "warn": sum(1 for i in checks["issues"] if i.get("severity") == "warn"),
        }

    artifacts = {"deck": "presentation.pptx", "plan": "plan.json", "evidence": "evidence.json",
                 "report": "report.md", "result": "result.json", "golden": "golden.json"}
    warnings = list(task.warnings) + (paper.warnings if paper else []) + list(plan.get("warnings", []) or [])
    preview_info = generate_previews(plan, args.out, deck_path,
                                     slide_size=deck_info.get("template_slide_size"),
                                     renderer=getattr(args, "renderer", None))
    if preview_info.get("external_renderer"):
        artifacts["external_renderer"] = preview_info["external_renderer"]
    if preview_info.get("pdf"):
        artifacts["preview_pdf"] = preview_info["pdf"]
    if preview_info.get("images"):
        artifacts["preview_images"] = preview_info["images"]
    if preview_info.get("contact_sheet"):
        artifacts["preview_contact_sheet"] = preview_info["contact_sheet"]
    artifacts["preview_info"] = preview_info
    warnings += list(preview_info.get("warnings") or [])
    if not preview_info.get("pdf") and not preview_info.get("images"):
        checks["issues"].append({"type": "preview_unavailable", "severity": "error",
                                 "detail": "no PDF/PNG preview could be generated; install Pillow, provide LibreOffice, "
                                           "or pass --renderer \"<office renderer command> {pptx} {outdir}\""})
        checks["summary"] = {
            "total": len(checks["issues"]),
            "error": sum(1 for i in checks["issues"] if i.get("severity") == "error"),
            "warn": sum(1 for i in checks["issues"] if i.get("severity") == "warn"),
        }
    result = build_result(plan, deck_info, evidence_map, checks, task.output_contract, artifacts, warnings,
                          change_records=prev_records)
    result["content_source"] = plan.get("content_source", "paper")
    if migrated:
        result["starting_deck"] = plan.get("starting_deck")
    result["format_audit"] = format_audit(plan, deck_info, deck_path)
    result["golden"] = golden
    result["quality"] = compute_quality(plan, checks, result["format_audit"])
    result["timing"] = {"run_seconds": round(time.time() - t_start, 2),
                        "note": "wall-clock for this run/edit (plan + deck + checks + previews + versioning)"}
    result["change_records"].append({"time": now_iso(), "step": "build", "action": "deck built and checked",
                                     "detail": {"slides": len(plan.get("slides", []) or []), "issues": checks["summary"],
                                                "preview_source": (preview_info or {}).get("source")}})

    # Versioning: diff against the previous work plan, snapshot this plan, and
    # record an append-only changelog entry so the deck can be compared/rolled back.
    prev_plan = _load_prev_plan(args.work)
    diff = diff_plans(prev_plan or {"slides": []}, plan)
    entry = record_version(args.work, plan, diff, reason,
                           {"status": result["status"], "slides": len(plan.get("slides", []) or []),
                            "issues": checks["summary"]})
    result["version"] = {"version": entry["version"], "reason": entry["reason"],
                         "timestamp": entry["timestamp"], "diff": diff,
                         "changelog": "changelog.jsonl", "snapshot": entry["plan_snapshot"]}

    # Mirror the append-only version evidence into /app/output as well as
    # /app/work, so a reviewer of the delivered bundle can inspect the
    # changelog, per-version plan snapshots, current diff and run log without
    # needing the scratch work directory.
    versions_out = os.path.join(args.out, "versions")
    os.makedirs(versions_out, exist_ok=True)
    work_versions = os.path.join(args.work, "versions")
    if os.path.isdir(work_versions):
        shutil.copytree(work_versions, versions_out, dirs_exist_ok=True)
    write_json(os.path.join(args.out, "diff.json"), diff)
    shutil.copyfile(os.path.join(args.work, "changelog.jsonl"),
                    os.path.join(args.out, "changelog.jsonl"))
    all_entries = list_versions(args.work)
    with open(os.path.join(args.out, "run_log.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for ve in all_entries:
            fh.write(json.dumps({"version": ve.get("version"), "timestamp": ve.get("timestamp"),
                                 "reason": ve.get("reason"), "case_id": ve.get("case_id"),
                                 "slide_count": ve.get("slide_count"), "summary": ve.get("summary"),
                                 "diff": ve.get("diff"), "plan_snapshot": ve.get("plan_snapshot")},
                                ensure_ascii=False) + "\n")
    artifacts["changelog"] = "changelog.jsonl"
    artifacts["run_log"] = "run_log.jsonl"
    artifacts["diff"] = "diff.json"
    artifacts["versions"] = "versions"
    # Make the newly added iteration fields available to a contract that asks
    # for them; align_contract ran inside build_result before these existed.
    result["changelog"] = "changelog.jsonl"
    result["run_log"] = "run_log.jsonl"
    result["diff"] = diff
    result["versions"] = "versions"
    align_contract(result, task.output_contract)

    write_json(os.path.join(args.work, "plan.json"), plan)
    write_json(os.path.join(args.out, "plan.json"), plan)
    write_json(os.path.join(args.out, "evidence.json"), evidence_map)
    write_json(os.path.join(args.out, "golden.json"), golden)
    _write_report(args.out, plan, deck_info, checks, evidence_map, warnings)
    # Contract-declared output files are checked only after every real artifact
    # has been written.  Known equivalent artifacts may be materialised under a
    # contract filename; anything unavailable is reported honestly.
    apply_contract_files(result, task.output_contract, args.out, artifacts)
    # 1.8.0: semantic interface fields from real artifacts (entity–relation table,
    # verification report, exported artifact hashes, sources, editable source, preview).
    table = build_entity_relation_table(plan, evidence_map, paper, deck_info, deck_path)
    entity_ref = write_entity_relation_files(table, args.out)
    verification_ref = {"json": "verification_report.json", "markdown": "verification_report.md"}
    fill_semantic_fields(result, args.out, task, plan, deck_info, preview_info, entity_ref, verification_ref)
    align_contract(result, task.output_contract)
    # the verification report records the final status; then the artifact list is refreshed
    result["verification_report"] = _write_verification(args.out, result, checks, golden, preview_info, plan)
    result["exported_artifacts"] = exported_artifact_records(args.out)
    result["change_records"].append({"time": now_iso(), "step": "result", "action": "semantic contract fields filled",
                                     "detail": {"entities": entity_ref["entities"], "relations": entity_ref["relations"],
                                                "exported_files": len(result["exported_artifacts"])}})
    align_contract(result, task.output_contract)
    result.pop("_previous_status", None)
    write_json(os.path.join(args.out, "result.json"), result)
    apply_contract_files(result, task.output_contract, args.out, artifacts)
    write_json(os.path.join(args.out, "result.json"), result)

    print(json.dumps({"case_id": plan.get("case_id"), "status": result["status"],
                      "slides": len(plan.get("slides", [])), "deck": deck_info["mode"],
                      "version": entry["version"], "issues": checks["summary"]}, ensure_ascii=False))
    return 0 if result["status"] == "complete" else 3


def cmd_init(args) -> int:
    """Step 0: write the contract-shaped floor result before anything else."""
    case_json, base_dir = _resolve_input(args.input)
    task = None
    problem = None
    case: Dict[str, Any] = {}
    if not os.path.isfile(case_json):
        problem = "input case file not found at %s" % case_json
        class _T:  # minimal stand-in so the floor still carries the field list
            raw, case_path, output_contract, case_id, content_source = {}, case_json, {}, None, "paper"
        task = _T()
    else:
        case, task, base_dir = _load_task(args)
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.work, exist_ok=True)
    floor = scaffold_result(task.raw, case_json, task.output_contract, input_problem=problem)
    floor["change_records"].append({"time": now_iso(), "step": "init", "action": "init command",
                                    "detail": {"content_source": getattr(task, "content_source", None)}})
    path = os.path.join(args.out, "result.json")
    if os.path.isfile(path) and not getattr(args, "force", False):
        try:
            prev = json.load(open(path, encoding="utf-8-sig"))
            if prev.get("status") not in (None, "running", "partial") or prev.get("artifacts"):
                print(json.dumps({"status": "kept_existing", "result": path,
                                  "note": "existing result.json has progressed; use --force to reset"}, ensure_ascii=False))
                return 0
        except (OSError, ValueError):
            pass
    write_json(path, floor)
    print(json.dumps({"status": "scaffold_written", "result": path, "case_id": floor["case_id"],
                      "contract_fields": contract_field_names(task.output_contract), "input_problem": problem},
                     ensure_ascii=False))
    return 2 if problem else 0


def cmd_run(args) -> int:
    case, task, base_dir = _load_task(args)
    paper = load_paper(task.paper_path) if task.paper_path else None
    # Starting-deck migration supplies both the base plan and the text used for
    # number cross-checks (the deck itself, not the paper).
    mig = _migration(task, args.out)
    if mig:
        paper = mig[1]
    # Prefer an explicit --plan, then the work-dir plan (so edits/rollback are
    # reproducible with a plain `run`), then a migration plan or a fresh draft.
    base_plan = mig[0] if mig else (draft_plan(paper, task) if paper else {"title": "", "slides": []})
    plan = _load_plan(args, task) or _load_prev_plan(args.work) or base_plan
    return _run_plan(plan, args, task, paper, base_dir, getattr(args, "reason", "") or "run")


def cmd_edit(args) -> int:
    case, task, base_dir = _load_task(args)
    paper = load_paper(task.paper_path) if task.paper_path else None
    mig = _migration(task, args.out)
    if mig:
        paper = mig[1]
    plan = _load_prev_plan(args.work)
    if plan is None:
        plan = mig[0] if mig else (draft_plan(paper, task) if paper else {"title": "", "slides": []})
    edits: List[Dict[str, Any]] = []
    if getattr(args, "edit_file", None) and os.path.exists(args.edit_file):
        with open(args.edit_file, "r", encoding="utf-8-sig") as fh:
            loaded = json.load(fh)
        edits = loaded if isinstance(loaded, list) else loaded.get("edits", [])
    plan, log = apply_edits(plan, edits)
    if getattr(args, "compress", False):
        plan, _ = compress_plan(plan)
    if getattr(args, "expand_file", None) and os.path.exists(args.expand_file):
        with open(args.expand_file, "r", encoding="utf-8-sig") as fh:
            exp = json.load(fh)
        for e in (exp if isinstance(exp, list) else exp.get("expand", [])):
            plan, _ = expand_points(plan, int(e.get("index", 1)), e.get("points", []))
    reason = getattr(args, "reason", "") or "edit"
    print(json.dumps({"edits_applied": len(log), "reason": reason}, ensure_ascii=False))
    return _run_plan(plan, args, task, paper, base_dir, reason)


def cmd_versions(args) -> int:
    versions = list_versions(args.work)
    out: Dict[str, Any] = {"versions": versions, "count": len(versions)}
    if getattr(args, "rollback", None) is not None:
        out["rollback"] = rollback_to(args.work, int(args.rollback),
                                      os.path.join(args.work, "plan.json"))
    if getattr(args, "out", None):
        write_json(args.out, out)
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_check(args) -> int:
    case_json, base_dir = _resolve_input(args.input)
    case = load_case(case_json)
    task = discover(case, base_dir)
    task.case_path = case_json
    paper = load_paper(task.paper_path) if task.paper_path else None
    deck_path = os.path.join(args.out, "presentation.pptx")
    plan_path = os.path.join(args.out, "plan.json")
    plan = normalize_plan(json.load(open(plan_path, encoding="utf-8-sig"))) if os.path.exists(plan_path) else {"slides": []}
    migrated = plan.get("content_source") == "starting_deck"
    if migrated and task.starting_deck_path and os.path.isfile(task.starting_deck_path):
        # number checks run against the starting deck's own text; figure-index
        # checks do not apply (same rule as `run`)
        src = migrate.read_deck(task.starting_deck_path)
        paper = PaperRecord(source=task.starting_deck_path, fmt="pptx", title=src.get("title", ""),
                            full_text=migrate.deck_text(src), pages=[], warnings=list(src.get("warnings", []) or []))
    checks = run_checks(plan, paper or _DummyPaper(), deck_path, skip_ref_checks=migrated)
    result_check = check_result_files(args.out)
    checks.setdefault("issues", []).extend(result_check.get("issues", []))
    semantic = check_semantic_fields(args.out)
    checks.setdefault("issues", []).extend(semantic.get("issues", []))
    checks["semantic_fields"] = semantic
    checks["summary"] = {
        "total": len(checks["issues"]),
        "error": sum(1 for i in checks["issues"] if i.get("severity") == "error"),
        "warn": sum(1 for i in checks["issues"] if i.get("severity") == "warn"),
    }
    checks["result_check"] = result_check
    print(json.dumps(checks, ensure_ascii=False))
    return 0 if checks["summary"]["error"] == 0 else 3


class _DummyPaper:
    def __init__(self):
        self.full_text = ""
        self.figures = []
        self.tables = []
        self.warnings = []


def _write_report(out_dir: str, plan: Dict[str, Any], deck_info: Dict[str, Any],
                  checks: Dict[str, Any], evidence_map: Dict[str, Any], warnings: List[str]) -> None:
    lines = ["# paper2deck 运行报告", "",
             "- case_id: %s" % plan.get("case_id", ""),
             "- 标题: %s" % plan.get("title", ""),
             "- 页数: %d" % len(plan.get("slides", [])),
             "- 生成方式: %s" % deck_info.get("mode", ""),
             "- 检查: %s" % json.dumps(checks.get("summary", {}), ensure_ascii=False),
             "", "## 页面"]
    for i, s in enumerate(plan.get("slides", []), start=1):
        ev = "; ".join(e.get("ref", "") for e in (s.get("evidence", []) or []))
        lines.append("%d. [%s] %s  (证据: %s)" % (i, s.get("kind"), s.get("title", ""), ev or "无"))
    lines += ["", "## 警告"]
    for w in warnings:
        lines.append("- %s" % w)
    if not warnings:
        lines.append("- （无）")
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def cmd_attach_preview(args) -> int:
    """Register PDF/PNG previews produced by an EXTERNAL renderer.

    The platform runtime may expose an office renderer (e.g. `office-renderer`)
    instead of a PATH-level soffice.  When the Agent has rendered
    presentation.pptx with such a tool, this command copies the real PDF/PNGs
    into preview/, runs the edge-clip check on the real PNGs, and records the
    preview source honestly in result.json.  It never renders anything itself.
    """
    out_dir = args.out
    pdir = os.path.join(out_dir, "preview")
    os.makedirs(pdir, exist_ok=True)
    result_path = os.path.join(out_dir, "result.json")
    if not os.path.exists(result_path):
        print(json.dumps({"ok": False, "error": "result.json not found: run `run` before attach-preview"}, ensure_ascii=False))
        return 2
    with open(result_path, "r", encoding="utf-8-sig") as fh:
        result = json.load(fh)
    pdf_rel, images = None, []
    if args.pdf:
        with open(args.pdf, "rb") as fh:
            head = fh.read(5)
        if head != b"%PDF-":
            print(json.dumps({"ok": False, "error": "not a PDF file: %s" % args.pdf}, ensure_ascii=False))
            return 2
        shutil.copyfile(args.pdf, os.path.join(pdir, "presentation.pdf"))
        pdf_rel = "preview/presentation.pdf"
    if args.png_dir and os.path.isdir(args.png_dir):
        for name in sorted(os.listdir(args.png_dir)):
            if not name.lower().endswith(".png"):
                continue
            src = os.path.join(args.png_dir, name)
            with open(src, "rb") as fh:
                if fh.read(8) != b"\x89PNG\r\n\x1a\n":
                    continue
            dst = "slide_%02d.png" % (len(images) + 1)
            shutil.copyfile(src, os.path.join(pdir, dst))
            images.append("preview/" + dst)
    if not pdf_rel and not images:
        print(json.dumps({"ok": False, "error": "no PDF/PNG supplied (--pdf / --png-dir)"}, ensure_ascii=False))
        return 2
    info: Dict[str, Any] = {"source": args.source, "pdf": pdf_rel, "images": images, "office": args.source,
                            "fonts_used": [], "warnings": []}
    old = result.get("preview") or {}
    if not images and old.get("images"):
        info["images"] = old["images"]
        info["warnings"].append("PNG pages kept from previous source %r; only the PDF was replaced" % old.get("source"))
    try:
        edge = _render_edge_check(pdir, info["images"])
        info["edge_check"] = edge
        if edge.get("any_clip_risk"):
            info["warnings"].append("rendered PNGs show ink touching slide edges on %s page(s): possible text/shape clip"
                                    % edge.get("slides_with_clip_risk"))
    except Exception as exc:  # noqa: BLE001
        info["warnings"].append("edge check unavailable: %s" % exc)
    info["warnings"].append("previews registered from an external renderer (%s); they were not produced by this Skill" % args.source)
    result["preview"] = info
    result.setdefault("external_previews", []).append({"source": args.source, "pdf": args.pdf, "png_dir": args.png_dir})
    write_json(result_path, result)
    print(json.dumps({"ok": True, "preview": info}, ensure_ascii=False))
    return 0


def cmd_compare(args) -> int:
    """Base-vs-skill comparison: build reproducible baselines from the same input and
    measure them with the same metrics as the Skill's deck (run `run` first)."""
    case_json, base_dir = _resolve_input(args.input)
    task = discover(load_case(case_json) if os.path.exists(case_json) else {}, base_dir)
    out = args.out
    plan_path = os.path.join(out, "plan.json")
    result_path = os.path.join(out, "result.json")
    deck_path = os.path.join(out, "presentation.pptx")
    for p in (plan_path, result_path, deck_path):
        if not os.path.isfile(p):
            print(json.dumps({"ok": False, "error": "missing %s -- run `run` first" % p}, ensure_ascii=False))
            return 2
    with open(plan_path, encoding="utf-8-sig") as fh:
        plan = json.load(fh)
    with open(result_path, encoding="utf-8-sig") as fh:
        result = json.load(fh)
    source_slides = None
    text = ""
    if plan.get("content_source") == "starting_deck" and task.starting_deck_path:
        source_slides = migrate.read_deck(task.starting_deck_path).get("slides", [])
    else:
        paper = load_paper(task.paper_path) if task.paper_path else None
        text = paper.full_text if paper else ""
    cmp = baseline.compare(plan, deck_path, text, plan.get("title", ""), out,
                           template_path=task.template_path, source_slides=source_slides,
                           skill_seconds=(result.get("timing") or {}).get("run_seconds"))
    write_json(os.path.join(out, "baseline_comparison.json"), cmp)
    result["baseline_comparison"] = {
        "file": "baseline_comparison.json", "note": cmp["note"],
        "skill": cmp["skill"], "baseline_paragraph_split": cmp["baseline_paragraph_split"],
        "deltas_skill_minus_baseline": cmp["deltas_skill_minus_baseline"],
        "manual_review_pages": cmp["manual_review_pages"],
        "baseline_python_pptx": {k: v for k, v in cmp["baseline_python_pptx"].items() if k != "metrics"},
    }
    write_json(result_path, result)
    print(json.dumps({"ok": True, "file": "baseline_comparison.json",
                      "deltas": cmp["deltas_skill_minus_baseline"],
                      "manual_review_pages": cmp["manual_review_pages"],
                      "python_pptx_baseline": cmp["baseline_python_pptx"].get("ok")}, ensure_ascii=False))
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="paper2deck", description="论文转学术 PPT")
    sub = p.add_subparsers(dest="command", required=True)
    ini = sub.add_parser("init", help="write the contract-shaped floor result.json before any work")
    ini.add_argument("--input", required=True); ini.add_argument("--out", required=True); ini.add_argument("--work", required=True)
    ini.add_argument("--force", action="store_true"); ini.set_defaults(func=cmd_init)
    i = sub.add_parser("inspect"); i.add_argument("--input", required=True); i.add_argument("--out", required=True); i.set_defaults(func=cmd_inspect)
    pl = sub.add_parser("plan"); pl.add_argument("--input", required=True); pl.add_argument("--out", required=True); pl.set_defaults(func=cmd_plan)
    r = sub.add_parser("run"); r.add_argument("--input", required=True); r.add_argument("--out", required=True)
    r.add_argument("--work", required=True); r.add_argument("--plan", default=None)
    r.add_argument("--reason", default=None); r.add_argument("--json", action="store_true")
    r.add_argument("--renderer", default=None,
                   help="external office renderer command template with {pptx} and {outdir} placeholders "
                        "(e.g. \"office-renderer --to pdf --png --out {outdir} {pptx}\"); also read from $OFFICE_RENDERER_CMD")
    r.set_defaults(func=cmd_run)
    e = sub.add_parser("edit"); e.add_argument("--input", required=True); e.add_argument("--out", required=True)
    e.add_argument("--work", required=True); e.add_argument("--edit-file", default=None)
    e.add_argument("--compress", action="store_true"); e.add_argument("--expand-file", default=None)
    e.add_argument("--reason", default=None); e.set_defaults(func=cmd_edit)
    v = sub.add_parser("versions"); v.add_argument("--work", required=True)
    v.add_argument("--rollback", default=None); v.add_argument("--out", default=None); v.set_defaults(func=cmd_versions)
    c = sub.add_parser("check"); c.add_argument("--input", required=True); c.add_argument("--out", required=True); c.set_defaults(func=cmd_check)
    ap = sub.add_parser("attach-preview", help="register PDF/PNG previews rendered by an external office renderer")
    ap.add_argument("--out", required=True); ap.add_argument("--pdf", default=None)
    ap.add_argument("--png-dir", dest="png_dir", default=None)
    ap.add_argument("--source", default="external_renderer")
    ap.set_defaults(func=cmd_attach_preview)
    cm = sub.add_parser("compare", help="build reproducible baselines from the same input and compare metrics (run first)")
    cm.add_argument("--input", required=True); cm.add_argument("--out", required=True); cm.set_defaults(func=cmd_compare)
    sub.add_parser("version").set_defaults(func=lambda a: print(__version__) or 0)
    return p


def main(argv=None) -> int:
    args = build_arg_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
