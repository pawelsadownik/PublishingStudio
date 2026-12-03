"""Compose paginated reader pages and reference keys for the paperback interior."""

from __future__ import annotations

from collections import Counter
from copy import copy
from dataclasses import dataclass
from io import BytesIO
from itertools import combinations_with_replacement
from math import isclose
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageOps
from pypdf import PdfWriter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Paragraph, Spacer, Table, TableStyle

from .layout_common import (INK, MONO, MUTED, PAPER, POINTS, RULE, SANS, SANS_BOLD,
                            SERIF_BOLD, asset_path, fonts_embedded, issue, load_fonts, norm_ink,
                            pdf_reader, polish, print_gray, size_in_inches, tr)
from .editorial import mystery_reader_blocks
from . import mystery


@dataclass(frozen=True)
class InteriorPrint:
    """Print dimensions and optional editorial matter, in PDF points."""

    width: float
    height: float
    bleed: float
    gutter: float
    outer: float
    top: float
    bottom: float
    isbn: str = ""
    blank_pages: int = 0
    publisher: str = ""


def _paragraph(text, style="body") -> Paragraph:
    font, size, leading, color = {
        "body": (SANS, 11.5, 16.5, INK), "small": (SANS, 9.5, 13.5, MUTED),
        "heading": (SANS_BOLD, 13, 17, INK), "cap": (SANS_BOLD, 8.5, 11, MUTED),
        "title": (SERIF_BOLD, 27, 31, INK), "hero": (SERIF_BOLD, 30, 36, INK),
        "cell": (SANS, 9, 12, INK), "cell_head": (SANS_BOLD, 9, 12, INK),
        "mono": (MONO, 11, 15, INK),
        "title_display": (SERIF_BOLD, 43, 48, INK),
        "subtitle_display": (SANS, 14, 21, MUTED),
        "author_label": (SANS_BOLD, 8, 11, MUTED),
        "author_name": (SERIF_BOLD, 17, 22, INK),
        "file_body": (SANS, 10.5, 14.5, INK),
        "file_title": (SANS_BOLD, 12, 16, INK),
        "file_meta": (SANS, 8.5, 11.5, MUTED),
    }[style]
    safe = escape(str(text)).replace("\n", "<br/>") or "&#160;"
    return Paragraph(safe, ParagraphStyle(style, fontName=font, fontSize=size, leading=leading,
                                           textColor=color, alignment=TA_CENTER if style in {
                                               "title_display", "subtitle_display", "author_label", "author_name"
                                           } else TA_LEFT, splitLongWords=True,
                                           allowWidows=0, allowOrphans=0))


def _title_subtitle(text, width):
    words = text.split()
    measure = lambda line: stringWidth(line, SANS, 14)
    if "\n" not in text and measure(text) > width * .88:
        pairs = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))
                 if words[i - 1].casefold() not in {"a", "i", "o", "u", "w", "z", "do", "od", "na", "za"}]
        if pairs:
            left, right = min(pairs, key=lambda pair: abs(measure(pair[0]) - measure(pair[1])))
            if max(measure(left), measure(right)) < width:
                text = f"{left}\n{right}"
    return _paragraph(text, "subtitle_display")


class WritingArea(Flowable):
    def __init__(self, count: int, step: float = 21):
        super().__init__()
        self.count = count
        self.step = step

    def wrap(self, avail_width, avail_height):
        self.width, self.height = avail_width, self.count * self.step
        return self.width, self.height

    def split(self, avail_width, avail_height):
        count = int(avail_height // self.step)
        if 2 <= count < self.count:
            return [WritingArea(count, self.step), WritingArea(self.count - count, self.step)]
        return []

    def draw(self):
        self.canv.setStrokeColor(RULE)
        self.canv.setLineWidth(.75)
        for line in range(self.count):
            y = line * self.step + 3
            self.canv.line(0, y, self.width, y)


class Illustration(Flowable):
    def __init__(self, image: Image.Image, target_width: float | None = None):
        super().__init__()
        self.image = image
        self.target_width = target_width

    def wrap(self, avail_width, avail_height):
        target = self.target_width / self.image.width if self.target_width else POINTS / 300
        factor = min(avail_width / self.image.width, 228 / self.image.height, target)
        self.width = self.image.width * factor
        self.height = self.image.height * factor
        return self.width, self.height

    def draw(self):
        self.canv.drawImage(ImageReader(self.image), 0, 0, self.width, self.height, mask=None)


def _case_ref(flowable, ref):
    flowable.case_ref = ref
    return flowable


class CaseDocument(Flowable):
    """Keep the identifier, source and editable evidence together on paper."""

    def __init__(self, project, doc, illustration=None):
        super().__init__()
        self.case_ref = doc["id"]
        self.label = f"{doc['id']} · {doc['title']}"
        category = mystery.label(project, mystery.DOCUMENT_TYPES[doc["kind"]])
        self.parts = [_paragraph(f"{doc['id']}   /   {category.upper()}", "cap"),
                      Spacer(1, 3), _paragraph(doc["title"], "file_title"),
                      _paragraph(f"{tr(project, 'Źródło', 'Source')} — {doc['source']}", "file_meta"),
                      Spacer(1, 5), _paragraph(doc["text"], "file_body")]
        if illustration:
            self.parts.extend([Spacer(1, 6), illustration])

    def wrap(self, avail_width, avail_height):
        self.width = avail_width
        self.metrics = [part.wrap(avail_width - 22, avail_height) for part in self.parts]
        self.height = 18 + sum(height for _, height in self.metrics)
        return self.width, self.height

    def draw(self):
        self.canv.setLineWidth(.65)
        self.canv.setStrokeColor(RULE)
        self.canv.roundRect(0, 0, self.width, self.height, 3, stroke=1, fill=0)
        y = self.height - 9
        for part, (width, height) in zip(self.parts, self.metrics):
            y -= height
            x = (self.width - width) / 2 if isinstance(part, Illustration) else 11
            part.drawOn(self.canv, x, y)


def case_opening(project, item):
    case = item["casefile"]
    blocks = [_case_ref(_paragraph(case["opener"]), "opening"), Spacer(1, 12),
              _case_ref(_paragraph(case["question"], "heading"), "question")]
    if case.get("show_candidates", True):
        blocks.extend([Spacer(1, 5), _paragraph(f"{tr(project, 'Wersje do rozważenia', 'Possible versions')} · "
                                              + "  /  ".join(case["candidates"]), "small")])
    return [*blocks, Spacer(1, 16)]


def case_documents(project, item, asset_dir, width, issues, print_spec=None):
    result = []
    for doc in item["casefile"]["documents"]:
        art = None
        if doc.get("asset"):
            block = {"type": "image", "asset": doc["asset"], "width_mm": 34}
            art = next(_assets_and_blocks(project, {**item, "blocks": [block]}, asset_dir, width, issues, print_spec))
            if isinstance(art, Illustration):
                art.target_width = min(width * .36, 100)
        result.append([CaseDocument(project, doc, art), Spacer(1, 11)])
    return result


def _case_page_plan(project, item, groups, opening, closing, width, room, issues):
    case_title = item["title"]
    headings = [case_title, tr(project, "Porównaj materiały", "Compare the evidence"),
                tr(project, "Akta sprawy", "Case exhibits"), tr(project, "Werdykt", "Verdict")]
    heights = [sum(block.wrap(width, room)[1] for block in group) for group in groups]
    open_height = sum(block.wrap(width, room)[1] for block in opening)
    close_height = sum(block.wrap(width, room)[1] for block in closing)
    limits = [room - 36 - _paragraph(title, "title").wrap(width, room)[1] for title in headings]
    candidates = set(item["casefile"]["candidates"])
    decisive = {index for index, doc in enumerate(item["casefile"]["documents"]) if set(doc["fits"]) != candidates}
    for count in ((4,) if item.get("spread_pages") == 4 else (2, 4)):
        solutions = []
        for cuts in combinations_with_replacement(range(len(groups) + 1), count - 1):
            edges = (0, *cuts, len(groups))
            ranges = [range(edges[index], edges[index + 1]) for index in range(count)]
            if any(not entry for entry in ranges[1:-1]):
                continue
            used = [sum(heights[index] for index in entry) for entry in ranges]
            used[0] += open_height
            used[-1] += close_height
            if any(size > limit for size, limit in zip(used, limits)):
                continue
            before, after = sum(index < edges[2] for index in decisive), sum(index >= edges[2] for index in decisive)
            separation = min(before, after)
            solutions.append(((separation, max(used) - min(used), max(used)), ranges))
        if solutions:
            score, ranges = min(solutions, key=lambda entry: entry[0])
            if score[0]:
                issue(issues, "warning", case_title, "Kluczowe materiały zajmują dwie rozkładówki.",
                      "Skróć dokumenty albo dopracuj układ, by można je było porównać obok siebie.")
            pages = [[block for index in entry for block in groups[index]] for entry in ranges]
            pages[0] = opening + pages[0]
            pages[-1].extend(closing)
            return list(zip(headings, pages))
    issue(issues, "error", case_title, "Materiały sprawy nie mieszczą się na czterech stronach.",
          "Skróć materiały lub użyj mniejszych ilustracji i sprawdź ponownie.")
    return [(case_title, opening + [block for group in groups for block in group]), (headings[1], closing)]


def _investigation_spreads(project, asset_dir, width, room, issues, print_spec):
    cases = mystery.items(project)
    name = tr(project, "Sprawa", "Case")
    numbers = [f"{mystery.case_number(item)}   {item['title']}" for item in cases]
    guide = tr(project, "Porównaj materiały oznaczone literami. Zapisz werdykt i dowody. "
               "Podpowiedzi i klucz korzystają z tych samych numerów spraw.",
               "Compare the lettered exhibits. Note your verdict and evidence. "
               "Hints and the answer key use the same case numbers.")
    yield "front", None, tr(project, "Spis spraw", "Case index"), project["title"], [
        _paragraph(guide), Spacer(1, 20), *[_paragraph(entry, "file_title") for entry in numbers],
    ], f"chapter:{mystery.CHAPTER}"
    for item in cases:
        number = mystery.case_number(item)
        item_id = item["id"]
        opening = case_opening(project, item)
        groups = case_documents(project, item, asset_dir, width, issues, print_spec)
        if item.get("blocks"):
            extra = [block for block in _assets_and_blocks(project, item, asset_dir, width, issues, print_spec)
                     if block is not None]
            if extra:
                groups.append(extra)
        closing = [Spacer(1, 6), _paragraph(tr(project, "Werdykt i dowody", "Verdict and evidence"), "heading"),
                   Spacer(1, 5), WritingArea(3, 17), Spacer(1, 10), _paragraph(
                       tr(project, f"Wskazówki i klucz odpowiedzi · sprawa {number}",
                          f"Hints and answer key · case {number}"), "small")]
        pages = _case_page_plan(project, item, groups, opening, closing, width, room, issues)
        for index, (title, blocks) in enumerate(pages):
            anchor = ("item", "practice", "evidence", "extra")[index]
            yield "reader", item_id, title, f"{name} {number}", blocks, f"{anchor}:{item_id}"
    for item in cases:
        number, item_id = mystery.case_number(item), item["id"]
        hints = []
        for index, hint in enumerate(item["hints"], 1):
            hints.extend([_paragraph(f"{tr(project, 'Wskazówka', 'Hint')} {index}", "heading"), Spacer(1, 5),
                          _paragraph(hint), Spacer(1, 20)])
        yield "hint", item_id, item["title"], f"{tr(project, 'Wskazówki', 'Hints')} · {name} {number}", hints, f"hint:{item_id}"
    for item in cases:
        number, item_id = mystery.case_number(item), item["id"]
        yield "answer", item_id, item["title"], f"{tr(project, 'Klucz odpowiedzi', 'Answer key')} · {name} {number}", [
            _case_ref(_paragraph(item["answer"]), "key"),
        ], f"key:{item_id}"


def _cell_table(headers, rows, width) -> Table:
    count = max(1, len(headers), *(len(row) for row in rows))
    expanded = ([headers] if headers else []) + rows
    cells = [[_paragraph(row[index] if index < len(row) else "", "cell_head" if headers and row_index == 0 else "cell")
              for index in range(count)] for row_index, row in enumerate(expanded)]
    table = Table(cells, [width / count] * count, repeatRows=int(bool(headers)), splitByRow=True,
                  splitInRow=True, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), .75, RULE),
        ("FONTNAME", (0, 0), (-1, -1), SANS),
        ("BACKGROUND", (0, 0), (-1, 0), PAPER if headers else colors.white),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def _diagram(text, width):
    lines = text.splitlines() or [""]
    tokens = [line.split() for line in lines]
    if len(tokens) >= 3 and all(row and all(len(value) == 1 for value in row) for row in tokens):
        count = len(tokens[-1])
        axes = len(tokens[0]) == count - 1 and all(len(row) == count for row in tokens[1:])
        if axes or all(len(row) == count for row in tokens):
            if axes:
                tokens[0].insert(0, "")
            cell = min(23, width / count)
            grid = Table(tokens, [cell] * count, [20] * len(tokens), hAlign="LEFT")
            styles = [("FONTNAME", (0, 0), (-1, -1), MONO), ("FONTSIZE", (0, 0), (-1, -1), 11),
                      ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                      ("GRID", (0, 0), (-1, -1), .75, RULE), ("TEXTCOLOR", (0, 0), (-1, -1), INK)]
            if axes:
                styles.extend([("BACKGROUND", (0, 0), (-1, 0), PAPER), ("BACKGROUND", (0, 0), (0, -1), PAPER)])
            grid.setStyle(TableStyle(styles))
            yield grid
            return
    for line in lines:
        # Nonbreaking spaces preserve the alignment of manually entered diagrams.
        yield _paragraph(line.replace(" ", "\u00a0"), "mono")


def _assets_and_blocks(project, item, asset_dir, width, issues, print_spec=None):
    for block in item.get("blocks", []):
        kind = str(block.get("type", "text")).replace("-", "").lower()
        if kind in {"text", "heading", "parent", "caption"}:
            style = "heading" if kind == "heading" else "small" if kind in {"parent", "caption"} else "body"
            yield _paragraph(block.get("text", ""), style)
        elif kind == "diagram":
            yield from _diagram(str(block.get("text") or block.get("diagram") or ""), width)
        elif kind == "writing":
            yield WritingArea(max(1, min(32, int(block.get("lines", 6)))))
        elif kind in {"pagebreak", "break"}:
            yield None
            continue
        elif kind == "table":
            rows, headers = block.get("rows") or [], block.get("headers") or []
            if headers or rows:
                yield _cell_table(headers, rows, width)
        elif kind == "image":
            name = str(block.get("asset") or block.get("file") or "")
            try:
                with Image.open(asset_path(asset_dir, name)) as opened:
                    corrected = ImageOps.exif_transpose(opened)
                    if corrected.width * corrected.height > 60_000_000:
                        raise ValueError("Obraz jest za duży.")
                    if print_spec:
                        layer = corrected.convert("RGBA")
                        backing = Image.new("RGBA", layer.size, "white")
                        backing.alpha_composite(layer)
                        gray = backing.convert("L")
                        white = Image.new("L", gray.size)
                        image = Image.merge("CMYK", (white, white, white, ImageOps.invert(gray)))
                    else:
                        image = corrected.convert("L" if norm_ink(project["settings"].get("ink", "bw")) == "bw" else "RGB")
                target_width = width if print_spec else None
                if print_spec and block.get("width_mm"):
                    try:
                        target_width = min(width, max(1, float(block["width_mm"]) * POINTS / 25.4))
                    except (TypeError, ValueError):
                        issue(issues, "warning", item.get("id", "Ilustracja"), "Oczekiwana szerokość ilustracji musi być liczbą w milimetrach.")
                yield Illustration(image, target_width)
            except (OSError, ValueError, Image.DecompressionBombError):
                issue(issues, "error", item.get("id", item.get("title", "Ilustracja")),
                      f"Brak dostępnej ilustracji {name or 'w tym bloku'}.", "Zaimportuj obraz ponownie.")
                yield _paragraph(tr(project, "[Brak ilustracji]", "[Missing illustration]"), "small")
            if block.get("caption"):
                yield _paragraph(block["caption"], "small")
        else:
            issue(issues, "error", item.get("id", "Blok"), f"Nieobsługiwany rodzaj bloku: {kind}.", "Wybierz obsługiwany typ bloku.")
        yield Spacer(1, 8)


def _profile_prompts(project) -> list:
    if project["profile"] == "coding":
        return [tr(project, "Sprawdź polecenia krok po kroku", "Trace the steps")]
    return [
        tr(project, "Mój pierwszy krok", "My first step"),
        tr(project, "Miejsce na plan", "Space for my plan"),
        tr(project, "Miejsce na kolejną próbę", "Space for another try"),
    ]


def _guide_text(project: dict) -> str:
    if project["profile"] == "mystery":
        return tr(project, (
            "Przeczytaj akta sprawy i rozwiąż zagadkę. Jeśli utkniesz, skorzystaj z podpowiedzi. "
            "Na końcu sprawdź odpowiedź w kluczu."
        ), (
            "Read the case file and solve the mystery. Use the hints if you get stuck. "
            "Check your answer in the key at the end."
        ))
    if project["profile"] == "coding":
        return tr(project, (
            "Przeczytaj przykład, a potem wykonaj ćwiczenie ołówkiem. Zapisuj każdy krok, stan planszy i wynik. "
            "Dopiero po próbie porównaj swoje rozwiązanie z kluczem."
        ), (
            "Read the example, then try the exercise with a pencil. Record each step, the board state, and the result. "
            "Check the key after you have tried your own solution."
        ))
    return tr(project, (
        "Wybierz jedno ćwiczenie. Przeczytaj krótkie polecenie i zacznij od przykładu. "
        "Możesz pisać albo rysować. Przykładowe odpowiedzi znajdziesz na końcu."
    ), (
        "Pick one activity. Read the short instruction and start with the example. "
        "Write or draw your response. Example answers are at the end."
    ))


def _practice_page(project, number, width, response=None):
    profile = project["profile"]
    if profile == "coding":
        labels = tr(project, ["Krok", "Polecenie", "Stan i wynik"], ["Step", "Command", "State and result"])
        cells = [[str(index), "", ""] for index in range(1, 9)]
        heading = tr(project, "Moja odpowiedź", "My answer") if response else tr(project, "Moja poprawka lub drugi sposób", "My correction or another approach")
        return [_cell_table(labels, cells, width), Spacer(1, 24),
                _paragraph(heading, "heading"),
                Spacer(1, 6), *(response or [WritingArea(5)])]
    return [WritingArea(12, 25)]


def _spreads(project, asset_dir, width, issues, print_spec=None, room=500):
    title = project.get("title") or tr(project, "Projekt książki", "Book project")
    profile = project["profile"]
    plan = project.get("plan", [])
    items = project.get("items", [])
    counts = Counter(item.get("id") for item in items)
    for item_id, number in counts.items():
        if not item_id or number > 1:
            issue(issues, "error", item_id or "Klucz", "Brak unikatowego identyfikatora elementu.", "Przywróć jednoznaczne przypisanie zadania i odpowiedzi.")
    by_chapter = {chapter["id"]: [] for chapter in plan}
    fallback = []
    for item in items:
        by_chapter.get(item.get("chapter"), fallback).append(item)
    chapters = [(chapter, by_chapter[chapter["id"]]) for chapter in plan if by_chapter[chapter["id"]]]
    if fallback:
        chapters.append(({"title": tr(project, "Zadania dodatkowe", "Additional activities")}, fallback))
    subtitle = project.get("cover", {}).get("subtitle", "")
    title_content = [_title_subtitle(subtitle, width)] if subtitle else []
    if project.get("author"):
        title_content.extend([Spacer(1, 33), _paragraph(tr(project, "AUTOR", "AUTHOR"), "author_label"),
                              Spacer(1, 5), _paragraph(project["author"], "author_name")])
    yield "front", None, title, "", title_content, "title"
    reading_guide = tr(project, "Jak korzystać z książki", "How to use this book")
    editorial = tr(project, "Strona redakcyjna", "Publication details") if print_spec else reading_guide
    details = []
    if print_spec:
        if project.get("author"):
            details.extend([_paragraph(project["author"]), Spacer(1, 5)])
        if print_spec.publisher:
            details.extend([_paragraph(print_spec.publisher), Spacer(1, 5)])
        if print_spec.isbn:
            details.append(_paragraph(f"ISBN {print_spec.isbn}", "heading"))
        details.extend([Spacer(1, 24), _paragraph(reading_guide, "heading"), Spacer(1, 6)])
    yield "front", None, editorial, title, [
        *details,
        _paragraph(_guide_text(project)), Spacer(1, 22),
        *[_paragraph(f"{index}. {chapter['title']}", "heading") for index, (chapter, _) in enumerate(chapters, 1)
          if not mystery.active(project)],
    ], "editorial"
    if mystery.active(project):
        yield from _investigation_spreads(project, asset_dir, width, room, issues, print_spec)
        return
    ordered = []
    chapter_keys = []
    prompts = _profile_prompts(project) if profile != "mystery" else []
    for chapter_number, (chapter, chapter_items) in enumerate(chapters, 1):
        label = f"{tr(project, 'Rozdział', 'Chapter')} {chapter_number}"
        names = [_paragraph(item.get("title", "")) for item in chapter_items]
        heading = chapter.get("list_heading")
        list_title = [_paragraph(heading, "heading"), Spacer(1, 6)] if heading else []
        yield "reader", None, chapter["title"], label, [Spacer(1, 15), *list_title, *names], f"chapter:{chapter.get('id', '')}"
        key = []
        for item in chapter_items:
            index = len(ordered) + 1
            ordered.append((index, item))
            key.append((index, item))
            item_label = f"{tr(project, 'Sprawa', 'Case') if profile == 'mystery' else tr(project, 'Ćwiczenie', 'Activity')} {index:02}"
            source = item.get("blocks") or []
            if profile == "mystery":
                source = mystery_reader_blocks(source)
                question = next((i for i, block in enumerate(source) if block.get("type") == "heading"
                                 and str(block.get("text", "")).strip().lower().rstrip(":") in {
                                     "pytanie", "pytanie do sprawy", "question", "case question"
                                 }), max(1, len(source) - 1))
                opening = next((i for i, block in enumerate(source[1:question], 1)
                                if block.get("type") == "heading"), min(1, question))
                conclusion = max(opening + 1, question - 1) if question - opening > 2 and source[question - 1].get("type") == "text" else question
                item_id = item.get("id", "")
                for page_title, anchor, entries in (
                    (item.get("title", ""), f"item:{item_id}", source[:opening]),
                    (tr(project, "Materiały sprawy", "Case exhibits"), f"practice:{item_id}", source[opening:conclusion]),
                    (tr(project, "Rozwiąż sprawę", "Solve the case"), f"question:{item_id}", source[conclusion:]),
                ):
                    content = list(_assets_and_blocks(project, {**item, "blocks": entries}, asset_dir, width, issues, print_spec))
                    if content or anchor.startswith("item:"):
                        yield "reader", item_id, page_title, item_label, content, anchor
                continue
            response = None
            if print_spec and profile == "coding" and source and source[-1].get("type") == "writing":
                response = list(_assets_and_blocks(project, {**item, "blocks": source[-1:]}, asset_dir, width, issues, print_spec))
                source = source[:-1]
            blocks = list(_assets_and_blocks(project, {**item, "blocks": source}, asset_dir, width, issues, print_spec))
            yield "reader", item.get("id"), item.get("title", ""), item_label, blocks, f"item:{item.get('id', '')}"
            for number, prompt in enumerate(prompts):
                practice_label = f"{item_label} · {item.get('title', '')}"
                yield "reader", item.get("id"), prompt, practice_label, _practice_page(project, number, width, response), f"practice:{item.get('id', '')}"
        chapter_keys.append(key)

    if profile == "mystery":
        for index, item in ordered:
            hints = item.get("hints") or []
            hint_label = tr(project, "Wskazówki do sprawy", "Case hints")
            for number, hint in enumerate(hints[:2], 1):
                item_id = item.get("id", "")
                anchor = f"hint:{item_id}" if number == 1 else f"hint-{number}:{item_id}"
                content = [_paragraph(hint)]
                for extra in hints[2:] if number == 2 else []:
                    content.extend([Spacer(1, 15), _paragraph(extra)])
                yield "reader", item_id, item.get("title", ""), f"{hint_label} {index:02} · {number}", content, anchor

    key_label = tr(project, "Klucz odpowiedzi", "Answer key")
    key_intro = tr(project, "Numery odpowiadają kolejności zadań w książce.", "The numbers follow the activity order in the book.")
    yield "answer", None, key_label, title, [_paragraph(key_intro)], "key_intro"
    for key in chapter_keys:
        # Two keys share the first two pages, followed by one page per remaining key.
        groups = [key[:2], key[2:4], *([entry] for entry in key[4:])]
        for group in filter(None, groups):
            first_number = group[0][0]
            last_number = group[-1][0]
            label = f"{key_label} {first_number:02}" + (f"–{last_number:02}" if last_number != first_number else "")
            content = []
            for number, item in group:
                answer = str(item.get("answer") or "").strip()
                if not answer:
                    issue(issues, "error", item.get("id", "Klucz"), "Brak odpowiedzi w kluczu.", "Uzupełnij rozwiązanie i wykonaj ponowny audyt.")
                content.extend([_paragraph(f"{number:02}  {item.get('title', '')}", "heading"), Spacer(1, 6),
                                _paragraph(answer or tr(project, "[Brak odpowiedzi]", "[Answer missing]")), Spacer(1, 18)])
                hints = item.get("hints") or []
                if profile != "mystery" and hints:
                    content.append(_paragraph(f"{tr(project, 'Wskazówka', 'Hint')}: {hints[0]}", "small"))
                    content.append(Spacer(1, 22))
            yield "answer", group[0][1].get("id"), label, title, content, f"key:{group[0][1].get('id', '')}"
    if ordered:
        yield "answer", None, tr(project, "Co zabierasz z tej książki?", "What will you take from this book?"), title, [
            _paragraph(tr(project, "Zapisz sposób, który chcesz wykorzystać ponownie.", "Write down one approach you want to use again.")),
            Spacer(1, 12), WritingArea(10, 25),
        ], "closing"


def _page_edges(settings, page: int, print_spec=None):
    page_count = int(settings["pages"])
    if print_spec:
        inside, outside = print_spec.bleed + print_spec.gutter, print_spec.bleed + print_spec.outer
    else:
        gutter = next(inches for upper, inches in ((150, .375), (300, .5), (500, .625), (700, .75), (9999, .875)) if page_count <= upper)
        bleed = bool(settings.get("bleed"))
        inside = max(gutter, .54) * POINTS
        outside = (.64 + (.125 if bleed else 0)) * POINTS
    rtl = str(settings.get("direction", "ltr")).lower() in {"rtl", "right to left"}
    return (inside, outside) if ((page % 2 == 1) != rtl) else (outside, inside)


def _layout_queue(project, anchor, blocks, additions):
    before, after = [], []
    for data in additions:
        group = (f"custom:{data['id']}", [_paragraph(data["text"], data["style"]), Spacer(1, 8)])
        (before if data["position"] == "before" else after).append(group)
    original = []
    leading = []
    for index, block in enumerate(blocks):
        if isinstance(block, Spacer):
            (original[-1][1] if original and original[-1][0] else leading).append(block)
        else:
            original.append((f"body:{index}" if block is not None else "", [*leading, block]))
            leading.clear()
    groups = [*before, *original, *after]
    saved = project.get("page_layouts", {}).get(anchor, {})
    order = {identifier: index for index, identifier in enumerate(saved.get("order", []))}
    alignments = saved.get("align", {})
    # Keep explicit page breaks at their authored positions.
    indexed = sorted((group for group in groups if group[0]), key=lambda group: order.get(group[0], len(order)))
    if order:
        positions = [index for index, group in enumerate(groups) if group[0] in order]
        for index, group in zip(positions, (group for group in indexed if group[0] in order)):
            groups[index] = group
    result = []
    for identifier, parts in groups:
        alignment = alignments.get(identifier, "")
        label = ""
        for part in parts:
            if isinstance(part, Paragraph):
                label = part.getPlainText()
                if alignment:
                    part.style = copy(part.style)
                    part.style.alignment = {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT}[alignment]
            elif isinstance(part, Table):
                label = tr(project, "Tabela lub diagram", "Table or diagram")
                if alignment in {"center", "right"}:
                    part._argW = part._colWidths = [value * .88 for value in part._argW]
            elif isinstance(part, Illustration):
                label = tr(project, "Ilustracja", "Illustration")
            elif isinstance(part, CaseDocument):
                label = part.label
            elif isinstance(part, WritingArea):
                label = tr(project, "Pole do pisania", "Writing area")
        for part in parts:
            result.append((part, identifier, label[:110], alignment))
    return result


def _press_black(value):
    color = colors.toColor(value)
    if color in (INK, MUTED):
        return colors.CMYKColor(0, 0, 0, 1)
    return print_gray(color)


def _compose(project, asset_dir, size, margin_pages, issues, print_spec=None):
    buffer = BytesIO()
    width, height = size
    monochrome = norm_ink(project["settings"].get("ink", "bw")) == "bw"
    boxes = {}
    if print_spec:
        b = print_spec.bleed
        boxes = {"trimBox": (b, b, width - b, height - b), "bleedBox": (0, 0, width, height)}
    canvas = Canvas(buffer, pagesize=size, initialFontName=SANS, pageCompression=1,
                    lang="pl-PL" if polish(project) else "en-US",
                    enforceColorSpace=_press_black if print_spec and project.get("investigation", {}).get("press_mode")
                    else print_gray if monochrome or print_spec else None, **boxes)
    canvas.setTitle(project.get("title", "Publishing Studio"))
    if project.get("author"):
        canvas.setAuthor(project["author"])
    settings = {**project["settings"], "pages": margin_pages}
    left, right = _page_edges(settings, 1, print_spec)
    content_width = width - left - right
    top = print_spec.top + print_spec.bleed if print_spec else 43 + (9 if settings.get("bleed") else 0)
    foot = print_spec.bottom + print_spec.bleed if print_spec else 47 + (9 if settings.get("bleed") else 0)
    page_numbers = []

    custom = {}
    for block in project.get("text_blocks", []):
        custom.setdefault(block["target"], []).append(block)
    structured = mystery.active(project)
    for section, item_id, heading, eyebrow, blocks, anchor in _spreads(project, asset_dir, content_width, issues, print_spec,
                                                                        room=height - top - foot):
        if structured and anchor.startswith("item:") and len(page_numbers) % 2 == 0:
            number = len(page_numbers) + 1
            page_numbers.append(dict(page=number, book_page=number, section="reader", item=None,
                                     title=tr(project, "Pusta strona", "Blank page"), elements={}))
            canvas.showPage()
        additions = custom.get(anchor, []) + (custom.get("chapter:*", []) if anchor.startswith("chapter:") else [])
        pending = _layout_queue(project, anchor, blocks, additions)
        continued = False
        while True:
            number = len(page_numbers) + 1
            location = item_id or heading
            left, right = _page_edges(settings, number, print_spec)
            elements = {}
            refs, boxes = [], {}
            page_numbers.append(dict(page=number, book_page=number, section=section, item=item_id, title=heading,
                                     anchor=anchor, elements=elements, **({"case_refs": refs, "case_boxes": boxes} if structured else {})))
            title_page = anchor == "title" and not continued
            if title_page:
                y = min(height - top, height * .74)
                headers = [(_paragraph(heading, "title_display"), 18)]
            else:
                canvas.setFillColor(MUTED)
                canvas.setFont(SANS_BOLD, 8.5)
                canvas.drawRightString(width - right, foot - 20, f"{number:02}")
                canvas.setStrokeColor(RULE)
                canvas.setLineWidth(.75)
                canvas.line(left, foot - 8, width - right, foot - 8)
                label = eyebrow + (f" · {tr(project, 'ciąg dalszy', 'continued')}" if continued else "")
                y = height - top
                headers = [(_paragraph(label, "cap"), 8), (_paragraph(heading, "title"), 17)]
            for header, gap in headers:
                _, used = header.wrap(content_width, y - foot)
                if used + gap > y - foot - 45:
                    issue(issues, "error", location, "Nagłówek przepełnia stronę.", "Skróć tytuł lub nagłówek.")
                    header = _paragraph(str(heading)[:120] + "…", "heading")
                    _, used = header.wrap(content_width, y - foot)
                y -= used
                header.drawOn(canvas, left, y)
                y -= gap
            body_start = y
            while pending:
                block, identifier, label, alignment = pending.pop(0)
                if block is None:
                    break
                available = y - foot
                block_width = content_width * .88 if isinstance(block, (Illustration, CaseDocument)) and alignment in {"center", "right"} else content_width
                rendered_width, needed = block.wrap(block_width, available)
                if needed > available + .01:
                    if isinstance(block, Spacer):
                        continue
                    pieces = block.split(content_width, available)
                    if pieces and pieces != [block]:
                        pending = [(piece, identifier, label, alignment) for piece in pieces] + pending
                        continue
                    if y != body_start:
                        pending.insert(0, (block, identifier, label, alignment))
                        break
                    issue(issues, "error", location, "Blok nie mieści się na stronie.", "Podziel blok lub skróć nieprzełamywalny wiersz.")
                    continue
                if rendered_width > content_width + .05:
                    issue(issues, "error", location, "Blok wychodzi poza pole składu.", "Skróć lub podziel blok.")
                    continue
                y -= needed
                dx = max(0, content_width - rendered_width)
                if alignment == "center":
                    dx *= .5
                elif alignment != "right":
                    dx = 0
                block.drawOn(canvas, left + dx, y)
                if getattr(block, "case_ref", None) and block.case_ref not in refs:
                    refs.append(block.case_ref)
                if isinstance(block, CaseDocument):
                    boxes[block.case_ref] = (left + dx, height - y - needed, left + dx + rendered_width, height - y)
                if identifier and not isinstance(block, Spacer):
                    elements[identifier] = {"id": identifier, "text": label,
                                            "align": alignment or ("center" if isinstance(block, Paragraph)
                                                                   and block.style.alignment == TA_CENTER else "left")}
            canvas.showPage()
            if not pending:
                break
            continued = True
    for entry in page_numbers:
        entry["elements"] = list(entry["elements"].values())

    blanks = print_spec.blank_pages if print_spec else 0
    if structured and (len(page_numbers) + blanks) % 2:
        blanks += 1
    if blanks:
        for _ in range(blanks):
            number = len(page_numbers) + 1
            page_numbers.append(dict(page=number, book_page=number, section="blank", item=None,
                                     title=tr(project, "Pusta strona", "Blank page")))
            canvas.showPage()
    canvas.save()
    return buffer.getvalue(), page_numbers


def interior(project: dict, asset_dir: Path, section: str = "all", *,
             print_spec: InteriorPrint | None = None) -> tuple[bytes, dict]:
    """Produce both the print interior and its section views with identical layout."""
    if section not in {"all", "reader", "hints", "answer"}:
        raise ValueError("Nieznana część książki.")
    load_fonts()
    settings = project["settings"]
    declared_width = float(settings["width"]) + (.125 if settings.get("bleed") else 0)
    declared_height = float(settings["height"]) + (.25 if settings.get("bleed") else 0)
    size = (print_spec.width, print_spec.height) if print_spec else (declared_width * POINTS, declared_height * POINTS)
    issues = []
    requested = int(settings["pages"])
    data, mapping = _compose(project, asset_dir, size, requested, issues, print_spec)
    if not print_spec and len(mapping) > requested and _page_edges(settings, 1) != _page_edges({**settings, "pages": len(mapping)}, 1):
        issues.clear()
        data, mapping = _compose(project, asset_dir, size, len(mapping), issues)
    pdf = pdf_reader(data)
    actual = len(pdf.pages)
    page_width, page_height = size_in_inches(pdf.pages[0])
    size_ok = all(isclose(float(page.mediabox.width), size[0], abs_tol=.01) and
                  isclose(float(page.mediabox.height), size[1], abs_tol=.01) for page in pdf.pages)
    if not size_ok:
        issue(issues, "error", "Wnętrze PDF", "Format co najmniej jednej strony PDF jest niezgodny.")
    embedded = fonts_embedded(pdf)
    if not embedded:
        issue(issues, "error", "Wnętrze PDF", "Nie wszystkie użyte czcionki zostały osadzone w PDF.")
    sample = mystery.active(project) and project["investigation"]["stage"] == "sample"
    if not print_spec and not sample and actual != requested:
        issue(issues, "error", "Paginacja", f"PDF ma {actual} str., a projekt zakłada {requested}.",
              "Popraw skład lub zaktualizuj liczbę stron projektu i szablon okładki.")
    if len(mapping) != actual:
        issue(issues, "error", "Paginacja", "Spis stron i fizyczne strony PDF nie są zgodne.")
    if not project.get("items"):
        issue(issues, "error", "Treść", "Projekt nie zawiera zadań ani spraw.", "Dodaj co najmniej jeden element.")

    if section != "all":
        show = {"reader": {"front", "reader"}, "hints": {"hint"}, "answer": {"answer"}}[section]
        writer = PdfWriter()
        filtered = []
        for index, entry in enumerate(mapping):
            if entry["section"] in show:
                writer.add_page(pdf.pages[index])
                filtered.append({**entry, "page": len(filtered) + 1})
        selected = BytesIO()
        writer.write(selected)
        data, mapping = selected.getvalue(), filtered
    return data, dict(pages=len(mapping), book_pages=actual, requested_pages=requested, width=page_width,
                      height=page_height, size_ok=size_ok, fonts_embedded=embedded, issues=issues,
                      sections=mapping, section=section)
