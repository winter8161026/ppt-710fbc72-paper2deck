"""paper2deck -- 论文/起始演示稿 → 可编辑学术 PPT（生成、迁移与编辑）。

Pure standard library. Deterministic pipeline: discover the case (paper and/or
starting deck + target template), parse the paper (English and Chinese) into an
evidence-indexed record or carry a starting deck's slides over verbatim, draft a
page-level storyline, generate an editable PPTX whose placeholders inherit the
chosen layout's type/idx (figures sit inside the layout's body box), embed real
figure/table images (raster) or cite them (redraw/vector), cross-check
figure/table references and numbers, render preview PDF/PNG (or register an
external renderer's output), and version every run for per-page diff and
rollback. Content edits are applied as scoped per-slide patches.
"""
from __future__ import annotations

__version__ = "1.7.0"
__all__ = ["discovery", "migrate", "baseline", "paper", "storyline", "evidence", "editing", "figures",
           "versioning", "format", "deck", "ooxml", "preview", "contract", "checks",
           "cli", "golden", "redraw"]
