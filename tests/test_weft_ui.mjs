import assert from "node:assert/strict";
import { test } from "node:test";
import { assignOutput, outputEntries, runStream, sourceSort } from "../ui/weft.js";

const runId = "weft-client-1";
const frame = (kind, fields = {}) => ({ version: 1, run_id: runId, kind, ...fields });
const record = { identity: { schema: 2, run_id: runId }, sequence: 4, source: "κ/trace.transition" };
const done = (id) => ({ version: 1, ok: true, run_id: id, report: { run_id: id }, output: "1" });

function feed(t, frames) {
  const bytes = new TextEncoder().encode(frames.map((item) => JSON.stringify(item) + "\n").join(""));
  t.mock.method(globalThis, "fetch", async () => new Response(new ReadableStream({
    start(controller) {
      for (let offset = 0; offset < bytes.length; offset += 7) controller.enqueue(bytes.slice(offset, offset + 7));
      controller.close();
    },
  }), { headers: { "Content-Type": "application/x-ndjson" } }));
}

test("v3 named output references retain explicit port types and a one-entry result stays named", () => {
  const reference = { id: "box", version: 1, sha256: "test-reference" };
  const point = { node: "instance", port: "x" };
  const doc = { schema: 3, inputs: {}, nodes: [{ id: "instance", module: reference }],
    definitions: [{ ...reference, inputs: {}, outputs: { x: { sort: "Q", source: "source" } } }] };
  assignOutput(doc, [["horizontal", point]]);
  assert.deepEqual(doc.output, { named: { horizontal: point } });
  assert.deepEqual(outputEntries(doc), [["horizontal", point]]);
  assert.equal(sourceSort(doc, doc, point), "Q");
  assert.equal(sourceSort(doc, doc, "instance"), undefined);
});

test("fragmented live frames deliver observations before their final result", async (t) => {
  const closure = { run_id: runId, sequence: 5, kind: "source", path: "κ/trace" };
  feed(t, [frame("start"), frame("events", { events: [record], closures: [closure], dropped_live: 2 }),
    frame("result", { result: done(runId) })]);
  const seen = [];
  const result = await runStream({ run_id: runId }, undefined, (...batch) => seen.push(batch));
  assert.deepEqual(seen, [[[record], [closure], 2]]);
  assert.equal(result.output, "1");
});

test("an interrupted stream keeps delivered observations separate from a final ledger", async (t) => {
  feed(t, [frame("start"), frame("events", { events: [record], closures: [] })]);
  const seen = [];
  await assert.rejects(runStream({ run_id: runId }, undefined, (events) => seen.push(...events)), /closed before/);
  assert.deepEqual(seen, [record]);
});

test("a stale run ID inside an otherwise current frame is rejected", async (t) => {
  const stale = { ...record, identity: { ...record.identity, run_id: "previous" } };
  feed(t, [frame("start"), frame("events", { events: [stale], closures: [] })]);
  await assert.rejects(runStream({ run_id: runId }, undefined, () => assert.fail("stale event displayed")),
    /different execution/);
});

test("a stale final ledger is rejected even if its outer frame is current", async (t) => {
  feed(t, [frame("start"), frame("result", { result: done("previous") })]);
  await assert.rejects(runStream({ run_id: runId }, undefined, () => {}), /unknown run message/);
});
