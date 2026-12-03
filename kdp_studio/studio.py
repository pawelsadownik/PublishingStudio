import copy
import hashlib
import json
import re
import threading
from functools import lru_cache

from . import editorial, empik, empik_layout, layout, mystery, mystery_samples
from .providers import ProviderError, ProviderRegistry
from .store import DATA, ROOT, Projects, timestamp, token


CONTENT_FIELDS = ("profile", "language", "title", "author", "brief", "plan", "items", "settings")
COVER_FIELDS = {
    "subtitle", "back", "spine", "background", "foreground", "font", "title_size",
    "body_size", "author_size", "image", "zoom", "x", "y", "style", "show_spine", "accent",
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def editorial_fields(project, keys):
    content = {key: project[key] for key in keys}
    content["plan"] = [{key: value for key, value in chapter.items() if key != "list_heading"}
                       for chapter in project["plan"]]
    return content


def brief_key(project):
    fields = editorial_fields(project, ("profile", "language", "title", "brief", "plan", "settings"))
    if mystery.active(project):
        fields["investigation"] = project["investigation"]
    return digest(fields)


def item_key(project, item):
    fields = [project["profile"], project["language"], item]
    if "casefile" in item:
        fields.append(mystery.reader_extras(project, item))
    return digest(fields)


def volume_key(project):
    data = editorial_fields(project, CONTENT_FIELDS)
    if project.get("text_blocks"):
        data["text_blocks"] = project["text_blocks"]
    if mystery.active(project):
        data["investigation"] = project["investigation"]
    return digest(data)


def page_anchor(value):
    return isinstance(value, str) and (value in {"title", "editorial", "chapter:*", "key_intro", "closing"} or re.fullmatch(
        r"(chapter|item|practice|question|evidence|extra|hint(?:-[2-8])?|key):[a-zA-Z0-9_-]{1,80}", value
    ))


def normalize_text_blocks(blocks):
    if not isinstance(blocks, list) or len(blocks) > 400:
        raise ValueError("Projekt może zawierać do 400 dodatkowych bloków.")
    normalized = []
    seen = set()
    for block in blocks:
        identifier, target = block["id"], block["target"]
        if not re.fullmatch(r"[a-z0-9-]{8,36}", identifier) or identifier in seen:
            raise ValueError("Nieprawidłowy identyfikator bloku.")
        if not page_anchor(target):
            raise ValueError("Wybierz miejsce bloku w książce.")
        text = str(block.get("text") or "").strip()
        if not text or len(text) > 2000 or block["style"] not in {"heading", "body"} or block["position"] not in {"before", "after"}:
            raise ValueError("Uzupełnij treść, styl i pozycję bloku. Limit tekstu to 2000 znaków.")
        seen.add(identifier)
        normalized.append({**{key: block[key] for key in ("id", "target", "style", "position")}, "text": text})
    return normalized


def normalize_page_layout(layout):
    if not isinstance(layout, dict):
        raise ValueError("Nieprawidłowy układ strony.")
    order, align = layout.get("order", []), layout.get("align", {})
    if not isinstance(order, list) or not isinstance(align, dict) or max(len(order), len(align)) > 1000:
        raise ValueError("Nieprawidłowy układ strony.")
    if any(not isinstance(key, str) or not re.fullmatch(r"(?:body:\d+|custom:[a-z0-9-]{8,36})", key)
           for key in [*order, *align]) or any(value not in ("left", "center", "right") for value in align.values()):
        raise ValueError("Nieprawidłowe położenie elementu na stronie.")
    return {"order": list(dict.fromkeys(order)), "align": align}


def publication_key(project):
    fields = [volume_key(project), project["cover"], project["template"]]
    headings = {chapter["id"]: chapter["list_heading"] for chapter in project["plan"] if chapter.get("list_heading")}
    if headings:
        fields.append(headings)
    if project.get("page_layouts"):
        fields.append(project["page_layouts"])
    return digest(fields)


def report(issues, version, source):
    return {"issues": issues, "version": version, "source": source, "at": timestamp()}


def has_errors(issues):
    return any(issue.get("severity") in {"error", "blocker", "critical"} for issue in issues)


def issue(location, detail, suggestion, severity="error"):
    return dict(location=location, detail=detail, suggestion=suggestion, severity=severity)


def find_item(project, item_id):
    for item in project["items"]:
        if item["id"] == item_id:
            return item
    raise LookupError("Element nie istnieje.")


def slots_in_chapter(project, chapter_id):
    slots = {}
    for fallback, item in enumerate(item for item in project["items"] if item["chapter"] == chapter_id):
        suffix = re.fullmatch(re.escape(chapter_id) + r"-(\d+)", item["id"])
        slots[item["id"]] = item.get("slot", int(suffix[1]) - 1 if suffix else fallback)
    return slots


def check_settings(settings):
    for key in ("width", "height"):
        settings[key] = round(float(settings[key]), 3)
        if not 4 <= settings[key] <= 12:
            raise ValueError("Format musi mieścić się w zakresie 4–12 cali.")
    pages = float(settings["pages"])
    if not pages.is_integer() or not 24 <= pages <= 828:
        raise ValueError("Podaj całkowitą liczbę stron od 24 do 828.")
    settings["pages"] = int(pages)
    if settings["paper"] not in {"white", "cream", "groundwood"} or settings["ink"] not in {"bw", "standard", "premium"}:
        raise ValueError("Wybierz obsługiwany papier i druk.")


class Studio:
    def __init__(self):
        self.projects = Projects(DATA / "projects")
        self.providers = ProviderRegistry(DATA / "ai")
        self.empik = empik.Packages(self, digest)
        self.workers = {}
        self.job_lock = threading.RLock()
        for entry in self.projects.list():
            project = self.projects.get(entry["id"])
            if project["job"].get("state") in {"running", "pausing"}:
                project["job"]["state"] = "paused"
                self.projects.save(project)

    def public(self, project):
        public = self.projects.public(project)
        if project["profile"] == "mystery" and not mystery.active(project):
            public["items"] = [{**item, "blocks": editorial.mystery_reader_blocks(item["blocks"])}
                               for item in project["items"]]
        public["channel"] = project.get("channel", "kdp")
        if project.get("source_id"):
            try:
                self.projects.get(project["source_id"])
                public["source_available"] = True
            except LookupError:
                public["source_available"] = False
        public["brief_current"] = project["preaudit"].get("version") == brief_key(project)
        public["brief_accepted"] = project["brief_accepted"] == brief_key(project)
        public["volume_current"] = project["volume_audit"].get("version") == volume_key(project)
        public["ready"] = project["ready"] == publication_key(project)
        public["item_states"] = {
            item["id"]: {
                "current": project["item_audits"].get(item["id"], {}).get("version") == item_key(project, item),
                "approved": self.case_approved(project, item) if "casefile" in item else
                            project["approvals"].get(item["id"]) == item_key(project, item),
            } for item in project["items"]
        }
        if mystery.active(project):
            sample = mystery.sample_items(project)
            public["sample_checks"] = {**mystery.measured_time(project, sample, item_key),
                                       "approved": sum(public["item_states"][item["id"]]["approved"] for item in sample)}
        return public

    def create(self, data):
        profile = data.get("profile")
        if profile not in editorial.PROFILES:
            raise ValueError("Wybierz profil książki.")
        structured = profile == "mystery" and (data.get("workflow") == "investigation"
                     or data.get("workflow") != "legacy" and not (data.get("demo") or data.get("seed")))
        language = data.get("language", "pl" if structured else "en")
        if language not in {"en", "pl"}:
            raise ValueError("Wybierz język książki.")
        default_title = mystery.TITLES[language][0] if structured else None
        project = editorial.new_project(profile, language, data.get("title") or default_title)
        if data.get("idea"):
            project["brief"]["goal"] = str(data["idea"])[:6000]
        en = project["language"] == "en"
        descriptions = {
            "mystery": ("24 cases to solve", "24 sprawy do rozwiązania"),
            "coding": ("Think in steps", "Myśl krok po kroku"),
            "adhd": ("A workbook for everyday routines", "Ćwiczenia na co dzień"),
        }
        palettes = {"mystery": ("#24212B", "#FAE2B9"), "coding": ("#103C62", "#F8EABD"), "adhd": ("#154B39", "#FEF0CE")}
        bg, fg = palettes[profile]
        project.update(id=token(), channel="kdp", demo=bool(data.get("demo")), ready="", history=[], approvals={},
                       item_audits={}, proposals={}, preaudit={}, brief_accepted="", volume_audit={},
                       template=layout.default_template(profile), job={})
        project["cover"] = {
            "subtitle": str(data.get("subtitle") or "").strip()[:300] or descriptions[profile][0 if en else 1],
            "back": "", "spine": "",
            "background": bg, "foreground": fg, "font": "serif" if profile == "mystery" else "sans",
            "title_size": 32, "body_size": 13, "author_size": 14, "image": "", "zoom": 1,
            "x": 0, "y": 0, "style": profile,
        }
        if structured:
            return self.create_investigation(project, data)
        if project["demo"] and data.get("seed", True):
            project["author"] = "Publishing Studio"
            summary = editorial.PROFILES[profile]["description"]
            project["cover"]["back"] = summary[project["language"]]
            project["items"] = editorial.seed_demo(project)
            for chapter in project["plan"]:
                slots = slots_in_chapter(project, chapter["id"])
                for item in project["items"]:
                    if item["id"] in slots:
                        item["slot"] = slots[item["id"]]
            project["preaudit"] = report(editorial.brief_audit(project), brief_key(project), "demo")
            project["brief_accepted"] = brief_key(project)
            for item in project["items"]:
                project["item_audits"][item["id"]] = report(editorial.item_audit(project, item), item_key(project, item), "demo")
            project["volume_audit"] = report(editorial.volume_audit(project), volume_key(project), "demo")
        return self.projects.save(project)

    def create_investigation(self, project, data):
        project["demo"] = False
        project["investigation"] = mystery.parameters(data) | {"stage": "sample"}
        mystery.update_plan(project)
        defaults = {key: mystery.label(project, pair) for key, pair in mystery.DEFAULT_BRIEF.items()}
        project["brief"] = defaults | {key: str(data.get(field) or defaults[key])[:limit]
                                      for key, field, limit in (("goal", "idea", 6000), ("audience", "audience", 220),
                                                                 ("tone", "tone", 220))}
        project["author"] = str(data.get("author") or "")[:220]
        project["cover"].update(style="casefile", background="#211433", foreground="#fff1d4", accent="#b7fc64",
                                title_size=76, body_size=18, author_size=11, font="sans",
                                subtitle=str(data.get("subtitle") or mystery.TITLES[project["language"]][1])[:300])
        project["cover_alternate"] = {key: project["cover"][key] for key in ("style", "background", "foreground", "accent",
                                      "title_size", "body_size", "author_size", "font", "image", "zoom", "x", "y")}
        project["cover_alternate"].update(background="#160f2b", accent="#d0ff72", x=.18)
        project["items"] = mystery_samples.seed(project)
        for item in project["items"]:
            item["id"] = token()
        for variant, cover_settings in (("a", project["cover"]), ("b", project["cover_alternate"])):
            bundled = ROOT / "kdp_studio" / "artwork"
            artwork = next((bundled / f"casefile-{variant}.{ext}" for ext in ("png", "jpg", "webp")
                            if (bundled / f"casefile-{variant}.{ext}").is_file()), None)
            if artwork:
                directory = self.projects.assets(project["id"])
                directory.mkdir(parents=True, exist_ok=True)
                (directory / artwork.name).write_bytes(artwork.read_bytes())
                cover_settings.update(image=artwork.name, image_source="ai")
        return self.projects.save(project)

    def derive_investigation(self, project_id, data):
        source = self.projects.get(project_id)
        if source["profile"] != "mystery":
            raise ValueError("Próbkę śledczą można utworzyć z projektu Murder Mystery.")
        old_goal = editorial.PROFILES["mystery"]["description"][source["language"]]
        goal = source["brief"].get("goal")
        return self.create({
            "profile": "mystery", "workflow": "investigation", "language": source["language"],
            "title": source["title"], "subtitle": source["cover"].get("subtitle"),
            "author": source.get("author"), "audience": source["brief"].get("audience"),
            "tone": source["brief"].get("tone"), "idea": goal if goal != old_goal else None,
            "target": data.get("target", max(2, min(60, sum(chapter["count"] for chapter in source["plan"])))),
        })

    def promote_investigation(self, project_id):
        def mutate(project):
            if not mystery.active(project) or project["investigation"]["stage"] != "sample":
                raise ValueError("Projekt nie jest próbką śledczą.")
            sample = mystery.sample_items(project)
            if (len(sample) != mystery.SAMPLE_SIZE or any(not self.case_approved(project, item) for item in sample)
                    or sample[1]["mechanic"] == sample[2]["mechanic"]):
                raise ValueError("Zatwierdź wszystkie trzy sprawy po audycie AI. Sprawy 01 i 02 muszą mieć różne mechaniki.")
            if not set(item["mechanic"] for item in sample[1:]) <= set(project["investigation"]["mechanisms"]):
                raise ValueError("Uwzględnij mechaniki spraw 01 i 02 w planie tomu.")
            self.projects.history(project)
            project["investigation"]["stage"] = "volume"
            mystery.update_plan(project)
            project.update(brief_accepted="", preaudit={}, volume_audit={}, ready="")
        return self.projects.change(project_id, mutate)

    def case_approved(self, project, item):
        audit = project["item_audits"].get(item["id"], {})
        version = item_key(project, item)
        return (audit.get("version") == version and audit.get("independent") is True
                and not has_errors(audit.get("issues", [])) and project["approvals"].get(item["id"]) == version)

    def case_publication_issues(self, project):
        if not mystery.active(project):
            return []
        if project["investigation"]["stage"] == "sample":
            return [issue("Próbka", "To wydanie próbne. Pliki próby są dostępne w Materiałach oferty.",
                          "Po sprawdzeniu próbki przejdź do pełnego tomu.")]
        cases = mystery.items(project)
        if len(cases) != project["investigation"]["target"] + 1 or any(not self.case_approved(project, item) for item in cases):
            return [issue("Redakcja spraw", "Tom wymaga kompletu spraw z zatwierdzonymi audytami.",
                          "Dokończ sprawy i sprawdź akta w edytorze.")]
        if project["investigation"].get("press_mode"):
            review = project.get("press_review", {})
            volume = project.get("volume_audit", {})
            if (not review.get("plan_note") or volume.get("source") != "agy" or volume.get("version") != volume_key(project)
                    or has_errors(volume.get("issues", []))
                    or any(project["item_audits"][item["id"]]["source"] != "agy" for item in cases)):
                return [issue("Konsultacja tomu", "Wydanie wymaga aktualnego audytu całego tomu i spraw przez AGY.",
                              "Sprawdź raporty redakcyjne i uruchom audyt po zmianach.")]
        return []

    def trash_project(self, project_id):
        with self.job_lock:
            if project_id in self.workers:
                raise ValueError("Przerwij generowanie przed przeniesieniem projektu do Kosza.")
            return self.projects.set_deleted(project_id, True)

    def create_empik(self, source_id, data):
        source = self.projects.get(source_id)
        if empik.is_empik(source):
            raise ValueError("Utwórz wydanie Empik z projektu źródłowego.")
        language = data.get("language", source["language"])
        if language not in {"en", "pl"}:
            raise ValueError("Wybierz polski lub angielski.")
        if mystery.active(source) and language != source["language"]:
            raise ValueError("Wydanie Empik przejmuje język zapisanych akt.")
        project = copy.deepcopy(source)
        project.update(id=token(), source_id=source_id, channel="empik", language=language, ready="",
                       history=[], proposals={}, preaudit={}, brief_accepted="", volume_audit={}, job={},
                       template={}, empik=empik.empik_defaults(source["profile"], data.get("format")))
        if not mystery.active(source):
            project["settings"]["pages"] = editorial.PROFILES[source["profile"]]["pages"]
        reuse_cover = data.get("reuse_cover", True) is not False
        empik.copy_assets(project, self.projects.assets(source_id), self.projects.assets(project["id"]), reuse_cover)
        if not reuse_cover:
            project["cover"].update(image="", image_source="", zoom=1, x=0, y=0)
            if "cover_alternate" in project:
                project["cover_alternate"].update(image="", image_source="", zoom=1, x=0, y=0)
        project["empik"]["ai_text"] = empik.has_ai_interior(project)
        project["empik"]["ai_cover"] = bool(project["cover"].get("image") and project["cover"].get("image_source") == "ai")
        project["empik"]["description"] = str(project["cover"].get("back") or "")
        empik.sync_settings(project)
        return self.projects.save(project)

    def empik_editions(self, source_id):
        self.projects.get(source_id)
        return [project for project in self.projects.list() if project.get("source_id") == source_id]

    def patch(self, project_id, data):
        def mutate(project):
            if set(data) != {"playtest"}:
                self.projects.history(project)
            if "investigation" in data and mystery.active(project):
                edits = mystery.parameters(project["investigation"] | data["investigation"])
                if any(item["slot"] > edits["target"] for item in mystery.items(project)):
                    raise ValueError("W tomie są już sprawy poza nowym zakresem.")
                project["investigation"].update(edits)
                mystery.update_plan(project)
            if "playtest" in data and mystery.active(project):
                test = data["playtest"]
                item = find_item(project, test["item"])
                minutes = test["minutes"]
                if type(minutes) not in {int, float} or not 1 <= minutes <= 240:
                    raise ValueError("Wpisz zmierzony czas od 1 do 240 minut.")
                project.setdefault("playtests", {})[item["id"]] = {
                    "minutes": minutes, "version": item_key(project, item), "note": str(test.get("note", ""))[:1000]}
            if "text_blocks" in data:
                project["text_blocks"] = normalize_text_blocks(data["text_blocks"])
            if "page_layout" in data:
                layout = data["page_layout"]
                normalized = normalize_page_layout(layout)
                anchor = layout.get("anchor", "")
                if not page_anchor(anchor) or anchor == "chapter:*":
                    raise ValueError("Wybierz konkretną stronę książki.")
                project.setdefault("page_layouts", {})
                if normalized["order"] or normalized["align"]:
                    project["page_layouts"][anchor] = normalized
                else:
                    project["page_layouts"].pop(anchor, None)
            for key in ("title", "author"):
                if key in data:
                    project[key] = str(data[key])[:220]
            if "language" in data:
                if data["language"] not in {"en", "pl"}:
                    raise ValueError("Wybierz język projektu.")
                project["language"] = data["language"]
                if mystery.active(project):
                    mystery.update_plan(project)
            if "settings" in data:
                if empik.is_empik(project):
                    pages = float(data["settings"].get("pages", project["settings"]["pages"]))
                    if not pages.is_integer() or not 30 <= pages <= 650:
                        raise ValueError("Podaj całkowitą planowaną liczbę stron od 30 do 650.")
                    project["settings"]["pages"] = int(pages)
                else:
                    eligible = ("width", "height", "pages", "paper", "ink", "bleed")
                    project["settings"].update({key: data["settings"][key] for key in eligible if key in data["settings"]})
                    check_settings(project["settings"])
            if "empik" in data:
                self.empik.require_empik(project)
                empik.update_metadata(project, data["empik"])
            if "brief" in data:
                for key in ("audience", "goal", "tone", "constraints"):
                    if key in data["brief"]:
                        project["brief"][key] = str(data["brief"][key])[:6000]
            if "plan" in data and not mystery.active(project):
                chapter_ids = [chapter["id"] for chapter in data["plan"]]
                if not chapter_ids or len(chapter_ids) > 40 or len(set(chapter_ids)) != len(chapter_ids):
                    raise ValueError("Plan musi zawierać od 1 do 40 różnych rozdziałów.")
                if not set(item["chapter"] for item in project["items"]).issubset(chapter_ids):
                    raise ValueError("Najpierw przenieś lub usuń elementy z usuwanego rozdziału.")
                project["plan"] = [{
                    "id": chapter["id"], "title": str(chapter["title"])[:220],
                    "count": max(1, min(80, int(chapter["count"]))),
                    "difficulty": max(1, min(5, int(chapter["difficulty"]))),
                    "focus": str(chapter["focus"])[:1500],
                    **({"list_heading": heading} if (heading := str(chapter.get("list_heading") or "").strip()[:100]) else {}),
                } for chapter in data["plan"]]
                if sum(chapter["count"] for chapter in project["plan"]) > 300:
                    raise ValueError("Plan może zawierać do 300 elementów.")
            if "cover" in data:
                fields = data["cover"]
                project["cover"].update({key: value for key, value in fields.items() if key in COVER_FIELDS})
                if "subtitle" in fields:
                    project["cover"]["subtitle"] = str(fields["subtitle"] or "").strip()[:300]
            if "cover_alternate" in data and mystery.active(project):
                project["cover_alternate"].update({key: value for key, value in data["cover_alternate"].items()
                                                    if key in COVER_FIELDS - {"subtitle", "back", "spine", "show_spine"}})
            if "item" in data:
                change = data["item"]
                item = find_item(project, change["id"])
                old_chapter = item["chapter"]
                for key in ("title", "difficulty", "chapter", "blocks", "answer", "hints", "mechanic", "model"):
                    if key in change:
                        item[key] = change[key]
                if "casefile" in item:
                    normalized = mystery.make_item(change.get("casefile", item["casefile"]), item["title"],
                                                   item["hints"], item["answer"], item["slot"], item["source"])
                    item.update({key: normalized[key] for key in ("casefile", "title", "hints", "answer",
                                                                   "difficulty", "mechanic", "chapter")})
                if item["chapter"] not in {chapter["id"] for chapter in project["plan"]}:
                    raise ValueError("Wybierz istniejący rozdział.")
                if old_chapter != item["chapter"]:
                    occupied = set(slots_in_chapter(project, item["chapter"]).values())
                    item["slot"] = next(index for index in range(len(occupied) + 1) if index not in occupied)
            if "move" in data:
                if mystery.active(project):
                    raise ValueError("Numer akt pozostaje przypisany do sprawy.")
                item = find_item(project, data["move"]["id"])
                position = project["items"].index(item)
                step = -1 if data["move"]["direction"] == "up" else 1
                new_position = min(len(project["items"]) - 1, max(0, position + step))
                project["items"].insert(new_position, project["items"].pop(position))
            if "delete" in data:
                item = find_item(project, data["delete"])
                if mystery.active(project) and item["slot"] < mystery.SAMPLE_SIZE:
                    raise ValueError("Sprawy próbki możesz edytować lub zastąpić propozycją.")
                project["items"].remove(item)
        return self.projects.change(project_id, mutate)

    def restore(self, project_id, version=None):
        def mutate(project):
            if not project["history"]:
                raise ValueError("Brak zapisanych wersji.")
            entry = next((entry for entry in project["history"] if entry["id"] == version), None)
            if version and not entry:
                raise LookupError("Nie ma tej wersji.")
            if version:
                self.projects.history(project)
            else:
                entry = project["history"].pop()
            snapshot = entry["snapshot"]
            project["text_blocks"] = snapshot.get("text_blocks", [])
            project["page_layouts"] = snapshot.get("page_layouts", {})
            if empik.is_empik(project) and "empik" in snapshot:
                metadata = project["empik"] | snapshot["empik"]
                project.update(snapshot)
                project["empik"] = metadata
            else:
                project.update(snapshot)
        return self.projects.change(project_id, mutate)

    def route(self, project, task):
        if project["demo"]:
            return {"provider_id": "demo", "model": None}
        return self.providers.selected(task)

    def provider(self, task, prompt, route):
        return self.providers.generate(task, prompt, provider_id=route["provider_id"], model=route["model"])

    def audit_item(self, project, item, route):
        if "casefile" in item:
            issues = mystery.checks(item)
            if route["provider_id"] == "demo":
                return report(issues, item_key(project, item), "demo")
            blind = mystery.parse_blind(self.provider("audit", mystery.blind_prompt(project, item), route), item)
            print_project = {**project, "items": [other for other in project["items"] if other["id"] != item["id"]] + [item]}
            _, inside = self.render(print_project, "interior")
            pages = {ref: page["book_page"] for page in inside["sections"] if page.get("item") == item["id"]
                     for ref in page.get("case_refs", [])}
            response = self.provider("audit", mystery.compare_prompt(project, item, blind, pages), route)
            comparison = editorial.parse_response(response)
            issues += mystery.compare_findings(comparison, item, pages) + mystery.blind_findings(item, blind, comparison)
            return report(issues, item_key(project, item), route["provider_id"]) | {"blind": blind, "independent": True}
        issues = editorial.item_audit(project, item)
        if route["provider_id"] != "demo":
            blind = None
            if project["profile"] == "mystery":
                blind = self.provider("audit", editorial.blind_prompt(project, item), route)
            response = self.provider("audit", editorial.item_audit_prompt(project, item, blind), route)
            issues += editorial.parse_audit(response)
        return report(issues, item_key(project, item), route["provider_id"])

    def audit(self, project_id, kind, item_id=None):
        project = self.projects.get(project_id)
        route = self.route(project, "audit")
        source = route["provider_id"]
        if kind == "brief":
            issues = mystery.brief_checks(project) if mystery.active(project) else editorial.brief_audit(project)
            if source != "demo":
                prompt = mystery.brief_prompt(project) if mystery.active(project) else editorial.preaudit_prompt(project)
                issues += editorial.parse_audit(self.provider("audit", prompt, route))
            value = report(issues, brief_key(project), source)
            return self.projects.change(project_id, lambda p: p.update(preaudit=value, ready=""))
        if kind == "item":
            value = self.audit_item(project, find_item(project, item_id), route)
            def mutate(p):
                if item_key(p, find_item(p, item_id)) != value["version"]:
                    raise ValueError("Sprawę zmieniono podczas audytu. Uruchom go ponownie na aktualnych aktach.")
                p["item_audits"][item_id] = value
                p["ready"] = ""
            return self.projects.change(project_id, mutate)
        if kind == "volume":
            structured = mystery.active(project)
            issues = mystery.volume_checks(project) if structured else editorial.volume_audit(project)
            if source != "demo" and not structured:
                issues += editorial.parse_audit(self.provider("audit", editorial.volume_audit_prompt(project), route))
            results = {
                item["id"]: self.audit_item(project, item, route) for item in project["items"] if not structured
                or project["item_audits"].get(item["id"], {}).get("version") != item_key(project, item)
                or not project["item_audits"].get(item["id"], {}).get("independent")
            }
            if structured and source != "demo":
                issues += editorial.parse_audit(self.provider("audit", mystery.variety_prompt(project), route))
            value = report(issues, volume_key(project), source)
            def mutate(p):
                if volume_key(p) != value["version"]:
                    raise ValueError("Tom zmieniono podczas audytu. Uruchom audyt ponownie.")
                p["volume_audit"] = value
                p["item_audits"].update(results)
                p["ready"] = ""
            return self.projects.change(project_id, mutate)
        raise ValueError("Wybierz zakres audytu.")

    def approve(self, project_id, kind, item_id=None):
        def mutate(project):
            if kind == "brief":
                key = brief_key(project)
                if project["preaudit"].get("version") != key or has_errors(project["preaudit"]["issues"]):
                    raise ValueError("Przeprowadź aktualny audyt briefu i rozwiąż błędy.")
                project["brief_accepted"] = key
            elif kind in {"item", "all"}:
                items = [find_item(project, item_id)] if kind == "item" else project["items"]
                for item in items:
                    key = item_key(project, item)
                    entry = project["item_audits"].get(item["id"], {})
                    if (entry.get("version") != key or has_errors(entry.get("issues", []))
                            or "casefile" in item and not entry.get("independent")):
                        raise ValueError(f"Wymagany aktualny audyt bez błędów: {item['title']}")
                project["approvals"].update({item["id"]: item_key(project, item) for item in items})
            elif kind == "publication":
                if empik.is_empik(project):
                    raise ValueError("Przygotuj pakiet Empik w zakładce Publikacja.")
                gates = self.preflight(project)
                if gates["blocks"]:
                    raise ValueError(gates["blocks"][0]["detail"])
                project["ready"] = publication_key(project)
            else:
                raise ValueError("Wybierz zakres zatwierdzenia.")
        return self.projects.change(project_id, mutate)

    def add_asset(self, project_id, blob, extension):
        self.projects.get(project_id)
        directory = self.projects.assets(project_id)
        directory.mkdir(parents=True, exist_ok=True)
        name = f"{token()}.{extension}"
        (directory / name).write_bytes(blob)
        return name

    def import_template(self, project_id, blob):
        if empik.is_empik(self.projects.get(project_id)):
            raise ValueError("Geometrię okładki Empik wyznacza format i liczba stron wnętrza.")
        name = self.add_asset(project_id, blob, "pdf")
        path = self.projects.assets(project_id) / name
        try:
            template = layout.inspect_template(path)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        template["file"] = name
        def mutate(project):
            self.projects.history(project)
            project["template"] = template
        return self.projects.change(project_id, mutate)

    def set_image(self, project_id, blob, apply=True, source="upload", *, variant="a"):
        from PIL import Image
        from io import BytesIO

        if apply:
            self.cover_for(self.projects.get(project_id), variant)
        try:
            with Image.open(BytesIO(blob)) as image:
                extension = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}.get(image.format)
                if not extension or image.width * image.height > 60_000_000:
                    raise ValueError("Wczytaj poprawny obraz PNG, JPEG lub WebP.")
                image.verify()
        except (OSError, SyntaxError, Image.DecompressionBombError) as error:
            raise ValueError("Wczytaj poprawny obraz PNG, JPEG lub WebP.") from error
        name = self.add_asset(project_id, blob, extension)
        if apply:
            def mutate(project):
                target = self.cover_for(project, variant)
                self.projects.history(project)
                target.update(image=name, image_source=source)
                if empik.is_empik(project) and variant == "a" and source == "ai":
                    project["empik"].update(ai_cover=True, ai_disclosure_approved=False)
            return self.projects.change(project_id, mutate)
        return name

    @staticmethod
    def cover_for(project, variant):
        if variant == "a":
            return project["cover"]
        if variant == "b" and mystery.active(project):
            return project["cover_alternate"]
        raise ValueError("Wybierz wariant okładki A lub B.")

    def swap_case_covers(self, project_id):
        def mutate(project):
            alternate = self.cover_for(project, "b")
            current = project["cover"]
            self.projects.history(project)
            project["cover_alternate"] = {key: current.get(key, "") for key in alternate}
            current.update(alternate)
            if empik.is_empik(project) and current.get("image_source") == "ai":
                project["empik"].update(ai_cover=True, ai_disclosure_approved=False)
        return self.projects.change(project_id, mutate)

    def generate_image(self, project_id, directions, *, nano_banana=False, variant="a"):
        project = self.projects.get(project_id)
        cover = self.cover_for(project, variant)
        if nano_banana:
            route = self.providers.antigravity_images()
        else:
            route = self.providers.selected("images") if empik.is_empik(project) else self.route(project, "images")
        if route["provider_id"] == "demo":
            from io import BytesIO
            from PIL import Image, ImageDraw
            image = Image.new("RGB", (3000, 3600), cover["background"])
            draw = ImageDraw.Draw(image)
            color = cover["foreground"]
            for offset in range(0, 520, 80):
                draw.arc((400 + offset, 1550 + offset, 2500 - offset, 3450 - offset), 110, 340, color, 12)
            out = BytesIO()
            image.save(out, format="PNG")
            return self.set_image(project_id, out.getvalue(), source="demo", variant=variant)
        if cover.get("style") == "casefile":
            text = (f"Original 2:3 portrait cover art layer in matte deep violet ({cover['background']}). "
                    f"Use one cream paper document with redaction bars and a single lime strip ({cover['accent']}) "
                    "physically pulled out of one line. Place the document strictly within 43–85% of the image height. "
                    "Use fine paper texture with a restrained shadow. Keep the top 42% and bottom 13% dark violet and empty. "
                    "Artwork only. No legible letters, digits, extra documents, titles, people, mockups or logos. "
                    f"Visual variations: {str(directions or '')[:2000]}.")
        else:
            text = (f"Create one original print cover illustration. Genre: {project['profile']}. "
                    f"Book title for context only: {project['title']}. Visual brief: {str(directions or '')[:2000]}. "
                    "Vertical 2:3 portrait composition. Artwork only, no words, lettering, barcode, logos, or mockup. "
                    "Leave the top third quiet for typography.")
        initial = cover.get("image")
        blob = self.provider("images", text, route)
        name = self.set_image(project_id, blob, apply=False)

        def mutate(current):
            target = self.cover_for(current, variant)
            if target.get("image") != initial:
                raise ValueError("Ilustracja okładki zmieniła się podczas generowania. Ponów generowanie.")
            self.projects.history(current)
            target.update(image=name, image_source="ai")
            if empik.is_empik(current) and variant == "a":
                current["empik"].update(ai_cover=True, ai_disclosure_approved=False)
        try:
            return self.projects.change(project_id, mutate)
        except Exception:
            (self.projects.assets(project_id) / name).unlink(missing_ok=True)
            raise

    def generate_illustration(self, project_id, item_id, directions, *, document=None):
        from io import BytesIO
        from PIL import Image, ImageOps

        project = self.projects.get(project_id)
        item = find_item(project, item_id)
        initial = item_key(project, item)
        prompt = (
            f"Create one editorial illustration for the interior of a printed {project['profile']} book. "
            f"Book: {project['title']}. Section: {item['title']}. Brief: {str(directions or '')[:2000]}. "
            "Black ink on solid white paper, strong clean contours, high contrast, minimal shading. "
            "Landscape 3:2, safe white margins. No colored elements, writing, borders, captions, logos, or spoilers."
        )
        if document:
            exhibit = next((doc for doc in item.get("casefile", {}).get("documents", []) if doc["id"] == document), None)
            if not exhibit:
                raise ValueError("Wybierz zapisany materiał do zilustrowania.")
            prompt = (f"Black-and-white paper prop illustration for a fictional mystery case. "
                      f"Material type: {exhibit['kind']}. Visual brief: {str(directions or '')[:2000]}. "
                      "One isolated object on a white field, use clear black contours. No legible letters, numbers, "
                      "keys, marked suspects, highlights, scene of violence or printed facts.")
        blob = self.provider("images", prompt, self.providers.antigravity_images())
        out = BytesIO()
        with Image.open(BytesIO(blob)) as opened:
            layer = ImageOps.exif_transpose(opened).convert("RGBA")
            backing = Image.new("RGBA", layer.size, "white")
            backing.alpha_composite(layer)
            backing.convert("L").save(out, format="PNG", optimize=True)
        name = self.set_image(project_id, out.getvalue(), apply=False)

        def mutate(current):
            selected = find_item(current, item_id)
            if item_key(current, selected) != initial:
                raise ValueError("Treść elementu zmieniła się podczas generowania. Ponów generowanie.")
            self.projects.history(current)
            if document:
                target = next(doc for doc in selected["casefile"]["documents"] if doc["id"] == document)
                target.update(asset=name, asset_source="ai")
            else:
                selected["blocks"].insert(1, {"type": "image", "asset": name, "caption": "", "source": "ai"})
            if empik.is_empik(current):
                current["empik"].update(ai_text=True, ai_disclosure_approved=False)
        try:
            return self.projects.change(project_id, mutate)
        except Exception:
            (self.projects.assets(project_id) / name).unlink(missing_ok=True)
            raise

    def chapter_queue(self, project, data):
        scope = data.get("scope")
        if scope == "rewrite-volume":
            queue = [
                {"chapter": chapter["id"], "index": index, "target": item_id}
                for chapter in project["plan"]
                for item_id, index in slots_in_chapter(project, chapter["id"]).items()
            ]
            if not queue:
                raise ValueError("Tom jest pusty. Użyj przycisku Generuj cały tom.")
            if project["proposals"]:
                raise ValueError("Najpierw zastosuj lub odrzuć oczekujące propozycje.")
            return queue
        chapter_id = data.get("chapter")
        target = None
        if scope == "regenerate":
            target = find_item(project, data.get("item", ""))
            chapter_id = target["chapter"]
        chapters = [chapter for chapter in project["plan"] if scope == "volume" or chapter_id == chapter["id"]]
        if not chapters or scope not in {"one", "chapter", "volume", "regenerate"}:
            raise ValueError("Wybierz zakres i rozdział.")
        queue = []
        for chapter in chapters:
            slots = slots_in_chapter(project, chapter["id"])
            used = set(slots.values())
            if target:
                indices = [slots[target["id"]]]
            elif scope == "one":
                indices = [next(index for index in range(len(used) + 1) if index not in used)]
            else:
                indices = [index for index in range(chapter["count"]) if index not in used]
            queue.extend({"chapter": chapter["id"], "index": index, "target": target["id"] if target else None}
                         for index in indices)
        if not queue:
            raise ValueError("Planowany zakres jest już kompletny. Aby przygotować nowe wersje, wybierz Wygeneruj tom od nowa.")
        return queue

    def start_job(self, project_id, data):
        with self.job_lock:
            project = self.projects.get(project_id)
            if project_id in self.workers:
                raise ValueError("Generowanie jest już w toku.")
            scope = project["job"].get("scope") if data.get("resume") else data.get("scope")
            sample = mystery.active(project) and project["investigation"]["stage"] == "sample"
            if sample and scope != "regenerate":
                raise ValueError("Przejdź do pełnego tomu po sprawdzeniu i zatwierdzeniu próbki.")
            if project["brief_accepted"] != brief_key(project) and not sample:
                raise ValueError("Najpierw przeprowadź audyt i zatwierdź aktualny brief.")
            if data.get("resume"):
                job = project["job"]
                if job.get("state") not in {"paused", "error"} or job["version"] != brief_key(project):
                    raise ValueError("Nie można wznowić tego zadania dla bieżącego briefu.")
            else:
                choose = self.providers.selected if data.get("use_configured") and data.get("scope") == "rewrite-volume" else (
                    lambda task: self.route(project, task)
                )
                job = {"id": token(), "queue": self.chapter_queue(project, data), "done": 0,
                       "scope": data.get("scope"), "version": brief_key(project), "writing": choose("writing"),
                       "audit": choose("audit"), "error": "", "error_code": ""}
                if mystery.active(project) and any(job[task]["provider_id"] == "demo" for task in ("writing", "audit")):
                    raise ValueError("Ustaw połączenia AI do pisania i niezależnego audytu spraw.")
            job.update(state="running", error="", error_code="")
            project = self.projects.change(project_id, lambda p: p.update(job=job))
            worker = threading.Thread(target=self.run_job, args=(project_id,), daemon=True)
            self.workers[project_id] = worker
            worker.start()
            return project

    def pause_job(self, project_id):
        def mutate(project):
            if project["job"].get("state") != "running":
                raise ValueError("Generowanie aktualnie nie trwa.")
            project["job"]["state"] = "pausing"
        return self.projects.change(project_id, mutate)

    def run_job(self, project_id):
        try:
            while True:
                project = self.projects.get(project_id)
                job = project["job"]
                index = job["done"]
                if index == len(job["queue"]):
                    self.projects.change(project_id, lambda p: p["job"].update(state="complete"))
                    break
                if job["state"] == "pausing" or job["version"] != brief_key(project):
                    self.projects.change(project_id, lambda p: p["job"].update(state="paused"))
                    break
                entry = job["queue"][index]
                chapter = next(c for c in project["plan"] if c["id"] == entry["chapter"])
                original = find_item(project, entry["target"]) if entry["target"] else None
                original_version = item_key(project, original) if original else None
                if mystery.active(project):
                    item = self.generate_case(project, job, entry, original, original_version)
                    if not item:
                        break
                elif job["writing"]["provider_id"] == "demo":
                    variant = bool(original and not original.get("demo_variant"))
                    item = editorial.generate_demo(project, chapter, entry["index"], variant=variant)
                    if variant:
                        item["demo_variant"] = True
                else:
                    prompt = editorial.generation_prompt(project, chapter, entry["index"])
                    if job.get("scope") == "rewrite-volume":
                        proposed = [entry["item"]["title"] for entry in project["proposals"].values() if entry.get("job_id") == job["id"]]
                        prompt += "\nCreate a new scenario, clues, and answer for this slot. Avoid repeating existing stories or these replacement titles: " + json.dumps(proposed, ensure_ascii=False)
                    elif original:
                        findings = project["item_audits"].get(original["id"], {}).get("issues", [])
                        prompt = editorial.revision_prompt(project, original, findings)
                    item = editorial.parse_item(self.provider("writing", prompt, job["writing"]), chapter, entry["index"])
                    if project["profile"] == "mystery":
                        item["blocks"] = editorial.mystery_reader_blocks(item["blocks"])
                item["id"] = entry["target"] or token()
                item["slot"] = entry["index"]
                audit = self.audit_item(project, item, job["audit"])
                if not self.commit_generated(project_id, job, entry, item, audit, original_version):
                    break
        except (ValueError, KeyError, LookupError, ProviderError) as error:
            self.projects.change(project_id, lambda p: p["job"].update(
                state="error", error=str(error), error_code=getattr(error, "code", "generation_error")))
        except Exception:
            self.projects.change(project_id, lambda p: p["job"].update(
                state="error", error="Wystąpił błąd podczas przetwarzania elementu.", error_code="internal_error"))
            raise
        finally:
            with self.job_lock:
                self.workers.pop(project_id, None)

    def generate_case(self, project, job, entry, original, original_version):
        slot = entry["index"]
        mechanism = mystery.mechanism_for(project, slot)
        planned = entry.get("planned")
        if not planned or planned["original_version"] != original_version:
            response = self.provider("writing", mystery.plan_prompt(project, slot, mechanism, original), job["writing"])
            title, case = mystery.parse_plan(response, mechanism)
            planned = {"title": title, "case": case, "original_version": original_version}
            def checkpoint(current):
                if brief_key(current) != job["version"]:
                    current["job"]["state"] = "paused"
                else:
                    current["job"]["queue"][job["done"]]["planned"] = planned
            saved = self.projects.change(project["id"], checkpoint)
            if saved["job"]["state"] == "paused":
                return None
        response = self.provider("writing", mystery.draft_prompt(project, planned["title"], planned["case"]), job["writing"])
        return mystery.parse_draft(response, planned["title"], planned["case"], slot)

    def commit_generated(self, project_id, job, entry, item, audit, original_version):
        target = entry["target"]
        def mutate(project):
            if brief_key(project) != job["version"]:
                project["job"]["state"] = "paused"
                return
            if target:
                find_item(project, target)
                project["proposals"][target] = {"item": item, "audit": audit, "job_id": job["id"],
                                                  "original_version": original_version}
            else:
                slots = slots_in_chapter(project, item["chapter"])
                if entry["index"] in slots.values():
                    raise ValueError("Rozdział zmienił się podczas pracy. Zleć ponownie brakujący zakres.")
                self.projects.history(project)
                project["items"].append(item)
                project["item_audits"][item["id"]] = audit
                if empik.is_empik(project) and item.get("source") == "ai":
                    project["empik"].update(ai_text=True, ai_disclosure_approved=False)
            project["job"]["done"] += 1
        saved = self.projects.change(project_id, mutate)
        return saved["job"]["done"] > job["done"]

    def proposal(self, project_id, item_id, accept, *, batch=False):
        def mutate(project):
            job = project["job"]
            proposals = project["proposals"]
            if batch:
                if job.get("scope") != "rewrite-volume" or job.get("state") != "complete":
                    raise ValueError("Zaczekaj na zakończenie tworzenia propozycji całego tomu.")
                ids = [key for key, proposal in proposals.items() if proposal.get("job_id") == job["id"]]
            else:
                ids = [item_id] if item_id in proposals else []
            if not ids:
                raise ValueError("Nie ma propozycji do zastosowania lub odrzucenia.")
            if accept:
                for key in ids:
                    original = find_item(project, key)
                    proposal = proposals[key]
                    if proposal.get("original_version") and proposal["original_version"] != item_key(project, original):
                        raise ValueError(f"Element zmieniono po zleceniu propozycji: {original['title']}. Wygeneruj propozycję ponownie.")
                    if batch and has_errors(proposal["audit"]["issues"]):
                        raise ValueError("Audyt wykazał problemy. Przejrzyj propozycje pojedynczo w spisie treści.")
                self.projects.history(project)
            for key in ids:
                proposal = proposals.pop(key)
                if accept:
                    current = find_item(project, key)
                    project["items"][project["items"].index(current)] = proposal["item"]
                    project["item_audits"][key] = proposal["audit"]
                    if empik.is_empik(project) and proposal["item"].get("source") == "ai":
                        project["empik"].update(ai_text=True, ai_disclosure_approved=False)
        return self.projects.change(project_id, mutate)

    @lru_cache(maxsize=24)
    def _render(self, project_id, serialized, part, section, guides):
        project = json.loads(serialized)
        assets = self.projects.assets(project_id)
        if empik.is_empik(project):
            if part == "interior":
                return empik_layout.interior(project, assets, section)
            if part == "cover":
                count = project.pop("actual_pages")
                return empik_layout.cover(project, assets, count, guides)
        if part == "interior":
            return layout.interior(project, assets, section)
        if part == "cover":
            return layout.cover(project, assets, guides)
        raise ValueError("Wybierz wnętrze albo okładkę.")

    def render(self, project, part, section="all", guides=False):
        fields = CONTENT_FIELDS + ("cover", "template") if part == "cover" else CONTENT_FIELDS
        data = {field: project[field] for field in fields}
        if part == "interior":
            data["cover"] = {"subtitle": project["cover"].get("subtitle", "")}
            data["text_blocks"] = project.get("text_blocks", [])
            data["page_layouts"] = project.get("page_layouts", {})
            if mystery.active(project):
                data["investigation"] = project["investigation"]
        if empik.is_empik(project):
            data.update(channel="empik", empik={
                key: project["empik"][key] for key in ("format", "isbn", "gutter_mm", "spine_text_min_mm", "blank_pages")
            })
            data["empik"]["publisher"] = project["empik"].get("publisher", "")
            data["asset_stamp"] = empik.asset_stamps(project, self.projects.assets(project["id"]))
            if part == "cover":
                _, inside = self.render(project, "interior")
                data["actual_pages"] = inside["pages"]
        return self._render(project["id"], json.dumps(data, sort_keys=True, ensure_ascii=False), part, section, guides)

    def preflight(self, project):
        if empik.is_empik(project):
            return self.empik.report(project)
        _, interior = self.render(project, "interior")
        _, cover = self.render(project, "cover")
        publication = self.public(project)
        blocks = self.case_publication_issues(project)
        blocks += [entry for entry in interior["issues"] + cover["issues"] if has_errors([entry])]
        if not cover.get("template_match") or interior["pages"] != project["settings"]["pages"]:
            blocks.append(issue("Okładka", "Liczba stron PDF, plan i szablon muszą być zgodne.", "Dopasuj skład albo przypisz właściwy szablon KDP."))
        if interior["pages"] < 24 or interior["pages"] % 2:
            blocks.append(issue("Wnętrze", "Wybierz parzystą liczbę co najmniej 24 stron.", "Sprawdź układ przed publikacją."))
        if not project["items"] or project["job"].get("state") in {"running", "pausing"}:
            blocks.append(issue("Treść", "Treść jest pusta lub w trakcie generowania.", "Zakończ pracę nad książką."))
        expected = sum(chapter["count"] for chapter in project["plan"])
        if len(project["items"]) != expected:
            blocks.append(issue("Plan", "Liczba elementów nie odpowiada zatwierdzonemu planowi.", "Dokończ generowanie albo popraw plan."))
        if not publication["brief_accepted"]:
            blocks.append(issue("Brief", "Brief wymaga aktualnego audytu i zatwierdzenia.", "Otwórz zakładkę Brief."))
        if not publication["volume_current"] or has_errors(project["volume_audit"].get("issues", [])):
            blocks.append(issue("Audyt tomu", "Tom wymaga aktualnego audytu bez błędów.", "Uruchom audyt tomu i rozwiąż problemy."))
        if not all(state["approved"] and state["current"] and not has_errors(project["item_audits"][item_id]["issues"])
                   for item_id, state in publication["item_states"].items()):
            blocks.append(issue("Redakcja", "Każdy element wymaga audytu i zatwierdzenia.", "Przejrzyj treść i zatwierdź poprawione elementy."))
        return {"interior": interior, "cover": cover, "blocks": blocks, "ready": publication["ready"],
                "brief_current": publication["brief_current"], "volume_current": publication["volume_current"]}

    def export(self, project, part):
        if empik.is_empik(project):
            raise ValueError("Pobierz pliki w module Publikacja → Empik Selfpublishing.")
        if blocks := self.case_publication_issues(project):
            raise ValueError(blocks[0]["detail"])
        pdf, technical = self.render(project, part)
        if part == "cover":
            _, inside = self.render(project, "interior")
            if not technical["template_match"] or inside["pages"] != project["settings"]["pages"]:
                raise ValueError("Przypisz pasujący szablon KDP i uzgodnij rzeczywistą liczbę stron wnętrza. Podgląd okładki jest dostępny.")
        if has_errors(technical["issues"]):
            raise ValueError(next(entry["detail"] for entry in technical["issues"] if has_errors([entry])))
        output = self.projects.directory(project["id"]) / "exports"
        output.mkdir(exist_ok=True)
        name = re.sub(r"[^a-z0-9-]", "", project["profile"].lower()) + "-" + part + ".pdf"
        temporary = output / f".{token()}.pdf"
        temporary.write_bytes(pdf)
        temporary.replace(output / name)
        return pdf, name
