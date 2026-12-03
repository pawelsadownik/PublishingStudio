"""Read geometry and declared print dimensions from KDP cover templates."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import math
import re

from .layout_common import POINTS, asset_path, norm_binding, norm_direction, norm_ink, pdf_reader, size_in_inches


TEMPLATES = Path(__file__).with_name("templates")
FILES = {
    "mystery": "PAPERBACK_6.000x9.000_144_BW_WHITE_en_US.pdf",
    "coding": "PAPERBACK_8.500x11.000_96_BW_WHITE_en_US.pdf",
    "adhd": "PAPERBACK_8.000x10.000_120_BW_WHITE_en_US.pdf",
}
PAIR = r'(\d+(?:\.\d+)?)\s*["”]\s*[x×]\s*(\d+(?:\.\d+)?)\s*["”]'


def _read_pair(text: str, suffix: str) -> tuple[float, float]:
    match = re.search(PAIR + r"\s*" + suffix, text, re.IGNORECASE)
    if not match:
        raise ValueError(f"Nie znaleziono wymiarów KDP ({suffix}). Użyj aktualnego szablonu English (US).")
    return tuple(float(value) for value in match.groups())


def _geometry(page, declared_width: float, declared_height: float) -> dict:
    fill = (0, 0, 0)
    rectangles = []
    verticals = []
    pen = None
    last_rectangle = None
    for operands, operator in page.get_contents().operations:
        if operator == b"rg":
            fill = tuple(round(float(value), 2) for value in operands)
        elif operator == b"re":
            last_rectangle = tuple(float(value) for value in operands)
        elif operator in {b"f", b"F", b"f*", b"S"}:
            if last_rectangle is not None:
                rectangles.append((last_rectangle, None if operator == b"S" else fill))
                last_rectangle = None
        elif operator == b"m":
            pen = tuple(float(value) for value in operands)
        elif operator == b"l" and pen is not None:
            x, y = map(float, operands)
            if abs(pen[0] - x) < .02:
                verticals.append((x, min(pen[1], y), max(pen[1], y)))
            pen = (x, y)

    colored = [rect for rect, color in rectangles if color and color[0] == 1 and 0 < color[1] < .95 and color[1] == color[2]]
    white = [rect for rect, color in rectangles if color == (1, 1, 1)]
    yellow = [rect for rect, color in rectangles if color == (1, 1, 0)]
    outlines = [rect for rect, color in rectangles if color is None]
    if len(colored) < 2 or len(white) < 2 or len(yellow) != 1 or not outlines:
        raise ValueError("Nie udało się odczytać czerwonych stref, białych pól i żółtego pola kodu z PDF szablonu.")
    full, central = sorted(colored, key=lambda rect: rect[2] * rect[3], reverse=True)[:2]
    safe, spine = sorted(white, key=lambda rect: rect[2] * rect[3], reverse=True)[:2]
    trim = max(outlines, key=lambda rect: rect[2] * rect[3])
    barcode = yellow[0]
    folds = sorted({x for x, y0, y1 in verticals if y1 - y0 >= full[3] * .95 and central[0] < x < central[0] + central[2]})
    if len(folds) != 2 or abs(full[2] - declared_width) > 1 or abs(full[3] - declared_height) > 1:
        raise ValueError("Rysunek prowadnic różni się od podpisanych wymiarów lub nie zawiera dwóch linii grzbietu.")
    x_scale = declared_width / full[2]
    y_scale = declared_height / full[3]

    def top_box(rect):
        x, y, width, height = rect
        return [round(value, 4) for value in (x * x_scale, declared_height - (y + height) * y_scale,
                                               (x + width) * x_scale, declared_height - y * y_scale)]

    back = (safe[0], safe[1], central[0] - safe[0], safe[3])
    front_x = central[0] + central[2]
    front = (front_x, safe[1], safe[0] + safe[2] - front_x, safe[3])
    return {
        "trim": top_box(trim), "back": top_box(back), "front": top_box(front),
        "spine": top_box(spine), "barcode": top_box(barcode),
        "folds": [round(x * x_scale, 4) for x in folds],
    }


def inspect_template(path: Path) -> dict:
    path = Path(path)
    if path.stat().st_size > 12 * 1024 * 1024:
        raise ValueError("Szablon KDP może mieć maksymalnie 12 MB.")
    try:
        reader = pdf_reader(path.read_bytes())
        if reader.is_encrypted or len(reader.pages) != 1:
            raise ValueError("Szablon KDP musi być jednostronicowym PDF-em bez hasła.")
        page = reader.pages[0]
        text = page.extract_text()
        width, height = _read_pair(text, r"Book\b")
        overall_width, overall_height = _read_pair(text, r"Overall\s+Dimensions\b")
        spine_match = re.search(r'(\d+(?:\.\d+)?)\s*["”]\s*Spine\s+Width', text, re.IGNORECASE)
        page_match = re.search(r"\b(\d{1,4})\s+Pages\b", text, re.IGNORECASE)
        paper_match = re.search(r"\b(White|Cream|Groundwood)\s+Paper\b", text, re.IGNORECASE)
        ink_match = re.search(r"Black\s*(?:&|and)\s*White|Standard\s+Colou?r|Premium\s+Colou?r", text, re.IGNORECASE)
        direction_match = re.search(r"Left\s+to\s+Right|Right\s+to\s+Left", text, re.IGNORECASE)
        if "paperback" not in text.lower() or not all((spine_match, page_match, paper_match, ink_match, direction_match)):
            raise ValueError("W nagłówku szablonu brakuje parametrów oprawy, papieru, druku lub stron.")
        if page.rotation % 360 or any(value <= 0 or value > 30 for value in (width, height, overall_width, overall_height)):
            raise ValueError("Nieobsługiwane wymiary lub obrócona strona szablonu KDP.")
        geometry = _geometry(page, overall_width * POINTS, overall_height * POINTS)
        media_width, media_height = size_in_inches(page)
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("Nie udało się odczytać jednostronicowego szablonu KDP w PDF.") from error
    return {
        "name": path.name, "file": path.name, "width": width, "height": height,
        "pages": int(page_match[1]), "paper": paper_match[1].lower(), "ink": norm_ink(ink_match[0]),
        "binding": "paperback", "direction": norm_direction(direction_match[0]),
        "overall_width": overall_width, "overall_height": overall_height, "spine": float(spine_match[1]),
        "media_width": media_width, "media_height": media_height, "geometry": geometry,
    }


@lru_cache(maxsize=3)
def _default_template(profile_id: str) -> dict:
    return inspect_template(TEMPLATES / FILES[profile_id])


def default_template(profile_id: str) -> dict:
    from copy import deepcopy
    return deepcopy(_default_template(profile_id))


def template_path(template: dict, directory: Path) -> Path:
    filename = template["file"]
    if filename in FILES.values():
        return TEMPLATES / filename
    return asset_path(directory, filename)


def template_mismatches(project: dict, template: dict | None = None) -> list[str]:
    if template is None:
        template = project.get("template") or {}
    if not template:
        return ["szablon"]
    settings = project["settings"]
    pairs = {
        "szerokość": math.isclose(float(settings["width"]), float(template["width"]), abs_tol=.0005),
        "wysokość": math.isclose(float(settings["height"]), float(template["height"]), abs_tol=.0005),
        "liczba stron": int(settings["pages"]) == int(template["pages"]),
        "papier": str(settings.get("paper", "white")).lower() == template["paper"],
        "druk": norm_ink(settings.get("ink", "bw")) == template["ink"],
        "oprawa": norm_binding(settings.get("binding", "paperback")) == template["binding"],
        "kierunek": norm_direction(settings.get("direction", "ltr")) == template["direction"],
    }
    return [label for label, same in pairs.items() if not same]
