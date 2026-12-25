"""Case discovery: tolerant parsing of /input/case.json into a TaskSpec."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

_TEMPLATE_KEYS = ["template", "template_path", "deck_template", "theme", "layout_template",
                  "target_template", "target_deck", "new_template", "output_template"]
_STARTING_KEYS = ["source_deck", "starting_deck", "input_deck", "existing_deck", "base_deck",
                  "initial_deck", "original_deck", "deck_path", "source_pptx", "input_pptx"]
_MIGRATE_HINTS = ("migrate", "migration", "starting_deck", "adapt", "edit", "reformat", "relayout")


@dataclass
class TaskSpec:
    case_id: str
    paper_path: Optional[str]
    template_path: Optional[str]
    audience: str
    time_minutes: Optional[int]
    slide_limit: Optional[int]
    output_contract: Any
    raw: Dict[str, Any]
    warnings: List[str] = field(default_factory=list)
    starting_deck_path: Optional[str] = None
    case_path: Optional[str] = None
    # "paper": draft a storyline from the paper (template only, if any);
    # "starting_deck": carry the existing deck's slides over onto the target template.
    content_source: str = "paper"


def _first(d: Dict[str, Any], keys: List[str], default: Any = None) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, "", []):
            v = d[k]
            if isinstance(v, list):
                v = v[0] if v else None
                if v is None:
                    continue
            return v
    return default


def discover(case: Dict[str, Any], base_dir: str) -> TaskSpec:
    warnings: List[str] = []
    case_id = str(_first(case, ["case_id", "caseId", "id", "name"], "unknown-case"))
    paper = _first(case, ["paper", "paper_path", "source", "manuscript", "materials"])
    template = _first(case, _TEMPLATE_KEYS)
    starting = _first(case, _STARTING_KEYS)
    audience = str(_first(case, ["audience", "target_audience"], "general"))
    time_min = _first(case, ["time_minutes", "duration_minutes", "talk_time", "minutes"])
    slide_limit = _first(case, ["slide_limit", "max_slides", "page_limit", "max_pages"])
    contract: Any = {}
    for k in ("output_contract", "contract", "outputContract"):
        if k in case and case[k] not in (None, "", {}):
            contract = case[k]
            break
    if not isinstance(contract, (dict, list)):
        contract = {}
    if isinstance(contract, list) and not contract:
        contract = {}
    hint = str(_first(case, ["content_source", "contentSource", "mode", "task_mode", "workflow"], "") or "").lower()

    def _resolve(p: Optional[str]) -> Optional[str]:
        if not p:
            return None
        return p if os.path.isabs(p) else os.path.join(base_dir, p)

    paper_path = _resolve(paper if isinstance(paper, str) else None)
    template_path = _resolve(template if isinstance(template, str) else None)
    starting_path = _resolve(starting if isinstance(starting, str) else None)

    # fall back to scanning the input dir for a paper / template / starting deck
    if not paper_path:
        paper_path = _find(base_dir, [".pdf", ".md", ".txt", ".tex"])
    pptx_files = _find_all(base_dir, [".pptx"])
    if not template_path and not starting_path:
        if len(pptx_files) == 1:
            template_path = pptx_files[0]
        elif len(pptx_files) >= 2:
            tpl = [p for p in pptx_files if any(k in os.path.basename(p).lower() for k in ("template", "模板", "layout"))]
            if len(tpl) == 1:
                template_path = tpl[0]
                others = [p for p in pptx_files if p != tpl[0]]
                if len(others) == 1:
                    starting_path = others[0]
                    warnings.append("two .pptx inputs found: %r used as template, %r treated as the starting deck"
                                    % (os.path.basename(tpl[0]), os.path.basename(others[0])))
            else:
                template_path = pptx_files[0]
                warnings.append("%d .pptx inputs found and none is named like a template; using %r as the template"
                                % (len(pptx_files), os.path.basename(pptx_files[0])))

    content_source = "paper"
    if starting_path and template_path and os.path.abspath(starting_path) != os.path.abspath(template_path):
        content_source = "starting_deck"
    elif starting_path and not template_path:
        # A lone deck is the template to reuse (legacy behaviour) unless the case
        # explicitly asks for migration/editing, in which case it is the content.
        if any(h in hint for h in _MIGRATE_HINTS):
            content_source = "starting_deck"
            warnings.append("starting deck given without a separate template: its slides are kept and re-laid out on its own master/layouts")
        else:
            template_path = starting_path
            warnings.append("starting deck used as the template (no separate target template given)")
    elif not starting_path and any(h in hint for h in _MIGRATE_HINTS) and template_path:
        warnings.append("case asks for migration/editing but no starting deck was found; drafting from the paper instead")
    if any(h in hint for h in _MIGRATE_HINTS) and starting_path and template_path \
            and os.path.abspath(starting_path) != os.path.abspath(template_path):
        content_source = "starting_deck"

    if not paper_path and content_source == "paper":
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
        starting_deck_path=starting_path if content_source == "starting_deck" else None,
        content_source=content_source,
    )


def _find(base_dir: str, exts: List[str]) -> Optional[str]:
    for p in _find_all(base_dir, exts):
        return p
    return None


def _find_all(base_dir: str, exts: List[str]) -> List[str]:
    out: List[str] = []
    for root, _dirs, files in os.walk(base_dir):
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() in exts:
                out.append(os.path.join(root, name))
    return out


def load_case(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)
