"""Generate a navigable source index without importing the application."""
from __future__ import annotations

import argparse
import ast
from collections import defaultdict
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def analyze(root: Path) -> dict:
    paths = [root / "main.py", root / "ZeTer Screen Recorder.py"]
    paths += sorted((root / "screen_recorder").rglob("*.py"))
    modules = {}
    state = defaultdict(lambda: {"read": set(), "write": set()})
    definitions = defaultdict(list)
    calls = []
    dynamic_refs = []
    delegations = []
    class_bases = {}
    mro = []
    build = None
    for path in paths:
        if not path.is_file() or path.resolve() != path or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(root).as_posix()
        source = path.read_text(encoding="utf-8-sig")
        tree = ast.parse(source, filename=rel)
        symbols = []
        imports = []
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                imports.append(ast.unparse(node))
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "APP_BUILD" and isinstance(node.value, ast.Constant):
                        build = node.value.value
            if isinstance(node, ast.ClassDef):
                class_bases[node.name] = [ast.unparse(b) for b in node.bases]
            members = [(node, None)] if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else (
                [(m, node.name) for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
                if isinstance(node, ast.ClassDef) else [])
            for member, owner in members:
                name = (owner + "." if owner else "") + member.name
                key = rel + "::" + name
                symbols.append({"name": name, "line": member.lineno, "end_line": member.end_lineno,
                                "signature": ast.unparse(member.args)})
                if owner:
                    definitions[member.name].append({"class": owner, "file": rel, "line": member.lineno})
                for item in ast.walk(member):
                    if (isinstance(item, ast.Call) and isinstance(item.func, ast.Name)
                            and item.func.id in ("getattr", "setattr", "hasattr", "delattr")
                            and len(item.args) >= 2 and isinstance(item.args[0], ast.Name)
                            and item.args[0].id == "self" and isinstance(item.args[1], ast.Constant)
                            and isinstance(item.args[1].value, str)):
                        dynamic_refs.append({"caller": key, "line": item.lineno,
                                             "operation": item.func.id, "attribute": item.args[1].value})
                    if (isinstance(item, ast.Return) and isinstance(item.value, ast.Call)
                            and isinstance(item.value.func, ast.Attribute)
                            and isinstance(item.value.func.value, ast.Name)):
                        target = item.value.func
                        if any(imp.startswith("from .. import " + target.value.id) for imp in imports):
                            delegations.append({"caller": key, "line": item.lineno,
                                                "target": target.value.id + "." + target.attr})
                    if (isinstance(item, ast.Attribute) and isinstance(item.value, ast.Name)
                            and item.value.id == "self"):
                        state[item.attr]["write" if isinstance(item.ctx, (ast.Store, ast.Del)) else "read"].add(key)
                    if (isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute)
                            and isinstance(item.func.value, ast.Name) and item.func.value.id == "self"):
                        calls.append({"caller": key, "owner": owner, "line": item.lineno, "method": item.func.attr})
        modules[rel] = {"lines": len(source.splitlines()), "sha256_normalized_utf8_lf": hashlib.sha256(source.encode("utf-8")).hexdigest(),
                        "imports": imports, "symbols": symbols}
    def linearize(name, active=()):
        if name in active:
            raise ValueError(f"Cyclic inheritance: {name}")
        bases = class_bases.get(name, [])
        seqs = [linearize(base, (*active, name))[:] for base in bases] + [bases[:]]
        result = [name]
        while any(seqs):
            seqs = [seq for seq in seqs if seq]
            head = next((seq[0] for seq in seqs if not any(seq[0] in other[1:] for other in seqs)), None)
            if head is None:
                raise ValueError(f"Inconsistent MRO: {name}")
            result.append(head)
            for seq in seqs:
                if seq[0] == head:
                    seq.pop(0)
        return result

    precedence = linearize("ScreenRecorderProWin11")
    mro = precedence[1:]
    for call in calls:
        targets = definitions.get(call["method"], [])
        applicable = sorted((t for t in targets if t["class"] in precedence),
                            key=lambda t: precedence.index(t["class"]))
        call["app_mro_target_candidate"] = applicable[0] if applicable and call["owner"] in precedence else None
    collisions = {k: [t for t in v if t["class"] in precedence] for k,v in definitions.items()
                  if sum(t["class"] in precedence for t in v) > 1}
    dispatch_routes = []
    dispatch_path = root / "screen_recorder/gui_dispatch.py"
    if dispatch_path.is_file():
        for node in ast.parse(dispatch_path.read_text(encoding="utf-8-sig")).body:
            if isinstance(node, ast.Assign):
                names = [target.id for target in node.targets if isinstance(target, ast.Name)]
                for name in names:
                    if name in ("ACTION_METHODS", "RESULT_METHODS"):
                        for event, target in ast.literal_eval(node.value).items():
                            dispatch_routes.append({"event": event, "target": target, "table": name})
    return {"build": build, "gui_dispatch_routes": dispatch_routes, "limitations": "Static AST only; map hashes normalize UTF-8/LF, exact raw hashes belong to verification reports. Literal getattr/setattr/hasattr/delattr and simple module-return delegations are separately indexed; aliases, computed names, dynamic callbacks, "
            "super(), component call targets and runtime ownership require manual verification. "
            "Self fields from different classes may share names; readers/writers are not proof of ownership.",
            "app_mixin_order": mro, "modules": modules, "mro_collisions": collisions,
            "self_attributes": {k: {mode: sorted(values) for mode,values in v.items()} for k,v in sorted(state.items())},
            "self_calls": calls, "literal_dynamic_refs": dynamic_refs, "delegations": delegations}


def render(data: dict) -> str:
    lines = ["# Generated source map", "", f"Build: `{data['build']}`.",
             "", "Generated by `python scripts/generate_code_map.py`. Do not edit by hand.",
             "", data["limitations"], "", "Full symbols, signatures, field references and call candidates: "
             "[source_index.json](source_index.json).", "", "| Module | Lines | Symbols |", "|---|---:|---:|"]
    for path, m in data["modules"].items():
        lines.append(f"| `{path}` | {m['lines']} | {len(m['symbols'])} |")
    lines += ["", "## MRO", "", " → ".join(data["app_mixin_order"]), "",
              "## Largest modules", ""]
    for path,m in sorted(data["modules"].items(),key=lambda x:-x[1]["lines"])[:10]:
        lines.append(f"- `{path}` — {m['lines']} lines")
    lines += ["", "## Shared-state navigation", "",
              "Search the JSON `self_attributes` for direct readers/writers and `self_calls` for call candidates.",
              f"Static references: {len(data['self_attributes'])} attribute names, {len(data['self_calls'])} call sites.",
              f"Mixin name collisions: {len(data['mro_collisions'])}.",
              f"Literal dynamic references: {len(data['literal_dynamic_refs'])}; explicit module delegations: {len(data['delegations'])}.",
              f"Literal GUI dispatch routes: {len(data.get('gui_dispatch_routes', []))}.",
              "Use scripts/inspect_project.py for bounded queries.", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = analyze(ROOT)
    target = ROOT / "Docs" / "generated"
    outputs = {"source_index.json": json.dumps(data, ensure_ascii=False, indent=2) + "\n",
               "CODE_MAP.md": render(data)}
    if args.check:
        stale = [name for name, body in outputs.items()
                 if not (target/name).is_file() or (target/name).read_text(encoding="utf-8") != body]
        print("STALE:", stale)
        return int(bool(stale))
    target.mkdir(parents=True, exist_ok=True)
    for name, body in outputs.items():
        (target/name).write_text(body, encoding="utf-8", newline="\n")
    print("SOURCE_MAP:", len(data["modules"]), "modules", len(data["self_calls"]), "calls")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
