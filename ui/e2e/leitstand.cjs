// Browser test of the control room (phase 4, criteria H4.1 and H4.2).
//
//   node ui/e2e/leitstand.cjs <python> [screenshot-dir]
//
// Starts `tally serve --wiedergabe` twice (recorded model answers, no language model needed) and drives a
// real headless browser. Prints one JSON line with what it saw; exits non-zero on the first failed step.
const { spawn } = require("node:child_process");
const { chromium } = require("playwright");

const python = process.argv[2] || "python3";
const shots = process.argv[3] || null;
const GOAL = "Halle 2 bis heute Abend leer räumen";
const RISKY = "K6 ausschleusen.";

function startServer(port) {
  const child = spawn(python, ["-m", "tally.cli", "serve", "--wiedergabe", "--port", String(port)], {
    stdio: ["ignore", "pipe", "pipe"],
  });
  const ready = new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("server did not start within 20 s")), 20000);
    child.stdout.on("data", (chunk) => {
      if (String(chunk).includes("Tally Leitstand:")) {
        clearTimeout(timer);
        resolve();
      }
    });
    child.on("exit", (code) => reject(new Error(`server exited early with code ${code}`)));
  });
  return { child, ready };
}

async function open(browser, port, foreign) {
  const origin = `http://127.0.0.1:${port}`;
  const page = await browser.newPage({ viewport: { width: 1500, height: 950 } });
  page.on("request", (request) => {
    if (!request.url().startsWith(origin + "/")) foreign.push(request.url());
  });
  page.on("pageerror", (error) => foreign.push(`pageerror: ${error.message}`));
  await page.goto(origin + "/");
  await page.waitForSelector('[data-testid="karte"]');
  return page;
}

async function typeGoal(page, text) {
  await page.fill('[data-testid="ziel-eingabe"]', text);
  await page.click('[data-testid="ziel-senden"]');
}

(async () => {
  const result = { steps: [], foreignRequests: [] };
  const servers = [];
  const browser = await chromium.launch();
  try {
    // ---- session 1: map, goal in plain language, breakdown, logbook
    const first = startServer(8771);
    servers.push(first.child);
    await first.ready;
    let page = await open(browser, 8771, result.foreignRequests);
    await page.getByRole("button", { name: "Pause" }).click();
    result.robots = await page.locator('[data-testid^="robot-"]').count();
    result.humans = await page.locator('[data-testid^="human-"]').count();
    if (result.robots !== 5 || result.humans !== 2) throw new Error(`map shows ${result.robots} robots, ${result.humans} people`);
    result.steps.push("map shows 5 robots and 2 people");

    await typeGoal(page, GOAL);
    await page.waitForFunction(() => document.querySelectorAll('[data-testid="aufgabe"]').length === 9, null, { timeout: 15000 });
    result.tasks = await page.locator('[data-testid="aufgabe"]').count();
    const goalEntry = await page.locator('[data-testid="logbuch"] li[data-kind="Ziel"]').first().innerText();
    if (!goalEntry.includes(GOAL) || !goalEntry.includes("weil")) throw new Error(`goal entry is wrong: ${goalEntry}`);
    result.steps.push("goal typed in plain language became 9 tasks, logged with a reason");

    await page.getByRole("button", { name: "20×" }).click();
    await page.waitForFunction(() => document.querySelectorAll('[data-testid="aufgabe"][data-status="zugeteilt"]').length >= 3, null, { timeout: 15000 });
    await page.click('[data-testid="ausfall-atlas-2"]');
    await page.waitForSelector('[data-testid="logbuch"] li[data-kind="Ausfall"]', { timeout: 20000 });
    result.ausfall = await page.locator('[data-testid="logbuch"] li[data-kind="Ausfall"] .satz').first().innerText();
    if (!result.ausfall.includes("Atlas 2") || !result.ausfall.includes("weil")) throw new Error(`breakdown entry is wrong: ${result.ausfall}`);
    await page.waitForSelector('[data-testid="robot-atlas-2"][data-status="ausgefallen"]', { timeout: 5000 });
    result.steps.push("triggered breakdown appears in the logbook with a reason and on the map");
    if (shots) await page.screenshot({ path: `${shots}/leitstand-ausfall.png` });
    await page.close();
    first.child.kill();

    // ---- session 2: a risky goal waits for permission
    const second = startServer(8772);
    servers.push(second.child);
    await second.ready;
    page = await open(browser, 8772, result.foreignRequests);
    await page.getByRole("button", { name: "Pause" }).click();
    await typeGoal(page, RISKY);
    await page.waitForSelector('[data-testid="anfrage-E1"]', { timeout: 15000 });
    result.anfrage = await page.locator('[data-testid="anfrage-E1"]').innerText();
    if (!result.anfrage.includes("K6 nach Schleuse bringen") || !result.anfrage.includes("nicht umkehrbar")) throw new Error(`permission card is wrong: ${result.anfrage}`);
    const waiting = await page.locator('[data-testid="aufgabe"][data-status="wartet auf Erlaubnis"]').count();
    if (waiting !== 1) throw new Error(`expected 1 waiting task, saw ${waiting}`);
    if (shots) await page.screenshot({ path: `${shots}/leitstand-erlaubnis.png` });
    await page.getByRole("button", { name: "Erlauben" }).click();
    await page.waitForSelector('[data-testid="anfrage-E1"]', { state: "detached", timeout: 10000 });
    await page.waitForSelector('[data-testid="logbuch"] li[data-kind="Erlaubnis"]', { timeout: 10000 });
    result.steps.push("permission request appeared and disappeared after 'Erlauben'");
    await page.close();

    if (result.foreignRequests.length > 0) throw new Error(`requests to other addresses: ${result.foreignRequests.join(", ")}`);
    result.steps.push("no request left the machine");
    result.ok = true;
  } catch (error) {
    result.ok = false;
    result.error = String(error && error.message ? error.message : error);
  } finally {
    await browser.close();
    for (const child of servers) child.kill();
  }
  console.log(JSON.stringify(result));
  process.exit(result.ok ? 0 : 1);
})();
