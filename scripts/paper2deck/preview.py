"""Preview/export helpers for paper2deck.

Preferred path: convert the actual PPTX with LibreOffice/soffice (if present)
to a real PDF, then rasterise pages with pdftoppm when available.  Fallback
(no office renderer): draw real PDF/PNG storyboard previews from the same page
plan with Pillow, clearly labelled as plan previews -- not pixel-accurate
PowerPoint layout.  The editable PPTX remains the authoritative source.

No binary previews are bundled in the Skill package; they are generated at run
time under output/preview/.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from glob import glob
from typing import Any, Dict, List, Optional, Tuple


def _find_office() -> Optional[str]:
    for name in ("soffice", "libreoffice"):
        p = shutil.which(name)
        if p:
            return p
    # common desktop install locations (best-effort; never required)
    env_exe = (os.environ.get("SOFFICE") or os.environ.get("OFFICE_RENDERER")
               or os.environ.get("SOFFICE_PATH") or os.environ.get("OFFICE_RENDERER_BIN"))
    if env_exe and os.path.isfile(env_exe):
        return env_exe
    patterns = [
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "LibreOffice", "program", "soffice.exe"),
        "/usr/bin/soffice", "/usr/bin/libreoffice", "/usr/lib/libreoffice/program/soffice",
        "/opt/libreoffice*/program/soffice", "/snap/bin/libreoffice",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ]
    for pat in patterns:
        for c in sorted(glob(pat), reverse=True):
            if os.path.isfile(c):
                return c
    return None


def _find_pdftoppm() -> Optional[str]:
    p = shutil.which("pdftoppm")
    if p:
        return p
    local = os.environ.get("LOCALAPPDATA") or ""
    if local:
        for c in sorted(glob(os.path.join(local, "com.bohrium.runtime", "windows-x86_64", "poppler-*",
                                            "dependencies", "poppler", "Library", "bin", "pdftoppm.exe")), reverse=True):
            if os.path.isfile(c):
                return c
    return None


def _font_candidates(bold: bool) -> List[str]:
    win = os.environ.get("WINDIR", r"C:\Windows")
    if bold:
        names = ["msyhbd.ttc", "msyhbd.ttf", "NotoSansCJK-Bold.ttc", "NotoSansCJKsc-Bold.otf",
                 "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]
    else:
        names = ["msyh.ttc", "msyh.ttf", "NotoSansCJK-Regular.ttc", "NotoSansCJKsc-Regular.otf",
                 "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"]
    dirs = [os.path.join(win, "Fonts"), "/usr/share/fonts", "/usr/local/share/fonts",
            "/System/Library/Fonts", "/Library/Fonts"]
    out = []
    for d in dirs:
        for n in names:
            out.append(os.path.join(d, n))
    for d in ("/usr/share/fonts/opentype/noto", "/usr/share/fonts/truetype/noto",
              "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation"):
        for n in names:
            out.append(os.path.join(d, n))
    return out


def _load_font(size: int, bold: bool = False):
    from PIL import ImageFont
    for path in _font_candidates(bold):
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size), os.path.basename(path)
            except Exception:
                continue
    try:
        return ImageFont.load_default(), "default"
    except Exception:
        return None, "none"


def _wrap(text: str, font, max_width: int, draw) -> List[str]:
    """Wrap mixed CJK/Latin text to width; keep Latin words/hyphenates intact."""
    text = " ".join(str(text).split())
    if not text:
        return [""]
    lines: List[str] = []
    cur = ""
    tokens = re.findall(r"[A-Za-z0-9]+(?:[-/][A-Za-z0-9]+)*|[^\sA-Za-z0-9]", text)
    for tok in tokens:
        sep = " " if (cur and cur[-1:].isascii() and cur[-1:].isalnum()
                      and tok[:1].isascii() and tok[:1].isalnum()) else ""
        cand = cur + sep + tok
        try:
            w = draw.textlength(cand, font=font)
        except Exception:
            w = len(cand) * (getattr(font, "size", 16) * 0.6)
        if cur and w > max_width and len(tok) > 1 and tok.isascii():
            lines.append(cur.rstrip())
            cur = tok
        elif cur and w > max_width:
            lines.append(cur.rstrip())
            cur = tok
        elif w > max_width and not cur:
            # a single very long token: character-wrap it rather than overflow
            for ch in tok:
                c2 = cur + ch
                if cur and draw.textlength(c2, font=font) > max_width:
                    lines.append(cur)
                    cur = ch
                else:
                    cur = c2
        else:
            cur = cand
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [""]


def _render_plan_images(plan: Dict[str, Any], aspect: float) -> Tuple[List[Any], List[str]]:
    from PIL import Image, ImageDraw
    W = 1600
    H = int(round(W / aspect)) if aspect else 900
    if H > 1200 or H < 600:
        W, H = 1600, 900
    imgs = []
    fonts_used: List[str] = []
    norm_title = _load_font(40, True)
    body = _load_font(27, False)
    foot = _load_font(16, False)
    for f in (norm_title[1], body[1], foot[1]):
        if f not in fonts_used:
            fonts_used.append(f)
    title_font, _ = norm_title
    body_font, _ = body
    foot_font, _ = foot
    slides = plan.get("slides", []) or []
    for idx, s in enumerate(slides, start=1):
        img = Image.new("RGB", (W, H), "#FFFFFF")
        d = ImageDraw.Draw(img)
        # accent rule at top
        d.rectangle([0, 0, W, 14], fill="#1B4965")
        kind = s.get("kind", "content")
        if kind == "title":
            title = str(s.get("title") or "学术汇报")
            sub = str(s.get("subtitle") or "")
            tsize = 56
            tf, fname = _load_font(tsize, True)
            if fname not in fonts_used:
                fonts_used.append(fname)
            lines = _wrap(title, tf, int(W * 0.82), d)
            while len(lines) > 4 and tsize > 32:
                tsize -= 4
                tf, fname = _load_font(tsize, True)
                lines = _wrap(title, tf, int(W * 0.82), d)
            y = int(H * 0.30)
            for ln in lines:
                d.text((int(W * 0.09), y), ln, font=tf, fill="#14213D")
                y += int(tsize * 1.25)
            d.rectangle([int(W * 0.09), y + 10, int(W * 0.09) + 150, y + 17], fill="#2A9D8F")
            if sub:
                sf, fname = _load_font(28, False)
                if fname not in fonts_used:
                    fonts_used.append(fname)
                y += 46
                for ln in _wrap(sub, sf, int(W * 0.82), d):
                    d.text((int(W * 0.09), y), ln, font=sf, fill="#52606D")
                    y += 40
        else:
            title = str(s.get("title") or "")
            tf, fname = _load_font(40, True)
            if fname not in fonts_used:
                fonts_used.append(fname)
            tl = _wrap(title, tf, int(W * 0.84), d)
            y = 58
            for ln in tl[:3]:
                d.text((int(W * 0.08), y), ln, font=tf, fill="#14213D")
                y += 52
            y += 8
            d.rectangle([int(W * 0.08), y, int(W * 0.08) + 130, y + 6], fill="#2A9D8F")
            y += 38
            pts = [str(x) for x in (s.get("points") or [])]
            # shrink body if needed; never hide the page content silently
            for fsize in (27, 25, 23, 21, 19):
                bf, fname = _load_font(fsize, False)
                line_h = int(fsize * 1.32)
                wrapped = []
                for pt in pts:
                    ls = _wrap(pt, bf, int(W * 0.80), d)
                    wrapped.extend(ls)
                if y + len(wrapped) * line_h <= H - 95:
                    body_font = bf
                    if fname not in fonts_used:
                        fonts_used.append(fname)
                    break
            else:
                bf, fname = _load_font(19, False)
                body_font = bf
                if fname not in fonts_used:
                    fonts_used.append(fname)
                line_h = 25
                wrapped = []
                for pt in pts:
                    wrapped.extend(_wrap(pt, bf, int(W * 0.80), d))
            # bullets (re-derive per point boundaries for clean dots)
            y0 = y
            for pt in pts:
                ls = _wrap(pt, body_font, int(W * 0.80), d)
                if y + len(ls) * line_h > H - 90:
                    # keep at least a marker that preview was clipped; full text is in PPTX
                    while y + line_h <= H - 90:
                        d.ellipse([int(W * 0.08), y + 10, int(W * 0.08) + 8, y + 18], fill="#2A9D8F")
                        d.text((int(W * 0.095), y), "…", font=body_font, fill="#52606D")
                        break
                    break
                for j, ln in enumerate(ls):
                    if j == 0:
                        d.ellipse([int(W * 0.08), y + 10, int(W * 0.08) + 9, y + 19], fill="#2A9D8F")
                        d.text((int(W * 0.105), y), ln, font=body_font, fill="#1F2933")
                    else:
                        d.text((int(W * 0.105), y), ln, font=body_font, fill="#1F2933")
                    y += line_h
                y += 7
        # footer
        d.line([int(W * 0.08), H - 58, int(W * 0.92), H - 58], fill="#D9E2EC", width=2)
        d.text((int(W * 0.08), H - 45), "paper2deck preview · plan-based storyboard (not pixel-accurate PPTX render)", font=foot_font, fill="#7B8794")
        d.text((int(W * 0.86), H - 45), "%d / %d" % (idx, len(slides)), font=foot_font, fill="#7B8794")
        imgs.append(img)
    return imgs, fonts_used


def _render_edge_check(preview_dir: str, rel_images: List[str]) -> Dict[str, Any]:
    """Check real rendered PNGs for content touching the slide edges.

    Detects text/shapes clipped at the slide boundary (a common export bug that a
    plan-only preview cannot see). Only meaningful for actual PPTX renders; the
    Pillow storyboard fallback is excluded.
    """
    from PIL import Image
    rows: List[Dict[str, Any]] = []
    any_risk = False
    for rel in rel_images:
        p = os.path.join(preview_dir, os.path.basename(str(rel)))
        if not os.path.isfile(p):
            continue
        try:
            im = Image.open(p).convert("RGB")
            w, h = im.size
            mw = max(1, int(w * 0.03))
            mh = max(1, int(h * 0.03))
            bands = {"top": im.crop((0, 0, w, mh)), "bottom": im.crop((0, h - mh, w, h)),
                     "left": im.crop((0, 0, mw, h)), "right": im.crop((w - mw, 0, w, h))}
            ratios = {}
            for name, band in bands.items():
                px = band.getdata()
                n = 0
                ink = 0
                for r, g, b in px:
                    n += 1
                    if not (r > 240 and g > 240 and b > 240):
                        ink += 1
                ratios[name] = round(ink / n, 4) if n else 0.0
            risk = any(v > 0.01 for v in ratios.values())
            any_risk = any_risk or risk
            rows.append({"image": rel, "edge_ink_ratio": ratios, "clip_risk": risk})
        except Exception:
            continue
    return {"slides_checked": len(rows), "slides_with_clip_risk": sum(1 for r in rows if r["clip_risk"]),
            "per_image": rows, "any_clip_risk": any_risk,
            "method": "sample 3% border bands of real rendered PNGs for non-white ink"}


def _office_render(deck_path: str, preview_dir: str) -> Dict[str, Any]:
    office = _find_office()
    if not office or not os.path.isfile(deck_path):
        return {"ok": False, "reason": "LibreOffice/soffice not found or deck missing"}
    os.makedirs(preview_dir, exist_ok=True)
    try:
        proc = subprocess.run([office, "--headless", "--convert-to", "pdf", "--outdir", preview_dir, deck_path],
                              capture_output=True, text=True, timeout=180)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": "office render failed: %s" % exc}
    pdfs = sorted(glob(os.path.join(preview_dir, "*.pdf")))
    if proc.returncode != 0 or not pdfs:
        return {"ok": False, "reason": "office render returned %d: %s" % (proc.returncode, (proc.stderr or "")[:240])}
    pdf = pdfs[0]
    target = os.path.join(preview_dir, "presentation.pdf")
    if os.path.abspath(pdf) != os.path.abspath(target):
        if os.path.exists(target):
            os.remove(target)
        os.replace(pdf, target)
    imgs: List[str] = []
    pdftoppm = _find_pdftoppm()
    if pdftoppm:
        try:
            subprocess.run([pdftoppm, "-png", "-r", "110", target, os.path.join(preview_dir, "slide")],
                           capture_output=True, text=True, timeout=180)
            imgs = sorted(glob(os.path.join(preview_dir, "slide*.png")))
        except Exception:
            imgs = []
    return {"ok": True, "pdf": "preview/presentation.pdf", "images": [os.path.relpath(x, os.path.dirname(preview_dir)).replace("\\", "/") for x in imgs],
            "source": "libreoffice" if imgs else "libreoffice_pdf_only", "office": os.path.basename(office)}


def _external_render(cmd_template: str, deck_path: str, preview_dir: str) -> Dict[str, Any]:
    """Run an external office renderer (e.g. the platform's office-renderer).

    `cmd_template` is a command line with {pptx} and {outdir} placeholders, e.g.
    "office-renderer --to pdf --png --out {outdir} {pptx}".  PDF/PNG files the
    renderer writes into {outdir} become the preview; nothing is re-drawn here.
    """
    import shlex

    def _q(p: str) -> str:
        return '"%s"' % p if " " in p and not p.startswith('"') else p

    cmd = cmd_template.replace("{pptx}", _q(deck_path)).replace("{outdir}", _q(preview_dir))
    argv = shlex.split(cmd, posix=(os.name != "nt"))
    argv = [a.strip('"') for a in argv] if os.name == "nt" else argv
    if not argv:
        return {"ok": False, "reason": "empty renderer command"}
    os.makedirs(preview_dir, exist_ok=True)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=300)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": "external renderer failed to run: %s" % exc}
    pdfs = sorted(glob(os.path.join(preview_dir, "*.pdf")))
    pngs = sorted(p for p in glob(os.path.join(preview_dir, "*.png"))
                  if not os.path.basename(p).startswith(("slide_", "contact_sheet")))
    if proc.returncode != 0 or not (pdfs or pngs):
        return {"ok": False, "reason": "external renderer returned %d and produced %d PDF / %d PNG: %s" % (
            proc.returncode, len(pdfs), len(pngs), (proc.stderr or proc.stdout or "")[:240])}
    pdf_rel = None
    if pdfs:
        target = os.path.join(preview_dir, "presentation.pdf")
        if os.path.abspath(pdfs[0]) != os.path.abspath(target):
            if os.path.exists(target):
                os.remove(target)
            os.replace(pdfs[0], target)
        pdf_rel = "preview/presentation.pdf"
    images: List[str] = []
    for i, p in enumerate(pngs, start=1):
        dst = os.path.join(preview_dir, "slide_%02d.png" % i)
        if os.path.abspath(p) != os.path.abspath(dst):
            if os.path.exists(dst):
                os.remove(dst)
            os.replace(p, dst)
        images.append("preview/slide_%02d.png" % i)
    return {"ok": True, "pdf": pdf_rel, "images": images, "source": os.path.basename(argv[0]),
            "office": "external", "renderer": cmd_template, "returncode": proc.returncode}


def generate_previews(plan: Dict[str, Any], out_dir: str, deck_path: str,
                      slide_size: Optional[List[int]] = None, renderer: Optional[str] = None) -> Dict[str, Any]:
    """Generate real preview PDF/PNG artifacts; return an info dict (never raises for missing PIL).

    Order: external renderer (when `renderer` or $OFFICE_RENDERER_CMD gives a command
    template) -> LibreOffice/soffice -> Pillow storyboard."""
    preview_dir = os.path.join(out_dir, "preview")
    os.makedirs(preview_dir, exist_ok=True)
    aspect = 16 / 9
    if slide_size and len(slide_size) == 2 and slide_size[0] and slide_size[1]:
        aspect = float(slide_size[0]) / float(slide_size[1])
    info: Dict[str, Any] = {"source": "none", "pdf": None, "images": [], "fonts_used": [], "warnings": []}
    ext_template = renderer or os.environ.get("OFFICE_RENDERER_CMD") or None
    if ext_template:
        ext = _external_render(ext_template, deck_path, preview_dir)
        if ext.get("ok"):
            info.update({"source": ext.get("source"), "pdf": ext.get("pdf"), "images": ext.get("images", []),
                         "images_source": (ext.get("source") if ext.get("images") else None),
                         "office": ext.get("office"), "external_renderer": {"command": ext_template, "returncode": 0}})
            info["warnings"].append("previews rendered by external renderer %r (not produced by this Skill); "
                                    "presentation.pptx is still the authoritative deck" % ext.get("source"))
            if info["images"]:
                edge = _render_edge_check(preview_dir, info["images"])
                info["edge_check"] = edge
                if edge.get("any_clip_risk"):
                    info["warnings"].append(
                        "rendered PNGs show ink touching slide edges on %d page(s): possible text/shape clip -- review presentation.pptx"
                        % edge.get("slides_with_clip_risk", 0))
        else:
            info["warnings"].append("external renderer did not produce a preview (%s); falling back" % ext.get("reason"))
            info["external_renderer"] = {"command": ext_template, "returncode": ext.get("returncode"),
                                         "error": ext.get("reason")}
    office = {"ok": False} if info.get("images") or info.get("pdf") else _office_render(deck_path, preview_dir)
    if office.get("ok"):
        info["source"] = office.get("source")
        info["pdf"] = office.get("pdf")
        info["images"] = office.get("images", [])
        info.setdefault("images_source", office.get("source") if office.get("images") else None)
        info["office"] = office.get("office")
        if info["images"] and office.get("source") == "libreoffice":
            # edge-clip check is only meaningful on a real PPTX render
            edge = _render_edge_check(preview_dir, info["images"])
            info["edge_check"] = edge
            if edge.get("any_clip_risk"):
                info["warnings"].append(
                    "rendered PNGs show ink touching slide edges on %d page(s): possible text/shape clip -- review presentation.pptx"
                    % edge.get("slides_with_clip_risk", 0))
        if not info["images"]:
            info["warnings"].append("office rendered PDF but pdftoppm was unavailable; PNG slide previews come from plan/skip")
    # Storyboard images: always produce PNGs when Pillow is available.  If
    # office rendering already gave actual PNGs, only make plan previews as a
    # contact supplement when no actual PNGs exist.
    try:
        imgs, fonts_used = _render_plan_images(plan, aspect)
    except Exception as exc:  # noqa: BLE001
        info["warnings"].append("Pillow preview unavailable: %s" % exc)
        imgs, fonts_used = [], []
    info["fonts_used"] = fonts_used
    if imgs:
        if not info["images"]:
            rels = []
            for i, img in enumerate(imgs, start=1):
                p = os.path.join(preview_dir, "slide_%02d.png" % i)
                img.save(p)
                rels.append("preview/" + os.path.basename(p))
            info["images"] = rels
            info["images_source"] = "pillow_plan_storyboard"
            # contact sheet
            try:
                from PIL import Image
                tw = 420
                th = int(round(tw / aspect))
                cols = 2
                rows = (len(imgs) + cols - 1) // cols
                sheet = Image.new("RGB", (cols * tw + (cols + 1) * 18, rows * th + (rows + 1) * 18), "#E8EEF2")
                for i, im in enumerate(imgs):
                    thumb = im.resize((tw, th))
                    x = 18 + (i % cols) * (tw + 18)
                    y = 18 + (i // cols) * (th + 18)
                    sheet.paste(thumb, (x, y))
                cp = os.path.join(preview_dir, "contact_sheet.png")
                sheet.save(cp)
                info["contact_sheet"] = "preview/contact_sheet.png"
            except Exception as exc:  # noqa: BLE001
                info["warnings"].append("contact sheet failed: %s" % exc)
        # build a plan-based PDF when office did not produce one
        if not info["pdf"]:
            try:
                pp = os.path.join(preview_dir, "presentation.pdf")
                imgs[0].save(pp, "PDF", resolution=120.0, save_all=True, append_images=imgs[1:])
                info["pdf"] = "preview/presentation.pdf"
                info["source"] = "pillow_plan_storyboard"
            except Exception as exc:  # noqa: BLE001
                info["warnings"].append("PDF preview write failed: %s" % exc)
        if info["source"] in ("pillow_plan_storyboard",):
            info["warnings"].append("previews are rendered from the page plan with Pillow, not pixel-accurate PowerPoint layout; open presentation.pptx for the authoritative deck")
    if not info["pdf"] and not info["images"]:
        info["warnings"].append("no preview could be generated (need Pillow or LibreOffice); SVG/deck remains available")
    return info
