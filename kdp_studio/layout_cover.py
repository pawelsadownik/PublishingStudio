"""Draw editable wraparound covers and preview layers from signed KDP geometry."""

from __future__ import annotations

from io import BytesIO
from functools import lru_cache
from math import isclose, pi, sin, cos
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageFont, ImageOps
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import getFont, stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from .layout_common import (DISPLAY, POINTS, SANS, SANS_BOLD, SERIF_BOLD, asset_path, fonts_embedded, issue,
                            load_fonts, pdf_reader, polish, print_cmyk, size_in_inches, tr)
from .layout_templates import default_template, template_mismatches, template_path


THEMES = {
    "mystery": ("#1A2825", "#F4E9D1", "#D3AB74"),
    "coding": ("#162E3E", "#E7F6F4", "#71CBB9"),
    "adhd": ("#32473C", "#FFF3D7", "#E8B480"),
}


def _choose_color(value, fallback):
    if isinstance(value, str) and len(value) in {4, 7} and value.startswith("#"):
        try:
            if len(value) == 4:
                value = "#" + "".join(character * 2 for character in value[1:])
            return colors.HexColor(value)
        except ValueError:
            pass
    return colors.HexColor(fallback)


def _weighted(color, tint, weight):
    return colors.Color(color.red * (1 - weight) + tint.red * weight,
                        color.green * (1 - weight) + tint.green * weight,
                        color.blue * (1 - weight) + tint.blue * weight)


def _contrast(first, second):
    def luminance(color):
        channels = [component / 12.92 if component <= .04045 else ((component + .055) / 1.055) ** 2.4
                    for component in (color.red, color.green, color.blue)]
        return sum(weight * component for weight, component in zip((.2126, .7152, .0722), channels))

    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + .05) / (dark + .05)


def _number(value, fallback, lower, upper):
    try:
        return min(upper, max(lower, float(value)))
    except (ValueError, TypeError):
        return fallback


@lru_cache(maxsize=1)
def _spine_metrics():
    return ImageFont.truetype(getFont(SANS_BOLD).face.filename, 1000)


def _rect(canvas, box, page_height, stroke=False, fill=False):
    left, top, right, bottom = box
    canvas.rect(left, page_height - bottom, right - left, bottom - top, stroke=int(stroke), fill=int(fill))


def _clip(canvas, box, page_height):
    left, top, right, bottom = box
    boundary = canvas.beginPath()
    boundary.rect(left, page_height - bottom, right - left, bottom - top)
    canvas.clipPath(boundary, stroke=0, fill=0)


def _text(canvas, content, font, size, color, x, top, width, max_height, height, issues, label):
    if not str(content).strip():
        return 0
    safe = escape(str(content)).replace("\n", "<br/>")
    style = ParagraphStyle(label, fontName=font, fontSize=size, leading=size * 1.20,
                           textColor=color, splitLongWords=True)
    text = Paragraph(safe, style)
    _, text_height = text.wrap(width, max_height)
    if text_height > max_height:
        issue(issues, "error", label, "Tekst wychodzi poza strefę bezpieczną lub wchodzi w pole kodu.",
              "Zmniejsz stopień pisma albo skróć tekst.")
    if max_height > 0:
        canvas.saveState()
        _clip(canvas, (x, top, x + width, top + max_height), height)
        text.drawOn(canvas, x, height - top - text_height)
        canvas.restoreState()
    return text_height


def _casefile_front(canvas, project, box, page_height, foreground, background, issues):
    layers = project["cover"]
    title = str(project.get("title", "")).strip()
    if not title:
        issue(issues, "error", "cover.title", "Brakuje tytułu książki.", "Uzupełnij tytuł wydania.")
        return
    left, top, right, bottom = box
    margin = (right - left) * .045
    width = right - left - 2 * margin
    panel_height = bottom - top
    center = (left + right) / 2
    accent = _choose_color(layers.get("accent"), "#b7fc64")
    words = title.upper().split()
    size = _number(layers.get("title_size"), 76, 10, 112)
    if len(words) > 1 and stringWidth(" ".join(words), DISPLAY, size) > width:
        pairs = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
        lines = min(pairs, key=lambda pair: abs(stringWidth(pair[0], DISPLAY, 1)
                                                 - 1.48 * stringWidth(pair[1], DISPLAY, 1)))
    else:
        lines = (" ".join(words),)
    sizes = [min(size * (1 if index == 0 else 1.48), width / max(stringWidth(line, DISPLAY, 1), .01))
             for index, line in enumerate(lines)]
    scale = min(1, panel_height * .39 / sum(sizes))
    y = page_height - top - panel_height * .03
    canvas.setFillColor(foreground)
    for line, chosen in zip(lines, sizes):
        chosen *= scale
        canvas.setFont(DISPLAY, chosen)
        y -= chosen * .91
        canvas.drawCentredString(center, y, line)
        y -= chosen * .13

    subtitle = str(layers.get("subtitle", "")).strip().upper()
    author = str(project.get("author", "")).strip()
    author_height = panel_height * .045 if author else 0
    band_height = panel_height * .068
    band_bottom = bottom - author_height
    if subtitle:
        canvas.setFillColor(accent)
        _rect(canvas, (left + margin, band_bottom - band_height, right - margin, band_bottom), page_height, fill=True)
        preferred = _number(layers.get("body_size"), 13, 7, 42)
        if project.get("investigation", {}).get("press_mode"):
            preferred *= 1.38
        size = min(preferred, band_height * .57,
                   (width - 16) / max(stringWidth(subtitle, DISPLAY, 1), .01))
        canvas.setFillColor(colors.black if _contrast(accent, colors.black) >= 4.5 else colors.white)
        canvas.setFont(DISPLAY, size)
        canvas.drawCentredString(center, page_height - band_bottom + (band_height - size * .72) / 2, subtitle)
        if size < 8:
            issue(issues, "warning", "cover.subtitle", "Podtytuł jest drobny na okładce.", "Sprawdź miniaturę lub skróć podtytuł.")
    if author:
        size = min(_number(layers.get("author_size"), 11, 7, 60), author_height * .55,
                   (width - 14) / max(stringWidth(author, SANS_BOLD, 1), .01))
        canvas.setFillColor(background)
        _rect(canvas, (left + margin, band_bottom + 2, right - margin, bottom), page_height, fill=True)
        canvas.setFillColor(foreground)
        canvas.setFont(SANS_BOLD, size)
        canvas.drawCentredString(center, page_height - bottom + author_height * .24, author)


def _casefile_artwork(canvas, panel, height, background, accent):
    """Press artwork drawn at trim size with opaque vector shapes."""
    left, top, right, bottom = panel
    wide, tall = right - left, bottom - top
    width, length = wide * .63, tall * .405
    canvas.saveState()
    _clip(canvas, panel, height)
    canvas.translate(left + wide * .49, height - top - tall * .638)
    canvas.rotate(3)
    canvas.translate(-width / 2, -length / 2)
    canvas.setFillColor(_weighted(background, colors.black, .41))
    canvas.roundRect(7, -7, width, length, 2, fill=1, stroke=0)
    canvas.setFillColor(colors.HexColor("#f4e3bf"))
    canvas.roundRect(0, 0, width, length, 2, fill=1, stroke=0)
    canvas.setStrokeColor(colors.HexColor("#d3bd93"))
    canvas.setLineWidth(.48)
    for level in (.15, .26, .36, .46, .56, .66, .76, .86):
        y = level * length
        canvas.line(width * .12, y, width * .92, y)
    canvas.setFillColor(background)
    for level in (.09, .2, .31, .42, .53, .64, .75, .86, .95):
        canvas.circle(width * .046, level * length, width * .0095, fill=1, stroke=0)
    for level, measure in ((.86, .67), (.76, .48), (.66, .72), (.56, .57), (.46, .44),
                           (.36, .61), (.26, .55), (.15, .36)):
        canvas.rect(width * .16, level * length, width * measure, length * .024, fill=1, stroke=0)
    y = length * .457
    canvas.setFillColor(_weighted(background, colors.black, .28))
    canvas.rect(width * .467, y - 4, width * .70, length * .038, fill=1, stroke=0)
    canvas.setFillColor(accent)
    canvas.rect(width * .45, y, width * .71, length * .037, fill=1, stroke=0)
    canvas.setFillColor(background)
    canvas.rect(width * .48, y + length * .008, width * .43, length * .019, fill=1, stroke=0)
    canvas.restoreState()


def _artwork(canvas, profile, panel, height, base, accent):
    left, top, right, bottom = panel
    span = right - left
    canvas.saveState()
    _clip(canvas, panel, height)
    if profile == "mystery":
        x, y = left + span * .75, height - bottom + 137
        for index in range(7):
            canvas.setStrokeColor(_weighted(base, accent, .24 + index * .062))
            canvas.setLineWidth(1 + .26 * (index % 2))
            canvas.circle(x, y, 34 + index * 24, fill=0)
        canvas.setStrokeColor(accent)
        canvas.setLineWidth(1.75)
        canvas.line(x, y, x + 120 * cos(pi / 5), y + 120 * sin(pi / 5))
        canvas.setFillColor(accent)
        for dx, dy in ((0, 0), (52, -45), (81, 64)):
            canvas.circle(x + dx, y + dy, 3.2, stroke=0, fill=1)
    elif profile == "coding":
        cell = 31
        start_x, start_y = left + span * .41, height - bottom + 85
        canvas.setStrokeColor(_weighted(base, accent, .30))
        canvas.setLineWidth(.9)
        for index in range(9):
            canvas.line(start_x + index * cell, start_y, start_x + index * cell, start_y + 7 * cell)
        for index in range(8):
            canvas.line(start_x, start_y + index * cell, start_x + 8 * cell, start_y + index * cell)
        for (u, v), amount in (((1, 1), .78), ((2, 1), .34), ((3, 1), .57), ((3, 2), .82), ((3, 3), .66), ((4, 3), .39), ((5, 3), .91), ((5, 4), .66), ((5, 5), .79)):
            canvas.setFillColor(_weighted(base, accent, amount))
            canvas.roundRect(start_x + u * cell + 2, start_y + v * cell + 2, cell - 4, cell - 4, 5, stroke=0, fill=1)
    else:
        start_x, start_y = left + span * .35, height - bottom + 95
        for index in range(4):
            canvas.setFillColor(_weighted(base, accent, .35 + index * .17))
            canvas.roundRect(start_x + index * 43, start_y + index * 28, 53 + index * 13, 30, 15, stroke=0, fill=1)
        canvas.setStrokeColor(accent)
        canvas.setLineWidth(1.3)
        canvas.circle(start_x + 188, start_y + 157, 21, fill=0)
    canvas.restoreState()


def _picture(canvas, project, area, background, height, directory, issues, convert=None, *, screen=False):
    cover_settings = project.get("cover", {})
    filename = cover_settings.get("image")
    if not filename:
        return None
    try:
        with Image.open(asset_path(directory, filename)) as image:
            source = ImageOps.exif_transpose(image)
            if source.width * source.height > 60_000_000:
                raise ValueError("Obraz jest za duży.")
            rgb = tuple(round(component * 255) for component in (background.red, background.green, background.blue))
            base = Image.new("RGBA", source.size, rgb + (255,))
            base.alpha_composite(source.convert("RGBA"))
            image = base.convert("RGB")
            if cover_settings.get("style") != "casefile":
                image = Image.blend(image, Image.new("RGB", source.size, rgb), .61)
    except (OSError, ValueError, Image.DecompressionBombError):
        issue(issues, "error", "Grafika okładki", "Brak dostępnej grafiki okładki.", "Zaimportuj grafikę ponownie.")
        return None

    left, top, right, bottom = area
    area_width, area_height = right - left, bottom - top
    zoom = _number(cover_settings.get("zoom"), 1, 1, 3)
    position_x = (_number(cover_settings.get("x"), 0, -1, 1) + 1) * .5
    position_y = (_number(cover_settings.get("y"), 0, -1, 1) + 1) * .5
    factor = max(area_width / image.width, area_height / image.height) * zoom
    drawn_w, drawn_h = image.width * factor, image.height * factor
    draw_x = left - (drawn_w - area_width) * position_x
    draw_top = top - (drawn_h - area_height) * position_y
    dpi = POINTS / factor
    if dpi + .01 < 300:
        issue(issues, "error", "Grafika okładki", f"Rozdzielczość po wykadrowaniu wynosi {dpi:.0f} DPI.",
              "Użyj obrazu zapewniającego 300 DPI przy wybranym powiększeniu.")
    canvas.saveState()
    _clip(canvas, area, height)
    if not screen:
        image = convert(image) if convert else image.convert("CMYK")
    canvas.drawImage(ImageReader(image), draw_x, height - draw_top - drawn_h, drawn_w, drawn_h)
    canvas.restoreState()
    return round(dpi)


def _print_guides(canvas, geo, height, project):
    canvas.setLineWidth(1.25)
    canvas.setDash(4, 3)
    canvas.setStrokeColor(colors.HexColor("#FFAE75"))
    _rect(canvas, geo["trim"], height, stroke=True)
    canvas.setStrokeColor(colors.HexColor("#BDFFDB"))
    for key in ("back", "front", "spine"):
        _rect(canvas, geo[key], height, stroke=True)
    canvas.setStrokeColor(colors.HexColor("#80B9FF"))
    for x in geo["folds"]:
        canvas.line(x, 0, x, height)
    canvas.setStrokeColor(colors.HexColor("#607E74"))
    _rect(canvas, geo["barcode"], height, stroke=True)
    canvas.setFillColor(colors.HexColor("#28423B"))
    canvas.setFont(SANS_BOLD, 9)
    x0, top, x1, bottom = geo["barcode"]
    canvas.drawCentredString((x0 + x1) / 2, height - (top + bottom) / 2, tr(project, "Pole kodu KDP", "KDP barcode area"))


def _reference_layer(data: bytes, path: Path, size: tuple[float, float]) -> bytes:
    """Place the actual supplied/imported template into an isolated translucent PDF form."""
    source = pdf_reader(path.read_bytes()).pages[0]
    reader = pdf_reader(data)
    writer = PdfWriter()
    target = writer.add_page(reader.pages[0])
    resources = target["/Resources"].get_object()
    template = DecodedStreamObject()
    template.set_data(source.get_contents().get_data())
    template.update({
        NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
        NameObject("/BBox"): ArrayObject([FloatObject(float(value)) for value in source.mediabox]),
        NameObject("/Resources"): source["/Resources"].clone(writer),
        NameObject("/Group"): DictionaryObject({NameObject("/S"): NameObject("/Transparency"),
                                                NameObject("/CS"): NameObject("/DeviceRGB")}),
    })
    if "/XObject" not in resources:
        resources[NameObject("/XObject")] = DictionaryObject()
    resources["/XObject"][NameObject("/StudioTemplate")] = writer._add_object(template)
    resources[NameObject("/ExtGState")] = DictionaryObject({NameObject("/StudioOverlay"): DictionaryObject({
        NameObject("/CA"): FloatObject(.26), NameObject("/ca"): FloatObject(.26),
    })})
    overlay = DecodedStreamObject()
    xscale = size[0] / float(source.mediabox.width)
    yscale = size[1] / float(source.mediabox.height)
    layer = f"\nq /StudioOverlay gs {xscale:.7f} 0 0 {yscale:.7f} 0 0 cm /StudioTemplate Do Q\n".encode("ascii")
    overlay.set_data(target.get_contents().get_data() + layer)
    target.replace_contents(overlay)
    writer.pdf_header = "%PDF-1.4"
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()


def cover(project: dict, asset_dir: Path, guides: bool | str = False, *, screen: bool = False) -> tuple[bytes, dict]:
    """Compose a full wrap cover, optionally with extracted guides or the source template."""
    load_fonts()
    assigned = project.get("template")
    template = assigned or default_template(project["profile"])
    changes = template_mismatches(project)
    issues = []
    path = None
    if assigned:
        try:
            path = template_path(template, asset_dir)
            if not path.is_file():
                raise FileNotFoundError(path)
        except (OSError, ValueError):
            changes.append("plik PDF szablonu")
    if changes:
        issue(issues, "error", "Szablon KDP", f"Niedopasowanie: {', '.join(changes)}.",
              "Zaimportuj szablon KDP dla aktualnego formatu, papieru i liczby stron.")
    geo = template["geometry"]
    size = template["overall_width"] * POINTS, template["overall_height"] * POINTS
    width, height = size
    layers = project.get("cover", {})
    default_bg, default_fg, default_accent = THEMES[project["profile"]]
    background = _choose_color(layers.get("background"), default_bg)
    foreground = _choose_color(layers.get("foreground"), default_fg)
    accent = colors.HexColor(default_accent)
    if _contrast(background, foreground) < 4.5:
        issue(issues, "warning", "Kolory okładki", "Kontrast tekstu i tła jest niski.",
              "Sprawdź czytelność małych napisów i zmień kolor, jeśli to konieczne.")
    font = SANS_BOLD if str(layers.get("font", "serif")).lower() in {"sans", "arial"} else SERIF_BOLD
    work = BytesIO()
    canvas = Canvas(work, pagesize=size, initialFontName=SANS, pageCompression=1,
                    lang="pl-PL" if polish(project) else "en-US", enforceColorSpace=None if screen else print_cmyk)
    title = str(layers.get("title") or project.get("title") or "")
    author = project.get("author", "")
    canvas.setTitle(title)
    if author:
        canvas.setAuthor(author)

    fold_left, fold_right = geo["folds"]
    back_area, front_area = ((0, 0, fold_left, height), (fold_right, 0, width, height))
    if template["direction"] == "rtl":
        back_area, front_area = front_area, back_area
    canvas.setFillColor(background)
    _rect(canvas, (0, 0, width, height), height, fill=True)
    canvas.setFillColor(_weighted(background, colors.black, .16))
    _rect(canvas, back_area, height, fill=True)
    canvas.setFillColor(_weighted(background, colors.black, .24))
    _rect(canvas, (fold_left, 0, fold_right, height), height, fill=True)
    dpi = _picture(canvas, project, front_area, background, height, asset_dir, issues, screen=screen)
    if dpi is None:
        artwork_style = layers.get("style", project["profile"])
        if artwork_style == "casefile":
            _casefile_artwork(canvas, front_area, height, background, _choose_color(layers.get("accent"), "#b7fc64"))
        else:
            _artwork(canvas, artwork_style if artwork_style in THEMES else project["profile"], front_area, height, background, accent)

    first, top, last, bottom = geo["front"]
    back_left, back_top, back_right, back_bottom = geo["back"]
    if template["direction"] == "rtl":
        first, top, last, bottom = geo["back"]
        back_left, back_top, back_right, back_bottom = geo["front"]
    title_x, title_y = first + 26, top + max(71, (bottom - top) * .17)
    title_width = last - first - 52
    title_size = _number(layers.get("title_size"), 40, 10, 112)
    body_size = _number(layers.get("body_size"), 13, 7, 42)
    author_size = _number(layers.get("author_size"), 13, 7, 60)
    edition = {"mystery": tr(project, "AKTA DO ROZWIĄZANIA", "CASE FILES TO SOLVE"),
               "coding": tr(project, "ZADANIA Z KODOWANIA", "CODING ACTIVITIES"),
               "adhd": tr(project, "ĆWICZENIA NA CO DZIEŃ", "EVERYDAY ACTIVITIES")}[project["profile"]]
    if layers.get("style") == "casefile":
        _casefile_front(canvas, project, (first, top, last, bottom), height, foreground, background, issues)
    else:
        _text(canvas, edition, SANS_BOLD, 9, accent, title_x, top + 39, title_width, 28, height, issues, "Przód · Seria")
        used = _text(canvas, title, font, title_size, foreground, title_x, title_y, title_width,
                     (bottom - top) * .34, height, issues, "Przód · Tytuł")
        if not title:
            issue(issues, "error", "Przód · Tytuł", "Brak tytułu książki.")
        subtitle_y = title_y + min(used, (bottom - top) * .34) + 17
        _text(canvas, layers.get("subtitle", ""), SANS, body_size, foreground, title_x, subtitle_y, title_width,
              bottom - subtitle_y - max(112, author_size * 2.8), height, issues, "Przód · Podtytuł")
        author_bottom = bottom - 30
        author_top = author_bottom - max(30, author_size * 2.4)
        if author:
            canvas.setFillColor(background)
            _rect(canvas, (title_x - 8, author_top - 5, last - 16, author_bottom + 3), height, fill=True)
            _text(canvas, author, SANS_BOLD, author_size, foreground, title_x, author_top, title_width,
                  author_bottom - author_top, height, issues, "Przód · Autor")

    back_width = back_right - back_left - 52
    back_x = back_left + 26
    back_title_y = back_top + 45
    back_heading_height = _text(canvas, title, font, min(25, title_size * .58), foreground, back_x, back_title_y,
                                back_width, 90, height, issues, "Tył · Tytuł")
    back_text_y = back_title_y + min(back_heading_height, 90) + 24
    barcode = geo["barcode"]
    barcode_top = barcode[1]
    back_text_height = min(back_bottom - 26, barcode_top - 16) - back_text_y
    _text(canvas, layers.get("back", ""), SANS, body_size, foreground, back_x, back_text_y, back_width,
          back_text_height, height, issues, "Tył · Opis")

    spine = str(layers.get("spine", "")).replace("\n", " ").strip()
    if "show_spine" in layers:
        spine = (spine or title) if layers["show_spine"] else ""
    if spine:
        left, top, right, bottom = geo["spine"]
        if int(template["pages"]) < 80:
            issue(issues, "error", "Grzbiet", "KDP pozwala na napis na grzbiecie przy co najmniej 80 stronach.",
                  "Usuń napis na grzbiecie.")
        else:
            _, glyph_top, _, glyph_bottom = _spine_metrics().getbbox(spine, anchor="ls")
            cross_axis = (glyph_bottom - glyph_top) / 1000
            font_width = stringWidth(spine, SANS_BOLD, 1)
            size_on_spine = min(13, (right - left - .02) / max(cross_axis, .01),
                                (bottom - top - 12) / max(font_width, .01))
            if size_on_spine < 7:
                issue(issues, "error", "Grzbiet", "Napis wychodzi poza obszar bezpieczny.", "Skróć lub usuń napis.")
            else:
                canvas.saveState()
                canvas.translate((left + right) / 2, height - (top + bottom) / 2)
                canvas.rotate(-90)
                canvas.setFillColor(foreground)
                canvas.setFont(SANS_BOLD, size_on_spine)
                baseline = (glyph_top + glyph_bottom) * size_on_spine / 2000
                canvas.drawCentredString(0, baseline, spine)
                canvas.restoreState()

    trim = geo["trim"]
    if (barcode[2] - barcode[0] < 2 * POINTS - .1 or barcode[3] - barcode[1] < 1.2 * POINTS - .1 or
            not (max(trim[0], back_area[0]) <= barcode[0] < barcode[2] <= min(trim[2], back_area[2])) or
            not (trim[1] <= barcode[1] < barcode[3] <= trim[3])):
        issue(issues, "error", "Pole kodu kreskowego", "Pole kodu wypada poza tyłem okładki lub ma nieprawidłowy rozmiar.",
              "Zaimportuj właściwy szablon KDP.")
    canvas.setFillColor(colors.white)
    _rect(canvas, barcode, height, fill=True)
    if guides:
        _print_guides(canvas, geo, height, project)
    canvas.showPage()
    canvas.save()
    data = work.getvalue()
    if guides == "reference" and path:
        data = _reference_layer(data, path, size)

    report_pdf = pdf_reader(data)
    page_width, page_height = size_in_inches(report_pdf.pages[0])
    size_ok = len(report_pdf.pages) == 1 and isclose(page_width, template["overall_width"], abs_tol=.0001) and isclose(page_height, template["overall_height"], abs_tol=.0001)
    if not size_ok:
        issue(issues, "error", "Okładka PDF", "Rozmiar strony PDF różni się od podpisanych wymiarów KDP.")
    embedded = fonts_embedded(report_pdf)
    if not embedded:
        issue(issues, "error", "Okładka PDF", "Nie wszystkie użyte czcionki zostały osadzone w PDF.")
    keys = report_pdf.pages[0]["/Resources"].get("/XObject", {})
    guide_content = "/StudioTemplate" in keys or tr(project, "Pole kodu KDP", "KDP barcode area") in report_pdf.pages[0].extract_text()
    if not guides and guide_content:
        issue(issues, "error", "Okładka PDF", "Prowadnice nadal znajdują się w pliku.")
    return data, dict(pages=1, width=page_width, height=page_height, requested_pages=int(project["settings"]["pages"]),
                      template_match=not changes, mismatches=changes, guides=guide_content, issues=issues, size_ok=size_ok,
                      fonts_embedded=embedded,
                      barcode=barcode, artwork_dpi=dpi, sections=[dict(page=1, section="cover", title=title)],
                      front_trim=(max(front_area[0], trim[0]), trim[1], min(front_area[2], trim[2]), trim[3]))
