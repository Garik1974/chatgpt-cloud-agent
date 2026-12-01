"""Bounded metadata-only inspection of the native Cloud Agent site-file backup catalog."""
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

JOB_ID = 'af5fcb461fc04ea1ba5d1d066d502f7a'
STREAM_ID = "stream_224b355297"
REPOSITORY = "Garik1974/chatgpt-cloud-agent"
BRANCH = "main"
SITE_HOST = "cc131013.tw1.ru"
MAX_EVENTS = 20
MARKER = "ap008.backup_metadata.audit_ready"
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


def inspect_catalog(value):
    # Only inspect the SDK result; never open any backup/configuration body.
    records, nodes, seen = [], [value], 0
    unknown_leaf_records = 0
    unparsed_json_containers = 0
    parsed_json_containers = 0
    parsed_json_input_chars = 0
    while nodes:
        require(seen < 500)
        current = nodes.pop(); seen += 1
        if type(current) is dict:
            if current.get("schema") == "cloud-agent-site-file-backup/v1":
                require(type(current.get("remote_path")) is str)
                records.append(current)
                require(len(records) <= 100)
                continue
            if "remote_path" in current or "backup_path" in current:
                unknown_leaf_records += 1
                continue
            require(len(current) <= 100)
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
            require(len(current) <= 100)
            for child in current:
                if type(child) in (dict, list):
                    nodes.append(child)
                else:
                    unknown_leaf_records += 1
    candidates = []
    for rec in records:
        # Exact allowlist for the source already observed by production PHP.
        # No raw path, file size, content hash or backup identifier is exported.
        if rec["remote_path"] not in ("private/vs.env", "/private/vs.env"):
            continue
        row = {"source_class": "site_root_private_vs_env", "created_at_utc": None,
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
            "candidate_count": len(candidates), "candidates": candidates,
            "at_requested_limit": len(records) == 100,
            "scope": "returned local Cloud Agent site-file backup metadata only",
            "global_history_completeness_proven": False,
            "historical_key_identity_proven": False}


def run():
    started = time.monotonic(); output = None; observer = HostnameObserver()
    report = {"schema": "ap008-key-source-backup-metadata/v1", "job_id": JOB_ID,
              "stream_id": STREAM_ID, "repository": REPOSITORY, "branch": BRANCH,
              "expected_site_host": SITE_HOST, "started_at_utc": utc_now(),
              "status": "NOT_STARTED", "stage": "scope_validation",
              "sdk_calls": {"capabilities": 0, "site_file_backups": 0, "total": 0},
              "maximum_sdk_calls": 4, "backup_index_limit": 100, "access_attempts": [],
              "site_file_content_read_calls": 0, "site_file_hash_calls": 0,
              "backup_body_read_calls": 0, "site_file_write_calls": 0,
              "restore_calls": 0, "database_calls": 0, "application_business_requests": 0,
              "php_execution_calls": 0, "browser_actions": 0, "key_changes": 0,
              "explicit_dns_probe_calls": 0, "transport_modified": False,
              "limitations": [
                  "SDK listing reads its own metadata; no backup/configuration body read or hash method is invoked by this job.",
                  "The catalog is local to this Cloud Agent machine, not a complete Timeweb or other-machine backup inventory.",
                  "A matching relative path without site_domain is an unbound candidate, not an authoritative project/key source.",
                  "Catalog existence/verified flags do not prove key identity, previous decryption, key bytes, or historical compatibility.",
                  "Only fixed categories, counts, timestamps and native access metadata are exported; no paths/hashes/sizes from backup records.",
                  "No new profile, synthetic case or original PDF request is made."]}
    def call(name, fn):
        require(time.monotonic() - started < 120)
        limit = {"capabilities": 3, "site_file_backups": 1}[name]
        require(report["sdk_calls"][name] < limit and report["sdk_calls"]["total"] < 4)
        report["sdk_calls"][name] += 1; report["sdk_calls"]["total"] += 1
        with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
            return fn()
    try:
        require(re.fullmatch(r"[0-9a-f]{32}", JOB_ID) is not None)
        for key, expected in (("CLOUD_AGENT_JOB_ID", JOB_ID), ("CLOUD_AGENT_STREAM_ID", STREAM_ID),
                              ("CLOUD_AGENT_REPOSITORY", REPOSITORY), ("CLOUD_AGENT_BRANCH", BRANCH)):
            require(os.environ.get(key) == expected)
        site = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
        require(site.scheme == "https" and site.netloc == SITE_HOST and site.path in ("", "/")
                and not site.query and not site.fragment)
        root = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
        require(root.is_absolute() and root.is_dir())
        output = (root / "KEY_SOURCE_BACKUP_METADATA.json").open("x", encoding="utf-8", newline="\n")
        host = socket.gethostname()
        report["runtime"] = {"program": "Cloud Agent Python worker", "os_name": os.name,
                             "python_version": ".".join(str(v) for v in sys.version_info[:3]),
                             "machine_hostname": host if re.fullmatch(r"[A-Za-z0-9_.-]{1,253}", host) else "UNKNOWN"}
        require(host.upper() == "GARIK")
        with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
            import sbx
            sys.addaudithook(observer)
            sys.audit(MARKER)
        require(observer.registration_confirmed)
        report["stage"] = "ordinary_sdk_access"
        for number in range(1, 4):
            attempt = {"number": number, "started_at_utc": utc_now()}
            try:
                observer.active = True
                caps = call("capabilities", lambda: sbx.files_v2.capabilities())
                require(type(caps) is dict and type(caps.get("features")) is dict)
                attempt.update(status="PASSED", finished_at_utc=utc_now())
                report["access_attempts"].append(attempt)
                del caps
                break
            except BaseException as error:
                observer.active = False
                chain = safe_error(error)
                attempt.update(status="FAILED", finished_at_utc=utc_now(), error=chain)
                report["access_attempts"].append(attempt)
                retry = any(row.get("class") == "gaierror" and
                            (row.get("errno") == 11002 or row.get("winerror") == 11002) for row in chain)
                if retry and number < 3:
                    require(time.monotonic() - started + 10 < 120)
                    attempt["retry_pause_seconds"] = 10
                    time.sleep(10)
                    continue
                raise
            finally:
                observer.active = False
        report["stage"] = "local_backup_metadata"
        with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
            import inspect
            signature = inspect.signature(sbx.files_v2.site_file_backups)
        require("limit" in signature.parameters)
        require(not any(p.default is inspect.Parameter.empty and p.name != "limit" and
                        p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
                        for p in signature.parameters.values()))
        metadata = call("site_file_backups", lambda: sbx.files_v2.site_file_backups(limit=100))
        require(type(metadata) in (list, dict))
        report["catalog"] = inspect_catalog(metadata)
        del metadata
        if report["catalog"]["catalog_status"] == "KNOWN_RECORDS_OBSERVED":
            report["status"] = "READ_ONLY_BACKUP_METADATA_CHECKED"
            report["stage"] = "complete"
        else:
            report["status"] = "STOPPED_UNRECOGNIZED_OR_PARTIAL_CATALOG"
            report["stage"] = "metadata_schema_stop"
    except BaseException as error:
        observer.active = False
        report["status"] = "STOPPED_WITHOUT_SITE_OR_KEY_WRITE"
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
    return 0 if report["status"] == "READ_ONLY_BACKUP_METADATA_CHECKED" else 2


if __name__ == "__main__":
    raise SystemExit(run())
