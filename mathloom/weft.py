"""Order-preserving structural edits and portable definition bundles."""

from dataclasses import dataclass
import re
from unicodedata import normalize

from . import document
from .watch import compile_watches


@dataclass(frozen=True)
class PathMapping:
    """A prefix bijection on comparable scopes and events of one structural edit."""

    paths: tuple[tuple[str, str], ...] = ()
    removed: tuple[str, ...] = ()
    introduced: tuple[str, ...] = ()

    @staticmethod
    def _under(path, prefix):
        return path == prefix or path.startswith((prefix + "/", prefix + "."))

    def apply(self, path):
        for old, new in self.paths:
            if self._under(path, old):
                return new + path[len(old):]
        if any(self._under(path, prefix) for prefix in self.removed):
            return None
        return path

    def inverse(self):
        return PathMapping(tuple((new, old) for old, new in self.paths), self.introduced, self.removed)

    def encode(self):
        return {"schema": 1, "paths": [{"from": old, "to": new} for old, new in self.paths],
                "removed": list(self.removed), "introduced": list(self.introduced)}


def transport_watches(before, after, specs, mapping, *, limit):
    """Preserve declared scopes and frame bindings while rebasing relative paths."""
    compile_watches(before, specs, limit=limit)
    transported = []
    for spec in specs:
        source = mapping.apply(spec["source"])
        if source is None:
            raise ValueError(f"Watch {spec['id']} observes a removed boundary. Remove or rebind it before editing.")
        updated = {**spec, "source": source}
        scope = spec.get("scope")
        if scope is not None and "path" in scope:
            path = mapping.apply(scope["path"])
            if path is None:
                raise ValueError(f"Watch {spec['id']} closes at a removed scope. Rebind its scope before editing.")
            updated["scope"] = {**scope, "path": path}
        transported.append(updated)
    compile_watches(after, transported, limit=limit)
    return transported


def _v3(diagram):
    return document.encode(document.migrate(diagram, schema=3))


def _key(source):
    if isinstance(source, str):
        return (source,)
    return source["node"], source["port"]


def _source(key):
    if len(key) == 1:
        return key[0]
    return {"node": key[0], "port": key[1]}


def _sorts(diagram):
    return {(source,) if isinstance(source, str) else (source.node, source.port): document.encode_sort(sort)
            for source, sort in diagram.source_sorts.items()}


def _result_sources(output):
    return [output["single"]] if "single" in output else output["named"].values()


def _wire_result(output, replace):
    if "single" in output:
        return {"single": replace(output["single"])}
    return {"named": {name: replace(source) for name, source in output["named"].items()}}


def _wire_node(node, replace, *, name=None):
    return {**node, "id": node["id"] if name is None else name,
            "wires": {port: replace(source) for port, source in node["wires"].items()}}


def _allocate(base, occupied):
    name = base
    suffix = 2
    while name in occupied:
        name = f"{base}_{suffix}"
        suffix += 1
    occupied.add(name)
    return name


def _stem(value):
    if type(value) is not str or not value.strip() or len(value) > 80:
        raise ValueError("Choose a box name of 1–80 characters.")
    name = re.sub(r"\W+", "_", normalize("NFKC", value).casefold()).strip("_")
    return name if name.isidentifier() else "box_" + name


def _reference(definition):
    return {key: definition[key] for key in ("id", "version", "sha256")}


def _definition_key(ref):
    if (type(ref) is not dict or set(ref) != {"id", "version", "sha256"}
            or type(ref["id"]) is not str or not ref["id"].isidentifier()
            or type(ref["version"]) is not int or ref["version"] < 1
            or type(ref["sha256"]) is not str or re.fullmatch(r"[a-f0-9]{64}", ref["sha256"]) is None):
        raise ValueError("Expected a box ID, positive version, and pinned semantic digest.")
    return ref["id"], ref["version"]


def _resolve(registry, ref):
    definition = registry.get(_definition_key(ref))
    if definition is None or _reference(definition) != ref:
        raise ValueError("The specified box version and digest do not match the registry.")
    return definition


def _definition(id_, version, inputs, nodes, outputs):
    data = {"id": id_, "version": version, "inputs": inputs, "nodes": nodes, "outputs": outputs}
    return {**data, "sha256": document.definition_digest(data)}


def _registry(encoded):
    return {(item["id"], item["version"]): item for item in encoded["definitions"]}


def _finish(encoded, instance, mapping, *, definition=None):
    after = document.decode(encoded)
    result = {"document": document.encode(after), "instance": instance, "mapping": mapping.encode()}
    if definition is not None:
        result["definition"] = _reference(definition)
    return after, result, mapping


def group(diagram, selection, name):
    """Replace a consecutive execution interval with one pinned box instance."""
    if (type(selection) is not list or not selection or any(type(item) is not str for item in selection)
            or len(set(selection)) != len(selection)):
        raise ValueError("Select one or more distinct computation blocks to group.")
    stem = _stem(name)
    root = _v3(diagram)
    selected = set(selection)
    indexes = [index for index, node in enumerate(root["nodes"]) if node["id"] in selected]
    if len(indexes) != len(selection):
        raise ValueError("Select existing computation blocks. External inputs stay outside the box.")
    start, stop = indexes[0], indexes[-1] + 1
    if stop - start != len(selection):
        raise ValueError("Select consecutive blocks in execution order, including any intervening blocks, to preserve chronology.")

    before, inside, after = root["nodes"][:start], root["nodes"][start:stop], root["nodes"][stop:]
    types = _sorts(diagram)
    outward = {_key(source) for node in after for source in node["wires"].values()}
    outward.update(_key(source) for source in _result_sources(root["output"]))
    used_inside = {_key(source) for node in inside for source in node["wires"].values()}
    external = sorted(key for key in used_inside if key[0] not in selected)
    local = [key for key in types if key[0] in selected]
    outgoing = [key for key in local if key in outward or key not in used_inside]

    occupied_inputs, occupied_outputs = set(selected), set()
    inputs = {key: _allocate("_".join(key), occupied_inputs) for key in external}
    outputs = {key: _allocate("_".join(key), occupied_outputs) for key in outgoing}
    id_ = _allocate(stem, {definition["id"] for definition in root["definitions"]})
    instance = _allocate(stem, set(root["inputs"]) | {node["id"] for node in root["nodes"]})

    def body_source(source):
        return inputs.get(_key(source), source)

    def outer_source(source):
        key = _key(source)
        return {"node": instance, "port": outputs[key]} if key in outputs else source

    definition = _definition(id_, 1, {port: types[key] for key, port in inputs.items()},
                             [_wire_node(node, body_source) for node in inside],
                             {port: {"sort": types[key], "source": _source(key)} for key, port in outputs.items()})
    grouped = {"id": instance, "module": _reference(definition),
               "wires": {port: _source(key) for key, port in inputs.items()}}
    root["nodes"] = [*before, grouped, *(_wire_node(node, outer_source) for node in after)]
    root["output"] = _wire_result(root["output"], outer_source)
    root["definitions"].append(definition)
    mapping = PathMapping(tuple((node["id"], f"{instance}/{node['id']}") for node in inside),
                          introduced=(instance,))
    return _finish(root, instance, mapping, definition=definition)


def _instance(root, name):
    if type(name) is str:
        for index, node in enumerate(root["nodes"]):
            if node["id"] == name and "module" in node:
                return index, node, _resolve(_registry(root), node["module"])
    raise ValueError("Select an existing reusable box instance.")


def ungroup(diagram, instance):
    """Expand one instance level at the same execution position."""
    root = _v3(diagram)
    index, node, definition = _instance(root, instance)
    occupied = set(root["inputs"]) | {item["id"] for item in root["nodes"] if item is not node}
    names = {item["id"]: _allocate(item["id"], occupied) for item in definition["nodes"]}

    def inner_source(source):
        if isinstance(source, str):
            return node["wires"][source] if source in node["wires"] else names[source]
        return {"node": names[source["node"]], "port": source["port"]}

    results = {port: inner_source(declared["source"]) for port, declared in definition["outputs"].items()}

    def outer_source(source):
        if isinstance(source, dict) and source["node"] == instance:
            return results[source["port"]]
        return source

    root["nodes"] = [*root["nodes"][:index],
                     *(_wire_node(item, inner_source, name=names[item["id"]]) for item in definition["nodes"]),
                     *(_wire_node(item, outer_source) for item in root["nodes"][index+1:])]
    root["output"] = _wire_result(root["output"], outer_source)
    mapping = PathMapping(tuple((f"{instance}/{old}", new) for old, new in names.items()), removed=(instance,))
    return _finish(root, instance, mapping)


def revise(diagram, instance, body):
    """Version an edited body and explicitly rebind one compatible instance."""
    root = _v3(diagram)
    index, node, old = _instance(root, instance)
    if type(body) is not dict or set(body) != {"inputs", "nodes", "outputs"}:
        raise ValueError("Supply the revised typed inputs, nodes, and outputs.")
    outputs = body["outputs"]
    if (body["inputs"] != old["inputs"] or type(outputs) is not dict or
            set(outputs) != set(old["outputs"]) or any(type(port) is not dict or
            port.get("sort") != old["outputs"][name]["sort"] for name, port in outputs.items())):
        raise ValueError("A revision needs the same typed input and output ports for the selected instance.")
    id_ = old["id"]
    version = max(item["version"] for item in root["definitions"] if item["id"] == id_) + 1
    definition = _definition(id_, version, body["inputs"], body["nodes"], outputs)
    root["definitions"].append(definition)
    root["nodes"][index] = {**node, "module": _reference(definition)}
    return _finish(root, instance, PathMapping(), definition=definition)


def _dependencies(registry, ref):
    dependencies = {}
    pending = [ref]
    while pending:
        current = pending.pop()
        definition = _resolve(registry, current)
        identity = _definition_key(current)
        if identity not in dependencies:
            dependencies[identity] = definition
            pending.extend(node["module"] for node in definition["nodes"] if "module" in node)
    return [dependencies[key] for key in sorted(dependencies)]


def export_box(diagram, ref):
    """Export just the pinned definition and its transitive dependency set."""
    return {"kind": "mathloom-box-library", "schema": 1, "root": ref,
            "definitions": _dependencies(_registry(_v3(diagram)), ref)}


def import_box(diagram, bundle):
    """Check a self-contained bundle before merging immutable identities."""
    if (type(bundle) is not dict or set(bundle) != {"kind", "schema", "root", "definitions"}
            or bundle["kind"] != "mathloom-box-library" or type(bundle["schema"]) is not int
            or bundle["schema"] != 1):
        raise ValueError("Expected a Mathloom portable box bundle, schema 1.")
    wrapper = document.decode({"schema": 3, "primitive_set": "mathloom.core.v1", "inputs": {"anchor": "Q"},
                               "nodes": [], "output": {"single": "anchor"}, "definitions": bundle["definitions"]})
    imported = _registry(document.encode(wrapper))
    reachable = _dependencies(imported, bundle["root"])
    if len(reachable) != len(imported):
        raise ValueError("The portable box bundle contains definitions outside its dependency set.")

    root = _v3(diagram)
    available = _registry(root)
    for key, definition in imported.items():
        if key in available and available[key]["sha256"] != definition["sha256"]:
            raise ValueError(f"Box {key[0]} version {key[1]} already has a different semantic digest.")
        available[key] = definition
    root["definitions"] = list(available.values())
    return {"document": document.encode(document.decode(root)), "definition": bundle["root"]}
