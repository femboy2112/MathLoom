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

async function downloadedFile(page, action) {
  const event = page.waitForEvent("download");
  await action();
  return readFile(await (await event).path());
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

test("WEFT keyboard construction, group, distinct bindings, version, and portable reuse", async (t) => {
  const page = await pageFor(t, { width: 1440, height: 990 });
  const selection = page.locator("#selection");
  await page.locator("#example-select").selectOption("blank");
  await exactResult(page, "2");
  for (const [id, value] of [["x_2", "3/2"], ["x_3", "1"], ["x_4", "5"]]) {
    await page.getByRole("button", { name: "Add Number", exact: true }).press("Enter");
    await page.locator(`#input-${id}`).fill(value);
  }
  await page.getByRole("button", { name: "Add Multiply", exact: true }).press("Enter");
  await page.getByRole("button", { name: "Add Add", exact: true }).press("Enter");
  await wireWithKeyboard(page, "x_2", "mul", "a");
  await wireWithKeyboard(page, "x", "mul", "b");
  await wireWithKeyboard(page, "mul", "add", "a");
  await wireWithKeyboard(page, "x_3", "add", "b");
  await selection.getByRole("button", { name: "Use as result", exact: true }).press("Enter");
  await exactResult(page, "4");

  await page.locator("#group-mode").press("Enter");
  await card(page, "mul").locator(".node-title").press("Enter");
  await card(page, "add").locator(".node-title").press("Enter");
  await page.locator("#group-selected").press("Enter");
  await page.locator("#group-name").fill("Scale and shift");
  await page.getByRole("dialog").getByRole("button", { name: "Create box" }).press("Enter");
  await card(page, "scale_and_shift").locator('[data-port="output:add"]').waitFor();
  await exactResult(page, "4");
  await page.getByText("View mapped operation paths", { exact: true }).click();
  await page.getByText("mul → scale_and_shift/mul", { exact: true }).waitFor();
  const bundle = await downloadedFile(page, () => selection.getByRole("button", { name: "Export box" }).click());
  assert.equal(JSON.parse(bundle).root.id, "scale_and_shift");
  await selection.getByRole("button", { name: "Keep in library" }).press("Enter");
  await page.getByRole("button", { name: "Add Scale and shift", exact: true }).press("Enter");
  await card(page, "scale_and_shift_2").waitFor();
  await wireWithKeyboard(page, "x_4", "scale_and_shift_2", "x");
  await wireWithKeyboard(page, "x_2", "scale_and_shift_2", "x_2");
  await wireWithKeyboard(page, "x_3", "scale_and_shift_2", "x_3");
  await exactResult(page, "4");
  assert.equal(await card(page, "scale_and_shift_2").locator(".module-exact-value").textContent(), "17/2");

  await card(page, "scale_and_shift").locator(".node-title").press("Enter");
  await selection.getByRole("button", { name: "Enter box" }).press("Enter");
  await page.locator("#box-path").getByRole("button", { name: "Workspace" }).waitFor();
  await card(page, "add").locator(".node-title").press("Enter");
  await selection.getByRole("button", { name: "Revise operation" }).press("Enter");
  await page.locator("#formula-expression").fill("a+b+1");
  await page.getByRole("dialog").getByRole("button", { name: "Publish new version" }).press("Enter");
  await exactResult(page, "5");
  await page.locator("#box-path").getByRole("button", { name: "Workspace" }).press("Enter");
  assert.equal(await card(page, "scale_and_shift_2").locator(".module-exact-value").textContent(), "17/2");

  const saved = await downloadedFile(page, () => page.locator("#save").click());
  const artifact = JSON.parse(saved);
  assert.equal(artifact.document.schema, 3);
  assert.deepEqual(artifact.document.nodes.map((node) => [node.module.version, node.wires.x]), [[2, "x"], [1, "x_4"]]);
  await page.locator("#example-select").selectOption("blank");
  await exactResult(page, "2");
  await page.locator("#open-box-file").setInputFiles({ name: "scale.mathloom-box.json", mimeType: "application/json", buffer: bundle });
  await page.locator("#notice").getByText(/Imported.*Scale and shift/i).waitFor();
  await page.locator("#open-file").setInputFiles({ name: "grouped.mathloom.json", mimeType: "application/json", buffer: saved });
  await exactResult(page, "5");
  await page.reload();
  await exactResult(page, "5");
  await card(page, "scale_and_shift").locator(".node-title").press("Enter");
  await selection.getByRole("button", { name: "Ungroup box" }).press("Enter");
  await card(page, "mul").waitFor();
  await exactResult(page, "5");
});

test("WEFT 390px touch flow inspects nested carry events and recovers from an invalid prefix", async (t) => {
  const page = await pageFor(t, { width: 390, height: 844 }, true);
  await page.locator("#example-select").selectOption("carry_box");
  await page.locator("#result").getByText(/last_state.*1/).waitFor();
  await card(page, "window").locator(".node-title").tap();
  await page.locator("#selection").getByRole("button", { name: "Enter box" }).tap();
  await card(page, "replay").locator(".node-title").tap();
  await page.locator("#selection").getByRole("button", { name: "Enter box" }).tap();
  await card(page, "trace").waitFor();
  await page.locator("#box-path").getByRole("button", { name: "Workspace" }).tap();
  await page.locator("#inspect-tab").tap();
  const observatory = page.locator("#observatory");
  await page.locator("#event-source").selectOption("window/replay/trace.transition");
  const timeline = observatory.locator(".event-detail").filter({has: page.getByRole("heading", {name: "Event timeline"})});
  assert.match(await timeline.textContent(), /window\/replay\/trace\.transition@1.*execution.*7.*11/s);
  const strict = observatory.locator(".finding").filter({hasText: "Strict descent"}).first();
  await strict.getByRole("heading", {name: "First counterexample"}).waitFor();
  assert.match(await strict.textContent(), /window\/replay\/trace\.transition@1.*7.*11/s);
  const residue = observatory.locator(".finding").filter({hasText: "Carry parity and landing residue"}).first();
  await residue.getByText("Scope and frame", {exact: true}).tap();
  assert.match(await residue.textContent(), /Verified \(finite\).*many-to-one/s);

  await page.locator("#explore-tab").tap();
  await page.locator("#input-a").fill('["1","2","2","3","4"]');
  await page.locator("#run-state").getByText("Undefined", {exact: true}).waitFor();
  assert.equal(await page.locator("#result").getAttribute("data-stale"), "true");
  await page.locator("#inspect-tab").tap();
  await observatory.getByText("First counterexample", {exact: true}).first().waitFor();
  assert.match(await observatory.textContent(), /accepted|counterexample|aborted/i);
  await page.locator("#explore-tab").tap();
  await page.locator("#input-a").fill('["1","1","2","3","4"]');
  await page.locator("#run-state").getByText("Exact · complete", {exact: true}).waitFor();
  assert.equal(await page.locator("#result").getAttribute("data-stale"), "false");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
});

test("WEFT plane transform links exact matrix results and finite length witnesses", async (t) => {
  const page = await pageFor(t, { width: 1440, height: 990 });
  await page.locator("#example-select").selectOption("plane");
  const exactPoints = page.locator(".plane-values");
  await exactPoints.getByText("(-2, 3/2)", {exact: true}).waitFor();
  await page.locator("#plot-area svg").waitFor();
  await page.locator("#inspect-tab").click();
  const watch = page.locator('[data-watch-id="point_length"]');
  await watch.getByText("Verified (finite)", {exact: true}).waitFor();
  await page.locator("#explore-tab").click();
  const disclosure = page.getByText("Edit matrix as JSON", {exact: true});
  if (await disclosure.count()) await disclosure.click();
  await page.locator("#input-matrix").fill('[["2","1"],["0","3"]]');
  await exactPoints.getByText("(5, 6)", {exact: true}).waitFor();
  await page.locator("#inspect-tab").click();
  await watch.getByRole("heading", {name: "First counterexample"}).waitFor();
  assert.match(await watch.textContent(), /Did not hold.*219\/4/s);
});

test("WEFT keeps interrupted real stream observations open and recovers on the next run", async (t) => {
  const page = await pageFor(t, { width: 1440, height: 990 });
  await page.locator("#example-select").selectOption("collatz");
  await exactResult(page, "1");
  const stream = "**/api/v1/run-stream";
  await page.route(stream, async (route) => {
    const packet = route.request().postDataJSON();
    if (packet.inputs.k !== "4") {
      await route.continue();
      return;
    }
    const response = await route.fetch();
    const frames = (await response.text()).trim().split("\n");
    assert.equal(JSON.parse(frames.at(-1)).kind, "result");
    await route.fulfill({ response, body: frames.slice(0, -1).join("\n") + "\n" });
  });
  await page.locator("#input-k").fill("4");
  await page.locator("#run-state").getByText("Run aborted", {exact: true}).waitFor();
  assert.equal(await page.locator("#result").textContent(), "1");
  assert.equal(await page.locator("#result").getAttribute("data-stale"), "true");
  await page.locator("#inspect-tab").click();
  const observatory = page.locator("#observatory");
  await observatory.getByText(/stopped before its final ledger/).waitFor();
  await observatory.getByRole("heading", {name: "Event timeline"}).waitFor();
  assert.equal(await observatory.locator(".finding").count(), 0);

  await page.unroute(stream);
  await page.locator("#explore-tab").click();
  await page.locator("#input-k").fill("3");
  await exactResult(page, "13");
});
