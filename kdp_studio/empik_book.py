"""Named B5 deliverables from an editable Studio edition."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pymupdf
from PIL import Image

from . import empik, empik_layout, empik_preflight, mystery
from .layout_common import tr
from .mystery_offer import _pdf_subset
from .studio import digest, item_key, volume_key


FILES = (
    "01-srodek-empik-b5.pdf", "02-okladka-empik-b5.pdf", "03-okladka-karta-produktu.jpg",
    "04-metadane-empik.txt", "05-probka.pdf", "05a-rozwiazanie-probki.pdf",
    "06-raport-kontroli.txt", "07-dowod-do-galerii.jpg",
)


def visual_fingerprint(project):
    metadata = project["empik"]
    format_fields = [metadata[key] for key in ("format", "isbn", "gutter_mm", "blank_pages")]
    return digest([volume_key(project), project["cover"], project["author"], project.get("page_layouts", {}),
                   metadata.get("publisher", ""), format_fields])


def _gallery(pdf, page, box):
    with pymupdf.open(stream=pdf, filetype="pdf") as source:
        rect = pymupdf.Rect(*box)
        rect += (-9, -9, 9, 9)
        scale = 1500 / rect.width
        image = source[page - 1].get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=rect, colorspace=pymupdf.csGRAY)
        pixels = Image.frombytes("L", (image.width, image.height), image.samples)
    out = BytesIO()
    pixels.convert("RGB").save(out, format="JPEG", quality=94, optimize=True)
    return out.getvalue()


def _reader_parts(project, pdf, summary):
    cases = mystery.items(project)
    desired = int(project["investigation"].get("offer_case", 2))
    sample = next((item for item in cases if item["slot"] == desired), cases[0])
    item_id = sample["id"]
    reader = [section for section in summary["sections"] if section.get("item") == item_id
              and section["section"] == "reader"]
    key = [section["page"] - 1 for section in summary["sections"] if section.get("item") == item_id
           and section["section"] == "answer"]
    if not reader or not key:
        raise ValueError("Próbka wymaga pełnych akt czytelnika i osobnego klucza.")
    options = [(section["page"], tuple(box)) for section in reader for box in section.get("case_boxes", {}).values()]
    if not options:
        raise ValueError("W próbce nie ma dowodu, który można pokazać w galerii.")
    proof_page, box = options[-1]
    return (_pdf_subset(pdf, [section["page"] - 1 for section in reader]),
            _pdf_subset(pdf, key), _gallery(pdf, proof_page, box), mystery.case_number(sample))


def _references(project, pdf, summary):
    pages = {}
    with pymupdf.open(stream=pdf, filetype="pdf") as source:
        for entry in summary["sections"]:
            if entry["section"] in ("reader", "hint", "answer") and entry.get("item"):
                key = (entry["item"], entry["section"])
                pages.setdefault(key, []).append(source[entry["page"] - 1].get_text())
    names = [("reader", tr(project, "Wskazówki i klucz odpowiedzi · sprawa", "Hints and answer key · case")),
             ("hint", tr(project, "Wskazówki · Sprawa", "Hints · Case")),
             ("answer", tr(project, "Klucz odpowiedzi · Sprawa", "Answer key · Case"))]
    cases = mystery.items(project)
    incorrect = []
    for item in cases:
        number = mystery.case_number(item)
        for section, label in names:
            texts = pages.get((item["id"], section), [])
            if not any(f"{label} {number}" in " ".join(text.split()) for text in texts):
                incorrect.append(number)
                break
    return {"severity": "error" if incorrect else "pass", "where": "01-srodek-empik-b5.pdf",
            "detail": (f"Niespójne odsyłacze dla spraw: {', '.join(incorrect)}." if incorrect
                       else f"Odczytano i zweryfikowano odsyłacze w aktach, wskazówkach i kluczu dla {len(cases)} spraw.")}


def _report(project, summary, geometry, sample, findings, technical, ready):
    review = project.get("press_review", {})
    audits = project["item_audits"]
    cases = mystery.items(project)
    latest = [(case, audits.get(case["id"], {})) for case in cases]
    passed = sum(entry.get("version") == item_key(project, case) and entry.get("independent") is True
                 and entry.get("source") == "agy" and not any(row["severity"] == "error" for row in entry.get("issues", []))
                 for case, entry in latest)
    volume = project.get("volume_audit", {})
    missing = [key for key, value in {
        "autor": project["author"], "wydawca": project["empik"].get("publisher", ""),
        "ISBN-13": empik.valid_isbn(project["empik"]["isbn"]), "cena netto": empik.net_price(project["empik"]["price_net_pln"]),
    }.items() if not value]
    lines = [
        project["title"].upper(), "Kontrola egzemplarza B5 do ręcznego zgłoszenia",
        "Status: GOTOWY DO ZGŁOSZENIA" if ready else "Status: PAKIET ROBOCZY",
        f"Brakujące dane: {', '.join(missing)}" if missing else "Uzupełniono kluczowe dane wydania.",
        f"Środek: {summary['book_pages']} stron, 175 × 245 mm z 5 mm spadu, netto 165 × 235 mm.",
        f"Kremowy papier 70 g/m², miękka oprawa. Grzbiet {empik_layout.spine_mm(summary['book_pages']):.4f} mm.",
        "Obliczenie grzbietu według arkusza Empiku dla Creamy 70. Dla 120 stron daje 8,968 mm.",
        f"Okładka tył–grzbiet–przód: {geometry['cover_mm'][0]:.4f} × {geometry['cover_mm'][1]:g} mm.",
        f"Próbka oferty: sprawa {sample}. Klucz próbki ma osobny plik.",
        "", "KONSULTACJA PLANU",
        review.get("plan_note", "Oczekuje na konsultację Gemini przez AGY przed pisaniem."),
        "", "AUDYT SPRAW",
        f"Sprawy z aktualną próbą ślepą AGY i weryfikacją klucza bez błędów: {passed}/{len(cases)}.",
    ]
    for case, entry in latest:
        code = mystery.case_number(case)
        state = "aktualny" if entry.get("version") == item_key(project, case) and entry.get("independent") else "oczekuje"
        issue_count = len(entry.get("issues", []))
        lines.append(f"{code} {case['title']} · {state} · {issue_count} uwag")
        for finding in entry.get("issues", []):
            lines.append(f"  {finding['severity']} · {finding['location']} · {finding['detail']} {finding.get('suggestion', '')}")
    lines.extend(["", "AUDYT RÓŻNORODNOŚCI TOMU",
                  "Bieżąca wersja oceniona przez Gemini przez AGY." if volume.get("source") == "agy"
                  and volume.get("version") == volume_key(project) else "Oczekuje ocena aktualnej wersji przez Gemini przez AGY."])
    lines.extend(review.get("changes", []))
    for finding in volume.get("issues", []):
        lines.append(f"{finding['severity']} · {finding['location']} · {finding['detail']} {finding.get('suggestion', '')}")
    lines.append("Czas rozwiązywania wymaga pomiaru w próbach czytelniczych. Opis produktu nie zawiera deklaracji czasu.")
    lines.extend(["", "KONTROLA EKSPORTU"])
    for issue in (*findings, *technical):
        lines.append(f"{issue['severity']} · {issue.get('where') or issue.get('location') or 'Wydanie'} · {issue['detail']}")
    visual = review.get("visual", {})
    if visual.get("version") == visual_fingerprint(project):
        lines.extend(["", "KONTROLA WIZUALNA", *visual.get("findings", [])])
    lines.extend(["", "RĘCZNE POTWIERDZENIE", "Potwierdź przypisanie ISBN, prawa oraz zaakceptuj ujawnienie AI w opisie. "
                  "Sprawdź fizyczny wydruk i odczyt kodu przez skaner. Zweryfikuj kolejność wakatów i kontrast w realnym druku."])
    return ("\n".join(lines) + "\n").encode("utf-8-sig")


def materialize(studio, project):
    if not (empik.is_empik(project) and project["empik"]["format"] == "B5"
            and project.get("investigation", {}).get("press_mode")):
        raise ValueError("Otwórz wydanie książkowe Empik B5.")
    inside, summary = studio.render(project, "interior")
    cover, cover_summary = studio.render(project, "cover")
    initial = studio.empik.initial_report(project, summary)
    geometry = initial["dimensions"]
    front = empik_layout.front_jpg(cover, project, summary["book_pages"])
    metadata = empik.metadata_text(project, proof=True).encode("utf-8-sig")
    sample, answer, gallery, number = _reader_parts(project, inside, summary)
    checks = empik_preflight.verify_empik(inside, cover, front, trim_mm=(165, 235),
                                         spine_mm=initial["spine_mm"], pages=summary["book_pages"],
                                         isbn=project["empik"]["isbn"], editorial_page=summary["editorial_page"],
                                         barcode_mm=cover_summary["barcode_mm"], metadata=metadata, pure_black_text=True)
    checks.append(_references(project, inside, summary))
    status_items = [*initial["issues"], *cover_summary["issues"]]
    ready = not empik.blocking(status_items + checks)
    report = _report(project, summary, geometry, number, status_items, checks, ready)
    return dict(zip(FILES, (inside, cover, front, metadata, sample, answer, report, gallery))), ready


def bundle(studio, project):
    files, ready = materialize(studio, project)
    result = BytesIO()
    with ZipFile(result, "w", ZIP_DEFLATED) as archive:
        for name, blob in files.items():
            archive.writestr(name, blob)
    name = "wersja-sie-sypie-empik-b5.zip" if ready else "wersja-sie-sypie-empik-b5-roboczy.zip"
    return result.getvalue(), name
