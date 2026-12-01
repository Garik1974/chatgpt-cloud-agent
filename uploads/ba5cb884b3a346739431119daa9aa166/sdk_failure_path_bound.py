"""INERT local SDK source inspection: no SDK method, broker, HTTP or config call."""
import ast, contextlib, hashlib, inspect, json, os, re, textwrap, time
from datetime import datetime, timezone
from pathlib import Path
JOB_ID = 'ba5cb884b3a346739431119daa9aa166'
MAX_SOURCE_BYTES, MAX_REPORT_BYTES = 49152, 65536
class Stop(Exception): pass
class Quiet:
    def write(self, value): return len(value)
    def flush(self): pass
def require(value, code):
    if not value: raise Stop(code)
def function(obj):
    if isinstance(obj, (staticmethod, classmethod)): obj = obj.__func__
    require(inspect.isfunction(obj), "STATIC_PYTHON_FUNCTION_REQUIRED")
    return obj
def signature(obj):
    try:
        sig = inspect.signature(obj, follow_wrapped=False, eval_str=False)
        return [{"name": n, "kind": p.kind.name, "required": p.default is inspect.Parameter.empty}
                for n, p in sig.parameters.items()]
    except (TypeError, ValueError): return None
def calls(tree):
    result = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call): continue
        if isinstance(n.func, ast.Name): result.append(("global", n.func.id))
        elif isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name):
            if n.func.value.id in ("self", "cls"): result.append(("method", n.func.attr))
    return list(dict.fromkeys(result))
def run():
    started, out = time.monotonic(), None
    report = {"schema": "ap008-sdk-failure-path-static-contract/v1", "job_id": JOB_ID,
              "status": "started", "sources": {}, "source_bytes": 0, "sdk_calls": 0,
              "http_requests": 0, "database_requests": 0, "site_writes": 0,
              "key_or_config_reads": 0, "live_exception_inspections": 0,
              "scope_matches": {}, "errors": [], "wrapper_count": 0}
    def capture(label, obj, depth):
        require(time.monotonic() - started < 30, "DEADLINE")
        require(inspect.isclass(obj) or inspect.isfunction(obj), "SOURCE_OBJECT_SHAPE")
        with contextlib.redirect_stdout(Quiet()), contextlib.redirect_stderr(Quiet()):
            src = inspect.getsource(obj)
        raw = src.encode("utf-8")
        require(0 < len(raw) <= 32768 and report["source_bytes"] + len(raw) <= MAX_SOURCE_BYTES, "SOURCE_LIMIT")
        tree = ast.parse(textwrap.dedent(src))
        require(len(tree.body) == 1 and isinstance(tree.body[0], (ast.ClassDef, ast.FunctionDef)), "ONE_DEFINITION_REQUIRED")
        item = {"source": src, "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                "depth": depth, "signature_without_defaults_or_annotations": signature(obj),
                "static_call_names": calls(tree)}
        if inspect.isclass(obj):
            item["declared_public_self_assignment_names"] = sorted({n.attr for n in ast.walk(tree)
                if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)
                and isinstance(n.value, ast.Name) and n.value.id == "self" and not n.attr.startswith("_")})
            item["base_class_names"] = [b.id if isinstance(b, ast.Name) else "OMITTED" for b in tree.body[0].bases]
        report["sources"][label], report["source_bytes"] = item, report["source_bytes"] + len(raw)
        return calls(tree)
    try:
        require(re.fullmatch(r"[0-9a-f]{32}", JOB_ID) is not None, "ROOT_JOB_BINDING_REQUIRED")
        for name, expected in {"CLOUD_AGENT_JOB_ID": JOB_ID, "CLOUD_AGENT_STREAM_ID": "stream_224b355297",
                "CLOUD_AGENT_REPOSITORY": "Garik1974/chatgpt-cloud-agent", "CLOUD_AGENT_BRANCH": "main"}.items():
            report["scope_matches"][name] = os.environ.get(name) == expected
            require(report["scope_matches"][name], "SCOPE_MISMATCH")
        root = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
        require(root.is_absolute() and root.is_dir() and not root.is_symlink(), "OUTPUT_ROOT")
        out = root / ("sdk_failure_contract_" + JOB_ID)
        out.mkdir(exist_ok=False)
        with contextlib.redirect_stdout(Quiet()), contextlib.redirect_stderr(Quiet()):
            import sbx
        api = inspect.getattr_static(sbx, "files_v2")
        owner = api if (inspect.ismodule(api) or inspect.isclass(api)) else type(api)
        capture("sbx.files_v2._data", function(inspect.getattr_static(owner, "_data")), 0)
        # The exact object reference is the delegate observed in the preceding contract.
        # Its type alone selects method source; no instance fields/config values are exported.
        legacy = inspect.getattr_static(api, "_legacy")
        report["legacy_matches_public_files_alias"] = legacy is inspect.getattr_static(sbx, "files")
        legacy_calls = capture("sbx.files_v2._legacy._call",
            function(inspect.getattr_static(type(legacy), "_call")), 0)
        # Only these two wrappers are already named in the previously inspected php/site source.
        for wrapper in ("_broker_request", "_do"):
            if ("global", wrapper) in legacy_calls:
                capture("sbx." + wrapper, function(inspect.getattr_static(sbx, wrapper)), 1)
                report["wrapper_count"] += 1
        report["status"] = "PASS_STATIC_SOURCE_CONTRACT"
    except BaseException as exc:
        report["status"] = "STOPPED_STATIC_CONTRACT_NO_RETRY"
        report["errors"].append({"code": str(exc) if isinstance(exc, Stop) else "DETAILS_SUPPRESSED",
                                 "class": type(exc).__name__})
    finally:
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        report["limits"] = {"wrappers": 2, "wrapper_depth": 2, "source_bytes": MAX_SOURCE_BYTES,
                            "report_bytes": MAX_REPORT_BYTES, "deadline_seconds": 30}
        report["limitations"] = [
            "Static SDK source/signature only; no function invocation, module-global dump, instance-field values, exception values, config or secret environment values. The previously observed _legacy object reference is used only for method type and alias identity.",
            "Ordinary job-scope environment bindings are compared without exporting values; SDK import and inspect are local preparation.",
            "Only selected definitions retained; inspect may internally load their module source. No source file path is exported.",
            "Only _data and the observed _legacy._call plus its observed _broker_request/_do definitions; other routes remain unresolved.",
            "Public error-field names are static assignments, not evidence of live values or complete inherited/dynamic fields.",
            "Source contract may show error propagation, but cannot determine the actual prior failure cause or current bridge/handler state."
        ]
        encoded = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if len(encoded) > MAX_REPORT_BYTES:
            report.update(status="STOPPED_STATIC_CONTRACT_NO_RETRY", sources={}, source_bytes=0)
            report["errors"].append({"code": "REPORT_LIMIT", "class": "Stop"})
            encoded = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if out is not None:
            require(len(encoded) <= MAX_REPORT_BYTES, "REPORT_LIMIT")
            (out / "SDK_FAILURE_CONTRACT.json").write_bytes(encoded)
        print(json.dumps({"job_id": JOB_ID, "status": report["status"], "sdk_calls": 0,
                          "definitions": len(report["sources"]), "wrappers": report["wrapper_count"]}))
    return 0 if report["status"] == "PASS_STATIC_SOURCE_CONTRACT" else 2
if __name__ == "__main__": raise SystemExit(run())
