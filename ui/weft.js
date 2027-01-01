const own = (record, key) => Object.hasOwn(record, key);

export function sourceId(reference) {
  return typeof reference === "string" ? reference : reference?.node;
}

export function sourceKey(reference) {
  return typeof reference === "string" ? reference : reference ? reference.node + "." + reference.port : "";
}

export function sameReference(left, right) {
  if (typeof left === "string" || typeof right === "string") return left === right;
  return left?.node === right?.node && left?.port === right?.port;
}

export function definitionFor(document, reference) {
  return reference && (document.definitions || []).find((definition) =>
    definition.id === reference.id && definition.version === reference.version && definition.sha256 === reference.sha256);
}

export function definitionKey(reference) {
  return [reference.id, reference.version, reference.sha256].join(":");
}

export function nodeInputs(document, node) {
  return node?.box?.inputs || definitionFor(document, node?.module)?.inputs || {};
}

export function nodeOutputs(document, node) {
  if (node?.box) return [[null, node.box.term.sort]];
  const definition = definitionFor(document, node?.module);
  return Object.entries(definition?.outputs || {}).map(([port, output]) => [port, output.sort]);
}

export function sourceSort(document, graph, reference) {
  const id = sourceId(reference);
  if (typeof reference === "string" && own(graph.inputs, id)) return graph.inputs[id];
  const node = graph.nodes.find((candidate) => candidate.id === id);
  const port = typeof reference === "string" ? null : reference?.port;
  return nodeOutputs(document, node).find(([name]) => name === port)?.[1];
}

export function singleOutput(document) {
  if (document.schema === 3) return document.output?.single ?? null;
  return typeof document.output === "string" ? document.output : null;
}

export function outputEntries(graph) {
  if (own(graph, "outputs")) {
    return Object.entries(graph.outputs).map(([name, output]) => [name, output.source]);
  }
  if (graph.schema === 3) {
    return graph.output?.named ? Object.entries(graph.output.named) : [[null, graph.output?.single ?? null]];
  }
  return graph.output && typeof graph.output === "object" ? Object.entries(graph.output) : [[null, graph.output]];
}

export function assignOutput(document, entries) {
  const single = entries.find(([name]) => name === null);
  if (single || !entries.length) {
    const ref = single ? single[1] : null;
    document.output = document.schema === 3 ? {single: ref} : ref;
  } else {
    const named = Object.fromEntries(entries);
    document.output = document.schema === 3 ? {named} : named;
  }
}

export function visibleGraph(document, path) {
  let graph = document;
  const breadcrumb = [];
  for (const id of path) {
    const node = graph.nodes.find((candidate) => candidate.id === id);
    const definition = definitionFor(document, node?.module);
    if (!definition) break;
    breadcrumb.push({node, definition, parent: graph});
    graph = definition;
  }
  return {graph, breadcrumb};
}

function runError(details, fallback) {
  const error = new Error(details?.message || fallback);
  if (typeof details?.code === "string") error.code = details.code;
  return error;
}

export async function runStream(payload, signal, onEvents) {
  const response = await fetch("/api/v1/run-stream", {
    method: "POST",
    headers: {"Content-Type": "application/json", Accept: "application/x-ndjson"},
    body: JSON.stringify({version: 1, ...payload}),
    signal,
  });
  if (!response.ok) {
    const data = await response.json();
    throw runError(data.error, "The kernel refused the run.");
  }
  if (!response.body) throw new Error("No run stream was available.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", {fatal: true});
  let buffered = "";
  let started = false;
  let result = null;
  try {
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buffered += decoder.decode(value, {stream: true});
      if (buffered.length > 32 * 1024 * 1024) throw new Error("The run stream exceeded its display limit.");
      let end;
      while ((end = buffered.indexOf("\n")) >= 0) {
        const line = buffered.slice(0, end);
        buffered = buffered.slice(end + 1);
        if (!line.trim()) continue;
        const message = JSON.parse(line);
        if (message.version !== 1 || message.run_id !== payload.run_id || result) {
          throw new Error("The run stream did not match this execution.");
        }
        if (message.kind === "error") throw runError(message.error, "The run stream failed.");
        if (message.kind === "start" && !started) started = true;
        else if (started && message.kind === "events" && Array.isArray(message.events) && Array.isArray(message.closures)) {
          if (message.events.some((event) => event.identity?.schema !== 2 || event.identity.run_id !== payload.run_id) ||
              message.closures.some((closure) => closure.run_id !== payload.run_id)) {
            throw new Error("The kernel sent observations from a different execution.");
          }
          onEvents(message.events, message.closures, message.dropped_live || 0);
        }
        else if (started && message.kind === "result" && message.result?.ok && message.result.version === 1 &&
                 message.result.run_id === payload.run_id && message.result.report?.run_id === payload.run_id) {
          result = message.result;
        }
        else throw new Error("The kernel sent an unknown run message.");
      }
    }
    if (!result || buffered.trim() || decoder.decode().trim()) throw new Error("The run stream closed before a complete result.");
    return result;
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
