"""Empik edition metadata, package versions and download boundaries."""

import hashlib
import re
import shutil
from datetime import date
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from . import empik_layout, empik_preflight
from .store import read_json, timestamp, token, write_json


PANEL_URL = "https://selfpublishing.empik.com/login"
FORMATS = {"A5": (145, 205), "B5": (165, 235)}
SUBMISSION = {"draft", "submitted", "in_review", "approved", "published", "rejected"}
PACKAGE_FILES = ("srodek.pdf", "okladka.pdf", "okladka.jpg", "dane-publikacji.txt")
ZIP_FILE = "empik.zip"
SESSION_FIELDS = {"submission_status", "product_url"}
PUBLICATION_FIELDS = {
    "format", "isbn", "publisher", "category", "description", "price_net_pln", "release_date",
    "rights_text", "rights_assets", "ai_text", "ai_cover", "ai_disclosure", "ai_disclosure_approved",
    "gutter_mm", "spine_text_min_mm", "blank_pages", *SESSION_FIELDS,
}


def is_empik(project):
    return project.get("channel") == "empik"


def normalize_isbn(value):
    return re.sub(r"[\s\-‐‑–—]", "", str(value))


def valid_isbn(value):
    digits = normalize_isbn(value)
    if not re.fullmatch(r"97[89][0-9]{10}", digits):
        return False
    weighted = sum(int(digit) * (3 if index % 2 else 1) for index, digit in enumerate(digits))
    return weighted % 10 == 0


def empik_defaults(profile, choice=None):
    fmt = choice or ("A5" if profile == "mystery" else "B5")
    if fmt not in FORMATS:
        raise ValueError("Wybierz format A5 lub B5.")
    return {
        "format": fmt, "isbn": "", "publisher": "", "category": "", "description": "", "price_net_pln": "",
        "release_date": "", "rights_text": False, "rights_assets": False, "ai_text": False,
        "ai_cover": False, "ai_disclosure": "", "ai_disclosure_approved": False,
        "gutter_mm": 15, "spine_text_min_mm": 7, "blank_pages": 0,
        "submission_status": "draft", "product_url": "",
    }


def update_metadata(project, changes):
    metadata = project["empik"]
    previous_disclosure = (metadata["ai_text"], metadata["ai_cover"], metadata["ai_disclosure"])
    previously_approved = metadata["ai_disclosure_approved"]
    for key in PUBLICATION_FIELDS.intersection(changes):
        value = changes[key]
        if key == "format":
            if value not in FORMATS:
                raise ValueError("Wybierz format A5 lub B5.")
        elif key == "isbn":
            value = normalize_isbn(value)[:50]
        elif key in {"rights_text", "rights_assets", "ai_text", "ai_cover", "ai_disclosure_approved"}:
            value = value is True
        elif key in {"gutter_mm", "spine_text_min_mm", "blank_pages"}:
            value = float(value)
            maximum = {"gutter_mm": 60, "spine_text_min_mm": 50, "blank_pages": 620}[key]
            minimum = 5 if key == "gutter_mm" else 0
            if not minimum <= value <= maximum or (key == "blank_pages" and not value.is_integer()):
                raise ValueError(f"Wartość pola {key} musi mieścić się w zakresie {minimum}–{maximum}.")
            value = int(value) if key == "blank_pages" else round(value, 3)
        elif key == "submission_status":
            if value not in SUBMISSION:
                raise ValueError("Wybierz status zgłoszenia.")
        elif key == "product_url":
            value = str(value).strip()
            if value:
                parts = urlsplit(value)
                if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or len(value) > 1600:
                    raise ValueError("Wpisz poprawny adres produktu HTTP lub HTTPS.")
        elif key == "price_net_pln":
            value = net_price(value) or str(value or "")[:30]
        else:
            value = str(value or "")[:12000]
        metadata[key] = value
    current_disclosure = (metadata["ai_text"], metadata["ai_cover"], metadata["ai_disclosure"])
    if previous_disclosure != current_disclosure and (previously_approved or "ai_disclosure_approved" not in changes):
        metadata["ai_disclosure_approved"] = False
    sync_settings(project)


def sync_settings(project):
    width, height = FORMATS[project["empik"]["format"]]
    project["settings"].update({
        "width": width / 25.4, "height": height / 25.4, "paper": "creamy70", "ink": "bw", "bleed": True,
        "market": "Empik Selfpublishing", "direction": "ltr", "binding": "paperback",
    })


def finding(severity, location, detail, suggestion="", *, field=None, part=None, page=None, code=None):
    target = {"tab": {"interior": "interior", "cover": "cover"}.get(part, "publication")}
    if field:
        target["field"] = field
    if part:
        target["part"] = part
    if page:
        target["page"] = page
    result = {"severity": severity, "where": location, "location": location, "detail": detail,
              "suggestion": suggestion, "target": target}
    if code:
        result["code"] = code
    if field:
        result["field"] = field
    if page:
        result["page"] = page
    return result


def net_price(value):
    try:
        price = Decimal(str(value).strip().replace(",", "."))
        if price.is_finite() and Decimal(".01") <= price <= Decimal("999999.99") and price == price.quantize(Decimal(".01")):
            return f"{price:.2f}"
    except InvalidOperation:
        pass
    return ""


def has_ai_interior(project):
    return any(item.get("source") == "ai" or any(block.get("source") == "ai" for block in item["blocks"])
               or any(doc.get("asset_source") == "ai" for doc in item.get("casefile", {}).get("documents", []))
               for item in project["items"])


def metadata_checks(project):
    metadata = project["empik"]
    issues = []
    for field, label, value in (
        ("title", "tytuł", project["title"]), ("author", "autora", project["author"]),
        ("category", "kategorię", metadata["category"]), ("description", "opis książki", metadata["description"]),
        ("price_net_pln", "cenę netto w PLN", net_price(metadata["price_net_pln"])),
    ):
        if not str(value).strip():
            issues.append(finding("error", "Dane publikacji", f"Uzupełnij {label}.", field=field, code="metadata_required"))
    if project.get("investigation", {}).get("press_mode") and not str(metadata.get("publisher", "")).strip():
        issues.append(finding("error", "Dane publikacji", "Uzupełnij wydawcę.", field="publisher", code="metadata_required"))
    if not valid_isbn(metadata["isbn"]):
        issues.append(finding("error", "Dane publikacji", "ISBN musi mieć 13 cyfr i poprawną cyfrę kontrolną.",
                              "Wpisz ISBN tego wydania papierowego.", field="isbn", code="isbn_invalid"))
    else:
        issues.append(finding("pass", "Dane publikacji", "Cyfra kontrolna ISBN-13 jest poprawna.", field="isbn", code="isbn_valid"))
    if metadata["release_date"]:
        try:
            date.fromisoformat(metadata["release_date"])
        except ValueError:
            issues.append(finding("error", "Dane publikacji", "Wybierz poprawną datę premiery.", field="release_date", code="release_date"))
    for field, description in (("rights_text", "tekstu"), ("rights_assets", "materiałów i okładki")):
        if not metadata[field]:
            issues.append(finding("error", "Prawa", f"Potwierdź prawa do {description}.", field=field, code="rights_required"))
    known_text = has_ai_interior(project)
    known_cover = project["cover"].get("image_source") == "ai" and project["cover"].get("image")
    for field, known in (("ai_text", known_text), ("ai_cover", known_cover)):
        if known and not metadata[field]:
            issues.append(finding("error", "Informacja o AI", "Studio wykryło użycie AI w materiałach tego wydania.",
                                  "Zaznacz właściwe pole i zatwierdź informację w opisie.", field=field, code="ai_detected"))
    if metadata["ai_text"] or metadata["ai_cover"]:
        if not metadata["ai_disclosure"].strip() or not metadata["ai_disclosure_approved"]:
            issues.append(finding("error", "Informacja o AI", "Informacja o AI w opisie wymaga uzupełnienia i zatwierdzenia.",
                                  field="ai_disclosure", code="disclosure_required"))
        else:
            issues.append(finding("pass", "Informacja o AI", "Zatwierdzona informacja o AI zostanie dodana do opisu.",
                                  field="ai_disclosure", code="disclosure_confirmed"))
    issues.append(finding("manual", "Panel Autora", "Potwierdź przydzielenie ISBN temu wydaniu oraz prawa do użytych materiałów.",
                          "Sprawdź dane w Panelu Autora i obejrzyj próbę przed zatwierdzeniem druku.", code="manual_author"))
    return issues


def metadata_text(project, *, proof=False):
    item = project["empik"]
    description = item["description"].strip()
    if (item["ai_disclosure_approved"] or proof) and (item["ai_text"] or item["ai_cover"]):
        disclosure = item["ai_disclosure"].strip()
        if disclosure and disclosure not in description:
            description += "\n\n" + disclosure
    locale = "Polski (PL)" if project["language"] == "pl" else "English (EN)"
    price = net_price(item["price_net_pln"])
    return "\n".join((
        f"Tytuł: {project['title']}", f"Podtytuł: {project['cover'].get('subtitle', '')}",
        f"Autor: {project['author']}", f"Wydawca: {item.get('publisher', '')}", f"Język: {locale}",
        f"Kategoria: {item['category']}", f"ISBN: {item['isbn']}",
        f"Sugerowana cena netto: {price} PLN" if price else "Sugerowana cena netto:",
        f"Preferowana data premiery: {item['release_date']}", "", "Opis:", description, "",
    ))


def referenced_assets(project, include_cover=True, include_alternate=False):
    assets = {project.get("cover", {}).get("image")} if include_cover else set()
    if include_cover and include_alternate:
        assets.add(project.get("cover_alternate", {}).get("image"))
    for item in project["items"]:
        assets.update(block.get("asset") or block.get("file") for block in item["blocks"] if block["type"] == "image")
        assets.update(doc.get("asset") for doc in item.get("casefile", {}).get("documents", []))
    return sorted(name for name in assets if name and Path(name).name == name)


def asset_stamps(project, directory):
    stamps = []
    for name in referenced_assets(project):
        candidate = directory / name
        if candidate.is_file() and candidate.resolve().parent == directory.resolve():
            stats = candidate.stat()
            stamps.append((name, stats.st_size, stats.st_mtime_ns))
        else:
            stamps.append((name, None))
    return stamps


def copy_assets(project, source, destination, include_cover=True):
    for name in referenced_assets(project, include_cover, include_alternate=True):
        file = source / name
        if file.is_file() and file.resolve().parent == source.resolve():
            destination.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, destination / name)


def dimensions(fmt, pages):
    layout = empik_layout.dimensions(fmt, pages)
    return {
        "trim_mm": [layout["trim_width_mm"], layout["trim_height_mm"]],
        "interior_mm": [layout["interior_width_mm"], layout["interior_height_mm"]],
        "cover_mm": [layout["cover_width_mm"], layout["cover_height_mm"]],
        "bleed_mm": layout["bleed_mm"],
    }


def enrich_check(check):
    where = check.get("where") or check.get("location") or "Pakiet Empik"
    part = "interior" if where.startswith("srodek") else "cover" if where.startswith("okladka") else None
    field = check.get("field")
    location = check.get("location", "")
    if location.startswith("cover."):
        field = field or location.partition(".")[2]
    if location == "empik.isbn":
        where, part, field = "Dane publikacji", None, "isbn"
    normalized = finding(check["severity"], where, check["detail"], check.get("suggestion", ""),
                         field=field, part=part, page=check.get("page"), code=check.get("code"))
    return normalized | check


def blocking(issues):
    return any(issue["severity"] == "error" for issue in issues)


class Packages:
    def __init__(self, studio, digest):
        self.studio = studio
        self.digest = digest

    def directory(self, project_id):
        return self.studio.projects.directory(project_id) / "empik"

    def fingerprint(self, project):
        fields = {key: project[key] for key in ("profile", "language", "title", "author", "plan", "items", "settings", "cover")}
        fields["interior_format"] = 2
        if project.get("investigation"):
            fields["investigation"] = project["investigation"]
            fields["case_publication_issues"] = self.studio.case_publication_issues(project)
        if project.get("text_blocks"):
            fields["text_blocks"] = project["text_blocks"]
        if project.get("page_layouts"):
            fields["page_layouts"] = project["page_layouts"]
        fields["empik"] = {key: value for key, value in project["empik"].items() if key not in SESSION_FIELDS}
        asset_dir = self.studio.projects.assets(project["id"])
        return self.digest([fields, asset_stamps(project, asset_dir)])

    def initial_report(self, project, summary):
        pages = summary["pages"]
        fmt = project["empik"]["format"]
        issues = metadata_checks(project)
        issues.extend(enrich_check(entry) for entry in self.studio.case_publication_issues(project))
        issues.extend(enrich_check(entry | {"where": "srodek.pdf"}) for entry in summary["issues"]
                      if entry.get("location") != "empik.isbn")
        if not 30 <= pages <= 650:
            issues.append(finding("error", "srodek.pdf", f"Środek ma {pages} stron. Profil Empik wymaga 30–650 stron.",
                                  "Zmień treść, skład lub liczbę pustych stron.", part="interior", code="page_count"))
        if not project["items"]:
            issues.append(finding("error", "srodek.pdf", "W wydaniu brakuje treści.",
                                  "Dodaj elementy we wnętrzu.", part="interior", code="empty"))
        return {"format": fmt, "pages": pages, "spine_mm": float(empik_layout.spine_mm(pages)),
                "dimensions": dimensions(fmt, pages),
                "metadata_text": metadata_text(project, proof=bool(project.get("investigation", {}).get("press_mode"))),
                "issues": issues}

    def report(self, project):
        self.require_empik(project)
        directory = self.directory(project["id"])
        fingerprint = self.fingerprint(project)
        saved = read_json(directory / "manifest.json", {})
        if saved.get("fingerprint") == fingerprint:
            return self.visible(saved)
        failed = read_json(directory / "checks.json", {})
        if failed.get("fingerprint") == fingerprint:
            return self.visible(failed)
        _, summary = self.studio.render(project, "interior")
        report = self.initial_report(project, summary)
        report["status"] = "stale" if saved else "blocked" if blocking(report["issues"]) else "none"
        report["files"] = []
        if saved:
            report["at"] = saved["at"]
            report["previous_pages"] = saved["pages"]
        return self.visible(report)

    def build(self, project):
        self.require_empik(project)
        fingerprint = self.fingerprint(project)
        directory = self.directory(project["id"])
        interior, summary = self.studio.render(project, "interior")
        report = self.initial_report(project, summary)
        report.update(status="blocked", files=[], fingerprint=fingerprint, at=timestamp())
        if blocking(report["issues"]):
            return self.save_failure(directory, report)

        cover, cover_summary = self.studio.render(project, "cover")
        report["issues"].extend(enrich_check(entry | {"where": "okladka.pdf"}) for entry in cover_summary["issues"])
        try:
            front = empik_layout.front_jpg(cover, project, report["pages"])
        except ValueError as error:
            report["issues"].append(finding("error", "okladka.jpg", str(error),
                                            "Sprawdź grafikę i parametry okładki.", part="cover", code="front_render"))
            return self.save_failure(directory, report)
        files = dict(zip(PACKAGE_FILES, (interior, cover, front, report["metadata_text"].encode("utf-8-sig"))))
        checks = empik_preflight.verify_empik(
            interior, cover, front, trim_mm=tuple(report["dimensions"]["trim_mm"]),
            spine_mm=report["spine_mm"], pages=report["pages"], isbn=project["empik"]["isbn"],
            editorial_page=summary.get("editorial_page", 2), barcode_mm=cover_summary.get("barcode_mm"),
            metadata=files["dane-publikacji.txt"],
        )
        report["issues"].extend(map(enrich_check, checks))
        if blocking(report["issues"]):
            return self.save_failure(directory, report)

        package = BytesIO()
        with ZipFile(package, "w", compression=ZIP_DEFLATED) as archive:
            for name, blob in files.items():
                archive.writestr(name, blob)
        files[ZIP_FILE] = package.getvalue()
        with self.studio.projects.lock:
            current = self.studio.projects.get(project["id"])
            if self.fingerprint(current) != fingerprint:
                raise ValueError("Wydanie zmieniło się podczas przygotowania pakietu. Uruchom sprawdzenie ponownie.")
            version = token()
            target = directory / version
            target.mkdir(parents=True)
            for name, blob in files.items():
                (target / name).write_bytes(blob)
            report.update(fingerprint=fingerprint, version=version, status="current", at=timestamp(), files=[
                {"name": name, "size": len(blob), "sha256": hashlib.sha256(blob).hexdigest()}
                for name, blob in files.items()
            ])
            write_json(directory / "manifest.json", report)
        return self.visible(report)

    def save_failure(self, directory, report):
        write_json(directory / "checks.json", report)
        return self.visible(report)

    def download(self, project, filename):
        self.require_empik(project)
        if filename not in (*PACKAGE_FILES, ZIP_FILE):
            raise LookupError("Nie ma takiego pliku w pakiecie Empik.")
        manifest = read_json(self.directory(project["id"]) / "manifest.json", {})
        if manifest.get("fingerprint") != self.fingerprint(project):
            raise ValueError("Pakiet wymaga ponownego przygotowania dla bieżącej wersji wydania.")
        path = self.directory(project["id"]) / manifest["version"] / filename
        try:
            blob = path.read_bytes()
        except FileNotFoundError:
            raise ValueError("Brakuje pliku pakietu. Przygotuj pakiet ponownie.") from None
        entry = next((entry for entry in manifest["files"] if entry["name"] == filename), None)
        if not entry or hashlib.sha256(blob).hexdigest() != entry["sha256"]:
            raise ValueError("Plik pakietu zmienił się na dysku. Przygotuj pakiet ponownie.")
        return blob

    @staticmethod
    def require_empik(project):
        if not is_empik(project):
            raise ValueError("Otwórz wydanie Empik.")

    @staticmethod
    def visible(report):
        return {key: value for key, value in report.items() if key not in {"fingerprint", "version"}} | {
            "checks": report["issues"],
        }
