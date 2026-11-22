"""Passive exact-byte JS/HTML metadata. No I/O, execution, network or clearance."""
import bisect
from collections import Counter
import html
import re


def require(ok, code):
    if not ok:
        raise ValueError(code)


def shape(value, unused):
    return {"chars": len(value), "ascii_letters": sum(c.isascii() and c.isalpha() for c in value),
            "digits": sum(c.isdigit() for c in value), "spaces": sum(c.isspace() for c in value),
            "line_breaks": value.count("\n"), "values_output": False}


def html_parser(text, v3, predicates, owners):
    parser = owners["HtmlOwners"](text, {"value_shape": shape}, v3,
        {"literal_roles": lambda value, unused, scanner: predicates["literal_facts"](value, scanner)})
    parser.feed(text)
    parser.close()
    require(not parser.errors and not any(r.get("closed") is False for r in parser.regions),
            "external14_native_html_incomplete")
    return parser


def additional_literal_facts(value, v3, roles):
    mask = "*xX•●▪·"
    chunks = re.split("[" + re.escape(mask) + "]+", value)
    remainder = [c for c in chunks if c]
    return {"standard_svg_namespace": value == "http://www.w3.org/2000/svg",
        "mask_run_lengths": [len(m.group()) for m in re.finditer("[" + re.escape(mask) + "]+", value)],
        "nonmask_chunk_count": len(remainder),
        "nonmask_chunks": [{"chars": len(c), "all_decimal_digits": c.isdecimal(),
            "simple_digits": bool(c) and (len(set(c)) == 1 or c in
                ("123", "1234", "12345", "123456", "1234567", "12345678", "123456789", "0123456789")),
            "fixed_fixture_word": c.casefold() in roles["FIXTURE_WORDS"],
            "fixed_fixture_marker": c.casefold() in roles["FIXTURE_MARKERS"]} for c in remainder],
        "mask_shape_alone_is_not_clearance": True,
        "full_literal_roles": roles["string_roles"](value, v3), "values_output": False}


def binder_facts(view, local_offsets, binder_module):
    """Expose actual lexical origins and dependencies; unsupported syntax stays visible."""
    binding = binder_module["Binder"](view)
    origins, pending = [], []
    for offset in sorted(set(local_offsets)):
        index = view.at(offset)
        if index is None:
            origins.append({"char_offset": offset, "token_resolved": False})
            continue
        token = view.tokens[index]
        start = index + 1 if token.value in (":", "=", "return") else index
        if token.kind == "identifier" and index + 1 < len(view.tokens) and view.tokens[index + 1].value in (":", "="):
            start = index + 2
        end = binding.expr_end(start)
        origins.append({"char_offset": offset, "token_resolved": True,
            "token": binding.token(index), "context": view.context(index, 10),
            "expression": binding.region(start, end),
            "scope_chain": binding.ancestors(binding.scopes[index])})
        pending.append((start, end))
        if token.kind in ("string", "number") and index >= 2 and view.tokens[index - 1].value == "=":
            pending.append((index - 2, index - 1))
    found, rounds = {}, 0
    while pending and len(found) < 48 and rounds < 6:
        active, pending = pending, []
        rounds += 1
        for left, right in active:
            for i in range(left, right):
                if not binding.is_reference(i) and i not in binding.decl_indexes:
                    continue
                key = binding.resolve(i)
                if key is None or key in found:
                    continue
                fact, dependencies = binding.binding(key)
                found[key] = fact
                pending.extend(dependencies)
                if len(found) >= 48:
                    break
            if len(found) >= 48:
                break
    return {"origins": origins, "bindings": list(found.values()), "dependency_rounds": rounds,
        "dependency_limit_reached": bool(pending), "lexical_error_codes": sorted({e[0] for e in view.errors}),
        "scope_policy": "traditional_function_parameters_and_var_unsupported_syntax_reported",
        "runtime_binding_proof_claimed": False, "source_names_and_values_output": False}


def owner_fact(text, offset, parser, v3, predicates, roles, views):
    owner = parser.owner(offset)
    if owner is None:
        return {"owner_resolved": False, "char_offset": offset}
    out = {"owner_resolved": True, "char_offset": offset, "native_owner": owner}
    kind = owner["owner_kind"]
    if kind == "attribute" and owner.get("value_present"):
        value = html.unescape(text[owner["value_start_char"]:owner["value_end_char"]])
        name = text[owner["name_start_char"]:owner["name_end_char"]].lower()
        out["attribute_name_class"] = v3["_classify"](name)
        out["attribute_value_facts"] = predicates["literal_facts"](value, v3)
        out["additional_literal_facts"] = additional_literal_facts(value, v3, roles)
    elif kind == "script_body":
        key = (owner["char_start"], owner["char_end"])
        if key not in views:
            views[key] = predicates["LexicalView"](text[key[0]:key[1]], v3)
        view = views[key]
        index = view.at(offset - key[0])
        out["native_token_resolved"] = index is not None
        if index is not None:
            out["anchor"] = roles["analyze_anchor"](view, index)
            out["context"] = view.context(index, 10)
            if view.tokens[index].kind == "string":
                value = v3["_unquote"](view.tokens[index])
                out["additional_literal_facts"] = additional_literal_facts(value, v3, roles)
    return out


def help_passive(raw, row, v3, predicates, roles, owners, binder_module):
    """Exhaustive candidate/owner metadata, without rerunning expensive V3 recursion."""
    text = raw.decode("utf-8")
    require(text.encode("utf-8") == raw and v3["_decode"](raw) == text, "external14_help_utf8_mapping")
    parser = html_parser(text, v3, predicates, owners)
    tokens, comments, errors = v3["_lex"](text, js=False, sql=False)
    require(not errors, "external14_help_original_lexer_errors")
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    line_of = lambda offset: bisect.bisect_right(starts, offset)
    views, candidates, origins = {}, [], []
    for finding_index, finding in enumerate(row["prior_findings"]):
        if "literal_length" not in finding:
            candidates.append({"finding_index": finding_index, "rule": finding["rule"],
                "literal_candidate_enumeration_applicable": False,
                "finding_preserved_for_origin_and_native_boundary_review": True})
            continue
        positions = [i for i, token in enumerate(tokens) if token.kind in ("string", "number")
            and line_of(token.start) == finding["line"]
            and len(v3["_unquote"](token) if token.kind == "string" else token.value) == finding["literal_length"]]
        require(len(positions) <= 256, "external14_help_candidate_bound")
        candidates.append({"finding_index": finding_index, "rule": finding["rule"],
            "line": finding["line"], "candidate_token_count": len(positions),
            "candidate_list_complete_for_original_document_lexer": True,
            "exact_emission_identity_claimed": False,
            "candidates": [{"document_token_index": i,
                **owner_fact(text, tokens[i].start, parser, v3, predicates, roles, views)} for i in positions]})
    for i, token in enumerate(tokens[:-1]):
        if token.kind not in ("identifier", "string"):
            continue
        name = v3["_unquote"](token) if token.kind == "string" else token.value
        field = v3["_classify"](name)
        if field and tokens[i + 1].value in ("=", ":"):
            origins.append({"document_token_index": i, "field_class": field,
                "operator": tokens[i + 1].value, "line": line_of(token.start),
                **owner_fact(text, tokens[i + 1].start, parser, v3, predicates, roles, views)})
    require(len(origins) <= 512, "external14_help_origin_bound")
    regions = [r for r in parser.regions if r["owner_kind"] in ("script_body", "style_body")]
    region_facts = []
    for region in regions:
        left, right = region["char_start"], region["char_end"]
        if left == right:
            region_facts.append({"region": region, "empty": True})
            continue
        if region["owner_kind"] == "script_body":
            key = (left, right)
            view = views.setdefault(key, predicates["LexicalView"](text[left:right], v3))
            offsets = [o["char_offset"] - left for o in origins if left <= o["char_offset"] < right]
            region_facts.append({"region": region, "token_count": len(view.tokens),
                "sensitive_document_origins_inside_region": len(offsets),
                "binding_facts": binder_facts(view, offsets, binder_module) if offsets else None,
                "lexical_error_codes": sorted({e[0] for e in view.errors})})
        else:
            region_facts.append({"region": region, "css_not_javascript": True,
                "content_chars": right - left})
    return {"schema": "online-store-help-native-static-review/v1", "repository_path": row["repository_path"],
        "source_sha256": row["sha256"], "full_original_findings": row["prior_findings"],
        "candidate_owner_facts": candidates, "sensitive_document_origins": origins,
        "native_regions": region_facts, "document_comment_count": len(comments),
        "native_html_region_count": len(parser.regions), "native_html_parser_errors": parser.errors,
        "source_scanners_executed": 0, "analysis_differs_from_original_whole_document_recursion": True,
        "full_original_finding_set_retained_without_projection": True,
        "cross_region_scanner_bindings_are_not_native_javascript_bindings": True,
        "candidate_matching_is_not_unique_emission_proof": True,
        "all_original_holds_retained": True, "transfer_allowed": False,
        "source_values_or_individual_value_hashes_output": False}


def passive(raw, row, modules):
    v3, predicates, roles = (modules[n] for n in ("scan_secrets_v3.py", "followup_predicates.py", "role_completion_predicates.py"))
    if row["probe_kind"] == "help_static":
        return help_passive(raw, row, v3, predicates, roles, modules["native_html_owners.py"], modules["js_origin_bindings.py"])
    result = (modules["html22_role_facts.py"]["probe"](raw, row, v3, predicates, roles)
              if row["probe_kind"] == "coins_roles" else roles["probe"](raw, row, v3, predicates))
    text = raw.decode("utf-8")
    views, extra = {}, []
    for request in row["requests"]:
        left, right = request.get("region_start", 0), request.get("region_end", len(text))
        key = (left, right)
        if key not in views:
            views[key] = predicates["LexicalView"](text[left:right], v3)
        view = views[key]
        index = request["expected_token_index"]
        require(0 <= index < len(view.tokens), "external14_private_role_token_bound")
        token = view.tokens[index]
        if token.kind == "string":
            value = v3["_unquote"](token)
            matching_properties = [i for i, t in enumerate(view.tokens[:-1])
                if t.kind == "identifier" and t.value == value and view.tokens[i + 1].value == ":"]
            extra.append({"request_index": request["request_index"], "finding_indexes": request["finding_indexes"],
                "extra_literal_facts": additional_literal_facts(value, v3, roles),
                "literal_equals_native_property_identifier_count": len(matching_properties),
                "property_identifier_token_indexes": matching_properties[:128],
                "property_identifier_list_complete": len(matching_properties) <= 128})
    result["additional_private_literal_roles"] = extra
    if row["probe_kind"] == "coins_roles":
        request = row["password_origin_request"]
        left, right = request["region_start"], request["region_end"]
        view = views.setdefault((left, right), predicates["LexicalView"](text[left:right], v3))
        result["password_origin_lexical_bindings"] = binder_facts(view,
            [request["scan_origin_offset"] - left], modules["js_origin_bindings.py"])
    return result


def exact_javascript(raw, row, modules):
    memo, trace, predicates, roles = (modules[n] for n in
        ("scan_secrets_v3_memo2.py", "memo2_semantic_trace.py", "followup_predicates.py", "role_completion_predicates.py"))
    expected = [f for f in row["prior_findings"] if f["rule"].startswith("secret.v3.")]
    observed = trace["trace_memo2"](row["repository_path"], raw, memo, trace["finding_digests"](expected))
    require(observed["findings"] == expected, "external14_exact_original_v3_findings_differ")
    view = predicates["LexicalView"](raw.decode("utf-8"), memo)
    facts, origins = [], set()
    full_indexes = [i for i, f in enumerate(row["prior_findings"]) if f["rule"].startswith("secret.v3.")]
    for emission in observed["emissions"]:
        index = view.at(emission["char_offset"])
        require(index is not None, "external14_exact_emission_native_token_missing")
        fact = roles["analyze_anchor"](view, index)
        fact.update({"full_finding_index": full_indexes[emission["finding_index"]],
            "exact_emission": emission, "context": view.context(index, 10),
            "binding_uses": view.binding_uses(index), "native_boundary": view.native_boundary(index)})
        if view.tokens[index].kind == "string":
            fact["additional_private_literal_roles"] = additional_literal_facts(memo["_unquote"](view.tokens[index]), memo, roles)
        facts.append(fact)
        origins.add(emission["scan_origin_offset"])
    return {"schema": "online-store-external-exact-memo2-role-review/v1",
        "repository_path": row["repository_path"], "source_sha256": row["sha256"],
        "full_original_findings": row["prior_findings"], "exact_v3_findings": observed["findings"],
        "exact_emissions": observed["emissions"], "exact_role_facts": facts,
        "origin_lexical_bindings": binder_facts(view, origins, modules["js_origin_bindings.py"]),
        "memo2_trace_metadata": {k:v for k,v in observed.items() if k not in ("findings", "emissions")},
        "non_v3_full_finding_indexes_retained": [i for i, f in enumerate(row["prior_findings"]) if not f["rule"].startswith("secret.v3.")],
        "all_fresh_memo2_findings_equal_historical_original_v3": True,
        "fresh_original_v3_executed": False, "other_frozen_gates_repeated_this_job": False,
        "all_original_holds_retained": True, "transfer_allowed": False,
        "source_values_or_individual_value_hashes_output": False}
