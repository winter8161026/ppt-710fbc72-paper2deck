"""paper2deck -- 论文转学术 PPT（生成与编辑）。

Pure standard library. Deterministic pipeline: discover the case, parse the paper
into an evidence-indexed record, draft a page-level storyline, generate an
editable PPTX (from scratch or reusing a template), embed real figure/table
images (raster) or cite them (redraw/vector), cross-check figure/table references
and numbers, render preview PDF/PNG, and version every run for per-page diff and
rollback. Content edits are applied as scoped per-slide patches.
"""
from __future__ import annotations

__version__ = "1.5.1"
__all__ = ["discovery", "paper", "storyline", "evidence", "editing", "figures",
           "versioning", "format", "deck", "ooxml", "preview", "contract", "checks",
           "cli", "golden", "redraw"]
