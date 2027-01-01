const assert = require("node:assert/strict");
const { once } = require("node:events");
const { spawn } = require("node:child_process");
const { readFile } = require("node:fs/promises");
const path = require("node:path");
const { after, before, test } = require("node:test");
const { chromium } = require("playwright");

const root = path.resolve(__dirname, "../..");
const python = process.env.PYTHON || "python3";
let browser;
let server;
let base;

before(async () => {
  server = spawn(python, ["-m", "mathloom.workbench", "--port", "0"], {
    cwd: root, stdio: ["ignore", "pipe", "pipe"],
  });
  let errors = "";
  server.stderr.on("data", (chunk) => { errors += chunk; });
  base = await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`Local server did not start. ${errors}`)), 10_000);
    server.stdout.on("data", (chunk) => {
      const match = chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+/);
      if (match) {
        clearTimeout(timer);
        resolve(match[0]);
      }
    });
    server.once("error", (error) => {
      clearTimeout(timer);
      reject(error);
    });
    server.once("exit", (code) => {
      clearTimeout(timer);
      reject(new Error(`Local server exited with ${code}. ${errors}`));
    });
  });
  const executablePath = process.env.CHROMIUM_PATH;
  browser = await chromium.launch({ executablePath });
});

after(async () => {
  await browser?.close();
  if (server?.pid && server.exitCode === null && server.signalCode === null) {
    const exited = once(server, "exit");
    server.kill();
    await exited;
  }
});

async function pageFor(t, viewport, mobile = false) {
  const page = await browser.newPage({ viewport, isMobile: mobile, hasTouch: mobile });
  page.setDefaultTimeout(8_000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  t.after(async () => {
    await page.context().close();
    assert.deepEqual(errors, [], "uncaught browser errors");
  });
  await page.goto(base);
  await exactResult(page, "4");
  return page;
}

async function exactResult(page, expected) {
  await page.waitForFunction((value) => {
    const result = document.querySelector("#result");
    const state = document.querySelector("#run-state");
    return result?.textContent === value && state?.dataset.kind === "success" && result.dataset.stale === "false";
  }, expected);
}

function card(page, id) {
  return page.locator(`.node-card[data-id="${id}"]`);
}

async function wireWithKeyboard(page, from, to, port) {
  await card(page, from).locator('[data-port="output"]').press("Space");
  await card(page, to).locator(`[data-port="input:${port}"]`).press("Space");
}

test("desktop examples use exact kernel values and sampled plots", async (t) => {
  const page = await pageFor(t, { width: 1440, height: 990 });
  await page.locator("#input-x").fill("3");
  await exactResult(page, "11/2");
  await page.locator("#plot-area svg .plot-curve").waitFor();
  await page.locator("#plot-table summary").click();
  assert.ok(await page.locator("#plot-table-content tbody tr").count() > 10);
  await page.locator("#inspect-tab").click();
  const whole = page.locator("#contracts .contract-row").filter({ hasText: "Whole diagram" });
  const slice = page.locator("#contracts .contract-row").filter({ hasText: "Plot slice" });
  await whole.getByText("Affine · refuted", { exact: true }).waitFor();
  await slice.getByText("Affine · proved", { exact: true }).waitFor();
  assert.match(await slice.textContent(), /Fixed inputs.*3\/2/);
  await page.locator("#explore-tab").click();

  await page.locator("#example-select").selectOption("parabola");
  await exactResult(page, "2");
  await page.locator("#input-c").fill("1/2");
  await exactResult(page, "9/2");
  const response = await page.request.get(`${base}/api/v1/bootstrap`);
  const bootstrap = await response.json();
  const parabola = bootstrap.examples.find(({ id }) => id === "parabola");
  const kernel = await page.request.post(`${base}/api/v1/run`, {
    data: { version: 1, document: parabola.document, inputs: { ...parabola.inputs, c: "1/2" } },
  });
  assert.equal((await kernel.json()).output, await page.locator("#result").textContent());
});

test("keyboard construction, explicit conversion, history, and v2 file round trip", async (t) => {
  const page = await pageFor(t, { width: 1440, height: 990 });
  await page.locator("#example-select").selectOption("blank");
  await exactResult(page, "2");
  await page.getByRole("button", { name: "Add Formula", exact: true }).press("Enter");
  await page.locator("#formula-expression").fill("3*x + 1");
  await page.locator("#formula-inputs").fill("x");
  await page.getByRole("dialog").getByRole("button", { name: "Add formula", exact: true }).press("Enter");
  await card(page, "formula").waitFor();
  await wireWithKeyboard(page, "x", "formula", "x");
  await page.locator("#selection").getByRole("button", { name: "Use as result", exact: true }).press("Enter");
  await exactResult(page, "7");

  await page.getByRole("button", { name: "Add Whole number", exact: true }).press("Enter");
  await exactResult(page, "7");
  await page.locator("#input-n").fill("4");
  await exactResult(page, "7");
  await wireWithKeyboard(page, "n", "formula", "x");
  assert.match(await page.locator("#notice").textContent(), /needs .*rational/i);
  assert.equal(await page.locator("#result").textContent(), "7");
  await page.locator("#notice").getByRole("button", { name: /Insert Natural/ }).press("Enter");
  await exactResult(page, "13");
  await page.locator("#undo").press("Enter");
  await exactResult(page, "7");
  await page.locator("#redo").press("Enter");
  await exactResult(page, "13");

  await card(page, "formula").locator(".node-title").press("Enter");
  await page.locator("#selection").getByRole("button", { name: "Edit formula" }).press("Enter");
  await page.locator("#formula-expression").fill("3*x + 2");
  await page.getByRole("dialog").getByRole("button", { name: "Apply formula" }).press("Enter");
  await exactResult(page, "14");
  await page.locator("#undo").press("Enter");
  await exactResult(page, "13");

  const downloadReady = page.waitForEvent("download");
  await page.locator("#save").click();
  const download = await downloadReady;
  const saved = await readFile(await download.path());
  const artifact = JSON.parse(saved.toString());
  assert.equal(artifact.document.schema, 2);
  assert.equal(artifact.document.nodes.find(({ id }) => id === "formula").wires.x, "nat_to_q");
  await page.locator("#example-select").selectOption("line");
  await exactResult(page, "4");
  await page.locator("#open-file").setInputFiles({ name: "line.mathloom.json", mimeType: "application/json", buffer: saved });
  await exactResult(page, "13");
  const duplicate = Buffer.from(saved.toString().replace(/"version":\s*1/, '"version":1,"version":1'));
  await page.locator("#open-file").setInputFiles({ name: "duplicate.json", mimeType: "application/json", buffer: duplicate });
  await page.locator("#notice").getByText(/duplicate/i).waitFor();
  await exactResult(page, "13");
  await page.reload();
  await exactResult(page, "13");

  const special = Buffer.from('{"schema":2,"primitive_set":"mathloom.core.v1",'
    + '"inputs":{"__proto__":"Int","constructor":"Q","toString":"Q"},"nodes":[],"output":"__proto__"}');
  await page.locator("#open-file").setInputFiles({ name: "exact-integer.json", mimeType: "application/json", buffer: special });
  await page.locator("#input-__proto__").fill("9007199254740993");
  await exactResult(page, "9007199254740993");
});

test("390px touch layout exposes Collatz carry, frame, and counterexample evidence", async (t) => {
  const page = await pageFor(t, { width: 390, height: 844 }, true);
  await page.locator("#example-select").selectOption("collatz");
  await exactResult(page, "1");
  await page.locator("#plot-quick-slider").press("ArrowLeft");
  await exactResult(page, "5");
  assert.equal(await page.locator("#input-k").inputValue(), "4");
  await page.locator("#trace-next").tap();
  assert.match(await page.locator("#plot-area").textContent(), /Carry 1 · state 11/);

  await page.locator("#inspect-tab").tap();
  const observatory = page.locator("#observatory");
  const strict = observatory.locator('[data-watch-id="trace.strict_descent"]');
  await strict.getByRole("heading", { name: "First counterexample" }).waitFor();
  assert.match(await strict.textContent(), /Did not hold.*trace\.transition@1.*7.*11/s);
  const parity = observatory.locator('[data-watch-id="trace.parity_residue"]');
  await parity.getByText("Scope and frame", { exact: true }).tap();
  assert.match(await parity.textContent(), /Verified \(finite\).*observed finite run only.*many-to-one/s);
  await page.locator("#event-source").selectOption("trace.transition");
  const timeline = observatory.locator(".event-detail").filter({ has: page.getByRole("heading", { name: "Event timeline" }) });
  assert.match(await timeline.textContent(), /trace\.transition@1.*execution.*7.*11.*parity_residue.*1.*2/s);

  await observatory.getByText("Configure watches", { exact: true }).tap();
  await page.locator("#watch-source").selectOption("trace.state");
  await page.locator("#watch-frame").selectOption("mod3");
  await page.locator("#watch-predicate").selectOption("nonzero");
  await page.locator("#watch-quantifier").selectOption("terminal");
  await page.locator("#watch-origin").selectOption("execution");
  await observatory.getByRole("button", { name: "Add watch", exact: true }).tap();
  const authored = observatory.locator('[data-watch-id="watch_1"]');
  await authored.getByText("Verified (finite)", { exact: true }).waitFor();
  assert.match(await authored.textContent(), /terminal.*observed finite run only.*mod3/s);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);

  await page.locator("#mobile-blocks").tap();
  await page.locator("#palette-search").fill("multiply");
  await page.getByRole("button", { name: "Add Multiply", exact: true }).tap();
  await card(page, "mul").waitFor();
});

test("unsampled pole uses exact points instead of a misleading connected curve", async (t) => {
  const page = await pageFor(t, { width: 1440, height: 990 });
  await page.locator("#example-select").selectOption("blank");
  await exactResult(page, "2");
  await page.getByRole("button", { name: "Add Formula", exact: true }).press("Enter");
  await page.locator("#formula-expression").fill("1/(x-1/3)");
  await page.locator("#formula-inputs").fill("x");
  await page.getByRole("dialog").getByRole("button", { name: "Add formula", exact: true }).press("Enter");
  await card(page, "formula").waitFor();
  await wireWithKeyboard(page, "x", "formula", "x");
  await page.locator("#selection").getByRole("button", { name: "Use as result", exact: true }).press("Enter");
  await exactResult(page, "3/5");
  await page.locator("#plot-area svg .plot-sample").first().waitFor();
  assert.equal(await page.locator("#plot-area svg .plot-curve").count(), 0);
  assert.match(await page.locator("#plot-description").textContent(), /continuity/i);
});
