"""Data-bound figure redraw (图表数据绑定重绘).

When a case provides a real data table (CSV/TSV/JSON) alongside the paper, the
matching figure can be re-generated from the data rather than merely cited. This
module loads 2-column numeric data and redraws a clean plot with matplotlib
(optional at runtime; the PPTX stays valid even when matplotlib is absent --
then the figure is cited instead). Nothing is fabricated: unparseable data is
reported as a failure, never turned into a fake chart.
"""
from __future__ import annotations

import csv
import json
import os
from typing import Any, Dict, List, Optional, Tuple

_DATA_EXTS = (".csv", ".tsv", ".txt", ".json")


def discover_data_files(base_dir: str) -> List[str]:
    found: List[str] = []
    for root, _dirs, files in os.walk(base_dir):
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() in _DATA_EXTS:
                found.append(os.path.join(root, name))
    return found


def _num(s: str) -> Optional[float]:
    try:
        return float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _rows_xy(rows: List[List[str]]) -> Optional[Tuple[List[float], List[float]]]:
    if not rows:
        return None
    start = 0
    if len(rows) >= 2 and _num(rows[0][0]) is None and _num(rows[1][0]) is not None:
        start = 1  # first row is a header
    xs: List[float] = []
    ys: List[float] = []
    for r in rows[start:]:
        if len(r) < 2:
            continue
        x, y = _num(r[0]), _num(r[1])
        if x is None or y is None:
            continue
        xs.append(x)
        ys.append(y)
    return (xs, ys) if len(xs) >= 2 else None


def _json_xy(data: Any) -> Optional[Tuple[List[float], List[float]]]:
    if isinstance(data, dict):
        xs = data.get("x", data.get("xs"))
        ys = data.get("y", data.get("ys"))
        if isinstance(xs, list) and isinstance(ys, list) and len(xs) == len(ys) >= 2:
            return xs, ys
    elif isinstance(data, list) and data and isinstance(data[0], (list, tuple)):
        xs = [r[0] for r in data]
        ys = [r[1] for r in data]
        if len(xs) >= 2:
            return xs, ys
    return None


def load_xy(path: str) -> Optional[Tuple[List[float], List[float]]]:
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as fh:
                rows = [r for r in csv.reader(fh) if r]
            return _rows_xy(rows)
        if ext == ".json":
            with open(path, encoding="utf-8") as fh:
                return _json_xy(json.load(fh))
        with open(path, encoding="utf-8-sig") as fh:
            rows = [ln.split() for ln in fh if ln.strip()]
        return _rows_xy(rows)
    except Exception:
        return None


def redraw_from_data(data_path: str, out_png: str, title: str = "") -> Tuple[bool, str]:
    xy = load_xy(data_path)
    if xy is None:
        return False, "no 2-column numeric data in %s" % os.path.basename(data_path)
    xs, ys = xy
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:  # noqa: BLE001
        return False, "matplotlib unavailable: %s" % exc
    try:
        fig, ax = plt.subplots(figsize=(6, 4), dpi=200)
        ax.plot(xs, ys, marker="o", linewidth=1.6)
        ax.set_xlabel("x")
        ax.set_ylabel("y")
        if title:
            ax.set_title(title, fontsize=10)
        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
        fig.savefig(out_png, dpi=200, bbox_inches="tight")
        plt.close(fig)
        return True, "redrew %d points from %s" % (len(xs), os.path.basename(data_path))
    except Exception as exc:  # noqa: BLE001
        return False, "redraw failed: %s" % exc
