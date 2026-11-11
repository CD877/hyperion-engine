// Browser walk of the Favourites section on /dna, on synthetic data only.
//
// Drives a disposable stack (strict D0 Postgres 16 + Redis, real API with every migration, the
// real sync worker, the repo's mock Steam sign-in, a production frontend build) that the
// operator started on loopback 13000 (frontend) and 18000 (API). It never touches any other
// port. Usage, from any directory:
//
//   BC_STACK=<path to stack.json> node walk.mjs [--phase main|empty|mobile|rate|all]
//
// stack.json carries { "token": "<HYPERION_E2E_TOKEN of the disposable run>" }. Screenshots land
// beside this file; walk-log.json records every step, copy read and network set.
import { createRequire } from "node:module";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../../../../..");
const require = createRequire(resolve(root, "frontend/package.json"));
const { chromium, request: pwRequest } = require("@playwright/test");

const FE = "http://127.0.0.1:13000";
const API = "http://127.0.0.1:18000";
const TOKEN = JSON.parse(readFileSync(process.env.BC_STACK, "utf8")).token;
const phaseArg = process.argv.includes("--phase")
  ? process.argv[process.argv.indexOf("--phase") + 1]
  : "all";

const HOSTILE = '<img src=x onerror="window.__q1_xss=1"> 星河 & Synthetic';
const LONG = "The Unreasonably Long Chronicle of the Last Lighthouse Keeper and the Moon";
const PROMPTS = [
  "The one that made you a gamer",
  "The one you'd forget so you could play it for the first time again",
  "The one you go back to when you want something familiar",
  "The story that stayed with you",
  "The world you'd move into",
  "The one you wish more people knew about",
  "The one that took over a whole summer",
  "The one you're proudest of beating",
  "The soundtrack you still hear in your head",
  "The one that changed what you thought games could be",
];
const BANNED = [
  /\bdropped\b/i, /\bbounced?\b/i, /\babandon/i, /\bgave up\b/i, /\bbarely started\b/i,
  /\bloved?\b/i, /\bpoints?\b/i, /\bstreaks?\b/i, /\bbadges?\b/i, /\bscor(?:e|es|ed|ing)\b/i,
  /\bprogress/i, /%/, /\b\d+ of \d+\b/,
]; // fmt: skip

const log = { steps: [], copy: {}, net: {}, consoleErrors: [], notes: [] };
const shots = [];

// ---------------------------------------------------------------- harness plumbing

const control = async (request, action, body = {}) => {
  const response = await request.post(`${API}/__test/workflow/${action}`, {
    headers: { "X-Test-Run-Token": TOKEN },
    data: body,
  });
  if (response.status() !== 200) throw new Error(`control ${action} ${response.status()}`);
  return response.json();
};
const evidence = async (request) => {
  const response = await request.get(`${API}/__test/evidence`, {
    headers: { "X-Test-Run-Token": TOKEN },
  });
  if (response.status() !== 200) throw new Error(`evidence ${response.status()}`);
  return response.json();
};

// The favourites read routes allow 30 requests a minute per signed-in session (the write and
// search routes allow 60). A real person never meets that while a script does, so the walker
// holds its own read requests to 26 per rolling 66 s at the network layer, unless a step turns
// the throttle off on purpose to look at the limit itself. The server counts in a fixed
// 60 s window that starts at the first read; a first re-run with 27 per 61 s still saw 31 reads
// counted inside one server window (and so a 429 on a refresh after Remove), so the budget
// and the window both carry a few seconds and a few reads of slack.
const READ_PATHS = new Set(["/favourites", "/favourites/guesses", "/favourites/shelves", "/favourites/duels"]);
const READ_BUDGET = 26;
const WINDOW_MS = 66000;

async function newWalker(browser, viewport, scale = 1) {
  const context = await browser.newContext({ viewport, deviceScaleFactor: scale });
  const walker = { throttle: true, readTimes: [], throttledMs: 0 };
  await context.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (!(url.hostname === "127.0.0.1" && ["13000", "18000"].includes(url.port)))
      return route.abort("blockedbyclient");
    if (
      walker.throttle &&
      url.port === "18000" &&
      route.request().method() === "GET" &&
      READ_PATHS.has(url.pathname)
    ) {
      const waitedFrom = Date.now();
      for (;;) {
        const now = Date.now();
        walker.readTimes = walker.readTimes.filter((t) => now - t < WINDOW_MS);
        if (walker.readTimes.length < READ_BUDGET) {
          walker.readTimes.push(now);
          break;
        }
        await new Promise((r) => setTimeout(r, 400));
      }
      walker.throttledMs += Date.now() - waitedFrom;
    }
    return route.continue();
  });
  const page = await context.newPage();
  const net = [];
  let inflight = 0;
  const isApi = (r) => new URL(r.url()).port === "18000";
  page.on("request", (r) => {
    if (!isApi(r)) return;
    inflight += 1;
    const u = new URL(r.url());
    net.push(`${r.method()} ${u.pathname}${u.search}`);
  });
  page.on("requestfinished", (r) => {
    if (isApi(r)) inflight -= 1;
  });
  page.on("requestfailed", (r) => {
    if (isApi(r)) inflight -= 1;
  });
  page.on("console", (m) => {
    if (m.type() === "error") log.consoleErrors.push(m.text().slice(0, 300));
  });
  page.on("pageerror", (e) => log.consoleErrors.push(`pageerror: ${String(e).slice(0, 300)}`));
  const settle = async (quietMs = 350) => {
    let quiet = 0;
    for (let i = 0; i < 1800; i += 1) {
      await page.waitForTimeout(100);
      quiet = inflight === 0 ? quiet + 100 : 0;
      if (quiet >= quietMs) return;
    }
  };
  return Object.assign(walker, { context, page, net, settle });
}

async function login(page, account = "A") {
  await page.goto(`${FE}/`);
  await page.getByRole("link", { name: "Connect Steam", exact: true }).click();
  await page.getByRole("heading", { name: /Mock Steam provider/ }).waitFor();
  await page.getByRole("link", { name: `Synthetic ${account}`, exact: true }).click();
  await page.getByTestId("account-status").waitFor();
}

async function privateApi(page, path, method = "GET", body) {
  return page.evaluate(
    async ({ api, path, method, body }) => {
      const me = await (await fetch(`${api}/me`, { credentials: "include" })).json();
      const headers = { "X-Account-Incarnation": me.account_incarnation };
      if (!["GET", "HEAD"].includes(method)) {
        const token = await fetch(`${api}/api/csrf`, { credentials: "include", headers });
        headers["X-CSRF-Token"] = (await token.json()).token;
        headers["Content-Type"] = "application/json";
      }
      const response = await fetch(`${api}${path}`, {
        method,
        credentials: "include",
        headers,
        ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      });
      let parsed = null;
      try {
        parsed = response.status === 204 ? null : await response.json();
      } catch {}
      return { status: response.status, body: parsed };
    },
    { api: API, path, method, body },
  );
}

async function waitForSync(request, { expectProfile = true } = {}) {
  for (let i = 0; i < 90; i += 1) {
    const proof = await evidence(request);
    const a = proof.workflow.A;
    const done = a.jobs[0] && ["succeeded", "partial", "failed", "blocked"].includes(a.jobs[0].status);
    if (done && (!expectProfile || a.profile_count > 0)) return proof;
    if (proof.profile_failure) throw new Error(`profile failure ${JSON.stringify(proof.profile_failure)}`);
    await new Promise((r) => setTimeout(r, 1000));
  }
  return evidence(request);
}

// ---------------------------------------------------------------- step + screenshot helpers

async function step(name, fn) {
  const entry = { name, ok: true };
  try {
    const note = await fn();
    if (note !== undefined) entry.note = note;
    console.log(`PASS  ${name}${note !== undefined ? ` :: ${JSON.stringify(note).slice(0, 300)}` : ""}`);
  } catch (error) {
    entry.ok = false;
    entry.error = String(error.message ?? error).split("\n")[0].slice(0, 400);
    console.log(`FAIL  ${name} :: ${entry.error}`);
  }
  log.steps.push(entry);
  return entry;
}

async function shot(target, name, locator) {
  const file = resolve(here, `${name}.png`);
  try {
    await (locator ?? target.page).screenshot({ path: file, timeout: 15000 });
    shots.push(`${name}.png`);
  } catch (error) {
    console.log(`SHOT FAILED ${name}: ${String(error.message).split("\n")[0]}`);
    try {
      // Fall back to what the page shows, so the state is still on record.
      await target.page.screenshot({ path: file, timeout: 15000 });
      shots.push(`${name}.png`);
      console.log(`SHOT FALLBACK ${name}: viewport of the page`);
    } catch {}
  }
}

async function shotAround(page, name, locator, pad = 28) {
  await locator.scrollIntoViewIfNeeded();
  const box = await locator.boundingBox();
  if (!box) return;
  const viewport = page.viewportSize();
  const x = Math.max(0, box.x - pad);
  const y = Math.max(0, box.y - pad);
  const clip = {
    x,
    y,
    width: Math.min(viewport.width - x, box.width + pad * 2),
    height: Math.min(viewport.height - y, box.height + pad * 2),
  };
  await page.screenshot({ path: resolve(here, `${name}.png`), clip });
  shots.push(`${name}.png`);
}

const FORBIDDEN = /\/recommend|\/decision/;
/** The API requests since a mark, de-duplicated. Records them and fails on any run-starting call. */
function netCheck(w, label, from) {
  const seen = [...new Set(w.net.slice(from))];
  log.net[label] = seen;
  const bad = seen.filter((line) => FORBIDDEN.test(line));
  if (bad.length) throw new Error(`recommendation call after ${label}: ${bad.join(", ")}`);
  return seen;
}

async function runCount(request) {
  return (await evidence(request)).workflow.A.runs.length;
}

function sectionOf(page) {
  return page.locator('section[aria-labelledby="favourites-heading"]');
}

async function openDna(w) {
  await w.page.goto(`${FE}/dna`);
  const section = sectionOf(w.page);
  await section.waitFor({ timeout: 30000 });
  await w.settle(600);
  return section;
}

async function recordCopy(w, label) {
  const text = await sectionOf(w.page).innerText();
  log.copy[label] = text;
  const hits = BANNED.filter((re) => re.test(text.replace("Games your history points at", "")));
  return hits.map(String);
}

const topFiveNames = (section) => section.locator("li.justify-between p.font-medium").allInnerTexts();
const statusTexts = async (section) =>
  (await section.getByRole("status").allInnerTexts()).map((t) => t.trim()).filter(Boolean);
const guessLabels = async (section) =>
  (
    await section
      .getByRole("button", { name: /^Yes, a favourite: / })
      .evaluateAll((els) => els.map((e) => e.getAttribute("aria-label")))
  ).map((label) => label.replace(/^Yes, a favourite: /, ""));
const clickGuess = (section, kind, name) =>
  section
    .getByRole("button", { name: `${kind}: ${name}`, exact: true })
    .click();

async function overflow(w, label) {
  const result = await w.page.evaluate(() => {
    const width = window.innerWidth;
    const section = document.querySelector('section[aria-labelledby="favourites-heading"]');
    const wide = [];
    if (section)
      for (const el of section.querySelectorAll("*")) {
        const rect = el.getBoundingClientRect();
        if (rect.width > 0 && (rect.right > width + 1 || rect.left < -1))
          wide.push(`${el.tagName.toLowerCase()}:${(el.textContent ?? "").trim().slice(0, 40)}`);
      }
    return {
      page: document.documentElement.scrollWidth <= width,
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: width,
      wide: wide.slice(0, 6),
    };
  });
  log.notes.push({ overflow: label, ...result });
  if (!result.page || result.wide.length)
    throw new Error(`overflow at ${label}: ${JSON.stringify(result)}`);
  return `no horizontal overflow (${result.scrollWidth} <= ${result.innerWidth})`;
}

async function seedLibrary(w) {
  const seed = [
    [10017, { status: "unknown", excluded: false, enjoyment: "not_for_me" }],
    [10002, { status: "unknown", excluded: false, enjoyment: "enjoyed" }],
    [10005, { status: "completed", excluded: false, enjoyment: null }],
  ];
  const statuses = [];
  for (const [id, state] of seed) {
    const result = await privateApi(w.page, `/library/games/${id}/state`, "PATCH", {
      expected_revision: 0,
      platform: null,
      note: null,
      ...state,
    });
    statuses.push(`${id}:${result.status}`);
  }
  return statuses.join(" ");
}

async function standardSetup(browser, request, viewport, scale = 1) {
  await control(request, "reset", { scenario: "standard", hold_achievements: false });
  const w = await newWalker(browser, viewport, scale);
  await login(w.page);
  await waitForSync(request);
  log.notes.push({ seeded: await seedLibrary(w) });
  w.baseRuns = await runCount(request);
  return w;
}

// ---------------------------------------------------------------- the main desktop walk

async function mainWalk(browser, request) {
  const w = await standardSetup(browser, request, { width: 1280, height: 900 });
  const { page } = w;
  let section;

  await step("open /dna and read the section", async () => {
    const guessesBefore = await privateApi(page, "/favourites/guesses");
    log.notes.push({
      guessPool: guessesBefore.body?.guesses?.map((g) => `${g.name} [${g.basis.join("+")}]`),
      hasHistory: guessesBefore.body?.has_history,
    });
    section = await openDna(w);
    await section.getByRole("heading", { name: "Games your history points at" }).waitFor();
    await shot(w, "01-section-initial", section);
    return { banned: await recordCopy(w, "initial"), guesses: await guessLabels(section) };
  });

  await step("opener: accept a guess (Yes)", async () => {
    const from = w.net.length;
    const [first] = await guessLabels(section);
    await clickGuess(section, "Yes, a favourite", first);
    await w.settle();
    const top = await topFiveNames(section);
    const status = await statusTexts(section);
    await shot(w, "02-opener-accepted", section);
    netCheck(w, "opener accept", from);
    if (!top.includes(first)) throw new Error(`favourite not listed: ${top}`);
    return { accepted: first, status };
  });

  let passedName;
  await step("opener: pass a guess (Not one of mine) and Undo", async () => {
    const from = w.net.length;
    [passedName] = await guessLabels(section);
    await clickGuess(section, "Not one of mine", passedName);
    await w.settle();
    const status = await statusTexts(section);
    const gone = !(await guessLabels(section)).includes(passedName);
    await shot(w, "03-opener-passed-undo", section);
    netCheck(w, "opener pass", from);
    await section.getByRole("button", { name: "Undo", exact: true }).click();
    await w.settle();
    const back = (await guessLabels(section)).includes(passedName);
    await shot(w, "04-opener-undone", section);
    netCheck(w, "opener undo", from);
    if (!gone || !back) throw new Error(`gone=${gone} back=${back}`);
    return { status };
  });

  const swapSearch = async (name, query) => {
    await clickGuess(section, "Swap in another", name);
    const input = section.getByRole("searchbox", { name: "Search the catalog", exact: true });
    await input.fill(query);
    await input.press("Enter");
    await w.settle();
    return input;
  };

  await step("opener: swap search (hint, results, no results)", async () => {
    const [target] = await guessLabels(section);
    await clickGuess(section, "Swap in another", target);
    const input = section.getByRole("searchbox", { name: "Search the catalog", exact: true });
    await input.fill("l");
    const submit = input.locator("xpath=ancestor::form").getByRole("button", { name: "Search", exact: true });
    const disabled = await submit.isDisabled();
    await shot(w, "05-swap-one-letter", section);
    await input.fill("Lantern");
    await input.press("Enter");
    await w.settle();
    const hits = await section.getByRole("button", { name: /^Choose / }).allInnerTexts();
    await shot(w, "06-swap-results", section);
    await input.fill("zzzzqq");
    await input.press("Enter");
    await w.settle();
    const none = await section.getByText("No games found.").isVisible();
    await shot(w, "07-swap-no-results", section);
    return { oneLetterDisabled: disabled, hits, noResultsLine: none };
  });

  await step("opener: swap in a catalog game (Harbor Lights)", async () => {
    const from = w.net.length;
    const input = section.getByRole("searchbox", { name: "Search the catalog", exact: true });
    await input.fill("Harbor");
    await input.press("Enter");
    await w.settle();
    await section.getByRole("button", { name: "Choose Harbor Lights", exact: true }).click();
    await w.settle();
    const top = await topFiveNames(section);
    const status = await statusTexts(section);
    await shot(w, "08-opener-swapped", section);
    netCheck(w, "opener swap", from);
    if (!top.includes("Harbor Lights")) throw new Error(`not listed: ${top}`);
    return { status };
  });

  await step("opener: hostile title renders as text", async () => {
    const from = w.net.length;
    const [target] = await guessLabels(section);
    const input = await swapSearch(target, "img src");
    const hit = section.getByRole("button", { name: `Choose ${HOSTILE}`, exact: true });
    await hit.waitFor({ timeout: 5000 });
    await shot(w, "09-hostile-result", section);
    await hit.click();
    await w.settle();
    const top = await topFiveNames(section);
    const injected = await page.evaluate(() => window.__q1_xss === 1);
    const imgs = await section.locator("img").count();
    await shot(w, "10-hostile-favourite", section);
    netCheck(w, "hostile add", from);
    if (injected || imgs) throw new Error(`markup executed (xss=${injected}, imgs=${imgs})`);
    if (!top.includes(HOSTILE)) throw new Error(`hostile favourite not listed: ${top}`);
    return "literal text, no <img>, no script ran";
  });

  await step("opener: a Not for me game cannot be added", async () => {
    const from = w.net.length;
    const [target] = await guessLabels(section);
    await swapSearch(target, "Rally");
    await section.getByRole("button", { name: "Choose Rally Fields", exact: true }).click();
    await w.settle();
    const status = await statusTexts(section);
    await shot(w, "11-not-for-me-error", section);
    netCheck(w, "not for me", from);
    if (!status.some((s) => /Not for me/.test(s))) throw new Error(`status: ${status}`);
    return status;
  });

  await step("opener: very long title in the list", async () => {
    const from = w.net.length;
    const [target] = await guessLabels(section);
    await section.getByRole("button", { name: "Cancel", exact: true }).first().click().catch(() => {});
    await swapSearch(target, "Lighthouse");
    await section.getByRole("button", { name: `Choose ${LONG}`, exact: true }).click();
    await w.settle();
    const top = await topFiveNames(section);
    await shot(w, "12-long-title-list", section);
    netCheck(w, "long title", from);
    if (!top.includes(LONG)) throw new Error(`long title missing: ${top}`);
    return { listed: top.length };
  });

  await step("opener: stale list, top five full (409 top_five_full)", async () => {
    const top = await topFiveNames(section);
    if (top.length !== 4) throw new Error(`expected 4 favourites, saw ${top.length}`);
    const [target] = await guessLabels(section);
    // Another tab fills the fifth slot while this page still shows four.
    const ids = [10003, 10004, 10007, 10008, 10010];
    let filled = null;
    for (const id of ids) {
      const result = await privateApi(page, `/favourites/declared/top_five/${id}`, "PUT");
      if (result.status === 200) {
        filled = id;
        break;
      }
    }
    if (filled === null) throw new Error("could not fill the fifth slot");
    const from = w.net.length;
    // The guess that was shown may be the one just declared; pick any still-shown guess.
    const shown = await guessLabels(section);
    const pick = shown[0] ?? target;
    await clickGuess(section, "Yes, a favourite", pick);
    await w.settle();
    const status = await statusTexts(section);
    const topAfter = await topFiveNames(section);
    await shot(w, "13-top-five-full-error", section);
    netCheck(w, "top five full", from);
    if (!status.some((s) => /top five is full/.test(s))) throw new Error(`status: ${status}`);
    return { status, listedAfter: topAfter.length };
  });

  await step("remove a favourite (Harbor Lights)", async () => {
    const from = w.net.length;
    await section.getByRole("button", { name: "Remove Harbor Lights", exact: true }).click();
    await w.settle();
    const top = await topFiveNames(section);
    const status = await statusTexts(section);
    const guesses = await guessLabels(section);
    await shot(w, "14-favourite-removed", section);
    netCheck(w, "remove favourite", from);
    if (top.includes("Harbor Lights")) throw new Error("still listed");
    return { status, listed: top.length, guessesBack: guesses.length };
  });

  // ------------------------------------------------------------ shelves
  const shelvesRoot = () =>
    section
      .locator("div.space-y-4")
      .filter({ has: page.getByRole("heading", { name: "Hall of fame", level: 3 }) })
      .first();
  const group = (prompt) => section.getByRole("group", { name: prompt, exact: true });

  await step("shelves: three open prompts", async () => {
    const groups = await section.getByRole("group").evaluateAll((els) =>
      els.map((el) => el.getAttribute("aria-label") ?? el.querySelector("h4")?.textContent ?? ""),
    );
    await shot(w, "15-shelves-open", shelvesRoot());
    // Finding 6: the shelf search boxes had no visible label. They now carry a placeholder and
    // keep their accessible name.
    const searchboxes = await shelvesRoot()
      .locator('input[type="search"]')
      .evaluateAll((els) =>
        els.map((el) => ({ placeholder: el.getAttribute("placeholder"), label: el.getAttribute("aria-label") })),
      );
    const unlabelled = searchboxes.filter((s) => s.placeholder !== "Search for a game" || !s.label);
    if (!searchboxes.length || unlabelled.length)
      throw new Error(`shelf search boxes without the placeholder or accessible name: ${JSON.stringify(unlabelled)}`);
    log.notes.push({ shelfSearchboxes: searchboxes });
    return groups.filter((g) => g && !/ or /.test(g));
  });

  await step("shelf: answer with a chip", async () => {
    const from = w.net.length;
    const g = group(PROMPTS[0]);
    const chip = g.locator("li.space-y-1 > button").first();
    const name = (await chip.innerText()).trim();
    await chip.click();
    await w.settle();
    const status = await statusTexts(section);
    const answered = await section.getByText(`${PROMPTS[0]}: ${name}`, { exact: true }).count();
    await shot(w, "16-shelf-answered-chip", shelvesRoot());
    netCheck(w, "shelf chip", from);
    if (!answered) throw new Error(`no answered line for ${name}`);
    return { chip: name, status };
  });

  await step("shelf: answer with its own search", async () => {
    const from = w.net.length;
    const g = group(PROMPTS[1]);
    const input = g.getByRole("searchbox");
    await input.fill("Tidebound");
    await input.press("Enter");
    await w.settle();
    const hits = await g.getByRole("button", { name: /^Choose / }).allInnerTexts();
    await shot(w, "17-shelf-search-results", shelvesRoot());
    await g.getByRole("button", { name: "Choose Tidebound II", exact: true }).click();
    await w.settle();
    const status = await statusTexts(section);
    await shot(w, "18-shelf-answered-search", shelvesRoot());
    netCheck(w, "shelf search", from);
    return { hits, status };
  });

  await step("shelf: skip, show skipped, ask again", async () => {
    const from = w.net.length;
    const open = await section.getByRole("button", { name: "Skip this one" }).count();
    const g = section.getByRole("group").filter({ has: page.getByRole("button", { name: "Skip this one" }) }).first();
    const prompt = await g.locator("h4").innerText();
    await g.getByRole("button", { name: "Skip this one" }).click();
    await w.settle();
    const showButton = section.getByRole("button", { name: "Show skipped shelves", exact: true });
    await showButton.waitFor();
    await shot(w, "19-shelf-skipped", shelvesRoot());
    await showButton.click();
    await w.settle(150);
    await shot(w, "20-skipped-shown", shelvesRoot());
    await section.getByRole("button", { name: `Ask again: ${prompt}`, exact: true }).click();
    await w.settle();
    const backOpen = await section.getByRole("group", { name: prompt, exact: true }).count();
    await shot(w, "21-shelf-asked-again", shelvesRoot());
    const statusAfterSkip = await statusTexts(section);
    netCheck(w, "shelf skip", from);
    if (!backOpen) throw new Error("shelf did not come back after Ask again");
    return { openBefore: open, skipped: prompt, statusAfterSkip };
  });

  await step("shelf: Change (cancel, then change) and Remove", async () => {
    const from = w.net.length;
    const changeBtn = section.getByRole("button", { name: `Change your answer: ${PROMPTS[1]}`, exact: true });
    await changeBtn.click();
    await shot(w, "22-shelf-change-open", shelvesRoot());
    await section
      .getByRole("button", { name: "Cancel", exact: true })
      .click();
    const closed = (await section.getByRole("searchbox", { name: `Search the catalog for: ${PROMPTS[1]}` }).count()) === 0;
    await changeBtn.click();
    const input = section.getByRole("searchbox", { name: `Search the catalog for: ${PROMPTS[1]}`, exact: true });
    await input.fill("Salt");
    await input.press("Enter");
    await w.settle();
    await section.getByRole("button", { name: "Choose Salt Road", exact: true }).click();
    await w.settle();
    const changed = await section.getByText(`${PROMPTS[1]}: Salt Road`, { exact: true }).count();
    await shot(w, "23-shelf-changed", shelvesRoot());
    await section.getByRole("button", { name: `Remove your answer: ${PROMPTS[1]}`, exact: true }).click();
    await w.settle();
    const status = await statusTexts(section);
    await shot(w, "24-shelf-answer-removed", shelvesRoot());
    netCheck(w, "shelf change/remove", from);
    if (!closed || !changed) throw new Error(`cancelClosed=${closed} changed=${changed}`);
    return { status };
  });

  await step("shelf: a Not for me game on a shelf", async () => {
    const from = w.net.length;
    const g = section.getByRole("group").filter({ has: page.getByRole("button", { name: "Skip this one" }) }).first();
    const input = g.getByRole("searchbox");
    await input.fill("Rally");
    await input.press("Enter");
    await w.settle();
    await g.getByRole("button", { name: "Choose Rally Fields", exact: true }).click();
    await w.settle();
    const status = await statusTexts(section);
    netCheck(w, "shelf not for me", from);
    if (!status.some((s) => /Not for me/.test(s))) throw new Error(`status: ${status}`);
    return status;
  });

  // ------------------------------------------------------------ duels
  const duelsRoot = () =>
    section
      .locator("div.space-y-3")
      .filter({ has: page.getByRole("heading", { name: "Which meant more to you?", level: 3 }) })
      .last();
  const pairGroups = () => section.getByRole("group").filter({ has: page.getByRole("button", { name: "Skip for now" }) });
  const readPairs = async () =>
    pairGroups().evaluateAll((els) =>
      els.map((el) => [...el.querySelectorAll("button")].slice(0, 2).map((b) => b.textContent.trim())),
    );

  // Found by the first walk: the first pairs offered to a visit are fixed when they first arrive,
  // and when the list then changed under them (a favourite was removed) the heading and "Three
  // more" stayed with no pair between them. Fixed: a heading or "Three more" with no pair on
  // screen is now a failure of this step.
  await step("duels: no heading or Three more without a pair after the list changed", async () => {
    await w.settle(300);
    const pairs = await readPairs();
    const heading = await page.getByRole("heading", { name: "Which meant more to you?", level: 3 }).count();
    const more = await section.getByRole("button", { name: "Three more", exact: true }).count();
    await shot(w, "24-duels-after-the-list-changed", section);
    if (!pairs.length && (heading || more))
      throw new Error(`no pair on screen but heading=${heading} threeMore=${more}`);
    return { pairsOnScreen: pairs.length, heading, threeMore: more, top: await topFiveNames(section) };
  });

  await step("duels: first three pairs (fresh visit)", async () => {
    section = await openDna(w);
    await duelsRoot().waitFor({ timeout: 10000 });
    const pairs = await readPairs();
    await shot(w, "25-duels-first-dose", duelsRoot());
    if (!pairs.length) throw new Error("a fresh visit showed no pair");
    return { pairs, top: await topFiveNames(section) };
  });

  await step("duels: pick a game, the favourite that rose is marked", async () => {
    const from = w.net.length;
    let top = await topFiveNames(section);
    const pairs = await readPairs();
    // Prefer a pair of two listed favourites where the lower-listed one is chosen.
    let chosen = null;
    for (const [idx, [a, b]] of pairs.entries()) {
      if (top.includes(a) && top.includes(b)) {
        chosen = { idx, name: top.indexOf(a) > top.indexOf(b) ? a : b, pair: [a, b] };
        break;
      }
    }
    if (!chosen) {
      const [a, b] = pairs[0];
      chosen = { idx: 0, name: top.includes(a) ? a : b, pair: [a, b] };
      log.notes.push({ highlightPair: "no pair of two listed favourites on screen; picked pair 0" });
    }
    await pairGroups().nth(chosen.idx).getByRole("button", { name: chosen.name, exact: true }).click();
    const marked = await page
      .locator('li[data-moved="true"]')
      .waitFor({ timeout: 4000 })
      .then(() => true, () => false);
    if (marked) {
      await shot(w, "26-favourite-moved-highlight", section);
      await shotAround(page, "26b-highlight-close", page.locator('li[data-moved="true"]'), 40);
    }
    const sr = await section.locator('[role="status"].sr-only').allInnerTexts();
    await w.settle();
    const topAfter = await topFiveNames(section);
    await shot(w, "26c-after-duel-answer", section);
    netCheck(w, "duel pick", from);
    // The highlight must clear by itself.
    await page.waitForTimeout(2700);
    const stillMarked = await page.locator('li[data-moved="true"]').count();
    return { chosen, marked, srAnnouncement: sr, orderBefore: top, orderAfter: topAfter, clearedAfter2500ms: stillMarked === 0 };
  });

  await step("duels: Can't choose says Kept", async () => {
    const from = w.net.length;
    const pairs = await readPairs();
    if (!pairs.length) throw new Error("no pair left on screen");
    await pairGroups().first().getByRole("button", { name: "Can't choose", exact: true }).click();
    await w.settle();
    const status = await statusTexts(section);
    await shot(w, "27-cant-choose", duelsRoot());
    netCheck(w, "duel cant choose", from);
    return { status };
  });

  await step("duels: Skip for now sends nothing", async () => {
    const from = w.net.length;
    const pairs = await readPairs();
    if (!pairs.length) throw new Error("no pair left on screen");
    await pairGroups().first().getByRole("button", { name: "Skip for now", exact: true }).click();
    await w.settle(200);
    const sent = w.net.slice(from);
    await shot(w, "28-duel-skipped", duelsRoot());
    if (sent.length) throw new Error(`skip sent requests: ${sent.join(", ")}`);
    return { requestsSent: 0, pairsLeft: (await readPairs()).length };
  });

  await step("duels: Three more", async () => {
    // Settle whatever is still on screen, then ask for the next dose.
    for (let i = 0; i < 4; i += 1) {
      if ((await pairGroups().count()) === 0) break;
      await pairGroups().first().getByRole("button", { name: "Skip for now", exact: true }).click();
      await w.settle(150);
    }
    const more = section.getByRole("button", { name: "Three more", exact: true });
    const visible = await more.isVisible();
    if (visible) {
      await shot(w, "29-three-more-button", duelsRoot());
      await more.click();
      await w.settle(200);
    }
    const pairs = await readPairs();
    await shot(w, "30-three-more-shown", duelsRoot());
    if (!visible) throw new Error("Three more never appeared");
    return { pairs };
  });

  await step("duels: choose undeclared games until a nomination card appears", async () => {
    const from = w.net.length;
    const card = section.getByText(/Put it on a shelf\?/);
    const wins = {};
    for (let round = 0; round < 12 && !(await card.count()); round += 1) {
      let pairs = await readPairs();
      if (!pairs.length) {
        const more = section.getByRole("button", { name: "Three more", exact: true });
        if (await more.isVisible().catch(() => false)) {
          await more.click();
          await w.settle(200);
          pairs = await readPairs();
        }
      }
      if (!pairs.length) break;
      const top = await topFiveNames(section);
      const [a, b] = pairs[0];
      const undeclared = [a, b].filter((n) => !top.includes(n));
      const pick = undeclared.length ? undeclared.sort((x, y) => (wins[y] ?? 0) - (wins[x] ?? 0))[0] : a;
      wins[pick] = (wins[pick] ?? 0) + 1;
      await pairGroups().first().getByRole("button", { name: pick, exact: true }).click();
      await w.settle();
    }
    const seen = await card.count();
    netCheck(w, "duel nomination rounds", from);
    log.notes.push({ nominationWins: wins });
    if (seen) await shot(w, "31-nomination-card", section);
    if (!seen) throw new Error(`no nomination card after rounds; wins=${JSON.stringify(wins)}`);
    return { cardText: (await card.first().innerText()).trim(), wins };
  });

  await step("duels: place the nominated game on a shelf", async () => {
    const from = w.net.length;
    const cardGroup = section.getByRole("group").filter({ has: page.getByText(/Put it on a shelf\?/) });
    await cardGroup.getByRole("button", { name: "Choose a shelf", exact: true }).click();
    await shot(w, "32-nomination-choose-shelf", section);
    const options = await cardGroup.getByRole("button").allInnerTexts();
    await cardGroup.getByRole("button").first().click();
    await w.settle();
    const status = await statusTexts(section);
    const gone = (await section.getByText(/Put it on a shelf\?/).count()) === 0;
    await shot(w, "33-nomination-placed", section);
    netCheck(w, "duel place on shelf", from);
    if (!gone) throw new Error("card still shown after placing");
    return { options, status };
  });

  await step("no run started anywhere in the walk", async () => {
    const now = await runCount(request);
    const all = new Set(w.net);
    const bad = [...all].filter((line) => FORBIDDEN.test(line));
    log.net["all (unique)"] = [...all];
    if (now !== w.baseRuns || bad.length)
      throw new Error(`runs ${w.baseRuns} -> ${now}; forbidden: ${bad.join(", ")}`);
    return { runsBefore: w.baseRuns, runsAfter: now, forbiddenRequests: 0 };
  });

  await step("desktop: no horizontal overflow", () => overflow(w, "desktop 1280"));

  // ------------------------------------------------------------ keyboard only
  await step("keyboard: reach every control and see a focus ring", async () => {
    section = await openDna(w);
    await page.locator("#favourites-heading").evaluate(() => {});
    const start = section.getByRole("button", { name: /^(Not now|Open favourites)$/ });
    await start.focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab"); // keyboard modality, now on "Not now"
    const stops = [];
    for (let i = 0; i < 90; i += 1) {
      const info = await page.evaluate(() => {
        const el = document.activeElement;
        const sec = document.querySelector('section[aria-labelledby="favourites-heading"]');
        if (!el || el === document.body) return { body: true };
        const name =
          el.getAttribute("aria-label") ||
          (el.labels && el.labels[0] && el.labels[0].textContent) ||
          el.textContent.trim().slice(0, 60);
        const style = getComputedStyle(el);
        return {
          inside: !!sec && sec.contains(el),
          tag: el.tagName.toLowerCase(),
          name,
          ring: style.boxShadow !== "none" && style.boxShadow !== "",
          outline: style.outlineStyle !== "none" && parseFloat(style.outlineWidth) > 0 && style.outlineColor !== "rgba(0, 0, 0, 0)",
          disabled: el.disabled === true,
        };
      });
      if (info.body) {
        stops.push({ i, lostFocus: true });
        break;
      }
      if (!info.inside && stops.length > 0) break;
      if (info.inside) stops.push({ i, ...info });
      await page.keyboard.press("Tab");
    }
    log.notes.push({ keyboardStops: stops });
    const noRing = stops.filter((s) => s.tag && !s.ring && !s.outline);
    const firstYes = section.getByRole("button", { name: /^Yes, a favourite: / }).first();
    if (await firstYes.count()) {
      await firstYes.focus();
      await shotAround(page, "40-focus-ring-yes", firstYes, 36);
    }
    const input = section.getByRole("searchbox").first();
    if (await input.count()) {
      await input.focus();
      await shotAround(page, "41-focus-ring-search", input, 36);
    }
    log.notes.push({ stopsWithoutRing: noRing.map((s) => s.name) });
    if (noRing.length) throw new Error(`controls without a focus ring: ${noRing.map((s) => s.name).join(" | ")}`);
    return { stops: stops.length };
  });

  await step("keyboard: complete a shelf answer without a mouse", async () => {
    const g = section
      .getByRole("group")
      .filter({ has: page.getByRole("button", { name: "Skip this one" }) })
      .first();
    const prompt = await g.locator("h4").innerText();
    const input = g.getByRole("searchbox");
    await input.focus();
    await page.keyboard.type("Salt");
    await page.keyboard.press("Enter");
    await w.settle();
    let reached = false;
    for (let i = 0; i < 6; i += 1) {
      await page.keyboard.press("Tab");
      const label = await page.evaluate(() => document.activeElement?.getAttribute("aria-label") ?? "");
      if (label.startsWith("Choose ")) {
        reached = true;
        break;
      }
    }
    if (!reached) throw new Error("Tab never reached a search result");
    await page.keyboard.press("Enter");
    await w.settle();
    const answered = await section.getByText(`${prompt}: Salt Road`, { exact: true }).count();
    const focusAfter = await page.evaluate(() => {
      const el = document.activeElement;
      return el ? `${el.tagName.toLowerCase()}${el.getAttribute("aria-label") ? `[${el.getAttribute("aria-label")}]` : ""}` : "none";
    });
    log.notes.push({ focusAfterShelfAnswer: focusAfter });
    if (!answered) throw new Error("answer not saved by keyboard");
    // Finding 4: the pressed control left the page and focus fell to <body>. The stand-in for an
    // answered shelf is its own Change button.
    if (!/^button\[Change/.test(focusAfter))
      throw new Error(`focus after the shelf answer is ${focusAfter}, expected the shelf's Change button`);
    return { focusAfter };
  });

  // The app gives up a focus hand-off whose lists have not arrived within 10 s, and the walker's own
  // read throttle can hold a refresh for far longer than that. A step that looks at where focus
  // lands therefore first waits until the throttle has room for the reads the answer will make, and
  // records how long the throttle held anything while the step ran (it should be 0).
  const roomFor = async (reads) => {
    for (;;) {
      const now = Date.now();
      w.readTimes = w.readTimes.filter((t) => now - t < WINDOW_MS);
      if (w.readTimes.length + reads <= READ_BUDGET) return;
      await new Promise((r) => setTimeout(r, 400));
    }
  };
  const activeLabel = () =>
    page.evaluate(() => {
      const el = document.activeElement;
      return el
        ? `${el.tagName.toLowerCase()}${el.getAttribute("aria-label") ? `[${el.getAttribute("aria-label")}]` : ""}`
        : "none";
    });

  await step("keyboard: where focus goes after Skip this one and Remove", async () => {
    const g = section
      .getByRole("group")
      .filter({ has: page.getByRole("button", { name: "Skip this one" }) })
      .first();
    const skip = g.getByRole("button", { name: "Skip this one" });
    await roomFor(6);
    const heldBefore = w.throttledMs;
    await skip.focus();
    await page.keyboard.press("Enter");
    await w.settle();
    const afterSkip = await activeLabel();

    // A top-five favourite's Remove: focus goes to the next favourite's Remove, else the heading.
    await roomFor(6);
    const favouriteRemove = section.getByRole("button", { name: /^Remove (?!your answer)/ }).first();
    await favouriteRemove.focus();
    await page.keyboard.press("Enter");
    await w.settle();
    const afterFavouriteRemove = await activeLabel();

    // A shelf answer's Remove: focus goes to the reopened shelf's search box.
    let afterShelfRemove = "no answered shelf";
    const shelfRemove = section.getByRole("button", { name: /^Remove your answer/ }).first();
    if (await shelfRemove.count()) {
      await roomFor(6);
      await shelfRemove.focus();
      await page.keyboard.press("Enter");
      await w.settle();
      afterShelfRemove = await activeLabel();
    }
    const heldMs = w.throttledMs - heldBefore;
    log.notes.push({ focusAfterSkip: afterSkip, focusAfterFavouriteRemove: afterFavouriteRemove, focusAfterShelfRemove: afterShelfRemove, readsHeldByTheWalkerMs: heldMs });
    // Finding 4: none may fall back to <body>. After Skip the next open shelf's first control (its
    // search box), else the Show skipped shelves toggle.
    for (const [what, label] of Object.entries({ "Skip this one": afterSkip, "a favourite's Remove": afterFavouriteRemove, "a shelf's Remove": afterShelfRemove }))
      if (/^body/.test(label) || label === "none") throw new Error(`focus after ${what} is ${label} (reads held by the walker: ${heldMs} ms)`);
    if (!/^button\[Remove /.test(afterFavouriteRemove) && !/^h2/.test(afterFavouriteRemove))
      throw new Error(`focus after a favourite's Remove is ${afterFavouriteRemove}, expected the next favourite's Remove or the heading`);
    // The reopened shelf's search box, or (when the shelf is not among the three on offer) the
    // Change button of a neighbouring answered shelf.
    if (afterShelfRemove !== "no answered shelf" && !/^input/.test(afterShelfRemove) && !/^button\[Change /.test(afterShelfRemove))
      throw new Error(`focus after a shelf's Remove is ${afterShelfRemove}, expected the reopened shelf's search box`);
    return { afterSkip, afterFavouriteRemove, afterShelfRemove, readsHeldByTheWalkerMs: heldMs };
  });

  await step("copy: no banned wording anywhere in what was shown", async () => {
    const hits = {};
    for (const [label, text] of Object.entries(log.copy)) {
      const cleaned = text.replace("Games your history points at", "").replace(HOSTILE, "").replace(LONG, "");
      const matched = BANNED.filter((re) => re.test(cleaned)).map(String);
      if (matched.length) hits[label] = matched;
    }
    if (Object.keys(hits).length) throw new Error(JSON.stringify(hits));
    return `${Object.keys(log.copy).length} reads clean`;
  });

  // The limit itself: what a person sees when the favourites reads run out.
  await step("rate limit: the page when the favourites reads are refused (429)", async () => {
    section = await openDna(w);
    w.throttle = false;
    await page.waitForTimeout(WINDOW_MS + 1500); // let the one-minute window roll over
    const burn = await page.evaluate(async (api) => {
      const me = await (await fetch(`${api}/me`, { credentials: "include" })).json();
      const headers = { "X-Account-Incarnation": me.account_incarnation };
      const out = [];
      // All 30 reads the minute allows, so the one read a shelf Skip now makes is the 31st.
      for (let i = 0; i < 30; i += 1) {
        const r = await fetch(`${api}/favourites`, { credentials: "include", headers });
        out.push(r.status);
      }
      return out;
    }, API);
    const g = section.getByRole("group").filter({ has: page.getByRole("button", { name: "Skip this one" }) }).first();
    const prompt = await g.locator("h4").innerText();
    await g.getByRole("button", { name: "Skip this one" }).click();
    await w.settle(600);
    const status = await statusTexts(section);
    const alerts = await section.getByRole("alert").allInnerTexts();
    await shot(w, "70-rate-limited-reload", section);
    const tryAgain = section.getByRole("button", { name: "Try again", exact: true });
    const sawBanner = (await tryAgain.count()) > 0;
    // Wait out the window, then recover with the button the page offers.
    await page.waitForTimeout(WINDOW_MS + 1500);
    let recovered = false;
    if (sawBanner) {
      await tryAgain.click();
      await w.settle(600);
      recovered = (await section.getByText("Favourites could not be loaded.").count()) === 0;
      await shot(w, "71-rate-limit-recovered", section);
    }
    w.throttle = true;
    log.notes.push({ rateLimit: { burnStatuses: [...new Set(burn)], skippedShelf: prompt, status, alerts, sawBanner, recovered } });
    return { burnStatuses: [...new Set(burn)], status, alerts, sawBanner, recovered };
  });

  log.notes.push({ readThrottleWaitedMs: w.throttledMs });
  await w.context.close();
}

// ---------------------------------------------------------------- the empty-history account

async function emptyWalk(browser, request) {
  await control(request, "reset", { scenario: "empty", hold_achievements: false });
  const w = await newWalker(browser, { width: 1280, height: 900 });
  const { page } = w;
  await login(page);
  const proof = await waitForSync(request, { expectProfile: false });
  log.notes.push({
    emptyAccount: { jobs: proof.workflow.A.jobs.map((j) => j.status), profiles: proof.workflow.A.profile_count, owned: proof.workflow.A.owned_count },
  });
  const base = await runCount(request);
  let section;

  await step("empty: the section with no history", async () => {
    section = await openDna(w);
    await shot(w, "50-empty-no-history", section);
    const text = await section.innerText();
    log.copy.empty = text;
    // Finding 1 of the first walk: a synced account with zero games has a profile snapshot, so
    // `has_history` stayed true and the no-history line (spec 7.5) never showed. Fixed: the flag
    // now says whether the history pool is empty before declared and passed games are removed.
    const noHistoryLine = text.includes(
      "Hyperion has no play history to guess from yet. Search for a game instead.",
    );
    const search = await section.getByRole("searchbox", { name: "Search the catalog", exact: true }).count();
    if (!search) throw new Error("standalone search missing");
    if (!noHistoryLine) throw new Error("the no-history line is not shown for an account with no history");
    return {
      noHistoryLine,
      searchShown: true,
      shelvesShown: (await section.getByText("Hall of fame").count()) > 0,
    };
  });

  await step("empty: search and add the first favourite", async () => {
    const from = w.net.length;
    const input = section.getByRole("searchbox", { name: "Search the catalog", exact: true });
    await input.fill("Tidebound");
    await input.press("Enter");
    await w.settle();
    await shot(w, "51-empty-search-results", section);
    await section.getByRole("button", { name: "Choose Tidebound II", exact: true }).click();
    await w.settle();
    const top = await topFiveNames(section);
    const status = await statusTexts(section);
    await shot(w, "52-empty-first-favourite", section);
    netCheck(w, "empty add", from);
    return { top, status, shelvesShown: (await section.getByText("Hall of fame").count()) > 0 };
  });

  await step("empty: a second favourite brings the first pair", async () => {
    const from = w.net.length;
    const input = section.getByRole("searchbox", { name: "Search the catalog", exact: true });
    await input.fill("Skyward");
    await input.press("Enter");
    await w.settle();
    await section.getByRole("button", { name: "Choose Skyward Blades", exact: true }).click();
    await w.settle();
    await shot(w, "53-empty-two-favourites", section);
    netCheck(w, "empty second", from);
    const pairs = await section.getByRole("button", { name: "Skip for now" }).count();
    return { duelsShown: pairs > 0 };
  });

  await step("empty: no run started", async () => {
    const now = await runCount(request);
    if (now !== base) throw new Error(`runs ${base} -> ${now}`);
    return { runs: now };
  });
  await w.context.close();
}

// ---------------------------------------------------------------- 375 px

async function mobileWalk(browser, request) {
  const w = await standardSetup(browser, request, { width: 375, height: 812 }, 2);
  const { page } = w;
  let section;

  await step("375px: opener with guesses", async () => {
    section = await openDna(w);
    await section.getByRole("heading", { name: "Games your history points at" }).waitFor();
    await shot(w, "60-mobile-opener", section);
    return overflow(w, "mobile opener");
  });

  await step("375px: swap search with results", async () => {
    const [target] = await guessLabels(section);
    await clickGuess(section, "Swap in another", target);
    const input = section.getByRole("searchbox", { name: "Search the catalog", exact: true });
    await input.fill("Lantern");
    await input.press("Enter");
    await w.settle();
    await shot(w, "61-mobile-search-results", section);
    return overflow(w, "mobile search");
  });

  await step("375px: favourites list with the long and hostile titles", async () => {
    for (const id of [10006, 10018, 10001, 10002]) {
      const result = await privateApi(page, `/favourites/declared/top_five/${id}`, "PUT");
      if (result.status !== 200) throw new Error(`declare ${id}: ${result.status}`);
    }
    section = await openDna(w);
    await shot(w, "62-mobile-favourites-list", section);
    return overflow(w, "mobile list");
  });

  await step("375px: hall of fame, answered, skipped and open", async () => {
    await privateApi(page, "/favourites/declared/comfort/10005", "PUT");
    await privateApi(page, "/favourites/declared/story/10006", "PUT");
    await privateApi(page, "/favourites/shelf-skips/made_me_a_gamer", "PUT");
    section = await openDna(w);
    const root = section
      .locator("div.space-y-4")
      .filter({ has: page.getByRole("heading", { name: "Hall of fame", level: 3 }) })
      .first();
    await shot(w, "63-mobile-shelves", root);
    await section.getByRole("button", { name: "Show skipped shelves", exact: true }).click();
    await w.settle(150);
    await shot(w, "64-mobile-shelves-skipped-shown", root);
    return overflow(w, "mobile shelves");
  });

  await step("375px: pairs", async () => {
    // `has` is matched inside each candidate, so it must not be scoped to the section again.
    const duelsHeading = page.getByRole("heading", { name: "Which meant more to you?", level: 3 });
    await duelsHeading.waitFor({ timeout: 10000 });
    const root = section
      .locator("div.space-y-3")
      .filter({ has: duelsHeading })
      .last();
    await shot(w, "65-mobile-pairs", root);
    return overflow(w, "mobile pairs");
  });

  await step("375px: tap a pair, nomination card and shelf choices", async () => {
    // Build a nomination through the API: an undeclared shortlist game chosen over two others.
    const duels = await privateApi(page, "/favourites/duels");
    const favs = await privateApi(page, "/favourites");
    const declared = new Set(
      favs.body.favourites.filter((f) => f.prompt_keys.includes("top_five")).map((f) => f.app_id),
    );
    const pairs = duels.body.pairs;
    const outsiders = pairs.flatMap((p) => [p.low, p.high]).filter((id) => !declared.has(id));
    const target = outsiders[0];
    const rounds = pairs.filter((p) => p.low === target || p.high === target).slice(0, 2);
    for (const p of rounds)
      await privateApi(page, `/favourites/duels/${p.low}/${p.high}`, "PUT", {
        choice: p.low === target ? "low" : "high",
      });
    section = await openDna(w);
    const card = section.getByText(/Put it on a shelf\?/);
    const shown = await card.count();
    if (shown) {
      const cardGroup = section.getByRole("group").filter({ has: page.getByText(/Put it on a shelf\?/) });
      await cardGroup.scrollIntoViewIfNeeded();
      await shot(w, "66-mobile-nomination-card", cardGroup);
      await cardGroup.getByRole("button", { name: "Choose a shelf", exact: true }).click();
      await shot(w, "67-mobile-nomination-shelves", cardGroup);
    }
    const first = section.getByRole("group").filter({ has: page.getByRole("button", { name: "Skip for now" }) }).first();
    if (await first.count()) {
      const buttons = await first.getByRole("button").allInnerTexts();
      log.notes.push({ mobilePairButtons: buttons });
      await first.getByRole("button").first().click();
      await w.settle();
      await shot(w, "68-mobile-after-answer", section);
    }
    const base = w.baseRuns;
    const now = await runCount(request);
    if (now !== base) throw new Error(`runs ${base} -> ${now}`);
    if (!shown) throw new Error("nomination card not shown at 375");
    return overflow(w, "mobile nomination");
  });

  await step("375px: keyboard focus ring on a mobile-width control", async () => {
    const yes = section.getByRole("button", { name: /^Yes, a favourite: / }).first();
    if (await yes.count()) {
      // A scripted focus() after a click does not count as keyboard focus; Shift+Tab then Tab does.
      await yes.focus();
      await page.keyboard.press("Shift+Tab");
      await page.keyboard.press("Tab");
      await shotAround(page, "69-mobile-focus-ring", yes, 24);
    }
    return "captured";
  });

  await w.context.close();
}

// ---------------------------------------------------------------- quick pair answers

// Finding 3: how many pair answers in a row, as fast as a person can click, before the favourites
// reads (30 a minute per account, shared by all four lists) are refused. Measured, not computed:
// the throttle is off, the minute is allowed to roll over first, and every API response is
// counted. The backend limit is untouched.
async function rateWalk(browser, request) {
  const w = await standardSetup(browser, request, { width: 1280, height: 900 });
  const { page } = w;
  const responses = [];
  page.on("response", (r) => {
    const u = new URL(r.url());
    if (u.port !== "18000") return;
    responses.push({ method: r.request().method(), path: u.pathname, status: r.status() });
  });
  const isRead = (r) => r.method === "GET" && READ_PATHS.has(r.path);
  const isAnswer = (r) => r.method === "PUT" && r.path.startsWith("/favourites/duels/");

  await step("rate: quick pair answers before the first 429", async () => {
    for (const id of [10006, 10018, 10001, 10002, 10003]) {
      const result = await privateApi(page, `/favourites/declared/top_five/${id}`, "PUT");
      if (result.status !== 200) throw new Error(`declare ${id}: ${result.status}`);
    }
    await page.waitForTimeout(WINDOW_MS + 1500); // let every earlier read leave the minute
    w.throttle = false;
    responses.length = 0;
    const from = w.net.length;
    const section = await openDna(w);
    const pairGroups = () =>
      section.getByRole("group").filter({ has: page.getByRole("button", { name: "Skip for now" }) });
    const loadReads = responses.filter(isRead).length;

    let stoppedBecause = "guard";
    for (let guard = 0; guard < 80; guard += 1) {
      if (responses.some((r) => r.status === 429)) {
        stoppedBecause = "a read was refused (429)";
        break;
      }
      if (await pairGroups().count()) {
        await pairGroups().first().getByRole("button").first().click();
      } else {
        const more = section.getByRole("button", { name: "Three more", exact: true });
        if (!(await more.count())) {
          stoppedBecause = "no pair and no Three more left";
          break;
        }
        await more.click(); // a client-side dose: sends nothing
      }
      await w.settle(120);
    }
    await w.settle(400);

    const firstRefused = responses.findIndex((r) => r.status === 429);
    const upTo = firstRefused < 0 ? responses : responses.slice(0, firstRefused);
    const answersOk = (list) => list.filter((r) => isAnswer(r) && r.status === 200).length;
    const readsPerAnswer = [];
    for (const r of responses) {
      if (isAnswer(r) && r.status === 200) readsPerAnswer.push(0);
      else if (isRead(r) && readsPerAnswer.length) readsPerAnswer[readsPerAnswer.length - 1] += 1;
    }
    const banner = await section.getByRole("button", { name: "Try again", exact: true }).count();
    await shot(w, "72-quick-answers-429", section);
    netCheck(w, "quick pair answers", from);
    const result = {
      loadReads,
      answersMade: answersOk(responses),
      answersUpToFirst429: answersOk(upTo),
      refusedPath: firstRefused < 0 ? null : responses[firstRefused].path,
      readsAnsweredBeforeRefusal: upTo.filter((r) => isRead(r) && r.status === 200).length,
      readsPerAnswer,
      stoppedBecause,
      tryAgainBanner: banner > 0,
    };
    log.notes.push({ quickAnswers: result });
    if (firstRefused < 0) throw new Error(`no 429 within ${result.answersMade} answers: ${stoppedBecause}`);
    w.throttle = true;
    return result;
  });

  await w.context.close();
}

// ---------------------------------------------------------------- entry

const browser = await chromium.launch();
const request = await pwRequest.newContext();
try {
  if (["all", "main"].includes(phaseArg)) await mainWalk(browser, request);
  if (["all", "empty"].includes(phaseArg)) await emptyWalk(browser, request);
  if (["all", "mobile"].includes(phaseArg)) await mobileWalk(browser, request);
  if (["all", "rate"].includes(phaseArg)) await rateWalk(browser, request);
} finally {
  log.shots = shots;
  log.consoleErrors = [...new Set(log.consoleErrors)];
  writeFileSync(resolve(here, `walk-log${phaseArg === "all" ? "" : `-${phaseArg}`}.json`), `${JSON.stringify(log, null, 2)}\n`);
  await request.dispose();
  await browser.close();
}
const failed = log.steps.filter((s) => !s.ok);
console.log(`\n${log.steps.length - failed.length} passed, ${failed.length} failed`);
