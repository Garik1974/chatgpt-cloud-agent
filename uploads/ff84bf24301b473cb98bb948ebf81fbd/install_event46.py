"""One protected replacement of admin-checklist.html; inert until bindings are pinned.

Only the configured Site Files SDK is used. Maximum eight calls and one
protected replacement. No access or write retries; no automatic rollback.
"""
import contextlib
import hashlib
import json
import os
import re
import socket
import stat
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

# Finalization binds JOB_ID, MANIFEST_PIN and EXPECTED_AFTER after review.
# None is deliberately not execution-ready.
JOB_ID = 'ff84bf24301b473cb98bb948ebf81fbd'
MANIFEST_PIN = {'size_bytes': 2562, 'sha256': '7f03a976d215ea0b6e6ba176767dc715fd97d83c47eec3edf15a08ea5e4e0387'}
APPLICATION_INSTALLATION_JOB_ID = '652419eea7634b8088ee0ecb8c2a90f0'

STREAM_ID = "stream_224b355297"
REPOSITORY = "Garik1974/chatgpt-cloud-agent"
BRANCH = "main"
SITE_HOST = "cc131013.tw1.ru"
TARGET = 'admin-checklist.html'
BEFORE_NAME = "00-before.html"
AFTER_NAME = "00-after.html"
EXPECTED_BEFORE = {'size_bytes': 610972, 'sha256': '7e6fb0a70b4a4765d0d1f21aedef76c9d2db928f16bdf5b07769361158abfb62'}
EXPECTED_AFTER = {'size_bytes': 616542, 'sha256': 'f37ee40936818915234ae2fb41f2a980253ac27a856fff797bef85bb4fa80747'}
ACCESS_MAX_ATTEMPTS = 1
ACCESS_RETRY_DELAY_SECONDS = 0
METHOD_LIMITS = {"capabilities": 1, "stat": 2, "hash": 2, "read_to_file": 2, "write_file": 1}
MAX_SDK_CALLS = 8
MAX_SOURCE_BYTES = 1048576
MAX_MANIFEST_BYTES = 131072
MAX_REPORT_BYTES = 65536
LOCAL_DEADLINE_SECONDS = 250
OUTER_TIMEOUT_SECONDS = 280
SAFE_CLASSES = frozenset(("InstallStop", "SbxError", "SbxHttpError", "SbxFileNotFoundError",
    "URLError", "HTTPError", "gaierror", "OSError", "TimeoutError", "ConnectionError",
    "PermissionError", "FileNotFoundError", "FileExistsError", "ImportError",
    "ModuleNotFoundError", "AttributeError", "ValueError", "TypeError", "RuntimeError",
    "UnicodeDecodeError", "JSONDecodeError", "KeyboardInterrupt", "SystemExit"))


class InstallStop(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__()


class DiscardText:
    def write(self, value):
        return len(value)

    def flush(self):
        return None


def require(condition, code):
    if not condition:
        raise InstallStop(code)


def pin(data):
    return {"size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def valid_pin(value, maximum=MAX_SOURCE_BYTES):
    return (type(value) is dict and set(value) == {"size_bytes", "sha256"}
            and type(value["size_bytes"]) is int and 0 < value["size_bytes"] <= maximum
            and type(value["sha256"]) is str
            and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]) is not None)


def safe_error(error):
    """Bounded nested standard metadata, never text/repr/args/headers/config."""
    with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
        try:
            code = "DETAILS_SUPPRESSED"
            if type(error) is InstallStop:
                value = error.code
                if type(value) is str and re.fullmatch(r"[A-Z][A-Z0-9_]{0,95}", value):
                    code = value
            chain, seen = [], set()
            for _ in range(4):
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
                    value = error.code
                    if type(value) is int and 100 <= value <= 599:
                        row["http_code"] = value
                chain.append(row)
                reason = error.reason if kind is URLError else None
                cause = BaseException.__cause__.__get__(error)
                context = BaseException.__context__.__get__(error)
                error = reason if isinstance(reason, BaseException) else (cause or context)
            return {"code": code, "chain": chain}
        except BaseException:
            return {"code": "SAFE_METADATA_UNAVAILABLE", "chain": []}


def local_kind(path, directory=False):
    info = path.lstat()
    require((stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
            and not stat.S_ISLNK(info.st_mode), "LOCAL_TYPE_OR_LINK")
    require(not (getattr(info, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)), "LOCAL_REPARSE_POINT")
    return info


def read_exact_local(path, expected, maximum=MAX_SOURCE_BYTES):
    require(valid_pin(expected, maximum), "LOCAL_PIN_INVALID")
    require(local_kind(path).st_size == expected["size_bytes"], "LOCAL_SIZE_MISMATCH")
    with path.open("rb") as handle:
        data = handle.read(expected["size_bytes"] + 1)
    require(pin(data) == expected, "LOCAL_PIN_MISMATCH")
    return data


def validate_manifest(manifest, directory):
    require(type(manifest) is dict and manifest.get("schema") == "ap009-event46-single-file-install-manifest/v1"
            and manifest.get("state") == "FINAL_PINNED", "MANIFEST_NOT_FINAL")
    scope = {"job_id": JOB_ID, "stream_id": STREAM_ID, "runtime_repository": REPOSITORY,
             "branch": BRANCH, "site_origin": "https://" + SITE_HOST, "target": TARGET,
             "mode": "replace", "before_input": BEFORE_NAME, "candidate_input": AFTER_NAME,
             "expected_event": 46, "application_installation_job_id": APPLICATION_INSTALLATION_JOB_ID}
    require(all(manifest.get(k) == v for k, v in scope.items()), "MANIFEST_SCOPE_MISMATCH")
    require(manifest.get("before") == EXPECTED_BEFORE and manifest.get("after") == EXPECTED_AFTER
            and EXPECTED_BEFORE != EXPECTED_AFTER, "EXACT_CANDIDATE_PINS_REQUIRED")
    require(manifest.get("maximum_top_level_sdk_calls") == MAX_SDK_CALLS
            and manifest.get("maximum_site_write_attempts") == 1
            and manifest.get("method_limits") == METHOD_LIMITS, "MANIFEST_LIMIT_MISMATCH")
    require(manifest.get("access_maximum_attempts") == ACCESS_MAX_ATTEMPTS
            and manifest.get("access_retry_delay_seconds") == ACCESS_RETRY_DELAY_SECONDS
            and manifest.get("access_retry_only_dns_errno") is None
            and manifest.get("reconcile_after_write_error") is True, "MANIFEST_RETRY_POLICY_MISMATCH")
    inputs, evidence = manifest.get("input_pins"), manifest.get("required_evidence")
    require(type(inputs) is dict and type(evidence) is dict and 4 <= len(evidence) <= 6,
            "REVIEW_INPUTS_MISSING")
    required = {"AUTHOR_REVIEW.json", "CANDIDATE_REVIEW.json", "ROOT_REVIEW.json"}
    require(required | {"EVENT46_FACTS.json"} <= set(evidence), "REQUIRED_REVIEWS_OR_FACTS_MISSING")
    require(set(inputs) == {BEFORE_NAME, AFTER_NAME} | set(evidence), "INPUT_SET_MISMATCH")
    require(inputs.get(BEFORE_NAME) == EXPECTED_BEFORE and inputs.get(AFTER_NAME) == EXPECTED_AFTER,
            "HTML_INPUT_PINS_MISMATCH")
    for name, expected in inputs.items():
        require(type(name) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}", name)
                and valid_pin(expected), "INPUT_NAME_OR_PIN_INVALID")
    require(sum(x["size_bytes"] for x in inputs.values()) <= 10 * 1024 * 1024, "INPUT_BYTE_LIMIT")
    raw = {name: read_exact_local(directory / name, expected) for name, expected in inputs.items()}
    for name, assertions in evidence.items():
        require(name.endswith(".json") and type(assertions) is dict and 1 <= len(assertions) <= 16,
                "REVIEW_ASSERTIONS_INVALID")
        require(all(type(k) is str and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", k)
                    and type(v) in (str, int, bool) for k, v in assertions.items()), "REVIEW_ASSERTION_TYPE")
        proof = json.loads(raw[name])
        require(type(proof) is dict and all(type(proof.get(k)) is type(v) and proof.get(k) == v
                for k, v in assertions.items()), "REVIEW_ASSERTION_FAILED")
        if name in required:
            require(proof.get("all_checks_passed") is True, "REVIEW_NOT_PASSED")
        if name == "ROOT_REVIEW.json":
            require(proof.get("job_id") == JOB_ID and proof.get("target") == TARGET
                    and proof.get("approved_for_publication") is True
                    and proof.get("before_sha256") == EXPECTED_BEFORE["sha256"]
                    and proof.get("after_sha256") == EXPECTED_AFTER["sha256"], "ROOT_REVIEW_NOT_EXACT")
    facts = json.loads(raw["EVENT46_FACTS.json"])
    require(facts.get("schema") == "ap009-event46-candidate-facts/v1"
            and facts.get("event_number") == 46
            and facts.get("candidate_status") == "READY_FOR_REVIEW_NOT_PUBLISHED"
            and facts.get("installation_job_id") == APPLICATION_INSTALLATION_JOB_ID
            and facts.get("application_files_installed") == 7
            and facts.get("before") == EXPECTED_BEFORE and facts.get("after") == EXPECTED_AFTER
            and facts.get("ap009") == "fixing" and facts.get("full_ap009_acceptance") is False
            and facts.get("checklist_site_installation") == "NOT_YET_PERFORMED"
            and facts.get("ap008_phone_followup") == "USER_DEFERRED_MANGO_SMS",
            "EVENT46_FACTS_NOT_BOUND")
    raw[BEFORE_NAME].decode("utf-8", "strict")
    raw[AFTER_NAME].decode("utf-8", "strict")
    return raw


def validate_backup(receipt, started, output_directory):
    """The receipt-linked local-backup contract from reviewed installer 051b2c."""
    stack, candidates, visited = [(receipt, 0)], [], 0
    while stack:
        value, depth = stack.pop()
        visited += 1
        require(visited <= 256 and depth <= 12, "RECEIPT_STRUCTURE_LIMIT")
        if type(value) is dict:
            if value.get("remote_path") == TARGET and type(value.get("backup_path")) is str:
                candidates.append(value)
            stack.extend((v, depth + 1) for v in value.values() if type(v) in (dict, list, tuple))
        elif type(value) in (list, tuple):
            stack.extend((v, depth + 1) for v in value)
    unique = {}
    for value in candidates:
        if value.get("schema") != "cloud-agent-site-file-backup/v1" or value.get("site_domain") not in (None, SITE_HOST):
            continue
        try:
            require({k: value.get(k) for k in ("size_bytes", "sha256")} == EXPECTED_BEFORE,
                    "BACKUP_PIN_MISMATCH")
            created = datetime.fromisoformat(value["created_at"].replace("Z", "+00:00"))
            require(created.tzinfo is not None and created >= started, "BACKUP_NOT_CURRENT_WRITE")
            path = Path(value["backup_path"])
            require(path.is_absolute() and path.name == Path(TARGET).name + ".bak", "BACKUP_PATH_INVALID")
            local_kind(path.parent, directory=True)
            read_exact_local(path, EXPECTED_BEFORE)
            unique[str(path)] = {"schema": "cloud-agent-site-file-backup/v1", "remote_path": TARGET,
                "backup_path": str(path), "site_domain": value.get("site_domain"),
                "created_at": created.isoformat(), **EXPECTED_BEFORE,
                "receipt_linked": True, "local_bytes_verified": True}
        except BaseException:
            continue
    require(len(unique) == 1, "BACKUP_NOT_UNIQUELY_VERIFIED")
    verified = next(iter(unique.values()))
    # Match the SDK-created backup to the exact copy exported before this write.
    data = read_exact_local(Path(verified["backup_path"]), EXPECTED_BEFORE)
    backup_output = output_directory / "BACKUP_admin-checklist.html"
    require(read_exact_local(backup_output, EXPECTED_BEFORE) == data,
            "EXPORTED_BACKUP_DIFFERS_FROM_SDK_BACKUP")
    verified["exported_backup_name"] = "BACKUP_admin-checklist.html"
    verified["exported_backup_pin"] = EXPECTED_BEFORE
    return verified


def run():
    started_clock = time.monotonic()
    report = {"schema": "ap009-event46-single-file-installation/v1", "job_id": JOB_ID,
        "stream_id": STREAM_ID, "runtime_repository": REPOSITORY, "runtime_branch": BRANCH,
        "target": TARGET, "expected_event": 46, "application_installation_job_id": APPLICATION_INSTALLATION_JOB_ID,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "STARTED", "stage": "scope", "scope_matches": {},
        "expected_before": EXPECTED_BEFORE, "expected_after": EXPECTED_AFTER,
        "sdk_calls": {**{name: 0 for name in METHOD_LIMITS}, "total": 0},
        "method_limits": METHOD_LIMITS, "maximum_top_level_sdk_calls": MAX_SDK_CALLS,
        "site_file_write_attempts": 0, "confirmed_sdk_commits": 0,
        "all_local_inputs_verified": False, "exact_preimage_verified": False,
        "write_receipt_verified": False, "backup_verified": False,
        "backup_saved_before_write": False, "postwrite_readback_consistent": False,
        "postwrite_pin_verified": False, "postwrite_exact_bytes_verified": False,
        "postwrite_relation": "UNKNOWN", "readbacks": [], "errors": [],
        "dns_error_observed": False, "access_checks_exhausted": False,
        "access_attempts": [], "access_retry_count": 0,
        "access_passed": False, "access_recovered_after_retry": False,
        "access_maximum_attempts": ACCESS_MAX_ATTEMPTS,
        "access_retry_delay_seconds": ACCESS_RETRY_DELAY_SECONDS,
        "access_retry_only_dns_errno": None,
        "postwrite_reconciliation_attempted": False, "write_retry_attempts": 0,
        "site_hostname": SITE_HOST, "site_port": 443,
        "runtime": {"os_name": os.name, "platform": sys.platform,
                    "python_version": sys.version.split()[0], "machine_hostname": "UNKNOWN"},
        "explicit_os_resolver_calls": 0, "custom_opener_installed": False,
        "sdk_transport_modified": False, "database_calls": 0,
        "application_business_requests": 0, "php_execution": 0, "browser_actions": 0,
        "retry_attempts": 0, "restore_calls": 0, "rollback_performed": False,
        "full_ap009_acceptance": False, "ap008_phone_followup": "USER_DEFERRED_MANGO_SMS",
        "limitations": [
            "Only the exact admin-checklist.html Event46 candidate may be written; no key, configuration, account, database or other application file changes.",
            "A successful SDK overwrite must include a verified current receipt-linked local backup.",
            "SDK CAS protects backup-to-commit; a race between the caller preimage read and SDK backup remains possible.",
            "Capabilities is called once; no access retries or pauses are permitted.",
            "After one write attempt, even after a transport/DNS error, first reconcile the current server version using bounded read-only calls. Never retry or roll back the write.",
            "Readback bytes and metadata are sequential observations, not an atomic snapshot.",
            "In-flight SDK requests cannot be interrupted by the local deadline; the outer timeout remains required.",
            "SDK counts are top-level calls; internal DNS/HTTP/chunking/logging are outside those counts.",
            "Exact installed checklist bytes do not prove an enabled accountant feature, real accounting totals, native UI acceptance or full AP009 acceptance."]}
    api, directory, output, artifact, raw = None, None, None, None, None

    def record_error(error):
        observed = safe_error(error)
        if any(row.get("class") == "gaierror" for row in observed.get("chain", [])):
            report["dns_error_observed"] = True
        report["errors"].append({"stage": report["stage"],
            "observed_at_utc": datetime.now(timezone.utc).isoformat(), **observed})

    def sdk_call(name, operation):
        require(name in METHOD_LIMITS, "SDK_METHOD_NOT_ALLOWED")
        require(report["sdk_calls"][name] < METHOD_LIMITS[name]
                and report["sdk_calls"]["total"] < MAX_SDK_CALLS, "SDK_CALL_LIMIT")
        require(time.monotonic() - started_clock < LOCAL_DEADLINE_SECONDS, "LOCAL_DEADLINE")
        report["sdk_calls"][name] += 1
        report["sdk_calls"]["total"] += 1
        if name == "write_file":
            report["site_file_write_attempts"] += 1
        with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
            return operation()

    def confirm_access():
        report["stage"] = "configured_sdk_capabilities_attempt_1"
        attempt = {"attempt": 1, "started_at_utc": datetime.now(timezone.utc).isoformat()}
        try:
            caps = sdk_call("capabilities", lambda: api.capabilities())
            features = caps.get("features", {}) if type(caps) is dict else {}
            require(type(features) is dict and features.get("sha256") is True
                    and features.get("resumable_upload") is True,
                    "REQUIRED_FILE_CAPABILITIES_NOT_CONFIRMED")
        except BaseException as error:
            attempt.update({"status": "FAILED", "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                            "retry_permitted": False, "error": safe_error(error)})
            report["access_attempts"].append(attempt)
            report["access_checks_exhausted"] = True
            raise
        attempt.update({"status": "PASSED", "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                        "sha256": True, "resumable_upload": True})
        report["access_attempts"].append(attempt)
        report["access_passed"] = True

    def remote_pin():
        info = sdk_call("stat", lambda: api.stat(TARGET))
        require(type(info) is dict and info.get("type") == "file", "TARGET_NOT_REGULAR_FILE")
        require(all(info[flag] is False for flag in ("is_link", "is_symlink") if flag in info),
                "TARGET_LINK_OR_AMBIGUOUS_FLAG")
        require(type(info.get("size")) is int and 0 < info["size"] <= MAX_SOURCE_BYTES, "TARGET_SIZE_LIMIT")
        hashed = sdk_call("hash", lambda: api.hash(TARGET))
        actual = {"size_bytes": info["size"], "sha256": hashed.get("sha256") if type(hashed) is dict else None}
        require(valid_pin(actual), "REMOTE_PIN_INVALID")
        return actual

    def capture_readback(name, expected):
        require(name in ("BEFORE_READBACK.html", "AFTER_READBACK.html"), "READBACK_NAME_INVALID")
        require(expected in (EXPECTED_BEFORE, EXPECTED_AFTER), "READBACK_KNOWN_PIN_REQUIRED")
        # Unknown concurrent bytes must never enter the runtime output tree.
        with tempfile.TemporaryDirectory(prefix="event46_readback_") as temp:
            downloaded = Path(temp) / "bootstrap.html"
            sdk_call("read_to_file", lambda: api.read_to_file(TARGET, str(downloaded)))
            require(0 < local_kind(downloaded).st_size <= MAX_SOURCE_BYTES, "READBACK_SIZE_LIMIT")
            with downloaded.open("rb") as handle:
                data = handle.read(MAX_SOURCE_BYTES + 1)
            require(0 < len(data) <= MAX_SOURCE_BYTES, "READBACK_BYTE_LIMIT")
            require(pin(data) == expected, "READBACK_KNOWN_PIN_MISMATCH")
            data.decode("utf-8", "strict")
            destination = output / name
            with destination.open("xb") as handle:
                handle.write(data)
            actual = pin(data)
            read_exact_local(destination, actual)
            report["readbacks"].append({"name": name, **actual})
            return data

    try:
        require(type(JOB_ID) is str and re.fullmatch(r"[0-9a-f]{32}", JOB_ID)
                and valid_pin(MANIFEST_PIN, MAX_MANIFEST_BYTES) and valid_pin(EXPECTED_AFTER), "FINAL_BINDINGS_REQUIRED")
        for key, expected in (("CLOUD_AGENT_JOB_ID", JOB_ID), ("CLOUD_AGENT_STREAM_ID", STREAM_ID),
                              ("CLOUD_AGENT_REPOSITORY", REPOSITORY), ("CLOUD_AGENT_BRANCH", BRANCH)):
            report["scope_matches"][key] = os.environ.get(key) == expected
            require(report["scope_matches"][key], "WORKING_SCOPE_MISMATCH")
        site = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
        ok = site.scheme == "https" and site.netloc == SITE_HOST and site.path in ("", "/") and not site.query and not site.fragment
        report["scope_matches"]["CLOUD_AGENT_SITE_URL"] = ok
        require(ok, "SITE_ORIGIN_MISMATCH")
        directory, output_root = Path(os.environ["CLOUD_AGENT_INPUT_DIR"]), Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
        require(directory.is_absolute() and output_root.is_absolute(), "LOCAL_DIRECTORIES_NOT_ABSOLUTE")
        local_kind(directory, directory=True)
        local_kind(output_root, directory=True)
        output = output_root / ("checklist_event46_install_" + JOB_ID)
        output.mkdir(exist_ok=False)
        artifact = (output / "SINGLE_FILE_INSTALLATION.json").open("x", encoding="utf-8", newline="\n")
        hostname = socket.gethostname()
        require(hostname.upper() == "GARIK", "MACHINE_BINDING")
        if type(hostname) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,252}", hostname):
            report["runtime"]["machine_hostname"] = hostname
        report["stage"] = "local_input_validation"
        manifest = json.loads(read_exact_local(directory / "INSTALL_MANIFEST.json", MANIFEST_PIN, MAX_MANIFEST_BYTES))
        raw = validate_manifest(manifest, directory)
        report["all_local_inputs_verified"] = True
        report["input_pins_verified"] = manifest["input_pins"]
        report["stage"] = "configured_sdk_capabilities"
        with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
            import sbx
        api = sbx.files_v2
        confirm_access()
        report["stage"] = "exact_remote_preimage"
        observed = remote_pin()
        report["observed_before_pin"] = observed
        require(observed == EXPECTED_BEFORE, "CURRENT_BASELINE_MISMATCH")
        before = capture_readback("BEFORE_READBACK.html", EXPECTED_BEFORE)
        require(pin(before) == EXPECTED_BEFORE and before == raw[BEFORE_NAME], "PREIMAGE_EXACT_BYTES_MISMATCH")
        report["exact_preimage_verified"] = True
        report["stage"] = "export_exact_backup_before_write"
        backup_output = output / "BACKUP_admin-checklist.html"
        with backup_output.open("xb") as handle:
            handle.write(before)
        require(read_exact_local(backup_output, EXPECTED_BEFORE) == before, "PREWRITE_BACKUP_MISMATCH")
        report["backup_saved_before_write"] = True
        report["prewrite_backup"] = {"name": "BACKUP_admin-checklist.html", **EXPECTED_BEFORE,
                                   "saved_at_utc": datetime.now(timezone.utc).isoformat(),
                                   "source": "EXACT_SERVER_PREIMAGE_READBACK"}
        require(read_exact_local(directory / AFTER_NAME, EXPECTED_AFTER) == raw[AFTER_NAME], "CANDIDATE_CHANGED")
        require(report["site_file_write_attempts"] == 0, "DUPLICATE_WRITE_FORBIDDEN")
        report["stage"] = "protected_write"
        write_started = datetime.now(timezone.utc)
        try:
            receipt = sdk_call("write_file", lambda: api.write_file(TARGET, str(directory / AFTER_NAME), overwrite=True))
            require(type(receipt) is dict and receipt.get("committed") is True and receipt.get("path") == TARGET
                    and receipt.get("sha256") == EXPECTED_AFTER["sha256"]
                    and receipt.get("bytes") == EXPECTED_AFTER["size_bytes"], "WRITE_RECEIPT_MISMATCH")
            report["write_receipt_verified"] = True
            report["confirmed_sdk_commits"] = 1
            report["backup"] = validate_backup(receipt, write_started, output)
            report["backup_verified"] = True
        except BaseException as error:
            record_error(error)
        finally:
            if report["site_file_write_attempts"]:
                report["stage"] = "readonly_postwrite_reconciliation"
                report["postwrite_reconciliation_attempted"] = True
                try:
                    observed = remote_pin()
                    report["observed_after_pin"] = observed
                    report["postwrite_relation"] = ("CANDIDATE_BYTES" if observed == EXPECTED_AFTER else
                        ("BASELINE_BYTES" if observed == EXPECTED_BEFORE else "OTHER_BYTES"))
                    require(observed in (EXPECTED_BEFORE, EXPECTED_AFTER), "POSTWRITE_UNKNOWN_BYTES_NOT_EXPORTED")
                    after = capture_readback("AFTER_READBACK.html", observed)
                    require(pin(after) == observed, "POSTWRITE_METADATA_READBACK_MISMATCH")
                    report["postwrite_readback_consistent"] = True
                    report["postwrite_pin_verified"] = observed == EXPECTED_AFTER
                    report["postwrite_exact_bytes_verified"] = after == raw[AFTER_NAME]
                    require(report["postwrite_pin_verified"] and report["postwrite_exact_bytes_verified"],
                            "POSTWRITE_NOT_EXACT_CANDIDATE")
                except BaseException as error:
                    record_error(error)
    except BaseException as error:
        record_error(error)
    finally:
        success = (not report["errors"] and report["site_file_write_attempts"] == 1
                   and all(report[key] is True for key in ("all_local_inputs_verified", "exact_preimage_verified", "backup_saved_before_write",
                       "write_receipt_verified", "backup_verified", "postwrite_pin_verified", "postwrite_exact_bytes_verified")))
        if success:
            report["status"] = "INSTALLED_EXACT_SDK_READBACK"
        elif not report["site_file_write_attempts"]:
            report["status"] = "FAILED_BEFORE_WRITE"
        elif report["postwrite_readback_consistent"] and report["postwrite_exact_bytes_verified"]:
            report["status"] = "CANDIDATE_VERIFIED_AFTER_WRITE_ERROR"
        elif report["postwrite_readback_consistent"] and report["postwrite_relation"] == "BASELINE_BYTES":
            report["status"] = "BASELINE_VERIFIED_AFTER_WRITE_ERROR"
        else:
            report["status"] = "WRITE_ATTEMPTED_RECONCILIATION_REQUIRED"
        report["stage"] = "finished"
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["elapsed_seconds"] = round(time.monotonic() - started_clock, 3)
        try:
            require(artifact is not None, "OUTPUT_NOT_RESERVED")
            encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
            require(len(encoded.encode("utf-8")) <= MAX_REPORT_BYTES, "REPORT_SIZE_LIMIT")
            artifact.write(encoded)
            artifact.flush()
        except BaseException:
            report["status"] = "OUTPUT_NOT_CONFIRMED"
        finally:
            if artifact is not None:
                try:
                    artifact.close()
                except BaseException:
                    report["status"] = "OUTPUT_NOT_CONFIRMED"
        print(json.dumps({"job_id": JOB_ID, "status": report["status"],
            "site_file_write_attempts": report["site_file_write_attempts"],
            "confirmed_sdk_commits": report["confirmed_sdk_commits"],
            "sdk_calls": report["sdk_calls"]["total"], "rollback_performed": False,
            "first_error": report["errors"][0] if report["errors"] else None}))
    return 0 if report["status"] == "INSTALLED_EXACT_SDK_READBACK" else 2


if __name__ == "__main__":
    raise SystemExit(run())

