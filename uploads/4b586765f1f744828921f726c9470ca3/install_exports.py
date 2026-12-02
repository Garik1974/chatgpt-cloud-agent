"""Inert AP009 five-file export installer; final builder must bind JOB_ID/MANIFEST_PIN.

Only the configured Site Files SDK. No application, SQL, provider, feature
activation, retry or automatic rollback. The existing layout cache references are updated last.
"""
import base64
import contextlib
import hashlib
import json
import os
import re
import socket
import stat
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

JOB_ID = '4b586765f1f744828921f726c9470ca3'
MANIFEST_PIN = {'size_bytes': 126042, 'sha256': '7228cd87510902d1b441327b05f192b555f52582a98c8aab346a949a9b31703a'}
STREAM = "stream_224b355297"
REPOSITORY = "Garik1974/chatgpt-cloud-agent"
HOST = "cc131013.tw1.ru"
SOURCE_PROJECT_COMMIT = "e5137f14adac8562dcf513f3618309855e3e30d7"
PLAN = (('api/v7/_acc_export.php', 'create'), ('api/v7/admin-acc.php', 'replace'), ('admin2/assets/vs-dash-acc.css', 'replace'), ('admin2/assets/vs-dash-acc.js', 'replace'), ('admin2/_layout.php', 'replace'))
BEFORE_PINS = {'api/v7/admin-acc.php': {'size_bytes': 2899, 'sha256': '43f0add7a3db8b725a1a95f9ebe05ecf5919e62a77d4c9e03f15a20605500de0'}, 'admin2/assets/vs-dash-acc.js': {'size_bytes': 26013, 'sha256': 'c57eebcc65d0a8425e9b6bca726f0cd8c941a80b0987caedc59f8bfbf25c0f60'}, 'admin2/assets/vs-dash-acc.css': {'size_bytes': 4886, 'sha256': 'e7161083c098aa6e1ceca1d7b39085e7dcbf924d0f4878e0be79d4e641b045b8'}, 'admin2/_layout.php': {'size_bytes': 16622, 'sha256': '1f738ed753ea85a13348595cb7714fa9012f7e6d8a4ca4c4d95a35b0355b9227'}}
METHOD_LIMITS = {"capabilities": 1, "stat": 10, "hash": 13, "read_to_file": 9, "write_file": 5}
MAX_SDK_CALLS = 38
MAX_FILE = 1048576
MAX_RAW_BUNDLE = 3145728
MAX_MANIFEST = 6291456
MAX_REPORT = 131072
DEADLINE = 300
OUTER_TIMEOUT = 360
REVIEW_KEYS = ("tests_passed", "independent_all_checks_passed", "root_approved")


class Stop(Exception):
    pass


class Discard:
    def write(self, value): return len(value)
    def flush(self): pass


def require(ok, code):
    if not ok: raise Stop(code)


def pin(data):
    return {"size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def valid_pin(value, maximum=MAX_FILE):
    return (type(value) is dict and set(value) == {"size_bytes", "sha256"}
            and type(value["size_bytes"]) is int and 0 < value["size_bytes"] <= maximum
            and type(value["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]) is not None)


def safe_error(error):
    """Bounded standard metadata only; never response text, headers or config."""
    code = str(error) if type(error) is Stop else "DETAILS_SUPPRESSED"
    if not re.fullmatch(r"[A-Z0-9_]{1,90}", code): code = "DETAILS_SUPPRESSED"
    result = {"code": code, "chain": []}
    names = {"Stop", "SbxError", "SbxHttpError", "SbxFileNotFoundError", "HTTPError", "URLError", "gaierror", "OSError", "RuntimeError", "ValueError", "TypeError", "FileNotFoundError", "FileExistsError", "PermissionError", "TimeoutError", "ConnectionError", "UnicodeDecodeError", "KeyboardInterrupt", "SystemExit"}
    seen = set()
    for _ in range(4):
        if not isinstance(error, BaseException) or id(error) in seen: break
        seen.add(id(error)); kind = type(error)
        row = {"class": kind.__name__ if kind.__name__ in names else "OTHER_EXCEPTION"}
        if kind in (OSError, socket.gaierror, TimeoutError, ConnectionError, PermissionError):
            value = getattr(error, "errno", None)
            if type(value) is int and -(2**31) <= value < 2**31: row["errno"] = value
        if kind is HTTPError and type(error.code) is int: row["http_status"] = error.code
        result["chain"].append(row)
        reason = error.reason if kind is URLError else None
        error = reason if isinstance(reason, BaseException) else (BaseException.__cause__.__get__(error) or BaseException.__context__.__get__(error))
    return result


def regular(path, directory=False):
    info = path.lstat()
    require((stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
            and not stat.S_ISLNK(info.st_mode), "LOCAL_TYPE")
    require(not (getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)), "LOCAL_REPARSE_POINT")
    return info


def local_bytes(path, expected, maximum=MAX_FILE):
    require(valid_pin(expected, maximum) and regular(path).st_size == expected["size_bytes"], "LOCAL_PIN_SIZE")
    with path.open("rb") as handle: data = handle.read(expected["size_bytes"] + 1)
    require(pin(data) == expected, "LOCAL_PIN_HASH")
    return data


def backup_from_receipt(receipt, entry, started, saved):
    """Reuse the successful AP008 native receipt-linked backup contract."""
    stack = [(receipt, 0)]; matches = {}; visited = 0
    while stack:
        value, depth = stack.pop(); visited += 1
        require(visited <= 256 and depth <= 12, "RECEIPT_BOUND")
        if type(value) is dict:
            if value.get("schema") == "cloud-agent-site-file-backup/v1" and value.get("remote_path") == entry["path"]:
                try:
                    require(value.get("site_domain") in (None, HOST), "BACKUP_SITE")
                    require({key: value.get(key) for key in ("size_bytes", "sha256")} == entry["before"], "BACKUP_PIN")
                    created = datetime.fromisoformat(value["created_at"].replace("Z", "+00:00"))
                    require(created.tzinfo is not None and created >= started, "BACKUP_TIME")
                    path = Path(value["backup_path"])
                    require(path.is_absolute() and path.name == Path(entry["path"]).name + ".bak", "BACKUP_PATH")
                    regular(path.parent, directory=True)
                    require(local_bytes(path, entry["before"]) == local_bytes(saved, entry["before"]), "BACKUP_BYTES")
                    matches[str(path)] = {"remote_path": entry["path"], "backup_path": str(path), "created_at": created.isoformat(), **entry["before"], "receipt_linked": True, "exact_bytes_verified": True, "exported_backup": saved.name}
                except (Stop, KeyError, TypeError, ValueError, OSError):
                    pass
            stack.extend((item, depth + 1) for item in value.values() if type(item) in (dict, list, tuple))
        elif type(value) in (list, tuple):
            stack.extend((item, depth + 1) for item in value)
    require(len(matches) == 1, "BACKUP_NOT_UNIQUELY_VERIFIED")
    return next(iter(matches.values()))


def run():
    start = time.monotonic(); out = None; api = None; native_missing = None; active_row = None
    report = {"schema": "ap009-summary-exports-installation/v1", "job_id": JOB_ID, "stream_id": STREAM,
        "site_origin": "https://" + HOST, "source_project_commit": SOURCE_PROJECT_COMMIT,
        "started_at_utc": datetime.now(timezone.utc).isoformat(), "status": "STARTED", "stage": "scope",
        "files": [], "errors": [], "sdk_calls": {key: 0 for key in METHOD_LIMITS},
        "method_limits": METHOD_LIMITS, "maximum_sdk_calls": MAX_SDK_CALLS,
        "site_write_attempts": 0, "confirmed_commits": 0, "verified_files": 0,
        "all_preimages_verified_before_writes": False, "write_retries": 0, "access_retries": 0,
        "rollback_calls": 0, "database_calls": 0, "application_requests": 0, "provider_requests": 0,
        "php_executions": 0, "browser_actions": 0, "feature_activation": False,
        "configuration_changes": False, "full_ap009_acceptance": False}

    def call(name, fn):
        require(name in METHOD_LIMITS and report["sdk_calls"][name] < METHOD_LIMITS[name], "SDK_CALL_LIMIT")
        require(sum(report["sdk_calls"].values()) < MAX_SDK_CALLS, "SDK_TOTAL_LIMIT")
        require(time.monotonic() - start < DEADLINE, "DEADLINE")
        report["sdk_calls"][name] += 1
        with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()): return fn()

    def remote_pin(path):
        meta = call("stat", lambda: api.stat(path))
        require(type(meta) is dict and meta.get("type") == "file"
                and all(meta[key] is False for key in ("is_link", "is_symlink") if key in meta), "REMOTE_TYPE")
        hashed = call("hash", lambda: api.hash(path))
        actual = {"size_bytes": meta.get("size"), "sha256": hashed.get("sha256") if type(hashed) is dict else None}
        require(valid_pin(actual), "REMOTE_PIN_INVALID")
        return actual

    def capture_known(path, name, expected):
        # Unknown current bytes never enter the export directory.
        with tempfile.TemporaryDirectory(prefix="ap009_verified_read_") as temporary:
            downloaded = Path(temporary) / "source.bin"
            call("read_to_file", lambda: api.read_to_file(path, str(downloaded)))
            data = local_bytes(downloaded, expected); data.decode("utf-8", "strict")
            with (out / name).open("xb") as handle: handle.write(data)
            return data

    def confirm_absent(path):
        try:
            call("stat", lambda: api.stat(path))
        except BaseException as error:
            if type(error) is native_missing: return
            raise
        raise Stop("NEW_PATH_ALREADY_EXISTS")

    def write_once(entry, row, candidate):
        require(row["write_attempts"] == 0, "DUPLICATE_WRITE_FORBIDDEN")
        def send():
            # Count an attempt only when the guarded SDK call is actually invoked.
            row["write_attempts"] = 1; report["site_write_attempts"] += 1
            row["write_started_at_utc"] = datetime.now(timezone.utc).isoformat()
            row["status"] = "WRITE_ATTEMPTED"
            return api.write_file(entry["path"], str(candidate), overwrite=entry["mode"] == "replace")
        return call("write_file", send)

    try:
        require(type(JOB_ID) is str and re.fullmatch(r"[0-9a-f]{32}", JOB_ID)
                and int(JOB_ID, 16) != 0 and valid_pin(MANIFEST_PIN, MAX_MANIFEST), "FINAL_BINDINGS_REQUIRED")
        for key, expected in {"CLOUD_AGENT_JOB_ID": JOB_ID, "CLOUD_AGENT_STREAM_ID": STREAM,
                "CLOUD_AGENT_REPOSITORY": REPOSITORY, "CLOUD_AGENT_BRANCH": "main"}.items():
            require(os.environ.get(key) == expected, "SCOPE_MISMATCH")
        url = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
        require(url.scheme == "https" and url.netloc == HOST and url.path in ("", "/")
                and not url.query and not url.fragment, "SITE_MISMATCH")
        require(os.name == "nt" and socket.gethostname().upper() == "GARIK", "MACHINE_MISMATCH")
        inp = Path(os.environ["CLOUD_AGENT_INPUT_DIR"]); output_root = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
        require(inp.is_absolute() and output_root.is_absolute(), "DIRECTORIES_NOT_ABSOLUTE")
        regular(inp, True); regular(output_root, True)
        directory = output_root / ("ap009_exports_install_" + JOB_ID)
        directory.mkdir(exist_ok=False); out = directory
        manifest = json.loads(local_bytes(inp / "INSTALL_BUNDLE.json", MANIFEST_PIN, MAX_MANIFEST))
        require(type(manifest) is dict and manifest.get("schema") == "ap009-install-bundle/v1"
                and manifest.get("state") == "FINAL_PINNED" and manifest.get("job_id") == JOB_ID, "BUNDLE_SCOPE")
        require(manifest.get("stream_id") == STREAM and manifest.get("site_origin") == "https://" + HOST
                and manifest.get("source_project_commit") == SOURCE_PROJECT_COMMIT, "BUNDLE_TARGET")
        require(manifest.get("feature_activation") is False and manifest.get("business_operations") is False, "BUNDLE_BUSINESS_SCOPE")
        review = manifest.get("review")
        require(type(review) is dict and set(review) == set(REVIEW_KEYS)
                and all(review[key] is True for key in REVIEW_KEYS), "FINAL_REVIEW_REQUIRED")
        require(manifest.get("method_limits") == METHOD_LIMITS and manifest.get("maximum_sdk_calls") == MAX_SDK_CALLS
                and manifest.get("deadline_seconds") == DEADLINE and manifest.get("timeout_seconds") == OUTER_TIMEOUT, "BUNDLE_LIMITS")
        entries = manifest.get("files")
        require(type(entries) is list and len(entries) == len(PLAN), "FILE_COUNT")
        candidates = {}; raw_total = 0
        for index, (entry, expected_plan) in enumerate(zip(entries, PLAN)):
            require(type(entry) is dict and set(entry) == {"path", "mode", "before", "after", "content_base64"}, "ENTRY_SHAPE")
            require((entry["path"], entry["mode"]) == expected_plan, "EXACT_PATH_ORDER_REQUIRED")
            require(entry["before"] == BEFORE_PINS.get(entry["path"]), "EXACT_BEFORE_PIN_REQUIRED")
            require(valid_pin(entry["after"]) and entry["after"] != entry["before"], "AFTER_PIN_INVALID")
            encoded = entry["content_base64"]
            require(type(encoded) is str and len(encoded) == 4 * ((entry["after"]["size_bytes"] + 2) // 3), "BASE64_BOUND")
            data = base64.b64decode(encoded, validate=True)
            require(pin(data) == entry["after"], "CANDIDATE_PIN"); data.decode("utf-8", "strict")
            raw_total += len(data); require(raw_total <= MAX_RAW_BUNDLE, "BUNDLE_BYTE_LIMIT")
            candidate = out / ("CANDIDATE_%02d_" % index + Path(entry["path"]).name)
            with candidate.open("xb") as handle: handle.write(data)
            candidates[entry["path"]] = candidate
            report["files"].append({"path": entry["path"], "mode": entry["mode"], "expected_before": entry["before"],
                "expected_after": entry["after"], "status": "NOT_CHECKED", "write_attempts": 0,
                "committed_receipt_verified": False, "exact_candidate_readback": False})
        report["review"] = review; report["manifest_pin"] = MANIFEST_PIN
        with contextlib.redirect_stdout(Discard()), contextlib.redirect_stderr(Discard()): import sbx
        api = sbx.files_v2; native_missing = getattr(sbx, "SbxFileNotFoundError", None)
        require(isinstance(native_missing, type) and issubclass(native_missing, Exception), "NATIVE_NOT_FOUND_TYPE_UNAVAILABLE")
        report["stage"] = "capabilities"
        caps = call("capabilities", api.capabilities)
        features = caps.get("features") if type(caps) is dict else None
        require(type(features) is dict and features.get("sha256") is True
                and features.get("resumable_upload") is True, "CAPABILITIES_REQUIRED")
        del caps, features
        report["stage"] = "all_preimages_before_any_write"
        for index, entry in enumerate(entries):
            row = report["files"][index]; active_row = row; row["status"] = "PREFLIGHT"
            if entry["mode"] == "create":
                confirm_absent(entry["path"])
                row["absence_confirmed"] = True
                row["absence_evidence"] = "stat raised exact sbx.SbxFileNotFoundError"
            else:
                actual_before = remote_pin(entry["path"]); row["observed_before"] = actual_before
                require(actual_before == entry["before"], "PREIMAGE_PIN_MISMATCH")
                name = "BACKUP_%02d_" % index + Path(entry["path"]).name
                capture_known(entry["path"], name, entry["before"])
                row["prewrite_backup"] = {"name": name, **entry["before"]}
            row["status"] = "PREFLIGHT_VERIFIED"
        report["all_preimages_verified_before_writes"] = True
        for index, entry in enumerate(entries):
            row = report["files"][index]; active_row = row; report["stage"] = "install_" + str(index)
            row["status"] = "PREWRITE"
            if entry["mode"] == "replace":
                hashed = call("hash", lambda: api.hash(entry["path"]))
                require(type(hashed) is dict and hashed.get("sha256") == entry["before"]["sha256"], "PREWRITE_CONCURRENT_CHANGE")
            local_bytes(candidates[entry["path"]], entry["after"])
            write_error = None
            try:
                receipt = write_once(entry, row, candidates[entry["path"]])
                require(type(receipt) is dict and receipt.get("committed") is True and receipt.get("path") == entry["path"]
                        and receipt.get("sha256") == entry["after"]["sha256"]
                        and receipt.get("bytes") == entry["after"]["size_bytes"], "WRITE_RECEIPT_MISMATCH")
                row["committed_receipt_verified"] = True; report["confirmed_commits"] += 1
                if entry["mode"] == "replace":
                    started = datetime.fromisoformat(row["write_started_at_utc"])
                    row["sdk_backup"] = backup_from_receipt(receipt, entry, started, out / row["prewrite_backup"]["name"])
            except BaseException as error:
                write_error = safe_error(error); row["write_error"] = write_error
            finally:
                if row["write_attempts"] == 1:
                    row["reconciliation_attempted"] = True
                    try:
                        actual = remote_pin(entry["path"]); row["observed_after"] = actual
                        if actual == entry["after"]:
                            relation = "CANDIDATE_BYTES"
                        elif entry["before"] is not None and actual == entry["before"]:
                            relation = "REVIEWED_PREIMAGE_BYTES"
                        else:
                            relation = "UNKNOWN_CURRENT_BYTES_NOT_EXPORTED"
                        row["postwrite_relation"] = relation
                        if relation != "UNKNOWN_CURRENT_BYTES_NOT_EXPORTED":
                            name = "POSTREAD_%02d_" % index + Path(entry["path"]).name
                            data = capture_known(entry["path"], name, actual)
                            row["postwrite_readback"] = {"name": name, **actual}
                            row["exact_candidate_readback"] = relation == "CANDIDATE_BYTES" and data == local_bytes(candidates[entry["path"]], entry["after"])
                    except BaseException as error:
                        row["reconciliation_error"] = safe_error(error)
            require(write_error is None, "WRITE_OR_BACKUP_NOT_CONFIRMED")
            require(row["exact_candidate_readback"] is True, "READBACK_NOT_EXACT_CANDIDATE")
            row["status"] = "INSTALLED_BACKED_UP_VERIFIED" if entry["mode"] == "replace" else "CREATED_VERIFIED"
            report["verified_files"] += 1
        report["status"] = "ALL_SELECTED_FILES_INSTALLED_AND_VERIFIED"; report["stage"] = "complete"
    except BaseException as error:
        if active_row is not None and active_row["status"] not in ("INSTALLED_BACKED_UP_VERIFIED", "CREATED_VERIFIED"):
            active_row["status"] = "STOPPED_AFTER_WRITE_ATTEMPT" if active_row["write_attempts"] else "STOPPED_BEFORE_WRITE"
        report["status"] = "STOPPED_AFTER_WRITE_ATTEMPTS" if report["site_write_attempts"] else "STOPPED_BEFORE_ANY_WRITE"
        report["errors"].append({"stage": report["stage"], **safe_error(error)})
    finally:
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["elapsed_seconds"] = round(time.monotonic() - start, 3)
        report["sdk_call_total"] = sum(report["sdk_calls"].values())
        report["limitations"] = [
            "Only five exact reviewed source paths; no business HTTP, PHP execution, SQL, provider calls, auth-state changes or feature activation.",
            "The SDK creates and verifies native backup and protects backup-to-commit with CAS; caller-read-to-SDK-backup race remains possible and backup mismatch stops further writes.",
            "All preimages and native missing results precede every write. New-file races fail through overwrite=False; mode is never switched.",
            "Five sequential changes are not atomic. Confirmed commits, verified files and attempted writes are separate; layout cache references are last.",
            "After a write attempt, bounded reads reconcile known versions; unknown content is never exported. Never retry or roll back automatically.",
            "Local deadline is checked before SDK calls; an in-flight call is bounded by the outer timeout. Failed/late reconciliation leaves an honest unresolved result.",
            "SDK counts are top-level; native internal upload chunks, HTTP and logging are not counted separately.",
            "Exact file installation is not native UI, accounting totals or full AP009 acceptance. Accountant feature remains unchanged.",
        ]
        if out is not None:
            raw = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            require(len(raw) <= MAX_REPORT, "REPORT_LIMIT")
            with (out / "AP009_EXPORTS_INSTALLATION.json").open("xb") as handle: handle.write(raw)
        print(json.dumps({"job_id": JOB_ID, "status": report["status"], "writes": report["site_write_attempts"],
            "confirmed": report["confirmed_commits"], "verified": report["verified_files"], "sdk_calls": report["sdk_call_total"]}))
    return 0 if report["status"] == "ALL_SELECTED_FILES_INSTALLED_AND_VERIFIED" else 2


if __name__ == "__main__": raise SystemExit(run())
