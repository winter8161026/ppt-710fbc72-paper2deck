"""Versioning: per-slide diff, append-only change log, snapshots and rollback.

This implements the "演示稿迭代" breakthrough direction: every run records what
changed and why, snapshots the page plan, and lets a later run roll back to a
previous version. Diff is structural (per slide: title / points / notes /
evidence / figures), so two decks can be compared without a binary PPTX diff.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def diff_slide(a: Optional[Dict[str, Any]], b: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    a = a or {}
    b = b or {}
    changed = {}
    for key in ("kind", "title", "subtitle", "points", "notes", "evidence", "figures", "figure_refs"):
        if a.get(key) != b.get(key):
            changed[key] = {"before": a.get(key), "after": b.get(key)}
    return changed


def diff_plans(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Any]:
    bs = {i + 1: s for i, s in enumerate(before.get("slides", []) or [])}
    as_ = {i + 1: s for i, s in enumerate(after.get("slides", []) or [])}
    keys = sorted(set(bs) | set(as_))
    per_slide = []
    for k in keys:
        if k not in bs:
            per_slide.append({"slide": k, "added": True, "kind": as_[k].get("kind")})
        elif k not in as_:
            per_slide.append({"slide": k, "removed": True, "kind": bs[k].get("kind")})
        else:
            ch = diff_slide(bs[k], as_[k])
            if ch:
                per_slide.append({"slide": k, "kind": as_[k].get("kind"), "changed": ch})
    title_changed = before.get("title") != after.get("title")
    return {"title_changed": title_changed, "slides_changed": len(per_slide), "per_slide": per_slide}


def _versions_dir(work_dir: str) -> str:
    return os.path.join(work_dir, "versions")


def _next_version(work_dir: str) -> int:
    log = os.path.join(work_dir, "changelog.jsonl")
    n = 0
    if os.path.exists(log):
        with open(log, "r", encoding="utf-8") as fh:
            for line in fh:
                try:
                    n = max(n, int(json.loads(line).get("version", 0)))
                except (ValueError, json.JSONDecodeError):
                    continue
    return n + 1


def record_version(work_dir: str, plan: Dict[str, Any], diff: Dict[str, Any],
                   reason: str, summary: Dict[str, Any]) -> Dict[str, Any]:
    """Snapshot the plan and append a changelog entry. Returns the entry."""
    vdir = _versions_dir(work_dir)
    version = _next_version(work_dir)
    vn_dir = os.path.join(vdir, "v%03d" % version)
    os.makedirs(vn_dir, exist_ok=True)
    plan_path = os.path.join(vn_dir, "plan.json")
    with open(plan_path, "w", encoding="utf-8") as fh:
        json.dump(plan, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    entry = {
        "version": version,
        "timestamp": _now(),
        "reason": reason,
        "case_id": plan.get("case_id", ""),
        "slide_count": len(plan.get("slides", []) or []),
        "summary": summary,
        "diff": diff,
        "plan_snapshot": os.path.relpath(plan_path, work_dir).replace("\\", "/"),
    }
    with open(os.path.join(work_dir, "changelog.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def list_versions(work_dir: str) -> List[Dict[str, Any]]:
    log = os.path.join(work_dir, "changelog.jsonl")
    if not os.path.exists(log):
        return []
    out = []
    with open(log, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return out


def rollback_to(work_dir: str, version_id: int, out_plan_path: str) -> Dict[str, Any]:
    versions = list_versions(work_dir)
    entry = next((v for v in versions if v.get("version") == version_id), None)
    if entry is None:
        return {"ok": False, "reason": "version %d not found" % version_id}
    snap = os.path.join(work_dir, entry["plan_snapshot"].replace("/", os.sep))
    if not os.path.exists(snap):
        return {"ok": False, "reason": "snapshot file missing: %s" % entry["plan_snapshot"]}
    shutil.copyfile(snap, out_plan_path)
    return {"ok": True, "restored": entry["version"], "plan": out_plan_path}
