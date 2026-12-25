"""Paper extraction: turn a PDF / Markdown / plain-text source into an
evidence-indexed PaperRecord.

Deterministic text parsing only. Figures and tables are located by their caption
numbers and cross-linked to the section they appear in; page numbers come from
the form-feed separators emitted by pdftotext. No OCR, no semantic invention:
what cannot be located is left missing and reported honestly.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from glob import glob
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Section:
    heading: str
    start: int
    end: int
    text: str


@dataclass
class Figure:
    number: int
    label: str          # "Figure 1"
    caption: str
    section: str
    page: Optional[int]
    char_offset: int


@dataclass
class PaperRecord:
    source: str
    fmt: str
    title: str
    full_text: str
    pages: List[str]
    sections: List[Section] = field(default_factory=list)
    figures: List[Figure] = field(default_factory=list)
    tables: List[Figure] = field(default_factory=list)
    numbers: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    paper_type: str = "mixed"   # experiment | theory | review | mixed (best-effort)


_HEADINGS = ("abstract", "introduction", "background", "related work", "method",
             "methods", "materials", "approach", "experiment", "experiments",
             "results", "discussion", "conclusion", "conclusions", "limitation",
             "limitations", "future work", "references",
             # Chinese section headings (bare lines)
             "摘要", "引言", "绪论", "背景", "研究背景", "相关工作", "研究现状", "方法", "研究方法",
             "实验方法", "材料与方法", "材料和方法", "实验", "实验部分", "结果", "实验结果",
             "结果与分析", "结果与讨论", "讨论", "结论", "总结", "结论与展望", "结语", "局限",
             "局限性", "不足与展望", "展望", "参考文献")
_CN_NUM_HEADING = re.compile(r"^(?:第[一二三四五六七八九十百零〇\d]+[章节部分讲篇]\s*|[一二三四五六七八九十]+[、.．:：]\s*|\d+(?:\.\d+)*[、.．]\s*)(\S.{1,40})$")


def _strip_heading_number(text: str) -> Optional[str]:
    """Drop Chinese-style numbering from a heading ('一、引言' -> '引言'); None if absent."""
    m = _CN_NUM_HEADING.match(text.strip())
    return m.group(1).strip() if m else None


def _is_heading(line: str) -> Optional[str]:
    s = line.strip()
    if not s:
        return None
    # Markdown heading: single "#" is the title (handled separately); "##"+" are sections.
    # The heading text itself may carry numbering ("## 3.2 Methods", "## 一、引言").
    m = re.match(r"^#{2,4}\s+(.*)", s)
    if m:
        return _strip_heading_number(m.group(1).strip()) or m.group(1).strip()
    # numbered heading "3.2 Methods" / "3 Methods"
    m = re.match(r"^(\d+(?:\.\d+)*)\s+(.{2,60})$", s)
    if m and len(s) < 80:
        return m.group(2).strip()
    # Chinese numbered headings: "一、引言" / "第三章 方法" / "1 引言" / "1.2 实验方法"
    stripped = _strip_heading_number(s)
    if stripped and len(s) < 80:
        return stripped
    # bare keyword heading (short line ending with known keyword)
    low = s.lower().rstrip(":：")
    if len(s) <= 60 and low in _HEADINGS:
        return s
    # "1. Introduction" without space handled above; "Introduction" bare
    if len(s) <= 60 and low in _HEADINGS:
        return s
    return None


def _section_for(char_offset: int, sections: List[Section]) -> str:
    for sec in reversed(sections):
        if sec.start <= char_offset:
            return sec.heading
    return ""


def _page_for(char_offset: int, pages: List[str]) -> Optional[int]:
    running = 0
    for i, p in enumerate(pages, start=1):
        if char_offset < running + len(p) + 1:
            return i
        running += len(p) + 1
    return len(pages) if pages else None


def extract_text(path: str) -> tuple[str, str, List[str]]:
    """Return (text, fmt, warnings_list) for a paper file."""
    if not os.path.exists(path):
        return "", "", ["paper file not found: %s" % path]
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        exe = _find_pdftotext()
        if exe:
            try:
                proc = subprocess.run(
                    [exe, "-layout", path, "-"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=120,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    return proc.stdout, "pdf", []
                primary_warn = "pdftotext returned %d: %s" % (proc.returncode, (proc.stderr or "").strip())
            except Exception as exc:  # noqa: BLE001
                primary_warn = "pdftotext failed: %s" % exc
        else:
            primary_warn = "pdftotext not available; trying pypdf fallback"
        # Fallback: pypdf (optional; platform may provide it).  No OCR, no invention.
        try:
            from pypdf import PdfReader  # type: ignore
            reader = PdfReader(path)
            pages = [(p.extract_text() or "") for p in reader.pages]
            text = "\f".join(pages)
            if text.strip():
                return text, "pdf", [primary_warn + "; used pypdf fallback for text extraction"]
            return "", "pdf", [primary_warn + "; pypdf extracted no text (scanned/image PDF?)"]
        except Exception as exc:  # noqa: BLE001
            return "", "pdf", [primary_warn + "; pypdf fallback unavailable/failed: %s" % exc]
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as fh:
                return fh.read(), ext.lstrip("."), []
        except UnicodeDecodeError:
            continue
        except OSError as exc:
            return "", ext.lstrip("."), ["cannot read %s: %s" % (path, exc)]
    return "", ext.lstrip("."), ["cannot decode paper file %s" % path]


def _find_pdftotext() -> Optional[str]:
    """Find pdftotext on PATH, PDFTOTEXT env, or the bundled Bohrium runtime."""
    candidates: List[str] = []
    env_exe = os.environ.get("PDFTOTEXT")
    if env_exe:
        candidates.append(env_exe)
    on_path = shutil.which("pdftotext")
    if on_path:
        candidates.append(on_path)
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    patterns = [
        os.path.join(local, "com.bohrium.runtime", "windows-x86_64", "poppler-*",
                     "dependencies", "poppler", "Library", "bin", "pdftotext.exe"),
        os.path.join(local, "com.bohrium.runtime", "*", "poppler-*", "dependencies", "poppler",
                     "Library", "bin", "pdftotext.exe"),
        os.path.join(local, "com.bohrium.runtime", "*", "*", "dependencies", "poppler",
                     "Library", "bin", "pdftotext"),
    ]
    for pat in patterns:
        for c in sorted(glob(pat), reverse=True):
            candidates.append(c)
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def _detect_type(sections: List[Section], figures: List[Figure], tables: List[Figure]) -> str:
    """Best-effort paper type from section headings and figure/table presence.

    The three shapes get different storylines:
      * experiment -- Methods + Results/Evaluation + figures/tables;
      * theory     -- Methods/Derivation/Theorem/Proof, no empirical results;
      * review     -- Survey/Related-work/Taxonomy structure, little method/result;
      * mixed      -- otherwise (report honestly; keep the generic storyline).
    """
    heads = [s.heading.lower() for s in sections]
    joined = " ".join(heads)
    has_results = any(h in ("results", "result", "evaluation", "evaluations", "experiment",
                            "experiments", "empirical", "experimental",
                            "结果", "实验结果", "结果与分析", "结果与讨论", "实验", "评估") for h in heads)
    has_method = any(h in ("method", "methods", "approach", "methodology", "materials",
                           "model", "framework", "derivation", "proof", "theorem", "lemma",
                           "formulation", "analysis", "theory", "construction",
                           "方法", "研究方法", "实验方法", "材料与方法", "材料和方法", "模型",
                           "证明", "定理", "推导") for h in heads)
    has_review = any(k in joined for k in ("survey", "review", "overview", "related work",
                                           "taxonomy", "landscape", "literature", "state of the art",
                                           "综述", "研究现状", "相关工作", "进展"))
    has_data = bool(figures or tables)
    if has_review and not has_results:
        return "review"
    if has_results and has_data:
        return "experiment"
    if has_method and not has_results:
        return "theory"
    if has_results and not has_data:
        return "theory"   # results with no figures/tables -> analytic/theoretical
    return "mixed"


def parse(text: str, source: str, fmt: str) -> PaperRecord:
    warnings: List[str] = []
    pages = text.split("\f") if "\f" in text else [text]
    lines = text.splitlines()

    # title = Markdown level-1 heading if present, else first substantial line
    title = ""
    for ln in lines:
        m = re.match(r"^#\s+(.*)", ln.strip())
        if m:
            title = m.group(1).strip()
            break
    if not title:
        for ln in lines:
            s = ln.strip()
            if s and not _is_heading(s) and len(s) > 4:
                title = s
                break

    # sections by char offset
    sections: List[Section] = []
    cursor = 0
    current: Optional[Section] = None
    for ln in lines:
        ln_start = cursor
        heading = _is_heading(ln)
        if heading:
            if current:
                current.end = ln_start
                current.text = text[current.start:current.end].strip()
                sections.append(current)
            current = Section(heading=heading, start=ln_start, end=ln_start, text="")
        cursor += len(ln) + 1
    if current:
        current.end = len(text)
        current.text = text[current.start:current.end].strip()
        sections.append(current)

    if not sections:
        sections = [Section(heading="Full text", start=0, end=len(text), text=text.strip())]

    def _captions(prefix: str, out: List[Figure], label_fmt: Optional[str] = None):
        # find "Figure 3." / "Figure 3:" / "Fig. 3" and read caption to end of sentence;
        # Chinese "图 3" / "图3：" / "表 3" captions use the same structure.
        if label_fmt:
            # Chinese captions: "图 1 说明" / "**图 1** 说明" at line start, or "图1：说明" anywhere.
            # In-text references such as "如图1所示" (no punctuation, not at line start) are not captions.
            pat = re.compile(r"(?m)^(?:\*\*|\#+\s*)?%s\s*(\d+)(?:[.:：]|\*\*)?[ \t]+|%s\s*(\d+)\s*[.:：][ \t]*"
                             % (re.escape(prefix), re.escape(prefix)))
        else:
            pat = re.compile(r"\b%s\.?\s+(\d+)[.:]\s*" % re.escape(prefix), re.IGNORECASE)
        for m in pat.finditer(text):
            num = int(m.group(1) or m.group(2))
            start = m.end()
            chunk = text[start:start + 320]
            # caption up to double newline or next "Figure/Table N" / "图 N / 表 N"
            cap = re.split(r"\n\s*\n|(?=\b(?:Figure|Table|Fig\.?)\s+\d+)|(?=[图表]\s*\d+[.:：])", chunk)[0].strip()
            cap = cap.split("\n")[0].strip()[:240]
            label = (label_fmt % num) if label_fmt else "%s %d" % (prefix, num)
            sec = _section_for(m.start(), sections)
            pg = _page_for(m.start(), pages)
            out.append(Figure(number=num, label=label, caption=cap, section=sec, page=pg, char_offset=m.start()))

    figures: List[Figure] = []
    tables: List[Figure] = []
    _captions("Figure", figures)
    _captions("Fig", figures)  # fallback "Fig. 1"
    _captions("Table", tables)
    _captions("图", figures, label_fmt="图 %d")      # Chinese captions
    _captions("表", tables, label_fmt="表 %d")

    # de-duplicate figures by number (keep the one with the longer caption)
    figures = _dedup(figures)
    tables = _dedup(tables)

    # numbers with units (spot check candidates for consistency verification)
    numbers = [{"value": m.group(0), "char_offset": m.start()}
               for m in re.finditer(r"\d+(?:\.\d+)?\s*(?:%|°C|µL|mL|L|mg|g|kg|s|min|h|mm|cm|m|nm|µm|Pa|kPa|MPa|M|mM|µM|nM|Hz|kHz|MHz)", text)]

    return PaperRecord(
        source=source, fmt=fmt, title=title, full_text=text, pages=pages,
        sections=sections, figures=figures, tables=tables, numbers=numbers, warnings=warnings,
        paper_type=_detect_type(sections, figures, tables),
    )


def _dedup(items: List[Figure]) -> List[Figure]:
    best: Dict[int, Figure] = {}
    for it in items:
        if it.number not in best or len(it.caption) > len(best[it.number].caption):
            best[it.number] = it
    return [best[k] for k in sorted(best)]


def load_paper(path: str) -> PaperRecord:
    text, fmt, warns = extract_text(path)
    rec = parse(text, path, fmt)
    rec.warnings.extend(warns)
    return rec
