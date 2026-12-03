const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const http = require("node:http");
const tools = path.join(process.env.USERPROFILE, ".cache", "codex-runtimes", "codex-primary-runtime", "dependencies", "node", "node_modules");
const {chromium} = require(process.env.KDP_PLAYWRIGHT || path.join(tools, "playwright"));
const base = process.env.KDP_TEST_URL || "http://127.0.0.1:8765";
const chrome = process.env.KDP_CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const output = path.join(process.cwd(), "tmp", "browser");
fs.mkdirSync(output, {recursive: true});

async function click(page, name, scope = page) {
  await scope.locator(`[data-action="${name}"]`).first().click();
}

async function waitText(page, selector, text) {
  await page.waitForFunction(([selector, text]) => document.querySelector(selector)?.textContent.includes(text), [selector, text]);
}

async function tab(page, id) {
  await page.locator(`.tabs a[href$="/${id}"]`).click();
  await page.waitForFunction(id => document.querySelector('.tabs a[aria-current]')?.hash.endsWith("/" + id), id);
}

async function waitForProofImage(page, selector, options) {
  await page.waitForFunction(([selector, options]) => {
    const image = document.querySelector(selector);
    if (!image?.complete || !image.naturalWidth) return false;
    const parameters = new URL(image.src).searchParams;
    return Object.entries(options).every(([key, value]) => parameters.get(key) === String(value));
  }, [selector, options]);
}

async function testLargePreview(page) {
  const preview = page.locator("#preview");
  const dialog = page.locator("#large-preview");
  const openButton = preview.locator('[data-action="open-preview"]');
  const modalImage = "#large-preview[open] img";
  const inlineImage = "#preview img";
  const inlinePage = preview.locator("[data-preview-page]");

  await preview.locator('[name="preview-section"]').selectOption("answer");
  await waitForProofImage(page, inlineImage, {part: "interior", section: "answer"});
  const first = Number((await inlinePage.textContent()).split(" /")[0]);
  await click(page, "next-page", preview);
  const start = first + 1;
  await waitForProofImage(page, inlineImage, {section: "answer", page: start});
  await openButton.click();
  await page.getByRole("dialog").waitFor();
  await waitForProofImage(page, modalImage, {section: "answer", page: start, quality: "large"});
  const image = page.locator(modalImage);
  assert((await image.evaluate(node => node.naturalWidth)) >= 1700);
  await page.screenshot({path: path.join(output, "enlarged-preview.png")});
  const widthAtFit = await image.evaluate(node => node.clientWidth);
  await dialog.locator('[name="preview-zoom"]').selectOption("1.5");
  assert((await image.evaluate(node => node.clientWidth)) > widthAtFit);
  await dialog.locator('[name="preview-zoom"]').selectOption("1");
  assert.match(await dialog.locator("[data-preview-page]").textContent(), new RegExp(`^\\s*${start}\\s*/\\s*\\d+`));
  await dialog.locator(".large-preview-display").focus();
  await page.keyboard.press("ArrowRight");
  await waitForProofImage(page, modalImage, {section: "answer", page: start + 1, quality: "large"});
  await page.keyboard.press("ArrowLeft");
  await waitForProofImage(page, modalImage, {section: "answer", page: start, quality: "large"});
  await click(page, "next-page", dialog);
  await waitForProofImage(page, modalImage, {section: "answer", page: start + 1, quality: "large"});
  await click(page, "previous-page", dialog);
  await waitForProofImage(page, modalImage, {section: "answer", page: start, quality: "large"});

  const jump = dialog.locator("[data-preview-jump]");
  const destination = await jump.locator("option").evaluateAll((options, start) => {
    return options.map(option => Number(option.value)).find(page => page > start + 1);
  }, start);
  assert(Number.isInteger(destination), "The enlarged proof offers a later page in the answer key");
  await jump.selectOption(String(destination));
  await waitForProofImage(page, modalImage, {section: "answer", page: destination, quality: "large"});
  await click(page, "close-preview", dialog);
  await dialog.waitFor({state: "hidden"});
  await waitForProofImage(page, inlineImage, {section: "answer", page: destination});
  assert.match(await inlinePage.textContent(), new RegExp(`^\\s*${destination}\\s*/`));

  await openButton.click();
  await waitForProofImage(page, modalImage, {section: "answer", page: destination, quality: "large"});
  await page.keyboard.press("Escape");
  await dialog.waitFor({state: "hidden"});
  assert(await openButton.evaluate(button => button === document.activeElement));

  await page.setViewportSize({width: 390, height: 844});
  await openButton.click();
  await waitForProofImage(page, modalImage, {section: "answer", page: destination, quality: "large"});
  const bounds = await dialog.boundingBox();
  assert(bounds.width <= 390 && bounds.height <= 844);
  await dialog.locator('[name="preview-zoom"]').selectOption("2");
  assert(await dialog.locator(".large-preview-display").evaluate(node => node.scrollWidth > node.clientWidth));
  await click(page, "close-preview", dialog);
  await page.setViewportSize({width: 1440, height: 900});

  await tab(page, "cover");
  await preview.locator('[name="preview-guides"]').selectOption("reference");
  await waitForProofImage(page, inlineImage, {part: "cover", guides: "reference"});
  await openButton.click();
  await waitForProofImage(page, modalImage, {part: "cover", guides: "reference", page: 1, quality: "large"});
  assert(!(await dialog.locator('[data-action="next-page"]').isVisible()));
  assert(!(await dialog.locator("[data-preview-jump]").isVisible()));
  await click(page, "close-preview", dialog);
  await dialog.waitFor({state: "hidden"});
  console.log("PASS enlarged proof: resolution, zoom, section, pagination, jump, close sync, keyboard, mobile, and cover guides");
}

async function download(page, part, profile) {
  const download = page.waitForEvent("download");
  await click(page, "export-" + part);
  const file = await download;
  assert.equal(file.suggestedFilename(), `${profile}-${part}.pdf`);
  await file.saveAs(path.join(output, file.suggestedFilename()));
}

async function testProviderFailures(page) {
  let slow = false;
  let markReceived;
  const firstReceived = new Promise(resolve => { markReceived = resolve; });
  const fixture = http.createServer((request, response) => {
    request.resume();
    request.on("end", () => {
      if (slow) return;
      markReceived(() => {
        response.writeHead(401, {"Content-Type": "application/json"});
        response.end(JSON.stringify({error: "Fixture access denied"}));
      });
    });
  });
  await new Promise(resolve => fixture.listen(0, "127.0.0.1", resolve));
  try {
    await click(page, "add-provider");
    await page.locator("#provider-kind").selectOption("custom");
    await page.locator('#provider-form [name="name"]').fill("Fixture KDP");
    await page.locator('#provider-form [name="endpoint"]').fill(`http://127.0.0.1:${fixture.address().port}/generate`);
    await page.locator('#provider-form [name="api_key"]').fill("fixture-invalid");
    await page.locator('#provider-form [name="timeout"]').fill("3");
    await page.locator('#provider-form [name="model-writing"]').fill("fixture-model");
    await page.locator('#provider-form button[type="submit"]').click();
    const connection = page.locator(".block > .stack").filter({has: page.getByText("Fixture KDP", {exact: true})});
    const id = await connection.locator('[data-action="edit-provider"]').getAttribute("data-id");
    const writeTest = connection.locator('[data-action="test-provider"][data-task="writing"]');
    const writing = page.locator('[data-route="writing"]');
    await writing.locator('[name="route-provider"]').selectOption(id);
    await writing.locator('[name="route-model"]').fill("unsaved-model");
    const savedStatus = connection.locator('[data-task="writing"] [role="status"]');
    let responseEvent = page.waitForResponse(response => response.url().endsWith("/api/providers/test"));
    await writeTest.click();
    const rejectFixtureKey = await Promise.race([firstReceived, responseEvent.then(() => {
      throw new Error("The test finished before reaching the fixture endpoint");
    })]);
    try {
      await savedStatus.getByText("Test połączenia w toku").waitFor();
      assert.equal(await writeTest.getAttribute("aria-busy"), "true");
      assert.equal(await writeTest.textContent(), "Testuję…");
    } finally {
      rejectFixtureKey();
    }
    let response = await responseEvent;
    assert.equal((await response.json()).test.state, "error");
    assert.match((await response.json()).test.code, /auth|credential|http/);
    await savedStatus.getByText(/Sprawdź poświadczenia|Dostawca odrzucił/).waitFor();
    assert.equal(await writing.locator('[name="route-provider"]').inputValue(), id);
    assert.equal(await writing.locator('[name="route-model"]').inputValue(), "unsaved-model");
    await page.setViewportSize({width: 390, height: 844});
    assert(await writeTest.evaluate(button => getComputedStyle(button).whiteSpace === "nowrap" &&
      button.getBoundingClientRect().right <= innerWidth));
    await page.setViewportSize({width: 1440, height: 900});
    slow = true;
    responseEvent = page.waitForResponse(response => response.url().endsWith("/api/providers/test"));
    await writeTest.click();
    response = await responseEvent;
    assert.equal((await response.json()).test.code, "timeout");
    await savedStatus.getByText(/przekroczył limit czasu/).waitFor();
    await page.locator(`[data-action="edit-provider"][data-id="${id}"]`).click();
    await click(page, "remove-provider");
    await page.locator(`[data-action="edit-provider"][data-id="${id}"]`).waitFor({state: "detached"});
    console.log("PASS provider UI: pending and inline results, unsaved routing, narrow layout, authentication, timeout and removal");
  } finally {
    fixture.closeAllConnections();
    await new Promise(resolve => fixture.close(resolve));
  }
}

async function testAgySignInMessage(page) {
  const endpoint = `${base}/api/providers/test`;
  const settings = await (await page.request.get(`${base}/api/providers`)).json();
  const provider = settings.providers.find(entry => entry.id === "agy");
  const test = {state: "error", code: "auth_required", model: provider.default_models.writing,
    message: "Fixture sign-in required"};
  provider.status.writing = test;
  await page.route(endpoint, async route => {
    const request = route.request().postDataJSON();
    assert.equal(request.id, "agy");
    assert.equal(request.task, "writing");
    await route.fulfill({json: {test, settings}});
  });
  try {
    const pages = page.context().pages().length;
    const row = page.locator('[data-provider-check="agy"][data-task="writing"]');
    await click(page, "test-provider", row);
    await row.getByRole("status").getByText("Wymagane logowanie").waitFor();
    const guidance = await row.locator(".provider-test-message").textContent();
    assert.match(guidance, /agy acp --login/);
    assert.match(guidance, /Edge/);
    assert.equal(page.context().pages().length, pages);
    console.log("PASS AGY sign-in result: manual login command, Edge fallback and no new window");
  } finally {
    await page.unroute(endpoint);
  }
}

async function testEmpikEditions(page) {
  for (const [profile, format, language, pages, spine] of [
    ["mystery", "A5", "pl", 144, 10.5616], ["coding", "B5", "en", 96, 7.3744],
  ]) {
    await page.goto(base);
    await click(page, "demo", page.locator(`.profile:has(.art.${profile})`));
    await page.locator('#create-project button[type="submit"]').click();
    await page.waitForURL(/project\/[a-f0-9]+\/interior$/);
    const sourcePath = `${base}/api/projects/${new URL(page.url()).hash.split("/")[2]}`;
    const source = await (await page.request.get(sourcePath)).json();
    await tab(page, "publication");
    await click(page, "create-empik-edition");
    const create = page.locator("#create-empik-edition");
    assert.equal(await create.locator('[name="format"]').inputValue(), format);
    await create.locator('[name="language"]').selectOption(language);
    await create.locator('button[type="submit"]').click();
    await page.waitForFunction(source => /^#\/project\/[a-f0-9]+\/publication$/.test(location.hash) &&
      !location.hash.includes(source), source.id);
    await page.locator('[data-patch="empik-metadata"]').waitFor();
    const editionPath = `${base}/api/projects/${new URL(page.url()).hash.split("/")[2]}`;
    const edition = await (await page.request.get(editionPath)).json();
    assert.equal(edition.source_id, source.id);
    assert.equal(edition.channel, "empik");
    assert.equal(edition.language, language);
    assert.equal(edition.empik.format, format);

    const metadata = page.locator('[data-patch="empik-metadata"]');
    await metadata.locator('[name="isbn"]').fill("9780000000001");
    const isbnIssue = page.locator("#empik-check-results li").filter({hasText: "ISBN musi mieć 13 cyfr"});
    await isbnIssue.waitFor();
    await click(page, "open-empik-finding", isbnIssue);
    assert(await metadata.locator('[name="isbn"]').evaluate(input => input === document.activeElement));
    await metadata.locator('[name="isbn"]').fill("9780000000002");
    await metadata.locator('[name="category"]').fill("Próby druku");
    await metadata.locator('[name="description"]').fill("Przykładowy opis wydania z polskimi znakami.");
    await metadata.locator('[name="price_net_pln"]').fill("29.99");
    await metadata.locator('[name="release_date"]').fill("2027-01-15");
    await metadata.locator('[name="rights_text"]').check();
    await metadata.locator('[name="rights_assets"]').check();
    if (format === "A5") {
      await metadata.locator('[name="ai_text"]').check();
      await metadata.locator('[name="ai_disclosure"]').fill("W redakcji szkicu zastosowano narzędzie AI.");
      await metadata.locator('[name="ai_disclosure_approved"]').check();
    }

    await tab(page, "interior");
    const proof = page.locator("#preview");
    await proof.locator('[name="preview-spread"]').selectOption("1");
    await waitForProofImage(page, "#preview img", {spread: 1, guides: 1, page: 1});
    await click(page, "next-page", proof);
    await waitForProofImage(page, "#preview img", {spread: 1, guides: 1, page: 2});
    assert.match(await proof.locator("[data-preview-page]").textContent(), /^2–3\s*\//);
    await click(page, "open-preview", proof);
    const dialog = page.locator("#large-preview");
    await waitForProofImage(page, "#large-preview img", {spread: 1, guides: 1, page: 2, quality: "large"});
    assert(await dialog.locator(".large-preview-display").evaluate(surface => surface.scrollHeight <= surface.clientHeight + 1));
    if (format === "A5") await page.screenshot({path: path.join(output, "empik-facing.png")});
    await dialog.locator('[name="preview-guides"]').selectOption("0");
    await waitForProofImage(page, "#large-preview img", {spread: 1, guides: 0, page: 2, quality: "large"});
    await click(page, "close-preview", dialog);
    await dialog.waitFor({state: "hidden"});
    assert.equal(await proof.locator('[name="preview-guides"]').inputValue(), "0");

    await tab(page, "publication");
    await click(page, "build-empik-package");
    await waitText(page, "#empik-package", "Aktualny pakiet");
    const report = await (await page.request.get(`${editionPath}/empik-report`)).json();
    assert.equal(report.pages, pages);
    assert.equal(report.spine_mm, spine);
    if (format === "A5") {
      assert.match(report.metadata_text, /W redakcji szkicu zastosowano narzędzie AI/);
      await page.screenshot({path: path.join(output, "empik-publication.png"), fullPage: true});
      await page.setViewportSize({width: 390, height: 844});
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.screenshot({path: path.join(output, "empik-publication-mobile.png"), fullPage: true});
      await page.setViewportSize({width: 1440, height: 900});
    }
    for (const name of ["empik.zip", "srodek.pdf", "okladka.pdf", "okladka.jpg", "dane-publikacji.txt"]) {
      const downloaded = page.waitForEvent("download");
      await page.locator(`[data-action="download-empik-file"][data-file="${name}"]`).click();
      const file = await downloaded;
      assert.equal(file.suggestedFilename(), name);
      await file.saveAs(path.join(output, `empik-${format}-${name}`));
    }

    await page.evaluate(() => Object.defineProperty(navigator, "clipboard", {value: {
      writeText: async text => { window.copiedEmpikMetadata = text; },
    }}));
    await click(page, "copy-empik-metadata");
    await page.waitForFunction(() => window.copiedEmpikMetadata?.includes("9780000000002"));
    const panel = page.getByRole("link", {name: "Otwórz Panel Autora Empik"});
    assert.equal(await panel.getAttribute("href"), "https://selfpublishing.empik.com/login");
    assert.equal(await panel.getAttribute("target"), "_blank");
    await page.locator('[name="submission_status"]').selectOption("submitted");
    await tab(page, "brief");
    await page.locator('[name="blank_pages"]').fill("1");
    await tab(page, "publication");
    await waitText(page, "#empik-package", "Pakiet nieaktualny");
    assert.equal(await page.locator('[name="submission_status"]').inputValue(), "submitted");
    assert.equal(await page.locator('[data-action="download-empik-file"]').count(), 0);
    const savedSource = await (await page.request.get(sourcePath)).json();
    assert.equal(savedSource.language, source.language);
    assert.deepEqual(savedSource.settings, source.settings);
    console.log(`PASS Empik ${format}: independent edition, ISBN finding, spread, package files, clipboard, and stale package`);
  }
}

async function testBooks(page, bootstrap) {
  for (const [profile, language] of [["mystery", "pl"], ["coding", "en"], ["adhd", "pl"]]) {
    const metadata = bootstrap.profiles[profile];
    await page.goto(base);
    await click(page, "demo", page.locator(`.profile:has(.art.${profile})`));
    await page.locator('#create-project [name="language"]').selectOption(language);
    await page.locator('#create-project button[type="submit"]').click();
    await page.waitForURL(/project\/[a-f0-9]+\/interior$/);
    await page.locator("#preview img").waitFor();
    const projectPath = "/api/projects/" + new URL(page.url()).hash.split("/")[2];
    await click(page, "delete-item");
    const project = await (await page.request.get(base + projectPath)).json();
    const chapter = project.plan[0].id;
    await page.locator("#generation-chapter").selectOption(chapter);
    await click(page, "generate-one");
    await waitText(page, "#job-panel", "Generowanie zakończone");
    const generated = await (await page.request.get(base + projectPath)).json();
    assert.equal(generated.items.length, project.items.length + 1);
    const entry = generated.items.at(-1);
    await page.locator(`[data-action="pick-item"][data-id="${entry.id}"]`).click();
    await page.locator("#preview img").waitFor();
    const before = await page.locator("#preview img").getAttribute("src");
    const suffix = language === "pl" ? " · Żółć" : " · Proof";
    await page.locator('[name="item-title"]').fill(entry.title + suffix);
    await waitText(page, "#save-state", "Zapisano lokalnie");
    await waitText(page, "#item-report", "Nieaktualny");
    await page.waitForFunction(before => document.querySelector("#preview img")?.getAttribute("src") !== before, before);
    await click(page, "audit-item");
    await waitText(page, "#item-report", "Aktualny");
    await page.locator('[name="preview-section"]').selectOption("answer");
    await page.waitForFunction(() => document.querySelector("#open-proof")?.href.includes("section=answer"));
    await page.locator('[name="preview-section"]').selectOption("reader");
    await page.waitForFunction(() => document.querySelector("#open-proof")?.href.includes("section=reader"));
    await click(page, "regenerate");
    await page.locator(".compare").waitFor();
    assert.notEqual(await page.locator(".compare pre").nth(0).textContent(), await page.locator(".compare pre").nth(1).textContent());
    await click(page, "reject-proposal");
    await tab(page, "audit");
    await click(page, "audit-volume");
    await page.waitForFunction(() => document.querySelector(".columns .block")?.textContent.includes("Aktualny"));
    await click(page, "approve-all");
    await page.waitForFunction(async path => {
      const p = await (await fetch(path)).json();
      return Object.values(p.item_states).every(item => item.approved);
    }, projectPath);
    await tab(page, "cover");
    await page.locator("#preview img").waitFor();
    await page.locator('[name="preview-guides"]').selectOption("reference");
    await page.waitForFunction(() => document.querySelector("#preview img")?.src.includes("guides=reference"));
    await page.locator('[name="preview-guides"]').selectOption("0");
    await page.waitForFunction(() => document.querySelector("#preview img")?.src.includes("guides=0"));
    if (profile === "mystery") await page.screenshot({path: path.join(output, "cover.png"), fullPage: true});
    await tab(page, "export");
    await page.locator('[data-action="approve-publication"]:enabled').waitFor();
    await click(page, "approve-publication");
    await waitText(page, "#preflight", "Zatwierdzone do publikacji");
    await download(page, "interior", profile);
    await download(page, "cover", profile);
    await tab(page, "brief");
    await page.locator('[name="pages"]').fill(String(metadata.pages + 2));
    await waitText(page, "#template-match", "Szablon nie pasuje");
    await tab(page, "export");
    await page.waitForFunction(() => document.querySelector('[data-action="export-cover"]')?.disabled);
    const blocked = await page.request.post(base + projectPath + "/export/cover", {
      headers: {"X-Studio-Token": bootstrap.token}, data: {},
    });
    assert.equal(blocked.status(), 422);
    await tab(page, "history");
    await click(page, "restore-version");
    await tab(page, "brief");
    await page.waitForFunction(pages => document.querySelector('[name="pages"]')?.value === String(pages), metadata.pages);
    console.log(`PASS ${profile} ${language}: generation, change, audits, previews, proposal, approval, exports and mismatch`);
  }
}

async function testMysteryWorkflow(page) {
  const {token} = await (await page.request.get(base + "/api/bootstrap")).json();
  const headers = {"X-Studio-Token": token};
  const post = (url, data) => page.request.post(base + url, {headers, data});
  const get = async url => (await page.request.get(base + url)).json();
  const phases = [];
  const fake = http.createServer((request, response) => {
    let text = "";
    request.on("data", chunk => { text += chunk; });
    request.on("end", () => {
      try {
        const {prompt} = JSON.parse(text);
        let value;
        if (prompt.includes("Reader file:")) {
          assert(!prompt.includes('"answer_candidate"') && !prompt.includes('"fits"') && !prompt.includes('"truth"'));
          assert(prompt.includes("Rejestr odcisków"));
          phases.push("blind");
          value = {verdict: "Mira", certainty: "unique", citations: ["A", "B"],
            reasoning: "Zgodność obu śladów wskazuje Mirę.", alternative: "Lena odpada po porównaniu odcisków."};
        } else {
          assert.equal(phases.at(-1), "blind");
          assert(prompt.includes('"truth"') && prompt.includes('"printed_locations"'));
          phases.push("comparison");
          value = {issues: [{severity: "warning", document: "B", detail: "Objaśnij symbole tłoczników.", suggestion: "Dopisz rozwinięcie P-7 i P-3."}]};
        }
        response.writeHead(200, {"Content-Type": "application/json"}).end(JSON.stringify({text: JSON.stringify(value)}));
      } catch (error) {
        response.writeHead(500).end(String(error));
      }
    });
  });
  await new Promise(resolve => fake.listen(0, "127.0.0.1", resolve));
  const oldSettings = await get("/api/providers");
  let mockId;
  try {
    const config = {kind: "custom", name: "Test redakcji M", endpoint: `http://127.0.0.1:${fake.address().port}/case`,
      timeout: 10, capabilities: ["audit"], default_models: {audit: "test-model"}};
    const saved = await post("/api/providers/save", {config});
    assert(saved.ok(), await saved.text());
    mockId = (await get("/api/providers")).providers.find(provider => provider.name === config.name).id;
    assert((await post("/api/providers/route", {task: "audit", provider_id: mockId})).ok());

    await click(page, "demo", page.locator(".profile:has(.art.mystery)"));
    await page.locator('#create-project [name="language"]').selectOption("pl");
    await page.locator('#create-project button[type="submit"]').click();
    await page.waitForURL(/project\/[a-f0-9]+\/interior$/);
    const legacy = new URL(page.url()).hash.split("/")[2];
    await tab(page, "brief");
    await click(page, "derive-investigation");
    await click(page, "confirm-derive");
    await page.waitForURL(url => /\/interior$/.test(url.hash) && !url.hash.includes(legacy));
    const id = new URL(page.url()).hash.split("/")[2];
    const projectPath = "/api/projects/" + id;
    const initial = await get(projectPath);
    assert.equal(initial.investigation.stage, "sample");
    assert.deepEqual(initial.items.map(item => item.slot), [0, 1, 2]);
    await waitForProofImage(page, "#preview img", {part: "interior", spread: "1", page: 4});
    await click(page, "audit-item");
    await waitText(page, "#item-report", "Niezależna próba rozwiązania");
    await click(page, "open-case-finding");
    const proof = page.locator('#casefile-form [data-document="B"]');
    assert.equal(await proof.getAttribute("open"), "");
    const document = proof.locator('[name="doc-text"]');
    await document.fill((await document.inputValue()) + "\nP-7 i P-3 to dwa różne tłoczniki.");
    await page.locator('#casefile-form button[type="submit"]').click();
    await waitText(page, "#item-report", "Nieaktualny");
    await click(page, "audit-item");
    await waitText(page, "#item-report", "Aktualny");
    assert.deepEqual(phases, ["blind", "comparison", "blind", "comparison"]);
    assert.deepEqual((await get(projectPath)).items.map(item => item.mechanic), ["provenance", "witness", "document"]);
    await page.screenshot({path: path.join(output, "mystery-evidence.png"), fullPage: true});

    await tab(page, "cover");
    await page.waitForFunction(() => {
      const thumbs = [...document.querySelectorAll(".case-cover-thumb")];
      return thumbs.length === 2 && thumbs.every(image => image.complete && image.naturalWidth === 155);
    });
    const widths = await page.locator(".case-cover-thumb").evaluateAll(images => images.map(image => image.clientWidth));
    assert.deepEqual(widths, [155, 155]);
    await page.screenshot({path: path.join(output, "mystery-covers.png"), fullPage: true});
    const coverBefore = await get(projectPath);
    await page.locator('[name="cover-image-b"]').setInputFiles(path.join(process.cwd(), "kdp_studio", "artwork", "casefile-b.jpg"));
    await page.waitForFunction(async ([url, original]) => {
      const current = await (await fetch(url)).json();
      return current.cover_alternate.image !== original && current.cover_alternate.image_source === "upload";
    }, [projectPath, coverBefore.cover_alternate.image]);
    assert.equal((await get(projectPath)).cover.image, coverBefore.cover.image);
    await tab(page, "publication");
    await waitText(page, "#case-offer-copy", "3 sprawy");
    await page.waitForFunction(() => document.querySelector(".case-offer-grid img")?.naturalWidth > 1000);
    const sample = await get(projectPath + "/case-layout");
    assert.deepEqual([sample.dimensions.trim_width_mm, sample.dimensions.trim_height_mm], [145, 205]);
    assert.deepEqual(sample.issues, []);
    const download = page.waitForEvent("download");
    await page.getByRole("link", {name: "Pobierz pakiet oferty"}).click();
    const bundle = await download;
    assert.equal(bundle.suggestedFilename(), "materialy-oferty.zip");
    await bundle.saveAs(path.join(output, "mystery-offer.zip"));
    for (const width of [1440, 1024, 768, 390]) {
      await page.setViewportSize({width, height: 900});
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.screenshot({path: path.join(output, `mystery-offer-${width}.png`), fullPage: true});
    }

    const kdp = await post(`/api/projects/${legacy}/export/interior`, {});
    assert(kdp.ok() && (await kdp.body()).subarray(0, 5).toString() === "%PDF-");
    await page.goto(base);
    await click(page, "new", page.locator(".profile:has(.art.mystery)"));
    const setup = page.locator("#create-project");
    assert.equal(await setup.locator('[name="title"]').inputValue(), "Wersja się sypie");
    await setup.locator('[name="language"]').selectOption("en");
    assert.equal(await setup.locator('[name="title"]').inputValue(), "The Story Falls Apart");
    await setup.locator('button[type="submit"]').click();
    await page.waitForURL(/project\/[a-f0-9]+\/interior$/);
    const created = await get("/api/projects/" + new URL(page.url()).hash.split("/")[2]);
    assert.equal(created.language, "en");
    assert.equal(created.items[0].title, "The swapped card");
    console.log("PASS Murder Mystery: legacy derivation, editable evidence, stale audit and two-pass re-audit, 155 px A/B, A5, KDP and offer downloads");
  } finally {
    if (mockId) await post("/api/providers/remove", {id: mockId});
    await post("/api/providers/route", {task: "audit", ...oldSettings.routes.audit});
    await new Promise(resolve => fake.close(resolve));
  }
}

async function main() {
  const browser = await chromium.launch({executablePath: chrome, headless: true, args: ["--disable-gpu"]});
  const page = await browser.newPage({viewport: {width: 1440, height: 900}, acceptDownloads: true});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  try {
    await page.goto(base);
    await page.locator(".profile").first().waitFor();
    if (process.argv.includes("--mystery")) {
      await testMysteryWorkflow(page);
      assert.deepEqual(errors, []);
      return;
    }
    if (process.argv.includes("--empik")) {
      await testEmpikEditions(page);
      assert.deepEqual(errors, []);
      return;
    }
    if (process.argv.includes("--preview")) {
      await click(page, "demo", page.locator(".profile:has(.art.mystery)"));
      await page.locator('#create-project button[type="submit"]').click();
      await page.waitForURL(/project\/[a-f0-9]+\/interior$/);
      await page.locator("#preview img").waitFor();
      await testLargePreview(page);
      assert.deepEqual(errors, []);
      return;
    }
    await page.screenshot({path: path.join(output, "library.png")});
    await page.locator("#ui-language").selectOption("en");
    await page.getByRole("heading", {name: "Project library"}).waitFor();
    await page.locator("#ui-language").selectOption("pl");
    await page.locator('a[href="#/providers"]').first().click();
    await page.getByRole("heading", {name: "Dostawcy AI", exact: true}).waitFor();
    assert.equal(await page.locator('[name="route-provider"]').first().inputValue(), "");
    await click(page, "add-provider");
    await page.locator("#provider-kind").selectOption("custom");
    await page.locator('#provider-form [name="endpoint"]').waitFor();
    await page.keyboard.press("Escape");
    if (!process.argv.includes("--smoke")) {
      await testProviderFailures(page);
      await testAgySignInMessage(page);
    }
    if (process.argv.includes("--providers")) {
      assert.deepEqual(errors, []);
      return;
    }
    await page.setViewportSize({width: 390, height: 844});
    await page.goto(base);
    await page.locator(".profile").first().waitFor();
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({path: path.join(output, "mobile.png"), fullPage: true});
    await page.setViewportSize({width: 1440, height: 900});
    if (!process.argv.includes("--smoke")) {
      const bootstrap = await (await page.request.get(base + "/api/bootstrap")).json();
      await testBooks(page, bootstrap);
    }
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
