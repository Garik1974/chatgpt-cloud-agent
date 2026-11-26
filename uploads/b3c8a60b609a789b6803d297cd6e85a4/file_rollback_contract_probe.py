"""Read-only SDK contract discovery; no SDK methods or network calls.

Inspect only class method definitions for the known sbx.files/files_v2 service
objects. Never serialize instance state, defaults, annotations, module globals,
configuration, credentials, full module source, or raw exception text.

Call run_file_api_contract_probe(output_dir). The generated report is
diagnostic evidence, not an executable deletion recipe or a passed rollback.
"""
import ast
import hashlib
import inspect
import json
import os
import re
import textwrap
from pathlib import Path


EXPECTED_CONTEXT = {
    "CLOUD_AGENT_STREAM_ID": "stream_224b355297",
    "CLOUD_AGENT_REPOSITORY": "Garik1974/chatgpt-cloud-agent",
    "CLOUD_AGENT_BRANCH": "main",
    "CLOUD_AGENT_SITE_URL": "https://cc131013.tw1.ru",
}
SERVICE_NAMES = ("files", "files_v2")
SOURCE_NAMES = frozenset({
    "delete", "delete_file", "remove", "unlink", "fs", "operation", "operate",
    "call", "request", "execute", "_call", "_request", "_post", "_fs",
    "_operation", "__call__", "__getattr__", "__service_function__",
})
DISPATCH_NAME = re.compile(r"^_*(?:call|request|execute|operate|operation|fs|post|api|rpc|send|delete|remove|unlink)(?:_|$)")
FIELD_NAME = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
OPERATION_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,79}$")
OPERATION_FIELDS = frozenset({"operation", "op", "action", "method", "command", "cmd"})
OPERATION_WORDS = frozenset({"fs", "file", "files", "delete", "remove", "unlink", "backup", "restore"})
# Only public protocol vocabulary may survive AST constant redaction.
SAFE_LITERALS = frozenset({
    "", "GET", "POST", "HEAD", "DELETE", "PUT", "PATCH", "OPTIONS",
    "fs", "files", "file", "files_v2", "file_api", "site_files", "operation",
    "op", "action", "delete", "remove", "unlink", "rename", "move", "copy",
    "list", "stat", "hash", "path", "source", "destination", "target",
    "new_path", "recursive", "overwrite", "expected_sha256", "sha256",
    "expected_target_sha256", "backup", "backup_id", "backup_path", "backup_list",
    "backup_restore", "size", "size_bytes", "ok", "success", "outcome",
    "error", "error_code", "file_not_found", "items", "has_more", "cursor",
    "next_cursor", "params", "parameters", "payload", "data", "method",
})
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,100}$")
MAX_METHODS = 160
MAX_METHOD_SOURCE_BYTES = 24000
MAX_TOTAL_SOURCE_BYTES = 96000


class ContractProbeError(RuntimeError):
    pass


def _require(value, code):
    if not value:
        raise ContractProbeError(code)


class _SanitizeConstants(ast.NodeTransformer):
    def __init__(self, protocol_literals):
        self.protocol_literals = protocol_literals

    def visit_Constant(self, node):
        value = node.value
        if value is None or type(value) is bool:
            return node
        if isinstance(value, str) and value in self.protocol_literals:
            return node
        # No numeric/string/bytes constant from a method is exported merely
        # because it looks harmless. This is intentionally not executable code.
        return ast.copy_location(ast.Constant(value="<redacted-literal>"), node)

    def visit_arg(self, node):
        node.annotation = None
        node.type_comment = None
        return node

    def visit_FunctionDef(self, node):
        node.returns = None
        node.type_comment = None
        node.decorator_list = []
        if (node.body and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)):
            node.body = node.body[1:] or [ast.Pass()]
        return self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node):
        node.returns = None
        node.type_comment = None
        node.decorator_list = []
        if (node.body and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)):
            node.body = node.body[1:] or [ast.Pass()]
        return self.generic_visit(node)


def _method_definitions(service):
    """No getattr on arbitrary instance attributes or service invocation."""
    found = {}
    if inspect.isfunction(service):
        found["__service_function__"] = service
    elif inspect.ismethod(service):
        # Built-in Python bound-method metadata, never its instance (__self__).
        found["__service_function__"] = service.__func__
    elif inspect.isbuiltin(service):
        found["__service_function__"] = service
    classes = inspect.getmro(service if inspect.isclass(service) else type(service))
    _require(len(classes) <= 12, "sdk_class_hierarchy_too_large")
    for cls in classes:
        if cls is object:
            continue
        for name, raw in vars(cls).items():
            if name in found or not IDENTIFIER.fullmatch(name):
                continue
            if isinstance(raw, (staticmethod, classmethod)):
                raw = raw.__func__
            if inspect.isfunction(raw):
                found[name] = raw
    _require(len(found) <= MAX_METHODS, "sdk_method_inventory_too_large")
    return found


def _source_selected(name):
    return name in SOURCE_NAMES or DISPATCH_NAME.match(name) is not None


def _protocol_literals(tree):
    """Extract only static field names and semantically file-related operations.

    Field *names* come only from dictionary-key or subscript-key AST positions;
    dictionary values and all instance/module state remain excluded. Operations
    must be in an explicit operation field or a selected dispatcher argument and
    contain a file-operation word. No URL/path, high-entropy or free-text literal
    qualifies. This is evidence about definitions, not a supported-operation claim.
    """
    keys = set()
    operations = set()
    excluded_keys = 0

    def literal(node):
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None

    def field(node):
        nonlocal excluded_keys
        value = literal(node)
        if value is None:
            return None
        if (FIELD_NAME.fullmatch(value) and not re.fullmatch(r"[a-f0-9]{12,}", value)
                and (len(value) <= 24 or "_" in value)):
            keys.add(value)
            return value
        excluded_keys += 1
        return None

    def operation(node):
        value = literal(node)
        if value and OPERATION_NAME.fullmatch(value):
            words = set(re.split(r"[_.:-]", value.lower()))
            if words & OPERATION_WORDS:
                operations.add(value)

    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if field(key) in OPERATION_FIELDS:
                    operation(value)
        elif isinstance(node, ast.Subscript):
            field(node.slice)
        elif isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else (
                node.func.id if isinstance(node.func, ast.Name) else "")
            for keyword in node.keywords:
                if keyword.arg in OPERATION_FIELDS:
                    operation(keyword.value)
            if _source_selected(name):
                for arg in node.args[:2]:
                    operation(arg)
        elif isinstance(node, ast.Assign):
            if any(isinstance(target, ast.Name) and target.id in OPERATION_FIELDS for target in node.targets):
                operation(node.value)
    return {
        "static_field_names": sorted(keys),
        "static_file_operation_literals": sorted(operations),
        "excluded_non_protocol_field_literals": excluded_keys,
        "static_literals_do_not_prove_runtime_support": True,
    }, SAFE_LITERALS | keys | operations


def _signature(function):
    sig = inspect.signature(function, follow_wrapped=False)
    return [
        {"name": parameter.name, "kind": parameter.kind.name,
         "required": parameter.default is inspect.Parameter.empty}
        for parameter in sig.parameters.values()
        if parameter.name not in ("self", "cls")
    ]


def _redacted_source(function, source_budget):
    source = textwrap.dedent(inspect.getsource(function))
    raw = source.encode("utf-8")
    _require(len(raw) <= MAX_METHOD_SOURCE_BYTES, "sdk_method_source_too_large")
    _require(source_budget + len(raw) <= MAX_TOTAL_SOURCE_BYTES, "sdk_source_budget_exceeded")
    tree = ast.parse(source)
    _require(len(tree.body) == 1 and isinstance(tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef)),
             "sdk_source_not_single_method")
    digest = hashlib.sha256(raw).hexdigest()
    source = None
    raw_size = len(raw)
    raw = None
    metadata, protocol_literals = _protocol_literals(tree)
    sanitized = _SanitizeConstants(protocol_literals).visit(tree)
    ast.fix_missing_locations(sanitized)
    text = ast.unparse(sanitized)
    # A second AST pass checks that no non-whitelisted literal escaped.
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Constant):
            value = node.value
            _require(value is None or type(value) is bool
                     or isinstance(value, str) and (value in protocol_literals or value == "<redacted-literal>"),
                     "sdk_literal_redaction_incomplete")
    return {"source_size_bytes": raw_size, "source_sha256": digest, "static_protocol": metadata,
            "sanitized_source_not_executable": text,
            "non_protocol_constants_redacted": True}, source_budget + raw_size


def run_file_api_contract_probe(output_dir):
    import sbx

    _require(all(os.environ.get(k, "").rstrip("/") == value
                 for k, value in EXPECTED_CONTEXT.items()), "job_context_mismatch")
    job_id = os.environ.get("CLOUD_AGENT_JOB_ID", "")
    _require(re.fullmatch(r"[a-f0-9]{32}", job_id) is not None, "job_id_invalid")
    root = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"]).resolve()
    output = Path(output_dir).resolve()
    _require(output == root or root in output.parents, "output_outside_job_scope")
    _require(output.is_dir(), "output_directory_missing")
    destination = output / "file_rollback_contract.json"
    _require(not destination.exists(), "report_already_exists")
    report = {
        "schema": "viksale-file-rollback-contract-discovery/v1", "job_id": job_id,
        "stream_id": EXPECTED_CONTEXT["CLOUD_AGENT_STREAM_ID"], "status": "started",
        "site_requests": 0, "site_writes": False, "database_access": False,
        "browser_used": False, "sdk_methods_invoked": False,
        "instance_state_serialized": False, "credential_values_exported": False,
        "deletion_or_rollback_tested": False, "services": {},
    }
    source_budget = 0
    for service_name in SERVICE_NAMES:
        # Only the two known service objects are selected; configuration and
        # arbitrary module/instance attributes are never inspected or exported.
        service = inspect.getattr_static(sbx, service_name, None)
        entry = {"available": service is not None, "methods": [], "selected_method_source": {}}
        report["services"][service_name] = entry
        if service is None:
            continue
        entry["service_kind"] = (
            "function" if inspect.isfunction(service) else
            "bound_method" if inspect.ismethod(service) else
            "class" if inspect.isclass(service) else
            "builtin_function" if inspect.isbuiltin(service) else "object")
        try:
            definitions = _method_definitions(service)
        except Exception as exc:
            entry["inventory_error_type"] = type(exc).__name__
            if isinstance(exc, ContractProbeError):
                entry["inventory_error_code"] = str(exc)
            continue
        for name in sorted(definitions):
            function = definitions[name]
            if not name.startswith("_") or _source_selected(name):
                item = {"name": name}
                try:
                    item["parameters"] = _signature(function)
                except (TypeError, ValueError) as exc:
                    item["signature_error_type"] = type(exc).__name__
                entry["methods"].append(item)
            if _source_selected(name):
                try:
                    value, source_budget = _redacted_source(function, source_budget)
                    entry["selected_method_source"][name] = value
                except Exception as exc:
                    item = {"error_type": type(exc).__name__}
                    if isinstance(exc, ContractProbeError):
                        item["error_code"] = str(exc)
                    entry["selected_method_source"][name] = item
    report["status"] = "completed_read_only_introspection"
    report["source_bytes_inspected"] = source_budget
    with destination.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return report


if __name__ == "__main__":
    value = run_file_api_contract_probe(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
    print(json.dumps({"status": value["status"], "report": "file_rollback_contract.json"}))
