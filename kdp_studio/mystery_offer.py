"""Publish reader-safe proofs and offer materials from the current case files."""

from io import BytesIO
from math import ceil
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image
import pymupdf
from pypdf import PdfWriter
from reportlab.lib import colors
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Spacer

from . import editorial, empik, empik_layout, layout, mystery
from .layout_common import SANS, load_fonts, pdf_reader, tr
from .layout_interior import _assets_and_blocks, _paragraph, case_documents, case_opening
from .studio import has_errors, item_key


ARTIFACTS = {
    "probka-a5.pdf": "application/pdf",
    "probka-kdp.pdf": "application/pdf",
    "wskazowki-probki.pdf": "application/pdf",
    "klucz-probki.pdf": "application/pdf",
    "rozkladowka.png": "image/png",
    "sprawa-00.png": "image/png",
    "sprawa-00.pdf": "application/pdf",
    "sprawa-00-rozwiazanie.pdf": "application/pdf",
    "okladka-a.png": "image/png",
    "okladka-b.png": "image/png",
    "opis-oferty.txt": "text/plain; charset=utf-8",
    "materialy-oferty.zip": "application/zip",
}


def _sample(project):
    if not mystery.active(project):
        raise ValueError("Otwórz próbkę śledczą, aby przygotować materiały oferty.")
    cases = mystery.sample_items(project)
    if len(cases) != mystery.SAMPLE_SIZE:
        raise ValueError("Materiały oferty wymagają Sprawy 00, 01 i 02.")
    return {**project, "items": cases, "investigation": project["investigation"] | {"stage": "sample"}}


def summary(studio, project):
    sample = _sample(project)
    all_cases = mystery.items(project)
    complete = project["investigation"]["stage"] == "volume" and not studio.case_publication_issues(project)
    advertised = all_cases if complete else sample["items"]
    measured = mystery.measured_time(project, advertised, item_key)
    example = sample["items"][0]
    blurb = [example["casefile"]["opener"], example["casefile"]["question"]]
    if complete:
        blurb.append(tr(project, f"Tom zawiera {len(advertised) - 1} spraw oraz wprowadzającą Sprawę 00.",
                         f"The book includes {len(advertised) - 1} cases and the introductory Case 00."))
        blurb.append(tr(project, "Porównuj akta, notuj werdykt i dowody. Podpowiedzi i klucz znajdziesz na końcu tomu.",
                        "Compare the documents and note your verdict and evidence. Hints and the key are at the back."))
    else:
        names = ", ".join(f"{mystery.case_number(item)} „{item['title']}”" for item in advertised)
        blurb.append(tr(project, f"Próbka zawiera {len(advertised)} sprawy. Rozwiąż kolejno {names}.",
                         f"The sample contains {len(advertised)} cases. Play {names}."))
        blurb.append(tr(project, "Porównaj akta i zanotuj werdykt oraz dowody. Wskazówki i rozwiązania są dostępne osobno.",
                        "Compare the documents and note your verdict and evidence. Hints and solutions are available separately."))
    if measured["count"] == measured["of"] and measured["count"]:
        minutes = f"{measured['median']:g}"
        if project["language"] == "pl":
            minutes = minutes.replace(".", ",")
        blurb.append(tr(project, f"W próbach czytelniczych mediana wyniosła {minutes} min na sprawę ({measured['count']} spraw).",
                         f"Playtests took a median of {minutes} minutes per case ({measured['count']} cases timed)."))
    return {"description": "\n\n".join(blurb), "complete": complete, "measured": measured,
            "cases": [{"number": mystery.case_number(item), "title": item["title"]} for item in sample["items"]],
            "spread_case": sample["items"][1]["title"]}


def sample_layout(studio, project, section="all", destination="a5"):
    sample = _sample(project)
    assets = studio.projects.assets(project["id"])
    sample["settings"] = {**sample["settings"], "ink": "bw"}
    if destination == "a5":
        settings = empik.empik_defaults("mystery", "A5")
        if empik.is_empik(project) and project["empik"]["format"] == "A5":
            settings["gutter_mm"] = project["empik"]["gutter_mm"]
        sample["empik"] = settings
        empik.sync_settings(sample)
        return empik_layout.interior(sample, assets, section, proof=True)
    if destination == "kdp":
        if empik.is_empik(project):
            profile = editorial.PROFILES["mystery"]
            sample["settings"].update(width=profile["width"], height=profile["height"], bleed=False)
        return layout.interior(sample, assets, section)
    raise ValueError("Wybierz próbę Empik A5 lub KDP.")


def _pdf_subset(pdf, included):
    source = pdf_reader(pdf)
    writer = PdfWriter()
    for index in included:
        writer.add_page(source.pages[index])
    for page in writer.pages:
        page.cropbox = page.trimbox
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def _spread(pdf, report, item_id):
    pages = [entry for entry in report["sections"] if entry.get("item") == item_id and entry["section"] == "reader"]
    if len(pages) < 2:
        raise ValueError("Wybrana sprawa nie ma pełnej rozkładówki.")
    pairs = list(zip(pages[::2], pages[1::2]))
    selected = max(pairs, key=lambda pair: sum(ref in "ABCDEFGH" for page in pair for ref in page["case_refs"]))
    data = _pdf_subset(pdf, [page["page"] - 1 for page in selected])
    with pymupdf.open(stream=data, filetype="pdf") as source:
        width = 720
        halves = [page.get_pixmap(matrix=pymupdf.Matrix(width / page.rect.width, width / page.rect.width),
                                  colorspace=pymupdf.csGRAY) for page in source]
        paper = Image.new("L", (sum(image.width for image in halves) + 10, max(image.height for image in halves)), 216)
        paper.paste(Image.frombytes("L", (halves[0].width, halves[0].height), halves[0].samples), (0, 0))
        paper.paste(Image.frombytes("L", (halves[1].width, halves[1].height), halves[1].samples), (halves[0].width + 10, 0))
    out = BytesIO()
    paper.save(out, format="PNG", optimize=True)
    return out.getvalue()


def front(studio, project, variant="a", width=155):
    if not mystery.active(project) or variant not in {"a", "b"} or width not in {155, 900}:
        raise ValueError("Wybierz wariant okładki A lub B.")
    if variant == "b":
        project = {**project, "cover": project["cover"] | project["cover_alternate"]}
    assets = studio.projects.assets(project["id"])
    if empik.is_empik(project):
        _, interior = studio.render(project, "interior")
        pdf, report = empik_layout.cover(project, assets, interior["pages"], screen=True)
    else:
        pdf, report = layout.cover(project, assets, screen=True)
    with pymupdf.open(stream=pdf, filetype="pdf") as source:
        clip = pymupdf.Rect(*report["front_trim"])
        scale = width / clip.width
        pixmap = source[0].get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip)
        picture = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    if picture.width != width:
        picture = picture.resize((width, round(picture.height * width / picture.width)), Image.Resampling.LANCZOS)
    out = BytesIO()
    picture.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _card(project, item, assets, *, answer=False):
    load_fonts()
    width, margin = 432, 31
    usable = width - 2 * margin
    kicker = tr(project, "SPRAWA 00 / ROZWIĄZANIE", "CASE 00 / SOLUTION") if answer else tr(project, "SPRAWA 00", "CASE 00")
    blocks = [_paragraph(kicker, "cap"), Spacer(1, 10), _paragraph(item["title"], "hero"), Spacer(1, 18)]
    if answer:
        blocks.append(_paragraph(item["answer"]))
    else:
        blocks.extend(case_opening(project, item))
        for group in case_documents(project, item, assets, usable, []):
            blocks.extend(group)
        blocks.extend(block for block in _assets_and_blocks(project, item, assets, usable, []) if block is not None)
        blocks.extend(_paragraph(block["text"], block["style"]) for block in mystery.reader_extras(project, item))
        blocks.extend([Spacer(1, 6), _paragraph(tr(project, "Twój werdykt", "Your verdict"), "heading"),
                       Spacer(1, 8), _paragraph(tr(project, "Zapisz odpowiedź i podaj litery dokumentów.",
                                                  "Note your answer and the letters of the documents."), "small")])
    used = [block.wrap(usable, 5000)[1] for block in blocks]
    height = max(655 if not answer else 365, ceil(sum(used) + 143))
    out = BytesIO()
    canvas = Canvas(out, pagesize=(width, height), initialFontName=SANS, pageCompression=1)
    canvas.setTitle(f"{kicker} · {project['title']}")
    canvas.setFillColor(colors.HexColor("#fcf8ed"))
    canvas.rect(0, 0, width, height, stroke=0, fill=1)
    canvas.setFillColor(colors.HexColor("#211433"))
    canvas.rect(0, height - 33, width, 33, stroke=0, fill=1)
    canvas.setFillColor(colors.HexColor("#b7fc64"))
    canvas.rect(margin, height - 35, 44, 5, stroke=0, fill=1)
    y = height - 55
    for block, length in zip(blocks, used):
        y -= length
        block.drawOn(canvas, margin, y)
    footer = _paragraph(project["title"], "small")
    footer.wrap(usable, margin)
    footer.drawOn(canvas, margin, 24)
    canvas.showPage()
    canvas.save()
    return out.getvalue()


def material(studio, project, file):
    if file not in ARTIFACTS:
        raise LookupError("Nie ma takiego materiału oferty.")
    sample = _sample(project)
    assets = studio.projects.assets(project["id"])
    if file.startswith("okladka-"):
        return front(studio, project, file[8], 900)
    if file == "opis-oferty.txt":
        return summary(studio, project)["description"].encode("utf-8-sig")
    if file.startswith("sprawa-00"):
        pdf = _card(sample, sample["items"][0], assets, answer=file == "sprawa-00-rozwiazanie.pdf")
        return layout.render_page(pdf, width=1080) if file.endswith(".png") else pdf
    pdf, report = sample_layout(studio, project, destination="kdp" if file == "probka-kdp.pdf" else "a5")
    if has_errors(report["issues"]):
        raise ValueError(next(issue["detail"] for issue in report["issues"] if issue["severity"] == "error"))
    if file == "rozkladowka.png":
        return _spread(pdf, report, sample["items"][1]["id"])
    sections = {"klucz-probki.pdf": {"answer"}, "wskazowki-probki.pdf": {"hint"}}
    include = sections.get(file, {"reader", "front"})
    reader = _pdf_subset(pdf, [entry["page"] - 1 for entry in report["sections"] if entry["section"] in include])
    if file != "materialy-oferty.zip":
        return reader
    card = _card(sample, sample["items"][0], assets)
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as archive:
        archive.writestr("opis-oferty.txt", summary(studio, project)["description"].encode("utf-8-sig"))
        archive.writestr("probka-a5.pdf", reader)
        archive.writestr("rozkladowka.png", _spread(pdf, report, sample["items"][1]["id"]))
        archive.writestr("sprawa-00.png", layout.render_page(card, width=1080))
        archive.writestr("sprawa-00.pdf", card)
        for variant in "ab":
            archive.writestr(f"okladka-{variant}.png", front(studio, project, variant, 900))
    return out.getvalue()
