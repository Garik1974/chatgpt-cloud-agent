"""Passive Python AST facts; only fixed public names, spans and categories out.

No source imports, calls, bytecode, values, arbitrary identifiers or value hashes
are emitted or executed. This is evidence collection, never a finding waiver.
"""
import ast
import bisect
import collections
import re

PUBLIC_MODULES = frozenset(("secrets", "os", "random", "pathlib", "json", "re", "sys", "base64", "hashlib", "shutil"))
PUBLIC_CALLS = frozenset(("secrets.token_hex", "secrets.token_bytes", "secrets.token_urlsafe", "secrets.randbits",
                         "os.urandom", "random.randbytes", "pathlib.Path", "hashlib.sha256", "hashlib.sha1"))
GENERATOR_CALLS = frozenset(("secrets.token_hex", "secrets.token_bytes", "secrets.token_urlsafe", "os.urandom"))
FIELD_CLASSES = frozenset(("cookie", "password", "authorization", "secret", "key", "token", "ambiguous", "environment_key", "hmac_key"))
DYNAMIC_CALLS = frozenset(("exec", "eval", "globals", "locals", "vars", "setattr", "delattr", "__import__", "getattr"))


def require(condition, code):
    if not condition:
        raise ValueError(code)


def analyze_python(text, findings, v3):
    require(isinstance(text, str) and len(text) <= 20000 and len(findings) <= 256, "python_fact_input_budget")
    tree = ast.parse(text, filename="exact_review_source.py", mode="exec")
    nodes = list(ast.walk(tree))
    require(len(nodes) <= 10000, "python_ast_node_budget")
    lines = text.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    parents = {child: node for node in nodes for child in ast.iter_child_nodes(node)}

    def offset(line, byte_column):
        require(1 <= line <= len(lines) and 0 <= byte_column <= len(lines[line - 1].encode("utf-8")), "ast_span_invalid")
        return starts[line - 1] + len(lines[line - 1].encode("utf-8")[:byte_column].decode("utf-8"))

    def extent(node):
        if not hasattr(node, "lineno") or not hasattr(node, "end_lineno"):
            return None
        return offset(node.lineno, node.col_offset), offset(node.end_lineno, node.end_col_offset)

    def visible_span(bounds):
        start, end = bounds
        line = bisect.bisect_right(starts, start)
        end_line = bisect.bisect_right(starts, end)
        if end_line > len(lines):
            end_line = len(lines)
        return {"start_line": line, "start_column": start - starts[line - 1] + 1,
                "end_line": end_line, "end_column_exclusive": end - starts[end_line - 1] + 1,
                "source_span_chars": end - start}

    def contains(container, child):
        return container is not None and container[0] <= child[0] and child[1] <= container[1]

    imports, definitions = [], collections.defaultdict(list)
    for node in sorted((n for n in nodes if isinstance(n, (ast.Import, ast.ImportFrom))), key=lambda n: (n.lineno, n.col_offset)):
        for alias in node.names:
            if isinstance(node, ast.Import):
                local = alias.asname or alias.name.split(".")[0]
                canonical_name = alias.name
                shown = canonical_name if canonical_name in PUBLIC_MODULES else "other_redacted_module"
            else:
                local = alias.asname or alias.name
                canonical_name = (node.module or "") + "." + alias.name if node.level == 0 else ""
                shown = canonical_name if canonical_name in PUBLIC_CALLS else "other_redacted_import"
            record = {"import_id": len(imports) + 1, "line": node.lineno, "import_form": type(node).__name__,
                      "public_import_class": shown, "module_level": parents.get(node) is tree,
                      "local_alias_name_output": False, "star_import": alias.name == "*"}
            imports.append(record)
            definitions[local].append((canonical_name, record))
    name_writes, attribute_writes = collections.Counter(), collections.Counter()
    subscript_writes, unsupported_member_calls = collections.Counter(), collections.Counter()

    def root_name(node):
        while isinstance(node, (ast.Attribute, ast.Subscript)):
            node = node.value
        return node.id if isinstance(node, ast.Name) else None

    for node in nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            name_writes[node.id] += 1
        elif isinstance(node, ast.arg):
            name_writes[node.arg] += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name_writes[node.name] += 1
        elif isinstance(node, ast.ExceptHandler) and node.name:
            name_writes[node.name] += 1
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            name_writes[node.name] += 1
        elif isinstance(node, ast.MatchMapping) and node.rest:
            name_writes[node.rest] += 1
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
            base = root_name(node)
            if base:
                attribute_writes[base] += 1
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, (ast.Store, ast.Del)):
            base = root_name(node)
            if base:
                subscript_writes[base] += 1
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            attributes, base = [], node.func
            while isinstance(base, ast.Attribute):
                attributes.insert(0, base.attr)
                base = base.value
            if isinstance(base, ast.Name) and len(definitions.get(base.id, [])) == 1:
                candidate = ".".join([definitions[base.id][0][0], *attributes])
                if candidate not in PUBLIC_CALLS:
                    unsupported_member_calls[base.id] += 1
    dynamic = sorted({node.id if isinstance(node, ast.Name) else node.attr for node in nodes
                      if (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in DYNAMIC_CALLS)
                      or (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load) and node.attr in DYNAMIC_CALLS)})
    dynamic_builtin_namespace = any(isinstance(node, ast.Name) and node.id == "__builtins__" for node in nodes)

    def public_callee(call):
        if not isinstance(call, ast.Call):
            return {"class": "not_a_call"}
        attributes, base = [], call.func
        while isinstance(base, ast.Attribute):
            attributes.insert(0, base.attr)
            base = base.value
        if not isinstance(base, ast.Name) or len(definitions.get(base.id, [])) != 1:
            return {"class": "unresolved_redacted_callee", "import_binding_uniquely_resolved": False}
        canonical_name, definition = definitions[base.id][0]
        resolved = ".".join([canonical_name, *attributes])
        recognized = resolved in PUBLIC_CALLS
        precedes = definition["line"] < call.lineno
        unchanged = (definition["module_level"] and precedes and not name_writes[base.id]
                     and not attribute_writes[base.id] and not subscript_writes[base.id]
                     and not unsupported_member_calls[base.id] and not dynamic and not dynamic_builtin_namespace
                     and not any(r["star_import"] for r in imports))
        return {"class": "fixed_public_api" if recognized else "other_redacted_imported_callee",
                "public_api": resolved if recognized else None, "import_id": definition["import_id"],
                "import_binding_uniquely_resolved": True, "import_at_module_level": definition["module_level"],
                "import_precedes_call_in_source_order": precedes,
                "same_file_name_rebinding_count": name_writes[base.id], "same_file_module_attribute_write_count": attribute_writes[base.id],
                "same_file_import_root_subscript_write_count": subscript_writes[base.id],
                "same_file_unsupported_import_member_call_count": unsupported_member_calls[base.id],
                "same_file_binding_unchanged_by_observed_syntax": unchanged,
                "recognized_random_token_api_syntax": recognized and resolved in GENERATOR_CALLS,
                "runtime_import_origin_not_executed_or_verified": True,
                "argument_count": len(call.args), "keyword_count": len(call.keywords),
                "argument_ast_types": [type(a).__name__ for a in call.args],
                "first_argument_is_positive_integer_literal": bool(call.args and isinstance(call.args[0], ast.Constant)
                    and type(call.args[0].value) is int and call.args[0].value > 0),
                "argument_values_output": False}

    assignments, assignment_nodes, native_literals, statements = [], [], [], []
    for node in sorted((n for n in nodes if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr))), key=lambda n: (n.lineno, n.col_offset)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        categories = set()
        for target in targets:
            for child in ast.walk(target):
                if isinstance(child, (ast.Name, ast.Attribute)):
                    category = v3["_classify"](child.id if isinstance(child, ast.Name) else child.attr)
                    if category in FIELD_CLASSES:
                        categories.add(category)
        value = node.value
        record = {"assignment_id": len(assignments) + 1, "ast_type": type(node).__name__, "span": visible_span(extent(node)),
                  "rhs_span": visible_span(extent(value)) if value is not None else None,
                  "rhs_ast_type": type(value).__name__ if value is not None else None,
                  "target_field_classes": sorted(categories), "target_count": len(targets),
                  "rhs_is_direct_string_or_bytes_constant": isinstance(value, ast.Constant) and isinstance(value.value, (str, bytes)),
                  "rhs_is_direct_number_constant": isinstance(value, ast.Constant) and type(value.value) in {int, float, complex},
                  "callee": public_callee(value), "source_values_or_identifiers_output": False}
        assignments.append(record)
        assignment_nodes.append((node, record))
    for node in nodes:
        if isinstance(node, (ast.Constant, ast.JoinedStr)):
            native_literals.append((extent(node), node))
        if isinstance(node, ast.stmt) and extent(node):
            statements.append((extent(node), type(node).__name__))
    sensitive = [(node, record) for node, record in assignment_nodes if record["target_field_classes"]]
    tokens, comments, errors = v3["_lex"](text, js=False, sql=False)
    pairs = v3["_pairs"](tokens)
    lexical_literals = collections.defaultdict(list)
    for number, token in enumerate(tokens):
        if token.kind not in {"string", "number"}:
            continue
        value = v3["_unquote"](token) if token.kind == "string" else token.value
        line = bisect.bisect_right(starts, token.start)
        lexical_literals[(line, len(value))].append((number, token))
    mappings = []
    for number, finding in enumerate(findings):
        line, length = finding.get("line"), finding.get("literal_length")
        candidates = []
        if finding["rule"] == "secret.v3.unquoted_assignment":
            for node, record in assignment_nodes:
                if node.value is not None:
                    bounds = extent(node.value)
                    if node.value.lineno == line and bounds[1] - bounds[0] == length:
                        candidates.append({"match_basis": "native_python_rhs_span_exact_line_and_length", "span": visible_span(bounds),
                            "ast_type": type(node.value).__name__, "true_assignment_id": record["assignment_id"],
                            "true_assignment_target_classes": record["target_field_classes"], "rhs_is_expression_not_unquoted_config_value": not isinstance(node.value, ast.Constant),
                            "callee": record["callee"]})
        else:
            for token_index, token in lexical_literals.get((line, length), []):
                bounds = token.start, token.end
                owners = [(n, r) for n, r in assignment_nodes if n.value is not None and contains(extent(n.value), bounds)]
                owners.sort(key=lambda pair: extent(pair[0])[1] - extent(pair[0])[0])
                literals = [(e, n) for e, n in native_literals if contains(e, bounds)]
                literal_types = sorted({type(n).__name__ for e, n in literals})
                statement = sorted(((e, kind) for e, kind in statements if contains(e, bounds)), key=lambda pair: pair[0][1] - pair[0][0])
                sensitive_owners = [r["assignment_id"] for n, r in sensitive if n.value is not None and contains(extent(n.value), bounds)]
                candidates.append({"match_basis": "same_frozen_lexer_line_and_literal_length_then_native_ast_containment",
                    "span": visible_span(bounds), "lexical_token_kind": token.kind,
                    "native_literal_node_types": literal_types, "native_literal_ast_node_present": bool(literals),
                    "enclosing_statement_type": statement[0][1] if statement else None,
                    "innermost_assignment_id": owners[0][1]["assignment_id"] if owners else None,
                    "innermost_assignment_target_classes": owners[0][1]["target_field_classes"] if owners else [],
                    "inside_sensitive_rhs_assignment_ids": sensitive_owners,
                    "number_as_call_argument_in_sensitive_rhs": token.kind == "number" and any(isinstance(n.value, ast.Call) and contains(extent(n.value), bounds) for n, r in sensitive),
                    "literal_values_output": False})
        mappings.append({"finding_index": finding.get("finding_index", number), "prior_finding": finding,
            "prior_finding_retained": True, "finding_has_no_character_offset": True,
            "native_candidate_count": len(candidates), "candidate_mapping_unique": len(candidates) == 1,
            "candidate_list_truncated": len(candidates) > 64, "candidates": candidates[:64],
            "mapping_is_not_a_secret_clearance": True})
    boundaries = []
    for node, record in sensitive:
        native = extent(node.value) if node.value is not None else None
        if native is None:
            continue
        for index, token in enumerate(tokens):
            if token.value == "=" and index + 1 < len(tokens) and token.end <= native[0] and token.start >= extent(node)[0]:
                end = v3["_expression_end"](tokens, index + 1, pairs)
                if end <= index + 1:
                    continue
                lexical = tokens[index + 1].start, tokens[end - 1].end
                crossing = [r["assignment_id"] for n, r in assignment_nodes if n is not node and extent(n)[0] >= native[1] and contains(lexical, extent(n))]
                boundaries.append({"assignment_id": record["assignment_id"], "native_rhs_span": visible_span(native),
                    "frozen_lexical_rhs_span": visible_span(lexical), "lexical_end_exceeds_native_rhs": lexical[1] > native[1],
                    "other_native_assignments_fully_inside_lexical_rhs": crossing,
                    "recursive_literal_scan_executed": False, "expression_end_helper_only": True})
                break
    return {"schema": "online-store-python-native-ast-facts/v1", "ast_parsed_only": True,
        "ast_node_count": len(nodes), "project_code_executed": False, "source_imports_executed": False,
        "public_imports": imports, "dynamic_namespace_reference_classes": dynamic,
        "dynamic_builtin_namespace_reference": dynamic_builtin_namespace,
        "native_assignments": assignments, "sensitive_native_assignment_count": len(sensitive),
        "finding_mappings": mappings, "mapped_finding_count": len(mappings),
        "findings_with_no_native_candidate": sum(r["native_candidate_count"] == 0 for r in mappings),
        "findings_with_multiple_native_candidates": sum(r["native_candidate_count"] > 1 for r in mappings),
        "sensitive_expression_boundary_comparison": boundaries,
        "cheap_frozen_lexer_token_count": len(tokens), "cheap_frozen_lexer_error_count": len(errors),
        "all_prior_findings_retained": True, "finding_waivers": 0, "target_export_approved": False,
        "raw_source_values_identifiers_or_literal_hashes_output": False,
        "runtime_safety_or_import_origin_not_proven": True}
