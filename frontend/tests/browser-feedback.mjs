import assert from "node:assert/strict";
import { randomInt, randomUUID } from "node:crypto";

// Unique fixtures make local reruns against the same disposable database safe.
const runId = randomUUID().slice(0, 12);
function fixtureOrcid() {
  const digits = "00000002" + String(randomInt(0, 10_000_000)).padStart(7, "0");
  let total = 0;
  for (const digit of digits) total = (total + Number(digit)) * 2;
  const check = (12 - total % 11) % 11;
  return (digits + (check === 10 ? "X" : String(check))).match(/.{4}/g).join("-");
}
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ?? "playwright");

const base = "http://127.0.0.1:8000/api/v1";
const token = process.env.APP_ADMIN_TOKEN;
const browser = await chromium.launch({ headless: true });
async function api(path, method = "GET", payload) {
  const response = await fetch(base + path, {
    method,
    headers: { "Content-Type": "application/json", "X-Admin-Token": token },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
  assert.ok(response.ok, method + " " + path + ": " + response.status + " " + (response.ok ? "" : await response.text()));
  return response.json();
}
const labels = {
  sr: {
    contribute: "Dodaj i poveži", createInstitution: "Kreiraj ustanovu",
    name: "Naziv", city: "Grad", country: "Država",
    addInstrument: "Dodaj instrument", instrumentType: "Tip instrumenta",
    displayName: "Prikazni naziv", manufacturer: "Proizvođač", model: "Model",
    createInstrument: "Kreiraj instrument", addAnalysis: "Dodaj analizu",
    analysisType: "Tip analize", publicName: "Javni naziv",
    createAnalysis: "Kreiraj ponuđenu analizu", linkInstrument: "Poveži instrument",
    instrument: "Instrument", createMicro: "Kreiraj mikroorganizam",
    scientificName: "Naziv mikroorganizma (eng., lat.)", createOrganism: "Kreiraj organizam",
    connectAnalysis: "Poveži analizu", analysis: "Analiza", target: "Ciljni organizam",
    openExisting: "Otvori postojeći mikroorganizam", addResearcher: "Dodaj istraživača",
    fullName: "Ime i prezime", keywords: "Ključne reči", addKeyword: "Dodaj ključnu reč",
    removeKeyword: "Ukloni PCR", createResearcher: "Kreiraj istraživača",
    save: "Sačuvaj izmene", availability: "Dostupnost",
    required: "Obavezno polje", undo: "Poništi povezivanje",
    instrumentLinked: "Uspešno ste povezali instrument",
    organismLinked: "Uspešno ste povezali mikroorganizam", researcherLinked: "Uspešno ste povezali istraživača",
    compactType: "Aparat za PCR u realnom vremenu (real-time PCR)",
    newType: "+ Dodajte tip", newTypeName: "Naziv novog tipa", saveType: "Dodaj tip",
    duplicateType: "Ovaj tip već postoji kao Real-Time PCR System. Izaberite postojeći tip.", cancel: "Otkaži",
    undone: "Uspešno ste poništili povezivanje",
    remove: "Ukloni", yesRemove: "Da, ukloni", analysisLinked: "Uspešno ste povezali analizu",
    linkOrganism: "Poveži organizam", linkResearcher: "Poveži istraživača", researcher: "Istraživač",
  },
  en: {
    contribute: "Add & connect", createInstitution: "Create institution",
    name: "Name", city: "City", country: "Country",
    addInstrument: "Add instrument", instrumentType: "Instrument type",
    displayName: "Display name", manufacturer: "Manufacturer", model: "Model",
    createInstrument: "Create instrument", addAnalysis: "Add analysis",
    analysisType: "Analysis type", publicName: "Public name",
    createAnalysis: "Create analysis offering", linkInstrument: "Link instrument",
    instrument: "Instrument", createMicro: "Create microorganism",
    scientificName: "Scientific name", createOrganism: "Create organism",
    connectAnalysis: "Connect analysis", analysis: "Analysis", target: "Target organism",
    openExisting: "Open existing microorganism", addResearcher: "Add researcher",
    fullName: "Full name", keywords: "Keywords", addKeyword: "Add keyword",
    removeKeyword: "Remove PCR", createResearcher: "Create researcher",
    save: "Save changes", availability: "Availability",
    required: "Required field", undo: "Undo link",
    instrumentLinked: "Instrument linked successfully",
    organismLinked: "Microorganism linked successfully", researcherLinked: "Researcher linked successfully",
    compactType: "Real-time PCR instrument",
    newType: "+ Add type", newTypeName: "New type name", saveType: "Add type",
    duplicateType: "This type already exists as Real-Time PCR System. Select the existing type.", cancel: "Cancel",
    undone: "Link removed successfully",
    remove: "Remove", yesRemove: "Yes, remove", analysisLinked: "Analysis linked successfully",
    linkOrganism: "Link organism", linkResearcher: "Link researcher", researcher: "Researcher",
  },
};

try {
  const type = await api("/catalog/instrument-types", "POST", { name: "Browser PCR system " + runId });
  const analysisType = await api("/catalog/analysis-types", "POST", { name: "Browser PCR analysis " + runId });
  const referenceType = (await api("/catalog/instrument-types")).find(row => row.name === "Real-Time PCR System")
    ?? await api("/catalog/instrument-types", "POST", { name: "Real-Time PCR System" });
  for (const [lang, t] of Object.entries(labels)) {
    const context = await browser.newContext();
    const page = await context.newPage();
    page.setDefaultTimeout(15000);
    page.on("pageerror", error => console.error("Page error:", error));
    await page.addInitScript(({ lang, token }) => {
      sessionStorage.setItem("sciconnect.adminKey", token);
      localStorage.setItem("sciconnect.lang", lang);
      localStorage.setItem("sciconnect.location-asked", "yes");
    }, { lang, token });
    await page.goto("http://localhost:5173");
    const dialog = page.locator(".detail-panel");
    const close = async () => {
      await dialog.locator(".detail-bar button").last().click();
      await dialog.waitFor({ state: "hidden" });
    };
    const heading = name => dialog.getByRole("heading", { name, exact: true, level: 2 }).waitFor();
    const choose = async (scope, label, value) => {
      const input = scope.getByRole("combobox", { name: label, exact: true });
      await input.fill(value);
      await scope.getByRole("option").filter({ hasText: value }).first().click();
    };
    const openRecord = async name => {
      await page.locator(".entity-search input").fill(name);
      await page.locator(".entity-results [role=option]").filter({ hasText: name }).first().click();
      await heading(name);
    };
    const inst = "Browser laboratory " + lang + " " + runId;
    const instrumentName = "Browser device " + lang + " " + runId;
    const analysisName = "Browser offering " + lang + " " + runId;
    const organismName = "Browser organism " + lang + " " + runId;
    const researcherName = "Browser researcher " + lang + " " + runId;
    const usedOrcids = new Set((await api("/catalog/researchers")).map(row => row.orcid));
    let orcid;
    do { orcid = fixtureOrcid(); } while (usedOrcids.has(orcid));
    const button = (scope, name) => scope.getByRole("button", { name, exact: true });
    const undoFor = name => dialog.getByRole("button", { name: t.undo + ": " + name, exact: true });
    const anyUndo = () => dialog.getByRole("button", { name: new RegExp("^" + t.undo + ": ") });

    await button(page, t.contribute).click();
    await page.locator(".create-card").filter({ hasText: t.createInstitution }).click();
    const nameInput = dialog.getByLabel(t.name, { exact: true });
    assert.equal(await nameInput.getAttribute("required"), "");
    assert.equal(await nameInput.locator("..").locator('[aria-hidden="true"]').textContent(), " *");
    await button(dialog, t.createInstitution).click();
    assert.equal(await nameInput.evaluate(el => el.validationMessage), t.required);
    await nameInput.fill("   ");
    await button(dialog, t.createInstitution).click();
    assert.equal(await nameInput.evaluate(el => el.validationMessage), t.required);
    await nameInput.fill(inst);
    await dialog.getByLabel(t.city, { exact: true }).fill("Belgrade");
    await dialog.getByLabel(t.country, { exact: true }).fill("Serbia");
    await button(dialog, t.createInstitution).click();
    await heading(inst);
    const institution = (await api("/catalog/institutions")).find(row => row.name === inst);
    assert.ok(institution);

    await dialog.getByRole("button", { name: new RegExp(t.addInstrument) }).click();
    const typeInput = dialog.getByRole("combobox", { name: t.instrumentType, exact: true });
    await button(dialog, t.createInstrument).click();
    assert.equal(await typeInput.evaluate(el => el.validationMessage), t.required);
    await typeInput.fill("realnom vremenu");
    await dialog.getByRole("option").filter({ hasText: "Real-Time PCR System" }).waitFor();
    await typeInput.fill("Digital PCR instrument");
    await dialog.getByRole("option").filter({ hasText: "Digital PCR instrument" }).waitFor();
    await typeInput.press("Escape");
    const typeCount = (await api("/catalog/instrument-types")).length;
    await button(dialog, t.newType).click();
    const newTypeName = dialog.getByLabel(t.newTypeName, { exact: true });
    await newTypeName.fill("Aparat za PCR u realnom vremenu (real-time PCR)");
    await dialog.getByText(t.duplicateType, { exact: true }).waitFor();
    assert.ok(await button(dialog, t.saveType).isDisabled());
    await newTypeName.press("Enter");
    assert.equal((await api("/catalog/instrument-types")).length, typeCount);
    await button(dialog.locator(".type-select-new"), t.cancel).click();
    await choose(dialog, t.instrumentType, type.name);
    const manufacturerOptions = await dialog.getByLabel(t.manufacturer, { exact: true }).evaluate(el =>
      Array.from(el.list.options, item => item.value));
    assert.ok(manufacturerOptions.includes("IMMY"));
    assert.ok(manufacturerOptions.length >= 50);
    const modelOptions = await dialog.getByLabel(t.model, { exact: true }).evaluate(el =>
      Array.from(el.list.options, item => item.value));
    assert.ok(modelOptions.includes("Haier Biomedical DW-86L728J"));
    assert.ok(modelOptions.length >= 90);
    await dialog.getByLabel(t.displayName, { exact: true }).fill(instrumentName);
    await dialog.getByLabel(t.manufacturer, { exact: true }).fill("Browser-Maker");
    assert.ok((await dialog.getByLabel(t.model, { exact: true }).evaluate(el =>
      Array.from(el.list.options, item => item.value))).includes("Haier Biomedical DW-86L728J"));
    await dialog.getByLabel(t.model, { exact: true }).fill("Browser-Model");
    await button(dialog, t.createInstrument).click();
    await heading(instrumentName);
    await dialog.locator(".detail-edit").click();
    await dialog.getByLabel(t.manufacturer, { exact: true }).fill("Browser-Maker corrected");
    assert.equal(await dialog.getByLabel(t.model, { exact: true }).inputValue(), "Browser-Model");
    await button(dialog, t.save).click();
    await heading(instrumentName);
    await dialog.locator(".detail-edit").waitFor();
    const unit = (await api("/catalog/institution-instruments")).find(row => row.display_name === instrumentName);
    assert.equal(unit.model, "Browser-Model");
    assert.equal(unit.manufacturer, "Browser-Maker corrected");
    await close();

    await openRecord(inst);
    await dialog.getByRole("button", { name: new RegExp(t.addAnalysis) }).click();
    await choose(dialog, t.analysisType, analysisType.name);
    await dialog.getByLabel(t.publicName, { exact: true }).fill(analysisName);
    await button(dialog, t.createAnalysis).click();
    await heading(analysisName);
    const linkForm = dialog.locator("form.card-form").filter({ has: page.getByRole("button", { name: t.linkInstrument, exact: true }) });
    await choose(linkForm, t.instrument, instrumentName);
    await button(linkForm, t.linkInstrument).click();
    await dialog.locator(".link-row").filter({ hasText: instrumentName }).waitFor();
    const offering = (await api("/catalog/institution-analyses")).find(row => row.public_name === analysisName);
    await dialog.getByText(t.instrumentLinked, { exact: true }).waitFor();
    await undoFor(instrumentName).click();
    await dialog.getByText(t.undone, { exact: true }).waitFor();
    await dialog.locator(".link-row").filter({ hasText: instrumentName }).waitFor({ state: "hidden" });
    await choose(linkForm, t.instrument, instrumentName);
    await button(linkForm, t.linkInstrument).click();
    await dialog.locator(".link-row").filter({ hasText: instrumentName }).waitFor();
    const linkedRow = dialog.locator(".link-entry").filter({ hasText: instrumentName });
    await button(linkedRow, t.remove).click();
    await button(linkedRow, t.yesRemove).click();
    await linkedRow.waitFor({ state: "hidden" });
    await anyUndo().waitFor({ state: "hidden" });
    await choose(linkForm, t.instrument, instrumentName);
    await button(linkForm, t.linkInstrument).click();
    await linkedRow.waitFor();
    await api("/catalog/institution-analyses/" + offering.id, "PATCH", { availability: "limited" });
    await close();
    await openRecord(analysisName);
    await dialog.locator(".detail-edit").click();
    await dialog.locator("select").filter({ has: page.locator('option[value="available"]') }).selectOption("available");
    await button(dialog, t.save).click();
    await dialog.locator(".detail-edit").waitFor();
    assert.equal((await api("/catalog/institution-analyses/" + offering.id)).availability, "available");
    await close();

    await page.locator(".create-card").filter({ hasText: t.createMicro }).click();
    await dialog.getByLabel(t.scientificName, { exact: true }).fill(organismName);
    await button(dialog, t.createOrganism).click();
    await heading(organismName);
    const organism = (await api("/catalog/microorganisms")).find(row => row.scientific_name === organismName);
    assert.ok((await api("/capabilities/filter-options")).microorganisms.some(row => row.id === organism.id));
    await choose(dialog, t.analysis, analysisName);
    await button(dialog, t.connectAnalysis).click();
    await dialog.locator(".link-row").filter({ hasText: analysisName }).waitFor();
    await dialog.getByText(t.analysisLinked, { exact: true }).waitFor();
    await undoFor(analysisName + " — " + inst).click();
    await dialog.getByText(t.undone, { exact: true }).waitFor();
    await dialog.locator(".link-row").filter({ hasText: analysisName }).waitFor({ state: "hidden" });
    await choose(dialog, t.analysis, analysisName);
    await button(dialog, t.connectAnalysis).click();
    await dialog.locator(".link-row").filter({ hasText: analysisName }).waitFor();
    const search = await api("/capabilities/search?microorganism_ids=" + organism.id + "&instrument_type_ids=" + type.id);
    assert.equal(search.total, 1);
    await close();
    await page.locator(".create-card").filter({ hasText: t.createMicro }).click();
    await choose(dialog, t.target, organismName);
    await button(dialog, t.openExisting).click();
    await heading(organismName);
    assert.equal(await dialog.locator(".detail-notice").count(), 0);
    await close();

    await openRecord(inst);
    await dialog.getByRole("button", { name: new RegExp(t.addResearcher) }).click();
    await dialog.getByLabel(t.fullName, { exact: true }).fill(researcherName);
    await dialog.getByLabel("ORCID", { exact: true }).fill("https://orcid.org/" + orcid);
    await dialog.getByLabel(new RegExp(t.keywords)).fill("PCR");
    await button(dialog, t.addKeyword).click();
    await dialog.getByLabel(new RegExp(t.keywords)).fill("Microbiology");
    await button(dialog, t.createResearcher).click();
    await heading(researcherName);
    assert.equal(await dialog.getByRole("link", { name: orcid }).getAttribute("href"), "https://orcid.org/" + orcid);
    const person = (await api("/catalog/researchers")).find(row => row.full_name === researcherName);
    assert.deepEqual(person.keywords, ["PCR", "Microbiology"]);
    await dialog.locator(".detail-edit").click();
    await button(dialog, t.removeKeyword).click();
    const confirm = page.waitForEvent("dialog");
    const closeClick = dialog.locator(".detail-bar button").last().click();
    const confirmation = await confirm;
    assert.equal(confirmation.type(), "confirm");
    await confirmation.dismiss();
    await closeClick;
    await button(dialog, t.save).click();
    await dialog.locator(".detail-edit").waitFor();
    assert.deepEqual((await api("/catalog/researchers/" + person.id)).keywords, ["Microbiology"]);
    await close();
    await openRecord(analysisName);
    const targetRow = dialog.locator(".link-entry").filter({ hasText: organismName });
    await button(targetRow, t.remove).click();
    await button(targetRow, t.yesRemove).click();
    await targetRow.waitFor({ state: "hidden" });
    const targetForm = dialog.locator("form.card-form").filter({ has: page.getByRole("button", { name: t.linkOrganism, exact: true }) });
    await choose(targetForm, t.target, organismName);
    await button(targetForm, t.linkOrganism).click();
    await targetRow.waitFor();
    await undoFor(organismName).click();
    await targetRow.waitFor({ state: "hidden" });
    const researcherForm = dialog.locator("form.card-form").filter({ has: page.getByRole("button", { name: t.linkResearcher, exact: true }) });
    await choose(researcherForm, t.researcher, researcherName);
    await researcherForm.locator("select").selectOption("contact");
    await button(researcherForm, t.linkResearcher).click();
    await dialog.locator(".link-row").filter({ hasText: researcherName }).waitFor();
    await undoFor(researcherName).click();
    await dialog.locator(".link-row").filter({ hasText: researcherName }).waitFor({ state: "hidden" });
    await close();
    // A real unnamed instrument must remain searchable in both languages.
    await api("/catalog/institution-instruments", "POST", {
      institution_id: institution.id, instrument_type_id: referenceType.id,
    });
    const extraNames = ["Race device A ", "Race device B "].map(name => name + lang + " " + runId);
    const extra = [];
    for (const name of extraNames) extra.push(await api("/catalog/institution-instruments", "POST", {
      institution_id: institution.id, instrument_type_id: type.id, display_name: name,
    }));
    const targetNames = ["Race target A ", "Race target B "].map(name => name + lang + " " + runId);
    const targets = [];
    for (const name of targetNames) targets.push(await api("/catalog/microorganisms", "POST", {
      scientific_name: name,
    }));
    const personNames = ["Race researcher A ", "Race researcher B "].map(name => name + lang + " " + runId);
    const people = [];
    for (const name of personNames) people.push(await api("/catalog/researchers", "POST", {
      institution_id: institution.id, full_name: name,
    }));
    const reverseNames = ["Race analysis A ", "Race analysis B "].map(name => name + lang + " " + runId);
    const reverse = [];
    for (const name of reverseNames) {
      const kind = await api("/catalog/analysis-types", "POST", { name });
      reverse.push(await api("/catalog/institution-analyses", "POST", {
        institution_id: institution.id, analysis_type_id: kind.id, public_name: name,
      }));
    }
    const reverseOrganismName = "Race reverse organism " + lang + " " + runId;
    const reverseOrganism = await api("/catalog/microorganisms", "POST", {
      scientific_name: reverseOrganismName,
    });

    await page.reload();
    const publicFacet = page.locator(".filters").getByRole("combobox", { name: t.instrument, exact: true });
    await publicFacet.fill("realnom vremenu");
    await page.locator(".filters").getByRole("option").filter({ hasText: "Real-Time PCR System" }).first().click();
    assert.equal(await publicFacet.inputValue(), t.compactType);
    await page.reload();
    await openRecord(analysisName);
    // The admin link picker also shows both names when searching, but only
    // the local-language name after selection. No database IDs are changed.
    const unnamedPicker = linkForm.getByRole("combobox", { name: t.instrument, exact: true });
    await unnamedPicker.fill("realnom vremenu");
    await linkForm.getByRole("option").filter({ hasText: "Real-Time PCR System" }).click();
    assert.equal(await unnamedPicker.inputValue(), t.compactType);
    // Switch locale while the POST is held and again after Undo is visible.
    // The header is behind the modal overlay, so invoke its real language
    // button programmatically without closing the panel and losing its state.
    const otherLang = lang === "sr" ? "en" : "sr";
    const other = labels[otherLang];
    const switchLanguage = code => page.locator('.lang-switch button[lang="' + code + '"]')
      .evaluate(button => button.click());
    const unnamedLinkURL = "**/api/v1/institution-analyses/" + offering.id + "/instruments";
    let releaseUnnamed, capturedUnnamed;
    const unnamedGate = new Promise(resolve => { releaseUnnamed = resolve; });
    const unnamedCaptured = new Promise(resolve => { capturedUnnamed = resolve; });
    await page.route(unnamedLinkURL, async route => {
      if (route.request().method() === "POST") {
        capturedUnnamed();
        await unnamedGate;
      }
      await route.continue();
    });
    try {
      await button(linkForm, t.linkInstrument).click();
      let timer;
      try {
        await Promise.race([unnamedCaptured, new Promise((_, reject) => {
          timer = setTimeout(() => reject(new Error("Unnamed POST not intercepted")), 10000);
        })]);
      } finally {
        clearTimeout(timer);
      }
      await switchLanguage(otherLang);
      // The submit button reads "Saving..." while the POST is pending.
      // Observe the translated field instead of waiting for the idle button.
      // Do not use linkForm here: its original-language idle submit button
      // is absent while saving and after switching the locale.
      await dialog.locator(".panel-links").getByRole("combobox", { name: other.instrument, exact: true }).waitFor();
      releaseUnnamed();
      await dialog.getByText(other.instrumentLinked, { exact: true }).waitFor();
      await button(dialog, other.undo + ": " + other.compactType).waitFor();
      await dialog.locator(".link-row").filter({ hasText: "Real-Time PCR System" }).waitFor();
      await switchLanguage(lang);
      await undoFor(t.compactType).waitFor();
      await button(dialog, other.undo + ": " + other.compactType).waitFor({ state: "hidden" });
      await undoFor(t.compactType).click();
      await dialog.locator(".link-row").filter({ hasText: "Real-Time PCR System" }).waitFor({ state: "hidden" });
    } finally {
      releaseUnnamed();
      await page.unrouteAll({ behavior: "wait" });
    }

    // Hold a GET snapshot taken after A but before B; allow it to finish
    // while B's POST is pending. The old GET must not erase B's undo token.
    // Exercise every direction with the same deterministic race harness.
    const waitForCapture = async (capture, description) => {
      let timer;
      try {
        await Promise.race([capture, new Promise((_, reject) => {
          timer = setTimeout(() => reject(new Error(description + " not intercepted within 10 seconds")), 10000);
        })]);
      } finally {
        clearTimeout(timer);
      }
    };
    const race = async ({ detailURL, linksURL, isSecond, form, picker, submit, names, undoNames = names, success }) => {
      let releaseOld, releasePost, oldReady, postReady;
      const oldGate = new Promise(resolve => { releaseOld = resolve; });
      const postGate = new Promise(resolve => { releasePost = resolve; });
      const oldCaptured = new Promise(resolve => { oldReady = resolve; });
      const postCaptured = new Promise(resolve => { postReady = resolve; });
      let captured = false;
      const row = name => dialog.locator(".link-row").filter({ hasText: name });
      await page.route(detailURL, async route => {
        if (captured || route.request().method() !== "GET") return route.continue();
        captured = true;
        const snapshot = await route.fetch();
        oldReady();
        await oldGate;
        await route.fulfill({ response: snapshot });
      });
      await page.route(linksURL, async route => {
        if (route.request().method() === "POST" && isSecond(route.request())) {
          postReady();
          await postGate;
        }
        await route.continue();
      });
      try {
        await choose(form, picker, names[0]);
        await button(form, submit).click();
        await undoFor(undoNames[0]).waitFor();
        await waitForCapture(oldCaptured, "Detail GET: " + submit);
        await choose(form, picker, names[1]);
        await button(form, submit).click();
        await waitForCapture(postCaptured, "Link POST: " + submit);
        releaseOld();
        await row(names[0]).waitFor();
        releasePost();
        await row(names[1]).waitFor();
        await dialog.getByText(success, { exact: true }).waitFor();
        await undoFor(undoNames[1]).click();
        await row(names[1]).waitFor({ state: "hidden" });
        await row(names[0]).waitFor();
      } finally {
        releaseOld();
        releasePost();
        await page.unroute(detailURL);
        await page.unroute(linksURL);
      }
    };
    const detailURL = "**/api/v1/catalog/institution-analyses/" + offering.id;
    const linksBase = "**/api/v1/institution-analyses/" + offering.id;
    await race({
      detailURL, linksURL: linksBase + "/instruments",
      isSecond: request => request.postDataJSON().institution_instrument_id === extra[1].id,
      form: linkForm, picker: t.instrument, submit: t.linkInstrument,
      names: extraNames, success: t.instrumentLinked,
    });
    await race({
      detailURL, linksURL: linksBase + "/targets",
      isSecond: request => request.postDataJSON().microorganism_id === targets[1].id,
      form: targetForm, picker: t.target, submit: t.linkOrganism,
      names: targetNames, success: t.organismLinked,
    });
    await race({
      detailURL, linksURL: linksBase + "/researchers",
      isSecond: request => request.postDataJSON().researcher_id === people[1].id,
      form: researcherForm, picker: t.researcher, submit: t.linkResearcher,
      names: personNames, success: t.researcherLinked,
    });
    await close();
    await openRecord(reverseOrganismName);
    const reverseForm = dialog.locator("form.card-form").filter({ has: page.getByRole("button", { name: t.connectAnalysis, exact: true }) });
    await race({
      detailURL: "**/api/v1/catalog/microorganisms/" + reverseOrganism.id,
      linksURL: "**/api/v1/institution-analyses/*/targets",
      isSecond: request => new URL(request.url()).pathname.endsWith("/" + reverse[1].id + "/targets") &&
        request.postDataJSON().microorganism_id === reverseOrganism.id,
      form: reverseForm, picker: t.analysis, submit: t.connectAnalysis,
      names: reverseNames, undoNames: reverseNames.map(name => name + " — " + inst),
      success: t.analysisLinked,
    });
    await close();
    await context.close();
    console.log("Browser acceptance PASS:", lang);
  }
} finally {
  await browser.close();
}
