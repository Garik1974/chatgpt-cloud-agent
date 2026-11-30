#!/usr/bin/env python3
"""Isolated PHP 8.4 endpoint/library tests. No application HTTP, real PDO connection or configuration.

The exact two candidate files are copied unchanged. Only dependency files are
synthetic. PDO subclasses simulate success, silent failures and ambiguous writes;
this is not execution of SQL in MySQL and not live authentication acceptance.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = ["lib/owner/VsOwnerBank.php", "api/v7/admin-owner.php"]
LINT = [*CANDIDATES, "run_case.php", "api/v7/_lk_common.php", "lib/dash/VsDashAccess.php", "lib/owner/VsOwnerCore.php"]
VALID = {"name": "ИП Тестовый Получатель", "inn": "123456789012", "acc": "40802123456789012345", "bank": "Тестовый банк", "bik": "041234567", "corr": "30100123456789012567", "purpose": "Тестовый платёж, код {code}"}
BLANK = dict.fromkeys(VALID, "")
DEFAULT_PURPOSE = "Оплата проверки компании на ВикСейл по оферте, код {code}. НДС не облагается"

def check(ok, message):
    if not ok: raise AssertionError(message)

def pin(path):
    b = path.read_bytes()
    return {"size_bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(), "git_blob_sha": hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()}

def get(**overrides):
    return {"stored_fields": VALID, "settings": {"flag.company_pay": "1"}, **overrides}

def post(fields=None, **overrides):
    return get(get={"action": "payto_save"}, method="POST", input={"fields": VALID if fields is None else fields}, **overrides)

def error(r, http, code, *, no_writes=False, no_confirm=False):
    check(r["status"] == http, f"HTTP {r['status']} != {http}: {r['data']}")
    check(r["data"].get("error", {}).get("code") == code, f"Wrong error: {r['data']}")
    check(not any(k in r["data"] for k in ("ok", "ready", "flag", "fields")), "Error includes success fields")
    check(b"synthetic_private" not in r["body"] and b"synthetic_private" not in r["stderr"].encode(), "Private error detail leaked")
    if no_writes: check(r["writes"] == [], "Invalid/denied request changed synthetic state")
    if no_confirm: check(not any(t[0] == "confirm" for t in r["trace"]), "Invalid form consumed confirmation")

def success(r, *, ready=True, flag=True):
    check(r["status"] == 200, str(r["data"]))
    check(r["data"].get("ready") is ready and r["data"].get("flag") is flag, "Readiness/actual flag mismatch")

def saved(r, *, ready=True, flag=True):
    success(r, ready=ready, flag=flag)
    check(r["data"] == {"ok": True, "ready": ready, "flag": flag}, "Wrong save contract")
    check(len(r["writes"]) == 1 and r["writes"][0]["key"] == "payto.json", "Save changed unexpected settings")
    check([x[0] for x in r["trace"]].count("confirm") == 1, "Confirmation missing or repeated")
    check(["confirm", "owner64.payto", True] in r["trace"], "Always-confirm binding changed")
    check(["finance", "fin_payto", True] in r["trace"], "Finance gate changed")

class Harness:
    def __init__(self, php, options, work):
        self.php, self.options, self.work, self.calls = php, options, work, 0
        for name in ("api/v7", "lib/owner", "lib/dash", "sessions", "tmp"):
            (work / name).mkdir(parents=True, exist_ok=True)
        for rel in CANDIDATES:
            shutil.copyfile(ROOT / rel, work / rel)
            check(pin(ROOT / rel) == pin(work / rel), "Candidate changed in isolated copy")
        for src, dst in [("run_case.php", "run_case.php"), ("common_stub.php", "api/v7/_lk_common.php"), ("access_stub.php", "lib/dash/VsDashAccess.php"), ("core_stub.php", "lib/owner/VsOwnerCore.php")]:
            shutil.copyfile(ROOT / "tests" / src, work / dst)
        (work / "lib/VsUploadShield.php").write_text("<?php /* No upload action in this isolated scope. */\n", encoding="utf-8")
        (work / "lib/owner/VsOwnerBots.php").write_text("<?php require_once __DIR__ . '/VsOwnerBank.php';\n", encoding="utf-8")
        # Deliberately absent: bootstrap.php, protected config, real driver,
        # bank adapters, mail clients, authentication secrets and production rows.

    def command(self, script, *args):
        return [self.php, *self.options, "-d", "allow_url_fopen=0", "-d", "allow_url_include=0", "-d", "display_errors=0", "-d", "memory_limit=128M",
                "-d", f"open_basedir={self.work}", "-d", f"sys_temp_dir={self.work / 'tmp'}",
                "-d", "disable_functions=mail,exec,system,passthru,shell_exec,proc_open,popen,curl_exec,curl_multi_exec,fsockopen,pfsockopen,stream_socket_client",
                str(script), *args]

    def run(self, fixture):
        self.calls += 1
        path = self.work / "fixture.json"
        path.write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
        p = subprocess.run(self.command(self.work / "run_case.php", str(path), str(self.work)), shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
        check(p.returncode == 0, f"PHP exit {p.returncode}: {p.stderr[:800]}")
        r = json.loads(p.stdout)
        r["body"] = base64.b64decode(r.pop("body_b64")); r["stderr"] = p.stderr
        check(r["fatal"] is None, f"Unexpected PHP diagnostic: {r['fatal']}")
        r["data"] = json.loads(r["body"])
        check(all("vs_owner64_settings" in q["sql"] for q in r["queries"]), "Unexpected SQL table")
        return r

def build_cases():
    cases = []
    def add(name, fixture, verify): cases.append((name, lambda h, f=fixture, v=verify: v(h.run(f))))
    def invalid(name, fields): add(name, post(fields), lambda r: error(r, 422, "BAD_INPUT", no_writes=True, no_confirm=True))

    def get_contract(r):
        success(r)
        f = r["data"]["fields"]
        check([x["name"] for x in f] == list(VALID), "Fields missing, duplicated or reordered")
        check(all(set(x) == {"name", "label", "hint", "v", "ok"} and isinstance(x["label"], str) and isinstance(x["hint"], str) and x["ok"] is True and x["v"] == VALID[x["name"]] for x in f), "GET field contract invalid")
        check(r["data"]["example"] == VALID["purpose"].replace("{code}", "VS-K7M3PX"), "Example used a different settings read")
        check(len(r["queries"]) == 2 and r["writes"] == [], "GET should only query two settings")
    add("get_complete_contract", get(), get_contract)
    add("get_ready_but_actual_flag_off", get(settings={"flag.company_pay": "0"}), lambda r: success(r, flag=False))
    add("get_absent_flag_keeps_existing_default", get(settings={}), lambda r: success(r))
    add("get_non_one_flag_keeps_existing_false_semantics", get(settings={"flag.company_pay": "true"}), lambda r: success(r, flag=False))
    add("get_no_settings_or_config_is_incomplete_draft", {"omit_feature": True, "omit_owner_req": True}, lambda r: success(r, ready=False))
    add("get_missing_setting_uses_feature_fallback", {"feature_payto": VALID}, lambda r: success(r))
    add("get_invalid_json_preserves_feature_fallback", {"settings": {"payto.json": "{broken"}, "feature_payto": VALID}, lambda r: success(r))
    add("get_scalar_json_preserves_feature_fallback", {"settings": {"payto.json": "17"}, "feature_payto": VALID}, lambda r: success(r))
    add("get_empty_json_array_does_not_take_feature_fields", {"stored_fields": [], "feature_payto": VALID}, lambda r: success(r, ready=False))
    add("get_nested_stored_field_is_unavailable", get(stored_fields={**VALID, "name": ["nested"]}), lambda r: error(r, 503, "PAYTO_UNAVAILABLE", no_writes=True))
    add("get_bad_format_string_remains_repairable", get(stored_fields={**VALID, "inn": "bad"}), lambda r: (success(r, ready=False), check(next(x for x in r["data"]["fields"] if x["name"] == "inn")["ok"] is False, "Invalid field was marked valid")))
    add("get_legacy_scalar_cast_is_preserved", get(stored_fields={**VALID, "inn": 123456789012}), lambda r: success(r))
    add("get_purpose_oversize_is_repairable_not_ready", get(stored_fields={**VALID, "purpose": "я" * 295 + "{code}"}), lambda r: (success(r, ready=False), check(r["data"]["fields"][-1]["ok"] is False, "Oversize template marked valid")))
    add("get_config_failure_is_sanitized", {"owner_req_throw": True}, lambda r: error(r, 503, "PAYTO_UNAVAILABLE", no_writes=True))

    add("post_owner_success", post(), saved)
    add("post_accountant_success", post(role="accountant"), saved)
    add("post_ready_actual_flag_off", post(settings={"flag.company_pay": "0"}), lambda r: saved(r, flag=False))
    add("post_empty_draft_is_allowed", post(BLANK), lambda r: (saved(r, ready=False), check(json.loads(r["settings"]["payto.json"]) == BLANK, "Blank draft was replaced in storage")))
    fallback_fields = {**VALID, "name": "", "inn": "", "purpose": ""}
    owner_req = {"name_full": VALID["name"], "inn": VALID["inn"]}
    def fallback_readback(h):
        r = h.run(post(fallback_fields, owner_req=owner_req)); saved(r)
        check(json.loads(r["settings"]["payto.json"]) == fallback_fields, "Fallback values silently persisted")
        again = h.run({"settings": r["settings"], "owner_req": owner_req}); success(again)
        check(again["data"]["ready"] is r["data"]["ready"] and again["data"]["flag"] is r["data"]["flag"], "POST vs GET readiness diverged")
        values = {f["name"]: f["v"] for f in again["data"]["fields"]}
        check(values["purpose"] == DEFAULT_PURPOSE and values["name"] == VALID["name"] and values["inn"] == VALID["inn"], "Effective fallback changed")
    cases.append(("post_effective_readback_matches_get_with_fallbacks", fallback_readback))
    spaced = {**VALID, "name": "  ИП\nТестовый   Получатель  ", "inn": "1234 5678\n9012", "bik": "04 1234 567", "purpose": "  Тестовый\nплатёж,  код {code}  "}
    add("post_whitespace_normalization_preserved", post(spaced), lambda r: (saved(r), check(json.loads(r["settings"]["payto.json"]) == VALID, "Normalization changed")))
    add("post_same_value_audit_has_no_raw_requisites", post(), lambda r: (saved(r), check(any(t[:2] == ["audit", "payto_save"] and t[2].endswith("без изменений") for t in r["trace"]), "No-change audit missing")))
    add("post_changed_field_audit_names_only", post({**VALID, "bank": "Другой тестовый банк"}), lambda r: (saved(r), check(any(t[:2] == ["audit", "payto_save"] and t[2].endswith("bank") and "Другой" not in t[2] for t in r["trace"]), "Audit disclosed values")))
    add("post_bound_sql_params_do_not_interpolate_value", post({**VALID, "name": "ИП ' Тестовый --"}), lambda r: (saved(r), check(all("Тестовый" not in q["sql"] for q in r["queries"]), "Payload entered SQL text")))
    add("post_fin_change_exception_remains_best_effort", post(fin_change_throw=True), saved)
    add("post_audit_runtime_failure_is_save_unconfirmed", post(audit_throw="runtime"), lambda r: error(r, 503, "SAVE_UNCONFIRMED"))
    add("post_audit_owner_failure_is_save_unconfirmed", post(audit_throw="owner"), lambda r: error(r, 503, "SAVE_UNCONFIRMED"))
    add("post_framework_failure_is_not_reclassified", post(audit_throw="framework"), lambda r: error(r, 409, "SYNTHETIC_FRAMEWORK"))

    for name, body in [("missing", {}), ("null", {"fields": None}), ("string", {"fields": "bad"}), ("boolean", {"fields": False}), ("number", {"fields": 7})]:
        fixture = post(); fixture["input"] = body
        add("post_fields_" + name, fixture, lambda r: error(r, 422, "BAD_INPUT", no_writes=True, no_confirm=True))
    invalid("post_empty_array_is_not_empty_draft", [])
    invalid("post_unknown_key_rejected", {**VALID, "unexpected": "x"})
    for key in VALID:
        invalid("post_missing_key_" + key, {k: v for k, v in VALID.items() if k != key})
    for name, value in [("array", []), ("object", {"nested": "x"}), ("null", None), ("integer", 123456789012), ("float", 1.5), ("boolean", True)]:
        invalid("post_nonstring_field_" + name, {**VALID, "inn": value})
    for field, value in [("name", "abcd"), ("name", "я" * 161), ("bank", "ab"), ("bank", "я" * 161), ("inn", "12345678901"), ("acc", "40702123456789012345"), ("bik", "051234567"), ("corr", "30200123456789012567"), ("purpose", "нет маркера"), ("purpose", "я" * 295 + "{code}"), ("purpose", "я" * 500 + "{code}")]:
        invalid(f"post_invalid_{field}_{len(value)}", {**VALID, field: value})
    invalid("post_corr_bik_last_digits_must_match", {**VALID, "corr": "30100123456789012999"})
    for field, value in [("name", "abcde"), ("name", "я" * 160), ("bank", "abc"), ("bank", "я" * 160), ("purpose", "я" * 294 + "{code}")]:
        add(f"post_exact_valid_limit_{field}_{len(value)}", post({**VALID, field: value}), lambda r: saved(r))
    add("normalize_invalid_utf8_does_not_clear_value", {"target": "normalize", "fields": VALID, "invalid_utf8_field": "name"}, lambda r: error(r, 422, "BAD_INPUT", no_writes=True))
    # Narrow PHP/PCRE parity regressions: Unicode NEL is whitespace; FEFF is
    # not PCRE whitespace and PHP trim removes only its documented edge bytes.
    # These are assertions to execute in PHP, not claims of a completed run.
    add("normalize_nel_inside_numeric_field", {"target": "normalize", "fields": {**VALID, "inn": "1234\u00855678\u00859012"}}, lambda r: check(r["status"] == 200 and r["data"] == {"result": VALID}, "NEL was not normalized as PHP whitespace"))
    def bom_parity(h):
        text = {**VALID, "name": "\ufeff" + VALID["name"] + "\ufeff"}
        r = h.run({"target": "normalize", "fields": text})
        check(r["status"] == 200 and r["data"] == {"result": text}, "FEFF text must be preserved")
        r = h.run({"target": "normalize", "fields": {**VALID, "inn": "\ufeff" + VALID["inn"] + "\ufeff"}})
        error(r, 422, "BAD_INPUT", no_writes=True)
    cases.append(("normalize_feff_preserved_in_text_invalid_in_digits", bom_parity))
    def nul_parity(h):
        r = h.run({"target": "normalize", "fields": {**VALID, "name": "\0" + VALID["name"] + "\0", "inn": "\0" + VALID["inn"] + "\0"}})
        check(r["status"] == 200 and r["data"] == {"result": VALID}, "PHP trim must remove edge NUL bytes")
        r = h.run({"target": "normalize", "fields": {**VALID, "inn": "1234\0" + VALID["inn"][4:]}})
        error(r, 422, "BAD_INPUT", no_writes=True)
    cases.append(("normalize_edge_nul_trim_internal_nul_rejected", nul_parity))
    add("ready_missing_field_returns_false_without_warning", {"target": "ready", "fields": {"name": VALID["name"]}}, lambda r: check(r["data"] == {"result": False}, "Missing fields treated ready"))
    add("ready_array_value_returns_false_without_warning", {"target": "ready", "fields": {**VALID, "name": []}}, lambda r: check(r["data"] == {"result": False}, "Array value treated ready"))
    add("setting_helper_rejects_unrelated_key", {"target": "setting", "key": "bank.cursor"}, lambda r: (error(r, 503, "PAYTO_UNAVAILABLE", no_writes=True), check(r["queries"] == [], "Unrelated setting was queried")))

    for query in (1, 2):
        for failure in ("prepare_false", "prepare_throw", "execute_false", "execute_throw", "execute_state", "execute_null_state", "fetch_throw", "fetch_state", "fetch_null_state"):
            add(f"get_query{query}_{failure}", get(failures={str(query): failure}), lambda r: error(r, 503, "PAYTO_UNAVAILABLE", no_writes=True))
    for label, rows in [("missing_v", [{}]), ("null_v", [{"v": None}]), ("numeric_v", [{"v": 0}]), ("array_v", [{"v": []}]), ("two_rows", [{"v": "{}"}, {"v": "{}"}])]:
        add("get_malformed_select_" + label, get(select_rows={"1": rows}), lambda r: error(r, 503, "PAYTO_UNAVAILABLE", no_writes=True))
    add("get_null_flag_is_not_default", get(settings={"flag.company_pay": None}), lambda r: error(r, 503, "PAYTO_UNAVAILABLE", no_writes=True))
    add("get_db_connection_exception_is_sanitized", get(db_exception=True), lambda r: error(r, 503, "PAYTO_UNAVAILABLE", no_writes=True))
    add("post_before_read_failure_has_no_write", post(failures={"1": "fetch_state"}), lambda r: error(r, 503, "PAYTO_UNAVAILABLE", no_writes=True))
    for failure in ("prepare_false", "prepare_throw"):
        add("post_write_" + failure, post(failures={"2": failure}), lambda r: error(r, 503, "PAYTO_UNAVAILABLE", no_writes=True))
    for failure in ("execute_false", "execute_throw", "execute_state", "execute_null_state", "execute_false_after_write", "execute_throw_after_write", "write_noop"):
        fixture = post({**VALID, "bank": "Изменённый тестовый банк"}, failures={"2": failure})
        add("post_write_" + failure, fixture, lambda r: error(r, 503, "SAVE_UNCONFIRMED"))
    for failure in ("prepare_false", "execute_false", "execute_throw", "fetch_throw", "fetch_state", "fetch_null_state"):
        add("post_readback_" + failure, post(failures={"3": failure}), lambda r: (error(r, 503, "SAVE_UNCONFIRMED"), check(len(r["writes"]) == 1, "Expected write before unavailable readback")))
    for name, rows in [("missing", []), ("different", [{"v": "{}"}]), ("null", [{"v": None}])]:
        add("post_readback_" + name, post(select_rows={"3": rows}), lambda r: error(r, 503, "SAVE_UNCONFIRMED"))
    add("post_flag_after_write_failure_is_save_unconfirmed", post(failures={"4": "fetch_state"}), lambda r: (error(r, 503, "SAVE_UNCONFIRMED"), check(len(r["writes"]) == 1, "Expected committed synthetic write")))

    for name, fixture, http, code in [
        ("disabled_dash", get(dash_on=False), 404, "NOT_AVAILABLE"), ("disabled_package", get(owner_on=False), 404, "NOT_AVAILABLE"),
        ("authentication", get(auth_denied=True), 401, "AUTH"), ("login_code", get(denied_scope="login"), 403, "CODE_REQUIRED"),
        ("finance_code", post(denied_scope="finance"), 403, "CODE_REQUIRED"), ("finance_denied", post(finance_denied=True), 404, "NOT_FOUND"),
        ("action_confirmation", post(confirm_denied=True), 403, "CONFIRM_REQUIRED"), ("csrf", post(csrf_denied=True), 403, "CSRF"),
        ("json_content_type", post(content_type_denied=True), 415, "BAD_JSON"), ("rate", post(rate_denied=True), 429, "RATE_LIMIT"),
        ("view_as_write", post(view_as=True), 403, "VIEW_ONLY"), ("unknown_role", get(role="support"), 404, "NOT_FOUND"),
        ("admin_get", get(role="admin"), 403, "FORBIDDEN"), ("moderator_get", get(role="moderator"), 403, "FORBIDDEN"),
        ("admin_post", post(role="admin"), 403, "FORBIDDEN"), ("moderator_post", post(role="moderator"), 403, "FORBIDDEN"),
        ("get_action_via_post", get(method="POST"), 405, "METHOD"), ("post_action_via_get", {**post(), "method": "GET"}, 405, "METHOD"),
        ("post_action_via_put", {**post(), "method": "PUT"}, 405, "METHOD"), ("post_action_missing_method", {**post(), "method": None}, 405, "METHOD"),
        ("unknown_action", get(get={"action": "not_an_action"}), 404, "NOT_FOUND")]:
        add("guard_" + name, fixture, lambda r, status=http, c=code: (error(r, status, c, no_writes=True), check(r["queries"] == [], "Guard failure reached settings query")))
    add("get_accountant_keeps_access", get(role="accountant"), lambda r: success(r))
    return cases

def bounded_scope():
    scope = json.loads((ROOT / "tests/BOUNDED_SCOPE.json").read_text(encoding="utf-8"))
    for item in scope["files"]:
        data = (ROOT / item["path"]).read_bytes()
        start = data.index(item["candidate_start"].encode()); end = data.index(item["end"].encode(), start)
        check(hashlib.sha256(data[:start]).hexdigest() == item["prefix_sha256"], item["path"] + " prefix changed")
        check(hashlib.sha256(data[end:]).hexdigest() == item["suffix_sha256"], item["path"] + " suffix changed")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--php")
    parser.add_argument("--php-extension-dir")
    parser.add_argument("--output", default=str(ROOT / "BACKEND_TEST_RESULTS.json"))
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    cases = build_cases()
    names = ["lint:" + n for n in LINT] + ["outside_bounded_sections_byte_exact"] + [n for n, _ in cases]
    check(len(names) == len(set(names)), "Duplicate case names")
    if args.list:
        print(json.dumps({"total": len(names), "tests": names}, ensure_ascii=False, indent=2)); return 0
    check(args.php and args.php_extension_dir, "Explicit existing PHP and real mbstring extension directory required")
    php = shutil.which(args.php) or args.php
    options = ["-n", "-d", f"extension_dir={args.php_extension_dir}", "-d", "extension=mbstring"]
    runtime = subprocess.run([php, *options, "-r", "echo json_encode(['version'=>PHP_VERSION,'pdo'=>class_exists('PDO'),'mbstring'=>extension_loaded('mbstring')]);"], shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    check(runtime.returncode == 0, runtime.stderr)
    runtime_info = json.loads(runtime.stdout)
    check(runtime_info["pdo"] and runtime_info["mbstring"], "PDO class and real mbstring required")
    results = []
    def case(name, fn):
        try: fn(); results.append({"case": name, "status": "PASS"})
        except Exception as e: results.append({"case": name, "status": "FAIL", "reason": str(e)[:1800]})
    with tempfile.TemporaryDirectory(prefix="ap007-synthetic-") as temp:
        h = Harness(php, options, Path(temp))
        for rel in LINT:
            def lint(rel=rel):
                r = subprocess.run([php, *options, "-l", str(h.work / rel)], shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
                check(r.returncode == 0, r.stderr or r.stdout)
            case("lint:" + rel, lint)
        case("outside_bounded_sections_byte_exact", bounded_scope)
        for name, fn in cases: case(name, lambda fn=fn: fn(h))
        calls = h.calls
    report = {"schema": "viksale-ap007-synthetic-backend-results/v1", "status": "PASS" if all(r["status"] == "PASS" for r in results) else "FAIL",
              "passed": sum(r["status"] == "PASS" for r in results), "total": len(results), "runtime": runtime_info,
              "candidate": [{"path": p, **pin(ROOT / p)} for p in CANDIDATES], "tests": results, "synthetic_php_processes": calls,
              "isolation": {"application_http_requests": 0, "real_database_connections": 0, "protected_config_reads": 0, "mail_calls": 0, "bank_calls": 0, "site_writes": 0, "php_files_loaded": "exact candidate files plus synthetic dependency stubs", "sql_engine_executed": False, "real_authentication_tested": False}}
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "passed": report["passed"], "total": report["total"], "synthetic_php_processes": calls}))
    return 0 if report["status"] == "PASS" else 2

if __name__ == "__main__": raise SystemExit(main())
