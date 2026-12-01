"""Bounded metadata-only inspection of native server and local site-file backup catalogs."""
import contextlib
import json
import os
import re
import socket
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

JOB_ID = '12836fb7eb4c44408ad725eec5a21ad6'
STREAM_ID = "stream_224b355297"
REPOSITORY = "Garik1974/chatgpt-cloud-agent"
BRANCH = "main"
SITE_HOST = "cc131013.tw1.ru"
MAX_EVENTS = 64
MARKER = "ap008.server_backup_metadata.audit_ready"
SAFE_CLASSES = {"gaierror", "URLError", "HTTPError", "SbxError", "SbxHttpError",
    "TimeoutError", "ConnectionError", "OSError", "PermissionError", "ImportError",
    "ModuleNotFoundError", "ValueError", "TypeError", "RuntimeError", "SSLError",
    "SSLCertVerificationError", "KeyboardInterrupt", "SystemExit"}


class DiscardText:
    def write(self, value):
        return len(value)
    def flush(self):
        pass


def safe_error(error):
    with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
        try:
            result, seen = [], set()
            for _ in range(6):
                if not isinstance(error, BaseException) or id(error) in seen:
                    break
                seen.add(id(error))
                kind = type(error)
                name = kind.__name__
                row = {"class": name if name in SAFE_CLASSES else "OTHER_EXCEPTION"}
                if kind in (OSError, socket.gaierror, TimeoutError, ConnectionError, PermissionError):
                    for field in ("errno", "winerror"):
                        value = getattr(error, field, None)
                        if type(value) is int and -(2**31) <= value < 2**31:
                            row[field] = value
                if kind is HTTPError:
                    code = error.code
                    if type(code) is int and 100 <= code <= 599:
                        row["http_status"] = code
                result.append(row)
                reason = error.reason if kind is URLError else None
                cause = BaseException.__cause__.__get__(error)
                context = BaseException.__context__.__get__(error)
                error = reason if isinstance(reason, BaseException) else (cause or context)
            return result
        except BaseException:
            return [{"class": "ERROR_METADATA_UNAVAILABLE"}]


def safe_hostname(value):
    if type(value) is bytes:
        try:
            value = value.decode("ascii", "strict")
        except UnicodeError:
            return None
    if type(value) is str and re.fullmatch(r"[A-Za-z0-9_.-]{1,253}", value):
        return value
    return None


def safe_port(value):
    if type(value) is int and 1 <= value <= 65535:
        return value
    if type(value) is str and re.fullmatch(r"[0-9]{1,5}", value):
        numeric = int(value)
        return numeric if 1 <= numeric <= 65535 else None
    return None


class HostnameObserver:
    def __init__(self):
        self.active = False
        self.registration_confirmed = False
        self.callback_error = False
        self.overflow = False
        self.events = []
        self.counts = {"urllib.Request": 0, "http.client.connect": 0, "socket.getaddrinfo": 0}

    def __call__(self, event, args):
        # Audit callbacks must never change the SDK outcome or print arguments.
        try:
            if event == MARKER:
                self.registration_confirmed = True
                return
            if not self.active or event not in self.counts:
                return
            self.counts[event] = min(self.counts[event] + 1, 65535)
            if len(self.events) >= MAX_EVENTS:
                self.overflow = True
                return
            row = {"event": event, "hostname": None}
            if event == "urllib.Request":
                # Do not access data, headers, or any other urllib audit argument.
                if len(args) >= 1 and type(args[0]) is str:
                    row["hostname"] = safe_hostname(urlsplit(args[0]).hostname)
            elif event == "http.client.connect":
                # Never access self (args[0]) or the connection's configuration.
                if len(args) >= 3:
                    row["hostname"] = safe_hostname(args[1])
                    row["port"] = safe_port(args[2])
            elif event == "socket.getaddrinfo":
                if len(args) >= 3:
                    row["hostname"] = safe_hostname(args[0])
                    row["port"] = safe_port(args[1])
                    family = args[2]
                    if type(family) in (int, socket.AddressFamily):
                        number = int(family)
                        row["family"] = {int(socket.AF_UNSPEC): "AF_UNSPEC",
                            int(socket.AF_INET): "AF_INET", int(socket.AF_INET6): "AF_INET6"}.get(number, "OTHER")
            self.events.append(row)
        except BaseException:
            self.callback_error = True
        return None


def require(ok):
    if not ok:
        raise RuntimeError()


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class MetadataStop(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__()


def check(ok, code):
    if not ok:
        raise MetadataStop(code)


SOURCE_CLASSES = (
    "current_root_relative_vs_env", "dot_current_root_relative_vs_env",
    "root_style_private_vs_env", "parent_relative_private_vs_env",
    "absolute_other_vs_env", "other_relative_vs_env")


def classify_source(value):
    # String classification only: no filesystem lookup, resolution or path output.
    check(type(value) is str and 0 < len(value) <= 4096 and "\0" not in value, "UNSUPPORTED_PATH_METADATA")
    name = value.replace("\\", "/")
    if name.rsplit("/", 1)[-1] != "vs.env":
        return None
    if name == "private/vs.env":
        return "current_root_relative_vs_env"
    if name == "./private/vs.env":
        return "dot_current_root_relative_vs_env"
    if name == "/private/vs.env":
        return "root_style_private_vs_env"
    if name.startswith("../") and name.endswith("/private/vs.env"):
        return "parent_relative_private_vs_env"
    if name.startswith("/") or re.match(r"^[A-Za-z]:/", name):
        return "absolute_other_vs_env"
    return "other_relative_vs_env"


def inspect_server_page(value, requested_cursor, seen_ids, expected_total):
    # Pagination is required to walk the known catalog. Unattributed records
    # remain explicitly UNKNOWN while other returned metadata can be inspected.
    fields = {"items", "count", "total", "cursor", "has_more"}
    check(type(value) is dict and len(value) <= 100 and fields.issubset(value), "SERVER_ENVELOPE_UNRECOGNIZED")
    check(type(value["items"]) is list and type(value["has_more"]) is bool, "SERVER_ENVELOPE_TYPES")
    for field in ("count", "total", "cursor"):
        check(type(value[field]) is int and 0 <= value[field] <= 2147483647, "SERVER_PAGINATION_TYPES")
    items = value["items"]
    check(len(items) <= 100 and value["count"] == len(items), "SERVER_COUNT_MISMATCH")
    check(value["total"] >= len(items) and value["cursor"] == requested_cursor, "SERVER_CURSOR_OR_TOTAL_MISMATCH")
    if expected_total is not None:
        check(value["total"] == expected_total, "SERVER_TOTAL_CHANGED")
    if value["has_more"]:
        check(type(value.get("next_cursor")) is int and requested_cursor < value["next_cursor"] <= 2147483647,
              "SERVER_PAGINATION_NO_ADVANCE")
        check(bool(items), "SERVER_EMPTY_NONTERMINAL_PAGE")
        next_cursor = value["next_cursor"]
    else:
        # A terminal cursor is not consumed or used to infer coverage.
        next_cursor = 0
    expected_types = {"backup_id": str, "original_path": str, "size_bytes": int,
                      "modified": int, "sha256": str, "created_at": int}
    def kind_of(v):
        return {type(None): "null", str: "string", int: "integer", bool: "boolean",
                float: "number", list: "array", dict: "object"}.get(type(v), "other")
    counts = {kind: 0 for kind in SOURCE_CLASSES}
    type_variants = {}; unattributed = 0; identity_issues = 0; nonobjects = 0
    for record in items:
        if type(record) is not dict:
            nonobjects += 1; unattributed += 1; identity_issues += 1
            continue
        for field, expected in expected_types.items():
            if field not in record:
                tag = "missing"
            elif type(record[field]) is expected:
                continue
            else:
                tag = kind_of(record[field])
            bucket = type_variants.setdefault(field, {})
            bucket[tag] = bucket.get(tag, 0) + 1
        identifier = record.get("backup_id")
        if type(identifier) is str and 0 < len(identifier) <= 4096:
            if identifier in seen_ids:
                identity_issues += 1
            else:
                seen_ids.add(identifier)
                check(len(seen_ids) <= 1000, "SERVER_RECORD_BUDGET")
        else:
            identity_issues += 1
        original = record.get("original_path")
        if type(original) is not str or not 0 < len(original) <= 4096 or "\0" in original:
            unattributed += 1
            continue
        source_kind = classify_source(original)
        if source_kind is not None:
            counts[source_kind] += 1
    return {"returned_records": len(items), "reported_total": value["total"],
            "has_more": value["has_more"], "candidate_count": sum(counts.values()),
            "candidate_counts_by_source_class": counts,
            "unattributed_original_path_records": unattributed,
            "unverifiable_or_duplicate_identity_records": identity_issues,
            "non_object_records": nonobjects,
            "metadata_field_type_variants": type_variants,
            "terminal_next_cursor_type": None if value["has_more"] else
                (kind_of(value["next_cursor"]) if "next_cursor" in value else "missing")}, next_cursor


def inspect_local_catalog(value):
    # Only inspect the SDK result; never open any backup/configuration body.
    records, nodes, seen = [], [value], 0
    unknown_leaf_records = 0
    unparsed_json_containers = 0
    parsed_json_containers = 0
    parsed_json_input_chars = 0
    while nodes:
        require(seen < 5000)
        current = nodes.pop(); seen += 1
        if type(current) is dict:
            if current.get("schema") == "cloud-agent-site-file-backup/v1":
                require(type(current.get("remote_path")) is str)
                records.append(current)
                require(len(records) <= 1000)
                continue
            if "remote_path" in current or "backup_path" in current:
                unknown_leaf_records += 1
                continue
            require(len(current) <= 1000)
            children = []
            for child in current.values():
                if type(child) in (dict, list):
                    children.append(child)
                elif type(child) is str and child.lstrip().startswith(("{", "[")):
                    if len(child) > 262144 or parsed_json_input_chars + len(child) > 1048576:
                        unparsed_json_containers += 1
                        continue
                    try:
                        parsed_json_input_chars += len(child)
                        decoded = json.loads(child)
                        if type(decoded) in (dict, list):
                            children.append(decoded)
                            parsed_json_containers += 1
                        else:
                            unparsed_json_containers += 1
                    except (ValueError, RecursionError):
                        unparsed_json_containers += 1
            if not children:
                unknown_leaf_records += 1
            nodes.extend(children)
        elif type(current) is list:
            require(len(current) <= 1000)
            for child in current:
                if type(child) in (dict, list):
                    nodes.append(child)
                else:
                    unknown_leaf_records += 1
    candidates = []
    for rec in records:
        # Exact allowlist for the source already observed by production PHP.
        # No raw path, file size, content hash or backup identifier is exported.
        kind = classify_source(rec["remote_path"])
        if kind is None:
            continue
        row = {"source_class": kind, "created_at_utc": None,
               "catalog_verified_flag": rec.get("verified") is True,
               "site_binding": "UNKNOWN"}
        raw_time = rec.get("created_at")
        if type(raw_time) is str and len(raw_time) <= 40:
            try:
                dt = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
                if dt.tzinfo is not None:
                    row["created_at_utc"] = dt.astimezone(timezone.utc).isoformat()
            except (ValueError, OverflowError):
                pass
        domain = rec.get("site_domain")
        if type(domain) is str:
            row["site_binding"] = "MATCH_TARGET_DOMAIN" if domain == SITE_HOST else "DIFFERENT_DOMAIN"
        candidates.append(row)
    catalog_status = ("PARTIAL_SCHEMA" if unknown_leaf_records or unparsed_json_containers else
                      ("KNOWN_RECORDS_OBSERVED" if records else "SCHEMA_UNRECOGNIZED"))
    return {"catalog_status": catalog_status,
            "root_type": "dict" if type(value) is dict else "list",
            "recognized_record_count": len(records),
            "unrecognized_record_count": unknown_leaf_records,
            "unparsed_json_container_count": unparsed_json_containers,
            "parsed_json_container_count": parsed_json_containers,
            "candidate_count": len(candidates), "candidates": candidates[:20],
            "candidate_details_truncated": len(candidates) > 20,
            "candidate_counts_by_source_class": {kind: sum(x["source_class"] == kind for x in candidates) for kind in SOURCE_CLASSES},
            "at_requested_limit": len(records) == 1000,
            "scope": "returned local Cloud Agent site-file backup metadata only",
            "global_history_completeness_proven": False,
            "historical_key_identity_proven": False}


def run():
    started = time.monotonic(); output = None; observer = HostnameObserver()
    report = {"schema": "ap008-native-server-backup-metadata-finish/v1", "job_id": JOB_ID,
              "stream_id": STREAM_ID, "repository": REPOSITORY, "branch": BRANCH,
              "expected_site_host": SITE_HOST, "started_at_utc": utc_now(),
              "status": "NOT_STARTED", "stage": "scope_validation",
              "sdk_calls": {"capabilities": 0, "backup_list": 0, "site_file_backups": 0, "total": 0},
              "maximum_sdk_calls": 11, "maximum_server_pages": 10, "server_page_limit": 100,
              "local_catalog_limit": 1000, "access_attempts": [],
              "site_file_content_read_calls": 0, "site_file_hash_calls": 0,
              "backup_body_read_calls": 0, "site_file_write_calls": 0,
              "restore_calls": 0, "database_calls": 0, "application_business_requests": 0,
              "php_execution_calls": 0, "browser_actions": 0, "key_changes": 0,
              "explicit_dns_probe_calls": 0, "transport_modified": False,
              "backup_list_restore_capability": False,
              "server_catalog": {"pages": [], "records_observed": 0, "reported_total": None,
                  "pagination_end_observed": False, "known_envelope_consumed_to_end": False,
                  "candidate_count": 0, "candidate_counts_by_source_class": {k: 0 for k in SOURCE_CLASSES},
                  "unattributed_original_path_records": 0, "unverifiable_or_duplicate_identity_records": 0,
                  "catalog_origin": "CONFIGURED_NATIVE_SITE_CATALOG",
                  "independent_record_site_binding": "NOT_PROVIDED_BY_CONTRACT",
                  "record_timestamp_status": "INTEGER_UNITS_UNPROVEN_NOT_EXPORTED"},
              "local_catalog": {"status": "NOT_CALLED"},
              "global_history_completeness_proven": False, "historical_key_identity_proven": False,
              "metadata_contract_scope": "Paging remains strict; invalid record identity/path stays UNKNOWN and never implies absence; other readable records are still searched",
              "contract_evidence": {"sdk_wrapper_sha256": "687bb3ae9272607040104935191168ef77906bf5ff7cb02aa447c9d5ed5d4281",
                  "prior_native_report_sha256": "71ceae4b7ee1eb891f5fc66718964944f1b464ca817acda71e837388d017e371"},
              "limitations": [
                  "This job calls only native backup catalogs; no explicit backup/configuration body, content hash, restore or write method is used.",
                  "SDK/server internal implementation is not audited here; explicit method counters do not claim absence of unobserved internal reads or hashes.",
                  "Server records have no independent site_domain; origin is the configured native endpoint. Relative/absolute path classes are candidates, not proof of authoritative key history.",
                  "Server created_at/modified integer units are unproven; their values and invented ISO dates are not exported.",
                  "Local catalog source binding is UNKNOWN unless a metadata site_domain matches; a catalog verified flag is not key-identity proof.",
                  "Known catalogs are bounded; provider/external archives and other machines are not searched. Unknown, partial, changing or exhausted pagination stops without absence claims.",
                  "No new user account, profile write, synthetic case, original PDF request or key/configuration change occurs."]}
    def call(name, fn):
        check(time.monotonic() - started < 210, "DEADLINE_BEFORE_SDK_CALL")
        limit = {"capabilities": 0, "backup_list": 10, "site_file_backups": 1}[name]
        check(report["sdk_calls"][name] < limit and report["sdk_calls"]["total"] < 11, "SDK_CALL_BUDGET")
        report["sdk_calls"][name] += 1; report["sdk_calls"]["total"] += 1
        with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
            return fn()
    try:
        check(re.fullmatch(r"[0-9a-f]{32}", JOB_ID) is not None, "JOB_BINDING")
        for key, expected in (("CLOUD_AGENT_JOB_ID", JOB_ID), ("CLOUD_AGENT_STREAM_ID", STREAM_ID),
                              ("CLOUD_AGENT_REPOSITORY", REPOSITORY), ("CLOUD_AGENT_BRANCH", BRANCH)):
            check(os.environ.get(key) == expected, "RUNTIME_SCOPE_BINDING")
        site = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
        check(site.scheme == "https" and site.netloc == SITE_HOST and site.path in ("", "/")
              and not site.query and not site.fragment, "SITE_HOST_BINDING")
        root = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
        check(root.is_absolute() and root.is_dir(), "OUTPUT_SCOPE")
        output = (root / "SERVER_BACKUP_METADATA_FINISH.json").open("x", encoding="utf-8", newline="\n")
        host = socket.gethostname()
        report["runtime"] = {"program": "Cloud Agent Python worker", "os_name": os.name,
                             "python_version": ".".join(str(v) for v in sys.version_info[:3]),
                             "machine_hostname": host if re.fullmatch(r"[A-Za-z0-9_.-]{1,253}", host) else "UNKNOWN"}
        check(host.upper() == "GARIK", "MACHINE_BINDING")
        with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
            import sbx
            import inspect
            sys.addaudithook(observer)
            sys.audit(MARKER)
        check(observer.registration_confirmed, "AUDIT_REGISTRATION")
        # Reuse the immediately preceding same-task native capability observation.
        # No capabilities/DNS diagnostic is repeated in this metadata-only replay.
        report["backup_list_restore_capability"] = True
        report["capability_evidence_scope"] = "PRIOR_SAME_TASK_OBSERVATION_NOT_RECHECKED"
        report["prior_access_evidence"] = {
            "job_id": "62936412282240a5b27ffc884b0b296c",
            "primary_sha256": "13ffecb16c673d602cd6b7cdada8ed121e91aa7f2f94ebd45f339bfd3abd92d6",
            "access_passed_at_utc": "2026-12-01T17:17:26.237505+00:00",
            "backup_list_restore_confirmed": True}
        report["stage"] = "server_backup_catalog_signature"
        with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
            signature = inspect.signature(sbx.files_v2.backup_list)
        check({"limit", "cursor"}.issubset(signature.parameters), "BACKUP_LIST_SIGNATURE")
        check(not any(p.default is inspect.Parameter.empty and p.name not in ("limit", "cursor") and
                      p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
                      for p in signature.parameters.values()), "BACKUP_LIST_REQUIRED_ARGUMENTS")
        cursor = 0; seen_cursors = set(); seen_ids = set(); expected_total = None
        for page_number in range(1, 11):
            report["stage"] = "server_backup_catalog_page"
            check(cursor not in seen_cursors, "SERVER_CURSOR_CYCLE")
            seen_cursors.add(cursor)
            observer.active = True
            try:
                metadata = call("backup_list", lambda: sbx.files_v2.backup_list(limit=100, cursor=cursor))
            finally:
                observer.active = False
            page, next_cursor = inspect_server_page(metadata, cursor, seen_ids, expected_total)
            del metadata
            if expected_total is None:
                expected_total = page["reported_total"]
                report["server_catalog"]["reported_total"] = expected_total
            page["page_number"] = page_number
            report["server_catalog"]["pages"].append(page)
            report["server_catalog"]["records_observed"] += page["returned_records"]
            report["server_catalog"]["candidate_count"] += page["candidate_count"]
            report["server_catalog"]["unattributed_original_path_records"] += page["unattributed_original_path_records"]
            report["server_catalog"]["unverifiable_or_duplicate_identity_records"] += page["unverifiable_or_duplicate_identity_records"]
            for kind in SOURCE_CLASSES:
                report["server_catalog"]["candidate_counts_by_source_class"][kind] += page["candidate_counts_by_source_class"][kind]
            if not page["has_more"]:
                report["server_catalog"]["pagination_end_observed"] = True
                check(report["server_catalog"]["records_observed"] == expected_total, "SERVER_TOTAL_NOT_FULLY_OBSERVED")
                report["server_catalog"]["known_envelope_consumed_to_end"] = True
            if page["candidate_count"]:
                report["status"] = "SERVER_VS_ENV_CANDIDATE_METADATA_FOUND"
                report["stage"] = "candidate_metadata_stop"
                break
            if not page["has_more"]:
                break
            check(page_number < 10, "SERVER_PAGE_BUDGET_REACHED_UNKNOWN")
            cursor = next_cursor
        if report["server_catalog"]["candidate_count"] == 0:
            check(report["server_catalog"]["known_envelope_consumed_to_end"], "SERVER_CATALOG_NOT_COMPLETE")
            report["stage"] = "local_backup_catalog_signature"
            with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
                signature = inspect.signature(sbx.files_v2.site_file_backups)
            check("limit" in signature.parameters, "LOCAL_BACKUP_SIGNATURE")
            check(not any(p.default is inspect.Parameter.empty and p.name != "limit" and
                          p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
                          for p in signature.parameters.values()), "LOCAL_BACKUP_REQUIRED_ARGUMENTS")
            report["stage"] = "local_backup_catalog_basename_classification"
            observer.active = True
            try:
                metadata = call("site_file_backups", lambda: sbx.files_v2.site_file_backups(limit=1000))
            finally:
                observer.active = False
            check(type(metadata) in (list, dict), "LOCAL_CATALOG_ENVELOPE")
            local = inspect_local_catalog(metadata)
            del metadata
            report["local_catalog"] = local
            check(local["catalog_status"] == "KNOWN_RECORDS_OBSERVED", "LOCAL_CATALOG_UNKNOWN_OR_PARTIAL")
            if local["candidate_count"]:
                report["status"] = "LOCAL_VS_ENV_CANDIDATE_METADATA_FOUND"
                report["stage"] = "candidate_metadata_stop"
            else:
                check(not local["at_requested_limit"], "LOCAL_CATALOG_LIMIT_UNKNOWN")
                uncertain_records = (report["server_catalog"]["unattributed_original_path_records"] or
                                     report["server_catalog"]["unverifiable_or_duplicate_identity_records"])
                report["status"] = ("BOUNDED_CATALOGS_CHECKED_WITH_UNATTRIBUTED_METADATA" if uncertain_records else
                                    "KNOWN_CATALOG_RESULTS_CHECKED_NO_VS_ENV_CANDIDATE")
                report["stage"] = "bounded_catalogs_complete"
    except BaseException as error:
        observer.active = False
        report["status"] = "STOPPED_WITHOUT_SITE_OR_KEY_WRITE"
        report["stop_reason"] = (error.code if type(error) is MetadataStop and type(error.code) is str
            and re.fullmatch(r"[A-Z][A-Z0-9_]{0,95}", error.code) else "SDK_OR_UNCLASSIFIED_FAILURE")
        report["error"] = {"observed_at_utc": utc_now(), "chain": safe_error(error)}
    finally:
        observer.active = False
        report["access_audit"] = {"registration_confirmed": observer.registration_confirmed,
            "callback_error": observer.callback_error, "records_overflowed": observer.overflow,
            "counts": observer.counts, "events": observer.events}
        report["finished_at_utc"] = utc_now()
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        if output is not None:
            json.dump(report, output, ensure_ascii=False, indent=2); output.write("\n"); output.close()
        print(json.dumps({"job_id": JOB_ID, "status": report["status"],
                          "sdk_calls": report["sdk_calls"]["total"], "site_writes": 0, "key_changes": 0}))
    return 2 if report["status"] == "STOPPED_WITHOUT_SITE_OR_KEY_WRITE" else 0


if __name__ == "__main__":
    raise SystemExit(run())
