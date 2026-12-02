"""Read-only AST checks for intentionally stable architecture contracts."""
import ast
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def structural_hash(node):
    # Stable across supported Python versions: omit empty optional AST fields
    # and source locations rather than relying on ast.dump defaults.
    def normalize(value):
        if isinstance(value,ast.AST):
            return [type(value).__name__,{k:normalize(v) for k,v in ast.iter_fields(value) if v is not None and v!=[]}]
        if isinstance(value,list):
            return [normalize(v) for v in value]
        if isinstance(value,(bytes,complex)):
            return repr(value)
        return value
    return hashlib.sha256(json.dumps(normalize(node),sort_keys=True,ensure_ascii=True).encode()).hexdigest()

def check(root, overrides=None):
    overrides=overrides or {}
    policy=json.loads((root/"Docs/architecture_contract.json").read_text(encoding="utf-8"))
    errors=[]
    def tree(name):
        return ast.parse(overrides[name] if name in overrides else (root/name).read_text(encoding="utf-8-sig"),filename=name)
    for name,expected in policy["protected_ast_sha256"].items():
        actual=structural_hash(tree(name))
        if actual!=expected:errors.append("Protected AST changed: "+name)
    app=next(n for n in tree("screen_recorder/app.py").body if isinstance(n,ast.ClassDef) and n.name=="ScreenRecorderProWin11")
    if [ast.unparse(b) for b in app.bases]!=policy["app_direct_mixin_order"]:
        errors.append("App direct mixin order changed")
    for name,literals in policy["required_literals"].items():
        for key,expected in literals.items():
            assignments=[n.value for n in tree(name).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==key for t in n.targets)]
            if len(assignments)!=1 or not isinstance(assignments[0],ast.Constant) or type(assignments[0].value)!=type(expected) or assignments[0].value!=expected:
                errors.append(f"Required literal changed: {name}:{key}")
    for name,allowed in policy["pure_service_imports"].items():
        for n in ast.walk(tree(name)):
            if isinstance(n,ast.Import):
                imports=[x.name for x in n.names]
            elif isinstance(n,ast.ImportFrom):
                imports=[("."*n.level)+(n.module or "")]
            else:continue
            for module in imports:
                if module not in allowed:errors.append(f"Forbidden service import: {name}:{module}")
    # Tables use literal method names. Check that the methods exist in App mixin source,
    # without importing app or claiming dynamic MRO dispatch is proven by AST.
    methods=set()
    for path in (root/"screen_recorder/mixins").glob("*.py"):
        for n in ast.walk(tree(path.relative_to(root).as_posix())):
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):methods.add(n.name)
    dispatch=tree(policy["dispatch_module"])
    for table,count in policy["dispatch_tables"].items():
        matches=[n.value for n in dispatch.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==table for t in n.targets)]
        if len(matches)!=1:
            errors.append("Missing dispatch table: "+table);continue
        try:items=ast.literal_eval(matches[0])
        except (ValueError,TypeError):
            errors.append("Nonliteral dispatch table: "+table);continue
        if not isinstance(items,dict) or len(items)!=count or not all(isinstance(k,str) and isinstance(v,str) and v in methods for k,v in items.items()):
            errors.append("Invalid dispatch table: "+table)
    return errors

def main():
    errors=check(ROOT)
    for error in errors:print("ARCHITECTURE_ERROR:",error)
    print("ARCHITECTURE_CHECK:","FAIL" if errors else "PASS",f"({len(errors)} issues)")
    return int(bool(errors))

if __name__=="__main__":raise SystemExit(main())
