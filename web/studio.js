"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const state = {
  bootstrap: null, route: {}, projects: [], project: null, providers: null, item: null,
  ui: localStorage.getItem("kdp-ui") === "en" ? "en" : "pl", page: 1, section: "all", guides: "1",
  dirty: null, saveTimer: null, saveChain: Promise.resolve(), saved: "", previewSerial: 0, jobTimer: null,
  providerTests: new Map(), spread: false, empikTarget: null, idea: 0, focus: false,
};
const tr = (pl, en) => state.ui === "pl" ? pl : en;
const escape = value => String(value ?? "").replace(/[&<>"']/g, char => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[char]);
const selected = (value, wanted) => String(value) === String(wanted) ? " selected" : "";
const icons = {
  shelf: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M8 9v11"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="m19 13 2 1-2 4-2-1-2 2-1 2h-4l-1-2-2-2-2 1-2-4 2-1v-2l-2-1 2-4 2 1 2-2 1-2h4l1 2 2 2 2-1 2 4-2 1z"/>',
  book: '<path d="M3 4c4-1 7 0 9 2 2-2 5-3 9-2v15c-4-1-7 0-9 2-2-2-5-3-9-2zM12 6v15"/>',
  file: '<path d="M6 3h8l4 4v14H6zM14 3v5h5M9 12h6M9 16h6"/>',
  arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
  left: '<path d="m15 6-6 6 6 6"/>',
  right: '<path d="m9 6 6 6-6 6"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
  down: '<path d="M12 3v12m-5-5 5 5 5-5M5 16v4h14v-4"/>',
  stamp: '<path d="M5 14h14v6H5zM9 14V9a3 3 0 0 1 6 0v5M7 17h10"/>',
  cross: '<path d="m6 6 12 12M6 18 18 6"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c5 4 5 14 0 18-5-4-5-14 0-18z"/>',
  upload: '<path d="M12 17V5m-5 5 5-5 5 5M5 16v4h14v-4"/>',
  edit: '<path d="m15 5 4 4M5 19l2-6 9-9 4 4-9 9z"/>',
  clock: '<circle cx="12" cy="12" r="8"/><path d="M12 7v5l3 2"/>',
  expand: '<path d="M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v5m4-5v5"/>',
  shuffle: '<path d="M4 7h3c5 0 5 10 10 10h3m-3-3 3 3-3 3M4 17h3c5 0 5-10 10-10h3m-3-3 3 3-3 3"/>',
  color: '<path d="M12 3a9 9 0 1 0 0 18h1a2 2 0 0 0 1-3.7 1.7 1.7 0 0 1 1-3.1h1.7A4.3 4.3 0 0 0 21 9.9C20.8 6.1 16.8 3 12 3Z"/><circle cx="7.5" cy="11" r=".7"/><circle cx="10" cy="7.5" r=".7"/><circle cx="15" cy="7.5" r=".7"/>',
};
const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">${icons[name] || ""}</svg>`;
const bookArt = {
  mystery: '<circle cx="69" cy="51" r="30"/><circle cx="69" cy="51" r="21"/><path d="M48 51h42M69 30v42m-30 9-21 17M91 28l21-19M55 65l28-28m-28 0 28 28"/>',
  coding: '<path d="M15 66h30V39h30V17h27M27 81h34V56h30M24 28h20M65 71h39M13 54h18"/><circle cx="15" cy="66" r="4"/><circle cx="102" cy="17" r="4"/><circle cx="93" cy="55" r="4"/>',
  adhd: '<path d="M18 69c5-25 16 22 28-2s18-41 31-23 27-16 30-28M19 54c5-25 16 22 28-2s18-41 31-23 27-16 30-28M16 85c5-25 16 22 28-2s18-41 31-23 27-16 30-28"/>',
};
const action = (label, name, glyph = "", type = "", extra = "") => `<button type="button" class="button ${type}" data-action="${name}" ${extra}>${glyph ? icon(glyph) : ""}${escape(label)}</button>`;
const iconButton = (label, name, glyph, extra = "") => `<button type="button" class="icon-button" aria-label="${escape(label)}" title="${escape(label)}" data-action="${name}" ${extra}>${icon(glyph)}</button>`;
const tag = (text, kind = "") => `<span class="tag ${kind}">${escape(text)}</span>`;
const flag = (condition, word = "disabled") => condition ? word : "";
const field = (label, control, wide = false) => `<label class="field ${wide ? "wide" : ""}"><span>${escape(label)}</span>${control}</label>`;
const input = (name, value, type = "text", extra = "") => `<input name="${name}" type="${type}" value="${escape(value)}" ${extra}>`;
const area = (name, value, rows = 3, extra = "") => `<textarea name="${name}" rows="${rows}" ${extra}>${escape(value)}</textarea>`;
const select = (name, value, choices, extra = "") => `<select name="${name}" ${extra}>${choices.map(([id, title]) => `<option value="${escape(id)}"${selected(id, value)}>${escape(title)}</option>`).join("")}</select>`;
const languages = () => [["en", "English (US)"], ["pl", "Polski"]];
const chapters = () => state.project.plan.map(chapter => [chapter.id, chapter.title]);
const href = (tab, id = state.project.id) => `#/project/${id}/${tab}`;
const projectUrl = (part = "") => `/api/projects/${state.project.id}${part ? "/" + part : ""}`;
const isEmpik = (project = state.project) => project?.channel === "empik";
const isInvestigation = (project = state.project) => Boolean(project?.investigation);
const facingPages = () => isEmpik() || isInvestigation();
const localePairs = values => Object.entries(values).map(([id, names]) => [id, tr(...names)]);
const caseName = item => `${tr("Sprawa", "Case")} ${String(item.slot).padStart(2, "0")}`;
const materialUrl = (file, download = false) => `${projectUrl("case-material")}?file=${encodeURIComponent(file)}${download ? "&download=1" : ""}`;
const empikFormatChoices = () => Object.entries(state.bootstrap.empik.formats).map(([name, trim]) => [name, `${name} · ${trim.join(" × ")} mm`]);
const ideas = [
  ["mystery", "List bez adresata", "The Unaddressed Letter", "Zaplanuj sprawy, w których drobne różnice między listem a zeznaniem zmieniają znaczenie dowodu.", "Plan cases where small differences between a letter and a witness statement change the meaning of the evidence."],
  ["coding", "Robot w bibliotece", "Robot in the Library", "Ułóż ćwiczenia, w których robot porządkuje książki za pomocą sekwencji, pętli i warunków.", "Design exercises where a robot shelves books using sequences, loops, and conditions."],
  ["adhd", "Pięć minut na start", "Five Minutes to Begin", "Przygotuj krótkie ćwiczenia, które pomagają dzieciom wybrać pierwszy krok w codziennym zadaniu.", "Build short activities that help children choose the first step of an everyday task."],
  ["mystery", "Ostatni gość w muzeum", "The Museum’s Last Visitor", "Zaplanuj zagadki oparte na opisach eksponatów, zapisach zwiedzania i porównywaniu zeznań.", "Plan puzzles around exhibit labels, visitor records, and conflicting accounts."],
  ["coding", "Mapa wyspy robotów", "Robot Island Map", "Zaprojektuj trasy na siatce, w których różne poprawne programy prowadzą do tego samego celu.", "Design grid routes where different valid programs lead to the same destination."],
  ["adhd", "Projekt małych zwycięstw", "Small Wins Project", "Ułóż zadania, które pomagają dzieciom podzielić domową rutynę na kroki i zauważyć wykonany etap.", "Create activities that help children break a home routine into steps and notice their progress."],
];
const coverPalettes = [
  ["Atrament", "Ink", "#172642", "#FFF0CE"], ["Kobalt", "Cobalt", "#2242AB", "#FFF7DA"],
  ["Papier", "Paper", "#EEDDB8", "#26363E"], ["Sosna", "Pine", "#164938", "#E3F8C0"],
];

async function api(url, data, method = "POST") {
  const options = {};
  if (data !== undefined) {
    options.method = method;
    options.headers = {"X-Studio-Token": state.bootstrap.token};
    if (data instanceof Blob) {
      options.body = data;
    } else {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(data);
    }
  }
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const error = new Error(body.error || `HTTP ${response.status}`);
    error.code = body.code;
    error.status = response.status;
    throw error;
  }
  return response.headers.get("Content-Type").includes("application/json") ? response.json() : response;
}

function toast(message, error = false) {
  const node = document.createElement("div");
  node.className = "toast" + (error ? " error" : "");
  node.textContent = message;
  $("#notifications").append(node);
  setTimeout(() => node.remove(), error ? 8500 : 3600);
}

function localizedError(error) {
  const errors = {
    no_provider: tr("Wybierz połączenie dla tej funkcji w ustawieniach Dostawcy AI.", "Choose a connection for this function in AI providers."),
    timeout: tr("Dostawca przekroczył limit czasu. Zwiększ limit lub spróbuj ponownie.", "Provider timed out. Increase the timeout or retry."),
  };
  return errors[error.code] || error.message;
}

function nav(label, target, glyph, current) {
  return `<a class="nav-item" href="${target}" ${current ? 'aria-current="page"' : ""}>${icon(glyph)}${escape(label)}</a>`;
}

function renderShell() {
  const route = state.route;
  document.documentElement.lang = state.ui;
  $(".skip").textContent = tr("Przejdź do treści", "Skip to content");
  $("#sidebar").innerHTML = `
    <a class="brand" href="#/"><img src="/mark.svg" alt=""><span><strong>Publishing Studio</strong></span></a>
    <p class="nav-label">${tr("Pracownia", "Workspace")}</p>
    <nav aria-label="${tr("Pracownia", "Workspace")}">
      ${nav(tr("Biblioteka", "Library"), "#/", "shelf", route.view === "home")}
      ${nav(tr("Kosz", "Trash"), "#/trash", "trash", route.view === "trash")}
      <button class="nav-item" data-action="new">${icon("plus")}${tr("Nowy projekt", "New project")}</button>
      ${state.project ? nav(tr("Otwarty projekt", "Open project"), href("brief"), "book", route.view === "project") : ""}
    </nav>
    <div class="sidebar-bottom">
      ${nav(tr("Dostawcy AI", "AI providers"), "#/providers", "settings", route.view === "providers")}
      <div class="environment"><span class="dot"></span>${tr("Serwer lokalny", "Local server")}</div>
    </div>`;
  $("#topbar").innerHTML = `
    <div class="crumbs"><a href="#/">Studio</a>${icon("right")}<strong>${escape(route.view === "project" && state.project ? state.project.title : route.view === "providers" ? tr("Dostawcy AI", "AI providers") : route.view === "trash" ? tr("Kosz", "Trash") : tr("Biblioteka", "Library"))}</strong></div>
    <div class="tools">${route.view === "project" ? '<span id="save-state" class="save-state" role="status"></span>' : ""}
    <select class="language" id="ui-language" aria-label="${tr("Język interfejsu", "Interface language")}"><option value="pl"${selected(state.ui, "pl")}>PL</option><option value="en"${selected(state.ui, "en")}>EN</option></select></div>`;
  updateSaveState();
}

function ideaCard() {
  const [profile, title, english, brief, englishBrief] = ideas[state.idea];
  return `<article class="idea-sheet" aria-live="polite">
    <div class="idea-label">${icon("edit")}${tr("Zalążek książki", "Book idea")}</div>
    <p class="idea-title">${escape(tr(title, english))}</p>
    <p class="idea-brief">${escape(tr(brief, englishBrief))}</p>
    <div class="actions">
      ${action(tr("Losuj pomysł", "Shuffle idea"), "shuffle-idea", "shuffle")}
      ${action(tr("Rozwiń w projekt", "Start a project"), "use-idea", "arrow", "primary", `data-profile="${profile}"`)}
    </div>
  </article>`;
}

function libraryRows(trashed = false) {
  return state.projects.map(project => `<tr data-project-id="${project.id}">
    <td>${trashed ? `<strong>${escape(project.title)}</strong>` : `<a href="${href("brief", project.id)}">${escape(project.title)}</a>`}
      ${tag(isEmpik(project) ? "Empik Selfpublishing" : "Amazon KDP", isEmpik(project) ? "good" : "")}${project.demo ? tag("Demo") : ""}</td>
    <td>${escape(state.bootstrap.profiles[project.profile].label)}</td><td>${project.language === "pl" ? "PL" : "EN-US"}</td>
    <td>${project.pages}</td><td>${new Intl.DateTimeFormat(state.ui, {dateStyle: "medium"}).format(new Date(project.deleted_at || project.updated))}</td>
    <td><div class="library-actions">${trashed
      ? action(tr("Przywróć", "Restore"), "restore-project", "clock", "", `data-id="${project.id}"`)
      : `<a class="icon-button" href="${href("brief", project.id)}" aria-label="${tr("Otwórz projekt", "Open project")}">${icon("arrow")}</a>${iconButton(tr("Przenieś do Kosza", "Move to Trash"), "trash-project", "trash", `data-id="${project.id}"`)}`}</div></td>
  </tr>`).join("");
}

function libraryTable(trashed = false) {
  const rows = libraryRows(trashed);
  const empty = trashed ? tr("Kosz jest pusty.", "Trash is empty.")
    : tr("Utwórz projekt lub otwórz demonstrację z wybranego profilu.", "Create a project or open a demo from a profile above.");
  return `<div class="table-wrap library-table">${rows ? `<table><thead><tr><th>${tr("Tytuł", "Title")}</th><th>${tr("Profil", "Profile")}</th><th>${tr("Język", "Language")}</th><th>${tr("Plan stron", "Planned pages")}</th><th>${trashed ? tr("Usunięto", "Removed") : tr("Zmieniono", "Updated")}</th><th><span class="sr-only">${tr("Działania", "Actions")}</span></th></tr></thead><tbody>${rows}</tbody></table>`
    : `<p class="empty">${icon(trashed ? "trash" : "shelf")}${empty}</p>`}</div>`;
}

function renderTrash() {
  return `<div class="content">
    <div class="masthead"><div><h1>${tr("Kosz projektów", "Project trash")}</h1>
      <p>${tr("Przywróć projekt, aby znów pojawił się w Bibliotece.", "Restore a project to return it to the Library.")}</p></div>
      <a class="button" href="#/">${icon("left")}${tr("Wróć do Biblioteki", "Back to Library")}</a>
    </div>${libraryTable(true)}
  </div>`;
}

function renderHome() {
  const titles = {
    mystery: tr("Akta czytelnika i dedukcja", "Case files and deduction"),
    coding: tr("Pętle, warunki i debugowanie", "Loops, conditions and debugging"),
    adhd: tr("Rutyny i małe kroki", "Routines and small steps"),
  };
  const profiles = Object.entries(state.bootstrap.profiles).map(([id, profile]) => `
    <article class="profile">
      <div class="art ${id}" aria-hidden="true">
        <div class="book ${id}"><span class="book-title">${escape(id === "mystery" ? state.bootstrap.mystery.titles[state.ui][0] : profile.title[state.ui])}</span><svg class="book-illustration" viewBox="0 0 115 100" fill="none" stroke="currentColor" stroke-width="1.1">${bookArt[id]}</svg><small>Publishing Studio</small></div>
        <div class="art-corner">${icon("book")}</div>
      </div>
      <div class="profile-body"><h3>${escape(profile.label)}</h3><p>${titles[id]}</p>
        <div class="tags">${tag(`${profile.width} × ${profile.height}″`)}${id === "mystery" ? tag(tr("Sprawa 00 + 2 sprawy", "Case 00 + 2 cases")) : tag(`${profile.pages} ${tr("str.", "pp.")}`) + tag(tr("8–12 lat", "Ages 8–12"))}</div>
        <div class="actions">${action(id === "mystery" ? tr("Utwórz próbkę", "Create a sample") : tr("Utwórz projekt", "Create project"), "new", "plus", "", `data-profile="${id}"`)}${action(tr("Otwórz demo", "Open demo"), "demo", "arrow", "", `data-profile="${id}"`)}</div>
      </div>
    </article>`).join("");
  return `<div class="content library">
    <header class="library-hero"><div class="library-intro"><div class="overline">${icon("book")}${tr("Pracownia książek papierowych", "Paperback workshop")}</div>
      <h1>${tr("Biblioteka projektów", "Project library")}</h1>
      <p>${tr("Od pierwszego szkicu do papierowego wydania w Amazon KDP lub Empiku.", "From first draft to a paperback on Amazon KDP or Empik.")}</p>
      ${action(tr("Nowy projekt", "New project"), "new", "plus", "primary")}</div>
      <div id="book-idea">${ideaCard()}</div>
    </header>
    <section aria-labelledby="profiles-title"><div class="section-head"><h2 id="profiles-title">${tr("Profile książek", "Book profiles")}</h2></div>
      <div class="profiles">${profiles}</div>
    </section>
    <section aria-labelledby="projects-title"><div class="section-head"><h2 id="projects-title">${tr("Ostatnie projekty", "Recent projects")}</h2><span class="muted small">${state.projects.length}</span></div>
      ${libraryTable()}
    </section>
    <div class="footline"><span>${tr("Projekty zapisują się automatycznie na tym komputerze.", "Projects save automatically on this computer.")}</span><span>Windows</span></div>
  </div>`;
}

function tabs() {
  const labels = [
    ["brief", tr("Brief", "Brief"), "file"], ["interior", tr("Wnętrze", "Interior"), "book"],
    ["audit", tr("Audyt", "Audit"), "check"], ["cover", tr("Okładka", "Cover"), "layers"],
    ...(!isEmpik() ? [["export", tr("Eksport", "Export"), "down"]] : []),
    ["publication", tr("Publikacja", "Publication"), "stamp"], ["history", tr("Historia", "History"), "clock"],
  ];
  return `<nav class="tabs" aria-label="${tr("Narzędzia projektu", "Project tools")}">${labels.map(([id, label, glyph]) =>
    `<a href="${href(id)}" ${id === state.route.tab ? 'aria-current="page"' : ""}>${icon(glyph)}${label}</a>`
  ).join("")}</nav>`;
}

function issueList(issues, item) {
  if (!issues?.length) return `<p class="muted small">${tr("Audyt nie zgłosił uwag.", "No findings reported.")}</p>`;
  return `<ul class="issues">${issues.map(issue => `<li class="${["error", "blocker", "critical"].includes(issue.severity) ? "error" : ""}">
    <div class="inline">${tag(severityLabel(issue.severity), issue.severity === "error" ? "bad" : "warn")}<span class="issue-location">${escape(issue.location)}</span></div>
    <p>${escape(issue.detail)}</p>${issue.suggestion ? `<p class="muted">${escape(issue.suggestion)}</p>` : ""}
    ${item && item.casefile.documents.some(doc => doc.id === issue.document) ? action(
      tr(`Otwórz materiał ${issue.document}`, `Open exhibit ${issue.document}`), "open-case-finding", "edit", "",
      `data-id="${escape(item.id)}" data-document="${escape(issue.document)}"`) : ""}
  </li>`).join("")}</ul>`;
}

function severityLabel(severity) {
  return {error: tr("Błąd", "Error"), warning: tr("Zalecenie", "Recommendation"), info: tr("Informacja", "Note"),
    manual: tr("Kontrola ręczna", "Manual check"), pass: tr("Sprawdzono", "Passed")}[severity] || severity;
}

function auditSummary(value, current, item) {
  if (!value?.at) return `<p class="muted small">${tr("Brak raportu dla tej wersji.", "No report for this version.")}</p>`;
  return `<div class="inline">${tag(current ? tr("Aktualny", "Current") : tr("Nieaktualny", "Outdated"), current ? "good" : "warn")}
    ${tag(value.source === "demo" ? tr("Kontrola demonstracyjna", "Demo checks") : value.source)}
    <time class="muted small" datetime="${escape(value.at)}">${new Date(value.at).toLocaleString(state.ui)}</time></div>
    ${value.blind ? `<details class="case-audit-attempt"><summary>${tr("Niezależna próba rozwiązania", "Independent attempt")}</summary>
      <p><strong>${escape(value.blind.verdict || tr("Brak rozstrzygnięcia", "No verdict"))}</strong> · ${escape(value.blind.citations.join(", "))}</p>
      <p>${escape(value.blind.reasoning)}</p><p>${escape(value.blind.alternative)}</p></details>` : ""}
    ${issueList(value.issues, item)}`;
}

function projectHead() {
  const p = state.project;
  return `<header class="masthead project-head">
    <div class="project-identity"><p class="edition-channel">${icon("book")}${isEmpik(p) ? "Empik Selfpublishing" : "Amazon KDP"}</p>
    <h1>${escape(p.title)}</h1><div class="tags">
      ${tag(state.bootstrap.profiles[p.profile].label)}<span id="project-language" class="tag">${p.language === "pl" ? "PL" : "EN-US"}</span>
      <span id="project-print-tags" class="inline">${projectPrintTags(p)}</span>
      ${p.demo ? tag(tr("Dane demonstracyjne", "Demo content"), "warn") : ""}
      ${p.ready ? tag(tr("Gotowe do publikacji", "Ready to publish"), "good") : ""}
    </div></div>
    <div class="project-side"><div id="project-progress">${projectProgress(p)}</div>
      ${iconButton(tr("Cofnij zmianę", "Undo last edit"), "undo", "clock", flag(!p.history.length))}</div>
  </header>`;
}

function projectProgress(project) {
  const total = project.items.length;
  const approved = Object.values(project.item_states).filter(item => item.approved).length;
  const label = isInvestigation(project) ? tr("Zatwierdzone sprawy", "Approved cases") : tr("Zatwierdzone elementy", "Approved items");
  return `<span>${label}</span><strong>${approved}<span> / ${total}</span></strong>
    <progress aria-label="${label}" value="${approved}" max="${Math.max(total, 1)}"></progress>`;
}

function projectPrintTags(project) {
  const format = isEmpik(project)
    ? `${project.empik.format} · ${state.bootstrap.empik.formats[project.empik.format].join(" × ")} mm`
    : `${project.settings.width} × ${project.settings.height}″`;
  const count = project.investigation?.stage === "sample"
    ? tr("Próbka · 3 sprawy", "Sample · 3 cases") : `${project.settings.pages} ${tr("str. w planie", "planned pp.")}`;
  return `${isEmpik(project) ? tag("Empik Selfpublishing") : ""}${tag(format)}${tag(count)}`;
}

function renderPrintSettings(project) {
  const s = project.settings;
  if (isEmpik(project)) {
    const e = project.empik;
    return `<div class="form-grid" data-patch="settings">
      ${field(tr("Planowana liczba stron", "Planned pages"), input("pages", s.pages, "number", 'min="30" max="650"'))}
    </div><div class="form-grid" data-patch="empik-print">
      ${field(tr("Format po obcięciu", "Trim format"), select("format", e.format, empikFormatChoices()))}
      ${field(tr("Dodatkowe puste strony", "Additional blank pages"), input("blank_pages", e.blank_pages, "number", 'min="0" max="620"'))}
      ${field(tr("Margines wewnętrzny (mm)", "Inner margin (mm)"), input("gutter_mm", e.gutter_mm, "number", 'min="5" max="60" step=".001"'))}
      ${field(tr("Minimalny grzbiet dla napisu (mm)", "Minimum spine width for text (mm)"), input("spine_text_min_mm", e.spine_text_min_mm, "number", 'min="0" max="50" step=".001"'))}
    </div><div class="tags">${tag("Creamy 70 g/m²")}${tag(tr("Wnętrze czarno-białe", "Black-and-white interior"))}${tag(tr("Spad 5 mm", "5 mm bleed"))}</div>`;
  }
  return `<div class="form-grid" data-patch="settings">
    ${field(tr("Szerokość (cale)", "Width (inches)"), input("width", s.width, "number", 'min="4" max="12" step=".001"'))}
    ${field(tr("Wysokość (cale)", "Height (inches)"), input("height", s.height, "number", 'min="4" max="12" step=".001"'))}
    ${field(tr("Planowana liczba stron", "Planned pages"), input("pages", s.pages, "number", 'min="24" max="828"'))}
    ${field(tr("Papier", "Paper"), select("paper", s.paper, [["white", tr("Biały", "White")], ["cream", tr("Kremowy", "Cream")], ["groundwood", "Groundwood"]]))}
    ${field(tr("Druk", "Ink"), select("ink", s.ink, [["bw", tr("Czarno-biały", "Black & white")], ["standard", tr("Kolor standardowy", "Standard color")], ["premium", tr("Kolor premium", "Premium color")]]))}
    ${field(tr("Wnętrze ze spadem", "Interior has bleed"), input("bleed", "1", "checkbox", flag(s.bleed, "checked")))}
    </div><div class="tags">${tag("Paperback")}${tag("Amazon.com")}${tag(tr("Od lewej do prawej", "Left to right"))}</div><div id="template-match"></div>`;
}

function mysteryParameters(settings) {
  const choices = localePairs(state.bootstrap.mystery.mechanisms);
  return `${field(tr("Sprawy w pełnym tomie (poza Sprawą 00)", "Cases in the full book, excluding Case 00"),
    input("case-target", settings.target, "number", 'min="2" max="60" required'))}
    <fieldset class="case-mechanisms"><legend>${tr("Typy zagadek", "Puzzle mechanisms")}</legend>
    ${choices.map(([id, name]) => `<label>${input("mechanism", id, "checkbox", flag(settings.mechanisms.includes(id), "checked"))}${escape(name)}</label>`).join("")}</fieldset>`;
}

function investigationPlan(project) {
  return `<section class="block stack"><h2>${tr("Plan śledztw", "Investigation plan")}</h2>
    <form id="case-parameters" class="stack">${mysteryParameters(project.investigation)}
      <div><button class="button" type="submit">${icon("check")}${tr("Zapisz zakres tomu", "Save book scope")}</button></div>
    </form>
  </section>`;
}

function legacySampleOffer() {
  return `<section class="block case-legacy"><div><h2>${tr("Próbka śledcza", "Investigation sample")}</h2>
    <p class="muted">${tr("Zacznij osobny projekt od Sprawy 00 i dwóch spraw do porównania.", "Start a separate project with Case 00 and two cases to compare.")}</p></div>
    ${action(tr("Utwórz próbkę z projektu", "Create sample from project"), "derive-investigation", "plus")}
  </section>`;
}

function renderBrief() {
  const p = state.project;
  const b = p.brief;
  return `<div class="columns">
    <div class="stack">
      <section class="block stack"><h2>${tr("Założenia książki", "Book brief")}</h2>
        <div class="form-grid" data-patch="brief">
          ${field(tr("Tytuł", "Title"), input("title", p.title), true)}
          ${field(tr("Podtytuł", "Subtitle"), input("subtitle", p.cover.subtitle, "text", 'maxlength="300"'), true)}
          ${field(tr("Autor", "Author"), input("author", p.author))}
          ${field(tr("Język książki", "Book language"), select("language", p.language,
            isInvestigation(p) ? languages().filter(([id]) => id === p.language) : languages()))}
          ${field(tr("Odbiorcy", "Audience"), input("audience", b.audience))}
          ${field(tr("Ton", "Tone"), input("tone", b.tone))}
          ${field(tr("Cel", "Goal"), area("goal", b.goal), true)}
          ${field(tr("Założenia i ograniczenia", "Constraints"), area("constraints", b.constraints), true)}
        </div>
      </section>
      ${isInvestigation(p) ? investigationPlan(p) : `<section class="block stack"><h2>${tr("Plan rozdziałów", "Chapter plan")}</h2>
        <div id="chapter-plan" class="stack" data-patch="plan">
          ${p.plan.map(chapter => `<div class="mini-row" data-chapter="${escape(chapter.id)}">
            ${field(tr("Nazwa rozdziału", "Chapter name"), input("chapter-title", chapter.title))}
            ${field(tr("Elementy", "Items"), input("chapter-count", chapter.count, "number", 'min="1" max="80"'))}
            ${field(tr("Trudność", "Difficulty"), input("chapter-difficulty", chapter.difficulty, "number", 'min="1" max="5"'))}
            ${iconButton(tr("Usuń rozdział", "Remove chapter"), "remove-chapter", "cross", `data-id="${chapter.id}" ${flag(p.plan.length < 2 || p.items.some(item => item.chapter === chapter.id))}`)}
            ${field(tr("Zakres rozdziału", "Chapter scope"), input("chapter-focus", chapter.focus), true)}
            ${chapter.list_heading ? field(tr("Nagłówek listy (opcjonalny)", "List heading (optional)"), input("chapter-list-heading", chapter.list_heading, "text", 'maxlength="100"'), true) : ""}
              <div class="wide">${action(tr("Dodaj tekst na stronie rozdziału", "Add text to chapter page"), "add-page-text", "plus", "", `data-target="chapter:${escape(chapter.id)}"`)}</div>
          </div>`).join("")}
        </div><div>${action(tr("Dodaj rozdział", "Add chapter"), "add-chapter", "plus")}</div>
      </section>`}
      ${p.profile === "mystery" && !isInvestigation(p) ? legacySampleOffer() : ""}
    </div>
    <div class="stack">
      <section class="block stack"><h2>${tr("Parametry wydania", "Print settings")}</h2>
        ${renderPrintSettings(p)}
      </section>
      <section class="block stack"><h2>${tr("Audyt założeń", "Brief audit")}</h2>
        <div class="actions">${action(tr("Audytuj brief", "Audit brief"), "audit-brief", "check", "primary")}
        ${action(tr("Zatwierdź brief", "Approve brief"), "approve-brief", "stamp", "", flag(!p.brief_current || p.brief_accepted))}</div>
        ${p.brief_accepted ? tag(tr("Brief zatwierdzony", "Brief approved"), "good") : ""}
        ${auditSummary(p.preaudit, p.brief_current)}
      </section>
    </div>
  </div>`;
}

function currentItem() {
  const items = state.project.items;
  return items.find(item => item.id === state.item) || items[0] || null;
}

function bookOutline() {
  const p = state.project;
  return `<nav class="block outline" aria-label="${tr("Spis treści", "Contents")}">
    <h2>${tr("Spis treści", "Contents")}</h2>
    ${p.plan.map(chapter => `<h3>${escape(chapter.title)}</h3>
      ${p.items.filter(item => item.chapter === chapter.id).sort((a, b) => isInvestigation(p) ? a.slot - b.slot : 0).map(item =>
        `<button type="button" data-action="pick-item" data-id="${escape(item.id)}" ${item.id === currentItem()?.id ? 'aria-current="true"' : ""}>${item.casefile ? `<span class="case-outline-no">${caseName(item)}</span>` : ""}${escape(item.title)} ${p.item_states[item.id]?.approved ? "✓" : ""}
        ${p.proposals[item.id] ? tag(tr("Propozycja", "Proposal"), "warn") : ""}</button>`).join("")}`).join("")}
  </nav>`;
}

function blockTypeOptions() {
  return [["heading", tr("Nagłówek", "Heading")], ["text", tr("Tekst", "Text")], ["table", tr("Tabela", "Table")],
    ["diagram", tr("Diagram tekstowy", "Text diagram")], ["writing", tr("Pole do pisania", "Writing area")],
    ["image", tr("Ilustracja", "Illustration")], ["pagebreak", tr("Podział strony", "Page break")],
    ["parent", tr("Wskazówka dla rodzica", "Parent tip")], ["caption", tr("Podpis", "Caption")]];
}

function editBlock(block, i) {
  const kind = block.type === "break" ? "pagebreak" : block.type;
  let editor;
  if (kind === "table") {
    editor = field(tr("Nagłówki (oddziel znakiem |)", "Headers (separate with |)"), input("headers", (block.headers || []).join(" | ")))
      + field(tr("Wiersze (znak | między komórkami)", "Rows (separate cells with |)"), area("rows", (block.rows || []).map(row => row.join(" | ")).join("\n")));
  } else if (kind === "writing") {
    editor = field(tr("Liczba linii", "Writing lines"), input("lines", block.lines || 6, "number", 'min="1" max="32"'));
  } else if (kind === "image") {
    editor = field(tr("Ilustracja z dysku", "Image from computer"), input("content-image", "", "file", 'accept="image/png,image/jpeg,image/webp"'))
      + (block.asset || block.file ? `<p class="muted small">${tr("Ilustracja wczytana", "Image loaded")}</p>` : "")
      + field(tr("Podpis ilustracji", "Image caption"), input("caption", block.caption));
  } else if (kind === "pagebreak") {
    editor = "";
  } else {
    editor = field(tr("Treść bloku", "Block content"), area("text", block.text ?? block.diagram, 3, 'class="edit-book"'));
  }
  return `<div class="edit-block" data-block="${i}">
    <div class="inline">${field(tr("Rodzaj bloku", "Block type"), select("type", kind, blockTypeOptions()))}
      ${iconButton(tr("Przesuń blok w górę", "Move block up"), "block-up", "left", `data-index="${i}" ${flag(i === 0)}`)}
      ${iconButton(tr("Przesuń blok w dół", "Move block down"), "block-down", "right", `data-index="${i}" ${flag(i === currentItem().blocks.length - 1)}`)}
      ${iconButton(tr("Usuń blok", "Remove block"), "block-delete", "cross", `data-index="${i}"`)}
    </div>${editor}
  </div>`;
}

function caseDocEditor(doc, open = false) {
  const identifier = escape(doc.id);
  return `<details class="case-document" data-document="${identifier}" data-asset="${escape(doc.asset)}"
    data-asset-source="${escape(doc.asset_source)}" ${flag(open, "open")}>
    <summary><span class="case-document-id">${identifier}</span><strong>${escape(doc.title || tr("Nowy materiał", "New exhibit"))}</strong></summary>
    <div class="form-grid">
      ${field(tr("Rodzaj", "Type"), select("doc-kind", doc.kind || "record", localePairs(state.bootstrap.mystery.document_types)))}
      ${field(tr("Tytuł materiału", "Exhibit title"), input("doc-title", doc.title, "text", 'maxlength="105" required'))}
      ${field(tr("Źródło widoczne w druku", "Source shown in print"), input("doc-source", doc.source, "text", 'maxlength="220" required'), true)}
      ${field(tr("Treść dowodu lub zeznania", "Evidence or statement"), area("doc-text", doc.text, 4, 'maxlength="1350" required'), true)}
      <details class="wide document-internal"><summary>${tr("Funkcja dowodu w dedukcji", "How the evidence is used")}</summary><div class="stack">
        ${field(tr("Co wyjaśnia ten materiał", "What this exhibit explains"), area("doc-role", doc.role, 2, 'maxlength="320" required'))}
        ${field(tr("Zgodne wersje · jedna w wierszu", "Compatible versions · one per line"), area("doc-fits", (doc.fits || []).join("\n"), 3))}
      </div></details>
      <div class="wide actions">
        ${action(tr("Ilustracja materiału · Nano Banana", "Exhibit illustration · Nano Banana"), "case-doc-illustration", "layers")}
        ${doc.asset ? action(tr("Usuń ilustrację", "Remove illustration"), "case-doc-remove-art", "cross") : ""}
        ${action(tr("Usuń materiał", "Remove exhibit"), "case-doc-remove", "trash", "danger")}
      </div>
    </div>
  </details>`;
}

function caseEditor(item) {
  const p = state.project;
  const file = item.casefile;
  const check = p.item_states[item.id];
  const audits = p.item_audits[item.id];
  const measured = p.playtests?.[item.id];
  const mechanism = tr(...state.bootstrap.mystery.mechanisms[file.mechanism]);
  return `<section class="block stack editor-paper case-editor" aria-label="${tr("Edytor sprawy", "Case editor")}">
    <header class="case-editor-heading">
      <div><p class="case-kicker">${caseName(item)}</p><h2>${escape(item.title)}</h2></div>
      <span id="item-status">${check.approved ? tag(tr("Zatwierdzona", "Approved"), "good") : ""}</span>
    </header>
    <p class="case-editor-meta">${escape(mechanism)} · ${tr("Trudność", "Difficulty")} ${item.difficulty}/5</p>
    <form id="casefile-form" class="stack" data-item="${escape(item.id)}" novalidate>
      <section class="stack"><h3>${tr("Akta czytelnika", "Reader file")}</h3>
        ${field(tr("Tytuł sprawy", "Case title"), input("case-title", item.title, "text", 'maxlength="160" required'))}
        ${field(tr("Otwarcie i anomalia", "Opening scene and anomaly"), area("case-opener", file.opener, 4, 'maxlength="1250" required'))}
        ${field(tr("Pytanie", "Question"), area("case-question", file.question, 2, 'maxlength="450" required'))}
        ${field(tr("Wersje do rozważenia · jedna w wierszu", "Possible versions · one per line"), area("case-candidates", file.candidates.join("\n"), 3, "required"))}
        ${field(tr("Pokaż wersje czytelnikowi", "Show candidate versions to the reader"),
          input("case-show-candidates", "1", "checkbox", flag(file.show_candidates !== false, "checked")))}
        <div class="stack" id="case-documents">${file.documents.map((doc, index) => caseDocEditor(doc, index === 0)).join("")}</div>
        <div>${action(tr("Dodaj materiał", "Add exhibit"), "case-doc-add", "plus", "", flag(file.documents.length >= 8))}</div>
      </section>
      <details class="case-editor-section">
        <summary>${tr("Notatnik autora", "Author's dossier")}</summary>
        <div class="stack">
          ${field(tr("Typ zagadki", "Puzzle mechanism"), select("case-mechanism", file.mechanism, localePairs(state.bootstrap.mystery.mechanisms)))}
          ${field(tr("Prawdziwy przebieg zdarzeń", "What actually happened"), area("case-truth", file.truth, 4, 'maxlength="4000" required'))}
          <div class="form-grid">
            ${field(tr("Poprawna wersja", "Correct version"), input("case-answer-candidate", file.answer_candidate, "text", "required"))}
            ${field(tr("Konkurencyjna wersja", "Rival version"), input("case-alternative-candidate", file.alternative_candidate, "text", "required"))}
          </div>
          ${field(tr("Dlaczego konkurencyjna wersja wydaje się wiarygodna", "Why the rival seems plausible"), area("case-alternative", file.alternative, 3, 'maxlength="1200" required'))}
          ${field(tr("Tok dedukcji · jeden krok w wierszu", "Deduction · one step per line"), area("case-deduction", file.deduction.join("\n"), 4, "required"))}
        </div>
      </details>
      <details class="case-editor-section">
        <summary>${tr("Wskazówki i klucz", "Hints and answer key")}</summary>
        <div class="stack">
          ${field(tr("Wskazówki · jedna w wierszu", "Hints · one per line"), area("case-hints", item.hints.join("\n"), 3, "required"))}
          ${field(tr("Rozwiązanie z uzasadnieniem", "Solution and reasoning"), area("case-answer", item.answer, 5, 'maxlength="1800" required'))}
        </div>
      </details>
      <div class="actions">
        <button type="submit" class="button primary">${icon("check")}${tr("Zapisz akta sprawy", "Save case file")}</button>
        ${action(tr("Przywróć zapisane pola", "Revert unsaved changes"), "case-revert", "", "", "hidden")}
        <span class="muted small" data-case-save role="status"></span>
      </div>
    </form>
    <details class="case-editor-section"><summary>${tr("Elementy dodatkowe", "Additional elements")}</summary>
      <div class="stack" data-patch="item">
        ${item.blocks.map(editBlock).join("")}
        <div class="actions">${action(tr("Dodaj blok", "Add block"), "block-add", "plus")}
          ${action(tr("Ilustracja we wnętrzu · Nano Banana", "Interior illustration · Nano Banana"), "open-illustration", "layers")}</div>
      </div>
    </details>
    <section class="stack case-audit-panel"><h3>${tr("Audyt sprawy", "Case audit")}</h3>
      <div class="actions">
        ${action(check.current ? tr("Audytuj sprawę ponownie", "Re-audit case") : tr("Audytuj sprawę", "Audit case"), "audit-item", "check")}
        ${action(tr("Zatwierdź sprawę", "Approve case"), "approve-item", "stamp", "",
          flag(!check.current || !audits?.independent || check.approved || audits.issues.some(entry => entry.severity === "error")))}
        ${action(tr("Wygeneruj propozycję", "Generate revision"), "regenerate", "layers")}
        ${item.slot > 2 ? action(tr("Usuń sprawę", "Remove case"), "delete-item", "trash", "danger") : ""}
      </div>
      <div id="item-report" class="stack">${auditSummary(audits, check.current, item)}</div>
    </section>
    <details class="case-editor-section"><summary>${tr("Test z czytelnikiem", "Reader playtest")}</summary>
      <form class="stack" id="case-playtest">
        ${field(tr("Zmierzony czas (min)", "Measured time (min)"), input("minutes", measured?.minutes ?? "", "number", 'min="1" max="240" step=".1" required'))}
        ${field(tr("Obserwacje z testu", "Playtest observations"), area("note", measured?.note, 2, 'maxlength="1000"'))}
        <div><button type="submit" class="button">${icon("clock")}${tr("Zapisz wynik testu", "Save playtest result")}</button></div>
      </form>
    </details>
    ${p.proposals[item.id] ? proposalView(item, p.proposals[item.id]) : ""}
  </section>`;
}

function itemEditor(item) {
  if (item.casefile) return caseEditor(item);
  const p = state.project;
  const approval = p.item_states[item.id];
  return `<section class="block stack editor-paper" aria-label="${tr("Edytor elementu", "Item editor")}">
    <div class="inline"><h2>${tr("Edytor", "Editor")}</h2><span id="item-status">${approval?.approved ? tag(tr("Zatwierdzony", "Approved"), "good") : ""}</span></div>
    <div class="form-grid" data-patch="item">
      ${field(tr("Tytuł elementu", "Item title"), input("item-title", item.title), true)}
      ${field(tr("Rozdział", "Chapter"), select("item-chapter", item.chapter, chapters()))}
      ${field(tr("Trudność", "Difficulty"), input("item-difficulty", item.difficulty, "number", 'min="1" max="5"'))}
      <div class="wide stack">${item.blocks.map(editBlock).join("")}</div>
      <div class="wide actions">${action(tr("Dodaj blok", "Add block"), "block-add", "plus")}
        ${action(tr("Ilustracja czarno-biała · Nano Banana", "Black-and-white illustration · Nano Banana"), "open-illustration", "layers")}</div>
      ${field(tr("Wskazówki (jedna w wierszu)", "Hints (one per line)"), area("item-hints", (item.hints || []).join("\n")), true)}
      ${field(tr("Klucz odpowiedzi", "Answer key"), area("item-answer", item.answer, 5), true)}
    </div>
    <div class="actions">
      ${action(tr("Audytuj ponownie", "Re-audit"), "audit-item", "check")}
      ${action(tr("Zatwierdź element", "Approve item"), "approve-item", "stamp", "", flag(!approval?.current || approval?.approved))}
      ${action(tr("Wygeneruj propozycję", "Generate revision"), "regenerate", "layers")}
      ${action(tr("Przesuń w górę", "Move up"), "move-up")}${action(tr("Przesuń w dół", "Move down"), "move-down")}
      ${action(tr("Usuń element", "Remove item"), "delete-item", "", "danger")}
    </div>
    <div id="item-report" class="stack">${auditSummary(p.item_audits[item.id], approval?.current)}</div>
    ${p.proposals[item.id] ? proposalView(item, p.proposals[item.id]) : ""}
  </section>`;
}

function proposalView(item, proposal) {
  const text = value => [value.title, ...(value.casefile ? [value.casefile.opener, value.casefile.question,
    ...value.casefile.documents.map(doc => `${doc.id} · ${doc.title}\n${doc.source}\n${doc.text}`),
    value.casefile.truth, value.casefile.alternative, ...value.casefile.deduction] : []),
    ...value.blocks.map(block => block.text || (block.rows || []).map(row => row.join(" | ")).join("\n") || block.type),
    ...(value.hints || []), value.answer].join("\n\n");
  return `<section class="stack"><h3>${tr("Porównanie propozycji", "Revision comparison")}</h3>
    <div class="compare"><div><strong>${tr("Bieżąca wersja", "Current version")}</strong><pre>${escape(text(item))}</pre></div>
    <div><strong>${tr("Propozycja", "Proposal")}</strong><pre>${escape(text(proposal.item))}</pre></div></div>
    ${auditSummary(proposal.audit, true)}
    <div class="actions">${action(tr("Zastosuj propozycję", "Apply revision"), "accept-proposal", "check", "primary")}
    ${action(tr("Odrzuć propozycję", "Discard revision"), "reject-proposal")}</div>
  </section>`;
}

function previewWidget(cover = false) {
  const sectionChoices = [["all", tr("Cała książka", "Full book")], ["reader", tr("Część czytelnika", "Reader pages")],
    ...(isInvestigation() ? [["hints", tr("Wskazówki", "Hints")]] : []), ["answer", tr("Klucz", "Answer key")]];
  return `<section id="preview" class="preview-card ${cover ? "cover-preview" : ""}" tabindex="-1" aria-label="${cover ? tr("Podgląd okładki", "Cover proof") : tr("Podgląd wnętrza", "Interior proof")}">
    <div class="proof-heading">${icon(cover ? "layers" : "book")}<h2>${cover ? tr("Próba okładki", "Cover proof") : tr("Próba wnętrza", "Interior proof")}</h2></div>
    <div class="preview-controls">
      ${cover ? "" : select("preview-section", state.section, sectionChoices, `aria-label="${tr("Część książki", "Book section")}"`)}
      ${previewPrintControls(cover)}
      ${cover ? `<span class="muted small">${tr("Tył · grzbiet · przód", "Back · spine · front")}</span>` : previewPager()}
      ${action(tr("Podgląd", "Preview"), "open-preview", "expand", "primary", 'aria-haspopup="dialog"')}
      ${cover ? "" : action(tr("Dodaj tekst", "Add text"), "add-page-text", "plus")}
      ${cover ? "" : action(tr("Układ strony", "Page layout"), "page-layout", "edit")}
      <a id="open-proof" class="button" href="${projectUrl("proof")}?part=${cover ? "cover" : "interior"}" target="_blank" rel="noopener">${icon("file")}${tr("Próbny PDF", "Proof PDF")}</a>
    </div>
    ${cover ? "" : `<div class="preview-controls">${previewJump('id="jump-page"')}</div>`}
    ${isEmpik() ? previewLegend(cover) : ""}
    <div class="preview-display"><span class="muted small">${tr("Skład podglądu…", "Laying out proof…")}</span></div>
    <div id="preview-info" class="preview-caption" role="status"></div>
  </section>`;
}

function previewPrintControls(cover) {
  if (!cover && !facingPages()) return "";
  const empik = isEmpik();
  const choices = [["0", tr("Bez prowadnic", "Hide guides")],
    ["1", empik ? tr("Prowadnice druku", "Print guides") : tr("Strefy szablonu", "Template zones")]];
  if (cover && !empik) choices.push(["reference", tr("Oryginalny szablon KDP", "Original KDP template")]);
  const guides = empik || cover ? select("preview-guides", state.guides, choices, `aria-label="${tr("Prowadnice druku", "Print guides")}"`) : "";
  const spread = facingPages() && !cover ? select("preview-spread", state.spread ? "1" : "0",
    [["0", tr("Pojedyncza strona", "Single page")], ["1", tr("Rozkładówka", "Facing pages")]],
    `aria-label="${tr("Układ podglądu", "Preview layout")}"`) : "";
  return guides + spread;
}

function previewLegend(cover) {
  return `<div class="print-legend${cover ? " print-legend-cover" : ""}"${state.guides === "1" ? "" : " hidden"}>
    <span class="guide-trim">${tr("Linia cięcia", "Trim line")}</span>
    <span class="guide-bleed">${tr("Spad 5 mm", "5 mm bleed")}</span>
    <span class="guide-gutter">${cover ? tr("Strefa bezpieczna", "Safe area") : tr("Margines przy grzbiecie", "Inner margin")}</span>
  </div>`;
}

function previewPager() {
  return `<div class="inline preview-pager">
    ${iconButton(tr("Poprzednia strona", "Previous page"), "previous-page", "left", "disabled")}
    <span class="pager-number" data-preview-page aria-live="polite">—</span>
    ${iconButton(tr("Następna strona", "Next page"), "next-page", "right", "disabled")}
  </div>`;
}

function previewJump(extra = "") {
  const label = tr("Przejdź do strony", "Jump to page");
  return `<select data-preview-jump aria-label="${label}" ${extra} disabled><option value="">${label}</option></select>`;
}

async function openLargePreview() {
  await flushSave();
  const cover = state.route.tab === "cover";
  const dialog = $("#large-preview");
  if (dialog.open) return;
  const empik = isEmpik();
  const fitSheet = empik || isInvestigation() && !cover && state.spread;
  const zoomOptions = [[1, tr("Dopasuj szerokość", "Fit width")], [1.25, "125%"], [1.5, "150%"], [2, "200%"]];
  if (fitSheet) zoomOptions.unshift(["fit", tr("Pokaż cały arkusz", "Fit whole sheet")]);
  dialog.classList.toggle("cover", cover);
  dialog.classList.toggle("spread", facingPages() && !cover && state.spread);
  dialog.innerHTML = `<header class="large-preview-header">
    <h2 id="large-preview-title">${cover ? tr("Podgląd okładki", "Cover preview") : tr("Podgląd wnętrza", "Interior preview")}</h2>
    ${iconButton(tr("Zamknij podgląd", "Close preview"), "close-preview", "cross", "autofocus")}
  </header>
  <div class="preview-controls">
    ${cover ? `<span class="muted small">${tr("Tył · grzbiet · przód", "Back · spine · front")}</span>` : previewPager() + previewJump()}
    ${cover ? "" : action(tr("Dodaj tekst", "Add text"), "add-page-text", "plus")}
    ${cover ? "" : action(tr("Układ strony", "Page layout"), "page-layout", "edit")}
    ${facingPages() ? previewPrintControls(cover) : ""}
    ${select("preview-zoom", fitSheet ? "fit" : 1, zoomOptions,
      `aria-label="${tr("Powiększenie podglądu", "Preview zoom")}"`)}
  </div>
  ${empik ? previewLegend(cover) : ""}
  <div class="large-preview-display${fitSheet ? " fit-sheet" : ""}" tabindex="0" aria-label="${cover ? tr("Obraz okładki", "Cover image") : tr("Obraz strony", "Page image")}">
    <span class="muted small">${tr("Skład podglądu…", "Laying out proof…")}</span>
  </div>`;
  dialog.showModal();
  await updatePreview();
}

function renderInterior() {
  const p = state.project;
  const item = currentItem();
  const sample = p.investigation?.stage === "sample";
  return `<section class="block stack drafting-tools">
    <div class="drafting-head"><h2>${sample ? tr("Grywalna próbka", "Playable sample") : tr("Generowanie treści", "Content generation")}</h2>
      ${action(tr("Tryb skupienia", "Focus mode"), "toggle-focus", "expand", "", `aria-pressed="${state.focus}"`)}</div>
    ${sample ? `<div class="case-sample-actions">
      <p>${tr(`Sprawa 00 i dwie różne sprawy · ${p.sample_checks.approved}/3 zatwierdzone`,
        `Case 00 and two different cases · ${p.sample_checks.approved}/3 approved`)}
        <span class="muted small">${tr(`Docelowy tom · ${p.investigation.target} spraw + Sprawa 00`,
          `Full book target · ${p.investigation.target} cases + Case 00`)}</span></p>
      <div class="actions"><a class="button" href="${href("publication")}">${tr("Materiały oferty", "Listing materials")}</a>
        ${action(tr("Przejdź do pełnego tomu", "Continue to the full book"), "promote-investigation", "arrow", "primary",
          flag(p.sample_checks.approved !== 3))}</div>
    </div>` : `
    ${!p.brief_accepted ? `<p class="banner warn">${tr("Przed generowaniem sprawdź założenia i zatwierdź brief.", "Audit and approve the brief before generating content.")} <a href="${href("brief")}">${tr("Otwórz brief", "Open brief")}</a></p>` : ""}
    <div class="actions">
      ${!isInvestigation(p) ? field(tr("Rozdział do generowania", "Chapter to generate"), select("generation-chapter", item?.chapter || p.plan[0]?.id, chapters(), 'id="generation-chapter"')) : ""}
      ${action(p.profile === "mystery" ? tr("Generuj sprawę", "Generate case") : tr("Generuj ćwiczenie", "Generate exercise"), "generate-one", "plus", "primary", flag(!p.brief_accepted))}
      ${!isInvestigation(p) ? action(tr("Generuj rozdział", "Generate chapter"), "generate-chapter", "book", "", flag(!p.brief_accepted)) : ""}
      ${action(tr("Uzupełnij cały tom", "Fill entire book"), "generate-volume", "layers", "", flag(!p.brief_accepted))}
      ${action(tr("Wygeneruj tom od nowa", "Regenerate book"), "rewrite-volume", "shuffle", "", flag(!p.brief_accepted || !p.items.length))}
    </div>`}
  </section><div class="editor-grid${state.focus ? " focused" : ""}">${bookOutline()}
    ${item ? itemEditor(item) : `<div class="block"><h2>${tr("Edytor", "Editor")}</h2><p class="muted">${tr("Wygeneruj pierwszy element, aby rozpocząć redakcję.", "Generate the first item to start editing.")}</p></div>`}
    ${previewWidget()}
  </div>`;
}

function renderAudit() {
  const p = state.project;
  const item = currentItem();
  const scoped = item?.casefile;
  const audit = item && p.item_audits[item.id];
  return `<div class="columns">
    <section class="block stack"><h2>${p.investigation?.stage === "sample" ? tr("Audyt próbki", "Sample audit") : tr("Audyt tomu", "Book audit")}</h2>
      <div class="actions">${action(p.investigation?.stage === "sample" ? tr("Audytuj próbkę", "Audit sample") :
        tr("Audytuj ponownie tom", "Re-audit book"), "audit-volume", "check", "primary", flag(!p.items.length))}
        ${action(tr("Zatwierdź wszystkie elementy", "Approve all items"), "approve-all", "stamp", "", flag(!p.items.length))}</div>
      ${auditSummary(p.volume_audit, p.volume_current)}
      <p class="muted small">${tr("Raport wspiera redakcję. Decyzję o zatwierdzeniu treści podejmujesz tutaj.", "Audit findings support editing. You approve the content here.")}</p>
    </section>
    <section class="block stack"><h2>${tr("Audyt elementu", "Item audit")}</h2>
    ${item ? `${field(tr("Element", "Item"), select("audit-item", item.id, p.items.map(entry => [entry.id, entry.casefile ? `${caseName(entry)} · ${entry.title}` : entry.title]), 'id="audit-select"'))}
      <div class="actions">${action(tr("Audytuj ponownie", "Re-audit"), "audit-item", "check")}${action(tr("Zatwierdź element", "Approve item"), "approve-item", "stamp", "",
        flag(!p.item_states[item.id]?.current || scoped && (!audit?.independent || audit.issues.some(entry => entry.severity === "error"))))}</div>
      ${auditSummary(audit, p.item_states[item.id]?.current, scoped ? item : undefined)}` : `<p class="muted">${tr("Po wygenerowaniu elementu jego raport pojawi się tutaj.", "Item reports appear here after generation.")}</p>`}
    </section>
  </div>`;
}

function compareCovers() {
  const project = state.project;
  const front = (variant, label) => `<div class="case-cover-option"><h3>${label}</h3>
    <img class="case-cover-thumb" width="155" src="${projectUrl("case-front")}?variant=${variant}&v=${encodeURIComponent(project.updated)}"
      data-cover-front="${variant}" alt="${label} · ${escape(project.title)}"></div>`;
  return `<section class="block stack case-cover-compare">
    <div><h2>${tr("Porównaj okładki", "Compare covers")}</h2><p class="muted small">${tr("Miniatury 155 px · wspólny tytuł, podtytuł i rozkładówka.", "155 px thumbnails · shared title, subtitle and spread.")}</p></div>
    <div class="case-cover-pair">${front("a", tr("A · Okładka wydania", "A · Edition cover"))}
      ${front("b", tr("B · Wersja porównawcza", "B · Alternate"))}</div>
    ${field(tr("Wgraj własną grafikę wariantu B", "Upload your artwork for B"),
      input("cover-image-b", "", "file", 'accept="image/png,image/jpeg,image/webp"'))}
    ${field(tr("Opis grafiki wariantu B (opcjonalnie)", "Artwork brief for B (optional)"), area("cover-alternate-directions", "", 2))}
    <div class="actions">
      ${action(tr("Wygeneruj B przez Nano Banana", "Generate B with Nano Banana"), "generate-nano-cover", "layers", "", 'data-variant="b"')}
      ${action(tr("Użyj wariantu B", "Use cover B"), "case-cover-swap", "shuffle")}
      <a class="button" href="${materialUrl("rozkladowka.png")}" target="_blank" rel="noopener">${tr("Otwórz wspólną rozkładówkę", "Open shared spread")}</a>
    </div>
  </section>`;
}

function renderCover() {
  const p = state.project;
  const c = p.cover;
  return `<div class="cover-workspace">${previewWidget(true)}<div class="stack">
    ${isInvestigation(p) ? compareCovers() : ""}
    <section class="block stack"><h2>${tr("Warstwy typograficzne", "Type layers")}</h2>
      <div class="form-grid" data-patch="cover">
        ${field(tr("Tytuł z przodu", "Front title"), input("title", p.title), true)}
        ${field(tr("Podtytuł", "Subtitle"), input("subtitle", c.subtitle))}
        ${field(tr("Autor", "Author"), input("author", p.author))}
        ${field(tr("Tekst z tyłu", "Back cover text"), area("back", c.back, 4), true)}
        ${field(tr("Tekst na grzbiecie (opcjonalny)", "Spine text (optional)"), input("spine", c.spine), true)}
        ${c.style !== "casefile" ? field(tr("Krój pisma", "Typeface"), select("font", c.font, [["serif", tr("Szeryfowy", "Serif")], ["sans", tr("Bezszeryfowy", "Sans serif")]])) : ""}
        ${field(tr("Rozmiar tytułu (pt)", "Title size (pt)"), input("title_size", c.title_size, "number", 'min="12" max="96"'))}
        ${field(tr("Rozmiar tekstu (pt)", "Body size (pt)"), input("body_size", c.body_size, "number", 'min="7" max="48"'))}
        ${field(tr("Rozmiar autora (pt)", "Author size (pt)"), input("author_size", c.author_size, "number", 'min="7" max="48"'))}
        ${field(tr("Kolor tła", "Background color"), input("background", c.background, "color"))}
        ${field(tr("Kolor pisma", "Type color"), input("foreground", c.foreground, "color"))}
        ${c.style === "casefile" ? field(tr("Kolor akcentu", "Accent color"), input("accent", c.accent, "color")) : ""}
      </div>
      <div class="cover-palettes"><h3>${icon("color")}${tr("Palety okładki", "Cover palettes")}</h3>
        <div class="palette-options">${coverPalettes.map(([pl, en, background, foreground], index) =>
          `<button type="button" class="palette-option" data-action="cover-palette" data-index="${index}" aria-pressed="${matchesPalette(c, background, foreground)}">
            <span class="palette-sample" aria-hidden="true" style="--swatch-bg:${background};--swatch-ink:${foreground}">Aa</span>
            <span>${tr(pl, en)}</span></button>`).join("")}</div></div>
    </section>
      <section class="block stack"><h2>${tr("Grafika okładki", "Cover artwork")}</h2>
        ${field(tr("Prześlij ilustrację", "Upload illustration"), input("cover-image", "", "file", 'accept="image/png,image/jpeg,image/webp"'))}
        ${field(tr("Opis ilustracji koncepcyjnej", "Artwork concept brief"), area("cover-directions", "", 3))}
        <div class="actions">${action(tr("Generuj przez Nano Banana", "Generate with Nano Banana"), "generate-nano-cover", "layers", "primary")}
        ${action(tr("Generuj koncepcję", "Generate concept"), "generate-image")}
        ${c.image ? action(tr("Usuń ilustrację", "Remove illustration"), "remove-image", "cross") : ""}</div>
        <div class="form-grid" data-patch="cover">
          ${field(tr("Powiększenie", "Zoom"), input("zoom", c.zoom, "range", 'min="1" max="3" step=".025"'))}
          ${field(tr("Kadr w poziomie", "Horizontal crop"), input("x", c.x, "range", 'min="-1" max="1" step=".025"'))}
          ${field(tr("Kadr w pionie", "Vertical crop"), input("y", c.y, "range", 'min="-1" max="1" step=".025"'))}
        </div>
        <p class="muted small">${isEmpik() ? tr("Sprawdź pliki do druku w zakładce Publikacja.", "Check print files under Publication.") : tr("Weryfikacja pliku do druku jest dostępna w zakładce Eksport.", "Print file checks are available under Export.")}</p>
      </section>
      ${isEmpik() ? `<section class="block stack"><h2>${tr("Okładka Empik", "Empik cover")}</h2>
        <p class="muted small">${tr("Grzbiet zmienia się wraz z rzeczywistą liczbą stron. ISBN i kod EAN-13 pochodzą z metadanych wydania.", "The spine follows the actual page count. The ISBN and EAN-13 barcode come from the edition metadata.")}</p>
        <a href="${href("publication")}">${tr("Edytuj ISBN i dane publikacji", "Edit the ISBN and publication metadata")}</a>
      </section>` : `<section class="block stack"><h2>${tr("Szablon KDP", "KDP template")}</h2>
        <p class="small muted">${escape(p.template.name)}</p><div id="template-match"></div>
        ${field(tr("Importuj szablon PDF", "Import PDF template"), input("template", "", "file", 'accept="application/pdf,.pdf"'))}
        <a href="https://kdp.amazon.com/cover-templates" target="_blank" rel="noopener">${tr("Otwórz kalkulator i szablony KDP", "Open KDP calculator and templates")}</a>
      </section>`}
  </div></div>`;
}

function matchesPalette(cover, background, foreground) {
  return String(cover.background).toUpperCase() === background && String(cover.foreground).toUpperCase() === foreground;
}

function updatePaletteSelection(cover) {
  $$("[data-action=cover-palette]").forEach((button, index) => {
    const [, , background, foreground] = coverPalettes[index];
    button.setAttribute("aria-pressed", String(matchesPalette(cover, background, foreground)));
  });
}

function sampleDownloads() {
  return `<div class="actions">
    <a class="button" href="${materialUrl("probka-a5.pdf", true)}">${icon("down")}${tr("Próbka A5 do druku", "A5 print sample")}</a>
    <a class="button" href="${materialUrl("probka-kdp.pdf", true)}">${icon("down")}${tr("Próbka w formacie KDP", "KDP format sample")}</a>
  </div>`;
}

function renderExport() {
  if (state.project.investigation?.stage === "sample") {
    return `<section class="block stack"><h2>${tr("Pliki próbne", "Proof files")}</h2>
      ${sampleDownloads()}<a href="${href("publication")}">${tr("Otwórz materiały oferty i klucz próbki", "Open listing materials and the sample key")}</a>
    </section>`;
  }
  return `<div class="stack">
    <section class="block stack"><h2>${tr("Kontrola przed eksportem", "Preflight checks")}</h2>
      <div id="preflight" class="stack" aria-live="polite"><p class="muted">${tr("Sprawdzanie PDF-ów i statusu redakcji…", "Checking the PDFs and editorial status…")}</p></div>
    </section>
    <div class="columns">
      <section class="block stack"><h2>${tr("Wnętrze", "Interior")}</h2>
        <div class="actions"><a class="button" href="${projectUrl("proof")}?part=interior" target="_blank" rel="noopener">${tr("Otwórz próbny PDF", "Open proof PDF")}</a>
        ${action(tr("Eksportuj wnętrze", "Export interior"), "export-interior", "down", "primary")}</div>
      </section>
      <section class="block stack"><h2>${tr("Pełna okładka", "Wraparound cover")}</h2>
        <div class="actions"><a class="button" href="${projectUrl("proof")}?part=cover" target="_blank" rel="noopener">${tr("Otwórz próbny PDF", "Open proof PDF")}</a>
        ${action(tr("Eksportuj okładkę", "Export cover"), "export-cover", "down", "primary")}</div>
      </section>
    </div>
  </div>`;
}

const empikFields = ["isbn", "publisher", "category", "description", "price_net_pln", "release_date", "rights_text", "rights_assets",
  "ai_text", "ai_cover", "ai_disclosure", "ai_disclosure_approved"];

function caseOfferPanel() {
  return `<section class="block stack case-offer">
    <div class="section-head"><h2>${tr("Materiały oferty", "Listing materials")}</h2>
      <a class="button primary" href="${materialUrl("materialy-oferty.zip", true)}">${icon("down")}${tr("Pobierz pakiet oferty", "Download listing package")}</a>
    </div>
    <div class="case-offer-grid">
      <div class="stack">
        <div id="case-offer-copy" class="stack" aria-live="polite"></div>
        <div class="actions">
          <a class="button" href="${materialUrl("opis-oferty.txt", true)}">${tr("Pobierz opis oferty", "Download listing copy")}</a>
          ${isEmpik() ? action(tr("Wstaw opis do metadanych Empik", "Use description for Empik"), "case-use-description", "file") : ""}
        </div>
      </div>
      <div class="stack"><h3>${tr("Rozkładówka A5", "A5 spread")}</h3>
        <a href="${materialUrl("rozkladowka.png")}" target="_blank" rel="noopener"><img src="${materialUrl("rozkladowka.png")}"
          alt="${tr("Czarno-biała rozkładówka z aktami i miejscem na werdykt", "Monochrome spread with case files and verdict space")}"></a>
        ${sampleDownloads()}
      </div>
    </div>
    <div class="case-share">
      <a href="${materialUrl("sprawa-00.png")}" target="_blank" rel="noopener"><img src="${materialUrl("sprawa-00.png")}" loading="lazy"
        alt="${tr("Pionowa karta do rozwiązania sprawy 00", "Vertical Case 00 puzzle card")}"></a>
      <div class="stack"><h3>${tr("Sprawa 00 do udostępnienia", "Share Case 00")}</h3>
        <div class="actions"><a class="button" href="${materialUrl("sprawa-00.png", true)}">PNG</a>
          <a class="button" href="${materialUrl("sprawa-00.pdf", true)}">PDF</a></div>
        <details><summary>${tr("Wskazówki i rozwiązania", "Hints and solutions")}</summary>
          <div class="actions case-share-key">
            <a class="button" href="${materialUrl("sprawa-00-rozwiazanie.pdf", true)}">${tr("Rozwiązanie Sprawy 00", "Case 00 solution")}</a>
            <a class="button" href="${materialUrl("wskazowki-probki.pdf", true)}">${tr("Wskazówki do próbki", "Sample hints")}</a>
            <a class="button" href="${materialUrl("klucz-probki.pdf", true)}">${tr("Pełny klucz próbki", "Full sample answer key")}</a>
          </div>
        </details>
      </div>
    </div>
  </section>`;
}

async function updateCaseOffer() {
  const node = $("#case-offer-copy");
  if (!node) return;
  try {
    const data = await api(projectUrl("case-offer"));
    if ($("#case-offer-copy") !== node) return;
    node.innerHTML = `<h3>${tr("Opis oferty", "Listing description")}</h3>
      ${data.description.split("\n\n").map(paragraph => `<p>${escape(paragraph)}</p>`).join("")}
      <p class="muted small">${tr(`Zmierzony czas · ${data.measured.count}/${data.measured.of} spraw`,
        `Playtest timing · ${data.measured.count}/${data.measured.of} cases`)}</p>`;
  } catch (error) {
    node.textContent = localizedError(error);
  }
}

function renderPublication() {
  const project = state.project;
  const press = project.investigation?.press_mode;
  const offer = press ? `<section class="block stack"><h2>${tr("Pakiet wydania B5", "B5 edition package")}</h2>
    <p>${tr("Środek, okładka, JPG oferty, metadane, sprawa próbna z osobnym rozwiązaniem i raport kontroli.",
      "Interior, cover, listing JPG, metadata, one sample case and its separate solution, and a preflight report.")}</p>
    <div>${action(tr("Pobierz pakiet B5 z raportem", "Download B5 package and report"), "download-press-package", "down", "primary")}</div>
  </section>` : isInvestigation(project) ? caseOfferPanel() : project.profile === "mystery" ? legacySampleOffer() : "";
  if (!isEmpik(project)) {
    return `<div class="stack">${offer}<section class="block stack">
      <div><h2>Empik Selfpublishing</h2><p class="muted">${tr("Utwórz osobne wydanie papierowe z treści tego projektu. Wybierz format A5 lub B5 i przygotuj pliki do Panelu Autora.",
        "Create a separate paperback edition from this project. Choose A5 or B5 and prepare files for the Author Panel.")}</p></div>
      <div class="actions">${action(tr("Utwórz wydanie Empik", "Create Empik edition"), "create-empik-edition", "plus", "primary")}</div>
      <div id="linked-editions" class="stack" aria-live="polite"></div>
    </section></div>`;
  }
  const e = project.empik;
  const statusOptions = [
    ["draft", tr("Szkic", "Draft")], ["submitted", tr("Zgłoszone", "Submitted")], ["in_review", tr("W weryfikacji", "In review")],
    ["approved", tr("Zaakceptowane", "Approved")], ["published", tr("Opublikowane", "Published")], ["rejected", tr("Odrzucone", "Rejected")],
  ];
  const panel = state.bootstrap.empik?.panel_url || "https://selfpublishing.empik.com/";
  return `<div class="stack">${offer}
    <section class="block stack"><div class="empik-section-heading"><div><h2>Empik Selfpublishing</h2>
      <p class="muted small">${tr("Po pobraniu pakietu wgraj pliki i zatwierdź zgłoszenie w Panelu Autora. Status zapiszesz poniżej.",
        "After downloading the package, upload the files and submit the edition in the Author Panel. Record its status below.")}</p></div>
      ${project.source_id && project.source_available ? `<a class="button" href="${href("publication", encodeURIComponent(project.source_id))}">${tr("Projekt źródłowy", "Source project")}</a>` : ""}</div>
      <div class="tags">${tag("Creamy 70 g/m²")}${tag(tr("Wnętrze czarno-białe", "Black-and-white interior"))}${tag(tr("Spad 5 mm", "5 mm bleed"))}</div>
    </section>
    <div class="columns">
      <section class="block stack"><h2>${tr("Dane publikacji", "Publication metadata")}</h2>
        <div class="stack" data-patch="empik-metadata">
          <div class="form-grid">
            ${field(tr("Tytuł", "Title"), input("title", project.title), true)}
            ${field(tr("Podtytuł", "Subtitle"), input("subtitle", project.cover.subtitle, "text", 'maxlength="300"'), true)}
            ${field(tr("Autor", "Author"), input("author", project.author))}
            ${field(tr("Język książki", "Book language"), select("language", project.language,
              isInvestigation(project) ? languages().filter(([id]) => id === project.language) : languages()))}
            ${field("ISBN-13", input("isbn", e.isbn, "text", 'inputmode="numeric" autocomplete="off"'))}
            ${field(tr("Wydawca", "Publisher"), input("publisher", e.publisher, "text", 'maxlength="220"'))}
            ${field(tr("Kategoria", "Category"), input("category", e.category))}
            ${field(tr("Sugerowana cena netto (PLN)", "Suggested net price (PLN)"), input("price_net_pln", e.price_net_pln, "number", 'min="0" step=".01"'))}
            ${field(tr("Preferowana data premiery", "Preferred release date"), input("release_date", e.release_date, "date"))}
            ${field(tr("Opis do sklepu", "Product description"), area("description", e.description, 6), true)}
          </div>
          <div class="stack empik-checks">
            <h3>${tr("Prawa do publikacji i użycie AI", "Publication rights and AI use")}</h3>
            ${field(tr("Mam prawa do tekstu", "I hold the rights to the text"), input("rights_text", "1", "checkbox", flag(e.rights_text, "checked")))}
            ${field(tr("Mam prawa do okładki i pozostałych materiałów", "I hold the rights to the cover and other materials"), input("rights_assets", "1", "checkbox", flag(e.rights_assets, "checked")))}
            ${field(tr("AI uczestniczyło w tworzeniu treści", "AI contributed to the content"), input("ai_text", "1", "checkbox", flag(e.ai_text, "checked")))}
            ${field(tr("AI uczestniczyło w tworzeniu okładki", "AI contributed to the cover"), input("ai_cover", "1", "checkbox", flag(e.ai_cover, "checked")))}
          </div>
          <div class="empik-disclosure stack" data-empik-disclosure${e.ai_text || e.ai_cover ? "" : " hidden"}>
            ${field(tr("Informacja o użyciu AI do opisu publikacji", "AI disclosure for the product description"), area("ai_disclosure", e.ai_disclosure, 3))}
            ${field(tr("Zatwierdzam tę informację do eksportu", "I approve this disclosure for export"), input("ai_disclosure_approved", "1", "checkbox", flag(e.ai_disclosure_approved, "checked")))}
          </div>
        </div>
      </section>
      <div class="stack">
        <section class="block stack"><h2>${tr("Pakiet do zgłoszenia", "Submission package")}</h2>
          <div id="empik-package" class="stack" aria-live="polite"><p class="muted">${tr("Sprawdzam stan pakietu…", "Checking the package status…")}</p></div>
          <div class="actions">${press ? "" : action(tr("Przygotuj pakiet i sprawdź pliki", "Build and check package"), "build-empik-package", "check", "primary")}
          ${action(tr("Kopiuj metadane", "Copy metadata"), "copy-empik-metadata", "file")}</div>
        </section>
        <section class="block stack"><h2>${tr("Status zgłoszenia", "Submission status")}</h2>
          <div class="stack" data-patch="empik-submission">
            ${field(tr("Status w Panelu Autora", "Author Panel status"), select("submission_status", e.submission_status, statusOptions))}
            ${field(tr("Link do produktu (opcjonalny)", "Product link (optional)"), input("product_url", e.product_url, "url", 'placeholder="https://…"'))}
          </div>
          <div class="actions"><a class="button" href="${escape(panel)}" target="_blank" rel="noopener noreferrer">${icon("arrow")}${tr("Otwórz Panel Autora Empik", "Open Empik Author Panel")}</a></div>
        </section>
      </div>
    </div>
    <section class="block stack"><h2>${tr("Kontrola plików", "File checks")}</h2>
      <div id="empik-check-results" class="stack" aria-live="polite"></div>
    </section>
  </div>`;
}

function empikFileSize(size) {
  const number = new Intl.NumberFormat(state.ui, {maximumFractionDigits: 2});
  return size >= 1e6 ? `${number.format(size / 1e6)} MB` : `${number.format(size / 1e3)} kB`;
}

function empikIssueTarget(issue) {
  const defaults = {"srodek.pdf": "interior", "okladka.pdf": "cover", "okladka.jpg": "cover"};
  const field = (issue.target?.field || issue.field || "").split(".").at(-1);
  const page = Number(issue.target?.page || issue.page || 0);
  if (["format", "pages", "blank_pages", "gutter_mm", "spine_text_min_mm"].includes(field)) return {tab: "brief", field, page};
  if (empikFields.includes(field) || ["title", "author", "language"].includes(field)) return {tab: "publication", field, page};
  return {tab: issue.target?.tab || defaults[issue.where] || "publication", field, page};
}

function renderEmpikIssue(issue) {
  const target = empikIssueTarget(issue);
  const openLabel = target.field ? tr("Przejdź do pola", "Go to field") : target.page && target.tab === "interior"
    ? tr(`Otwórz stronę ${target.page}`, `Open page ${target.page}`) : target.tab === "cover"
      ? tr("Otwórz okładkę", "Open cover") : target.tab === "brief" ? tr("Otwórz parametry wydania", "Open print settings")
        : target.tab === "interior" ? tr("Otwórz wnętrze", "Open interior") : "";
  return `<li class="empik-result-${escape(issue.severity)}">
    <div class="inline"><strong class="issue-location">${escape(issue.location || issue.where || "")}</strong></div>
    <p>${escape(issue.detail)}</p>${issue.suggestion ? `<p class="muted">${escape(issue.suggestion)}</p>` : ""}
    ${openLabel && issue.severity !== "pass" ? action(openLabel, "open-empik-finding", "arrow", "empik-finding-link",
      `data-tab="${escape(target.tab)}" data-field="${escape(target.field)}" data-page="${target.page}"`) : ""}
  </li>`;
}

function displayEmpikReport(node, report) {
  const statuses = {
    none: [tr("Brak pakietu", "No package"), ""], current: [tr("Aktualny pakiet", "Current package"), "good"],
    stale: [tr("Pakiet nieaktualny", "Package out of date"), "warn"], blocked: [tr("Pakiet wymaga poprawek", "Package needs corrections"), "bad"],
  };
  const [label, tone] = statuses[report.status] || statuses.none;
  const dims = report.dimensions || {};
  const number = new Intl.NumberFormat(state.ui, {maximumFractionDigits: 4});
  const measurement = values => values?.map(value => number.format(value)).join(" × ");
  const facts = [
    [tr("Strony w PDF", "PDF pages"), report.pages || "—"],
    [tr("Grzbiet", "Spine"), report.spine_mm == null ? "—" : `${number.format(report.spine_mm)} mm`],
    [tr("Środek ze spadem", "Interior with bleed"), dims.interior_mm ? `${measurement(dims.interior_mm)} mm` : "—"],
    [tr("Okładka ze spadem", "Cover with bleed"), dims.cover_mm ? `${measurement(dims.cover_mm)} mm` : "—"],
  ];
  const files = report.status === "current" ? (report.files || []) : [];
  $('[data-action="build-empik-package"]').classList.toggle("primary", !files.length);
  const individual = files.filter(file => file.name !== "empik.zip");
  const download = (name, label, style = "") => action(label, "download-empik-file", "down", style, `data-file="${escape(name)}"`);
  node.innerHTML = `<div class="inline">${tag(label, tone)}${report.at ? `<time class="muted small" datetime="${escape(report.at)}">${escape(new Date(report.at).toLocaleString(state.ui))}</time>` : ""}</div>
    <dl class="empik-facts">${facts.map(([name, value]) => `<div><dt>${escape(name)}</dt><dd>${escape(value)}</dd></div>`).join("")}</dl>
    ${report.status === "stale" ? `<p class="banner warn">${tr("Przygotuj pakiet ponownie po zmianach w wydaniu.", "Build a fresh package after editing the edition.")}</p>` : ""}
    ${files.some(file => file.name === "empik.zip") ? `<div>${download("empik.zip", tr("Pobierz paczkę ZIP", "Download ZIP package"), "primary")}</div>` : ""}
    ${individual.length ? `<ul class="empik-files">${individual.map(file => `<li>${download(file.name, file.name)}<span class="muted small">${escape(empikFileSize(file.size))}</span></li>`).join("")}</ul>` : ""}`;

  const checks = $("#empik-check-results");
  const issues = report.checks || report.issues || [];
  const groups = [
    ["error", tr("Błędy", "Errors")], ["warning", tr("Zalecenia", "Recommendations")],
    ["manual", tr("Kontrola ręczna", "Manual checks")], ["pass", tr("Sprawdzone", "Passed")],
  ];
  if (checks) checks.innerHTML = issues.length ? groups.map(([severity, name]) => {
    const entries = issues.filter(issue => issue.severity === severity);
    if (!entries.length) return "";
    const tone = {error: "bad", warning: "warn", manual: "warn", pass: "good"}[severity];
    return `<details class="empik-result-group"${severity === "pass" ? "" : " open"}><summary>${escape(name)} ${tag(entries.length, tone)}</summary>
      <ul class="issues">${entries.map(renderEmpikIssue).join("")}</ul></details>`;
  }).join("") : `<p class="muted">${tr("Wyniki weryfikacji pojawią się po przygotowaniu pakietu.", "Verification results appear after building the package.")}</p>`;
}

function renderHistory() {
  const p = state.project;
  return `<section class="block stack">
    <h2>${tr("Historia zmian", "Version history")}</h2>
    ${p.history.length ? p.history.map(entry => `<div class="list-row">
      <time datetime="${escape(entry.at)}">${escape(new Date(entry.at).toLocaleString(state.ui))}</time>
      ${action(tr("Przywróć wersję", "Restore version"), "restore-version", "clock", "", `data-id="${entry.id}"`)}</div>`).join("")
      : `<p class="muted">${tr("Pierwsza wersja zostanie zapisana przy następnej zmianie.", "The first version will be saved on the next change.")}</p>`}
  </section>`;
}

function renderProject() {
  const views = {brief: renderBrief, interior: renderInterior, audit: renderAudit, cover: renderCover,
    export: isEmpik() ? renderPublication : renderExport, publication: renderPublication, history: renderHistory};
  return `<div class="content project-workbench" data-workspace-tab="${escape(state.route.tab)}">
    <div class="project-mast">${projectHead()}${tabs()}</div>
    <div id="job-panel"></div>${(views[state.route.tab] || renderBrief)()}</div>`;
}

const taskLabel = task => ({
  writing: tr("Pisanie", "Writing"), audit: tr("Audyt", "Auditing"), images: tr("Obrazy", "Images"),
})[task] || task;

const statusLabel = status => ({
  verified: tr("Sprawdzono połączenie", "Connection verified"),
  unverified: tr("Niezweryfikowane", "Unverified"),
  demo: tr("Dane testowe", "Test data"),
  error: tr("Błąd połączenia", "Connection error"),
  testing: tr("Test połączenia w toku", "Testing connection"),
})[status] || status;

function connectionTestMessage(status, provider) {
  if (status.state !== "error") return "";
  const agySignIn = tr("W terminalu uruchom agy acp --login i dokończ logowanie Google. Jeśli Chrome się zamyka, otwórz adres Google wyświetlony w terminalu w przeglądarce Edge. Potem ponów test w Studio.",
                       "Run agy acp --login in a terminal and sign in to Google. If Chrome closes, open the Google URL shown in the terminal in Edge. Then retry the test in Studio.");
  const messages = {
    auth_required: tr("Sprawdź poświadczenia i dostęp konta do wybranego modelu.", "Check the credentials and the account’s access to the selected model."),
    process_crashed: tr("Proces AGY zakończył się awarią. Uruchom agy w terminalu, aby sprawdzić przyczynę.", "The AGY process crashed. Run agy in a terminal to see more detail."),
    sandbox_error: tr("AGY zgłosił błąd środowiska izolowanego. Uruchom agy w terminalu i sprawdź komunikat.", "AGY reported a sandbox error. Run agy in a terminal and check the message."),
  };
  if (provider.kind === "agy" && ["auth_required", "browser_launch_failed"].includes(status.code)) return agySignIn;
  if (state.ui === "pl" && status.message) return localizedError(status);
  return messages[status.code] || localizedError(status) || tr("Test połączenia nie powiódł się.", "The connection test failed.");
}

const providerTestKey = (id, task) => `${id}/${task}`;

function updateProviderTests() {
  for (const row of $$('[data-provider-check], [data-route]')) {
    const task = row.dataset.task || row.dataset.route;
    const id = row.dataset.providerCheck || valueOf("route-provider", row);
    const provider = state.providers.providers.find(record => record.id === id);
    const button = $('button[data-action^="test-"]', row);
    const output = $(".provider-test-status", row);
    if (!output) continue;
    const running = state.providerTests.get(providerTestKey(id, task));
    if (button) {
      const label = row.dataset.route ? tr("Testuj połączenie", "Test connection") : tr("Testuj", "Test");
      button.textContent = running ? tr("Testuję…", "Testing…") : label;
      button.disabled = !provider;
      button.setAttribute("aria-disabled", String(Boolean(running || !provider)));
      button.setAttribute("aria-busy", String(Boolean(running)));
    }
    let status = running || provider?.status[task];
    if (row.dataset.route) {
      const modelInput = $('[name="route-model"]', row);
      const picker = $('[name="catalog-model"]', row);
      const catalog = provider?.catalogs?.[task];
      const models = catalog?.models || [];
      const defaultModel = provider?.default_models[task] || "";
      modelInput.placeholder = defaultModel || tr("Domyślny", "Default");
      const selectedModel = modelInput.value.trim() || defaultModel;
      picker.hidden = !models.length;
      const manual = Boolean(models.length && (row.dataset.manualModel === id ||
        (modelInput.value && !models.some(model => model.id === modelInput.value))));
      modelInput.hidden = Boolean(models.length && !manual);
      if (models.length) {
        const options = [["", tr("Domyślny", "Default")], ...models.map(model => [model.id, model.label === model.id ? model.id : `${model.label} · ${model.id}`]),
          ["__manual", tr("Wpisz ręcznie", "Enter manually")]];
        picker.innerHTML = options.map(([value, name]) => `<option value="${escape(value)}">${escape(name)}</option>`).join("");
        picker.value = manual ? "__manual" : modelInput.value;
      }
      if (!running) {
        status = catalog?.test || status;
        if (!catalog && status?.model !== selectedModel && status?.state !== "demo") status = null;
      }
    }
    if (!status && provider) status = {state: "unverified"};
    const message = status ? connectionTestMessage(status, provider) : "";
    const tone = {verified: "good", error: "bad", testing: "warn"}[status?.state] || "";
    const model = status?.model && ["verified", "error"].includes(status.state) ? `<span class="muted small">${escape(status.model)}</span>` : "";
    const label = provider?.kind === "agy" && status?.code === "auth_required"
      ? tr("Wymagane logowanie", "Sign-in required") : statusLabel(status?.state);
    const catalogCount = status?.code === "model_catalog" ? provider?.catalogs?.[task]?.models.length : undefined;
    const note = status?.code === "manual_catalog" ? tr("Ten adapter przyjmuje model wpisany ręcznie.", "Enter the model ID manually for this adapter.")
      : catalogCount === undefined ? "" : tr(`Modele do wyboru: ${catalogCount}`, `Models available: ${catalogCount}`);
    const content = status ? `<div class="provider-test-badges">${tag(label, tone)}${model}</div>
      ${note ? `<p class="muted small">${escape(note)}</p>` : ""}
      ${message ? `<p class="provider-test-message">${escape(message)}</p>` : ""}` : "";
    const result = JSON.stringify([label, tone, status?.model, message, note]);
    if (output.dataset.result !== result) {
      output.dataset.result = result;
      output.innerHTML = content;
    }
  }
}

function renderProviders() {
  const {providers, routes} = state.providers;
  const byId = Object.fromEntries(providers.map(p => [p.id, p]));
  return `<div class="content settings-workbench">
    <div class="masthead settings-head"><div><div class="overline">${icon("settings")}${tr("Ustawienia studia", "Studio settings")}</div>
      <h1>${tr("Dostawcy AI", "AI providers")}</h1>
      <p>${tr("Wybierz połączenie i model dla każdego etapu. Klucze są przechowywane lokalnie, oddzielnie od projektów.",
               "Choose a connection and model for each task. Keys are stored locally, separately from your projects.")}</p></div>
      ${action(tr("Dodaj połączenie", "Add connection"), "add-provider", "plus", "primary")}
    </div>
    <div class="columns">
      <section class="block stack"><h2>${tr("Połączenia robocze", "Task routing")}</h2>
        ${Object.keys(routes).map(task => {
          const route = routes[task] || {};
          const provider = byId[route.provider_id];
          const options = [["", tr("Brak dostawcy", "No provider")], ...providers.filter(p => p.capabilities.includes(task)).map(p => [p.id, p.name])];
          return `<div class="stack" data-route="${task}">
            <h3>${taskLabel(task)}</h3><div class="form-grid">
            ${field(tr("Dostawca", "Provider"), select("route-provider", route.provider_id || "", options))}
            ${field(tr("Model", "Model"), select("catalog-model", "", [], `hidden aria-label="${tr("Dostępne modele", "Available models")}"`)
              + input("route-model", route.model || "", "text", `placeholder="${escape(provider?.default_models[task] || tr("Domyślny", "Default"))}"`))}
            </div><div class="actions">${action(tr("Zapisz wybór", "Save route"), "save-route", "check")}
            ${action(tr("Testuj połączenie", "Test connection"), "test-route", "", "", flag(!provider))}</div>
            <div class="provider-test-status" role="status" aria-live="polite" aria-atomic="true"></div></div>`;
        }).join("")}
      </section>
      <section class="block stack"><h2>${tr("Zapisani dostawcy", "Saved connections")}</h2>
        ${providers.map(provider => `<div class="stack" style="border-top:1px solid var(--line);padding-top:11px">
          <div class="list-row"><strong>${escape(provider.name)}</strong>${provider.kind !== "demo" ? action(tr("Edytuj", "Edit"), "edit-provider", "edit", "", `data-id="${provider.id}"`) : tag("Demo")}</div>
          ${provider.kind === "agy" ? `<p class="provider-path small muted">${escape(provider.executable || provider.detected_executable || tr("Nie wykryto agy.exe", "agy.exe was not detected"))}</p>` : ""}
          ${provider.capabilities.map(task => `<div class="list-row provider-check" data-provider-check="${escape(provider.id)}" data-task="${task}"><div class="provider-test-info">
            <strong class="small">${taskLabel(task)}</strong><div class="provider-test-status" role="status" aria-live="polite" aria-atomic="true"></div></div>
            ${provider.kind !== "demo" ? action(tr("Testuj", "Test"), "test-provider", "", "", `data-id="${provider.id}" data-task="${task}"`) : ""}</div>`).join("")}
        </div>`).join("")}
      </section>
    </div>
  </div>`;
}

function showDialog(title, body) {
  const dialog = $("#dialog");
  dialog.innerHTML = `<div class="section-head"><h2>${escape(title)}</h2>${iconButton(tr("Zamknij", "Close"), "close-dialog", "cross")}</div>${body}`;
  if (!dialog.open) dialog.showModal();
}

function projectDialog(profile, demo, idea) {
  const options = Object.entries(state.bootstrap.profiles).map(([id, p]) => [id, p.label]);
  const language = demo ? "en" : state.ui;
  showDialog(demo ? tr("Otwórz projekt demo", "Open a demo project") : tr("Nowy projekt", "New project"), `<form id="create-project" class="stack">
    ${field(tr("Profil książki", "Book profile"), select("profile", profile || "mystery", options))}
    ${field(tr("Język książki", "Book language"), select("language", language, languages()))}
    ${field(tr("Tytuł (opcjonalny)", "Title (optional)"), input("title", idea ? tr(idea[1], idea[2]) : "", "text", 'maxlength="220"'))}
    ${field(tr("Podtytuł (opcjonalny)", "Subtitle (optional)"), input("subtitle", "", "text", 'maxlength="300"'))}
    ${idea ? field(tr("Cel książki", "Book goal"), area("idea", tr(idea[3], idea[4]), 3)) : ""}
    ${demo ? `<input type="hidden" name="seed" value="1"><p class="banner">${tr("Przykładowy tom z treścią, okładką i kontrolą demonstracyjną.", "A sample book with content, cover, and demo checks.")}</p>` :
        `<div class="stack" data-mystery-setup>
          <div class="form-grid">
            ${field(tr("Odbiorcy", "Audience"), input("audience", tr(...state.bootstrap.mystery.brief_defaults.audience), "text", 'maxlength="220"'))}
            ${field(tr("Ton", "Tone"), input("tone", tr(...state.bootstrap.mystery.brief_defaults.tone), "text", 'maxlength="220"'))}
          </div>
          ${mysteryParameters({target: 24, mechanisms: Object.keys(state.bootstrap.mystery.mechanisms)})}
          <p class="small muted">${tr("Na początek otrzymasz Sprawę 00 i dwie różne sprawy z tomu.", "Start with Case 00 and two different cases from the book.")}</p>
        </div><div data-other-setup>${field(tr("Użyj lokalnych danych demonstracyjnych", "Use local demo fixtures"), input("demo", "1", "checkbox"))}</div>`}
    <div class="actions"><button type="submit" class="button primary">${icon("plus")}<span data-project-create-label>
      ${demo ? tr("Otwórz demo", "Open demo") : tr("Utwórz projekt", "Create project")}</span></button></div>
  </form>`);
  if (!demo) updateProjectDialog($("#create-project"));
}

function updateProjectDialog(form) {
  const setup = $("[data-mystery-setup]", form);
  if (!setup) return;
  const mystery = valueOf("profile", form) === "mystery";
  const language = valueOf("language", form);
  const defaults = state.bootstrap.mystery.titles[language];
  for (const [index, name] of ["title", "subtitle"].entries()) {
    const control = $(`[name="${name}"]`, form);
    if (!control.value || control.value === form.dataset[name]) {
      control.value = mystery ? defaults[index] : "";
      form.dataset[name] = control.value;
    }
  }
  for (const name of ["audience", "tone"]) {
    const values = state.bootstrap.mystery.brief_defaults[name];
    const control = $(`[name="${name}"]`, form);
    if (values.includes(control.value)) control.value = values[language === "en" ? 1 : 0];
  }
  setup.hidden = !mystery;
  $$("input", setup).forEach(control => { control.disabled = !mystery; });
  $("[data-other-setup]", form).hidden = mystery;
  $("[data-project-create-label]", form).textContent = mystery ? tr("Utwórz próbkę", "Create sample") : tr("Utwórz projekt", "Create project");
}

function empikEditionDialog() {
  const source = state.project;
  const format = source.profile === "mystery" ? "A5" : "B5";
  showDialog(tr("Utwórz wydanie Empik", "Create an Empik edition"), `<form id="create-empik-edition" class="stack">
    <p class="muted small">${tr("Treść zostanie skopiowana z projektu", "Content will be copied from")} <strong>${escape(source.title)}</strong>.</p>
    ${field(tr("Format papierowy", "Paperback format"), select("format", format, empikFormatChoices()))}
    ${field(tr("Język książki", "Book language"), select("language", source.language,
      isInvestigation(source) ? languages().filter(([id]) => id === source.language) : languages()))}
    ${source.cover.image ? field(tr("Skopiuj grafikę okładki z projektu", "Copy the source cover artwork"), input("reuse_cover", "1", "checkbox", "checked")) : ""}
    <div class="actions"><button type="submit" class="button primary">${icon("plus")}${tr("Utwórz osobne wydanie", "Create separate edition")}</button></div>
  </form>`);
}

function providerFields(kind, provider = {}) {
  const metadata = state.providers.kinds.find(row => row.id === kind);
  const endpoints = metadata.configurable_endpoint
    ? field(tr("Adres endpointu", "Endpoint URL"), input("endpoint", provider.endpoint || metadata.endpoint, "url", 'required'))
    : "";
  const credential = metadata.accepts_key
    ? field(provider.has_key ? tr("Nowy klucz API (opcjonalny)", "New API key (optional)") : tr("Klucz API", "API key"), input("api_key", "", "password", 'autocomplete="new-password"'))
    : "";
  const executable = kind === "agy"
    ? field(tr("Pełna ścieżka do agy.exe", "Full path to agy.exe"), input("executable", provider.executable, "text", `placeholder="${escape(provider.detected_executable || "")}"`)) : "";
  const models = metadata.capabilities.map(task =>
    field(`${tr("Model", "Model")} · ${taskLabel(task)}`, input(`model-${task}`, provider.default_models?.[task] || metadata.default_models[task] || ""))).join("");
  return `${field(tr("Nazwa połączenia", "Connection name"), input("name", provider.name || metadata.name, "text", 'required'))}
    ${endpoints}${executable}${credential}
    ${provider.has_key ? field(tr("Usuń zapisany klucz", "Clear saved key"), input("clear_key", "1", "checkbox")) : ""}
    ${field(tr("Limit czasu (sekundy)", "Timeout (seconds)"), input("timeout", provider.timeout || 60, "number", 'min="1" max="900"'))}
    ${metadata.configurable_capabilities ? metadata.capabilities.map(task =>
      field(taskLabel(task), input(`cap-${task}`, "1", "checkbox", flag(!provider.capabilities || provider.capabilities.includes(task), "checked")))).join("") : ""}
    <div class="form-grid">${models}</div>
    ${kind === "agy" ? `<p class="small muted">${tr("AGY korzysta z lokalnej sesji Google. Test połączenia wskaże potrzebę zalogowania.", "AGY uses the local Google session. The connection test reports if sign-in is required.")}</p>` : ""}`;
}

function providerDialog(id) {
  const provider = state.providers.providers.find(row => row.id === id);
  const kindOptions = state.providers.kinds.filter(row => row.id !== "demo").map(row => [row.id, row.name]);
  const kind = provider?.kind || "gemini";
  showDialog(provider ? tr("Edytuj połączenie", "Edit connection") : tr("Dodaj połączenie", "Add connection"), `<form id="provider-form" class="stack" data-id="${provider?.id || ""}">
    ${provider ? input("kind", kind, "hidden") : field(tr("Typ adaptera", "Adapter type"), select("kind", kind, kindOptions, 'id="provider-kind"'))}
    <div id="provider-fields" class="stack">${providerFields(kind, provider)}</div>
    <div class="actions"><button class="button primary" type="submit">${icon("check")}${tr("Zapisz połączenie", "Save connection")}</button>
    ${provider && provider.id !== "agy" ? action(tr("Usuń połączenie", "Remove connection"), "remove-provider", "cross", "danger", `data-id="${provider.id}"`) : ""}</div>
  </form>`);
}

function render() {
  renderShell();
  $("#main").innerHTML = state.route.view === "project" ? renderProject()
    : state.route.view === "providers" ? renderProviders() : state.route.view === "trash" ? renderTrash() : renderHome();
  if (state.route.view === "project") {
    updateJob();
    updateTemplate();
    updatePreview();
    updatePreflight();
    updatePublication();
    updateCaseOffer();
    applyEmpikTarget();
    applyCaseFinding();
  } else if (state.route.view === "providers") updateProviderTests();
}

async function loadRoute() {
  try {
    if ($("#large-preview").open) $("#large-preview").close();
    if ($("#dialog").open) $("#dialog").close();
    const [, view, id, tab] = (location.hash.slice(1) || "/").split("/");
    const unsaved = $("#casefile-form")?.dataset.dirty;
    if (unsaved && (id !== state.route.id || tab !== state.route.tab)) {
      try {
        await saveCaseEdits(false);
      } catch (error) {
        history.replaceState(null, "", href(state.route.tab, state.route.id));
        throw error;
      }
    }
    await flushSave();
    const sameProject = state.project && state.project.id === id;
    if (view === "project") {
      state.project = await api(`/api/projects/${encodeURIComponent(id)}`);
      if (!sameProject) {
        state.item = null;
        state.previewAnchor = null;
        state.page = 1;
        state.section = "all";
        state.spread = isInvestigation();
        state.guides = "1";
        if (isInvestigation() && tab === "interior" && state.project.items[0]) {
          state.textJump = `item:${state.project.items[0].id}`;
        }
      }
      state.route = {view, id, tab: isEmpik() && tab === "export" ? "publication" : tab || "brief"};
    } else if (view === "providers") {
      state.providers = await api("/api/providers");
      state.route = {view};
    } else {
      state.projects = await api(view === "trash" ? "/api/projects?trash=1" : "/api/projects");
      state.route = {view: view === "trash" ? "trash" : "home"};
    }
    render();
    schedulePoll();
  } catch (error) {
    toast(localizedError(error), true);
    if (error.status === 404 && location.hash.startsWith("#/project/")) {
      state.project = null;
      location.hash = "#/";
    }
  }
}

async function updatePublication(preparedReport) {
  const node = $("#empik-package, #linked-editions");
  if (!node) return;
  const serial = String(Number(node.dataset.request || 0) + 1);
  node.dataset.request = serial;
  const current = () => node.isConnected && node.dataset.request === serial;
  try {
    if (node.id === "linked-editions") {
      const response = await api(projectUrl("empik"));
      if (!current()) return;
      const editions = Array.isArray(response) ? response : response.editions || [];
      node.innerHTML = editions.length ? `<h3>${tr("Wydania Empik tego projektu", "Empik editions of this project")}</h3>
        ${editions.map(edition => `<div class="list-row"><div><strong>${escape(edition.title)}</strong> ${tag(edition.language === "pl" ? "PL" : "EN-US")}${edition.format ? tag(edition.format) : ""}</div>
          <a class="button" href="${href("publication", encodeURIComponent(edition.id))}">${tr("Otwórz wydanie", "Open edition")}</a></div>`).join("")}` : "";
      return;
    }
    const report = preparedReport || await api(projectUrl("empik-report"));
    if (!current()) return;
    displayEmpikReport(node, report);
  } catch (error) {
    if (current()) node.textContent = localizedError(error);
  }
}

function applyEmpikTarget() {
  const target = state.empikTarget;
  if (!target || target.project !== state.project.id || target.tab !== state.route.tab) return;
  const control = target.field ? $(`[name="${CSS.escape(target.field)}"]`, $("#main")) : null;
  if (control && !control.closest("[hidden]")) {
    control.focus({preventScroll: true});
    control.scrollIntoView({block: "center"});
  } else {
    const view = $("#preview, #empik-package", $("#main"));
    view?.scrollIntoView({block: "start"});
    if (view?.id === "preview") view.focus({preventScroll: true});
  }
  state.empikTarget = null;
}

function updateTemplate() {
  const target = $("#template-match");
  if (!target) return;
  const {settings, template} = state.project;
  const match = ["width", "height", "pages", "paper", "ink"].every(key => settings[key] === template[key]);
  target.innerHTML = `<p class="banner ${match ? "" : "warn"}">${match ? tr("Szablon pasuje do parametrów projektu.", "Template matches the print settings.") :
    tr("Szablon nie pasuje. Przed eksportem okładki przypisz aktualny PDF KDP.", "Template mismatch. Import the correct KDP PDF before exporting the cover.")}</p>`;
}

function updateSaveState() {
  const output = $("#save-state");
  if (output) output.textContent = state.saved || tr("Zapis lokalny", "Saved locally");
}

function updateItemStatus() {
  const item = currentItem();
  if (!item || !$("#item-report")) return;
  const entry = state.project.item_states[item.id];
  const report = state.project.item_audits[item.id];
  $("#item-report").innerHTML = auditSummary(report, entry?.current, item.casefile ? item : undefined);
  $("#item-status").innerHTML = entry?.approved ? tag(tr("Zatwierdzony", "Approved"), "good") : "";
  $('[data-action="approve-item"]').disabled = !entry?.current || entry?.approved || Boolean(
    item.casefile && (!report?.independent || report.issues.some(entry => entry.severity === "error")));
}

async function updatePreview(focusItem = false) {
  const widget = $("#preview");
  if (!widget) return;
  const dialog = $("#large-preview:modal");
  const viewer = dialog || widget;
  const cover = state.route.tab === "cover";
  const empik = isEmpik();
  const spread = facingPages() && !cover && state.spread && (!isInvestigation() || ["all", "reader"].includes(state.section));
  const route = projectUrl();
  const version = ++state.previewSerial;
  const current = () => state.previewSerial === version && $("#preview") === widget && (!dialog || dialog.open);
  const value = new URLSearchParams(cover ? {part: "cover", guides: state.guides} : {part: "interior", section: state.section});
  if (facingPages() && !cover) {
    if (empik) value.set("guides", state.guides);
    value.set("spread", spread ? "1" : "0");
  }
  const settings = `${value}&r=${version}`;
  try {
    const report = await api(`${route}/layout?${settings}`);
    if (!current()) return;
    state.pages = report.pages;
    if (!cover && state.textJump) {
      const target = state.textJump;
      const entry = report.sections.find(section => target === "chapter:*" ? section.anchor?.startsWith("chapter:") : section.anchor === target);
      if (entry) state.page = entry.page;
      state.textJump = null;
    }
    if (!cover && focusItem && currentItem()) {
      const desired = {answer: "answer", hints: "hint"}[state.section] || "reader";
      const matches = report.sections.filter(entry => entry.item === currentItem().id && entry.section === desired);
      const section = matches.find(entry => entry.case_refs?.includes(state.casePreviewRef)) || matches[0];
      if (section) state.page = section.page;
    }
    if (!cover && state.casePreviewRef && !focusItem) {
      const found = report.sections.find(entry => entry.item === currentItem()?.id && entry.case_refs?.includes(state.casePreviewRef));
      if (found) state.page = found.page;
    }
    if (!cover) state.casePreviewRef = null;
    let page = cover ? 1 : Math.max(1, Math.min(state.page, report.pages));
    if (spread && page > 1 && page % 2) page -= 1;
    const pageLabel = spread && page > 1 && page < report.pages ? `${page}–${page + 1}` : String(page);
    if (!cover) {
      state.page = page;
      state.previewAnchor = report.sections.find(entry => entry.page === page)?.anchor;
      const delimiter = tr("Str.", "P.");
      const sections = report.sections || [];
      const labels = new Map(sections.map(entry => [entry.page, entry.title || entry.section]));
      const numbers = empik ? Array.from({length: report.pages}, (_, index) => index + 1) : sections.map(entry => entry.page);
      const options = numbers.map(number => `<option value="${number}"${selected(number, page)}>${escape(`${delimiter} ${number}${labels.has(number) ? ` · ${labels.get(number)}` : ""}`)}</option>`).join("");
      for (const root of dialog ? [widget, dialog] : [widget]) {
        $("[data-preview-page]", root).textContent = `${pageLabel} / ${report.pages}`;
        $('[data-action="previous-page"]', root).disabled = page <= 1;
        $('[data-action="next-page"]', root).disabled = adjacentPreviewPage(1) > report.pages;
        const jump = $("[data-preview-jump]", root);
        jump.innerHTML = options;
        jump.disabled = false;
      }
    }
    if (facingPages()) {
      value.delete("guides");
      value.delete("spread");
    }
    $("#open-proof").href = `${route}/proof?${value}&r=${version}`;
    const number = new Intl.NumberFormat(state.ui, {maximumFractionDigits: 4});
    const millimeters = `${number.format(report.width_mm)} × ${number.format(report.height_mm)} mm`;
    const pages = `${report.book_pages || report.pages} ${tr("str. w PDF", "pp. in PDF")}`;
    const message = empik ? (cover ? `${millimeters} · ${tr("Grzbiet", "Spine")} ${number.format(report.spine_mm)} mm` : `${pages} · ${millimeters}`)
      : cover ? `${report.width.toFixed(3)} × ${report.height.toFixed(3)}″ · ${report.template_match ? tr("szablon zgodny", "template matches") : tr("szablon niedopasowany", "template mismatch")}`
      : `${report.book_pages || report.pages} ${tr("str. w PDF", "pp. in PDF")}${state.project.investigation?.stage === "sample" ? "" :
        ` / ${state.project.settings.pages} ${tr("w planie", "planned")}`} · ${report.width} × ${report.height}″`;
    $("#preview-info").textContent = message;
    const surface = $(dialog ? ".large-preview-display" : ".preview-display", viewer);
    const key = `${spread ? "spread" : "page"}/${page}`;
    if (surface.dataset.page !== key) {
      surface.textContent = tr("Skład podglądu…", "Laying out proof…");
      surface.scrollTop = 0;
    }
    const image = new Image();
    image.alt = cover ? tr("Pełna okładka", "Wraparound cover") : `${spread ? tr("Rozkładówka", "Facing pages") : tr("Strona", "Page")} ${pageLabel}`;
    image.onload = () => {
      if (!current()) return;
      surface.replaceChildren(image);
      surface.dataset.page = key;
    };
    image.onerror = () => {
      if (current()) surface.textContent = tr("Podgląd obrazu jest niedostępny. Otwórz próbny PDF.", "Image preview unavailable. Open the PDF proof.");
    };
    image.src = `${route}/preview?${settings}&page=${page}${dialog ? "&quality=large" : ""}`;
  } catch (error) {
    if (!current()) return;
    if (dialog) $(".large-preview-display", dialog).textContent = localizedError(error);
    else $("#preview-info").textContent = localizedError(error);
  }
}

async function pageTextDialog(target, id, returnPage) {
  await flushSave();
  const project = state.project;
  const report = await api(`${projectUrl("layout")}?part=interior`);
  const labels = new Map([
    ["chapter:*", tr("Wszystkie rozdziały · strony otwierające", "All chapter opening pages")],
    ["title", tr("Strona tytułowa", "Title page")],
    ["editorial", tr("Strona redakcyjna lub instrukcja", "Imprint or instructions page")],
    ...project.plan.map(chapter => [`chapter:${chapter.id}`, `${tr("Rozdział", "Chapter")} · ${chapter.title}`]),
  ]);
  for (const section of report.sections) {
    if (section.anchor && !section.anchor.endsWith(":") && !labels.has(section.anchor)) {
      labels.set(section.anchor, `${tr("Strona", "Page")} ${section.book_page || section.page} · ${section.title}`);
    }
  }
  const blocks = project.text_blocks || [];
  const active = blocks.find(block => block.id === id);
  const initial = active?.target || target || (state.route.tab === "interior" && state.previewAnchor) || "title";
  if (!labels.has(initial)) labels.set(initial, initial);
  const targetOptions = [...labels];
  showDialog(active ? tr("Edytuj blok tekstu", "Edit text block") : tr("Dodaj blok tekstu", "Add text block"), `
    <form id="page-text-form" class="stack" data-id="${active?.id || ""}" data-return-page="${returnPage || ""}" data-initial-target="${escape(initial)}">
      ${field(tr("Miejsce w książce", "Place in book"), select("target", initial, targetOptions))}
      <div class="form-grid">
        ${field(tr("Styl", "Style"), select("style", active?.style || (initial.startsWith("chapter:") ? "heading" : "body"),
          [["heading", tr("Nagłówek", "Heading")], ["body", tr("Akapit", "Paragraph")]]))}
        ${field(tr("Pozycja", "Position"), select("position", active?.position || "before",
          [["before", tr("Nad treścią", "Above contents")], ["after", tr("Pod treścią", "Below contents")]]))}
      </div>
      ${field(tr("Tekst", "Text"), area("text", active?.text || "", 3, 'required maxlength="2000"'))}
      <button type="submit" class="button primary">${icon("check")}${tr("Zapisz blok", "Save block")}</button>
    </form>
    ${blocks.length ? `<section class="page-text-list"><h3>${tr("Bloki dodane do składu", "Added text blocks")}</h3>
      ${blocks.map(block => `<div class="list-row"><div><strong>${escape(block.text.slice(0, 100))}</strong>
        <p class="muted small">${escape(labels.get(block.target) || block.target)}</p></div>
        <div class="inline">${iconButton(tr("Edytuj blok", "Edit block"), "edit-page-text", "edit", `data-id="${block.id}"`)}
        ${iconButton(tr("Usuń blok", "Remove block"), "delete-page-text", "trash", `data-id="${block.id}"`)}</div></div>`).join("")}</section>` : ""}`);
}

async function pageLayoutDialog(page = state.page) {
  await flushSave();
  const report = await api(`${projectUrl("layout")}?part=interior&section=${state.section}`);
  const entry = report.sections.find(section => section.page === page);
  if (!entry?.anchor) {
    showDialog(tr("Układ strony", "Page layout"), `<p>${tr("Wybierz stronę z treścią.", "Choose a page with content.")}</p>`);
    return;
  }
  const safeAnchor = escape(entry.anchor);
  const rows = entry.elements || [];
  const movements = [
    ["up", "↑", tr("Przesuń w górę", "Move up")], ["down", "↓", tr("Przesuń w dół", "Move down")],
    ["left", "←", tr("Przesuń w lewo", "Move left")], ["right", "→", tr("Przesuń w prawo", "Move right")],
  ];
  const contents = rows.map((row, index) => {
    const custom = row.id.startsWith("custom:") ? row.id.slice(7) : "";
    const shared = custom && state.project.text_blocks?.some(block => block.id === custom && block.target === "chapter:*");
    const move = movements.map(([direction, glyph, label]) => {
      const disabled = (direction === "up" && !index) || (direction === "down" && index === rows.length - 1) ||
        (direction === "left" && row.align === "left") || (direction === "right" && row.align === "right");
      return `<button type="button" class="button layout-arrow" aria-label="${label}" title="${label}" data-action="move-page-element"
        data-element="${escape(row.id)}" data-index="${index}" data-direction="${direction}" ${flag(disabled)}>${glyph}</button>`;
    }).join("");
    return `<div class="list-row layout-row"><strong>${escape(row.text)}</strong><div class="inline">
      ${move}${custom ? iconButton(shared ? tr("Edytuj we wszystkich rozdziałach", "Edit in all chapters") : tr("Edytuj blok", "Edit block"),
        "edit-page-text", "edit", `data-id="${custom}"`) +
        iconButton(shared ? tr("Usuń ze wszystkich rozdziałów", "Remove from all chapters") : tr("Usuń blok", "Remove block"),
          "delete-page-text", "trash", `data-id="${custom}" data-layout-page="${page}"`) : ""}
      </div></div>`;
  }).join("");
  const image = `${projectUrl("preview")}?part=interior&section=${state.section}&page=${page}&v=${Date.now()}`;
  showDialog(tr("Układ strony", "Page layout"), `
    <div class="stack page-layout-dialog" data-page="${page}" data-anchor="${safeAnchor}">
      <div class="section-head"><h3>${tr("Strona", "Page")} ${entry.book_page} · ${escape(entry.title)}</h3>
        ${action(tr("Dodaj tekst", "Add text"), "add-page-text", "plus", "", `data-target="${safeAnchor}"`)}</div>
      <div class="layout-columns"><img src="${image}" alt="${tr("Aktualny skład strony", "Current page layout")}">
        <div class="stack">${contents || `<p class="muted">${tr("Dodaj pierwszy blok tekstu.", "Add the first text block.")}</p>`}</div></div>
    </div>`);
  $(".page-layout-dialog").layoutRows = rows;
}

async function movePageElement(button) {
  const dialog = button.closest(".page-layout-dialog");
  const {anchor, page} = dialog.dataset;
  const {direction, element} = button.dataset;
  const index = Number(button.dataset.index);
  const rows = dialog.layoutRows;
  const enabled = $$("button:not(:disabled)", dialog);
  enabled.forEach(control => { control.disabled = true; });
  const saved = state.project.page_layouts?.[anchor] || {};
  const order = [...(saved.order || [])];
  const align = {...saved.align};
  try {
    if (direction === "up" || direction === "down") {
      const ids = rows.map(row => row.id);
      const step = direction === "up" ? -1 : 1;
      [ids[index], ids[index + step]] = [ids[index + step], ids[index]];
      const currentPage = new Set(rows.map(row => row.id));
      const first = order.findIndex(id => currentPage.has(id));
      const start = first < 0 ? order.length : first;
      const kept = order.filter(id => !currentPage.has(id));
      kept.splice(start, 0, ...ids);
      await mutateProject("", {page_layout: {anchor, order: kept, align}});
    } else {
      const steps = ["left", "center", "right"];
      align[element] = steps[steps.indexOf(rows[index].align) + (direction === "left" ? -1 : 1)];
      await mutateProject("", {page_layout: {anchor, order, align}});
    }
    if (dialog.closest("dialog").open) await pageLayoutDialog(Number(page));
  } finally {
    enabled.forEach(control => { control.disabled = false; });
  }
  $$('[data-action="move-page-element"]', $("#dialog")).find(
    candidate => candidate.dataset.element === element && candidate.dataset.direction === direction && !candidate.disabled
  )?.focus();
}

function illustrationDialog(item, document) {
  showDialog(tr("Ilustracja do wnętrza", "Interior illustration"), `<form id="illustration-form" class="stack" data-item="${escape(item.id)}">
    <p><strong>${escape(item.title)}${document ? ` · ${escape(document)}` : ""}</strong></p>
    ${document ? input("document", document, "hidden") : ""}
    ${field(tr("Opis ilustracji", "Illustration brief"), area("directions", "", 4, 'maxlength="2000"'))}
    <p class="muted small">${tr("Nano Banana przez AGY · czarny tusz na białym tle · bez napisów", "Nano Banana via AGY · black ink on white · no lettering")}</p>
    <button class="button primary" type="submit">${icon("layers")}${tr("Generuj ilustrację", "Generate illustration")}</button>
    <p role="status" class="muted small"></p>
  </form>`);
}

function adjacentPreviewPage(step) {
  const page = state.page;
  if (!facingPages() || !state.spread || isInvestigation() && !["all", "reader"].includes(state.section)) return page + step;
  if (step > 0) return page === 1 ? 2 : page + 2;
  return page <= 2 ? 1 : page - 2;
}

async function goToPreviewPage(next) {
  if (!Number.isInteger(next) || next < 1 || next > state.pages || next === state.page) return;
  state.page = next;
  await updatePreview();
}

async function updatePreflight() {
  const node = $("#preflight");
  if (!node) return;
  try {
    const result = await api(projectUrl("preflight"));
    if ($("#preflight") !== node) return;
    const {interior, cover, blocks, ready} = result;
    const warnings = [...interior.issues, ...cover.issues].filter(issue => issue.severity !== "error");
    const stat = (title, value, note) => `<div class="stat"><div class="muted small">${title}</div><strong>${value}</strong><div class="muted small">${note}</div></div>`;
    $('[data-action="export-cover"]').disabled = !cover.template_match || interior.pages !== state.project.settings.pages
      || cover.issues.some(entry => entry.severity === "error");
    $('[data-action="export-interior"]').disabled = interior.issues.some(entry => entry.severity === "error");
    node.innerHTML = `<div class="stats">
      ${stat(tr("Wnętrze", "Interior"), `${interior.pages} ${tr("str.", "pp.")} · ${interior.width} × ${interior.height}″`, `${tr("Plan", "Plan")} · ${state.project.settings.pages}`)}
      ${stat(tr("Okładka", "Cover"), `${cover.width.toFixed(3)} × ${cover.height.toFixed(2)}″`, cover.template_match ? tr("Zgodny szablon KDP", "Matching KDP template") : tr("Niedopasowany szablon", "Template mismatch"))}
      </div>
      <div class="tags">${tag(result.brief_current ? tr("Aktualny audyt briefu", "Current brief audit") : tr("Brief wymaga audytu", "Brief audit needed"), result.brief_current ? "good" : "warn")}
      ${tag(result.volume_current ? tr("Aktualny audyt tomu", "Current book audit") : tr("Tom wymaga audytu", "Book audit needed"), result.volume_current ? "good" : "warn")}</div>
      ${blocks.length ? `<h3>${tr("Warunki publikacji", "Publication requirements")}</h3>${issueList(blocks)}` : ""}
      ${warnings.length ? `<h3>${tr("Uwagi techniczne", "Technical findings")}</h3>${issueList(warnings)}` : ""}
      ${interior.pages !== state.project.settings.pages && interior.pages >= 24 && interior.pages <= 828 && interior.pages % 2 === 0
        ? `<div class="actions">${action(tr(`Ustaw ${interior.pages} stron w planie`, `Set plan to ${interior.pages} pages`), "use-page-count", "check", "", `data-pages="${interior.pages}"`)}
          <a class="button" href="${href("cover")}">${tr("Dopasuj szablon okładki", "Match the cover template")}</a></div>` : ""}
      <div class="actions">${ready ? tag(tr("Zatwierdzone do publikacji", "Approved for publication"), "good") :
        action(tr("Zatwierdź do publikacji", "Approve for publication"), "approve-publication", "stamp", "primary", flag(Boolean(blocks.length)))}</div>`;
  } catch (error) {
    if ($("#preflight") === node) node.textContent = localizedError(error);
  }
}

function updateJob() {
  const panel = $("#job-panel");
  if (!panel) return;
  const job = state.project.job;
  if (!job?.state) {
    panel.innerHTML = "";
    return;
  }
  const label = {
    running: tr("Trwa generowanie", "Generating"), pausing: tr("Zatrzymywanie po bieżącym elemencie", "Pausing after the current item"),
    paused: tr("Przerwano generowanie", "Generation paused"), error: tr("Zadanie wymaga uwagi", "Generation needs attention"),
    complete: tr("Generowanie zakończone", "Generation complete"),
  }[job.state];
  const pending = state.route.tab === "interior" && job.scope === "rewrite-volume" && job.state === "complete"
    ? Object.values(state.project.proposals).filter(proposal => proposal.job_id === job.id).length : 0;
  panel.innerHTML = `<div class="job banner ${job.state === "error" ? "bad" : job.state === "paused" ? "warn" : ""}">
    <div><strong>${label}</strong> · ${job.done} / ${job.queue.length}
      ${["running", "pausing"].includes(job.state) ? `<progress aria-label="${label}" value="${job.done}" max="${job.queue.length}"></progress>` : ""}
      ${job.error ? `<p>${escape(job.error)}</p>` : ""}</div>
    <div>${job.state === "running" ? action(tr("Przerwij", "Pause"), "pause-job") : ["paused", "error"].includes(job.state) ?
      action(tr("Wznów", "Resume"), "resume-job", "arrow") : ""}</div></div>
    ${pending ? `<section class="block stack batch-proposals">
      <h2>${tr("Propozycje nowego tomu", "Book revision proposals")} · ${pending}</h2>
      <p class="muted small">${tr("Wybierz element oznaczony jako Propozycja w spisie treści, aby porównać obie wersje.", "Choose an item marked Proposal in the contents to compare both versions.")}</p>
      <div class="actions">${action(tr("Zastosuj wszystkie propozycje", "Apply all proposals"), "apply-book-proposals", "check", "primary")}
      ${action(tr("Odrzuć wszystkie propozycje", "Discard all proposals"), "discard-book-proposals")}</div>
    </section>` : ""}`;
}

function schedulePoll() {
  clearTimeout(state.jobTimer);
  if (state.route.view !== "project" || !["running", "pausing"].includes(state.project.job?.state)) return;
  state.jobTimer = setTimeout(async () => {
    const id = state.project.id;
    try {
      const next = await api(projectUrl());
      if (state.route.view !== "project" || state.project.id !== id) return;
      if (!["running", "pausing"].includes(next.job.state)) {
        if ($("#casefile-form")?.dataset.dirty) {
          state.project.job = next.job;
          updateJob();
          return;
        }
        await flushSave();
        if (state.project.id !== id) return;
        state.project = await api(projectUrl());
        render();
      } else {
        state.project.job = next.job;
        updateJob();
      }
    } catch (error) {
      toast(localizedError(error), true);
    }
    schedulePoll();
  }, 720);
}

const valueOf = (name, root = document) => {
  const control = $(`[name="${name}"]`, root);
  if (!control) return undefined;
  if (control.type === "checkbox") return control.checked;
  if (["number", "range"].includes(control.type)) return control.valueAsNumber;
  return control.value;
};

function objectFields(names, root) {
  return Object.fromEntries(names.map(name => [name, valueOf(name, root)]).filter(([, value]) => value !== undefined));
}

function splitCells(text) {
  return text.split(/\t|\|/).map(cell => cell.trim());
}

const lines = value => String(value || "").split(/\r?\n/).map(entry => entry.trim()).filter(Boolean);

function markCaseDirty(form) {
  form.dataset.dirty = "1";
  $("[data-case-save]", form).textContent = tr("Zmiany do zapisania", "Unsaved changes");
  $('[data-action="case-revert"]', form).hidden = false;
}

function caseFormPatch(form) {
  const field = name => valueOf(`case-${name}`, form);
  return {
    id: form.dataset.item, title: field("title"), hints: lines(field("hints")), answer: field("answer"),
    casefile: {
      opener: field("opener"), question: field("question"), candidates: lines(field("candidates")),
      show_candidates: field("show-candidates"),
      mechanism: field("mechanism"), truth: field("truth"), answer_candidate: field("answer-candidate"),
      alternative_candidate: field("alternative-candidate"), alternative: field("alternative"), deduction: lines(field("deduction")),
      documents: $$("[data-document]", form).map(doc => ({
        id: doc.dataset.document, asset: doc.dataset.asset, asset_source: doc.dataset.assetSource,
        kind: valueOf("doc-kind", doc), title: valueOf("doc-title", doc), source: valueOf("doc-source", doc),
        text: valueOf("doc-text", doc), role: valueOf("doc-role", doc), fits: lines(valueOf("doc-fits", doc)),
      })),
    },
  };
}

async function saveCaseEdits(redraw = true, force = false) {
  const form = $("#casefile-form");
  if (!form || !(force || form.dataset.dirty)) return;
  const invalid = $("input:invalid, textarea:invalid, select:invalid", form);
  if (invalid) {
    for (let section = invalid.closest("details"); section; section = section.parentElement.closest("details")) section.open = true;
    form.reportValidity();
    throw new Error(tr("Uzupełnij zaznaczone pole w aktach.", "Fill the marked field in the case file."));
  }
  await mutateProject("", {item: caseFormPatch(form)}, redraw);
  if (form.isConnected) {
    delete form.dataset.dirty;
    $("[data-case-save]", form).textContent = tr("Akta zapisane", "Case file saved");
    $('[data-action="case-revert"]', form).hidden = true;
    updateItemStatus();
  }
}

function applyCaseFinding() {
  const target = state.caseFinding;
  if (!target || target.item !== currentItem()?.id || state.route.tab !== "interior") return;
  const doc = $(`#casefile-form [data-document="${CSS.escape(target.document)}"]`);
  if (doc) {
    doc.open = true;
    $("summary", doc).focus({preventScroll: true});
    doc.scrollIntoView({block: "center"});
  }
  state.caseFinding = null;
}

function editedItem() {
  const item = currentItem();
  const root = $('[data-patch="item"]');
  if (!item || !root) return item;
  return {
    ...(item.casefile ? {id: item.id} : {
      ...item, title: valueOf("item-title", root), chapter: valueOf("item-chapter", root),
      difficulty: valueOf("item-difficulty", root) || 1, hints: lines(valueOf("item-hints", root)),
      answer: valueOf("item-answer", root),
    }),
    blocks: $$("[data-block]", root).map((row, i) => {
      const kind = valueOf("type", row);
      const prior = kind === item.blocks[i].type || (kind === "pagebreak" && item.blocks[i].type === "break")
        ? item.blocks[i] : {};
      if (kind === "table") {
        const headers = splitCells(valueOf("headers", row) || "");
        const rows = (valueOf("rows", row) || "").split(/\r?\n/).filter(Boolean).map(splitCells);
        return {...prior, type: kind, headers: headers.length === 1 && !headers[0] ? [] : headers, rows};
      }
      return {...prior, type: kind, ...(kind === "writing" ? {manual: true} : {}),
        ...objectFields(["text", "lines", "caption"], row)};
    }),
  };
}

function patchFrom(root, control) {
  const kind = root.dataset.patch;
  if (kind === "item") return {item: editedItem()};
  if (kind === "plan") return {plan: $$("[data-chapter]", root).map(row => ({
    id: row.dataset.chapter, title: valueOf("chapter-title", row), count: valueOf("chapter-count", row),
    difficulty: valueOf("chapter-difficulty", row), focus: valueOf("chapter-focus", row),
    list_heading: valueOf("chapter-list-heading", row),
  }))};
  if (kind === "settings") return {settings: objectFields(["width", "height", "pages", "paper", "ink", "bleed"], root)};
  if (kind.startsWith("empik-")) {
    const name = control.name;
    const value = name === "price_net_pln" ? control.value : valueOf(name, root);
    if (["title", "author", "language"].includes(name)) return {[name]: value};
    if (name === "subtitle") return {cover: {subtitle: value}};
    const empik = {[name]: value};
    if (["ai_text", "ai_cover", "ai_disclosure"].includes(name)) {
      $("[data-empik-disclosure]", root).hidden = !(valueOf("ai_text", root) || valueOf("ai_cover", root));
      $('[name="ai_disclosure_approved"]', root).checked = false;
      empik.ai_disclosure_approved = false;
    }
    return {empik};
  }
  const basics = objectFields(["title", "author", "language"], root);
  if (kind === "brief") return {...basics, cover: objectFields(["subtitle"], root),
    brief: objectFields(["audience", "tone", "goal", "constraints"], root)};
  return {...basics, cover: objectFields(["subtitle", "back", "spine", "font", "title_size", "body_size",
    "author_size", "background", "foreground", "accent", "zoom", "x", "y"], root)};
}

function mergePatch(first, next) {
  const merged = {...first, ...next};
  for (const key of ["settings", "cover", "brief", "empik"]) {
    if (first?.[key] && next[key]) merged[key] = {...first[key], ...next[key]};
  }
  return merged;
}

function queueSave(patch) {
  state.dirty = mergePatch(state.dirty, patch);
  state.saved = tr("Zapisywanie…", "Saving…");
  updateSaveState();
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(() => flushSave().catch(showSaveError), 420);
}

function showSaveError(error) {
  state.saved = tr("Zapis nie powiódł się", "Save failed");
  updateSaveState();
  toast(localizedError(error), true);
}

function flushSave() {
  clearTimeout(state.saveTimer);
  if (!state.dirty) return state.saveChain;
  const body = state.dirty;
  const url = projectUrl();
  state.dirty = null;
  const save = state.saveChain.catch(() => {}).then(async () => {
    try {
      state.project = await api(url, body, "PATCH");
    } catch (error) {
      state.dirty = mergePatch(body, state.dirty || {});
      throw error;
    }
    state.saved = state.dirty ? tr("Zapisywanie…", "Saving…") : tr("Zapisano lokalnie", "Saved locally");
    updateSaveState();
    updateItemStatus();
    updateTemplate();
    updatePreview();
    updatePublication();
    if (body.cover || body.title !== undefined || body.author !== undefined) {
      $$("[data-cover-front]").forEach(image => {
        image.src = `${projectUrl("case-front")}?variant=${image.dataset.coverFront}&v=${Date.now()}`;
      });
    }
    const masthead = $(".project-head h1");
    if (masthead) masthead.textContent = state.project.title;
    const printTags = $("#project-print-tags");
    if (printTags) printTags.innerHTML = projectPrintTags(state.project);
    const progress = $("#project-progress");
    if (progress) progress.innerHTML = projectProgress(state.project);
    updatePaletteSelection(state.project.cover);
    const language = $("#project-language");
    if (language) language.textContent = state.project.language === "pl" ? "PL" : "EN-US";
    const briefApprove = $('[data-action="approve-brief"]');
    if (briefApprove) briefApprove.disabled = !state.project.brief_current || state.project.brief_accepted;
    const briefButtons = $$('[data-action="generate-one"], [data-action="generate-chapter"], [data-action="generate-volume"]');
    briefButtons.forEach(button => { button.disabled = !state.project.brief_accepted; });
  });
  state.saveChain = save;
  return save;
}

async function mutateProject(endpoint, body = {}, redraw = true) {
  await flushSave();
  const project = await api(projectUrl(endpoint), body, endpoint ? "POST" : "PATCH");
  if (state.project?.id !== project.id) return;
  state.project = project;
  if (redraw) render();
  schedulePoll();
}

async function exportPdf(part) {
  await flushSave();
  const response = await api(projectUrl(`export/${part}`), {});
  await downloadResponse(response, `${part}.pdf`);
  toast(tr("PDF zapisany także w folderze projektu.", "PDF also saved in the project folder."));
}

async function downloadResponse(response, filename) {
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = response.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1] || filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

async function buildEmpikPackage() {
  await flushSave();
  const node = $("#empik-package");
  if (!node) return;
  const id = state.project.id;
  node.dataset.request = String(Number(node.dataset.request || 0) + 1);
  node.textContent = tr("Składam pakiet i sprawdzam gotowe pliki…", "Building the package and checking the generated files…");
  try {
    const report = await api(projectUrl("empik-package"), {});
    if (node.isConnected && state.project.id === id) await updatePublication(report);
  } catch (error) {
    if (node.isConnected && state.project.id === id) await updatePublication();
    throw error;
  }
}

async function copyEmpikMetadata() {
  await flushSave();
  const report = await api(projectUrl("empik-report"));
  const text = report.metadata_text;
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    toast(tr("Skopiowano dane publikacji.", "Publication metadata copied."));
  } catch {
    showDialog(tr("Dane do skopiowania", "Metadata to copy"), area("empik-copy-text", text, 12, 'readonly class="empik-copy-text"'));
    $(".empik-copy-text").select();
  }
}

function openEmpikFinding({tab, field, page}) {
  if (!["brief", "interior", "cover", "publication"].includes(tab)) return;
  state.empikTarget = {tab, field, project: state.project.id};
  if (tab === "interior" && Number(page) > 0) {
    state.page = Number(page);
    state.section = "all";
    state.spread = false;
  }
  if (state.route.tab === tab) {
    updatePreview();
    applyEmpikTarget();
  } else {
    location.hash = href(tab);
  }
}

async function shiftBlock(actionName, index) {
  const item = editedItem();
  if (actionName === "block-add") item.blocks.push({type: "text", text: ""});
  else if (actionName === "block-delete") item.blocks.splice(index, 1);
  else {
    const next = index + (actionName === "block-up" ? -1 : 1);
    [item.blocks[index], item.blocks[next]] = [item.blocks[next], item.blocks[index]];
  }
  await mutateProject("", {item});
}

async function testProvider(id, task, model, loadCatalog = false) {
  const key = providerTestKey(id, task);
  if (state.providerTests.has(key)) return;
  state.providerTests.set(key, {state: "testing"});
  updateProviderTests();
  try {
    const {settings} = await api(loadCatalog ? "/api/providers/catalog" : "/api/providers/test", {id, task, model: model || null});
    const provider = state.providers.providers.find(record => record.id === id);
    const updated = settings.providers.find(record => record.id === id);
    if (provider && updated) {
      provider.status[task] = updated.status[task];
      provider.catalogs = updated.catalogs;
    }
  } catch (error) {
    const provider = state.providers.providers.find(record => record.id === id);
    if (provider) provider.status[task] = {state: "error", model: model || provider.default_models[task] || "",
      code: error.code, message: error.message};
  } finally {
    state.providerTests.delete(key);
    updateProviderTests();
  }
}

async function runAction(button) {
  const {action: name, id} = button.dataset;
  if (name === "shuffle-idea") {
    state.idea = (state.idea + 1 + Math.floor(Math.random() * (ideas.length - 1))) % ideas.length;
    $("#book-idea").innerHTML = ideaCard();
    $('#book-idea [data-action="shuffle-idea"]').focus();
    return;
  }
  if (name === "use-idea") {
    projectDialog(button.dataset.profile, false, ideas[state.idea]);
    return;
  }
  if (name === "trash-project") {
    const project = state.projects.find(entry => entry.id === id);
    if (!project) return;
    showDialog(tr("Przenieść projekt do Kosza?", "Move project to Trash?"), `<div class="stack">
      <p><strong>${escape(project.title)}</strong> · ${isEmpik(project) ? "Empik Selfpublishing" : "Amazon KDP"}</p>
      <p class="muted">${tr("Możesz przywrócić ten projekt z Kosza. Powiązane wydania pozostaną w Bibliotece.", "You can restore this project from Trash. Linked editions will stay in the Library.")}</p>
      <div class="actions">${action(tr("Przenieś do Kosza", "Move to Trash"), "confirm-trash", "trash", "danger", `data-id="${id}"`)}
      ${action(tr("Anuluj", "Cancel"), "close-dialog")}</div>
    </div>`);
    return;
  }
  if (name === "confirm-trash" || name === "restore-project") {
    const trash = name === "confirm-trash";
    await api(`/api/projects/${id}/${trash ? "trash" : "restore-project"}`, {});
    if (trash) {
      $("#dialog").close();
      if (state.project?.id === id) state.project = null;
    }
    await loadRoute();
    toast(tr(trash ? "Projekt jest w Koszu." : "Projekt wrócił do Biblioteki.", trash ? "Project moved to Trash." : "Project restored to the Library."));
    return;
  }
  if (name === "new" || name === "demo") {
    projectDialog(button.dataset.profile, name === "demo");
    return;
  }
  if (name === "close-dialog") {
    $("#dialog").close();
    return;
  }
  if (name === "add-provider" || name === "edit-provider") {
    providerDialog(id);
    return;
  }
  if (["save-route", "test-route", "test-provider", "remove-provider"].includes(name)) {
    const route = button.closest("[data-route]");
    const task = route?.dataset.route || button.dataset.task;
    const provider = id || valueOf("route-provider", route);
    const model = route ? valueOf("route-model", route).trim() : undefined;
    if (name === "save-route") {
      state.providers = await api("/api/providers/route", {task, provider_id: provider || null, model: model || null});
      toast(tr("Zapisano wybór.", "Route saved."));
    } else if (name === "remove-provider") {
      state.providers = await api("/api/providers/remove", {id});
      $("#dialog").close();
    } else {
      await testProvider(provider, task, model, name === "test-route");
      return;
    }
    render();
    return;
  }
  if (!state.project) return;
  const item = currentItem();
  switch (name) {
    case "derive-investigation":
      showDialog(tr("Utwórz próbkę z projektu", "Create sample from project"), `<div class="stack">
        <p>${tr("Osobny projekt przejmie tytuł, podtytuł, autora i brief. Zacznie się od trzech nowych spraw.",
          "A separate project will use the title, subtitle, author and brief. It starts with three new cases.")}</p>
        <div>${action(tr("Utwórz osobną próbkę", "Create separate sample"), "confirm-derive", "plus", "primary")}</div>
      </div>`);
      break;
    case "confirm-derive": {
      await flushSave();
      const sample = await api(projectUrl("derive-investigation"), {});
      $("#dialog").close();
      location.hash = href("interior", sample.id);
      break;
    }
    case "promote-investigation":
      await saveCaseEdits(false);
      await mutateProject("promote-investigation");
      location.hash = href("brief");
      break;
    case "open-case-finding":
      await saveCaseEdits(false);
      state.item = id;
      state.section = "all";
      state.caseFinding = {item: id, document: button.dataset.document};
      state.casePreviewRef = button.dataset.document;
      if (state.route.tab === "interior") {
        render();
        await updatePreview(true);
      } else {
        location.hash = href("interior");
      }
      break;
    case "case-doc-add": {
      const list = $("#case-documents");
      const used = new Set($$("[data-document]", list).map(row => row.dataset.document));
      const free = [..."ABCDEFGH"].find(letter => !used.has(letter));
      if (free) {
        list.insertAdjacentHTML("beforeend", caseDocEditor({id: free}, true));
        markCaseDirty($("#casefile-form"));
        $("[name=doc-title]", list.lastElementChild).focus();
      }
      button.disabled = used.size >= 7;
      break;
    }
    case "case-doc-remove":
      if ($$("#case-documents [data-document]").length <= 2) throw new Error(tr("Zachowaj co najmniej dwa materiały.", "Keep at least two exhibits."));
      button.closest("[data-document]").remove();
      markCaseDirty($("#casefile-form"));
      $('[data-action="case-doc-add"]').disabled = false;
      break;
    case "case-doc-remove-art": {
      const doc = button.closest("[data-document]");
      doc.dataset.asset = "";
      doc.dataset.assetSource = "";
      markCaseDirty($("#casefile-form"));
      button.remove();
      break;
    }
    case "case-revert":
      render();
      break;
    case "case-doc-illustration":
      await saveCaseEdits(false);
      illustrationDialog(currentItem(), button.closest("[data-document]").dataset.document);
      break;
    case "case-cover-swap":
      await mutateProject("case-cover-swap");
      break;
    case "case-use-description": {
      await flushSave();
      const offer = await api(projectUrl("case-offer"));
      await mutateProject("", {empik: {description: offer.description}});
      toast(tr("Wstawiono opis do metadanych.", "Description added to metadata."));
      break;
    }
    case "page-layout":
      await pageLayoutDialog();
      break;
    case "move-page-element":
      await movePageElement(button);
      break;
    case "add-page-text":
    case "edit-page-text":
      await pageTextDialog(button.dataset.target, id, button.closest(".page-layout-dialog")?.dataset.page);
      break;
    case "delete-page-text":
      await mutateProject("", {text_blocks: state.project.text_blocks.filter(block => block.id !== id)});
      if (button.dataset.layoutPage) await pageLayoutDialog(Number(button.dataset.layoutPage));
      else await pageTextDialog();
      break;
    case "open-illustration":
      if (item) illustrationDialog(item);
      break;
    case "toggle-focus":
      state.focus = !state.focus;
      $(".editor-grid").classList.toggle("focused", state.focus);
      button.setAttribute("aria-pressed", String(state.focus));
      break;
    case "cover-palette": {
      const [, , background, foreground] = coverPalettes[Number(button.dataset.index)];
      const colors = {background, foreground};
      for (const [field, value] of Object.entries(colors)) $('[data-patch="cover"] [name="' + field + '"]').value = value;
      queueSave({cover: colors});
      updatePaletteSelection(colors);
      break;
    }
    case "create-empik-edition":
      empikEditionDialog();
      break;
    case "build-empik-package":
      await buildEmpikPackage();
      break;
    case "download-press-package": {
      await flushSave();
      const response = await api(projectUrl("press-package"), {});
      await downloadResponse(response, "wersja-sie-sypie-empik-b5-roboczy.zip");
      break;
    }
    case "copy-empik-metadata":
      await copyEmpikMetadata();
      break;
    case "download-empik-file": {
      await flushSave();
      const file = button.dataset.file;
      const response = await api(`${projectUrl("empik-download")}?file=${encodeURIComponent(file)}`);
      await downloadResponse(response, file);
      break;
    }
    case "open-empik-finding":
      openEmpikFinding(button.dataset);
      break;
    case "pick-item":
      await saveCaseEdits(false);
      await flushSave();
      state.item = id;
      render();
      await updatePreview(true);
      break;
    case "open-preview":
      await saveCaseEdits(false);
      await openLargePreview();
      break;
    case "close-preview":
      $("#large-preview").close();
      break;
    case "previous-page":
    case "next-page":
      await goToPreviewPage(adjacentPreviewPage(name === "previous-page" ? -1 : 1));
      break;
    case "audit-brief":
    case "audit-item":
    case "audit-volume": {
      await saveCaseEdits(false);
      const markup = button.innerHTML;
      button.setAttribute("aria-busy", "true");
      button.textContent = tr("Audyt trwa…", "Auditing…");
      try {
        await mutateProject("audit", {kind: name.slice(6), item: item?.id});
      } finally {
        button.removeAttribute("aria-busy");
        if (button.isConnected) button.innerHTML = markup;
      }
      break;
    }
    case "approve-brief":
    case "approve-item":
    case "approve-all":
    case "approve-publication":
      await saveCaseEdits(false);
      await mutateProject("approve", {kind: name.slice(8), item: item?.id});
      break;
    case "generate-one":
    case "generate-chapter":
    case "generate-volume":
    case "regenerate":
      await saveCaseEdits(false);
      await mutateProject("generate", {scope: name === "regenerate" ? name : name.slice(9),
        chapter: $("#generation-chapter")?.value || state.project.plan[0]?.id, item: item?.id});
      break;
    case "rewrite-volume":
      showDialog(tr("Wygeneruj tom od nowa", "Regenerate book"), `<div class="stack">
        <p>${tr(`Studio przygotuje ${state.project.items.length} propozycji. Obecna treść będzie dostępna podczas porównania.`,
          `Studio will prepare ${state.project.items.length} proposals. The current text stays available for comparison.`)}</p>
        ${state.project.demo ? field(tr("Użyj dostawców AI przypisanych do pisania i audytu", "Use the AI providers assigned to writing and audit"),
          input("rewrite-use-configured", "1", "checkbox", 'id="rewrite-use-configured"')) : ""}
        ${state.project.demo ? `<p class="muted small">${tr("Domyślnie Studio tworzy lokalne warianty demonstracyjne. Opcja AI używa połączeń zapisanych w ustawieniach.", "Studio defaults to local demo alternatives. The AI option uses the connections saved in settings.")}</p>` : ""}
        <div class="actions">${action(tr("Przygotuj propozycje", "Create proposals"), "confirm-rewrite-volume", "shuffle", "primary")}
        ${action(tr("Dostawcy AI", "AI providers"), "configure-rewrite", "settings")}</div>
      </div>`);
      break;
    case "confirm-rewrite-volume":
      await mutateProject("generate", {scope: "rewrite-volume", use_configured: Boolean($("#rewrite-use-configured")?.checked)});
      $("#dialog").close();
      break;
    case "configure-rewrite":
      $("#dialog").close();
      location.hash = "#/providers";
      break;
    case "apply-book-proposals":
    case "discard-book-proposals": {
      const apply = name === "apply-book-proposals";
      showDialog(apply ? tr("Zastosować propozycje?", "Apply the proposals?") : tr("Odrzucić propozycje?", "Discard the proposals?"), `
        <div class="stack"><p>${apply ? tr("Poprzednią treść zachowasz w historii wersji.", "The earlier text will be available in version history.") :
          tr("Po odrzuceniu zostanie dotychczasowa wersja tomu.", "The current version stays after discarding.")}</p>
          <div class="actions">${action(apply ? tr("Zastosuj propozycje", "Apply proposals") : tr("Odrzuć propozycje", "Discard proposals"),
            apply ? "confirm-apply-book" : "confirm-discard-book", apply ? "check" : "cross", apply ? "primary" : "danger")}</div>
        </div>`);
      break;
    }
    case "confirm-apply-book":
    case "confirm-discard-book":
      await mutateProject("proposal", {batch: true, accept: name === "confirm-apply-book"});
      $("#dialog").close();
      break;
    case "resume-job":
      await mutateProject("generate", {resume: true});
      break;
    case "pause-job":
      await mutateProject("pause");
      break;
    case "accept-proposal":
    case "reject-proposal":
      await mutateProject("proposal", {item: item.id, accept: name === "accept-proposal"});
      break;
    case "move-up":
    case "move-down":
      await mutateProject("", {move: {id: item.id, direction: name.slice(5)}});
      break;
    case "delete-item":
      await mutateProject("", {delete: item.id});
      break;
    case "block-add":
    case "block-delete":
    case "block-up":
    case "block-down":
      await saveCaseEdits(false);
      await shiftBlock(name, Number(button.dataset.index));
      break;
    case "add-chapter":
    case "remove-chapter":
      await flushSave();
      await mutateProject("", {plan: name === "add-chapter" ? [...state.project.plan,
        {id: crypto.randomUUID().slice(0, 8), title: tr("Nowy rozdział", "New chapter"), count: 1, difficulty: 1, focus: ""}]
        : state.project.plan.filter(chapter => chapter.id !== id)});
      break;
    case "restore-version":
    case "undo":
      await mutateProject("restore", {version: id});
      break;
    case "generate-nano-cover":
    case "generate-image": {
      const variant = button.dataset.variant || "a";
      const directions = valueOf(variant === "b" ? "cover-alternate-directions" : "cover-directions");
      const nano = name === "generate-nano-cover";
      if (nano) {
        button.textContent = tr("Nano Banana tworzy okładkę…", "Nano Banana is creating the cover…");
        button.setAttribute("aria-busy", "true");
      }
      try {
        await mutateProject("concept", {directions, nano_banana: nano, variant});
        toast(tr("Dodano grafikę okładki.", "Cover artwork added."));
      } finally {
        button.removeAttribute("aria-busy");
        if (button.isConnected && nano) button.textContent = variant === "b" ? tr("Wygeneruj B przez Nano Banana", "Generate B with Nano Banana") :
          tr("Generuj przez Nano Banana", "Generate with Nano Banana");
      }
      break;
    }
    case "remove-image":
      await mutateProject("", {cover: {image: ""}});
      break;
    case "use-page-count":
      await mutateProject("", {settings: {pages: Number(button.dataset.pages)}});
      break;
    case "export-interior":
    case "export-cover":
      await exportPdf(name.slice(7));
      break;
  }
}

document.addEventListener("click", async event => {
  const button = event.target.closest("button[data-action]");
  if (!button || button.disabled || button.getAttribute("aria-disabled") === "true") return;
  const managedControl = ["previous-page", "next-page", "open-preview", "close-preview", "test-route", "test-provider", "case-doc-add"].includes(button.dataset.action);
  try {
    if (!managedControl) button.disabled = true;
    await runAction(button);
  } catch (error) {
    toast(localizedError(error), true);
  } finally {
    if (!managedControl && button.isConnected) button.disabled = false;
  }
});

$("#large-preview").addEventListener("close", event => {
  if (event.currentTarget.open) return;
  event.currentTarget.replaceChildren();
  $('#preview [data-action="open-preview"]')?.focus();
  updatePreview();
});

$("#large-preview").addEventListener("keydown", event => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.target.matches("input, select, textarea")) return;
  const step = {ArrowLeft: -1, ArrowRight: 1}[event.key];
  if (!step || !event.currentTarget.querySelector("[data-preview-page]")) return;
  event.preventDefault();
  goToPreviewPage(adjacentPreviewPage(step));
});

document.addEventListener("input", event => {
  const target = event.target;
  if (target.form?.id === "casefile-form") {
    markCaseDirty(target.form);
  }
  if (target.name === "route-model") updateProviderTests();
  const root = target.closest("[data-patch]");
  if (!root || ["type", "content-image"].includes(target.name) || !target.validity.valid ||
      (target.type === "number" && target.name !== "price_net_pln" && !target.value)) return;
  queueSave(patchFrom(root, target));
});

document.addEventListener("change", async event => {
  const target = event.target;
  try {
    if (target.id === "ui-language") {
      await flushSave();
      state.ui = target.value;
      localStorage.setItem("kdp-ui", state.ui);
      state.saved = "";
      render();
    } else if (target.id === "provider-kind") {
      $("#provider-fields").innerHTML = providerFields(target.value);
    } else if (target.name === "route-provider") {
      updateProviderTests();
    } else if (target.name === "catalog-model") {
      const row = target.closest("[data-route]");
      const manual = target.value === "__manual";
      const modelInput = $('[name="route-model"]', row);
      row.dataset.manualModel = manual ? valueOf("route-provider", row) : "";
      if (!manual) modelInput.value = target.value;
      updateProviderTests();
      if (manual) modelInput.focus();
    } else if (target.id === "audit-select") {
      state.item = target.value;
      render();
    } else if (target.form?.id === "create-project" && ["profile", "language"].includes(target.name)) {
      updateProjectDialog(target.form);
    } else if (target.name === "preview-section") {
      state.section = target.value;
      state.page = 1;
      await updatePreview(true);
    } else if (target.name === "preview-guides") {
      state.guides = target.value;
      $$('[name="preview-guides"]').forEach(control => { control.value = state.guides; });
      $$(".print-legend").forEach(legend => { legend.hidden = state.guides !== "1"; });
      await updatePreview();
    } else if (target.name === "preview-spread") {
      state.spread = target.value === "1";
      $$('[name="preview-spread"]').forEach(control => { control.value = target.value; });
      $("#large-preview").classList.toggle("spread", state.spread);
      await updatePreview();
    } else if (target.hasAttribute("data-preview-jump")) {
      await goToPreviewPage(Number(target.value));
    } else if (target.name === "preview-zoom") {
      const surface = $(".large-preview-display");
      surface.classList.toggle("fit-sheet", target.value === "fit");
      surface.style.setProperty("--preview-zoom", target.value === "fit" ? "1" : target.value);
    } else if (target.name === "type" && target.closest("[data-block]")) {
      await mutateProject("", {item: editedItem()});
    } else if (["cover-image", "cover-image-b", "template", "content-image"].includes(target.name) && target.files[0]) {
      const file = target.files[0];
      if (target.name === "content-image") {
        const index = Number(target.closest("[data-block]").dataset.block);
        await flushSave();
        const {asset} = await api(projectUrl("image?target=interior"), file);
        const item = editedItem();
        item.blocks[index].asset = asset;
        item.blocks[index].source = "upload";
        await mutateProject("", {item});
      } else {
        const endpoint = {template: "template", "cover-image-b": "image?variant=b"}[target.name] || "image";
        await mutateProject(endpoint, file);
      }
    }
  } catch (error) {
    toast(localizedError(error), true);
  }
});

document.addEventListener("submit", async event => {
  if (!["create-project", "create-empik-edition", "provider-form", "page-text-form", "illustration-form",
        "casefile-form", "case-parameters", "case-playtest"].includes(event.target.id)) return;
  event.preventDefault();
  const form = event.target;
  const data = Object.fromEntries(new FormData(form));
  const submit = $('button[type="submit"]', form);
  submit.disabled = true;
  try {
    if (form.id === "casefile-form") {
      await saveCaseEdits(true, true);
      const status = $("#casefile-form [data-case-save]");
      if (status) status.textContent = tr("Akta zapisane", "Case file saved");
    } else if (form.id === "case-parameters") {
      await mutateProject("", {investigation: {target: Number(data["case-target"]), mechanisms: new FormData(form).getAll("mechanism")}});
      toast(tr("Zapisano zakres tomu.", "Book scope saved."));
    } else if (form.id === "case-playtest") {
      await saveCaseEdits(false);
      await mutateProject("", {playtest: {item: currentItem().id, minutes: Number(data.minutes), note: data.note}});
      toast(tr("Zapisano wynik testu.", "Playtest result saved."));
    } else if (form.id === "illustration-form") {
      const status = $('[role="status"]', form);
      status.textContent = tr("Nano Banana generuje ilustrację…", "Nano Banana is generating the illustration…");
      try {
        await mutateProject("illustration", {item: form.dataset.item, directions: data.directions, document: data.document});
        if ($("#illustration-form") === form) $("#dialog").close();
        if (state.route.tab === "interior" && currentItem()?.id === form.dataset.item) await updatePreview(true);
        toast(tr("Dodano czarno-białą ilustrację.", "Black-and-white illustration added."));
      } finally {
        status.textContent = "";
      }
    } else if (form.id === "page-text-form") {
      const blocks = state.project.text_blocks || [];
      const block = {...data, id: form.dataset.id || crypto.randomUUID()};
      const text_blocks = form.dataset.id ? blocks.map(entry => entry.id === block.id ? block : entry) : [...blocks, block];
      if (state.route.tab === "interior" && state.previewAnchor !== block.target) {
        state.textJump = block.target;
        state.section = "all";
      }
      await mutateProject("", {text_blocks});
      if (form.dataset.returnPage && form.dataset.initialTarget === block.target) {
        await pageLayoutDialog(Number(form.dataset.returnPage));
      } else {
        $("#dialog").close();
      }
    } else if (form.id === "create-project") {
      const mystery = data.profile === "mystery" && !data.seed;
      const parameters = mystery ? {workflow: "investigation", target: Number(data["case-target"]),
        mechanisms: new FormData(form).getAll("mechanism")} : {};
      const project = await api("/api/projects", {...data, ...parameters, demo: Boolean(!mystery && (data.demo || data.seed)), seed: Boolean(data.seed)});
      $("#dialog").close();
      location.hash = href(data.seed || mystery ? "interior" : "brief", project.id);
    } else if (form.id === "create-empik-edition") {
      await flushSave();
      const project = await api(projectUrl("empik"), {format: data.format, language: data.language, reuse_cover: Boolean(data.reuse_cover)});
      $("#dialog").close();
      location.hash = href("publication", project.id);
    } else {
      const metadata = state.providers.kinds.find(row => row.id === data.kind);
      const config = {
        id: form.dataset.id, kind: data.kind, ...objectFields(["name", "timeout", "executable", "endpoint", "clear_key"], form),
        default_models: Object.fromEntries(metadata.capabilities.map(task => [task, data[`model-${task}`]])),
        capabilities: metadata.capabilities.filter(task => !metadata.configurable_capabilities || data[`cap-${task}`]),
      };
      state.providers = await api("/api/providers/save", {config, api_key: data.api_key || undefined});
      $("#dialog").close();
      render();
    }
  } catch (error) {
    toast(localizedError(error), true);
  } finally {
    submit.disabled = false;
  }
});

window.addEventListener("hashchange", loadRoute);
window.addEventListener("beforeunload", event => {
  if (state.dirty || $("#casefile-form")?.dataset.dirty) {
    event.preventDefault();
    event.returnValue = "";
  }
});

async function init() {
  try {
    state.bootstrap = await api("/api/bootstrap");
    await loadRoute();
  } catch (error) {
    $("#main").textContent = localizedError(error);
  }
}

init();
