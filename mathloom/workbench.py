"""Versioned local HTTP boundary for the Mathloom workbench."""

import argparse
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from secrets import token_hex
from threading import BoundedSemaphore, Event, Lock, Thread
from urllib.parse import urlsplit

from . import document, weft
from .budget import ResourceLimit, RunCancelled, checkpoint, request_budget
from .core import CARRY, INT, NAT, ODD, POS, Q, TRACE, Trace, valid
from .graph import Diagram, Node
from .infer import Analysis, compile_box
from .live import LIVE_QUEUE_SIZE, RunFeed
from .observe import compile_watches, execute_observed, watch_catalog
from .watch import default_watch_selection


ROOT = Path(__file__).resolve().parent.parent
API_VERSION = 1
LIMITS = {"body_bytes": 512_000, "nodes": 128, "inputs": 64, "outputs": 64,
          "watches": 16, "events": 512, "plot_samples": 129, "parallel_runs": 2,
          "live_pending_events": LIVE_QUEUE_SIZE}
RUN_FIELDS = ({"document", "inputs"}, {"watches", "plot", "run_id"})
REQUEST_FIELDS = {
    "check": ({"document"}, set()),
    "open": ({"text"}, set()),
    "formula": ({"formula", "inputs"}, set()),
    "run": RUN_FIELDS,
    "run-stream": RUN_FIELDS,
    "cancel": ({"run_id"}, set()),
    "group": ({"document", "nodes", "name"}, {"watches"}),
    "ungroup": ({"document", "instance"}, {"watches"}),
    "box-export": ({"document", "definition"}, set()),
    "box-import": ({"document", "text"}, set()),
    "box-revise": ({"document", "instance", "body"}, {"watches"}),
}
STATIC_FILES = {
    "/": ("workbench.html", "text/html; charset=utf-8"),
    "/workbench.html": ("workbench.html", "text/html; charset=utf-8"),
    "/workbench.css": ("workbench.css", "text/css; charset=utf-8"),
    "/workbench.js": ("workbench.js", "text/javascript; charset=utf-8"),
    "/weft.js": ("weft.js", "text/javascript; charset=utf-8"),
}
INTEGER = re.compile(r"[+-]?[0-9]+")
RATIONAL = re.compile(r"[+-]?(?:[0-9]+(?:/[0-9]+|\.[0-9]+)?|\.[0-9]+)")
RUN_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
PLOT_SCALARS = (Q, NAT, INT, POS, ODD)


class RequestError(ValueError):
    def __init__(self, code, message, http_status=400):
        super().__init__(message)
        self.code = code
        self.http_status = http_status


def _exact_integer(value):
    if type(value) is int and abs(value) <= 2**53 - 1:
        return value
    if type(value) is str and len(value) <= 1000 and INTEGER.fullmatch(value):
        return int(value)
    raise ValueError("Enter an exact integer. Use text for integers beyond JavaScript's safe range.")


def _exact_rational(value):
    if type(value) is int:
        return Fraction(_exact_integer(value))
    if type(value) is str and len(value) <= 1000 and RATIONAL.fullmatch(value):
        return Fraction(value)
    raise ValueError("Enter an exact rational such as 3/2, 1.5, or -2.")


def _read_value(sort, value):
    # Use the canonical sort encoding for structured sorts across Python and JS.
    shape = document.encode_sort(sort)
    if isinstance(shape, dict):
        if type(value) is not list:
            raise ValueError("Enter a JSON array for this type.")
        if "product" in shape:
            if len(value) != 2:
                raise ValueError("A product must have exactly two components.")
            value = tuple(_read_value(document.decode_sort(part), item)
                          for part, item in zip(shape["product"], value))
        else:
            element = document.decode_sort(shape["sequence"])
            value = tuple(_read_value(element, item) for item in value)
    elif shape == Q:
        value = _exact_rational(value)
    elif shape in (NAT, ODD, INT, POS):
        value = _exact_integer(value)
    elif shape == CARRY:
        if type(value) is not list:
            raise ValueError("Enter the carry signal as an array of positive integers.")
        value = tuple(_exact_integer(item) for item in value)
    elif shape == TRACE:
        if type(value) is not dict or set(value) != {"states", "carries"}:
            raise ValueError("Enter a trace with states and carries arrays.")
        if type(value["states"]) is not list:
            raise ValueError("Enter trace states as an array of positive odd integers.")
        value = Trace(tuple(_exact_integer(item) for item in value["states"]),
                      _read_value(CARRY, value["carries"]))
        checkpoint((value.states, value.carries))
    checkpoint(value)
    if not valid(sort, value):
        raise ValueError(f"Value does not meet the {shape} contract.")
    return value


def _read_inputs(diagram, raw):
    if type(raw) is not dict or set(raw) != set(diagram.inputs):
        raise ValueError("Input names must match the document's inputs.")
    checkpoint(raw)
    inputs = {}
    for name, sort in diagram.inputs.items():
        try:
            inputs[name] = _read_value(sort, raw[name])
        except (ValueError, TypeError, ArithmeticError) as error:
            raise ValueError(f"Input {name}: {error}") from error
    return inputs


def _exact(value):
    if isinstance(value, Trace):
        return {"states": _exact(value.states), "carries": _exact(value.carries)}
    if type(value) is int or isinstance(value, Fraction):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [_exact(item) for item in value]
    if isinstance(value, Mapping):
        return {name: _exact(item) for name, item in value.items()}
    return value


def _wire(value):
    """Preserve numeric metadata and encode mathematical values separately."""
    if isinstance(value, Analysis):
        polynomial_fields = {"polynomial", "conditional_polynomial"}
        data = {field.name: (_exact if field.name == "fixed_inputs" else _wire)(getattr(value, field.name))
                for field in fields(value)
                if field.name != "sort" and field.name not in polynomial_fields}
        data["sort"] = document.encode_sort(value.sort)
        for name in polynomial_fields:
            polynomial = getattr(value, name)
            data[name] = None if polynomial is None else [
                {"powers": powers, "coefficient": str(coefficient)}
                for powers, coefficient in sorted(polynomial.items())
            ]
        return data
    if is_dataclass(value):
        exact_fields = {"value", "transported", "result", "values", "derived", "measured"}
        return {field.name: (_exact if field.name in exact_fields else _wire)(
            getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, (tuple, list)):
        return [_wire(item) for item in value]
    if isinstance(value, Mapping):
        return {name: _wire(item) for name, item in value.items()}
    if isinstance(value, Fraction):
        return str(value)
    return value


def _read_document(raw):
    if type(raw) is not dict:
        raise ValueError("Expected a versioned semantic document.")
    if type(raw.get("nodes")) is list and len(raw["nodes"]) > LIMITS["nodes"]:
        raise ResourceLimit("Too many nodes for a workbench request.")
    if type(raw.get("inputs")) is dict and len(raw["inputs"]) > LIMITS["inputs"]:
        raise ResourceLimit("Too many graph inputs for a workbench request.")
    output = raw.get("output")
    if raw.get("schema") == 3 and type(output) is dict:
        output = output.get("named")
    if type(output) is dict and len(output) > LIMITS["outputs"]:
        raise ResourceLimit("Too many named outputs for a workbench request.")
    return document.decode(raw)


def _validate_saved_inputs(value):
    if type(value) in (int, float):
        _exact_integer(value)
    elif isinstance(value, dict):
        _validate_saved_inputs(list(value.values()))
    elif isinstance(value, list):
        for item in value:
            _validate_saved_inputs(item)


def _read_workspace(text):
    if type(text) is not str or len(text.encode("utf-8")) > LIMITS["body_bytes"]:
        raise ValueError("Expected a bounded UTF-8 workbench file.")
    raw = _load_json(text)
    if type(raw) is dict and raw.get("kind") == "mathloom-workbench":
        if type(raw.get("version")) is not int or raw["version"] != API_VERSION:
            raise ValueError("This workbench file version is unsupported.")
        if raw.keys() - {"kind", "version", "document", "inputs", "plot", "positions", "exampleId",
                         "watches", "formulas", "boxLabels"}:
            raise ValueError("Unexpected field in the workbench file.")
        inputs = raw.get("inputs", {})
        if type(inputs) is not dict:
            raise ValueError("Expected named inputs in the workbench file.")
        _validate_saved_inputs(inputs)
        diagram = _read_document(raw.pop("document", None))
        return {"document": document.encode(diagram), "workspace": raw}
    return {"document": document.encode(_read_document(raw)), "workspace": None}


def _sort_output(diagram):
    if isinstance(diagram.output_sort, Mapping):
        return {name: document.encode_sort(sort) for name, sort in diagram.output_sort.items()}
    return document.encode_sort(diagram.output_sort)


def _plot_args(diagram, spec):
    if type(spec) is not dict or set(spec) != {"input", "min", "max", "samples"}:
        raise ValueError("A plot needs input, min, max, and samples.")
    name, samples = spec["input"], spec["samples"]
    if type(name) is not str or diagram.inputs.get(name) != Q or diagram.output_sort not in PLOT_SCALARS:
        raise ValueError("A sampled plot needs a rational input and a single numeric scalar output.")
    if type(samples) is not int or not 2 <= samples <= LIMITS["plot_samples"]:
        raise ValueError(f"Plot sample count must be between 2 and {LIMITS['plot_samples']}.")
    lo, hi = _exact_rational(spec["min"]), _exact_rational(spec["max"])
    if lo >= hi:
        raise ValueError("The plot minimum must be smaller than its maximum.")
    return name, lo, hi, samples


def _sample_plot(diagram, inputs, spec):
    name, lo, hi, samples = spec
    points = []
    for index in range(samples):
        checkpoint()
        x = lo + (hi - lo) * Fraction(index, samples - 1)
        point = {"x": str(x), "y": None}
        try:
            point["y"] = str(diagram.execute({**inputs, name: x}))
        except (ValueError, ArithmeticError) as error:
            point["error"] = str(error)
        points.append(point)
    # Exact point samples do not establish continuity between them. Only the
    # full-domain polynomial certificate in the selected rational slice licenses
    # a connected polyline preview. Everything else remains visible as samples.
    result = {"input": name, "output": document.encode_source(diagram.output), "status": "sampled",
              "connection": "samples-only", "points": points}
    try:
        analysis = diagram.analyze(fixed_inputs={key: value for key, value in inputs.items()
                                                  if key != name})
        result["analysis"] = _wire(analysis)
        if analysis.domain_status == "total" and analysis.polynomial is not None:
            result["connection"] = "continuous-polynomial"
    except (RunCancelled, ResourceLimit) as error:
        result["analysis_error"] = str(error)
    return result


def _example_diagrams():
    def binary(name, primitive, left, right):
        return Node(name, compile_box(primitive, {"left": Q, "right": Q},
                                      f"{primitive}(left,right)"), {"left": left, "right": right})

    line = Diagram(dict.fromkeys(("x", "m", "b"), Q), (
        binary("multiply", "mul", "m", "x"), binary("line", "add", "multiply", "b"),
    ), "line")
    parabola = Diagram(dict.fromkeys(("x", "a", "h", "c"), Q), (
        binary("shift", "sub", "x", "h"), binary("square", "mul", "shift", "shift"),
        binary("scale", "mul", "a", "square"), binary("parabola", "add", "scale", "c"),
    ), "parabola")
    collatz = document.loads((ROOT / "examples" / "collatz.json").read_text(encoding="utf-8"))
    carry_box = document.loads((ROOT / "examples" / "weft_collatz.json").read_text(encoding="utf-8"))
    plane = document.loads((ROOT / "examples" / "weft_plane.json").read_text(encoding="utf-8"))
    plot = {"input": "x", "min": "-6", "max": "6", "samples": 49}
    carry_input = {"n": "7", "a": ["1", "1", "2", "3", "4"], "k": "5"}
    carry_controls = {"n": {"label": "Odd seed n"}, "a": {"label": "Carry signal a"},
                      "k": {"label": "Step window k", "min": 0, "max": 5, "step": 1}}
    return [
        {"id": "line", "label": "Line", "document": document.encode(line),
         "inputs": {"x": "2", "m": "3/2", "b": "1"}, "plot": plot,
         "controls": {"x": {"label": "Input x", "min": -6, "max": 6, "step": 0.25},
                      "m": {"label": "Slope m", "min": -5, "max": 5, "step": 0.25},
                      "b": {"label": "Intercept b", "min": -6, "max": 6, "step": 0.25}}},
        {"id": "parabola", "label": "Parabola", "document": document.encode(parabola),
         "inputs": {"x": "2", "a": "1", "h": "0", "c": "-2"}, "plot": plot,
         "controls": {"x": {"label": "Input x", "min": -6, "max": 6, "step": 0.25},
                      "a": {"label": "Curve a", "min": -3, "max": 3, "step": 0.25},
                      "h": {"label": "Horizontal shift h", "min": -6, "max": 6, "step": 0.25},
                      "c": {"label": "Vertical shift c", "min": -6, "max": 6, "step": 0.25}}},
        {"id": "collatz", "label": "Collatz", "document": document.encode(collatz),
         "inputs": carry_input, "controls": carry_controls},
        {"id": "carry_box", "label": "Reusable carry replay", "document": document.encode(carry_box),
         "inputs": carry_input, "controls": carry_controls},
        {"id": "plane", "label": "Transform a point", "document": document.encode(plane),
         "inputs": {"x": "3/2", "y": "2", "matrix": [["0", "-1"], ["1", "0"]]},
         "controls": {"x": {"label": "Horizontal coordinate", "min": -6, "max": 6, "step": 0.25},
                      "y": {"label": "Vertical coordinate", "min": -6, "max": 6, "step": 0.25},
                      "matrix": {"label": "Matrix, two rows"}},
         "watches": [{"schema": 2, "id": "point_length", "source": "length_change", "predicate": "zero",
                      "frame": "native", "quantifier": "terminal", "scope": {"kind": "source", "path": "length_change"}}]},
        {"id": "blank", "label": "Start from scratch", "inputs": {"x": "2"},
         "document": document.encode(Diagram({"x": Q}, (), "x")), "plot": plot},
    ]


class Workbench:
    def __init__(self):
        self.active = {}
        self.lock = Lock()
        self.slots = BoundedSemaphore(LIMITS["parallel_runs"])

    def bootstrap(self):
        examples = _example_diagrams()
        plane = next(item["document"] for item in examples if item["id"] == "plane")
        matrix_reference = next(node["module"] for node in plane["nodes"] if node["id"] == "apply_matrix")
        matrix_bundle = weft.export_box(document.decode(plane), matrix_reference)
        return {"catalog": document.catalog(), "examples": examples,
                "standard_boxes": [{"label": "Apply 2D matrix", "bundle": matrix_bundle}],
                "watch_catalog": _wire(watch_catalog(limit=LIMITS["watches"])), "limits": LIMITS}

    @staticmethod
    def validate_request(route, payload):
        if type(payload) is not dict or type(payload.get("version")) is not int or payload["version"] != API_VERSION:
            raise RequestError("version", "Use workbench API version 1.")
        required, optional = REQUEST_FIELDS[route]
        keys = payload.keys() - {"version"}
        if not required <= keys <= required | optional:
            raise RequestError("fields", f"Invalid fields for the {route} request.")

    def dispatch(self, route, payload):
        self.validate_request(route, payload)
        if route == "cancel":
            run_id = self._run_id(payload.get("run_id"))
            with self.lock:
                token = self.active.get(run_id)
                if token is not None:
                    token.set()
            return {"cancelled": token is not None}
        if route == "run":
            run_id, token = self.reserve_run(payload)
            try:
                return self.evaluate_run(payload, run_id, token)
            finally:
                self.release_run(run_id)
        if not self.slots.acquire(blocking=False):
            raise RequestError("busy", "Both compute slots are busy. Try again shortly.", 503)
        try:
            with request_budget():
                if route == "open":
                    return _read_workspace(payload["text"])
                if route == "check":
                    diagram = _read_document(payload.get("document"))
                    return {"document": document.encode(diagram), "sha256": document.semantic_hash(diagram),
                            "analysis": _wire(diagram.analyze()), "output_type": _sort_output(diagram),
                            "effect_sites": _wire(tuple(diagram.effect_sites())),
                            "watch_catalog": _wire(watch_catalog(diagram, limit=LIMITS["watches"]))}
                if route == "formula":
                    return self._formula(payload)
                return self._edit(route, payload)
        finally:
            self.slots.release()

    @staticmethod
    def _run_id(value):
        if type(value) is not str or not RUN_ID.fullmatch(value):
            raise RequestError("run_id", "Use 1–80 letters, digits, underscores, or hyphens for run_id.")
        return value

    @staticmethod
    def _formula(payload):
        expression, ports = payload.get("formula"), payload.get("inputs")
        if type(expression) is not str or type(ports) is not dict or len(ports) > LIMITS["inputs"]:
            raise ValueError("A formula needs text and a named input-type map.")
        if any(not name.isidentifier() for name in ports):
            raise ValueError("Formula input names must be identifiers.")
        box = compile_box("formula", {name: document.decode_sort(sort) for name, sort in ports.items()}, expression)
        return {"term": document.encode_term(box.term), "output_type": document.encode_sort(box.output),
                "analysis": _wire(box.analyze())}

    @staticmethod
    def _edit(route, payload):
        diagram = _read_document(payload["document"])
        if route == "box-export":
            return {"bundle": weft.export_box(diagram, payload["definition"])}
        if route == "box-import":
            text = payload["text"]
            if type(text) is not str or len(text.encode("utf-8")) > LIMITS["body_bytes"]:
                raise ValueError("Expected a bounded UTF-8 portable box file.")
            return weft.import_box(diagram, _load_json(text))
        if route == "group":
            after, result, mapping = weft.group(diagram, payload["nodes"], payload["name"])
        elif route == "ungroup":
            after, result, mapping = weft.ungroup(diagram, payload["instance"])
        elif route == "box-revise":
            after, result, mapping = weft.revise(diagram, payload["instance"], payload["body"])
        else:
            raise RequestError("not_found", "Route was not found.", 404)
        if "watches" in payload:
            if type(payload["watches"]) is not list:
                raise ValueError("Expected an array of watches to preserve.")
            result["watches"] = weft.transport_watches(diagram, after, payload["watches"], mapping,
                                                        limit=LIMITS["watches"])
        return result

    def reserve_run(self, payload):
        run_id = self._run_id(payload["run_id"]) if "run_id" in payload else token_hex(16)
        token = Event()
        with self.lock:
            if run_id in self.active:
                raise RequestError("already_running", "This run ID is already active.", 409)
            if not self.slots.acquire(blocking=False):
                raise RequestError("busy", "Both compute slots are busy. Try again shortly.", 503)
            self.active[run_id] = token
        return run_id, token

    def release_run(self, run_id):
        with self.lock:
            del self.active[run_id]
            self.slots.release()

    @staticmethod
    def evaluate_run(payload, run_id, token, *, on_event=None):
        with request_budget(token):
            diagram = _read_document(payload["document"])
            inputs = _read_inputs(diagram, payload["inputs"])
            watch_specs = payload.get("watches")
            if "watches" in payload and type(watch_specs) is not list:
                raise ValueError("Provide an array of watch definitions.")
            watches = compile_watches(diagram, watch_specs, limit=LIMITS["watches"])
            plot_args = _plot_args(diagram, payload["plot"]) if "plot" in payload else None
            report = execute_observed(diagram, inputs, watches, run_id=run_id, on_event=on_event,
                                      event_limit=LIMITS["events"])
            wire_report = _wire(report)
            if watch_specs is None:
                wire_report["default_watch_selection"] = default_watch_selection(diagram, limit=LIMITS["watches"])
            data = {"status": report.status, "output": wire_report.pop("result"), "run_id": run_id,
                    "values": wire_report.pop("values"), "report": wire_report, "plot": None}
            if plot_args is not None and report.status in {"completed", "undefined"}:
                try:
                    data["plot"] = _sample_plot(diagram, inputs, plot_args)
                except (RunCancelled, ResourceLimit) as error:
                    data["plot"] = {"status": "cancelled" if isinstance(error, RunCancelled) else "budget_exceeded",
                                    "error": str(error), "points": []}
            return data


class WorkbenchServer(ThreadingHTTPServer):
    def __init__(self, address, *, allowed_hosts=()):
        self.workbench = Workbench()
        self.allowed_hosts = {"localhost", "127.0.0.1", "::1", *allowed_hosts}
        super().__init__(address, WorkbenchHandler)


class WorkbenchHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def _headers(self, status, mime, *, length=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        if length is None:
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")
        else:
            self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "base-uri 'none'; object-src 'none'; frame-ancestors 'self'")
        self.end_headers()

    def _respond(self, status, mime, body):
        self._headers(status, mime, length=len(body))
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, data, status=200):
        body = _json_bytes({"version": API_VERSION, "ok": status < 400, **data})
        self._respond(status, "application/json; charset=utf-8", body)

    def _error(self, code, message, status):
        self._json({"error": {"code": code, "message": message}}, status)

    def _allow_request(self):
        host = self.headers.get("Host", "")
        try:
            name = urlsplit(f"//{host}").hostname
            origin = self.headers.get("Origin")
            origin_matches = origin is None or urlsplit(origin).netloc == host
        except ValueError:
            name, origin_matches = None, False
        if (name not in self.server.allowed_hosts and name != self.connection.getsockname()[0]) or not origin_matches:
            self._error("origin", "Use the workbench's own host and origin.", 403)
            return False
        return True

    def do_GET(self):
        if not self._allow_request():
            return
        path = self.path.partition("?")[0]
        if path == "/api/v1/bootstrap":
            self._json(self.server.workbench.bootstrap())
        elif path in STATIC_FILES:
            filename, mime = STATIC_FILES[path]
            try:
                content = (ROOT / "ui" / filename).read_bytes()
            except FileNotFoundError:
                self._error("not_found", "Workbench asset was not found.", 404)
                return
            self._respond(200, mime, content)
        else:
            self._error("not_found", "Route was not found.", 404)

    def do_POST(self):
        if not self._allow_request():
            return
        path = self.path.partition("?")[0]
        prefix = "/api/v1/"
        route = path.removeprefix(prefix)
        if not path.startswith(prefix) or route not in REQUEST_FIELDS:
            self._error("not_found", "Route was not found.", 404)
            return
        try:
            if self.headers.get_content_type() != "application/json":
                raise RequestError("content_type", "Send JSON as application/json.", 415)
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= LIMITS["body_bytes"]:
                raise RequestError("body_size", "Request is empty or too large.", 413)
            payload = _load_json(self.rfile.read(length).decode("utf-8"))
            if route == "run-stream":
                self._stream(payload)
                return
            data = self.server.workbench.dispatch(route, payload)
            self._json(data)
        except RequestError as error:
            self._error(error.code, str(error), error.http_status)
        except ResourceLimit as error:
            self._error("budget_exceeded", str(error), 422)
        except RunCancelled as error:
            self._error("cancelled", str(error), 409)
        except (ValueError, TypeError, KeyError, ArithmeticError, SyntaxError, RecursionError) as error:
            self._error("invalid_request", str(error), 400)
        except TimeoutError:
            self._error("request_timeout", "Request body did not arrive in time.", 408)

    def _stream(self, payload):
        workbench = self.server.workbench
        workbench.validate_request("run-stream", payload)
        run_id, token = workbench.reserve_run(payload)
        feed = RunFeed(run_id)

        def compute():
            try:
                result = workbench.evaluate_run(payload, run_id, token, on_event=feed.record)
                kind, final = "result", {"version": API_VERSION, "ok": True, **result}
            except (ValueError, TypeError, KeyError, ArithmeticError, SyntaxError, RecursionError,
                    ResourceLimit, RunCancelled) as error:
                if isinstance(error, RunCancelled):
                    code = "cancelled"
                elif isinstance(error, ResourceLimit):
                    code = "budget_exceeded"
                else:
                    code = "invalid_request"
                kind, final = "error", {"code": code, "message": str(error)}
            except Exception as error:
                self.log_error("Live computation %s failed: %s", run_id, error)
                kind, final = "error", {"code": "backend_error", "message": "The local computation failed."}
            finally:
                workbench.release_run(run_id)
            feed.finish(kind, final)

        try:
            Thread(target=compute, daemon=True).start()
        except RuntimeError:
            workbench.release_run(run_id)
            raise RequestError("busy", "The local worker could not start.", 503) from None
        self.close_connection = True
        try:
            self._headers(200, "application/x-ndjson; charset=utf-8")
            for frame in feed.frames():
                self.wfile.write(_json_bytes({"version": API_VERSION, "run_id": feed.run_id, **_wire(frame)}) + b"\n")
                self.wfile.flush()
        except (ConnectionError, TimeoutError):
            # Delivery loss does not change mathematical execution or close a watched scope.
            return


def _json_bytes(data):
    return json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()


def _reject_constant(value):
    raise ValueError(f"Unsupported JSON constant: {value}.")


def _load_json(text):
    return json.loads(text, object_pairs_hook=document._no_duplicate, parse_constant=_reject_constant,
                      parse_float=_reject_fractional_number)


def _reject_fractional_number(_):
    raise ValueError("Use exact decimal or fraction strings instead of JSON floating-point numbers.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=3000, type=int)
    parser.add_argument("--allow-host", action="append", default=[])
    args = parser.parse_args()
    hosts = args.allow_host
    if preview_host := os.environ.get("CODEX_PREVIEW_HOST"):
        hosts.append(preview_host)
    with WorkbenchServer((args.host, args.port), allowed_hosts=hosts) as server:
        print(f"Mathloom workbench listening on http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
