"""AP-043 company-schema adapter: bounded SDK SELECT-only preflight.

Root calls run_shop_home_sellers_preflight(sbx.files_v2, output_dir).
No jobs, site PHP, browser, settings writes, DDL, raw rows or error text.
"""
from __future__ import annotations
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

PREPARED_LIBRARY_SHA256 = "050d59bea41507ebf44056fa7cda0baa9684c0bf5c056836b09e88032d53293f"
TABLES = {"users": ("id", "biz_name"), "vs_biz_companies": ("company_id", "status"),
          "vs_shop_seller_settings": ("company_id",)}
HOME_SELLERS_SQL = """SELECT c.company_id id, u.biz_name name, c.status st,
    (SELECT v.status FROM vs_verifications v WHERE v.user_id = c.company_id AND v.type = 'business' ORDER BY v.id DESC LIMIT 1) ver,
    (SELECT ROUND(100 * AVG(o.confirmed_at IS NOT NULL AND o.confirmed_at <= o.deadline_at)) FROM vs_biz_orders o WHERE o.company_id = c.company_id AND o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY) sla,
    (SELECT ROUND(100 * AVG(o.status = 'cancelled' AND o.cancelled_by IN ('seller','system')), 1) FROM vs_biz_orders o WHERE o.company_id = c.company_id AND o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY) cancel
    FROM vs_biz_companies c JOIN users u ON u.id = c.company_id JOIN vs_shop_seller_settings s ON s.company_id = c.company_id ORDER BY u.biz_name LIMIT 300"""
HOME_SELLERS_SQL = " ".join(HOME_SELLERS_SQL.split())
QUERIES = {
    "users_count": "SELECT COUNT(*) AS users_rows FROM users",
    "company_user_mapping": "SELECT COUNT(*) AS seller_rows, COALESCE(SUM(u.id IS NOT NULL),0) AS matched_user_rows, COALESCE(SUM(u.id IS NULL),0) AS missing_user_rows, COALESCE(SUM(u.id IS NOT NULL AND (u.biz_name IS NULL OR TRIM(u.biz_name) = '')),0) AS empty_name_rows FROM vs_biz_companies c JOIN vs_shop_seller_settings s ON s.company_id = c.company_id LEFT JOIN users u ON u.id = c.company_id",
    "home_sellers_base": HOME_SELLERS_SQL,
}
COUNT_KEYS = {"users_rows", "seller_rows", "matched_user_rows", "missing_user_rows", "empty_name_rows"}


class PreflightFailure(RuntimeError):
    def __init__(self, code):
        super().__init__(code)
        self.safe_code = code


def _require(value, code):
    if not value:
        raise PreflightFailure(code)


def _rows(value):
    _require(isinstance(value, dict) and value.get("ok") is not False and not value.get("error"), "sdk_query_failed")
    _require(not value.get("truncated"), "bounded_result_truncated")
    rows = value.get("rows")
    _require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows), "sdk_query_shape_unknown")
    return rows


def _error(exc):
    result = {"error_type": type(exc).__name__}
    if isinstance(exc, PreflightFailure):
        result["error_code"] = exc.safe_code
    return result


def _schema(name, ddl):
    columns = []
    for line in ddl.splitlines():
        match = re.match(r"\s*`([A-Za-z0-9_]+)`\s+([A-Za-z]+)(?:\(([0-9,]+)\))?", line)
        if match:
            field = {"name": match.group(1), "type": match.group(2).lower(), "nullable": "NOT NULL" not in line.upper()}
            if match.group(3):
                field["numeric_type_arguments"] = match.group(3)
            columns.append(field)
    names = {item["name"] for item in columns}
    missing = [key for key in TABLES[name] if key not in names]
    return {"table": name, "columns": columns, "required_columns_present": not missing,
            "missing_required_columns": missing, "ddl_sha256": hashlib.sha256(ddl.encode()).hexdigest(),
            "ddl_size_bytes": len(ddl.encode())}


def run_shop_home_sellers_preflight(api, output_dir):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    report = {"schema": "viksale-shop-home-sellers-preflight/v1", "status": "started",
              "started_at": datetime.now(timezone.utc).isoformat(), "database_mutations_requested": False,
              "prepared_library_sha256": PREPARED_LIBRARY_SHA256,
              "base_sql_sha256": hashlib.sha256(HOME_SELLERS_SQL.encode()).hexdigest(),
              "schemas": {}, "queries": {}, "counts": {}, "query_errors": {},
              "raw_rows_saved": False, "home_browser_acceptance": False}
    stage = "capabilities"

    def save():
        (out / "shop_home_sellers_preflight.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    try:
        caps = api.capabilities()
        _require(isinstance(caps, dict) and caps.get("features", {}).get("database") is True, "database_capability_missing")
        ping = api.db_ping()
        _require(isinstance(ping, dict) and ping.get("ok") is not False and ping.get("connected") is not False, "database_ping_failed")
        test = _rows(api.db_query("SELECT 1 AS test_value", max_rows=1, max_bytes=1024))
        _require(len(test) == 1 and int(test[0].get("test_value", 0)) == 1, "database_connection_unconfirmed")
        report["database_connection_confirmed"] = True
        stage = "schema"
        cursor, visited, scanned = 0, set(), 0
        for page_number in range(1, 101):
            page = api.db_schema(limit=100, cursor=cursor)
            _require(isinstance(page, dict) and isinstance(page.get("tables"), list), "schema_shape_unknown")
            scanned += len(page["tables"])
            for entry in page["tables"]:
                _require(isinstance(entry, dict), "schema_entry_shape_unknown")
                name = entry.get("table", entry.get("name", entry.get("table_name")))
                if name in TABLES:
                    _require(name not in report["schemas"], "duplicate_schema_entry")
                    ddl = entry.get("create_sql")
                    _require(isinstance(ddl, str), "schema_ddl_missing")
                    report["schemas"][name] = _schema(name, ddl)
            _require(type(page.get("has_more")) is bool, "schema_pagination_unknown")
            if not page["has_more"]:
                report["schema_inventory"] = {"complete": True, "pages": page_number, "tables_scanned": scanned}
                break
            nxt = page.get("next_cursor")
            _require(nxt is not None and str(nxt) not in visited and nxt != cursor, "schema_cursor_invalid")
            visited.add(str(cursor))
            cursor = nxt
        else:
            raise PreflightFailure("schema_page_limit")
        report["missing_required_tables"] = sorted(set(TABLES) - set(report["schemas"]))
        report["schema_requirements_match"] = not report["missing_required_tables"] and all(item["required_columns_present"] for item in report["schemas"].values())
        save()
        stage = "selects"
        for name, sql in QUERIES.items():
            item = {"ok": False, "max_rows": 300 if name == "home_sellers_base" else 1, "max_bytes": 131072}
            try:
                rows = _rows(api.db_query(sql, max_rows=item["max_rows"], max_bytes=item["max_bytes"]))
                item["returned_rows"] = len(rows)
                if name != "home_sellers_base":
                    _require(len(rows) == 1, "aggregate_row_count_invalid")
                    values = {}
                    for key, value in rows[0].items():
                        _require(key in COUNT_KEYS and not isinstance(value, bool) and re.fullmatch(r"[0-9]+", str(value)) is not None, "aggregate_shape_unknown")
                        values[key] = int(value)
                    expected = {"users_rows"} if name == "users_count" else COUNT_KEYS - {"users_rows"}
                    _require(set(values) == expected, "aggregate_fields_incomplete")
                    report["counts"][name] = values
                item["ok"] = True
                rows = None
            except Exception as exc:
                report["query_errors"][name] = _error(exc)
            report["queries"][name] = item
            save()
        mapping = report["counts"].get("company_user_mapping")
        report["mapping_integrity_confirmed"] = mapping is not None and mapping["missing_user_rows"] == 0 and mapping["seller_rows"] == mapping["matched_user_rows"]
        report["base_select_success"] = report["queries"].get("home_sellers_base", {}).get("ok") is True
        report["status"] = "completed_read_only" if report["schema_requirements_match"] and not report["query_errors"] and report["mapping_integrity_confirmed"] else "partial_read_only"
    except Exception as exc:
        report.update(status="failed", failure_stage=stage)
        report.update(_error(exc))
    finally:
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        save()
    return report
