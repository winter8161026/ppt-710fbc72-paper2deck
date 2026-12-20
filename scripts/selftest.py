"""Deterministic self-test for paper2deck (pure standard library).

Run from the package root:

    python scripts/selftest.py

Exit code 0 = all passed. LOCAL SYNTHETIC checks only; not the platform's hidden
cases, not an official score.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import uuid
import zipfile
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from paper2deck.cli import cmd_edit, cmd_run  # noqa: E402
from paper2deck.versioning import rollback_to  # noqa: E402

PAPER = """# Learning-based Cell Segmentation for Cryo-EM

## Abstract
Cryo-EM segmentation remains challenging due to low contrast. We propose a residual U-Net that achieves 0.91 Dice on the EMPIAR-10025 dataset. The method improves segmentation accuracy by 12% over baseline.

## Introduction
Cell segmentation is essential for cryo-EM analysis. However, existing methods fail on low-contrast images.

## Methods
We trained a residual U-Net with 32 layers on 1,200 images at 0.4 nm resolution. The loss combines Dice and cross-entropy.

## Results
Figure 1. Segmentation examples on EMPIAR-10025. The model achieves 0.91 Dice.
Figure 2. Ablation study showing a 12% improvement over baseline.
Table 1. Quantitative comparison with state-of-the-art methods.

## Discussion
Our method is limited to 2D images and may not generalise to 3D tomograms. Future work will extend to 3D.

## Conclusion
We present a residual U-Net that achieves 0.91 Dice, outperforming baselines by 12%.
"""


def _tmpdir():
    d = os.path.join(tempfile.gettempdir(), "p2d-selftest-" + uuid.uuid4().hex[:10])
    os.makedirs(d, exist_ok=True)
    return d


def _run_case(extra_case: dict = None) -> dict:
    tmp = _tmpdir()
    inp = os.path.join(tmp, "input")
    os.makedirs(inp, exist_ok=True)
    with open(os.path.join(inp, "paper.md"), "w", encoding="utf-8") as fh:
        fh.write(PAPER)
    case = {"case_id": "PPT-SYN-001", "paper": "paper.md", "audience": "同行研究者",
            "time_minutes": 10, "slide_limit": 10,
            "output_contract": {"required": ["case_id", "status", "deck", "slide_count", "evidence_map"]}}
    if extra_case:
        case.update(extra_case)
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    out = os.path.join(tmp, "out")
    work = os.path.join(tmp, "work")
    os.makedirs(out, exist_ok=True)
    os.makedirs(work, exist_ok=True)
    args = argparse.Namespace(input=inp, out=out, work=work, plan=None, json=False)
    code = cmd_run(args)
    with open(os.path.join(out, "result.json"), encoding="utf-8") as fh:
        result = json.load(fh)
    result["_code"] = code
    result["_tmp"] = tmp
    result["_deck"] = os.path.join(out, "presentation.pptx")
    return result


def _zip_names(deck: str):
    with zipfile.ZipFile(deck, "r") as zf:
        return zf.namelist()


def test_full_pipeline():
    r = _run_case()
    assert r["status"] == "complete", r.get("uncertainty")
    assert r["slide_count"] >= 5, r["slide_count"]
    assert r["_code"] == 0
    names = _zip_names(r["_deck"])
    assert "[Content_Types].xml" in names
    assert any(n.startswith("ppt/slides/slide") and n.endswith(".xml") for n in names)
    assert any(n.startswith("ppt/notesSlides/notesSlide") for n in names)
    # all XML well-formed
    with zipfile.ZipFile(r["_deck"]) as zf:
        for n in names:
            if n.endswith((".xml", ".rels")):
                ET.fromstring(zf.read(n))
    # evidence map present per slide
    assert r["evidence_map"]["slides"], "evidence map empty"
    # real preview artifacts from the same plan (Pillow or LibreOffice)
    assert r.get("preview_pdf") and os.path.isfile(os.path.join(r["_tmp"], "out", r["preview_pdf"])), r.get("preview_pdf")
    assert r.get("preview_images"), "preview images missing"
    for rel in r["preview_images"]:
        assert os.path.getsize(os.path.join(r["_tmp"], "out", rel)) > 0, rel
    assert os.path.isfile(os.path.join(r["_tmp"], "out", "preview", "presentation.pdf"))
    # no number-not-found errors (0.91, 12% are in paper)
    errors = [i for i in r["cross_checks"]["issues"] if i.get("severity") == "error"]
    assert not errors, errors
    # figure refs cross-check: cited figures 1,2 exist
    shutil.rmtree(r["_tmp"], ignore_errors=True)


def test_figure_ref_missing():
    # put a bogus figure number in the plan: it must be flagged
    r = _run_case()
    # edit the plan.json then re-run check path is exercised via cross_check directly
    from paper2deck.paper import parse
    from paper2deck.evidence import cross_check_figure_refs
    rec = parse(PAPER, "paper.md", "md")
    plan = {"slides": [{"title": "x", "points": ["see Figure 9"], "evidence": [{"type": "figure", "ref": "Figure 9"}]}]}
    issues = cross_check_figure_refs(plan, rec)
    assert any(i["type"] == "figure_ref_missing" for i in issues), issues
    # an empty paper figure index must not silently pass a cited figure
    empty = parse("# No Figures\n\nThis paper has no figures or tables in its text.", "paper.md", "md")
    issues2 = cross_check_figure_refs(plan, empty)
    assert any(i["type"] == "figure_ref_missing" for i in issues2), issues2
    shutil.rmtree(r["_tmp"], ignore_errors=True)


def test_template_reuse():
    r = _run_case()
    # use the from-scratch deck as a "template" for a second run
    template = r["_deck"]
    tmp = _tmpdir()
    inp = os.path.join(tmp, "input")
    os.makedirs(inp, exist_ok=True)
    shutil.copy(r["_deck"], os.path.join(inp, "template.pptx"))
    with open(os.path.join(inp, "paper.md"), "w", encoding="utf-8") as fh:
        fh.write(PAPER)
    case = {"case_id": "PPT-SYN-002", "paper": "paper.md", "template": "template.pptx",
            "slide_limit": 8,
            "output_contract": {"required": ["case_id", "deck"]}}
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    out = os.path.join(tmp, "out"); work = os.path.join(tmp, "work")
    os.makedirs(out, exist_ok=True); os.makedirs(work, exist_ok=True)
    args = argparse.Namespace(input=inp, out=out, work=work, plan=None, json=False)
    cmd_run(args)
    with open(os.path.join(out, "result.json"), encoding="utf-8") as fh:
        result = json.load(fh)
    assert result["template"]["mode"] == "template-reuse", result["template"]
    assert result["status"] == "complete", result.get("cross_checks", {}).get("issues")
    assert result["slide_count"] == 8
    assert result["template"].get("template_existing_slides_rebuilt") == 8
    with zipfile.ZipFile(os.path.join(out, "presentation.pptx")) as zf:
        names = zf.namelist()
        for n in names:
            if n.endswith((".xml", ".rels")):
                ET.fromstring(zf.read(n))
        slide_parts = [n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
        notes_parts = [n for n in names if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml")]
        assert len(slide_parts) == 8, slide_parts
        assert len(notes_parts) == 8, notes_parts
    r2 = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    assert r2["cross_checks"]["deck"]["ok"] is True, r2["cross_checks"]
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(r["_tmp"], ignore_errors=True)


def test_contract_shapes_and_files():
    # flat map + unknown required field -> honest partial (never invented)
    r = _run_case(extra_case={"output_contract": {
        "case_id": {"type": "string", "required": True},
        "status": {"type": "string", "required": True},
        "wizard_note": {"type": "string", "required": True},
    }})
    assert r["status"] == "partial" and r["_code"] == 3, (r["status"], r["_code"])
    assert any(m.get("field") == "wizard_note" for m in r["contract_alignment"]["missing"])
    assert r.get("wizard_note") is None
    shutil.rmtree(r["_tmp"], ignore_errors=True)

    # schema-like contract + materialisable output files -> complete
    r2 = _run_case(extra_case={"output_contract": {
        "type": "object", "required": ["case_id", "status", "deck", "slide_count", "evidence_map"],
        "properties": {"case_id": {"type": "string"}, "status": {"type": "string"},
                       "deck": {"type": "string"}, "slide_count": {"type": "integer"},
                       "evidence_map": {"type": "object"}},
        "required_outputs": ["deck.pptx", "slides.pdf", "evidence.json", "result.json"],
    }})
    assert r2["status"] == "complete", r2["contract_alignment"]
    assert r2["contract_alignment"]["valid"] is True
    for name in ("deck.pptx", "slides.pdf", "evidence.json", "result.json"):
        assert os.path.getsize(os.path.join(r2["_tmp"], "out", name)) > 0, name
    shutil.rmtree(r2["_tmp"], ignore_errors=True)

    # a required file that cannot be produced must lower the status
    r3 = _run_case(extra_case={"output_contract": {
        "required": ["case_id", "status"], "required_outputs": ["nonexistent.xyz"]}})
    assert r3["status"] == "partial", r3["contract_alignment"]
    assert "nonexistent.xyz" in r3["contract_alignment"]["missing_files"]
    shutil.rmtree(r3["_tmp"], ignore_errors=True)


def test_versioning_and_edit():
    r = _run_case()
    tmp, out, work, inp = r["_tmp"], os.path.join(r["_tmp"], "out"), os.path.join(r["_tmp"], "work"), os.path.join(r["_tmp"], "input")
    edit_file = os.path.join(tmp, "edit.json")
    with open(edit_file, "w", encoding="utf-8") as fh:
        json.dump([{"index": 2, "title": "EDITED TITLE", "points": ["edited point"]}], fh)
    args = argparse.Namespace(input=inp, out=out, work=work, edit_file=edit_file,
                              compress=False, expand_file=None, reason="test edit")
    code = cmd_edit(args)
    assert code == 0, code
    # append-only changelog has exactly two entries
    with open(os.path.join(work, "changelog.jsonl"), encoding="utf-8") as fh:
        entries = [json.loads(l) for l in fh if l.strip()]
    assert len(entries) == 2, len(entries)
    assert entries[0]["reason"] == "run"
    assert entries[1]["reason"] == "test edit"
    assert entries[1]["diff"]["slides_changed"] >= 1
    # rollback to v1 restores the pre-edit slide
    rv = rollback_to(work, 1, os.path.join(work, "plan_rolled.json"))
    assert rv["ok"] is True, rv
    with open(os.path.join(work, "plan_rolled.json"), encoding="utf-8") as fh:
        rolled = json.load(fh)
    assert rolled["slides"][1]["title"] != "EDITED TITLE"
    # out result records the version
    res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    assert res["version"]["version"] == 2, res["version"]
    assert res["version"]["diff"]["slides_changed"] >= 1
    # version evidence is mirrored into the deliverable output dir too
    for rel in ("changelog.jsonl", "run_log.jsonl", "diff.json", "versions/v002/plan.json"):
        assert os.path.getsize(os.path.join(out, rel)) > 0, rel
    # A plain `run` after rollback must reuse work/plan.json (not re-draft).
    assert rollback_to(work, 1, os.path.join(work, "plan.json"))["ok"] is True
    cmd_run(argparse.Namespace(input=inp, out=out, work=work, plan=None, json=False))
    rolled_res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    assert rolled_res["version"]["version"] == 3, rolled_res["version"]
    assert rolled_res["slides"][1]["title"] != "EDITED TITLE"
    shutil.rmtree(tmp, ignore_errors=True)


def test_figure_embed():
    import struct
    import zlib
    tmp = _tmpdir()
    inp = os.path.join(tmp, "input")
    os.makedirs(inp, exist_ok=True)
    with open(os.path.join(inp, "paper.md"), "w", encoding="utf-8") as fh:
        fh.write(PAPER)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    w = h = 8
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)  # 8-bit RGB
    raw = b"".join(b"\x00" + b"\x00\x00\xff" * w for _ in range(h))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    with open(os.path.join(inp, "figure1.png"), "wb") as fh:
        fh.write(png)
    # Both a figure and a table image exist: matching must not swap them.
    with open(os.path.join(inp, "table1.png"), "wb") as fh:
        fh.write(png)

    case = {"case_id": "PPT-SYN-003", "paper": "paper.md", "audience": "同行",
            "time_minutes": 8, "slide_limit": 8,
            "output_contract": {"required": ["case_id", "status", "deck", "slide_count", "evidence_map"]}}
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    out = os.path.join(tmp, "out"); work = os.path.join(tmp, "work")
    os.makedirs(out, exist_ok=True); os.makedirs(work, exist_ok=True)
    args = argparse.Namespace(input=inp, out=out, work=work, plan=None, json=False)
    assert cmd_run(args) == 0

    with zipfile.ZipFile(os.path.join(out, "presentation.pptx")) as zf:
        names = zf.namelist()
        media = [n for n in names if n.startswith("ppt/media/")]
        assert media, "no embedded media"
        for n in names:
            if n.endswith(".xml"):
                ET.fromstring(zf.read(n))
        # at least one slide references an image relationship and a <p:pic> shape
        pic_found = False
        for n in names:
            if n.startswith("ppt/slides/slide") and n.endswith(".xml"):
                if "<p:pic>" in zf.read(n).decode("utf-8", "replace"):
                    pic_found = True
        assert pic_found, "no picture shape in slides"
        ct = zf.read("[Content_Types].xml").decode("utf-8", "replace")
        assert 'Extension="png"' in ct
    # honest classification recorded in the result
    res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    assert res["status"] == "complete"
    figs = res.get("figures", {}).get("figures", {})
    assert figs.get("Figure 1", {}).get("classify") == "raster_embed", figs
    tabs = res.get("figures", {}).get("tables", {})
    assert tabs.get("Table 1", {}).get("path") == "table1.png", tabs
    assert "Figure 1" in res.get("figure_handling", {}).get("embedded", [])
    assert "Table 1" in res.get("figure_handling", {}).get("embedded", [])
    assert "Figure 2" in res.get("figure_handling", {}).get("cited_only", [])
    shutil.rmtree(tmp, ignore_errors=True)


def test_iteration_contract_fields():
    # A contract may require the iteration fields added after the first alignment pass.
    r = _run_case(extra_case={"output_contract": {
        "required": ["case_id", "status", "version", "figure_handling",
                     "changelog", "run_log", "diff"],
        "required_outputs": ["changelog.jsonl", "run_log.jsonl", "diff.json",
                             "versions/v001/plan.json"],
    }})
    assert r["status"] == "complete", r.get("contract_alignment")
    al = r["contract_alignment"]
    assert al["valid"] is True and not al["missing"] and not al["missing_files"], al
    assert al["satisfied"] == al["required"], al
    for rel in ("changelog.jsonl", "run_log.jsonl", "diff.json", "versions/v001/plan.json"):
        assert os.path.getsize(os.path.join(r["_tmp"], "out", rel)) > 0, rel
    shutil.rmtree(r["_tmp"], ignore_errors=True)


def test_format_audit():
    from paper2deck.format import audit
    # synthetic long slide must be flagged as overflow risk
    plan = {"title": "T", "slides": [
        {"kind": "content", "title": "Normal", "points": ["short point"], "notes": "n"},
        {"kind": "content", "title": "A very long title " * 8,
         "points": ["A very long point that should overflow the body " * 20], "notes": "n"},
    ]}
    deck_info = {"mode": "from-scratch", "layouts_used": ["Title", "Title and Content"],
                 "embedded_figures": []}
    fa = audit(plan, deck_info, None)
    assert set(fa) >= {"template", "overflow", "figures", "consistency"}
    assert fa["overflow"]["pages_with_overflow_risk"] >= 1
    per = {r["slide"]: r for r in fa["overflow"]["per_page"]}
    assert per[2]["body_overflow_risk"] is True or per[2]["title_overflow_risk"] is True

    # a real run writes format_audit into result.json
    r = _run_case()
    fa2 = r.get("format_audit", {})
    assert fa2.get("template", {}).get("mode") == "from-scratch"
    assert "overflow" in fa2 and "figures" in fa2 and "consistency" in fa2
    shutil.rmtree(r["_tmp"], ignore_errors=True)


def test_paper_type():
    from paper2deck.paper import parse
    exp = parse("# T\n\n## Methods\nwe train a model\n\n## Results\nFigure 1. accuracy plot\n", "x.md", "md")
    assert exp.paper_type == "experiment", exp.paper_type
    theory = parse("# T\n\n## Methods\nwe define\n\n## Theorem\nmain result\n\n## Conclusion\nc\n", "x.md", "md")
    assert theory.paper_type == "theory", theory.paper_type
    review = parse("# T\n\n## Survey\noverview\n\n## Related Work\nrw\n\n## Taxonomy\nclasses\n", "x.md", "md")
    assert review.paper_type == "review", review.paper_type


def test_golden():
    r = _run_case()
    golden = r.get("golden")
    assert golden is not None, "result.json missing golden"
    assert golden["paper_type"] == "experiment", golden["paper_type"]
    assert golden["summary"]["passed"] == golden["summary"]["total"], golden["summary"]
    result_slides = [g for g in golden["slides"] if g["kind"] == "result"]
    assert result_slides, "no result slides in golden"
    for g in result_slides:
        assert any(c["rule"] == "points_anchor_to_caption" and c["ok"] for c in g["checks"]), g
        assert any(c["rule"] == "ref_exists_in_paper" and c["ok"] for c in g["checks"]), g
    shutil.rmtree(r["_tmp"], ignore_errors=True)


def test_quality_metrics():
    r = _run_case()
    q = r.get("quality")
    assert q is not None, "result.json missing quality"
    assert q["evidence_coverage"] == 1.0, q
    assert q["notes_coverage"] == 1.0, q
    assert 0.0 <= q["overflow_risk_rate"] <= 1.0, q
    # synthetic case has no image files -> all 3 figure/table refs cited only
    assert q["figure_handling"]["cited_only"] == 3, q["figure_handling"]
    shutil.rmtree(r["_tmp"], ignore_errors=True)


def test_audience_glossary():
    from paper2deck.editing import apply_glossary, audience_guidance
    plan = {"slides": [{"title": "端到端学习范式", "points": ["我们提出端到端方法，鲁棒性好"]}]}
    new, log = apply_glossary(plan, "general")
    assert any(l["term"] == "端到端" for l in log), log
    assert "端到端" not in new["slides"][0]["title"]
    assert "整体" in new["slides"][0]["title"]
    assert "鲁棒" not in new["slides"][0]["points"][0]
    g = audience_guidance("general")
    assert g["term_map"], g
    assert audience_guidance("advisor")["label"] == "导师"


def test_redraw_data():
    from paper2deck.redraw import load_xy, redraw_from_data
    tmp = _tmpdir()
    csv_path = os.path.join(tmp, "figure1.csv")
    with open(csv_path, "w", encoding="utf-8") as fh:
        fh.write("x,y\n0,0\n1,1\n2,4\n3,9\n")
    xy = load_xy(csv_path)
    assert xy == ([0.0, 1.0, 2.0, 3.0], [0.0, 1.0, 4.0, 9.0]), xy
    out_png = os.path.join(tmp, "fig.png")
    ok, detail = redraw_from_data(csv_path, out_png, "Figure 1")
    assert ok, detail
    assert os.path.isfile(out_png) and os.path.getsize(out_png) > 0
    # unparseable data must fail honestly, never produce a fake chart
    bad = os.path.join(tmp, "bad.csv")
    with open(bad, "w", encoding="utf-8") as fh:
        fh.write("name,value\nalice,hello\nbob,world\n")
    ok2, _detail2 = redraw_from_data(bad, os.path.join(tmp, "bad.png"))
    assert ok2 is False
    shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    tests = [("full_pipeline", test_full_pipeline),
             ("figure_ref_missing", test_figure_ref_missing),
             ("template_reuse", test_template_reuse),
             ("contract_shapes_and_files", test_contract_shapes_and_files),
             ("versioning_and_edit", test_versioning_and_edit),
             ("figure_embed", test_figure_embed),
             ("iteration_contract_fields", test_iteration_contract_fields),
             ("format_audit", test_format_audit),
             ("paper_type", test_paper_type),
             ("golden", test_golden),
             ("quality_metrics", test_quality_metrics),
             ("audience_glossary", test_audience_glossary),
             ("redraw_data", test_redraw_data)]
    passed = failed = 0
    for name, fn in tests:
        try:
            fn()
            print("PASS %s" % name)
            passed += 1
        except Exception as exc:  # noqa: BLE001
            print("FAIL %s: %s" % (name, exc))
            failed += 1
    print("passed=%d failed=%d total=%d" % (passed, failed, passed + failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
