"""Shared print units, fonts and artifact inspection."""

from __future__ import annotations

from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import Lock
import os

from PIL import Image, ImageChops
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


POINTS = 72
SERIF = "StudioSerif"
SERIF_BOLD = "StudioSerifBold"
SANS = "StudioSans"
SANS_BOLD = "StudioSansBold"
DISPLAY = "StudioDisplay"
MONO = "StudioMono"
INK = colors.HexColor("#202521")
MUTED = colors.HexColor("#4F5B52")
RULE = colors.HexColor("#A2ACA3")
PAPER = colors.HexColor("#F1F4F0")
FONT_LOCK = Lock()


def load_fonts() -> None:
    with FONT_LOCK:
        _register_fonts()


@lru_cache(maxsize=1)
def _register_fonts() -> None:
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    liberation = Path("/usr/share/fonts/truetype/liberation2")
    dejavu = Path("/usr/share/fonts/truetype/dejavu")
    for name, candidates in {
        SERIF: (windows / "georgia.ttf", liberation / "LiberationSerif-Regular.ttf", dejavu / "DejaVuSerif.ttf"),
        SERIF_BOLD: (windows / "georgiab.ttf", liberation / "LiberationSerif-Bold.ttf", dejavu / "DejaVuSerif-Bold.ttf"),
        SANS: (windows / "arial.ttf", liberation / "LiberationSans-Regular.ttf", dejavu / "DejaVuSans.ttf"),
        SANS_BOLD: (windows / "arialbd.ttf", liberation / "LiberationSans-Bold.ttf", dejavu / "DejaVuSans-Bold.ttf"),
        DISPLAY: (windows / "impact.ttf", windows / "arialbd.ttf", dejavu / "DejaVuSansCondensed-Bold.ttf",
                  liberation / "LiberationSans-Bold.ttf", dejavu / "DejaVuSans-Bold.ttf"),
        MONO: (windows / "cour.ttf", liberation / "LiberationMono-Regular.ttf", dejavu / "DejaVuSansMono.ttf"),
    }.items():
        path = next((candidate for candidate in candidates if candidate.is_file()), None)
        if path is None:
            raise RuntimeError(f"Nie znaleziono czcionki TrueType dla roli {name}.")
        pdfmetrics.registerFont(TTFont(name, str(path)))


def polish(project: dict) -> bool:
    return str(project.get("language", "en")).lower().startswith("pl")


def tr(project: dict, pl: str, en: str) -> str:
    return pl if polish(project) else en


def issue(issues: list, severity: str, location: str, detail: str, suggestion: str = "") -> None:
    entry = dict(severity=severity, location=str(location), detail=detail, suggestion=suggestion)
    if entry not in issues:
        issues.append(entry)


def asset_path(asset_dir: Path, name: str) -> Path:
    base = Path(asset_dir).resolve()
    path = (base / name).resolve()
    if not name or Path(name).is_absolute() or path == base or base not in path.parents:
        raise ValueError("Nieprawidłowa ścieżka pliku projektu.")
    return path


def pdf_reader(data: bytes) -> PdfReader:
    return PdfReader(BytesIO(data), strict=True)


def size_in_inches(page) -> tuple[float, float]:
    return round(float(page.mediabox.width) / POINTS, 5), round(float(page.mediabox.height) / POINTS, 5)


def fonts_embedded(reader: PdfReader) -> bool:
    for page in reader.pages:
        fonts = page["/Resources"].get("/Font", {})
        if hasattr(fonts, "get_object"):
            fonts = fonts.get_object()
        for reference in fonts.values():
            font = reference.get_object()
            desc = font.get("/FontDescriptor")
            if not desc or not any(name in desc.get_object() for name in ("/FontFile", "/FontFile2", "/FontFile3")):
                return False
    return True


def print_cmyk(value):
    color = colors.toColor(value)
    if isinstance(color, colors.CMYKColor):
        return color
    light = max(color.red, color.green, color.blue)
    if light == 0:
        return colors.CMYKColor(0, 0, 0, 1)
    return colors.CMYKColor((light - color.red) / light, (light - color.green) / light,
                            (light - color.blue) / light, 1 - light)


def print_gray(value):
    color = colors.toColor(value)
    return colors.CMYKColor(0, 0, 0, 1 - (.2126 * color.red + .7152 * color.green + .0722 * color.blue))


def photo_cmyk(image):
    """Keep chroma on press by moving the common undercolor into black."""
    cyan, magenta, yellow, _ = image.convert("CMYK").split()
    black = ImageChops.darker(ImageChops.darker(cyan, magenta), yellow)
    return Image.merge("CMYK", (ImageChops.subtract(cyan, black), ImageChops.subtract(magenta, black),
                                ImageChops.subtract(yellow, black), black))


def norm_ink(value) -> str:
    ink = str(value).strip().lower().replace("_", " ")
    if ink in {"b&w", "bw", "black & white", "black and white", "black", "black ink"}:
        return "bw"
    if "standard" in ink:
        return "standard"
    if "premium" in ink:
        return "premium"
    return ink


def norm_binding(value) -> str:
    text = str(value).strip().lower()
    return "paperback" if text in {"paperback", "miękka", "miękka oprawa"} else text


def norm_direction(value) -> str:
    text = str(value).strip().lower().replace("-", " ").replace("_", " ")
    return {"left to right": "ltr", "right to left": "rtl"}.get(text, text)
