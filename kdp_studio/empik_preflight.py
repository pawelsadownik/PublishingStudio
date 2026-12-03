"""Preflight of the finished Empik artifacts, independently of layout metadata."""

from copy import copy
from dataclasses import dataclass, field
from io import BytesIO
import math
import re

from PIL import Image, ImageChops, ImageStat
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError
from pypdf.generic import ContentStream, NullObject, RectangleObject

from . import layout

try:
    import pymupdf
except ImportError:
    pymupdf = None


PT_PER_MM = 72 / 25.4
BLEED_MM = 5
BOX_TOLERANCE_MM = 0.02
PPI_MIN = 299.5
ISBN_LINE = re.compile(r"\bISBN(?:-13)?\s*[:\-–]?\s*(97[89](?:[\-‐‑–\s]*[0-9]){10})(?![0-9])", re.I)
INTERIOR, COVER, FRONT, METADATA = "srodek.pdf", "okladka.pdf", "okladka.jpg", "dane-publikacji.txt"

_FILL = {b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*"}
_STROKE = {b"S", b"s", b"B", b"B*", b"b", b"b*"}
_TEXT = {b"Tj", b"TJ", b"'", b'"'}
_COLOR_OPERATORS = {b"k": "cmyk", b"K": "cmyk", b"g": "gray", b"G": "gray", b"rg": "rgb", b"RG": "rgb"}
_DEVICE_SPACES = {
    "/DeviceCMYK": "cmyk", "/CMYK": "cmyk", "/DeviceGray": "gray", "/G": "gray",
    "/DeviceRGB": "rgb", "/RGB": "rgb", "/CalRGB": "rgb", "/CalGray": "managed", "/Lab": "rgb",
}


def _row(severity, where, code, detail, suggestion="", *, page=None, field=None):
    row = {"severity": severity, "where": where, "code": code, "detail": detail, "suggestion": suggestion}
    if page is not None:
        row["page"] = page
    if field is not None:
        row["field"] = field
    return row


def _isbn_digits(text):
    return "".join(c for c in str(text) if c in "0123456789")


def _valid_isbn(isbn):
    return bool(re.fullmatch(r"97[89][0-9]{10}", isbn)) and (
        sum(int(digit) * (1 if index % 2 == 0 else 3) for index, digit in enumerate(isbn)) % 10 == 0
    )


def _match_isbn(findings, where, text, isbn, page=None):
    if where == METADATA:
        text = "\n".join(line for line in text.splitlines() if re.match(r"^\s*ISBN(?:-13)?\s*:", line, re.I))
    printed = {_isbn_digits(value) for value in ISBN_LINE.findall(text)}
    if printed == {isbn} and _valid_isbn(isbn):
        findings.append(_row("pass", where, "printed_isbn", f"Potwierdzono ISBN {isbn}.", page=page, field="isbn"))
    else:
        actual = ", ".join(sorted(printed)) if printed else "brak numeru"
        findings.append(_row("error", where, "printed_isbn", f"ISBN musi odpowiadać formularzowi. Odczyt: {actual}.",
                             "Sprawdź pole ISBN i ponownie przygotuj pliki.", page=page, field="isbn"))


def _object(value):
    return value.get_object() if hasattr(value, "get_object") else value


def _present(value):
    return value is not None and not isinstance(_object(value), NullObject) and str(value) != "/None"


def _space(value, resources, seen=()):
    value = _object(value)
    if isinstance(value, (list, tuple)):
        if not value:
            return "unknown"
        name = str(value[0])
        if name == "/ICCBased" and len(value) > 1:
            return {1: "managed", 3: "rgb", 4: "cmyk_managed"}.get(int(_object(value[1]).get("/N", 0)), "unknown")
        if name == "/Indexed" and len(value) > 1:
            return "rgb" if _space(value[1], resources, seen) == "rgb" else "managed"
        return _DEVICE_SPACES.get(name, "managed")
    name = str(value)
    if name in _DEVICE_SPACES:
        return _DEVICE_SPACES[name]
    spaces = _object(resources.get("/ColorSpace", {}))
    if name not in seen and name in spaces:
        return _space(spaces[name], resources, (*seen, name))
    return "managed" if name in {"/Pattern", "/Separation", "/DeviceN"} else "unknown"


def _embedded_font(font):
    font = _object(font or {})
    if font.get("/Subtype") == "/Type3":
        return bool(font.get("/CharProcs"))
    descendants = _object(font.get("/DescendantFonts", ()))
    if descendants:
        return all(_embedded_font(child) for child in descendants)
    descriptor = _object(font.get("/FontDescriptor", {}))
    return any(_present(descriptor.get(name)) for name in ("/FontFile", "/FontFile2", "/FontFile3"))


@dataclass
class Paint:
    fill: tuple = ("gray", (0.0,))
    stroke: tuple = ("gray", (0.0,))
    matrix: tuple = (1, 0, 0, 1, 0, 0)
    font_name: str | None = None
    text_mode: int = 0


@dataclass
class PageScan:
    issues: dict = field(default_factory=dict)
    rectangles: list = field(default_factory=list)
    images: list = field(default_factory=list)
    ink_max: float = 0
    text_uses_k100: bool = True

    def note(self, code, detail=""):
        self.issues.setdefault(code, detail)


def _vector(scan, color, cover):
    space, amounts = color
    if space == "cmyk" and len(amounts) == 4:
        ink = sum(amounts) * 100
        scan.ink_max = max(scan.ink_max, ink)
        if cover and ink > 240.0001:
            scan.note("ink_limit", f"Obiekt wektorowy ma sumę farb {ink:.2f}%.")
        if not cover and any(abs(amount) > 0.00001 for amount in amounts[:3]):
            scan.note("color_space", "Obiekt wektorowy środka zawiera składowe C, M lub Y.")
    elif space in {"rgb", "gray"}:
        scan.note("color_space", "Obiekt wektorowy używa przestrzeni innej niż CMYK.")
    else:
        scan.note("color_manual", "W strumieniu PDF występuje kolor profilowany lub złożony.")


def _compose(outer, inner):
    a, b, c, d, x, y = outer
    e, f, g, h, u, v = (float(value) for value in inner)
    return (a * e + c * f, b * e + d * f, a * g + c * h, b * g + d * h,
            a * u + c * v + x, b * u + d * v + y)


@dataclass(frozen=True)
class Area:
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def empty(self):
        return self.x1 <= self.x0 or self.y1 <= self.y0

    def contains(self, area):
        return self.x0 <= area.x0 and self.y0 <= area.y0 and self.x1 >= area.x1 and self.y1 >= area.y1

    def intersects(self, area):
        return (max(self.x0, area.x0) < min(self.x1, area.x1)
                and max(self.y0, area.y0) < min(self.y1, area.y1))

    def inset(self, amount):
        return Area(self.x0 + amount, self.y0 + amount, self.x1 - amount, self.y1 - amount)


def _rect_pdf_to_page(rect, matrix, page_matrix):
    x, y, width, height = (float(value) for value in rect)
    a, b, c, d, u, v = _compose(page_matrix, matrix)
    points = [(a * s + c * t + u, b * s + d * t + v) for s in (x, x + width) for t in (y, y + height)]
    xs, ys = zip(*points)
    return Area(min(xs), min(ys), max(xs), max(ys))


def _graphic_state(scan, state):
    state = _object(state or {})
    if (any(float(state.get(operator, 1)) < 0.99999 for operator in ("/ca", "/CA"))
            or str(state.get("/BM", "/Normal")) not in {"/Normal", "/Compatible"}
            or _present(state.get("/SMask"))):
        scan.note("transparency", "Wykryto przezroczystość, tryb mieszania lub maskę alfa.")
    if any(str(state.get(name, "False")).lower() == "true" for name in ("/OP", "/op")):
        scan.note("color_manual", "Nadruk wymaga sprawdzenia sumy farb w podglądzie separacji.")


def _raster_entry(scan, obj, resource, paint, page_matrix, xref):
    if any(_present(obj.get(key)) for key in ("/SMask", "/Mask")) or int(obj.get("/SMaskInData", 0)) != 0:
        scan.note("transparency", "Wykryto obraz z maską lub przezroczystością.")
    if str(obj.get("/ImageMask", obj.get("/IM", "False"))).lower() == "true":
        scan.note("transparency", "Wykryto rastrową maskę malowania.")
    a, b, c, d, _, _ = _compose(page_matrix, paint.matrix)
    page_width = math.hypot(a, b)
    page_height = math.hypot(c, d)
    resolution = min(72 * int(obj.get("/Width", obj.get("/W", 0))) / (page_width or math.inf),
                     72 * int(obj.get("/Height", obj.get("/H", 0))) / (page_height or math.inf))
    space = _space(obj.get("/ColorSpace", obj.get("/CS")), resource)
    bounds = _rect_pdf_to_page((0, 0, 1, 1), paint.matrix, page_matrix)
    scan.images.append((xref, space, bounds, resolution))


def _walk_content(content, reader, resources, page_matrix, scan, cover, paint=None, seen=()):
    """Track actual painting operators and image placements, including Form XObjects."""
    paint = copy(paint) if paint else Paint()
    stack, rectangles = [], []
    color_spaces = _object(resources.get("/ColorSpace", {}))
    if any(key in color_spaces for key in ("/DefaultCMYK", "/DefaultGray", "/DefaultRGB")):
        scan.note("color_manual", "PDF zmienia domyślną przestrzeń barwną urządzenia.")
    for operands, opcode in ContentStream(content, reader).operations:
        if opcode == b"q":
            stack.append(copy(paint))
        elif opcode == b"Q" and stack:
            paint = stack.pop()
        elif opcode == b"cm":
            paint.matrix = _compose(paint.matrix, operands)
        elif opcode in _COLOR_OPERATORS:
            color = (_COLOR_OPERATORS[opcode], tuple(float(value) for value in operands))
            setattr(paint, "fill" if opcode.islower() else "stroke", color)
        elif opcode in {b"cs", b"CS", b"sc", b"SC", b"scn", b"SCN"}:
            side = "fill" if opcode.islower() else "stroke"
            space, amounts = getattr(paint, side)
            if opcode in {b"cs", b"CS"}:
                space = _space(operands[0], resources)
                amounts = {"gray": (0.0,), "cmyk": (0.0, 0.0, 0.0, 1.0)}.get(space, ())
            else:
                amounts = tuple(float(value) for value in operands if isinstance(value, (int, float)))
            setattr(paint, side, (space, amounts))
        elif opcode == b"re" and cover:
            rectangles.append(_rect_pdf_to_page(operands, paint.matrix, page_matrix))
        elif opcode in _FILL or opcode in _STROKE or opcode == b"n":
            if opcode in _FILL:
                _vector(scan, paint.fill, cover)
                scan.rectangles.extend((rect, paint.fill) for rect in rectangles)
            if opcode in _STROKE:
                _vector(scan, paint.stroke, cover)
            rectangles.clear()
        elif opcode == b"Tf":
            paint.font_name = str(operands[0])
        elif opcode == b"Tr":
            paint.text_mode = int(operands[0])
        elif opcode in _TEXT:
            font = _object(resources.get("/Font", {})).get(paint.font_name)
            if not _embedded_font(font):
                scan.note("font", str(_object(font or {}).get("/BaseFont", paint.font_name)))
            if _object(font or {}).get("/Subtype") == "/Type3":
                scan.note("color_manual", "Czcionka Type 3 może zawierać własne instrukcje malowania.")
            if paint.text_mode % 4 in {0, 2}:
                _vector(scan, paint.fill, cover)
                scan.text_uses_k100 &= paint.fill == ("cmyk", (0, 0, 0, 1))
            if paint.text_mode % 4 in {1, 2}:
                _vector(scan, paint.stroke, cover)
                scan.text_uses_k100 &= paint.stroke == ("cmyk", (0, 0, 0, 1))
        elif opcode == b"gs":
            _graphic_state(scan, _object(resources.get("/ExtGState", {})).get(operands[0]))
        elif opcode == b"BDC" and str(operands[0]) == "/OC":
            scan.note("layers", "W strumieniu PDF występuje grupa treści opcjonalnej.")
        elif opcode == b"sh":
            scan.note("color_manual", "Limit farb dla cieniowania PDF wymaga sprawdzenia separacji.")
        elif opcode == b"INLINE IMAGE":
            _raster_entry(scan, operands.get("settings", {}), resources, paint, page_matrix, 0)
        elif opcode == b"Do":
            reference = _object(resources.get("/XObject", {})).get(operands[0])
            obj = _object(reference or {})
            xref = getattr(reference, "idnum", 0)
            if _present(obj.get("/OC")):
                scan.note("layers", "Obiekt PDF jest przypisany do warstwy.")
            if obj.get("/Subtype") == "/Image":
                _raster_entry(scan, obj, resources, paint, page_matrix, xref)
            elif obj.get("/Subtype") == "/Form" and xref not in seen:
                if _object(obj.get("/Group", {})).get("/S") == "/Transparency":
                    scan.note("transparency", "W obiekcie PDF występuje grupa przezroczystości.")
                nested = copy(paint)
                nested.matrix = _compose(paint.matrix, obj.get("/Matrix", (1, 0, 0, 1, 0, 0)))
                _walk_content(obj, reader, _object(obj.get("/Resources", resources)), page_matrix, scan, cover,
                              nested, (*seen, xref))


@dataclass(frozen=True)
class RasterInk:
    limit: float
    only_k: bool
    black_and_white: bool


def _pixels(page, xref, cache, *, measure_ink=True):
    if xref not in cache:
        try:
            image = next((item.image for item in page.images
                          if item.indirect_reference and item.indirect_reference.idnum == xref), None)
            if image is not None and image.mode == "CMYK":
                cyan, magenta, yellow, black = image.getextrema()
                only_k = not any(channel[1] for channel in (cyan, magenta, yellow))
                max_ink, black_and_white = 0, False
                if measure_ink and only_k:
                    max_ink = black[1]
                    black_and_white = black == (0, 255) and len(image.getchannel("K").getcolors(3) or []) == 2
                elif measure_ink:
                    samples = image.tobytes()
                    channels = zip(samples[0::4], samples[1::4], samples[2::4], samples[3::4])
                    max_ink = max(sum(pixel) for pixel in channels)
                cache[xref] = RasterInk(max_ink * 100 / 255, only_k, black_and_white)
            else:
                cache[xref] = None
        except (OSError, RuntimeError, ValueError, PdfReadError, Image.DecompressionBombError):
            cache[xref] = None
    return cache[xref]


def _check_rasters(scan, page, cover, cache):
    for xref, space, _, ppi in scan.images:
        if ppi < PPI_MIN:
            scan.note("ppi", f"Grafika ma {ppi:.0f} ppi w rozmiarze wydruku.")
        if space in {"rgb", "gray"}:
            scan.note("color_space", f"Osadzona grafika używa przestrzeni {'RGB' if space == 'rgb' else 'szarości'}.")
        elif space == "cmyk" and xref:
            pixels = _pixels(page, xref, cache, measure_ink=cover)
            if pixels is None:
                scan.note("color_manual", "Nie udało się odczytać wartości składowych osadzonej grafiki.")
            elif cover:
                scan.ink_max = max(scan.ink_max, pixels.limit)
                if pixels.limit > 240.0001:
                    scan.note("ink_limit", f"Osadzona grafika ma piksele o sumie farb {pixels.limit:.2f}%.")
            elif not pixels.only_k:
                scan.note("color_space", "Osadzona grafika środka zawiera składowe C, M lub Y.")
        else:
            scan.note("color_manual", "Osadzona grafika wymaga sprawdzenia profilu lub separacji kolorów.")


def _geometry(page, expected_mm):
    unit = float(page.get("/UserUnit", 1))
    width, height = expected_mm
    full = (0, 0, width, height)
    trimmed = (BLEED_MM, BLEED_MM, width - BLEED_MM, height - BLEED_MM)
    boxes = (("MediaBox", page.mediabox, full), ("TrimBox", page.get("/TrimBox"), trimmed),
             ("BleedBox", page.get("/BleedBox"), full))
    problems = []
    for name, actual, expected in boxes:
        if actual is None:
            problems.append(f"brak {name}")
            continue
        measured = tuple(float(value) * unit / PT_PER_MM for value in _object(actual))
        if len(measured) != 4 or any(abs(value - target) > BOX_TOLERANCE_MM for value, target in zip(measured, expected)):
            problems.append(f"{name} " + " / ".join(f"{value:.4f}" for value in measured) + " mm")
    if page.get("/CropBox") is not None:
        crop = tuple(float(value) * unit / PT_PER_MM for value in page.cropbox)
        if any(abs(value - target) > BOX_TOLERANCE_MM for value, target in zip(crop, full)):
            problems.append("CropBox przycina pole spadu")
    if page.rotation % 360:
        problems.append(f"obrót strony {page.rotation}°")
    return ", ".join(problems)


_ISSUE_MESSAGES = {
    "font": ("error", "Osadź użyte czcionki i ponownie wygeneruj PDF."),
    "layers": ("error", "Wygeneruj PDF spłaszczony, z wyłączonymi warstwami prowadnic."),
    "transparency": ("error", "Spłaszcz grafikę i ustaw krycie na 100%."),
    "color_space": ("error", "Dostosuj kolor obiektu do profilu wydania i wygeneruj PDF ponownie."),
    "ink_limit": ("error", "Zmniejsz sumę składowych C, M, Y, K do 240%."),
    "color_manual": ("manual", "Sprawdź separacje i sumę farb w narzędziu prepress dla docelowego profilu druku."),
    "ppi": ("warning", "Wczytaj grafikę o większej rozdzielczości lub zmniejsz jej rozmiar w składzie."),
}


def _reported_scans(findings, scans, where, cover):
    for code, (severity, suggestion) in _ISSUE_MESSAGES.items():
        affected = [(number, scan.issues[code]) for number, scan in scans if code in scan.issues]
        if affected:
            page, detail = affected[0]
            if code == "font":
                detail = f"Czcionka używana na stronie bez osadzonego programu: {detail}."
            if len(affected) > 1:
                detail += f" Kontrola dotyczy {len(affected)} stron."
            if code == "ppi" and cover:
                severity = "error"
            result = _row(severity, where, code, detail, suggestion, page=page)
            if len(affected) > 1:
                result["pages"] = [number for number, _ in affected]
            findings.append(result)
    issues = {code for _, scan in scans for code in scan.issues}
    if "font" not in issues:
        findings.append(_row("pass", where, "font", "Wszystkie użyte czcionki są osadzone."))
    if not issues & {"layers", "transparency"}:
        findings.append(_row("pass", where, "flattened", "Nie wykryto warstw ani przezroczystości."))
    if not issues & {"color_space", "color_manual"}:
        wording = "Obiekty używają rzeczywistej przestrzeni CMYK." if cover else (
            "Obiekty środka używają czarnego kanału K przy C, M i Y równych zero."
        )
        findings.append(_row("pass", where, "color_space", wording))
    if "ppi" not in issues:
        if any(scan.images for _, scan in scans):
            wording = "Wszystkie osadzone grafiki mają co najmniej 300 ppi w rozmiarze wydruku."
        else:
            wording = "Nie wykryto osadzonych grafik rastrowych."
        findings.append(_row("pass", where, "ppi", wording))
    if cover and not issues & {"ink_limit", "color_space", "color_manual"}:
        limit = max(scan.ink_max for _, scan in scans)
        findings.append(_row("pass", where, "ink_limit",
                             f"Maksymalna suma farb w zapisanych wektorach i pikselach to {limit:.2f}% (limit 240%)."))


_EAN_L = ("0001101", "0011001", "0010011", "0111101", "0100011",
          "0110001", "0101111", "0111011", "0110111", "0001011")
_EAN_R = tuple(row.translate(str.maketrans("01", "10")) for row in _EAN_L)
_EAN_G = tuple(row[::-1] for row in _EAN_R)
_EAN_PARITY = ("LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG",
               "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL")


def _decode_ean(bits):
    if len(bits) != 95 or (bits[:3], bits[45:50], bits[-3:]) != ("101", "01010", "101"):
        return ""
    parity, left, right = "", "", ""
    for start in range(3, 45, 7):
        sequence = bits[start:start + 7]
        if sequence in _EAN_L:
            parity += "L"
            left += str(_EAN_L.index(sequence))
        elif sequence in _EAN_G:
            parity += "G"
            left += str(_EAN_G.index(sequence))
        else:
            return ""
    for start in range(50, 92, 7):
        sequence = bits[start:start + 7]
        if sequence not in _EAN_R:
            return ""
        right += str(_EAN_R.index(sequence))
    return str(_EAN_PARITY.index(parity)) + left + right if parity in _EAN_PARITY else ""


def _render_rect(page, rectangle, width):
    """Render a measured physical rectangle from the bytes that were reopened by PdfReader."""
    unit = float(page.get("/UserUnit", 1))
    left = float(page.mediabox.left)
    top = float(page.mediabox.top)
    box = (left + rectangle.x0 / unit, top - rectangle.y1 / unit,
           left + rectangle.x1 / unit, top - rectangle.y0 / unit)
    writer = PdfWriter()
    cropped = writer.add_page(page)
    for key in ("mediabox", "cropbox", "trimbox", "bleedbox"):
        setattr(cropped, key, RectangleObject(box))
    buffer = BytesIO()
    writer.write(buffer)
    png = layout.render_page(buffer.getvalue(), width=width)
    with Image.open(BytesIO(png)) as image:
        return image.convert("RGB")


def _render_scan(page, reserve):
    y = reserve.y0 + 5 * PT_PER_MM
    line = Area(reserve.x0, y - 0.5, reserve.x1, y + 0.5)
    scan = _render_rect(page, line, 1500).convert("L")
    if scan.width < 95 or scan.height == 0:
        return "", 0, 0
    middle = scan.height // 2
    row = scan.crop((0, middle, scan.width, middle + 1)).tobytes()
    black = [index for index, shade in enumerate(row) if shade < 140]
    if not black:
        return "", 0, 0
    start, end = black[0], black[-1] + 1
    width = (end - start) / 95
    bits = "".join("1" if row[int(start + (index + 0.5) * width)] < 140 else "0" for index in range(95))
    return _decode_ean(bits), start / width, (scan.width - end) / width


def _vector_ean(bars):
    start = min(rect.x0 for rect in bars)
    span = (max(rect.x1 for rect in bars) - start) / 95
    centers = (start + (index + 0.5) * span for index in range(95))
    return _decode_ean("".join(
        "1" if any(rect.x0 < center < rect.x1 for rect in bars) else "0" for center in centers
    ))


def _barcode(findings, page, scan, trim_mm, isbn, barcode_mm, cache):
    if not barcode_mm or len(barcode_mm) != 4:
        findings.append(_row("manual", COVER, "ean", "Brak pola do potwierdzenia położenia kodu EAN-13.",
                             "Odszukaj kod na tyle i sprawdź jego odczyt, czerń i białe tło.", page=1, field="isbn"))
        return
    reserve = Area(*(value * PT_PER_MM for value in barcode_mm))
    back = Area(*(value * PT_PER_MM for value in (
        BLEED_MM, BLEED_MM, BLEED_MM + trim_mm[0], BLEED_MM + trim_mm[1]
    )))
    if reserve.empty or not back.contains(reserve):
        findings.append(_row("error", COVER, "ean", "Pole EAN-13 nie mieści się na tyle okładki.",
                             "Przenieś kod na tył okładki.", page=1, field="isbn"))
        return
    decoded, quiet_left, quiet_right = _render_scan(page, reserve)
    y = reserve.y0 + 5 * PT_PER_MM
    white = ("cmyk", (0.0, 0.0, 0.0, 0.0))
    black = ("cmyk", (0.0, 0.0, 0.0, 1.0))
    relaxed, tight = reserve.inset(-0.05), reserve.inset(0.05)
    background = [n for n, (rect, color) in enumerate(scan.rectangles) if rect.contains(tight) and color == white]
    on_field = [(rect, color) for rect, color in scan.rectangles[(background[-1] + 1 if background else 0):]
                if rect.y0 <= y <= rect.y1 and rect.intersects(reserve)]
    bars = [rect for rect, color in on_field if color == black and relaxed.contains(rect)]
    vector_ok = (bool(background) and len(bars) >= 20 and _vector_ean(bars) == isbn
                 and all(color in {white, black} for _, color in on_field))
    raster_ok = False
    if not vector_ok:
        for xref, space, rect, ppi in scan.images:
            if not (space == "cmyk" and rect.y0 <= y <= rect.y1 and relaxed.contains(rect) and ppi >= PPI_MIN):
                continue
            pixels = _pixels(page, xref, cache)
            raster_ok = bool(pixels and pixels.only_k and pixels.black_and_white)
            if raster_ok:
                break
    if decoded != isbn or not _valid_isbn(decoded):
        detail = f"Kod EAN-13 ({decoded or 'brak odczytu'}) nie odpowiada numerowi z formularza."
    elif not (vector_ok or raster_ok):
        detail = "Nie potwierdzono czystej czerni 100% K i białego tła kodu lub 300 ppi jego rastra."
    elif quiet_left < 10.5 or quiet_right < 6.5:
        detail = "Biała strefa ciszy kodu EAN-13 jest zbyt wąska."
    else:
        kind = "wektorowy" if vector_ok else "rastrowy (≥300 ppi)"
        findings.append(_row("pass", COVER, "ean", f"Odczytano {kind} EAN-13 {isbn} w czerni 100% K na bieli.",
                             page=1, field="isbn"))
        return
    findings.append(_row("error", COVER, "ean", detail, "Sprawdź ISBN i odtwórz kod w edytorze okładki.",
                         page=1, field="isbn"))


def _safe_text(findings, payload, trim_mm, spine_mm):
    if pymupdf is None:
        findings.append(_row("manual", COVER, "safe_area", "Sprawdź położenie tekstu i ważnych elementów okładki.",
                             "Włącz prowadnice. Zachowaj 5 mm od cięcia i sprawdź grzbiet, spad oraz kod.", page=1))
        return
    mm = PT_PER_MM
    width, height = trim_mm
    breaks = (BLEED_MM, BLEED_MM + width, BLEED_MM + width + spine_mm, BLEED_MM + width * 2 + spine_mm)
    outside = False
    with pymupdf.open(stream=payload, filetype="pdf") as document:
        blocks = document[0].get_text("blocks")
    for x0, y0, x1, y1, text, _, block_type in blocks:
        if block_type != 0 or not text.strip():
            continue
        center = (x0 + x1) / (2 * mm)
        panel = next((index for index in range(3) if breaks[index] <= center <= breaks[index + 1]), None)
        if (panel is None or y0 / mm < 9.95 or y1 / mm > height + 0.05 or
                (panel != 1 and (x0 / mm < breaks[panel] + 4.95 or x1 / mm > breaks[panel + 1] - 4.95))):
            outside = True
            break
    if outside:
        findings.append(_row("warning", COVER, "safe_area", "Co najmniej jeden tekst leży mniej niż 5 mm od cięcia.",
                             "Sprawdź położenie tekstów i przesuń istotne elementy do strefy bezpieczeństwa.", page=1))
    else:
        findings.append(_row("pass", COVER, "safe_area", "Tekst przodu i tyłu mieści się w bezpiecznym polu 5 mm.", page=1))
    findings.append(_row("manual", COVER, "safe_area_visual", "Znaczenie elementów ilustracji wymaga oceny na podglądzie.",
                         "Sprawdź ważne elementy grafiki, grzbiet, spad i położenie kodu przed wysłaniem.", page=1))


def _verify_pdf(findings, payload, where, size_mm, count, isbn, *, editorial_page=2, trim_mm=None,
                spine_mm=None, barcode_mm=None, pure_black_text=False):
    cover = where == COVER
    if not cover:
        byte_count = len(payload)
        findings.append(_row("pass" if byte_count <= 80_000_000 else "error", where, "file_size",
                             f"Rozmiar wnętrza {byte_count / 1_000_000:.2f} MB (maks. 80 MB).",
                             "" if byte_count <= 80_000_000 else "Skompresuj ilustracje lub zmniejsz ich rozmiar."))
    try:
        reader = PdfReader(BytesIO(payload))
        actual = len(reader.pages)
        passes = actual == count and (cover or 30 <= actual <= 650)
        expectation = "jedna strona" if cover else f"{count} stron ze składu, zakres Empik 30–650"
        findings.append(_row("pass" if passes else "error", where, "page_count",
                             f"PDF zawiera {actual} stron. Oczekiwano: {expectation}.",
                             "" if passes else "Sprawdź skład i ponownie wygeneruj PDF."))
        scans, wrong_boxes, cache = [], [], {}
        for index, page in enumerate(reader.pages):
            number = index + 1
            problem = _geometry(page, size_mm)
            if problem:
                wrong_boxes.append((number, problem))
            scan = PageScan()
            if reader.root_object.get("/OCProperties"):
                scan.note("layers", "Katalog PDF zawiera właściwości warstw.")
            if page.get("/Annots") or _object(page.get("/Group", {})).get("/S") == "/Transparency":
                scan.note("transparency", "Na stronie występują adnotacje lub grupa przezroczystości.")
            content = page.get_contents()
            if content is not None:
                unit = float(page.get("/UserUnit", 1))
                page_matrix = (unit, 0, 0, -unit, -float(page.mediabox.left) * unit, float(page.mediabox.top) * unit)
                _walk_content(content, reader, _object(page.get("/Resources", {})), page_matrix, scan, cover)
            _check_rasters(scan, page, cover, cache)
            scans.append((number, scan))
        if wrong_boxes:
            first, problem = wrong_boxes[0]
            findings.append(_row("error", where, "dimensions", f"Nieprawidłowa geometria strony: {problem}.",
                                 "Sprawdź wymiary projektu, linię cięcia i spad 5 mm.", page=first))
        elif actual:
            width, height = size_mm
            findings.append(_row("pass", where, "dimensions",
                                 f"MediaBox i BleedBox {width:.4f} × {height:g} mm oraz TrimBox ze spadem 5 mm."))
        if scans:
            _reported_scans(findings, scans, where, cover)
            if pure_black_text:
                wrong = next((number for number, scan in scans if not scan.text_uses_k100), None)
                findings.append(_row("error" if wrong else "pass", where, "black_text",
                                     "Wykryto tekst poza składem C0 M0 Y0 K100." if wrong
                                     else "Wszystkie malowane znaki tekstu mają C0 M0 Y0 K100.", page=wrong))
        target_page = 1 if cover else editorial_page
        printed = reader.pages[target_page - 1].extract_text() if 1 <= target_page <= actual else ""
        _match_isbn(findings, where, printed, isbn, target_page)
        if cover and scans and not wrong_boxes:
            _barcode(findings, reader.pages[0], scans[0][1], trim_mm, isbn, barcode_mm, cache)
            _safe_text(findings, payload, trim_mm, spine_mm)
    except (PdfReadError, OSError, RuntimeError, TypeError, ValueError, IndexError, KeyError) as error:
        findings.append(_row("error", where, "pdf_read",
                             f"Nie udało się odczytać wszystkich wymaganych danych PDF ({type(error).__name__}).",
                             "Wygeneruj plik ponownie i sprawdź, czy otwiera się w czytniku PDF."))


def _verify_jpg(findings, payload, cover_pdf, trim_mm, spine_mm):
    size = len(payload)
    findings.append(_row("pass" if size <= 8_000_000 else "error", FRONT, "file_size",
                         f"Rozmiar JPG {size / 1_000_000:.2f} MB (maks. 8 MB).",
                         "" if size <= 8_000_000 else "Zmniejsz jakość kompresji JPG."))
    try:
        with Image.open(BytesIO(payload)) as image:
            image.load()
            width, height = image.size
            target_width, target_height = trim_mm
            expected = width * target_height / target_width
            geometry_ok = image.format == "JPEG" and min(width, height) >= 1400 and abs(height - expected) <= 2
            findings.append(_row("pass" if geometry_ok else "error", FRONT, "jpg_dimensions",
                                 f"JPG ma {width} × {height} px. Wymagany format przodu {target_width:g} × "
                                 f"{target_height:g} mm i krótszy bok co najmniej 1400 px.",
                                 "" if geometry_ok else "Wygeneruj JPG z pola frontu po obcięciu."))
            if not geometry_ok:
                return
            reader = PdfReader(BytesIO(cover_pdf))
            if len(reader.pages) != 1:
                return
            x = BLEED_MM + target_width + spine_mm
            clip = Area(*(value * PT_PER_MM for value in (x, BLEED_MM, x + target_width, BLEED_MM + target_height)))
            if _geometry(reader.pages[0], (2 * target_width + 10 + spine_mm, target_height + 10)):
                return
            reference = _render_rect(reader.pages[0], clip, 200)
            actual = image.convert("RGB").resize(reference.size, Image.Resampling.LANCZOS)
            difference = max(ImageStat.Stat(ImageChops.difference(actual, reference)).mean)
            same = difference <= 9
            findings.append(_row("pass" if same else "error", FRONT, "jpg_crop",
                                 "Obraz odpowiada przyciętemu frontowi PDF." if same else
                                 "Obraz różni się od frontu PDF po obcięciu.",
                                 "" if same else "Wygeneruj JPG z aktualnej okładki PDF."))
    except (OSError, ValueError, PdfReadError, RuntimeError, Image.DecompressionBombError):
        findings.append(_row("error", FRONT, "jpg_read", "Nie udało się odczytać JPG lub porównać go z okładką.",
                             "Wygeneruj okładkę i front JPG ponownie."))


def verify_empik(interior, cover, front, *, trim_mm, spine_mm, pages, isbn, editorial_page=2,
                 barcode_mm=None, metadata=None, pure_black_text=False):
    """Return per-file preflight findings with optional one-based pages and form field links."""
    findings = []
    isbn = re.sub(r"[\s\-‐‑–]", "", str(isbn))
    if not _valid_isbn(isbn):
        findings.append(_row("error", METADATA, "isbn_checksum", "ISBN-13 lub jego cyfra kontrolna są niepoprawne.",
                             "Wpisz numer ISBN dla wydania papierowego.", field="isbn"))
    trim_mm = tuple(float(value) for value in trim_mm)
    spine_mm = float(spine_mm)
    if barcode_mm is not None:
        barcode_mm = tuple(float(value) for value in barcode_mm)
    width, height = trim_mm
    _verify_pdf(findings, interior, INTERIOR, (width + 10, height + 10), pages, isbn, editorial_page=editorial_page,
                pure_black_text=pure_black_text)
    _verify_pdf(findings, cover, COVER, (width * 2 + 10 + spine_mm, height + 10), 1, isbn,
                trim_mm=trim_mm, spine_mm=spine_mm, barcode_mm=barcode_mm)
    _verify_jpg(findings, front, cover, trim_mm, spine_mm)
    if metadata is not None:
        text = metadata.decode("utf-8-sig", errors="replace") if isinstance(metadata, bytes) else str(metadata)
        _match_isbn(findings, METADATA, text, isbn)
    findings.append(_row("manual", INTERIOR, "reading_order", "Kolejność treści i dobór wakatów wymagają przejrzenia.",
                         "Przejrzyj rozkładówki, zwłaszcza początek, podziały rozdziałów i koniec książki."))
    findings.append(_row("manual", COVER, "print_proof", "Profil drukarni i skan gotowego wydruku wymagają potwierdzenia.",
                         "Sprawdź próbkę druku, separacje i odczyt EAN-13 przed zatwierdzeniem publikacji."))
    return findings
