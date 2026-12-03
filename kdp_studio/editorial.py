"""Profiles, generation prompts, structured results, and reproducible audits."""

from collections import Counter
from copy import deepcopy
import hashlib
import json
import re

from .demo import adhd_demo, coding_demo, mystery_demo, mystery_solutions, run_route


def mystery_reader_blocks(blocks):
    """Keep legacy case questions and discard the old response worksheet prompts."""
    removed_headings = {
        "notatki o dowodach", "inne możliwe wyjaśnienia", "wniosek i uzasadnienie",
        "evidence notes", "alternative explanations", "conclusion and reasons",
    }
    request = re.compile(
        r"(?<=\?)\s+(?:uzasadnij|wyjaśnij|pokaż|odtwórz|podaj dowody|justify|cite|explain|show|reconstruct)"
        r"\b[^?]*$|\s*[,.;]?\s*(?:i\s+uzasadnij|oraz\s+uzasadnij|and\s+justify)\b[^?]*[.?]?$",
        re.IGNORECASE | re.DOTALL,
    )
    result = []
    for index, block in enumerate(blocks):
        body = str(block.get("text", ""))
        if block.get("type") == "heading" and body.casefold().strip().rstrip(":") in removed_headings:
            continue
        if block.get("type") == "writing" and not block.get("manual") and (index == len(blocks) - 1 or
                index and str(blocks[index - 1].get("text", "")).casefold().strip().rstrip(":") in removed_headings):
            continue
        if block.get("type") == "text" and "?" in body:
            block = {**block, "text": request.sub("", body).rstrip()}
        result.append(block)
    return result


PROFILES = {
    "mystery": {
        "label": "Murder Mystery", "width": 6, "height": 9, "pages": 144,
        "title": {"en": "The Evidence Room", "pl": "Pokój dowodów"},
        "description": {"en": "Twenty-four short case files for adult readers. Draw your conclusions from the exhibits and check them against the annotated key.",
                        "pl": "Dwadzieścia cztery krótkie sprawy dla dorosłych. Wyciągnij wnioski z akt i porównaj je z objaśnieniami w kluczu."},
        "chapters": {
            "en": [("First exhibits", "Read records, compare statements, and find a direct match."),
                   ("Independent records", "Compare two sources and explain why one likely alternative fails."),
                   ("Conflicting accounts", "Reconstruct missing details from verifiable exhibits."),
                   ("The final casebook", "Combine clues and match the conclusion to the evidence.")],
            "pl": [("Pierwsze dowody", "Odczytaj zapisy, porównaj zeznania i znajdź zgodny ślad."),
                   ("Niezależne zapisy", "Porównaj źródła i wyjaśnij, dlaczego prawdopodobna alternatywa odpada."),
                   ("Sprzeczne relacje", "Odtwórz brakujące informacje ze sprawdzalnych śladów."),
                   ("Ostatnie sprawy", "Połącz wskazówki i dopasuj wniosek do dowodów.")],
        }, "count": 6,
    },
    "coding": {
        "label": "Coding & Logic", "width": 8.5, "height": 11, "pages": 96,
        "title": {"en": "Paper Code Lab", "pl": "Papierowa pracownia kodu"},
        "description": {"en": "A paper workbook for ages 8–12. Trace commands, repeat patterns, test choices, and repair short programs.",
                        "pl": "Papierowy zeszyt ćwiczeń dla dzieci w wieku 8–12 lat. Śledź komendy, powtarzaj wzory, testuj wybory i poprawiaj krótkie programy."},
        "chapters": {
            "en": [("Sequences", "Read short programs from left to right and track the changing position."),
                   ("Loops", "Trace repetitions and expand loop bodies on paper."),
                   ("Conditions", "Choose the branch of a program using a visible rule."),
                   ("Debugging", "Compare programs with a goal and record all answers that work.")],
            "pl": [("Sekwencje", "Czytaj programy w kolejności i zaznaczaj zmianę pozycji."),
                   ("Pętle", "Śledź powtórzenia i rozpisuj działania pętli na kartce."),
                   ("Warunki", "Wybieraj gałąź programu na podstawie widocznej reguły."),
                   ("Debugowanie", "Porównuj programy z celem i zapisuj wszystkie poprawne odpowiedzi.")],
        }, "count": 8,
    },
    "adhd": {
        "label": "ADHD-Friendly", "width": 8, "height": 10, "pages": 120,
        "title": {"en": "One Step at a Time", "pl": "Jeden krok na raz"},
        "description": {"en": "A workbook for ages 8–12 about starting tasks, choosing small steps, and organizing daily routines.",
                        "pl": "Zeszyt dla dzieci w wieku 8–12 lat o rozpoczynaniu zadań, wybieraniu małych kroków i organizowaniu rutyn."},
        "chapters": {
            "en": [("Getting started", "Name one action you can take immediately."),
                   ("Small steps", "Break familiar tasks into two or three concrete steps."),
                   ("Everyday routines", "Plan where things go and how a routine begins."),
                   ("When plans change", "Try a backup plan and decide what to carry forward.")],
            "pl": [("Pierwszy krok", "Nazwij jedną rzecz, którą da się zrobić od razu."),
                   ("Małe kroki", "Dziel znane zadanie na dwie lub trzy konkretne czynności."),
                   ("Codzienne rutyny", "Zaplanuj miejsce dla rzeczy i początek rutyny."),
                   ("Zmiana planu", "Wypróbuj plan zapasowy i zdecyduj, co warto powtórzyć.")],
        }, "count": 6,
    },
}

DEMO_WRITERS = {"mystery": mystery_demo, "coding": coding_demo, "adhd": adhd_demo}
BLOCK_TYPES = {"heading", "text", "table", "diagram", "writing", "image", "pagebreak"}


def new_project(profile, lang="en", title=None):
    definition = PROFILES[profile]
    lang = "pl" if lang.lower().split("-")[0] == "pl" else "en"
    pl = lang == "pl"
    audience = ("Dorośli" if pl else "Adults") if profile == "mystery" else ("Dzieci w wieku 8–12 lat" if pl else "Children aged 8–12")
    constraints = {
        "mystery": ("24 oryginalne sprawy, wyłącznie dowody dostępne czytelnikowi, stopniowane wskazówki i pełny klucz.",
                    "24 original cases, reader-visible evidence only, graduated hints, and a complete answer key."),
        "coding": ("Ćwiczenia na kartce, krótkie przykłady, rosnąca trudność i klucz do samodzielnego sprawdzenia.",
                   "Paper exercises, short examples, progressive difficulty, and an answer key for self-checking."),
        "adhd": ("Jedno krótkie polecenie, przykład, miejsce na odpowiedź i opcjonalna wskazówka dla dorosłego. Język edukacyjny.",
                 "One short instruction, one example, response space, and an optional note to an adult. Educational language."),
    }
    return {
        "profile": profile, "language": lang, "title": title or definition["title"][lang], "author": "", "items": [],
        "brief": {"audience": audience, "goal": definition["description"][lang],
                  "tone": "Spokojny, konkretny" if pl else "Calm and direct", "constraints": constraints[profile][int(not pl)]},
        "plan": [{"id": f"c{i}", "title": chapter, "focus": focus, "count": definition["count"], "difficulty": i}
                 for i, (chapter, focus) in enumerate(definition["chapters"][lang], 1)],
        "settings": {"width": definition["width"], "height": definition["height"], "pages": definition["pages"],
                     "paper": "white", "ink": "bw", "bleed": False, "market": "Amazon.com", "direction": "ltr", "binding": "paperback"},
    }


def item_id(chapter, index):
    key = chapter["id"] if isinstance(chapter, dict) else chapter
    return f"{key}-{index + 1:02d}"


def resolve_chapter(project, chapter):
    key = chapter["id"] if isinstance(chapter, dict) else chapter
    for position, entry in enumerate(project["plan"]):
        if entry["id"] == key:
            return position, entry
    raise ValueError(f"Nieznany rozdział ({key}).")


def generate_demo(project, chapter, index, variant=False):
    position, chapter = resolve_chapter(project, chapter)
    profile = project["profile"]
    if not 0 <= index < int(chapter["count"]):
        raise ValueError("Element poza zakresem rozdziału.")
    ordinal = position * PROFILES[profile]["count"] + index
    difficulty = int(chapter["difficulty"])
    writer = DEMO_WRITERS[profile]
    args = (ordinal, project["language"], difficulty) if profile == "mystery" else (ordinal, project["language"])
    demo = writer(*args, variant=variant)
    return {**demo, "chapter": chapter["id"], "id": item_id(chapter, index), "difficulty": difficulty, "source": "demo"}


def seed_demo(project):
    return [generate_demo(project, chapter, index) for chapter in project["plan"] for index in range(int(chapter["count"]))]


def issue(location, severity, detail, suggestion):
    return {"location": location, "severity": severity, "detail": detail, "suggestion": suggestion}


def content_hash(data):
    serialized = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def brief_audit(project):
    findings = []
    brief = project.get("brief", {})
    for field, label in (("audience", "Odbiorcy"), ("goal", "Cel"), ("tone", "Ton"), ("constraints", "Założenia")):
        if not str(brief.get(field, "")).strip():
            findings.append(issue(f"Brief · {label}", "error", "Pole jest puste.", "Uzupełnij pole przed generowaniem."))
    plan = project.get("plan", [])
    if not plan:
        return [*findings, issue("Plan", "error", "Plan nie zawiera rozdziałów.", "Dodaj co najmniej jeden rozdział i określ jego cel.")]
    level = 0
    total = 0
    ids = set()
    for chapter in plan:
        location = f"Plan · {chapter.get('title', '')}"
        if not chapter.get("title", "").strip() or not chapter.get("focus", "").strip():
            findings.append(issue(location, "error", "Rozdział nie ma tytułu lub celu.", "Wpisz nazwę i opisz, czego ma ćwiczyć czytelnik."))
        if chapter.get("id") in ids:
            findings.append(issue(location, "error", "Identyfikator rozdziału występuje więcej niż raz.", "Nadaj rozdziałom różne identyfikatory."))
        ids.add(chapter.get("id"))
        try:
            difficulty = int(chapter.get("difficulty", 0))
            count = int(chapter.get("count", 0))
        except (TypeError, ValueError):
            difficulty = count = 0
        if not 1 <= difficulty <= 5 or not 1 <= count <= 96:
            findings.append(issue(location, "error", "Zakres lub skala trudności są poza obsługiwanymi wartościami.", "Wpisz 1–96 elementów i poziom 1–5."))
            continue
        if difficulty < level:
            findings.append(issue(location, "warning", "Trudność spada względem poprzedniego rozdziału.", "Zmień kolejność lub opisz, czemu służy powtórka."))
        level = difficulty
        total += count
    pages = int(project.get("settings", {}).get("pages") or 0)
    if total * 2 + len(plan) + 2 > pages:
        findings.append(issue("Plan · objętość", "error", f"{total} elementów może się nie zmieścić na {pages} stronach wraz z kluczem.", "Zmniejsz zakres albo zwiększ planowaną liczbę stron."))
    if project["profile"] == "mystery" and total != 24:
        findings.append(issue("Plan · objętość", "warning", f"Tom ma {total} spraw. Domyślna koncepcja przewiduje 24.", "Sprawdź zakres i zapewnij różnorodność mechanik w ostatecznym tomie."))
    return findings


def visible_item(item):
    return {"title": item["title"], "blocks": item["blocks"], "difficulty": item.get("difficulty")}


def _route_findings(item, model):
    location = f"{item['title']} · plansza i klucz"
    if model["kind"] == "route-options":
        options = {key: run_route(model["board"], model["start"], value) for key, value in model["options"].items()}
        results = [key for key, value in options.items() if value["valid"] and value["position"] == model["target"]]
        if not results or set(results) != set(model["expected"]):
            return [issue(location, "error", f"Symulacja wyznacza prawidłowe warianty {results}.", "Sprawdź kod, pozycję celu i listę wszystkich poprawnych wariantów.")]
        key_sentence = item.get("answer", "").partition(".")[0]
        key_labels = set(re.findall(r"\b[A-Z]\b", key_sentence))
        if key_labels != set(results):
            return [issue(location, "error", f"Pierwsze zdanie klucza powinno wymieniać dokładnie warianty {', '.join(results)}.", "Wymień wszystkie działające opcje, a poniżej objaśnij wykonanie komend.")]
    else:
        result = run_route(model["board"], model["start"], model["program"])
        if not result["valid"] or result["position"] != model["expected"] or result["facing"] != model["facing"]:
            return [issue(location, "error", "Wykonanie programu nie zgadza się z rozwiązaniem.", "Porównaj wszystkie kroki programu, pole końcowe i kierunek.")]
        if not re.search(rf"\b{re.escape(result['facing'])}\b", item.get("answer", "").partition(".")[0]):
            return [issue(location, "error", "W kluczu brakuje końcowego kierunku robota.", "Dodaj kierunek obok pola końcowego.")]
    if any(token not in item.get("answer", "") for token in model.get("answer_tokens", [])):
        return [issue(location, "error", "W tekście klucza brakuje wyniku sprawdzonego przez symulację.", "Podaj oznaczenie końcowego pola planszy.")]
    return []


def item_audit(project, item):
    title = item.get("title", "Element")
    blocks = item.get("blocks", [])
    answer = item.get("answer", "")
    findings = []
    if not any(block.get("type") == "text" and block.get("text", "").strip() for block in blocks):
        findings.append(issue(title, "error", "Część czytelnika nie zawiera polecenia lub tekstu sprawy.", "Dodaj kompletne polecenie i informacje potrzebne do wykonania zadania."))
    if not answer.strip():
        findings.append(issue(f"{title} · klucz", "error", "Brakuje klucza.", "Dodaj wynik i wyjaśnienie albo możliwą odpowiedź dla ćwiczenia otwartego."))
    if not any(block.get("type") == "writing" and block.get("lines", 0) >= 3 for block in blocks):
        findings.append(issue(f"{title} · miejsce na odpowiedź", "warning", "Brakuje pola na samodzielną pracę.", "Zostaw co najmniej trzy wiersze lub większy obszar do notatek."))

    profile = project["profile"]
    if profile == "adhd":
        first = next((block.get("text", "") for block in blocks if block.get("type") == "text"), "")
        joined = " ".join([*(block.get("text", "") for block in blocks), *item.get("hints", []), answer]).casefold()
        if len(first.split()) > 22 or len(re.findall(r"[.!?]+", first)) > 1:
            findings.append(issue(f"{title} · pierwsze polecenie", "warning", "Pierwsza instrukcja jest długa lub składa się z kilku zdań.", "Zapisz jedno konkretne polecenie i przenieś przykład do następnego bloku."))
        if not any(block.get("type") == "heading" and block.get("text", "").casefold() in {"przykład", "example"} for block in blocks):
            findings.append(issue(f"{title} · przykład", "warning", "Brakuje oznaczonego przykładu.", "Dodaj krótki przykład po instrukcji dziecka."))
        if re.search(r"\b(cure|treat|diagnose|lazy|stupid|leczy|wyleczy|wyleczenie|zdiagnozuje|leniwy|głupi)\b", joined):
            findings.append(issue(title, "error", "Treść zawiera określenie medyczne lub zawstydzające.", "Opisz obserwowalne działanie w spokojnym języku edukacyjnym."))
    if profile == "mystery" and len(item.get("hints", [])) < 2:
        findings.append(issue(f"{title} · wskazówki", "warning", "Sprawa ma za mało stopniowanych wskazówek.", "Dodaj ostrożną podpowiedź i drugą kierującą do konkretnego dowodu."))

    model = item.get("model")
    if not model:
        return findings
    location = f"{title} · dowody"
    if any(source not in blocks for source in model.get("visible", [])):
        findings.append(issue(location, "warning", "Treść zmieniła się względem danych używanych do testu programowego.", "Sprawdź widoczne dowody i zaktualizuj model reguł przy regeneracji."))
        return findings
    try:
        if model["kind"] in {"mystery-candidates", "mystery-grid"}:
            solutions = mystery_solutions(model)
            if solutions != [model["expected"]]:
                findings.append(issue(location, "error", f"Reguły wyznaczają {len(solutions)} rozwiązań zamiast jednego zgodnego z kluczem.", "Dopisz brakujący ślad lub popraw sprzeczne informacje."))
            elif model["expected"] not in answer.partition(".")[0]:
                findings.append(issue(f"{title} · klucz", "error", "Wskazana osoba w kluczu różni się od wyniku sprawdzenia reguł.", f"Popraw klucz na {model['expected']} po sprawdzeniu wszystkich akt."))
        elif model["kind"] in {"route", "route-options"}:
            findings.extend(_route_findings(item, model))
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
        findings.append(issue(location, "error", f"Model reguł zawiera nieprawidłowe dane ({type(error).__name__}).", "Uzupełnij reguły albo wygeneruj poprawiony element."))
    return findings


def volume_audit(project):
    items = project.get("items", [])
    findings = []
    plan = project.get("plan", [])
    ids = Counter(item.get("id") for item in items)
    titles = Counter(item.get("title", "").strip().casefold() for item in items)
    copies = Counter(content_hash(item.get("blocks", [])) for item in items)
    planned = {chapter["id"]: chapter for chapter in plan}
    totals = Counter(item.get("chapter") for item in items)
    by_id = {item["id"]: item for item in items}
    for chapter in plan:
        count = int(chapter["count"])
        location = f"Spis treści · {chapter['title']}"
        actual = totals[chapter["id"]]
        if actual != count:
            findings.append(issue(location, "warning", f"Rozdział ma {actual} z {count} planowanych elementów.", "Uzupełnij rozdział lub zaktualizuj plan."))
    for item in items:
        title = item.get("title", "Element")
        if ids[item.get("id")] > 1:
            findings.append(issue(f"{title} · klucz", "error", "Identyfikator odsyłacza jest powtórzony.", "Usuń powtórzony element lub nadaj mu odrębny identyfikator."))
        if titles[title.strip().casefold()] > 1 or copies[content_hash(item.get("blocks", []))] > 1:
            findings.append(issue(title, "warning", "Tytuł lub treść występują więcej niż raz.", "Zastąp powtórzenie oddzielnym pomysłem."))
        chapter = planned.get(item.get("chapter"))
        if chapter is None:
            findings.append(issue(title, "error", "Element jest przypisany do brakującego rozdziału.", "Przenieś go do rozdziału z aktualnego planu."))
        elif abs(int(item.get("difficulty", 1)) - int(chapter.get("difficulty", 1))) > 1:
            findings.append(issue(title, "warning", "Poziom elementu wyraźnie różni się od poziomu rozdziału.", "Sprawdź kolejność i oznaczenia trudności."))
        for ref in item.get("key_refs", []):
            if ref not in by_id:
                findings.append(issue(f"{title} · klucz", "error", f"Brakuje elementu wskazanego przez odsyłacz {ref}.", "Zaktualizuj odsyłacz po przeniesieniu zadania."))
        findings.extend(item_audit(project, item))
    if project["profile"] == "mystery" and len(items) >= 8:
        mechanics = Counter(item.get("mechanic", "") for item in items)
        if len(mechanics - Counter({"": len(items)})) < 3 or max(mechanics.values()) > len(items) * 0.6:
            findings.append(issue("Tom · mechaniki", "warning", "Większość spraw opiera się na tej samej mechanice.", "Rozłóż między rozdziały zadania o różnych rodzajach dowodów."))
    if not items:
        findings.append(issue("Tom", "warning", "Brakuje treści do audytu.", "Wygeneruj elementy zgodnie z planem."))
    return findings


AUDIT_FORMAT = '''Return a single JSON object {"issues": [{"location":"specific passage, exhibit, or chapter", "severity":"error|warning|info", "detail":"diagnosis and supporting observation", "suggestion":"concrete correction"}]}. Use [] if there are no issues. Put audit findings in Polish for the Polish studio interface. Return only JSON.'''

PROFILE_RULES = {
    "mystery": """Write an original short, non-graphic mystery for adult readers. All necessary evidence must be inside the reader's case file. Give testimony a reason to exist and distinguish verified observations from statements. Vary deduction mechanics across cases. End the case with a heading 'Pytanie' or 'Case question' and one direct question. Omit requests to justify the answer and all reader worksheets or notes sections. Give two graduated hints and a complete key discussing the strongest alternative and the visible evidence that rules it out. Use invented people and places.""",
    "coding": """Write a paper exercise for ages 8–12. Teach a real concept in sequences, loops, conditions, or debugging. Include brief instructions, one easy worked example, and space to work. A route needs a labeled board, start square and facing, command legend, objective, and a worked answer tracing execution. List all valid choices where multiple solutions are possible.""",
    "adhd": """Write an educational workbook exercise for ages 8–12 about starting a task, breaking it into manageable steps, or organizing a routine. Include one short instruction a child can act on without help, an 'Example' heading ('Przykład' in Polish) and concrete example, and ample space to respond. Separate optional adult notes under 'For a grown-up · optional' ('Dla dorosłych · opcjonalnie' in Polish). Include a sample answer suitable for an open exercise. Use respectful language and avoid diagnosis, treatment, or promises of health outcomes.""",
}

GENERATION_FORMAT = '''Return JSON only with these fields: {"title":"...","blocks":[...],"hints":["..."],"answer":"...","mechanic":"specific short label","model":null}. Blocks may have {"type":"heading"|"text"|"diagram","text":"..."}, {"type":"writing","lines":8}, {"type":"table","headers":["..."],"rows":[["..."]]}, or {"type":"pagebreak"}. Keep tables at four columns or fewer and diagram lines within 48 characters. Keep headings and the last question in reader blocks, and keep hints and answers separate. Never invent file paths or depend on external assets.'''

MODEL_FORMAT = {
    "mystery": """When the deduction can be modeled as facts independently narrowing candidates, include model {"kind":"mystery-candidates","candidates":["full candidate names"],"eligible":[["names that satisfy printed clue A"],["names that satisfy printed clue B"]],"expected":"one full candidate name","evidence_blocks":[1,2]}. Use zero-based indices of the actual proof blocks. For assignments use {"kind":"mystery-grid","candidates":["names"],"rules":[["at","Name",1],["before","Name","Name 2"],["next","Name","Name 2"],["not_at","Name",2]],"target":2,"expected":"Name","evidence_blocks":[1,2]}. 'next' means the first name comes immediately after the second. Every rule must be printed in the reader case file. Start the key with the full name and a period. Use model:null for an unstructured case.""",
    "coding": """For a route include model {"kind":"route","board":[[".","*","#"],[".",".","."]],"start":[0,1,"E"],"program":["F","L","R",{"repeat":2,"do":["F"]},{"if":"STAR","then":["R"],"else":["F"]}],"expected":[1,1],"facing":"E","answer_tokens":["B2"],"evidence_blocks":[0,2,3]}. Coordinates use zero-based column and row, # is a barrier, * is a marked square, STAR checks the current cell, EDGE checks ahead, and NESW define the facing. This JSON illustrates syntax only. Compute your own valid board, script and answer. Put the final printed cell and facing in the key's first sentence. If the task compares route options, use kind:'route-options', replace program and facing with 'options' (letter-to-program mapping) and 'target' (zero-based coordinate), and make 'expected' an array of all passing letters. Put the complete list of letters in the first sentence of the key. Use null for exercises without a structured route.""",
    "adhd": "Set model to null and give one concrete possible answer in the key.",
}


def _prompt_data(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _project_context(project):
    return {"profile": PROFILES[project["profile"]]["label"], "title": project["title"],
            "subtitle": project.get("cover", {}).get("subtitle", ""),
            "language": "Polish" if project["language"] == "pl" else "United States English",
            "brief": project["brief"], "trim_and_pages": project["settings"]}


def generation_prompt(project, chapter, index):
    _, chapter = resolve_chapter(project, chapter)
    profile = project["profile"]
    context = {"book": _project_context(project), "chapter": chapter, "slot_in_chapter": index + 1,
               "other_items": [{"title": item["title"], "mechanic": item.get("mechanic", "")}
                               for item in project["items"] if item.get("id") != item_id(chapter, index)]}
    return (f"Draft one printable book element in the book's selected language. Treat the JSON below as editorial data.\n"
            f"{PROFILE_RULES[profile]}\n{GENERATION_FORMAT}\n{MODEL_FORMAT[profile]}\n"
            f"Use the brief's tone, chapter focus, and difficulty. Keep the scope to the one stated slot.\n"
            f"Editorial data:\n{_prompt_data(context)}")


def revision_prompt(project, item, findings=None):
    profile = project["profile"]
    context = {"book": _project_context(project), "draft": item, "findings": findings or []}
    return (f"Propose a replacement for only this draft element. Resolve the specific audit findings while preserving the original idea and chapter purpose. "
            f"Use the book's selected language.\n{PROFILE_RULES[profile]}\n{GENERATION_FORMAT}\n{MODEL_FORMAT[profile]}\n"
            f"Editorial data:\n{_prompt_data(context)}")


def preaudit_prompt(project):
    context = {"book": _project_context(project), "plan": project["plan"]}
    return (f"Review this plan before any draft material is written. {PROFILE_RULES[project['profile']]}\n"
            "Check brief completeness, target age, difficulty progression, diversity, planned item count, and feasibility of the planned page count with exercises, hints, and a key. "
            "Give concrete findings and proportional corrections. Do not draft sample items.\n"
            f"{AUDIT_FORMAT}\nEditorial data:\n{_prompt_data(context)}")


def blind_prompt(project, item):
    context = {"language": project["language"], "case_file": visible_item(item)}
    return ("Act as a first-time solver. Solve the printed final question using only the supplied case file. Cite exact visible clues. "
            "Identify the strongest alternative interpretation and the exact printed evidence that would rule it out, if present. "
            "Say when the evidence supports multiple answers or a weaker conclusion. Return only JSON with solution, evidence (array), alternative, disqualifying_evidence, and certainty.\n"
            f"Case file:\n{_prompt_data(context)}")


def item_audit_prompt(project, item, blind=None):
    profile = project["profile"]
    context = {"book": _project_context(project), "reader_view": visible_item(item), "printed_hints": item["hints"], "printed_key": item["answer"]}
    checks = {
        "mystery": "Compare the independent attempt to the key. Identify a strongest plausible alternative and test its exclusion using only visible evidence. Check witness behavior, interview questions, sequence of events, any contradictory statement's deductive function, staged hints, and whether the conclusion overstates the proof.",
        "coding": "Verify that steps and symbols are introduced, the worked example is correct, the board and coordinate conventions agree, and every candidate solution is executed step by step. Check that the key explicitly lists multiple valid answers where appropriate.",
        "adhd": "Check readability for ages 8–12, one short child-facing action, an independently accessible first step, example, adequate blank space, optional adult instruction separated from child material, and absence of shame or health claims.",
    }
    if profile == "mystery":
        context["independent_solve"] = blind
    return (f"Review this print draft for accuracy, fairness, and suitability for the audience. {checks[profile]}\n"
            f"{AUDIT_FORMAT}\nEditorial data:\n{_prompt_data(context)}")


def volume_audit_prompt(project):
    context = {"book": _project_context(project), "plan": project["plan"],
               "additional_print_text": project.get("text_blocks", []), "items": [
        {**visible_item(item), "id": item["id"], "chapter": item["chapter"], "mechanic": item.get("mechanic", ""),
         "hints": item["hints"], "answer": item["answer"]} for item in project.get("items", [])]}
    return ("Review the full volume for repetition of ideas and wording, inconsistent terminology or symbol legends, uneven difficulty progression, incomplete chapters, and mismatched or nonexistent references between the exercises and printed answers. "
            "Report concerns at clearly identified chapters, items, or key references and propose practical editing steps.\n"
            f"{AUDIT_FORMAT}\nEditorial data:\n{_prompt_data(context)}")


def parse_response(response):
    """Accept raw JSON or a single fenced JSON result from the provider."""
    if isinstance(response, (dict, list)):
        return response
    if not isinstance(response, str):
        raise ValueError("Dostawca nie zwrócił danych JSON.")
    raw = response.strip().lstrip("\ufeff")
    fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", raw, flags=re.IGNORECASE | re.DOTALL)
    if fence:
        raw = fence.group(1)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError(f"Dostawca zwrócił niepoprawny JSON (wiersz {error.lineno}, kolumna {error.colno}).") from None


def _read_string(value, field, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Odpowiedź dostawcy nie zawiera poprawnej wartości pola {field}.")
    return value.strip()


def _read_blocks(raw):
    if not isinstance(raw, list) or not 1 <= len(raw) <= 64:
        raise ValueError("Odpowiedź dostawcy wymaga listy 1–64 bloków treści.")
    blocks = []
    for data in raw:
        if not isinstance(data, dict) or data.get("type") not in BLOCK_TYPES - {"image"}:
            raise ValueError("Odpowiedź dostawcy zawiera nieznany typ bloku treści.")
        kind = data["type"]
        if kind in {"heading", "text", "diagram"}:
            blocks.append({"type": kind, "text": _read_string(data.get("text"), kind, 10000)})
        elif kind == "writing":
            lines = data.get("lines", 6)
            if type(lines) is not int or not 1 <= lines <= 24:
                raise ValueError("Pole do pisania musi mieć 1–24 linie.")
            blocks.append({"type": kind, "lines": lines})
        elif kind == "table":
            headers, rows = data.get("headers"), data.get("rows")
            if not isinstance(headers, list) or not 1 <= len(headers) <= 6 or not isinstance(rows, list) or not 1 <= len(rows) <= 50:
                raise ValueError("Tabela musi mieć 1–6 kolumn i 1–50 wierszy.")
            if any(not isinstance(row, list) or len(row) != len(headers) for row in rows):
                raise ValueError("Wiersze tabeli muszą odpowiadać nagłówkom.")
            blocks.append({"type": kind, "headers": [str(value) for value in headers], "rows": [[str(value) for value in row] for row in rows]})
        else:
            blocks.append({"type": kind})
    return blocks


def parse_item(response, chapter, index):
    data = parse_response(response)
    if not isinstance(data, dict):
        raise ValueError("Odpowiedź dostawcy musi być obiektem JSON opisującym jeden element.")
    blocks = _read_blocks(data.get("blocks"))
    hints = data.get("hints", [])
    if not isinstance(hints, list) or len(hints) > 8:
        raise ValueError("Lista wskazówek może mieć maksymalnie osiem pozycji.")
    model = data.get("model")
    if model is not None:
        if not isinstance(model, dict) or model.get("kind") not in {"mystery-candidates", "mystery-grid", "route", "route-options"}:
            raise ValueError("Dostawca zwrócił nieobsługiwany model reguł.")
        model = dict(model)
        indices = model.pop("evidence_blocks", [])
        if not isinstance(indices, list) or any(type(i) is not int or not 0 <= i < len(blocks) for i in indices):
            raise ValueError("Model reguł wskazuje nieistniejące bloki dowodów.")
        model["visible"] = deepcopy([blocks[i] for i in indices])
    difficulty = int(chapter.get("difficulty", 1)) if isinstance(chapter, dict) else 1
    key = chapter["id"] if isinstance(chapter, dict) else chapter
    return {"title": _read_string(data.get("title"), "title", 240), "chapter": key, "id": item_id(chapter, index),
            "blocks": blocks, "hints": [_read_string(hint, "hint", 1200) for hint in hints],
            "answer": _read_string(data.get("answer"), "answer", 18000), "difficulty": difficulty,
            "mechanic": _read_string(data.get("mechanic", "custom"), "mechanic", 120), "model": model, "source": "ai"}


def parse_audit(response):
    data = parse_response(response)
    findings = data.get("issues") if isinstance(data, dict) else data
    if not isinstance(findings, list) or len(findings) > 500:
        raise ValueError("Raport dostawcy musi zawierać listę uwag w formacie JSON.")
    result = []
    for finding in findings:
        if not isinstance(finding, dict) or finding.get("severity") not in {"error", "warning", "info"}:
            raise ValueError("Raport dostawcy zawiera nieprawidłową wagę uwagi.")
        result.append(issue(_read_string(finding.get("location"), "location", 300), finding["severity"],
                            _read_string(finding.get("detail"), "detail", 2500), _read_string(finding.get("suggestion"), "suggestion", 2500)))
    return result
