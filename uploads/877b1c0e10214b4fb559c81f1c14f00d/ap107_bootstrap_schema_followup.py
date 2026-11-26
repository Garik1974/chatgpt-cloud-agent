"""AP107 narrow read-only follow-up: bootstrap hash + categories/ads DDL.

No browser, login, PHP execution, application request, SELECT, DML, site write,
configuration/secret file read, or raw source export. Only public files_v2 calls.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

STREAM = "stream_224b355297"
QUEUE = "Garik1974/chatgpt-cloud-agent"
SOURCE_REF = "87b715e2a5d658e54351bbd1b2b42c22f7f12d41"
BOOTSTRAP_SIZE = 8737
BOOTSTRAP_SHA = "b41f24a6737392a24e783ea776b6735e2329cf08358563ce3578cefceb574413"
TARGETS = ("categories", "ads")
REPORT = "ap107_bootstrap_schema_followup_report.json"


class CheckFailed(Exception):
    pass


class Discard(io.TextIOBase):
    def write(self, value):
        return len(value)


def need(value, code):
    if not value:
        raise CheckFailed(code)


def error(exc):
    return {"error_code": str(exc)} if isinstance(exc, CheckFailed) else {"error_type": type(exc).__name__[:80]}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def unpack(raw):
    need(type(raw) is dict, "response_not_object")
    return raw["data"] if type(raw.get("data")) is dict else raw


def context():
    job = os.environ.get("CLOUD_AGENT_JOB_ID", "")
    need(re.fullmatch(r"[0-9a-f]{32}", job) is not None, "invalid_job_context")
    need(os.environ.get("CLOUD_AGENT_STREAM_ID") == STREAM, "wrong_stream")
    need(os.environ.get("CLOUD_AGENT_REPOSITORY") == QUEUE, "wrong_repository")
    need(os.environ.get("CLOUD_AGENT_BRANCH") == "main", "wrong_branch")
    u = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
    need(u.scheme == "https" and u.netloc == "cc131013.tw1.ru" and u.path in ("", "/") and not u.query and not u.fragment, "wrong_site")
    out = Path(os.environ.get("CLOUD_AGENT_OUTPUT_DIR", ""))
    need(out.is_absolute() and out.is_dir(), "invalid_output_directory")
    need(not (out / REPORT).exists(), "report_exists")
    return job, out.resolve()


def inspect_bootstrap(api):
    result = {"path": "bootstrap.php", "expected_size_bytes": BOOTSTRAP_SIZE,
              "expected_sha256": BOOTSTRAP_SHA, "source_contents_exported": False}
    try:
        with tempfile.TemporaryDirectory(prefix="ap107-bootstrap-read-") as tmp:
            target = Path(tmp) / "source.bin"
            api.read_to_file("bootstrap.php", str(target))
            need(target.is_file() and not target.is_symlink(), "readback_not_regular_file")
            need(target.stat().st_size <= 1024 * 1024, "readback_over_limit")
            data = target.read_bytes()
        result.update(size_bytes=len(data), sha256=digest(data))
        result["pin_matches"] = len(data) == BOOTSTRAP_SIZE and result["sha256"] == BOOTSTRAP_SHA
        result["status"] = "match" if result["pin_matches"] else "drift"
        if result["pin_matches"]:
            # Values proved by the pinned source; never evaluate/import PHP.
            result["pinned_source_mapping"] = {"VSCAT_T": "categories", "VSCAT_WHERE": "active = 1",
              "VSCAT_T_ADS": "ads", "VSCAT_ADS_WHERE": "status = 'published' AND hidden = 0"}
    except Exception as exc:
        result.update(status="unavailable", **error(exc))
    return result


def inspect_schema(api, features):
    result = {"status": "started", "complete": False, "pages": 0, "target_tables": [],
              "fk_dependencies": [], "rows_exported": False, "select_queries": 0, "dml_calls": 0}
    if features.get("database") is not True:
        result["status"] = "database_capability_unavailable"
        return result
    try:
        need(callable(getattr(api, "db_ping", None)) and callable(getattr(api, "db_schema", None)), "sdk_schema_method_missing")
        ping = unpack(api.db_ping())
        need(ping.get("connected") is not False and ping.get("ok") is not False, "ping_explicit_failure")
        cursor, seen, tables = 0, set(), {}
        for page_number in range(200):
            cursor_key = json.dumps(cursor, ensure_ascii=True, sort_keys=True)
            need(cursor_key not in seen, "schema_cursor_cycle")
            seen.add(cursor_key)
            page = unpack(api.db_schema(limit=100, cursor=cursor))
            need(type(page.get("tables")) is list and type(page.get("has_more")) is bool, "schema_shape_unknown")
            need(page.get("scan_truncated") is not True, "schema_truncated")
            result["pages"] = page_number + 1
            result["connection_confirmed_by_schema"] = True
            for item in page["tables"]:
                need(type(item) is dict, "table_shape_unknown")
                name = item.get("table", item.get("name", item.get("table_name")))
                ddl = item.get("create_sql")
                need(type(name) is str and re.fullmatch(r"[A-Za-z0-9_$]{1,64}", name), "table_identifier_unknown")
                need(name not in tables, "schema_duplicate_table")
                need(type(ddl) is str and 0 < len(ddl.encode("utf-8")) <= 131072, "ddl_unavailable")
                tables[name] = ddl
            need(len(tables) <= 20000, "schema_table_limit")
            if page["has_more"] is False:
                result["complete"] = True
                break
            nxt = page.get("next_cursor")
            need(type(nxt) in (int, str) and nxt != cursor, "invalid_next_cursor")
            need(not isinstance(nxt, str) or len(nxt) <= 1024, "cursor_over_limit")
            cursor = nxt
        need(result["complete"], "schema_page_limit")
        result["table_count"] = len(tables)
        result["missing_targets"] = [name for name in TARGETS if name not in tables]
        for name in TARGETS:
            if name in tables:
                result["target_tables"].append({"name": name, "create_sql": tables[name], "sha256": digest(tables[name].encode("utf-8"))})
        refs = re.compile(r"\bREFERENCES\s+(?:`?([A-Za-z0-9_$]+)`?\s*\.\s*)?`?([A-Za-z0-9_$]+)`?\s*\(", re.I)
        for name, ddl in tables.items():
            for match in refs.finditer(ddl):
                target = match.group(2)
                if name in TARGETS or target in TARGETS:
                    edge = {"from_table": name, "to_table": target}
                    if match.group(1):
                        edge["referenced_schema_identifier"] = match.group(1)
                    if edge not in result["fk_dependencies"]:
                        result["fk_dependencies"].append(edge)
        result["dependency_extraction"] = "identifier_index_only_not_full_trigger_or_cascade_review"
        result["status"] = "targets_missing" if result["missing_targets"] else "observed"
    except Exception as exc:
        result.update(status="incomplete", **error(exc))
    return result


def main():
    job, out = context()
    report = {"schema": "viksale-ap107-bootstrap-schema-followup/v1", "job_id": job, "stream_id": STREAM,
      "source_ref": SOURCE_REF, "started_at_utc": datetime.now(timezone.utc).isoformat(), "status": "started",
      "site_file_writes": 0, "database_writes": 0, "select_queries": 0, "browser_started": False,
      "php_executed": False, "config_db_read": False, "crud_acceptance": False}
    with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()):
        try:
            import sbx
            api = sbx.files_v2
            for method in ("capabilities", "read_to_file"):
                need(callable(getattr(api, method, None)), "sdk_method_missing")
            caps = api.capabilities()
            need(type(caps) is dict and type(caps.get("features")) is dict, "capabilities_shape_unknown")
            features = caps["features"]
            report["capabilities"] = {k: features.get(k) if type(features.get(k)) is bool else None for k in
                ("database", "database_write", "database_table_backups", "database_group_restore", "database_idempotency")}
            report["bootstrap"] = inspect_bootstrap(api)
            report["db_schema"] = inspect_schema(api, features)
            report["status"] = "observation_completed"
        except Exception as exc:
            report.update(status="observation_incomplete", **error(exc))
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    with (out / REPORT).open("x", encoding="utf-8", newline="\n") as target:
        json.dump(report, target, ensure_ascii=False, indent=2)
        target.write("\n")
    print(json.dumps({"report": REPORT, "status": report["status"]}))
    return 0 if report["status"] == "observation_completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
