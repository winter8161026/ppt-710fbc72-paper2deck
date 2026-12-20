"""Case discovery: tolerant parsing of /input/case.json into a TaskSpec."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class TaskSpec:
    case_id: str
    paper_path: Optional[str]
    template_path: Optional[str]
    audience: str
    time_minutes: Optional[int]
    slide_limit: Optional[int]
    output_contract: Dict[str, Any]
    raw: Dict[str, Any]
    warnings: List[str] = field(default_factory=list)


def _first(d: Dict[str, Any], keys: List[str], default: Any = None) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default


def discover(case: Dict[str, Any], base_dir: str) -> TaskSpec:
    warnings: List[str] = []
    case_id = str(_first(case, ["case_id", "caseId", "id", "name"], "unknown-case"))
    paper = _first(case, ["paper", "paper_path", "source", "manuscript", "materials"])
    template = _first(case, ["template", "template_path", "deck_template", "theme",
                             "source_deck", "starting_deck", "input_deck",
                             "existing_deck", "base_deck", "initial_deck", "deck_path"])
    audience = str(_first(case, ["audience", "target_audience"], "general"))
    time_min = _first(case, ["time_minutes", "duration_minutes", "talk_time", "minutes"])
    slide_limit = _first(case, ["slide_limit", "max_slides", "page_limit", "max_pages"])
    contract = _first(case, ["output_contract", "contract", "outputContract"], {})
    if not isinstance(contract, dict):
        contract = {}

    def _resolve(p: Optional[str]) -> Optional[str]:
        if not p:
            return None
        return p if os.path.isabs(p) else os.path.join(base_dir, p)

    paper_path = _resolve(paper)
    template_path = _resolve(template)

    # fall back to scanning the input dir for a paper / template
    if not paper_path:
        paper_path = _find(base_dir, [".pdf", ".md", ".txt", ".tex"])
    if not template_path:
        template_path = _find(base_dir, [".pptx"])

    if not paper_path:
        warnings.append("no paper file found in case input")

    try:
        time_min = int(time_min) if time_min is not None else None
    except (TypeError, ValueError):
        warnings.append("invalid time_minutes value %r" % time_min)
        time_min = None
    try:
        slide_limit = int(slide_limit) if slide_limit is not None else None
    except (TypeError, ValueError):
        warnings.append("invalid slide_limit value %r" % slide_limit)
        slide_limit = None

    return TaskSpec(
        case_id=case_id, paper_path=paper_path, template_path=template_path,
        audience=audience, time_minutes=time_min, slide_limit=slide_limit,
        output_contract=contract, raw=case, warnings=warnings,
    )


def _find(base_dir: str, exts: List[str]) -> Optional[str]:
    for root, _dirs, files in os.walk(base_dir):
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() in exts:
                return os.path.join(root, name)
    return None


def load_case(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)
