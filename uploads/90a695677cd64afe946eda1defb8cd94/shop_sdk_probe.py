"""AP-043 read-only SDK diagnostic for the prepared home SELECTs.

Call run_shop_home_db_preflight(sbx.files_v2, output_dir). This module submits
no job and never imports/executes site PHP. Only capabilities, db_ping,
fully paginated db_schema and fixed parameterized SELECTs are used.
Raw SDK rows, SQL error messages, identifiers, names, notes and settings
values remain in process and are never included in the returned report.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path


TABLES = {
    "vs_biz_orders": ("status", "created_at", "deadline_at", "confirmed_at", "company_id", "cancelled_by"),
    "vs_shop_returns": ("status", "dispute_deadline", "seller_deadline", "created_at", "company_id", "number"),
    "vs_biz_products": ("company_id", "status"),
    "vs_shop_seller_settings": ("company_id", "shop_on"),
    "vs_shop_review_links": ("review_id", "fraud_score", "hidden", "rating", "created_at", "company_id"),
    "reviews": ("id", "status"),
    "vs_complaints": ("target_type", "status", "due_at", "created_at", "subject_id"),
    "vs_verifications": ("id", "user_id", "type", "status"),
    "vs_biz_companies": ("id", "name", "legal_form", "city", "status", "block_reason", "created_at"),
    "vs_dash_shop_case": ("id", "ref_type", "ref_id", "note", "closed_at", "due_at"),
    "vs_dash_mgr_no": ("admin_id", "mgr_no"),
    "vs_biz_members": ("company_id", "status"),
    "vs_dash_shop_watch": ("code", "lamp", "summary"),
    "vs_settings": ("k", "v"),
}

# SQL is the prepared runtime source with vsdsT() expanded; whitespace only
# is normalized. No business predicate, deadline, target or ordering changes.
QUERIES = {
    "orders_group30": "SELECT status, COUNT(*) n FROM vs_biz_orders WHERE created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY GROUP BY status",
    "orders_confirm_window": "SELECT COUNT(*) FROM vs_biz_orders WHERE status = 'new' AND deadline_at < UTC_TIMESTAMP() + INTERVAL 12 HOUR",
    "orders_ship_age": "SELECT COUNT(*) FROM vs_biz_orders WHERE status IN ('confirmed','packed') AND confirmed_at < UTC_TIMESTAMP() - INTERVAL 2 DAY",
    "returns_open": "SELECT COUNT(*) FROM vs_shop_returns WHERE status IN ('new','seller_refused','dispute')",
    "returns_deadlines": "SELECT COUNT(*) FROM vs_shop_returns WHERE (status = 'dispute' AND dispute_deadline < UTC_TIMESTAMP() + INTERVAL 1 DAY) OR (status = 'new' AND seller_deadline < UTC_TIMESTAMP())",
    "products_moderation": "SELECT COUNT(*) FROM vs_biz_products p JOIN vs_shop_seller_settings s ON s.company_id = p.company_id AND s.shop_on = 1 WHERE p.status = 'moderation'",
    "reviews_queue": "SELECT COUNT(*) FROM vs_shop_review_links l JOIN reviews r ON r.id = l.review_id WHERE r.status IN ('moderation','pending') OR (l.fraud_score >= 50 AND l.hidden = 0)",
    "shop_complaints_open": "SELECT COUNT(*) FROM vs_complaints WHERE target_type IN ('shop_review','product','seller','order') AND status IN ('new','in_review')",
    "shop_complaints_overdue": "SELECT COUNT(*) FROM vs_complaints WHERE target_type IN ('shop_review','product','seller','order') AND status IN ('new','in_review') AND due_at < UTC_TIMESTAMP()",
    "verifications_needing_review": "SELECT COUNT(*) FROM vs_verifications WHERE type = 'business' AND status IN ('manual','failed')",
    "returns_created30": "SELECT COUNT(*) FROM vs_shop_returns WHERE created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY",
    "rating_avg": "SELECT ROUND(AVG(rating),1) FROM vs_shop_review_links WHERE hidden = 0",
    "rating_count30": "SELECT COUNT(*) FROM vs_shop_review_links WHERE created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY",
    "rating_suspicious": "SELECT COUNT(*) FROM vs_shop_review_links WHERE fraud_score >= 50 AND hidden = 0",
    "sellers_base": """SELECT c.id, c.name, c.legal_form form, c.city, c.status st, c.block_reason, c.created_at,
        (SELECT v.status FROM vs_verifications v WHERE v.user_id = c.id AND v.type = 'business' ORDER BY v.id DESC LIMIT 1) ver,
        (SELECT ROUND(AVG(l.rating),1) FROM vs_shop_review_links l WHERE l.company_id = c.id AND l.hidden = 0) rating,
        (SELECT COUNT(*) FROM vs_shop_review_links l WHERE l.company_id = c.id AND l.hidden = 0) rev,
        (SELECT COUNT(*) FROM vs_biz_orders o WHERE o.company_id = c.id AND o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY) orders30,
        (SELECT ROUND(100 * AVG(o.confirmed_at IS NOT NULL AND o.confirmed_at <= o.deadline_at)) FROM vs_biz_orders o WHERE o.company_id = c.id AND o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY) sla,
        (SELECT ROUND(100 * AVG(o.status = 'cancelled' AND o.cancelled_by IN ('seller','system')), 1) FROM vs_biz_orders o WHERE o.company_id = c.id AND o.created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY) cancel,
        (SELECT COUNT(*) FROM vs_shop_returns r WHERE r.company_id = c.id AND r.status IN ('new','seller_refused','dispute')) disp,
        (SELECT COUNT(*) FROM vs_dash_shop_case k WHERE k.ref_type = 'seller' AND k.ref_id = c.id) warn,
        (SELECT note FROM vs_dash_shop_case k WHERE k.ref_type = 'seller_mgr' AND k.ref_id = c.id ORDER BY k.id DESC LIMIT 1) mgr,
        (SELECT COUNT(*) FROM vs_biz_products p WHERE p.company_id = c.id AND p.status = 'active') goods
        FROM vs_biz_companies c JOIN vs_shop_seller_settings s ON s.company_id = c.id WHERE 1 = 1 ORDER BY c.name LIMIT 300""",
    "seller_complaints30": "SELECT COUNT(*) FROM vs_complaints WHERE subject_id = ? AND created_at > UTC_TIMESTAMP() - INTERVAL 30 DAY",
    "seller_limit_active": "SELECT COUNT(*) FROM vs_dash_shop_case WHERE ref_type = 'seller_limit' AND ref_id = ? AND closed_at IS NULL AND (due_at IS NULL OR due_at > UTC_TIMESTAMP())",
    "manager_label": "SELECT mgr_no FROM vs_dash_mgr_no WHERE admin_id = ?",
    "seller_staff_active": "SELECT COUNT(*) FROM vs_biz_members WHERE company_id = ? AND status = 'active'",
    "seller_limit_note": "SELECT note FROM vs_dash_shop_case WHERE ref_type = 'seller_limit' AND ref_id = ? AND closed_at IS NULL ORDER BY id DESC LIMIT 1",
    "dispute_task_rows": "SELECT number, dispute_deadline FROM vs_shop_returns WHERE status = 'dispute' ORDER BY dispute_deadline LIMIT 3",
    "watcher_rows": "SELECT code, lamp, summary FROM vs_dash_shop_watch",
    # Conditional vssStage() dependency; known public setting key only.
    "stage_rules_marked": "SELECT v FROM vs_settings WHERE k = ?",
    # Source-confirmed bootstrap feature() cache; already used before home.
    "feature_cache": "SELECT `k`,`v` FROM `vs_settings` WHERE `k` LIKE 'feature.%'",
}
QUERIES = {key: " ".join(sql.split()) for key, sql in QUERIES.items()}
HOME_QUERY_IDS = tuple(QUERIES)[:22]
DEPENDENT_IDS = {"seller_complaints30", "seller_limit_active", "manager_label", "seller_staff_active", "seller_limit_note"}
COUNT_IDS = {key for key, sql in QUERIES.items() if sql.startswith("SELECT COUNT(*)")}
ROW_LIMITS = {"orders_group30": 100, "sellers_base": 300, "manager_label": 10,
              "dispute_task_rows": 3, "watcher_rows": 100, "feature_cache": 1000,
              "stage_rules_marked": 10}
KNOWN_SQLSTATES = {"00000", "01000", "02000", "08001", "08006", "28000", "23000", "40001", "42000", "42S01", "42S02", "42S21", "42S22", "HY000", "HY001", "HY093"}
KNOWN_SDK_CODES = {"db_query_failed", "database_query_failed", "db_error", "database_error", "query_failed", "sql_error", "database_unavailable", "database_disabled", "database_not_configured", "invalid_query", "invalid_sql", "forbidden_sql", "query_not_readonly", "invalid_params", "query_timeout", "timeout", "http_error", "request_failed", "handler_error", "db_read_failed"}


class ProbeFailure(RuntimeError):
    def __init__(self, code):
        super().__init__(code)
        self.safe_code = code


def _require(value, code):
    if not value:
        raise ProbeFailure(code)


def _safe_error(exc=None, payload=None):
    info = {"error_type": type(exc).__name__ if exc is not None else "SdkQueryRejected"}
    if isinstance(exc, ProbeFailure):
        info["error_code"] = exc.safe_code
    values = []
    if isinstance(payload, dict):
        values.append(payload)
        if isinstance(payload.get("error"), dict):
            values.append(payload["error"])
    if exc is not None:
        # Never stringify an SDK exception: it may include SQL or private rows.
        attrs = vars(exc) if hasattr(exc, "__dict__") else {}
        values.append(attrs)
        for key in ("error", "details", "response_data"):
            if isinstance(attrs.get(key), dict):
                values.append(attrs[key])
    for fields in values:
        for key in ("sqlstate", "sql_state", "code", "error_code"):
            val = fields.get(key)
            if isinstance(val, str) and val.upper() in KNOWN_SQLSTATES:
                info["sqlstate"] = val.upper()
            elif isinstance(val, str) and val.lower() in KNOWN_SDK_CODES:
                info["sdk_error_code"] = val.lower()
        for key in ("driver_code", "mysql_code", "errno"):
            val = fields.get(key)
            if not isinstance(val, bool) and re.fullmatch(r"[1-9][0-9]{3}", str(val)):
                info["driver_code"] = int(val)
        for key in ("http_status", "status_code"):
            val = fields.get(key)
            if type(val) is int and 400 <= val <= 599:
                info["http_status"] = val
    return info


def _rows(result):
    _require(isinstance(result, dict), "query_result_not_object")
    _require(result.get("ok") is not False and not result.get("error"), "sdk_query_failed")
    rows = result.get("rows")
    _require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows), "query_rows_shape_unknown")
    return rows


def _schema_projection(name, ddl):
    fields = []
    for line in ddl.splitlines():
        match = re.match(r"\s*`([A-Za-z0-9_]+)`\s+([A-Za-z]+)(?:\(([0-9,]+)\))?", line)
        if not match:
            continue
        field = {"name": match.group(1), "type": match.group(2).lower(),
                 "nullable": "NOT NULL" not in line.upper(),
                 "default_current_timestamp": "CURRENT_TIMESTAMP" in line.upper()}
        if match.group(3):
            field["numeric_type_arguments"] = match.group(3)
        fields.append(field)
    names = {field["name"] for field in fields}
    missing = [key for key in TABLES[name] if key not in names]
    return {"table": name, "columns": fields, "required_columns_present": not missing,
            "missing_required_columns": missing,
            "ddl_sha256": hashlib.sha256(ddl.encode("utf-8")).hexdigest(),
            "ddl_size_bytes": len(ddl.encode("utf-8"))}


def _positive_id(value):
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,18}", str(value)):
        return None
    integer = int(value)
    return integer if integer > 0 else None


def run_shop_home_db_preflight(api, output_dir):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    report = {"schema": "viksale-shop-home-db-preflight/v1", "status": "started",
              "started_at": datetime.now(timezone.utc).isoformat(),
              "database_mutations_requested": False, "site_php_executed": False,
              "schemas": {}, "counts": {}, "queries": {}, "query_errors": {},
              "coverage": {"home_sql_templates": len(HOME_QUERY_IDS),
                           "dependent_parameter_samples_per_template": 1,
                           "all_sellers_executed": False,
                           "query_order_is_static_not_a_live_php_trace": True,
                           "sdk_session_does_not_prove_web_pdo_configuration": True,
                           "external_optional_vsBotsGet_not_executed": True,
                           "external_stage_bank_adapter_not_executed": True}}
    stage = "capabilities"
    seller_rows = []

    def save():
        (out / "shop_home_db_preflight.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def query(name, params=None, parameter_source="none"):
        sql = QUERIES[name]
        item = {"ok": False, "parameter_source": parameter_source,
                "max_rows": ROW_LIMITS.get(name, 1), "max_bytes": 131072}
        response = None
        try:
            response = api.db_query(sql, params=params, max_rows=item["max_rows"], max_bytes=item["max_bytes"])
            rows = _rows(response)
            item.update(ok=True, returned_rows=len(rows), truncated=response.get("truncated") is True)
            if name in COUNT_IDS:
                _require(len(rows) == 1 and len(rows[0]) == 1, "count_result_shape_unknown")
                value = next(iter(rows[0].values()))
                _require(not isinstance(value, bool) and re.fullmatch(r"[0-9]+", str(value)) is not None, "count_not_nonnegative_integer")
                item["aggregate_count"] = int(value)
                report["counts"][name] = item["aggregate_count"]
            if item["truncated"]:
                item["ok"] = False
                report["query_errors"][name] = {"error_type": "ProbeFailure", "error_code": "bounded_result_truncated"}
            return rows
        except Exception as exc:
            item["ok"] = False
            report["query_errors"][name] = _safe_error(exc, response)
            return []
        finally:
            report["queries"][name] = item
            save()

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
                    report["schemas"][name] = _schema_projection(name, ddl)
            _require(type(page.get("has_more")) is bool, "schema_pagination_unknown")
            if not page["has_more"]:
                report["schema_inventory"] = {"complete": True, "pages": page_number,
                                               "tables_scanned": scanned,
                                               "last_observed_pages": 7, "last_observed_tables": 657}
                break
            nxt = page.get("next_cursor")
            _require(nxt is not None and str(nxt) not in visited and nxt != cursor, "schema_cursor_invalid")
            visited.add(str(cursor))
            cursor = nxt
        else:
            raise ProbeFailure("schema_page_limit")
        report["missing_required_tables"] = sorted(set(TABLES) - set(report["schemas"]))
        report["schema_requirements_match"] = not report["missing_required_tables"] and all(x["required_columns_present"] for x in report["schemas"].values())
        save()

        # Continue independent probes after SQL failures. A schema mismatch is
        # diagnostic evidence, never a reason to run DDL or invent zero totals.
        stage = "home_selects"
        for name in HOME_QUERY_IDS:
            if name in DEPENDENT_IDS:
                candidates = seller_rows
                field = "id"
                if name == "seller_limit_active":
                    candidates = [row for row in seller_rows if row.get("st") != "blocked"]
                elif name == "manager_label":
                    field = "mgr"
                value = next((_positive_id(row.get(field)) for row in candidates if _positive_id(row.get(field)) is not None), None)
                query(name, [value if value is not None else 0], "actual_in_process" if value is not None else "sentinel_zero")
            else:
                rows = query(name)
                if name == "sellers_base":
                    # Discard all names, locations and free-text notes now.
                    seller_rows = [{key: row.get(key) for key in ("id", "st", "mgr")} for row in rows]
                rows = None

        stage = "stage_dependencies"
        flags = query("feature_cache")
        stage_read_expected = None
        if report["queries"]["feature_cache"]["ok"]:
            wanted = {"feature.shop.pay_online", "feature.integrations_goods_allowed"}
            flag_values = {row.get("k"): str(row.get("v", "")).strip().lower() in {"1", "true", "on", "yes"}
                           for row in flags if row.get("k") in wanted}
            stage_read_expected = all(flag_values.get(key, False) for key in wanted)
        flags = None
        report["coverage"]["stage_rules_read_expected_from_current_flags"] = stage_read_expected
        query("stage_rules_marked", ["shop.rules_marked_at"], "fixed_public_setting_key")

        report["coverage"]["home_sql_templates_attempted"] = sum(name in report["queries"] for name in HOME_QUERY_IDS)
        report["coverage"]["dependent_actual_samples"] = sum(report["queries"][name]["parameter_source"] == "actual_in_process" for name in DEPENDENT_IDS)
        report["coverage"]["dependent_sentinel_samples"] = sum(report["queries"][name]["parameter_source"] == "sentinel_zero" for name in DEPENDENT_IDS)
        report["first_failing_home_query_in_source_order"] = next((name for name in HOME_QUERY_IDS if name in report["query_errors"]), None)
        report["first_failing_unconditional_module_query"] = next((name for name in HOME_QUERY_IDS if name not in DEPENDENT_IDS and name in report["query_errors"]), None)
        report["status"] = "partial_read_only" if report["query_errors"] or not report["schema_requirements_match"] else "completed_read_only"
    except Exception as exc:
        report["status"] = "failed"
        report["failure_stage"] = stage
        report.update(_safe_error(exc))
    finally:
        seller_rows.clear()
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        save()
    return report
