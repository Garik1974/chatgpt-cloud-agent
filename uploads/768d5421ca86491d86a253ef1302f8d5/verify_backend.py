#!/usr/bin/env python3
"""Run the exact candidate PHP with synthetic dependencies in a private document root.

No HTTP server, network request, database connection, production bootstrap or real
authorization is used. SQL-shape checks are not MySQL/schema acceptance.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = {
    "kind": "order", "id": 1, "user_id": 91, "what": "promo", "code": "promo_demo",
    "listing_id": 400, "total_kop": 125050, "money_kop": 120050, "coins_kop": 5000,
    "pay_method": "wallet", "yk_payment_id": "", "status": "paid",
    "created_at": "2026-11-29 22:05:00", "receipt_email": "buyer@example.test",
    "receipt_id": 33, "user_name": "Synthetic Buyer",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


class Harness:
    def __init__(self, php: str, work: Path, php_options: list[str]):
        self.php = php
        self.php_options = php_options
        self.work = work
        self.calls = 0
        for subdir in ("api/v7", "lib/dash", "admin", "sessions", "tmp"):
            (work / subdir).mkdir(parents=True, exist_ok=True)
        for rel in ("api/v7/admin-payments.php", "admin/payments.php"):
            shutil.copyfile(ROOT / rel, work / rel)
            check(sha(ROOT / rel) == sha(work / rel), "Candidate copy changed")
        shutil.copyfile(ROOT / "tests/common_stub.php", work / "api/v7/_lk_common.php")
        shutil.copyfile(ROOT / "tests/access_stub.php", work / "lib/dash/VsDashAccess.php")
        shutil.copyfile(ROOT / "tests/run_case.php", work / "run_case.php")
        (work / "lib/Integrations.php").write_text(
            "<?php define('VS_INT_CATALOG', ['yookassa'=>['title'=>'ЮKassa'], 'demo'=>['title'=>'Демо-банк']]);\n",
            encoding="utf-8",
        )
        # Deliberately absent: bootstrap.php, config/, actual PDO connection,
        # site helper bodies, credentials, cookies and all production data.

    def command(self, script: Path, *args: str) -> list[str]:
        return [
            self.php, *self.php_options,
            "-d", "allow_url_fopen=0",
            "-d", "display_errors=0",
            "-d", "memory_limit=256M",
            "-d", f"open_basedir={self.work}",
            "-d", f"sys_temp_dir={self.work / 'tmp'}",
            "-d", "disable_functions=mail,exec,system,passthru,shell_exec,proc_open,popen,curl_exec,curl_multi_exec,fsockopen,pfsockopen,stream_socket_client",
            str(script), *args,
        ]

    def run(self, **fixture):
        self.calls += 1
        fixture.setdefault("sample", SAMPLE)
        path = self.work / "fixture.json"
        path.write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run(
            self.command(self.work / "run_case.php", str(path), str(self.work)),
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        check(result.returncode == 0, f"PHP exit {result.returncode}: {result.stderr[:600]}")
        envelope = json.loads(result.stdout)
        envelope["body"] = base64.b64decode(envelope.pop("body_b64"))
        envelope["stderr"] = result.stderr
        if envelope["fatal"]:
            raise AssertionError(f"Unexpected PHP diagnostic: {envelope['fatal']}")
        return envelope

    def json(self, **fixture):
        result = self.run(**fixture)
        result["data"] = json.loads(result["body"])
        return result


def expected_error(r, status, code):
    check(r["status"] == status, f"Expected HTTP {status}, got {r['status']}")
    d = r.get("data") or json.loads(r["body"])
    check(d["error"]["code"] == code, f"Expected {code}: {d}")
    check("ok" not in d and "rows" not in d and "summary" not in d, "Error leaked a success payload")
    check(not r["body"].startswith(b"\xef\xbb\xbf"), "Error included CSV bytes")
    check(b"synthetic_private" not in r["body"], "Internal exception detail leaked")


def union_is_one_derived_table(sql: str):
    """Check enclosing parentheses around UNION while ignoring SQL string literals."""
    sql = re.sub(r"'(?:''|[^'])*'", "''", sql)
    at = sql.index(" FROM (") + len(" FROM ")
    depth = 0
    union_depths = []
    for i in range(at, len(sql)):
        if sql[i] == "(":
            depth += 1
        elif sql[i] == ")":
            depth -= 1
        if sql.startswith("UNION ALL", i):
            union_depths.append(depth)
    check(union_depths == [1], f"UNION must be inside one derived table: {union_depths}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--php", required=True, help="Existing PHP CLI executable; never downloaded by this suite")
    parser.add_argument("--php-extension-dir", required=True, help="Verified isolated directory containing the real mbstring extension")
    parser.add_argument("--output", default=str(ROOT / "BACKEND_TEST_RESULTS.json"))
    args = parser.parse_args()
    php = shutil.which(args.php) or args.php
    php_options = ["-n", "-d", f"extension_dir={args.php_extension_dir}", "-d", "extension=mbstring"]
    runtime = subprocess.run([php, *php_options, "-r", "echo json_encode(['version'=>PHP_VERSION,'pdo'=>class_exists('PDO'),'mbstring'=>extension_loaded('mbstring')]);"], text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=15)
    check(runtime.returncode == 0, runtime.stderr)
    runtime_info = json.loads(runtime.stdout)
    check(runtime_info["pdo"], "The harness needs PDO::FETCH_ASSOC; no PDO driver/connection is used")
    check(runtime_info["mbstring"], "The harness requires the real mbstring extension; no masking fallback is used")
    cases = []

    def case(name, fn):
        try:
            fn()
            cases.append({"case": name, "status": "PASS"})
        except Exception as exc:
            cases.append({"case": name, "status": "FAIL", "reason": str(exc)[:1800]})

    with tempfile.TemporaryDirectory(prefix="ap006-synthetic-") as td:
        h = Harness(php, Path(td), php_options)
        for rel in ("api/v7/admin-payments.php", "admin/payments.php", "run_case.php", "api/v7/_lk_common.php", "lib/dash/VsDashAccess.php"):
            def lint(rel=rel):
                p = subprocess.run([php, *php_options, "-l", str(h.work / rel)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
                check(p.returncode == 0, p.stderr or p.stdout)
            case("lint:" + rel, lint)

        # Pure period helper is extracted exactly, with a fixed-time test caller.
        api_source = (ROOT / "api/v7/admin-payments.php").read_text(encoding="utf-8")
        match = re.search(r"function fpPeriodBounds\([^\n]+\n(?:[^\n]*\n)*?\}", api_source)
        check(match is not None, "fpPeriodBounds extraction failed")
        period_probe = h.work / "period_probe.php"
        period_probe.write_text("<?php\ndeclare(strict_types=1);\n" + match.group(0) + "\n"
            + "$x=json_decode($argv[1],true); [$f,$t]=fpPeriodBounds($x['period'],new DateTimeImmutable($x['now'])); echo json_encode(['from'=>$f->format('c'),'to'=>$t->format('c'),'utc_from'=>$f->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s')]);\n", encoding="utf-8")
        period_cases = [
            ("today_midday", "1", "2026-11-30T14:25:00+03:00", "2026-11-30T00:00:00+03:00", "2026-11-30T14:25:00+03:00", "2026-11-29 21:00:00"),
            ("today_utc_crosses_moscow_day", "1", "2026-11-30T22:10:00+00:00", "2026-12-01T00:00:00+03:00", "2026-12-01T01:10:00+03:00", "2026-11-30 21:00:00"),
            ("today_exact_midnight", "1", "2026-01-01T00:00:00+03:00", "2026-01-01T00:00:00+03:00", "2026-01-01T00:00:00+03:00", "2025-12-31 21:00:00"),
            ("current_month", "month", "2026-03-31T12:34:56+03:00", "2026-03-01T00:00:00+03:00", "2026-03-31T12:34:56+03:00", "2026-02-28 21:00:00"),
            ("previous_month_leap_year", "prev", "2024-03-31T12:34:56+03:00", "2024-02-01T00:00:00+03:00", "2024-03-01T00:00:00+03:00", "2024-01-31 21:00:00"),
            ("previous_month_year_boundary", "prev", "2026-01-15T12:34:56+03:00", "2025-12-01T00:00:00+03:00", "2026-01-01T00:00:00+03:00", "2025-11-30 21:00:00"),
            ("seven_days_unchanged", "7", "2026-11-30T14:25:00+03:00", "2026-11-23T14:25:00+03:00", "2026-11-30T14:25:00+03:00", "2026-11-23 11:25:00"),
            ("thirty_days_unchanged", "30", "2026-11-30T14:25:00+03:00", "2026-10-31T14:25:00+03:00", "2026-11-30T14:25:00+03:00", "2026-10-31 11:25:00"),
            ("ninety_days_unchanged", "90", "2026-11-30T14:25:00+03:00", "2026-09-01T14:25:00+03:00", "2026-11-30T14:25:00+03:00", "2026-08-31 11:25:00"),
        ]
        for name, period, now, start, end, utc_start in period_cases:
            def dates(period=period, now=now, start=start, end=end, utc_start=utc_start):
                p = subprocess.run(h.command(period_probe, json.dumps({"period": period, "now": now})), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
                check(p.returncode == 0, p.stderr)
                check(json.loads(p.stdout) == {"from": start, "to": end, "utc_from": utc_start}, p.stdout)
            case(name, dates)

        for count in (0, 1, 49, 50, 51, 100, 101):
            def paging(count=count):
                r = h.json(make_rows=count)
                check(r["status"] == 200, str(r))
                check(len(r["data"]["rows"]) == min(count, 50), "Returned too many/few rows")
                check(r["data"]["more"] is (count > 50), "more is not based on an extra row")
                check(r["queries"][0]["sql"].endswith("LIMIT 51 OFFSET 0"), "Wrong bounded list query")
                union_is_one_derived_table(r["queries"][0]["sql"])
            case(f"list_count_{count}", paging)

        def page_two():
            r = h.json(get={"page": "2"}, make_rows=100)
            check(len(r["data"]["rows"]) == 50 and r["data"]["more"] is False, "Final full page says more")
            check(r["data"]["page"] == 2, "Page changed")
            check([x["id"] for x in r["data"]["rows"]] == list(range(50, 0, -1)), "Wrong page slice")
            check(r["queries"][0]["sql"].endswith("LIMIT 51 OFFSET 50"), "Wrong offset")
        case("final_full_second_page", page_two)

        def stable_tie():
            rows = [{**SAMPLE, "kind": "topup", "id": 9}, {**SAMPLE, "kind": "order", "id": 9}]
            r = h.json(rows=rows)
            check([x["kind"] for x in r["data"]["rows"]] == ["order", "topup"], "kind/id ties are unstable")
            check("ORDER BY x.created_at DESC, x.id DESC, x.kind ASC" in r["queries"][0]["sql"], "Unique tie-break missing")
        case("stable_order_topup_id_tie", stable_tie)

        def summary():
            groups = [
                {"status": "paid", "kind": "order", "c": 3, "m": 10000, "b": 500, "nr": 1},
                {"status": "partially_refunded", "kind": "order", "c": 2, "m": 25000, "b": 0, "nr": 1},
                {"status": "partially_refunded", "kind": "topup", "c": 1, "m": 6000, "b": 0, "nr": 0},
                {"status": "refunded", "kind": "order", "c": 4, "m": 99999, "b": 300, "nr": 1},
                {"status": "pending", "kind": "topup", "c": 5, "m": 1000, "b": 0, "nr": 1},
                {"status": "failed", "kind": "order", "c": 6, "m": 2000, "b": 0, "nr": 1},
            ]
            r = h.json(get={"action": "summary"}, groups=groups, diff_n=2)
            check(r["data"]["summary"] == {"paid": "410,00", "coins": 5, "paid_n": 6, "wait_n": 5, "fail_n": 6, "refund_n": 7, "no_receipt_n": 2, "topup": "60,00", "diff_n": 2}, str(r["data"]))
            union_is_one_derived_table(r["queries"][0]["sql"])
        case("summary_partial_refund_overlaps_paid_count", summary)

        def zero_summary():
            r = h.json(get={"action": "summary"}, groups=[], diff_n="0")
            check(r["status"] == 200 and r["data"]["summary"]["paid"] == "0,00", "Genuine zero rejected")
            check(r["data"]["summary"]["diff_n"] == 0, "COUNT zero misread")
        case("genuine_empty_summary_remains_success", zero_summary)

        for action in ("list", "summary", "export"):
            for fail in ("prepare_false", "prepare_throw", "execute_false", "execute_throw", "fetch_false", "fetch_throw", "fetch_state"):
                def failure(action=action, fail=fail):
                    r = h.json(get={"action": action}, fail_query=1, failure=fail)
                    expected_error(r, 503, "FIN_PAYMENTS_UNAVAILABLE")
                    check(not any(t[0] == "audit" for t in r["trace"]), "Failed CSV was audited as exported")
                case(f"{action}_{fail}", failure)

        for fail in ("prepare_false", "execute_false", "fetch_false", "fetch_throw", "fetch_state"):
            case("summary_count_" + fail, lambda fail=fail: expected_error(h.json(get={"action": "summary"}, groups=[{"status": "paid", "kind": "order", "c": 1, "m": 100, "b": 0, "nr": 0}], fail_query=2, failure=fail), 503, "FIN_PAYMENTS_UNAVAILABLE"))
        for value in ([], [{"diff_n": None}], [{"diff_n": False}], [{"diff_n": "broken"}], [{"diff_n": -1}]):
            case("summary_invalid_count_" + repr(value), lambda value=value: expected_error(h.json(get={"action": "summary"}, diff_rows=value), 503, "FIN_PAYMENTS_UNAVAILABLE"))
        aggregate = {"status": "paid", "kind": "order", "c": 1, "m": 100, "b": 0, "nr": 0}
        bad_groups = [
            ("missing_c", {k: v for k, v in aggregate.items() if k != "c"}),
            ("null_money", {**aggregate, "m": None}),
            ("non_numeric_money", {**aggregate, "m": "unknown"}),
            ("fractional_money", {**aggregate, "m": "12.50"}),
            ("boolean_coins", {**aggregate, "b": False}),
            ("null_no_receipt", {**aggregate, "nr": None}),
            ("negative_count", {**aggregate, "c": -1}),
            ("missing_status", {k: v for k, v in aggregate.items() if k != "status"}),
            ("wrong_kind", {**aggregate, "kind": "other"}),
            ("overflow_integer", {**aggregate, "m": "99999999999999999999999999"}),
        ]
        for label, group in bad_groups:
            case("summary_malformed_" + label, lambda group=group: expected_error(h.json(get={"action": "summary"}, groups=[aggregate, group]), 503, "FIN_PAYMENTS_UNAVAILABLE"))
        case("connection_failure_is_not_zero", lambda: expected_error(h.json(db_exception=True), 503, "FIN_PAYMENTS_UNAVAILABLE"))

        for name, fixture, status, code in (
            ("feature_off", {"enabled": False}, 404, "NOT_AVAILABLE"),
            ("auth_denied", {"auth_denied": True}, 401, "AUTH"),
            ("login_code_required", {"denied_scope": "login"}, 403, "CODE_REQUIRED"),
            ("finance_code_required", {"denied_scope": "finance"}, 403, "CODE_REQUIRED"),
            ("finance_role_denied", {"finance_denied": True}, 404, "NOT_FOUND"),
            ("view_as_export_denied", {"get": {"action": "export"}, "view_as": True}, 403, "VIEW_ONLY"),
            ("method_post_denied", {"method": "POST"}, 405, "METHOD"),
            ("missing_method_denied", {"method": None}, 405, "METHOD"),
            ("method_head_denied", {"method": "HEAD"}, 405, "METHOD"),
            ("rate_denied", {"rate_denied": True}, 429, "RATE_LIMIT"),
        ):
            def denied(fixture=fixture, status=status, code=code):
                r = h.json(**fixture)
                expected_error(r, status, code)
                check(r["queries"] == [], "Data SELECT reached after guard denial")
            case(name, denied)

        def guard_contract():
            r = h.json()
            check(r["trace"][:6] == [["common", False], ["access_loaded"], ["enabled"], ["admin"], ["gate", "login", True], ["finance", "fin_payments", True]], str(r["trace"]))
            check(["rate", "fpay_list", 7, 300, 600] in r["trace"], "Rate limit changed")
        case("existing_guard_calls_and_rate_retained", guard_contract)

        def filter_binding():
            q = "x%' OR 1=1 --"
            r = h.json(get={"q": q, "kind": "order", "status": "paid"})
            sql = r["queries"][0]["sql"]
            check(q not in sql and "vs_wallet_topups w" not in sql and "o.status IN" in sql, "Filter SQL was interpolated incorrectly")
            check(r["queries"][0]["args"][-1] == "%x\\%' OR 1=1 --%", "LIKE escaping changed")
        case("search_and_status_are_bound", filter_binding)

        def masked_row():
            r = h.json(rows=[SAMPLE])
            row = r["data"]["rows"][0]
            check(row["receipt_to"] == "b***@example.test", "Email was not masked")
            check(SAMPLE["receipt_email"].encode() not in r["body"], "Full email leaked")
            check(row["at"] == "2026-11-30 01:05", "UTC date not shown as Moscow")
            check(row["money"] == "1 200,50" and row["coins"] == 50 and row["way"] == "Кошелёк", "Existing amount/method shape changed")
        case("row_shape_moscow_mask_and_amounts", masked_row)

        def csv_success():
            row = {**SAMPLE, "user_name": "=SUM(1;2)", "code": "+demo"}
            r = h.run(get={"action": "export"}, rows=[row])
            check(r["status"] == 200 and r["body"].startswith(b"\xef\xbb\xbf"), "Missing complete CSV")
            records = list(csv.reader(io.StringIO(r["body"].decode("utf-8-sig")), delimiter=";"))
            check(len(records) == 2 and len(records[0]) == 15, "CSV is partial or malformed")
            check(records[0][14] == "Почта для чека (маска)", "CSV asserted unproven receipt delivery")
            check(records[1][4] == "'=SUM(1;2)" and records[1][6] == "'+demo", "CSV formula protection changed")
            check(records[1][14] == "b***@example.test", "CSV unmasked email")
            check(["audit", 7, "fin_payments_export", {"period": "30", "rows": 1}] in r["trace"], "Export audit contract changed")
            check(r["queries"][0]["sql"].endswith("LIMIT 20001 OFFSET 0"), "CSV overflow sentinel missing")
        case("csv_complete_masked_and_formula_safe", csv_success)

        def csv_limit():
            r = h.run(get={"action": "export"}, make_rows=20000)
            check(r["status"] == 200, "Exact CSV cap rejected")
            records = list(csv.reader(io.StringIO(r["body"].decode("utf-8-sig")), delimiter=";"))
            check(len(records) == 20001, "Exact-cap CSV truncated")
        case("csv_exact_20000_is_complete", csv_limit)

        def csv_overflow():
            r = h.json(get={"action": "export"}, make_rows=20001)
            expected_error(r, 413, "EXPORT_TOO_LARGE")
            check(not any(t[0] == "audit" for t in r["trace"]), "Overflow wrongly audited as exported")
        case("csv_overflow_refused_without_partial_body", csv_overflow)

        def csv_late_error():
            r = h.json(get={"action": "export"}, rows=[SAMPLE, {**SAMPLE, "id": 0, "receipt_email": ["invalid"]}])
            expected_error(r, 503, "FIN_PAYMENTS_UNAVAILABLE")
        case("csv_late_row_conversion_error_no_partial_output", csv_late_error)

        def page_bootstrap():
            r = h.run(target="page")
            check(r["status"] == 200 and b'id="vsFinPay"' in r["body"], "Page did not render")
            check(b'data-api="/api/v7/admin/payments"' in r["body"], "Page bypassed existing wildcard route")
            check(r["trace"] == [["common", True], ["access_loaded"], ["admin"], ["gate", "login", False], ["finance", "fin_payments", False]], str(r["trace"]))
            check(b'<body class="vsfp-page">' in r["body"], "Standalone page theme hook missing")
            check(r["queries"] == [], "Template performed data SELECT itself")
        case("page_bootstraps_common_no_json_before_access", page_bootstrap)

    result = {
        "schema": "viksale-ap006-backend-synthetic/v1", "created_at_unix": int(time.time()),
        "status": "PASS" if all(c["status"] == "PASS" for c in cases) else "FAIL",
        "passed": sum(c["status"] == "PASS" for c in cases), "total": len(cases),
        "runtime": runtime_info, "endpoint_processes": h.calls,
        "candidate": [{"path": p, "size_bytes": (ROOT / p).stat().st_size, "sha256": sha(ROOT / p)} for p in ("api/v7/admin-payments.php", "admin/payments.php")],
        "tests": cases,
        "scope": "Exact candidate endpoint and template copied into synthetic document root; one actual pure period function extracted verbatim for fixed-clock cases.",
        "limits": ["No live DB, HTTP, users, payment operations, mail, credentials, production bootstrap or guards executed.", "SQL shape/fixtures are not MySQL parser or schema acceptance.", "Guard tests establish preserved call order and propagation from dependency stubs; they are not real role/view-as acceptance.", "Real mbstring is loaded from an explicitly supplied isolated extension directory; hosting PHP runtime compatibility is not accepted.", "CSV completeness is checked before emission; transport failure behavior is not claimed."],
        "live_database_calls": 0, "http_requests": 0, "payment_operations": 0, "production_ready": False,
    }
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "passed": result["passed"], "total": result["total"], "output": str(Path(args.output).resolve())}, ensure_ascii=False))
    if result["status"] != "PASS":
        for failure in (c for c in cases if c["status"] != "PASS"):
            print(json.dumps(failure, ensure_ascii=False))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
