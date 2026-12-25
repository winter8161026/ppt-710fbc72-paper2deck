"""Deterministic self-test for paper2deck (pure standard library core).

Run from the package root:

    python scripts/selftest.py

Exit code 0 = all passed. LOCAL SYNTHETIC checks only; not the platform's hidden
cases, not an official score. With Pillow + matplotlib all 20 cases run; without
matplotlib only redraw_data fails; python-pptx, when installed, adds an independent
reader check and a python-pptx baseline to the comparison case.
"""
from __future__ import annotations

import argparse
import json
import os
import re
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


def _png_bytes(w: int = 8, h: int = 8) -> bytes:
    import struct
    import zlib

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x00\x00\xff" * w for _ in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _odd_template(src_deck: str, out_path: str, size=(9144000, 6858000), geometry_in_master: bool = False):
    """Turn a from-scratch deck into a template with Chinese layout names, a
    body placeholder idx=2, custom placeholder geometry and a 4:3 slide size --
    the kind of template whose inheritance is easy to get wrong.

    geometry_in_master=True moves the geometry to the slide master and leaves
    the layout placeholders without xfrm (what PowerPoint's stock layouts do)."""
    P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    with zipfile.ZipFile(src_deck) as zf:
        parts = {n: zf.read(n) for n in zf.namelist()}

    def _set_xfrm(sp, x, y, cx, cy):
        spPr = sp.find(P + "spPr")
        for old in spPr.findall(A + "xfrm"):
            spPr.remove(old)
        xfrm = ET.SubElement(spPr, A + "xfrm")
        off = ET.SubElement(xfrm, A + "off"); off.set("x", str(x)); off.set("y", str(y))
        ext = ET.SubElement(xfrm, A + "ext"); ext.set("cx", str(cx)); ext.set("cy", str(cy))

    spec = {"ppt/slideLayouts/slideLayout1.xml": ("标题幻灯片", {"ctrTitle": (1200000, 2200000, 6744000, 1200000),
                                                                   "subTitle": (1200000, 3500000, 6744000, 900000)}),
            "ppt/slideLayouts/slideLayout2.xml": ("标题和内容", {"title": (1000000, 300000, 7144000, 900000),
                                                                   "body": (1000000, 1700000, 7144000, 4200000)})}
    for part, (name, boxes) in spec.items():
        root = ET.fromstring(parts[part])
        root.find(P + "cSld").set("name", name)
        for sp in root.iter(P + "sp"):
            ph = sp.find(".//" + P + "ph")
            if ph is None:
                continue
            ptype = ph.get("type")
            if ptype == "body":
                ph.set("idx", "2")
            if ptype in boxes and not geometry_in_master:
                _set_xfrm(sp, *boxes[ptype])
            elif ptype in boxes and geometry_in_master:
                spPr = sp.find(P + "spPr")
                for old in spPr.findall(A + "xfrm"):
                    spPr.remove(old)
        parts[part] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    if geometry_in_master:
        master = "ppt/slideMasters/slideMaster1.xml"
        root = ET.fromstring(parts[master])
        for sp in root.iter(P + "sp"):
            ph = sp.find(".//" + P + "ph")
            ptype = ph.get("type") if ph is not None else None
            if ptype == "body":
                _set_xfrm(sp, 1000000, 1700000, 7144000, 4200000)
            elif ptype == "title":
                _set_xfrm(sp, 1000000, 300000, 7144000, 900000)
        parts[master] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    pres = parts["ppt/presentation.xml"].decode("utf-8")
    pres = re.sub(r'<p:sldSz[^>]*/>', '<p:sldSz cx="%d" cy="%d"/>' % size, pres)
    parts["ppt/presentation.xml"] = pres.encode("utf-8")
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for n, b in parts.items():
            zf.writestr(n, b)
    return boxes


def _slide_xml(deck, n):
    with zipfile.ZipFile(deck) as zf:
        return ET.fromstring(zf.read("ppt/slides/slide%d.xml" % n))


def _ph_shapes(root, ptype):
    P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    out = []
    for sp in root.iter(P + "sp"):
        ph = sp.find(".//" + P + "ph")
        if ph is not None and ph.get("type") == ptype:
            out.append(sp)
    return out


def _xfrm_of(sp):
    A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    x = sp.find(".//" + A + "xfrm")
    if x is None:
        return None
    off, ext = x.find(A + "off"), x.find(A + "ext")
    return (int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy")))


def test_template_geometry_inherit():
    from paper2deck.ooxml import split_body_box
    base = _run_case()
    tmp = _tmpdir()
    inp = os.path.join(tmp, "input")
    os.makedirs(inp, exist_ok=True)
    with open(os.path.join(inp, "paper.md"), "w", encoding="utf-8") as fh:
        fh.write(PAPER)
    with open(os.path.join(inp, "figure1.png"), "wb") as fh:
        fh.write(_png_bytes())
    _odd_template(base["_deck"], os.path.join(inp, "template.pptx"))
    case = {"case_id": "PPT-SYN-GEOM", "paper": "paper.md", "template": "template.pptx", "slide_limit": 8,
            "output_contract": {"required": ["case_id", "deck", "format_audit"]}}
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    out = os.path.join(tmp, "out"); work = os.path.join(tmp, "work")
    os.makedirs(out, exist_ok=True); os.makedirs(work, exist_ok=True)
    args = argparse.Namespace(input=inp, out=out, work=work, plan=None, json=False)
    cmd_run(args)
    result = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    fa = result["format_audit"]
    assert fa["template"]["mode"] == "template-reuse"
    assert "标题和内容" in fa["template"]["layout_names"].values(), fa["template"]["layout_names"]
    inh = fa["template"]["placeholder_inheritance"]
    assert inh["slides_with_layout_body_ph"] >= 5 and inh["slides_with_layout_body_box"] >= 5, inh
    assert inh["slides_with_picture_container"] == 1, inh
    body_box = (1000000, 1700000, 7144000, 4200000)
    text_box, pic_box = split_body_box(body_box)
    plan = json.load(open(os.path.join(out, "plan.json"), encoding="utf-8"))
    pic_slide = next(i for i, s in enumerate(plan["slides"], 1) if s.get("figures"))
    plain_slide = next(i for i, s in enumerate(plan["slides"], 1) if s.get("kind") != "title" and not s.get("figures"))
    # picture slide: text box is the layout body box split (template EMU, NOT rescaled to 16:9)
    root = _slide_xml(os.path.join(out, "presentation.pptx"), pic_slide)
    bodies = _ph_shapes(root, "body")
    assert len(bodies) == 1 and bodies[0].find(".//{http://schemas.openxmlformats.org/presentationml/2006/main}ph").get("idx") == "2"
    assert _xfrm_of(bodies[0]) == text_box, (_xfrm_of(bodies[0]), text_box)
    pics = list(root.iter("{http://schemas.openxmlformats.org/presentationml/2006/main}pic"))
    assert len(pics) == 1
    px, py, pcx, pcy = _xfrm_of(pics[0])
    assert pic_box[0] <= px and px + pcx <= pic_box[0] + pic_box[2], (px, pcx, pic_box)
    assert pic_box[1] <= py and py + pcy <= pic_box[1] + pic_box[3], (py, pcy, pic_box)
    # the title placeholder carries no explicit geometry -> inherits the layout
    titles = _ph_shapes(root, "title")
    assert titles and _xfrm_of(titles[0]) is None
    # plain content slide: body inherits (no xfrm) and uses the layout's idx
    root2 = _slide_xml(os.path.join(out, "presentation.pptx"), plain_slide)
    b2 = _ph_shapes(root2, "body")
    assert b2 and _xfrm_of(b2[0]) is None
    assert b2[0].find(".//{http://schemas.openxmlformats.org/presentationml/2006/main}ph").get("idx") == "2"
    # overflow audit now measures the real placeholder boxes
    row = next(r for r in fa["overflow"]["per_page"] if r["slide"] == plain_slide)
    assert "box measured from template layout placeholders" in row["note"], row["note"]
    assert result["status"] == "complete", result.get("cross_checks", {}).get("issues")
    # Variant: geometry lives on the slide master, the layout placeholders have no xfrm
    # (PowerPoint stock layouts) -- the builder must resolve it through the master.
    _odd_template(base["_deck"], os.path.join(inp, "template.pptx"), geometry_in_master=True)
    out3 = os.path.join(tmp, "out3"); work3 = os.path.join(tmp, "work3"); os.makedirs(out3); os.makedirs(work3)
    cmd_run(argparse.Namespace(input=inp, out=out3, work=work3, plan=None, json=False))
    r3 = json.load(open(os.path.join(out3, "result.json"), encoding="utf-8"))
    inh3 = r3["format_audit"]["template"]["placeholder_inheritance"]
    assert inh3["slides_with_layout_body_box"] >= 5 and inh3["slides_with_picture_container"] == 1, inh3
    root3 = _slide_xml(os.path.join(out3, "presentation.pptx"), pic_slide)
    b3 = _ph_shapes(root3, "body")
    assert b3 and _xfrm_of(b3[0]) == text_box, (_xfrm_of(b3[0]) if b3 else None, text_box)
    assert r3["status"] == "complete", r3.get("cross_checks", {}).get("issues")
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(base["_tmp"], ignore_errors=True)


def test_starting_deck_migration():
    from paper2deck import migrate
    from paper2deck.discovery import discover
    # source deck: real slides with notes and one embedded picture
    src = _tmpdir()
    inp = os.path.join(src, "input"); os.makedirs(inp)
    with open(os.path.join(inp, "paper.md"), "w", encoding="utf-8") as fh:
        fh.write(PAPER)
    with open(os.path.join(inp, "figure1.png"), "wb") as fh:
        fh.write(_png_bytes())
    case = {"case_id": "PPT-SYN-SRC", "paper": "paper.md", "slide_limit": 8,
            "output_contract": {"required": ["case_id", "deck"]}}
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    so = os.path.join(src, "out"); sw = os.path.join(src, "work"); os.makedirs(so); os.makedirs(sw)
    cmd_run(argparse.Namespace(input=inp, out=so, work=sw, plan=None, json=False))
    source_deck = os.path.join(so, "presentation.pptx")
    src_slides = migrate.read_deck(source_deck)
    assert src_slides["slides"][1]["title"] and src_slides["slides"][1]["notes"]
    assert sum(len(s["pictures"]) for s in src_slides["slides"]) == 1
    # target template + starting deck -> migration onto the template
    base = _run_case()
    tmp = _tmpdir(); inp2 = os.path.join(tmp, "input"); os.makedirs(inp2)
    _odd_template(base["_deck"], os.path.join(inp2, "template.pptx"))
    shutil.copy(source_deck, os.path.join(inp2, "source.pptx"))
    with open(os.path.join(inp2, "paper.md"), "w", encoding="utf-8") as fh:
        fh.write(PAPER)
    case2 = {"case_id": "PPT-SYN-MIG", "paper": "paper.md", "template": "template.pptx",
             "starting_deck": "source.pptx", "slide_limit": 10,
             "output_contract": {"required": ["case_id", "status", "deck", "slide_count", "evidence_map"]}}
    with open(os.path.join(inp2, "case.json"), "w", encoding="utf-8") as fh:
        json.dump(case2, fh, ensure_ascii=False)
    spec = discover(case2, inp2)
    assert spec.content_source == "starting_deck" and spec.starting_deck_path, spec
    out = os.path.join(tmp, "out"); work = os.path.join(tmp, "work"); os.makedirs(out); os.makedirs(work)
    code = cmd_run(argparse.Namespace(input=inp2, out=out, work=work, plan=None, json=False))
    result = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    assert code == 0 and result["status"] == "complete", result.get("cross_checks", {}).get("issues")
    assert result["content_source"] == "starting_deck"
    assert result["slide_count"] == len(src_slides["slides"])
    assert [s["title"] for s in result["slides"]] == [s["title"] for s in src_slides["slides"]]
    assert result["starting_deck"]["pictures_carried"] == 1, result["starting_deck"]
    assert result["template"]["mode"] == "template-reuse"
    assert not [i for i in result["cross_checks"]["issues"] if i["type"].endswith("_ref_missing")]
    plan = json.load(open(os.path.join(out, "plan.json"), encoding="utf-8"))
    assert plan["slides"][1]["notes"] == src_slides["slides"][1]["notes"]
    assert plan["slides"][1]["evidence"][0]["ref"] == "starting deck slide 2"
    with zipfile.ZipFile(os.path.join(out, "presentation.pptx")) as zf:
        names = zf.namelist()
        assert any(n.startswith("ppt/media/") and n.endswith(".png") for n in names)
        pic_slide = next(s for s in plan["slides"] if s.get("figures"))
        xml = zf.read("ppt/slides/slide%d.xml" % pic_slide["source_slide"]).decode("utf-8")
        assert "<p:pic>" in xml
    assert os.path.isdir(os.path.join(out, "migrated_media"))
    # the independent `check` must apply the same rule (deck text for numbers, no paper figure index)
    from paper2deck.cli import cmd_check
    assert cmd_check(argparse.Namespace(input=inp2, out=out)) == 0
    assert json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))["status"] == "complete"
    # a lone starting deck + an explicit edit/migrate hint keeps its content on its own master
    spec2 = discover({"case_id": "X", "starting_deck": "source.pptx", "content_source": "edit"}, inp2)
    assert spec2.content_source == "starting_deck" and spec2.template_path is None, spec2
    # two unnamed pptx files: the one named like a template wins, the other is the starting deck
    spec3 = discover({"case_id": "Y"}, inp2)
    assert spec3.template_path and spec3.template_path.endswith("template.pptx"), spec3.template_path
    assert spec3.content_source == "starting_deck" and spec3.starting_deck_path.endswith("source.pptx"), spec3
    shutil.rmtree(tmp, ignore_errors=True); shutil.rmtree(src, ignore_errors=True)
    shutil.rmtree(base["_tmp"], ignore_errors=True)


CN_PAPER = """# 基于深度学习的冷冻电镜细胞分割

## 摘要
冷冻电镜图像对比度低，细胞分割仍然困难。本文提出一种残差 U-Net，在 EMPIAR-10025 数据集上达到 0.91 Dice，相比基线提升 12%。

## 一、引言
细胞分割是冷冻电镜分析的关键步骤。然而现有方法在低对比度图像上表现不佳，难以直接应用于大规模数据处理流程。

## 二、方法
我们构建了 32 层残差 U-Net，在 1200 张 0.4 nm 分辨率的图像上训练，损失函数结合 Dice 与交叉熵，并采用 5 折交叉验证评估模型的稳定性与泛化能力，同时在多个随机种子下重复实验以降低偶然误差对结论的影响。

## 三、实验结果
图 1 EMPIAR-10025 数据集上的分割示例。模型达到 0.91 Dice。
表 1 与现有方法的定量比较。
实验表明，残差连接使 Dice 提升 12%，单轮训练时间减少 18 min。

## 四、讨论
本方法仅适用于二维图像，尚未推广到三维断层扫描，未来工作将扩展到 3D 重建，并进一步降低显存占用。

## 五、结论
本文提出的残差 U-Net 在冷冻电镜细胞分割上达到 0.91 Dice，较基线提升 12%。
"""


def test_chinese_paper():
    from paper2deck.paper import load_paper
    from paper2deck.storyline import PHRASE_LIMIT
    tmp = _tmpdir(); inp = os.path.join(tmp, "input"); os.makedirs(inp)
    with open(os.path.join(inp, "paper.md"), "w", encoding="utf-8") as fh:
        fh.write(CN_PAPER)
    paper = load_paper(os.path.join(inp, "paper.md"))
    heads = [s.heading for s in paper.sections]
    for h in ("摘要", "引言", "方法", "实验结果", "讨论", "结论"):
        assert h in heads, heads
    assert [f.label for f in paper.figures] == ["图 1"], [f.label for f in paper.figures]
    assert [t.label for t in paper.tables] == ["表 1"], [t.label for t in paper.tables]
    assert paper.figures[0].caption.startswith("EMPIAR-10025"), paper.figures[0].caption
    assert paper.paper_type == "experiment", paper.paper_type
    case = {"case_id": "PPT-SYN-CN", "paper": "paper.md", "audience": "课题组", "time_minutes": 10, "slide_limit": 8,
            "output_contract": {"required": ["case_id", "status", "deck", "slide_count", "evidence_map"]}}
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    out = os.path.join(tmp, "out"); work = os.path.join(tmp, "work"); os.makedirs(out); os.makedirs(work)
    code = cmd_run(argparse.Namespace(input=inp, out=out, work=work, plan=None, json=False))
    result = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    assert code == 0 and result["status"] == "complete", result.get("cross_checks", {}).get("issues")
    plan = json.load(open(os.path.join(out, "plan.json"), encoding="utf-8"))
    pts = [p for s in plan["slides"] for p in s.get("points", [])]
    assert pts and all(len(p) <= PHRASE_LIMIT + 1 for p in pts), [p for p in pts if len(p) > PHRASE_LIMIT + 1]
    assert any(p.endswith("…") and "。" not in p for p in pts), "long Chinese sentence was not cut at a clause boundary"
    assert "。" not in "".join(p for p in pts if p.endswith("…"))
    refs = [e["ref"] for s in plan["slides"] for e in s.get("evidence", []) if e.get("type") == "section"]
    assert "引言" in refs and "方法" in refs and "结论" in refs, refs
    result_slide = next(s for s in plan["slides"] if s.get("kind") == "result")
    assert result_slide["title"].startswith("图 1"), result_slide["title"]
    assert result_slide["evidence"][0]["section"] == "实验结果", result_slide["evidence"]
    assert result["golden"]["summary"]["failed"] == 0, result["golden"]["summary"]
    shutil.rmtree(tmp, ignore_errors=True)


def test_phrase_limit():
    from paper2deck.storyline import _phrase
    long_cn = "我们构建了 32 层残差 U-Net，在 1200 张 0.4 nm 分辨率的图像上训练，损失函数结合 Dice 与交叉熵，并采用 5 折交叉验证。"
    p = _phrase(long_cn, 60)
    assert p.endswith("…") and len(p) <= 61 and "0.4 nm" in p and "。" not in p, p
    assert _phrase(long_cn, 40) == "我们构建了 32 层残差 U-Net…", _phrase(long_cn, 40)
    assert _phrase("短句保持不变。", 110) == "短句保持不变。"
    long_en = "We trained a residual U-Net with 32 layers on 1,200 images, and the loss combines Dice and cross-entropy terms."
    p2 = _phrase(long_en, 45)
    assert p2.endswith("…") and len(p2) <= 46, p2
    assert not re.search(r"[\d,]…$", p2), p2  # the cut never lands inside a number token


def test_attach_preview():
    from paper2deck.cli import cmd_attach_preview
    r = _run_case()
    out = os.path.join(r["_tmp"], "out")
    png_dir = os.path.join(r["_tmp"], "ext_png"); os.makedirs(png_dir)
    for i in (1, 2):
        with open(os.path.join(png_dir, "page-%d.png" % i), "wb") as fh:
            fh.write(_png_bytes(16, 9))
    pdf = os.path.join(r["_tmp"], "ext.pdf")
    with open(pdf, "wb") as fh:
        fh.write(b"%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF\n")
    args = argparse.Namespace(out=out, pdf=pdf, png_dir=png_dir, source="office-renderer")
    assert cmd_attach_preview(args) == 0
    result = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    assert result["preview"]["source"] == "office-renderer"
    assert result["preview"]["pdf"] == "preview/presentation.pdf"
    assert result["preview"]["images"] == ["preview/slide_01.png", "preview/slide_02.png"], result["preview"]["images"]
    assert "edge_check" in result["preview"]
    assert result["external_previews"][0]["source"] == "office-renderer"
    assert os.path.isfile(os.path.join(out, "preview", "presentation.pdf"))
    # a non-PDF file is rejected, never registered
    bad = os.path.join(r["_tmp"], "bad.pdf")
    with open(bad, "wb") as fh:
        fh.write(b"not a pdf")
    assert cmd_attach_preview(argparse.Namespace(out=out, pdf=bad, png_dir=None, source="x")) == 2
    shutil.rmtree(r["_tmp"], ignore_errors=True)


def test_baseline_compare_and_reader():
    from paper2deck.cli import cmd_compare
    r = _run_case()
    out = os.path.join(r["_tmp"], "out")
    assert cmd_compare(argparse.Namespace(input=os.path.join(r["_tmp"], "input"), out=out)) == 0
    cmp = json.load(open(os.path.join(out, "baseline_comparison.json"), encoding="utf-8"))
    skill, base = cmp["skill"], cmp["baseline_paragraph_split"]
    assert skill["evidence_coverage"] > base["evidence_coverage"], (skill, base)
    assert skill["notes_coverage"] > base["notes_coverage"], (skill, base)
    assert base["slides"] <= 8 and base["mode"] in ("from-scratch", "template-reuse"), base
    d = cmp["deltas_skill_minus_baseline"]
    assert d["evidence_coverage"] > 0 and d["notes_coverage"] > 0, d
    assert "not the platform's base Agent" in cmp["note"]
    result = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    assert result["baseline_comparison"]["file"] == "baseline_comparison.json"
    assert "run_seconds" in result["timing"]
    reader = result["cross_checks"].get("reader") or {}
    try:
        import pptx  # noqa: F401
        have_pptx = True
    except Exception:
        have_pptx = False
    if have_pptx:
        # independent reader: deck opens in python-pptx, placeholders all exist in their layouts
        assert reader.get("available") is True and reader.get("slides") == 8, reader
        assert reader.get("placeholders_outside_layout") == 0, reader
        assert cmp["baseline_python_pptx"].get("ok") is True, cmp["baseline_python_pptx"]
        assert os.path.isfile(os.path.join(out, "baseline", "baseline_python_pptx.pptx"))
    else:
        assert reader.get("available") is False and cmp["baseline_python_pptx"].get("ok") is False
    shutil.rmtree(r["_tmp"], ignore_errors=True)


def test_external_renderer_hook():
    from paper2deck.preview import generate_previews
    r = _run_case()
    out = os.path.join(r["_tmp"], "out")
    plan = json.load(open(os.path.join(out, "plan.json"), encoding="utf-8"))
    deck = os.path.join(out, "presentation.pptx")
    # a stand-in "office renderer": a tiny script that writes a PDF and one PNG into {outdir}
    script = os.path.join(r["_tmp"], "fake_renderer.py")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write("import sys, zlib, struct\n"
                 "out = sys.argv[2]\n"
                 "open(out + '/r.pdf', 'wb').write(b'%PDF-1.4\\n%%EOF\\n')\n"
                 "w = h = 8\n"
                 "def chunk(t, d):\n    return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)\n"
                 "png = b'\\x89PNG\\r\\n\\x1a\\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(b''.join(b'\\x00' + b'\\xff' * (3 * w) for _ in range(h)))) + chunk(b'IEND', b'')\n"
                 "open(out + '/page-1.png', 'wb').write(png)\n")
    info = generate_previews(plan, out, deck, renderer='"%s" "%s" {pptx} {outdir}' % (sys.executable, script))
    assert info["external_renderer"]["returncode"] == 0, info
    assert info["source"] == os.path.basename(sys.executable) and info["office"] == "external", info
    assert info["images"] == ["preview/slide_01.png"] and info["pdf"] == "preview/presentation.pdf", info
    assert any("external renderer" in w for w in info["warnings"]), info["warnings"]
    assert info["edge_check"]["slides_checked"] == 1
    # a renderer that fails must fall back, record the error and never fake a preview
    info2 = generate_previews(plan, out, deck, renderer='"%s" -c "import sys; sys.exit(3)"' % sys.executable)
    assert info2["external_renderer"].get("error") and info2["pdf"], info2.get("external_renderer")
    shutil.rmtree(r["_tmp"], ignore_errors=True)


def test_contract_interface_fields():
    """1.8.0: floor result + the interface's semantic fields, as dict and as list contract."""
    from paper2deck.cli import cmd_check, cmd_init
    from paper2deck.contract import check_semantic_fields
    fields = ["editable_source", "exported_artifacts", "rendered_preview", "entity_relation_table",
              "verification_report", "sources"]
    # list-shaped contract must be honoured too (it was silently dropped before 1.8.0)
    r = _run_case({"output_contract": ["case_id", "status"] + fields})
    assert r["status"] == "complete", (r["status"], r.get("contract_alignment"))
    al = r["contract_alignment"]
    assert al["missing"] == [] and al["required"] == 8 and al["satisfied"] == 8, al
    for k in fields:
        assert r.get(k) is not None, (k, r.get("null_reasons"))
        assert k not in (r.get("null_reasons") or {}), k
    out = os.path.join(r["_tmp"], "out")
    es = r["editable_source"]
    assert es["path"] == "presentation.pptx" and es["format"] == "pptx" and es["slide_count"] == r["slide_count"], es
    import hashlib
    assert es["sha256"] == hashlib.sha256(open(os.path.join(out, "presentation.pptx"), "rb").read()).hexdigest()
    paths = {a["path"] for a in r["exported_artifacts"]}
    assert {"presentation.pptx", "plan.json", "evidence.json", "entity_relation_table.json", "entity_relation_table.csv",
            "verification_report.json", "verification_report.md"} <= paths, sorted(paths)
    assert "result.json" not in paths
    assert all(a["sha256"] and a["bytes"] > 0 for a in r["exported_artifacts"])
    ert = r["entity_relation_table"]
    assert ert["entities"] >= 2 * r["slide_count"] and ert["relations"] >= 2 * r["slide_count"], ert
    table = json.load(open(os.path.join(out, "entity_relation_table.json"), encoding="utf-8"))
    assert table["summary"]["entities"] == len(table["entities"]) == ert["entities"]
    types = set(table["summary"]["relation_types"])
    assert {"states", "supported_by", "contains", "follows", "built_from"} <= types, types
    ids = {e["id"] for e in table["entities"]}
    assert all(rel["from"] in ids and rel["to"] in ids for rel in table["relations"])
    csv_lines = open(os.path.join(out, "entity_relation_table.csv"), encoding="utf-8").read().splitlines()
    assert len(csv_lines) == len(table["relations"]) + 1
    assert os.path.isfile(os.path.join(out, r["verification_report"]["json"]))
    assert r["verification_report"]["summary"]["error"] == 0, r["verification_report"]
    assert r["rendered_preview"]["pdf"] and isinstance(r["rendered_preview"]["real_render"], bool), r["rendered_preview"]
    roles = {s["role"] for s in r["sources"]}
    assert {"case", "paper"} <= roles and all(s["sha256"] for s in r["sources"]), r["sources"]
    cats = {u["category"] for u in r["uncertainty"]}
    assert cats <= {"material_missing", "cannot_judge", "run_failed"}, cats
    steps = [c["step"] for c in r["change_records"]]
    assert steps[0] == "init" and {"run", "build", "result"} <= set(steps), steps
    sem = check_semantic_fields(out)
    assert sem["ok"], sem
    # independent `check` runs the semantic re-check as well
    args = argparse.Namespace(input=os.path.join(r["_tmp"], "input"), out=out)
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cmd_check(args)
    assert code == 0, buf.getvalue()[-600:]
    # `init` alone writes the floor: every declared field null with a reason, status running
    tmp = _tmpdir(); os.makedirs(os.path.join(tmp, "out"))
    with open(os.path.join(tmp, "case.json"), "w", encoding="utf-8") as fh:
        json.dump({"case_id": "PPT-FLOOR-1", "paper": "paper.md", "output_contract": {"required": fields}}, fh)
    with open(os.path.join(tmp, "paper.md"), "w", encoding="utf-8") as fh:
        fh.write(PAPER)
    iargs = argparse.Namespace(input=tmp, out=os.path.join(tmp, "out"), work=os.path.join(tmp, "work"), force=False)
    assert cmd_init(iargs) == 0
    floor = json.load(open(os.path.join(tmp, "out", "result.json"), encoding="utf-8"))
    assert floor["status"] == "running" and floor["case_id"] == "PPT-FLOOR-1"
    assert all(floor[k] is None and floor["null_reasons"][k] for k in fields if k != "sources"), floor
    assert floor["sources"] == [] and floor["uncertainty"] == [], floor
    assert floor["change_records"][0]["step"] == "init"
    # a declared field that cannot be produced stays null with a reason and lowers the status
    r2 = _run_case({"output_contract": {"required": ["case_id", "status", "deck", "narration_audio"]}})
    assert r2["status"] == "partial" and r2["narration_audio"] is None, (r2["status"], r2.get("narration_audio"))
    assert "narration_audio" in r2["null_reasons"] and [m["field"] for m in r2["contract_alignment"]["missing"]] == ["narration_audio"]
    assert any(u["category"] == "material_missing" and u.get("field") == "narration_audio" for u in r2["uncertainty"]), r2["uncertainty"]
    for t in (r["_tmp"], tmp, r2["_tmp"]):
        shutil.rmtree(t, ignore_errors=True)


def main() -> int:
    tests = [("full_pipeline", test_full_pipeline),
             ("figure_ref_missing", test_figure_ref_missing),
             ("template_reuse", test_template_reuse),
             ("template_geometry_inherit", test_template_geometry_inherit),
             ("starting_deck_migration", test_starting_deck_migration),
             ("chinese_paper", test_chinese_paper),
             ("phrase_limit", test_phrase_limit),
             ("attach_preview", test_attach_preview),
             ("baseline_compare_and_reader", test_baseline_compare_and_reader),
             ("external_renderer_hook", test_external_renderer_hook),
             ("contract_shapes_and_files", test_contract_shapes_and_files),
             ("versioning_and_edit", test_versioning_and_edit),
             ("figure_embed", test_figure_embed),
             ("iteration_contract_fields", test_iteration_contract_fields),
             ("format_audit", test_format_audit),
             ("paper_type", test_paper_type),
             ("golden", test_golden),
             ("quality_metrics", test_quality_metrics),
             ("audience_glossary", test_audience_glossary),
             ("redraw_data", test_redraw_data),
             ("contract_interface_fields", test_contract_interface_fields)]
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
