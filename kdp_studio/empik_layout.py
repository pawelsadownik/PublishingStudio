"""Print geometry, PDF composition and exact-output previews for Empik paperbacks."""

from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from math import isclose
from pathlib import Path
import re

from PIL import Image, ImageDraw
from pypdf import PdfWriter
from pypdf.generic import RectangleObject
from reportlab.lib import colors
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from . import layout
from .layout_common import POINTS, SANS, SANS_BOLD, SERIF_BOLD, fonts_embedded, issue, load_fonts, pdf_reader, photo_cmyk, polish, tr
from .layout_cover import (THEMES, _artwork, _casefile_artwork, _casefile_front, _choose_color, _contrast, _number, _picture, _rect,
                           _spine_metrics, _text, _weighted)
from .layout_interior import InteriorPrint, interior as compose_interior


MM = POINTS / 25.4
BLEED_MM = 5
SAFE_MM = 5
OUTER_MM = 12
FORMATS = {"A5": (145, 205), "B5": (165, 235)}
ISBN_ODD = ("0001101", "0011001", "0010011", "0111101", "0100011", "0110001", "0101111", "0111011", "0110111", "0001011")
ISBN_PARITY = ("LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG", "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL")


def spine_mm(pages: int) -> Decimal:
    """Use the Empik Creamy 70 formula without changing the manuscript."""
    if isinstance(pages, bool) or int(pages) != pages or pages < 0:
        raise ValueError("Liczba stron musi być nieujemną liczbą całkowitą.")
    sheets = (int(pages) + 5) // 6 * 3
    return Decimal(1) + Decimal(sheets) * Decimal("0.1328")


def dimensions(fmt: str, pages: int) -> dict:
    if fmt not in FORMATS:
        raise ValueError("Wybierz format Empik A5 albo B5.")
    trim_w, trim_h = FORMATS[fmt]
    spine = spine_mm(pages)
    return {
        "format": fmt, "trim_width_mm": trim_w, "trim_height_mm": trim_h, "bleed_mm": BLEED_MM,
        "interior_width_mm": trim_w + 2 * BLEED_MM, "interior_height_mm": trim_h + 2 * BLEED_MM,
        "cover_width_mm": float(2 * trim_w + 2 * BLEED_MM + spine),
        "cover_height_mm": trim_h + 2 * BLEED_MM, "spine_mm": float(spine),
    }


def _isbn_value(project: dict) -> str:
    value = re.sub(r"[\s\-‐‑–]", "", str(project.get("empik", {}).get("isbn", "")))
    if not re.fullmatch(r"(?:978|979)[0-9]{10}", value):
        return ""
    total = sum(int(value[index]) * (3 if index % 2 else 1) for index in range(12))
    return value if (total + int(value[-1])) % 10 == 0 else ""


def interior(project: dict, asset_dir: Path, section: str = "all", *, proof: bool = False) -> tuple[bytes, dict]:
    edition = project["empik"]
    geometry = dimensions(edition["format"], 0)
    isbn = "" if proof else _isbn_value(project)
    width = geometry["interior_width_mm"]
    height = geometry["interior_height_mm"]
    spec = InteriorPrint(width * MM, height * MM, BLEED_MM * MM, float(edition.get("gutter_mm", 15)) * MM,
                         OUTER_MM * MM, 12 * MM, 14 * MM, isbn=isbn,
                         blank_pages=0 if proof else max(0, min(650, int(edition.get("blank_pages", 0)))),
                         publisher=edition.get("publisher", "") if not proof else "")
    data, report = compose_interior(project, asset_dir, section, print_spec=spec)
    actual = report["book_pages"]
    if not proof and not 30 <= actual <= 650:
        issue(report["issues"], "error", "interior", f"Środek ma {actual} str. Empik przyjmuje od 30 do 650 str.",
              "Zmień treść, skład lub liczbę pustych stron.")
    if not proof and not isbn:
        issue(report["issues"], "error", "empik.isbn", "Brakuje poprawnego numeru ISBN-13 na stronie redakcyjnej.",
              "Wpisz własny ISBN z poprawną cyfrą kontrolną.")
    report.update(width_mm=width, height_mm=height, editorial_page=2, isbn=isbn,
                  dimensions=dimensions(edition["format"], actual))
    return data, report


def _process_color(value):
    color = colors.toColor(value)
    if isinstance(color, colors.CMYKColor):
        c, m, y, k = color.cyan, color.magenta, color.yellow, color.black
    else:
        brightness = max(color.red, color.green, color.blue)
        if not brightness:
            return colors.CMYKColor(0, 0, 0, 1)
        c, m, y = (1 - channel / brightness for channel in (color.red, color.green, color.blue))
        k = 1 - brightness
    chroma = c + m + y
    factor = min(1, (2.4 - k) / chroma) if chroma else 1
    return colors.CMYKColor(c * factor, m * factor, y * factor, k)


def _ean_bits(isbn: str) -> str:
    parity = ISBN_PARITY[int(isbn[0])]
    bits = ["101"]
    for digit, kind in zip(isbn[1:7], parity):
        odd = ISBN_ODD[int(digit)]
        bits.append(odd if kind == "L" else odd[::-1].translate(str.maketrans("01", "10")))
    bits.append("01010")
    bits.extend(ISBN_ODD[int(digit)].translate(str.maketrans("01", "10")) for digit in isbn[7:])
    bits.append("101")
    return "".join(bits)


def _barcode(canvas, isbn: str, box: tuple, page_height: float) -> dict:
    left, top, right, bottom = box
    width = right - left
    x_mm = left + (width - 95 * .33) / 2
    y_mm = top + 1.5
    canvas.setFillColor(colors.CMYKColor(0, 0, 0, 0))
    _rect(canvas, tuple(value * MM for value in box), page_height, fill=True)
    canvas.setFillColor(colors.CMYKColor(0, 0, 0, 1))
    for match in re.finditer(r"1+", _ean_bits(isbn)):
        start, end = match.span()
        bar_h = 22.85 + (1.65 if start <= 2 or 45 <= start <= 49 or start >= 92 else 0)
        canvas.rect((x_mm + start * .33) * MM, page_height - (y_mm + bar_h) * MM,
                    (end - start) * .33 * MM, bar_h * MM, fill=1, stroke=0)
    canvas.setFont(SANS, 8)
    baseline = page_height - (bottom - 2.4) * MM
    canvas.drawCentredString((x_mm - 1.8) * MM, baseline, isbn[0])
    canvas.drawCentredString((x_mm + 24 * .33) * MM, baseline, isbn[1:7])
    canvas.drawCentredString((x_mm + 71 * .33) * MM, baseline, isbn[7:])
    return {"x_mm": x_mm, "y_mm": y_mm, "module_mm": .33, "bar_height_mm": 22.85, "modules": 95}


def _cover_map(width: float, height: float, trim_width: float) -> dict:
    fold_left = (BLEED_MM + trim_width) * MM
    fold_right = width - fold_left
    edge = (BLEED_MM + SAFE_MM) * MM
    return {
        "fold_left": fold_left, "fold_right": fold_right,
        "trim": (BLEED_MM * MM, BLEED_MM * MM, width - BLEED_MM * MM, height - BLEED_MM * MM),
        "back_safe": (edge, edge, fold_left - SAFE_MM * MM, height - edge),
        "front_safe": (fold_right + SAFE_MM * MM, edge, width - edge, height - edge),
        "spine_safe": (fold_left + 1.5 * MM, edge, fold_right - 1.5 * MM, height - edge),
    }


def _cover_guides(canvas, panels, height):
    canvas.setLineWidth(.9)
    canvas.setDash(4, 3)
    canvas.setStrokeColor(colors.HexColor("#FFAE75"))
    _rect(canvas, panels["trim"], height, stroke=True)
    canvas.setStrokeColor(colors.HexColor("#BDFFDB"))
    for panel in ("back_safe", "front_safe", "spine_safe"):
        box = panels[panel]
        if box[2] > box[0]:
            _rect(canvas, box, height, stroke=True)
    canvas.setStrokeColor(colors.HexColor("#80B9FF"))
    for name in ("fold_left", "fold_right"):
        x = panels[name]
        canvas.line(x, 0, x, height)
    canvas.setDash()


def _spine(canvas, project, box, height, foreground, title, calculated_mm, issues):
    settings = project.get("cover", {})
    spine = str(settings.get("spine", "")).replace("\n", " ").strip()
    if "show_spine" in settings:
        spine = (spine or title) if settings["show_spine"] else ""
    if not spine:
        return
    minimum = float(project["empik"].get("spine_text_min_mm", 7))
    if calculated_mm < minimum:
        issue(issues, "warning", "cover.spine", "Grzbiet jest węższy od progu napisu ustawionego dla tego wydania.",
              "Zmień próg projektu albo wyłącz napis na grzbiecie.")
        return
    left, top, right, bottom = box
    _, glyph_top, _, glyph_bottom = _spine_metrics().getbbox(spine, anchor="ls")
    glyph_span = (glyph_bottom - glyph_top) / 1000
    unit_width = stringWidth(spine, SANS_BOLD, 1)
    font_size = min(13, (right - left - .02) / max(glyph_span, .01),
                    (bottom - top - 12) / max(unit_width, .01))
    if font_size < 7:
        issue(issues, "error", "cover.spine", "Napis wychodzi poza pole składu grzbietu.",
              "Skróć lub wyłącz napis.")
        return
    canvas.saveState()
    canvas.translate((left + right) / 2, height - (top + bottom) / 2)
    canvas.rotate(-90)
    canvas.setFillColor(foreground)
    canvas.setFont(SANS_BOLD, font_size)
    canvas.drawCentredString(0, (glyph_top + glyph_bottom) * font_size / 2000, spine)
    canvas.restoreState()


def cover(project: dict, asset_dir: Path, pages: int, guides: bool = False, *, screen: bool = False) -> tuple[bytes, dict]:
    load_fonts()
    geom = dimensions(project["empik"]["format"], pages)
    width, height = geom["cover_width_mm"] * MM, geom["cover_height_mm"] * MM
    panels = _cover_map(width, height, geom["trim_width_mm"])
    bleed = BLEED_MM * MM
    layers = project.get("cover", {})
    title = str(layers.get("title") or project.get("title") or "")
    author = project.get("author", "")
    isbn = _isbn_value(project)
    issues = []
    profile = project["profile"]
    default_bg, default_fg, default_accent = THEMES[profile]
    background = _choose_color(layers.get("background"), default_bg)
    foreground = _choose_color(layers.get("foreground"), default_fg)
    accent = colors.HexColor(default_accent)
    font = SANS_BOLD if str(layers.get("font", "serif")).lower() in {"sans", "arial"} else SERIF_BOLD
    if _contrast(background, foreground) < 4.5:
        issue(issues, "warning", "cover.foreground", "Kontrast tytułu i tła jest niski.", "Sprawdź czytelność małych napisów.")
    work = BytesIO()
    canvas = Canvas(work, pagesize=(width, height), initialFontName=SANS, pageCompression=1,
                    lang="pl-PL" if polish(project) else "en-US", enforceColorSpace=None if screen else _process_color,
                    trimBox=(bleed, bleed, width - bleed, height - bleed), bleedBox=(0, 0, width, height))
    canvas.setTitle(title)
    if author:
        canvas.setAuthor(author)

    fold_left, fold_right = panels["fold_left"], panels["fold_right"]
    front_area = (fold_right, 0, width, height)
    canvas.setFillColor(background)
    _rect(canvas, (0, 0, width, height), height, fill=True)
    canvas.setFillColor(_weighted(background, colors.black, .16))
    _rect(canvas, (0, 0, fold_left, height), height, fill=True)
    canvas.setFillColor(_weighted(background, colors.black, .24))
    _rect(canvas, (fold_left, 0, fold_right, height), height, fill=True)
    dpi = _picture(canvas, project, front_area, background, height, asset_dir, issues, convert=photo_cmyk, screen=screen)
    if dpi is None:
        style = layers.get("style", profile)
        if style == "casefile":
            _casefile_artwork(canvas, front_area, height, background, _choose_color(layers.get("accent"), "#b7fc64"))
        else:
            _artwork(canvas, style if style in THEMES else profile, front_area, height, background, accent)

    first, top, last, bottom = panels["front_safe"]
    title_x, title_y = first + 12, top + (bottom - top) * .20
    title_width = last - first - 24
    title_size = _number(layers.get("title_size"), 35, 10, 112)
    body_size = _number(layers.get("body_size"), 13, 7, 42)
    author_size = _number(layers.get("author_size"), 13, 7, 60)
    if layers.get("style") == "casefile":
        _casefile_front(canvas, project, (first, top, last, bottom), height, foreground, background, issues)
    else:
        used = _text(canvas, title, font, title_size, foreground, title_x, title_y, title_width,
                     (bottom - top) * .36, height, issues, "cover.title")
        if not title:
            issue(issues, "error", "cover.title", "Brakuje tytułu książki.", "Uzupełnij tytuł wydania.")
        subtitle_y = title_y + min(used, (bottom - top) * .36) + 14
        _text(canvas, layers.get("subtitle", ""), SANS, body_size, foreground, title_x, subtitle_y, title_width,
              bottom - subtitle_y - max(105, author_size * 2.8), height, issues, "cover.subtitle")
        author_bottom = bottom - 13
        author_top = author_bottom - max(30, author_size * 2.45)
        if author:
            canvas.setFillColor(background)
            _rect(canvas, (title_x - 5, author_top - 5, last - 8, author_bottom + 3), height, fill=True)
            _text(canvas, author, SANS_BOLD, author_size, foreground, title_x, author_top, title_width,
                  author_bottom - author_top, height, issues, "cover.author")

    back_left, back_top, back_right, _ = panels["back_safe"]
    barcode_right = geom["trim_width_mm"] + BLEED_MM - SAFE_MM
    barcode_bottom = geom["cover_height_mm"] - BLEED_MM - SAFE_MM
    barcode_box = (barcode_right - 44, barcode_bottom - 31, barcode_right, barcode_bottom)
    back_x, back_title_y = back_left + 12, back_top + 26
    back_width = back_right - back_x - 12
    back_used = _text(canvas, title, font, min(25, title_size * .58), foreground, back_x, back_title_y,
                      back_width, 90, height, issues, "cover.back.title")
    back_text_y = back_title_y + min(back_used, 90) + 19
    back_content = layers.get("back", "")
    if not back_content:
        back_content = project["empik"].get("description", "")
    back_text_height = barcode_box[1] * MM - back_text_y - 32
    _text(canvas, back_content, SANS, body_size, foreground, back_x, back_text_y, back_width,
          back_text_height, height, issues, "cover.back")

    serial_geometry = None
    if isbn:
        serial_geometry = _barcode(canvas, isbn, barcode_box, height)
        canvas.setFillColor(foreground)
        canvas.setFont(SANS_BOLD, 9)
        canvas.drawRightString(barcode_box[2] * MM, height - (barcode_box[1] - 2.2) * MM, f"ISBN {isbn}")
    else:
        issue(issues, "error", "empik.isbn", "Brakuje poprawnego ISBN-13 do kodu kreskowego.",
              "Wpisz ISBN wydania z poprawną cyfrą kontrolną.")
    _spine(canvas, project, panels["spine_safe"], height, foreground, title, geom["spine_mm"], issues)
    if guides:
        _cover_guides(canvas, panels, height)
    canvas.showPage()
    canvas.save()
    data = work.getvalue()
    reader = pdf_reader(data)
    embedded = fonts_embedded(reader)
    size_ok = len(reader.pages) == 1 and isclose(float(reader.pages[0].mediabox.width), width, abs_tol=.001)
    size_ok = size_ok and isclose(float(reader.pages[0].mediabox.height), height, abs_tol=.001)
    if not embedded:
        issue(issues, "error", "cover", "Nie wszystkie czcionki okładki zostały osadzone w PDF.")
    if not size_ok:
        issue(issues, "error", "cover", "Wymiary zapisanej okładki różnią się od zaplanowanych.")
    return data, dict(pages=1, book_pages=pages, width=width / POINTS, height=height / POINTS,
                      width_mm=geom["cover_width_mm"], height_mm=geom["cover_height_mm"], dimensions=geom,
                      spine_mm=geom["spine_mm"], artwork_dpi=dpi, size_ok=size_ok, fonts_embedded=embedded,
                      barcode_mm=barcode_box, barcode_geometry=serial_geometry, isbn=isbn, guides=bool(guides),
                      issues=issues, sections=[dict(page=1, section="cover", title=title)],
                      front_trim=(fold_right, bleed, width - bleed, height - bleed))


def front_jpg(cover_pdf: bytes, project: dict, pages: int) -> bytes:
    """Rasterize the front trim rectangle, excluding spine and bleed."""
    geom = dimensions(project["empik"]["format"], pages)
    trim_w, trim_h = geom["trim_width_mm"], geom["trim_height_mm"]
    reader = pdf_reader(cover_pdf)
    if len(reader.pages) != 1:
        raise ValueError("Pełna okładka powinna mieć jedną stronę.")
    writer = PdfWriter()
    page = writer.add_page(reader.pages[0])
    right = float(page.mediabox.right) - BLEED_MM * MM
    actual_height = float(page.mediabox.height)
    if (not isclose(right, (geom["cover_width_mm"] - BLEED_MM) * MM, abs_tol=.01)
            or not isclose(actual_height, geom["cover_height_mm"] * MM, abs_tol=.01)):
        raise ValueError("Format pełnej okładki nie zgadza się z wydaniem Empik.")
    box = (right - trim_w * MM, BLEED_MM * MM, right, (BLEED_MM + trim_h) * MM)
    page.mediabox = RectangleObject(box)
    page.cropbox = RectangleObject(box)
    page.trimbox = RectangleObject(box)
    page.bleedbox = RectangleObject(box)
    cropped = BytesIO()
    writer.write(cropped)
    target_h = round(1600 * trim_h / trim_w)
    with Image.open(BytesIO(layout.render_page(cropped.getvalue(), width=1600))) as source:
        image = source.convert("RGB")
        if image.size != (1600, target_h):
            image = image.resize((1600, target_h), Image.Resampling.LANCZOS)
    for quality in (95, 88, 78, 65):
        encoded = BytesIO()
        image.save(encoded, "JPEG", quality=quality, optimize=True, dpi=(300, 300))
        if encoded.tell() <= 8_000_000:
            return encoded.getvalue()
    raise ValueError("Podgląd przodu przekracza limit 8 MB po kompresji JPG.")


def _guide_png(png: bytes, project: dict, page, book_page: int, part: str) -> Image.Image:
    with Image.open(BytesIO(png)) as source:
        image = source.convert("RGB")
    sx = image.width / float(page.mediabox.width)
    sy = image.height / float(page.mediabox.height)
    draw = ImageDraw.Draw(image, "RGBA")
    if part == "cover":
        panels = _cover_map(float(page.mediabox.width), float(page.mediabox.height), FORMATS[project["empik"]["format"]][0])
        for panel, color in [("trim", "#F8B484"), ("back_safe", "#90F1CF"), ("front_safe", "#90F1CF"), ("spine_safe", "#90F1CF")]:
            x0, y0, x1, y1 = panels[panel]
            if x1 > x0:
                draw.rectangle((x0 * sx, y0 * sy, x1 * sx, y1 * sy), outline=color, width=2)
        for panel in ("fold_left", "fold_right"):
            x = panels[panel] * sx
            draw.line((x, 0, x, image.height), fill="#87AAFF", width=2)
    else:
        trim_x, trim_y = BLEED_MM * MM * sx, BLEED_MM * MM * sy
        bleed_tint = (204, 129, 90, 29)
        draw.rectangle((0, 0, image.width, trim_y), fill=bleed_tint)
        draw.rectangle((0, image.height - trim_y, image.width, image.height), fill=bleed_tint)
        draw.rectangle((0, trim_y, trim_x, image.height - trim_y), fill=bleed_tint)
        draw.rectangle((image.width - trim_x, trim_y, image.width, image.height - trim_y), fill=bleed_tint)
        draw.rectangle((trim_x, trim_y, image.width - trim_x, image.height - trim_y), outline="#A9623C", width=2)
        inside = float(project["empik"].get("gutter_mm", 15)) * MM * sx
        rtl = str(project["settings"].get("direction", "ltr")).lower() in {"rtl", "right to left"}
        left = (book_page % 2 == 1) != rtl
        gutter = trim_x + inside if left else image.width - trim_x - inside
        gutter_edges = (trim_x, gutter) if left else (gutter, image.width - trim_x)
        draw.rectangle((gutter_edges[0], trim_y, gutter_edges[1], image.height - trim_y), fill=(67, 130, 123, 32))
        draw.line((gutter, trim_y, gutter, image.height - trim_y), fill="#43827B", width=2)
    return image


def preview(pdf: bytes, project: dict, part: str = "interior", index: int = 0, guides: bool = False,
            spread: bool = False, width: int = 1000, *, book_page: int | None = None) -> bytes:
    reader = pdf_reader(pdf)
    if not 0 <= index < len(reader.pages):
        raise ValueError("Wybrana strona podglądu nie istnieje.")
    indices = [index]
    if part == "interior" and spread and (index or book_page and book_page % 2 == 0):
        physical_page = book_page if book_page is not None else index + 1
        first = index if physical_page % 2 == 0 else index - 1
        indices = list(range(first, min(first + 2, len(reader.pages))))
    tile_width = (width - 6) // 2 if len(indices) == 2 else width
    panes = []
    for item in indices:
        png = layout.render_page(pdf, item, tile_width)
        if guides:
            physical = book_page + item - index if book_page is not None else item + 1
            panes.append(_guide_png(png, project, reader.pages[item], physical, part))
        elif len(indices) == 1:
            return png
        else:
            with Image.open(BytesIO(png)) as source:
                panes.append(source.convert("RGB"))
    image = Image.new("RGB", (sum(tile.width for tile in panes) + (len(panes) - 1) * 6,
                              max(tile.height for tile in panes)), "#D5DDD8")
    x = 0
    for tile in panes:
        image.paste(tile, (x, 0))
        x += tile.width + 6
    output = BytesIO()
    image.save(output, "PNG")
    return output.getvalue()
