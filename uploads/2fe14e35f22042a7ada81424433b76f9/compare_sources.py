"""Bounded read-only AP008 inventory and explicitly bound AP009 source comparison. No site writes, business requests, database operations or absence probes."""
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

JOB_ID = '2fe14e35f22042a7ada81424433b76f9'
AP008_EXPECTED_FILES = [{'path': 'admin-checklist.html', 'expected_installed': {'size_bytes': 610972, 'sha256': '7e6fb0a70b4a4765d0d1f21aedef76c9d2db928f16bdf5b07769361158abfb62'}}, {'path': 'admin2/_layout.php', 'expected_installed': {'size_bytes': 16392, 'sha256': '4225d49e0f4e75da43c180790d6791e488b520bd7d84ff8329b9a3d5c1509849'}}, {'path': 'admin2/assets/vs-dash-owner.min.js', 'expected_installed': {'size_bytes': 102429, 'sha256': '23890e3a4956dabd4b72ab4cd364aeff2926dfc3b24970130c9522ebd6ac57d7'}}, {'path': 'api/v7/admin-owner.php', 'expected_installed': {'size_bytes': 46468, 'sha256': 'bdf3b2bb1435025018d04b3fcd33e9da7c327310b51afa2de9b0a7764b29ead3'}}, {'path': 'api/v7/lk-owner-profile.php', 'expected_installed': {'size_bytes': 1991, 'sha256': 'ab09d472a90760df3967fc7b4fba7385df87735c657b24fb60abdb43340d4f13'}}, {'path': 'api/v7/lk-owner.php', 'expected_installed': {'size_bytes': 20256, 'sha256': 'eaa538a7c4bb8f89827e1919eb4a71be5b0688f3581d70ff791c152759c55967'}}, {'path': 'api/v7/lk-profile-phone.php', 'expected_installed': {'size_bytes': 9950, 'sha256': '5e120e16c1dee36de782711bb382bb895476ad4f4f4efc93dd9c1756da2a6b31'}}, {'path': 'api/v7/lk-profile.php', 'expected_installed': {'size_bytes': 33893, 'sha256': '9e07ba074c7b3da06a0e23ea0e70c7f4e9a0d279b60337706f3668c88bf30a55'}}, {'path': 'api/v7/lk-register-lib.php', 'expected_installed': {'size_bytes': 50686, 'sha256': '0e0ebface7e35e1ee314b4a458d7638e06162f359f07b246865120d3dd6a4228'}}, {'path': 'api/v7/lk-settings.php', 'expected_installed': {'size_bytes': 25699, 'sha256': '460fc1e698de7f1e2aa6122cb7323d1e8b6f1a9f3738818e4ea51c3fc0a2364c'}}, {'path': 'assets/lk/vs-lk-owner.min.css', 'expected_installed': {'size_bytes': 11033, 'sha256': '7d7e35b730d96872f2f0196789ea6eb0affb6b11e734297a40f2de90d356bb17'}}, {'path': 'assets/lk/vs-lk-owner.min.js', 'expected_installed': {'size_bytes': 57870, 'sha256': '316b6a01d689cb33c7db6de3a0ed081ad6e96eb7abd69c2389034d6706f62e42'}}, {'path': 'bootstrap.php', 'expected_installed': {'size_bytes': 10736, 'sha256': 'b57da7e02330d71da829a05a48aed8ba81c39030af9d91121c2c12e566b068d7'}}, {'path': 'index.php', 'expected_installed': {'size_bytes': 57940, 'sha256': '37ff2a6addeeffc2b4f997c9666a4732f8410bccac9f301d73d30fdfb2d31ba2'}}, {'path': 'js/vs-lk-owner-profile.js', 'expected_installed': {'size_bytes': 7141, 'sha256': 'b4593183098b3d5268dda10f0831f76f73af233ac4cca31c4fc0eb912e420bbd'}}, {'path': 'js/vs-lk-phone.js', 'expected_installed': {'size_bytes': 9047, 'sha256': '9bf934e3ce2c930c648b1ec5a2eba52ee6519d0d64f19ecc9aa2e81c9517360d'}}, {'path': 'lib/owner/VsOwnerBots.php', 'expected_installed': {'size_bytes': 22664, 'sha256': 'a40af23aee0dc48cf3507da1a8e104765717cee2f3863e4e31827a9a3081f408'}}, {'path': 'lib/owner/VsOwnerCore.php', 'expected_installed': {'size_bytes': 39088, 'sha256': '8771213a6c3bb7a3fae2dc5e995ec5624f19e0bbf3d3e3bd15f232743621b5d7'}}, {'path': 'lib/owner/VsOwnerProfile.php', 'expected_installed': {'size_bytes': 18102, 'sha256': '2827a012c69a00ee57a8f6551a701604a6861f13021344cbaec53707fd205859'}}, {'path': 'lib/owner/VsOwnerVault.php', 'expected_installed': {'size_bytes': 46890, 'sha256': 'be3ff15bfe6949081208d9eee5d87a7553494da402358eef577a0d2740c37aab'}}, {'path': 'templates/account-owner.php', 'expected_installed': {'size_bytes': 8843, 'sha256': '93fbd2c06a2e44523ea891bf241b5d7e40bbcb73ac8f2339314759cb691c3980'}}, {'path': 'templates/account-phone-section.php', 'expected_installed': {'size_bytes': 2400, 'sha256': '2de168b4d8dce9aad416b8304b7be7897772de3407576901fbe4b574810f2988'}}, {'path': 'templates/account-profile.php', 'expected_installed': {'size_bytes': 1467, 'sha256': '0753a8dad7cd3244f2e3465910939d8221ca85da2a4463caa5527c208c9cf1ac'}}, {'path': 'templates/owner-profile-section.php', 'expected_installed': {'size_bytes': 2104, 'sha256': '23ab32acbf2fbef463fc2801838cef591674ed85ae24a60b66cee709fc0edb66'}}]
AP009_SOURCE_FILES = [{'path': 'lib/VsOwnerCfg.php', 'expected_installed': {'size_bytes': 9539, 'sha256': '671618465b3b9d1dd46d79a75516beaaa9aff1bc6a036762aec5986866b2ee07'}}, {'path': 'api/v7/_lk_common.php', 'expected_installed': {'size_bytes': 27998, 'sha256': '91a998cc064f2a5e99e075f64a0d060795d648fc37fcaa23324ecc91c7724bf4'}}, {'path': 'lib/dash/VsDashAccess.php', 'expected_installed': {'size_bytes': 42848, 'sha256': '3fbd199c209d958091fc0bbab369791672210e688fdf5d6d063849b4105e34bc'}}, {'path': 'bootstrap.php', 'expected_installed': {'size_bytes': 10736, 'sha256': 'b57da7e02330d71da829a05a48aed8ba81c39030af9d91121c2c12e566b068d7'}}, {'path': 'api/v7/admin-dash.php', 'expected_installed': {'size_bytes': 29974, 'sha256': '6137750eeba161ea53769ac4a7a90c040645ff1582e320218ad0dca195e5c9f0'}}, {'path': '.htaccess', 'expected_installed': {'size_bytes': 1188, 'sha256': '3671c3b382e34f008f878431b7aa3289b8177da7e521759c42c50b0e12bd2ed8'}}, {'path': 'index.php', 'expected_installed': {'size_bytes': 57940, 'sha256': '37ff2a6addeeffc2b4f997c9666a4732f8410bccac9f301d73d30fdfb2d31ba2'}}, {'path': 'lib/dash/VsAdminSessionBridge.php', 'expected_installed': {'size_bytes': 6623, 'sha256': '6e6c61db526f6c15930616bd26572fcdeb9a4c00fa1289a47de22b18e5bb48cc'}}, {'path': 'lib/dash/VsDash.php', 'expected_installed': {'size_bytes': 58690, 'sha256': 'b19caec8b6f9fa032e8bd9d590626e70e08096bcb6abcf37ec02b1236d7e7b17'}}, {'path': 'admin/accountant.php', 'expected_installed': {'size_bytes': 1079, 'sha256': 'a208dec8bcf2cf4a5b3fedf261e3a7608eb3a8a04f57d8b7a604019b0c970f09'}}, {'path': 'admin2/index.php', 'expected_installed': {'size_bytes': 9579, 'sha256': '8e1259ecb899fa268e46ed30f546e54c3f47299b0e1310f983b0b7b5ca6d23e0'}}, {'path': 'admin2/assets/vs-dash.min.js', 'expected_installed': {'size_bytes': 194034, 'sha256': '9c103a17f356a0cae27bcbcdd361d2c1afc4cb3f2e73ed574b054bbad086fb4c'}}]
AP009_SCOPE_BOUND = True
AP009_EXPECTED_COUNT = 12
PROJECT_COMMIT = 'd4fa907c2f5e1b72bde134fe4e913d9abce36533'
EXPECTED_FILES = AP008_EXPECTED_FILES + AP009_SOURCE_FILES
STREAM_ID = "stream_224b355297"
REPOSITORY = "Garik1974/chatgpt-cloud-agent"
SITE_HOST = "cc131013.tw1.ru"
EXPORT_NAMES = {'admin/accountant.php': 'admin_accountant.CURRENT.php', 'admin2/_layout.php': 'admin2_layout.CURRENT.php', 'admin2/index.php': 'admin2_index.CURRENT.php', 'admin2/assets/vs-dash.min.js': 'vs-dash.CURRENT.min.js'}
MAX_FILE_BYTES = 1048576
MAX_REPORT_BYTES = 131072
SAFE_CLASSES = {"SbxError", "SbxHttpError", "SbxFileNotFoundError", "URLError", "HTTPError", "gaierror", "OSError", "RuntimeError", "ValueError", "TypeError", "TimeoutError", "ConnectionError", "PermissionError", "FileNotFoundError", "FileExistsError", "UnicodeDecodeError", "KeyboardInterrupt", "SystemExit"}

class DiscardText:
    def write(self, value): return len(value)
    def flush(self): return None

def require(ok):
    if not ok: raise RuntimeError()

def pin(data):
    return {"size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

def valid_pin(value):
    return (type(value) is dict and set(value) == {"size_bytes", "sha256"}
            and type(value["size_bytes"]) is int and 0 < value["size_bytes"] <= MAX_FILE_BYTES
            and type(value["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]) is not None)

def safe_error(error):
    chain, seen = [], set()
    for _ in range(5):
        if not isinstance(error, BaseException) or id(error) in seen: break
        seen.add(id(error)); kind = type(error)
        row = {"class": kind.__name__ if kind.__name__ in SAFE_CLASSES else "OTHER_EXCEPTION"}
        if kind in (OSError, socket.gaierror, TimeoutError, ConnectionError, PermissionError):
            number = getattr(error, "errno", None)
            if type(number) is int and -(2**31) <= number < 2**31: row["errno"] = number
        if kind is HTTPError and type(error.code) is int and 100 <= error.code <= 599: row["http_status"] = error.code
        chain.append(row)
        reason = error.reason if kind is URLError else None
        error = reason if isinstance(reason, BaseException) else (BaseException.__cause__.__get__(error) or BaseException.__context__.__get__(error))
    return chain

def run():
    report = {"schema": "viksale-ap008-ap009-source-comparison/v1", "project_source_commit": PROJECT_COMMIT, "job_id": JOB_ID,
              "stream_id": STREAM_ID, "site_hostname": SITE_HOST, "site_port": 443,
              "started_at_utc": datetime.now(timezone.utc).isoformat(), "status": "STARTED",
              "sdk_calls": {"capabilities": 0, "stat": 0, "hash": 0, "read_to_file": 0, "total": 0},
              "access_attempts": [], "files": [], "errors": [], "exports": [],
              "site_write_calls": 0, "database_calls": 0, "application_requests": 0,
              "explicit_dns_probe_calls": 0, "sdk_transport_modified": False,
              "limitations": ["Metadata and readbacks are sequential observations, not an atomic filesystem snapshot.",
                              "Only the 24 pinned AP008 paths and explicitly bound AP009 source paths are compared; this is not a full-site functional test.",
                              "Top-level SDK counts do not enumerate native internal transport requests."]}
    output = None
    started = time.monotonic()
    limits = None
    def call(name, operation):
        require(name in limits and report["sdk_calls"][name] < limits[name])
        require(report["sdk_calls"]["total"] < sum(limits.values()) and time.monotonic() - started < 250)
        report["sdk_calls"][name] += 1; report["sdk_calls"]["total"] += 1
        with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()):
            return operation()
    try:
        require(type(JOB_ID) is str and re.fullmatch(r"[0-9a-f]{32}", JOB_ID) is not None)
        require(AP009_SCOPE_BOUND is True)
        require(type(AP008_EXPECTED_FILES) is list and len(AP008_EXPECTED_FILES) == 24)
        require(type(AP009_SOURCE_FILES) is list and type(AP009_EXPECTED_COUNT) is int
                and 1 <= AP009_EXPECTED_COUNT <= 16 and len(AP009_SOURCE_FILES) == AP009_EXPECTED_COUNT)
        combined = {}
        for spec in AP008_EXPECTED_FILES + AP009_SOURCE_FILES:
            require(type(spec) is dict and type(spec.get("path")) is str)
            if spec["path"] in combined:
                require(combined[spec["path"]] == spec)
            else:
                combined[spec["path"]] = spec
        EXPECTED_FILES = [combined[path] for path in sorted(combined)]
        require(24 <= len(EXPECTED_FILES) <= 40)
        paths = set()
        for row in EXPECTED_FILES:
            require(type(row) is dict and set(row) <= {"path", "expected_installed", "prepared_candidate"})
            path = row["path"]
            require(type(path) is str and re.fullmatch(r"[A-Za-z0-9_./-]{1,160}", path) is not None
                    and not path.startswith("/") and all(part not in ("", ".", "..") for part in path.split("/"))
                    and not path.startswith(("config/", "private/", "backups/", "cache/", "uploads/"))
                    and (path == ".htaccess" or not any(part.startswith(".") for part in path.split("/")))
                    and path not in paths)
            require(valid_pin(row["expected_installed"]))
            if "prepared_candidate" in row: require(valid_pin(row["prepared_candidate"]))
            paths.add(path)
        ap009_paths = {row["path"] for row in AP009_SOURCE_FILES}
        require(type(EXPORT_NAMES) is dict and set(EXPORT_NAMES) <= paths)
        require(set(EXPORT_NAMES) == {'admin/accountant.php', 'admin2/index.php', 'admin2/_layout.php', 'admin2/assets/vs-dash.min.js'})
        require(len(set(EXPORT_NAMES.values())) == len(EXPORT_NAMES))
        for export_name in EXPORT_NAMES.values():
            require(type(export_name) is str and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,159}", export_name) is not None
                    and export_name not in (".", "..", "SOURCE_COMPARISON.json"))
        limits = {"capabilities": 3, "stat": len(paths), "hash": len(paths), "read_to_file": len(EXPORT_NAMES)}
        report["method_limits"] = limits; report["maximum_sdk_calls"] = sum(limits.values())
        report["ap008_paths"] = len(AP008_EXPECTED_FILES); report["ap009_paths"] = len(AP009_SOURCE_FILES)
        report["unique_site_paths"] = len(EXPECTED_FILES)
        report["readback_export_paths"] = sorted(EXPORT_NAMES)
        for key, expected in (("CLOUD_AGENT_JOB_ID", JOB_ID), ("CLOUD_AGENT_STREAM_ID", STREAM_ID),
                              ("CLOUD_AGENT_REPOSITORY", REPOSITORY), ("CLOUD_AGENT_BRANCH", "main")):
            require(os.environ.get(key) == expected)
        site = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
        require(site.scheme == "https" and site.netloc == SITE_HOST and site.path in ("", "/") and not site.query and not site.fragment)
        root = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
        require(root.is_absolute() and root.is_dir())
        output = root / ("source_compare_" + JOB_ID); output.mkdir(exist_ok=False)
        hostname = socket.gethostname()
        require(hostname.upper() == "GARIK")
        report["runtime"] = {"os_name": os.name, "python_version": sys.version.split()[0],
                             "machine_hostname": hostname if re.fullmatch(r"[A-Za-z0-9_.-]{1,253}", hostname) else "UNKNOWN"}
        with contextlib.redirect_stdout(DiscardText()), contextlib.redirect_stderr(DiscardText()): import sbx
        api = sbx.files_v2
        for number in range(1, 4):
            attempt = {"attempt": number, "started_at_utc": datetime.now(timezone.utc).isoformat()}
            try:
                caps = call("capabilities", lambda: api.capabilities())
                require(type(caps) is dict and type(caps.get("features")) is dict and caps["features"].get("sha256") is True)
                attempt.update({"status": "PASSED", "finished_at_utc": datetime.now(timezone.utc).isoformat()}); report["access_attempts"].append(attempt)
                break
            except BaseException as error:
                chain = safe_error(error); attempt.update({"status": "FAILED", "finished_at_utc": datetime.now(timezone.utc).isoformat(), "chain": chain}); report["access_attempts"].append(attempt)
                retryable = any(x["class"] == "gaierror" and x.get("errno") == 11002 for x in chain)
                if retryable and number < 3:
                    require(time.monotonic() - started + 10 < 250)
                    attempt["retry_pause_seconds"] = 10; time.sleep(10); continue
                raise
        for spec in EXPECTED_FILES:
            path = spec["path"]; row = {**spec, "started_at_utc": datetime.now(timezone.utc).isoformat()}
            report["files"].append(row)
            try:
                info = call("stat", lambda: api.stat(path))
                require(type(info) is dict and info.get("type") == "file")
                require(all(info[flag] is False for flag in ("is_link", "is_symlink") if flag in info))
                hashed = call("hash", lambda: api.hash(path))
                actual = {"size_bytes": info.get("size"), "sha256": hashed.get("sha256") if type(hashed) is dict else None}
                require(valid_pin(actual)); row["observed"] = actual
                row["classification"] = ("EXPECTED_INSTALLED" if actual == spec["expected_installed"] else
                    ("PREPARED_CANDIDATE_ALREADY_PRESENT" if actual == spec.get("prepared_candidate") else "DIFFERS_REVIEW_REQUIRED"))
                if path in EXPORT_NAMES:
                    require(row["classification"] in ("EXPECTED_INSTALLED", "PREPARED_CANDIDATE_ALREADY_PRESENT"))
                    destination = output / EXPORT_NAMES[path]; require(not destination.exists())
                    with tempfile.TemporaryDirectory(prefix="ap009_verified_read_") as work:
                        temporary = Path(work) / "source.bin"
                        call("read_to_file", lambda: api.read_to_file(path, str(temporary)))
                        kind = temporary.lstat(); require(stat.S_ISREG(kind.st_mode) and not stat.S_ISLNK(kind.st_mode) and 0 < kind.st_size <= MAX_FILE_BYTES)
                        require(not (getattr(kind, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)))
                        with temporary.open("rb") as handle: data = handle.read(MAX_FILE_BYTES + 1)
                        require(pin(data) == actual); data.decode("utf-8", "strict")
                        with destination.open("xb") as handle: handle.write(data)
                    row["exact_readback_pin_verified"] = True
                    report["exports"].append({"path": path, "name": EXPORT_NAMES[path], **actual})
            except BaseException as error:
                chain = safe_error(error); row["classification"] = "READ_ERROR"; row["error"] = chain
                if any(x["class"] == "gaierror" for x in chain): raise
            finally: row["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["status"] = ("ALL_ENUMERATED_FILES_MATCH_KNOWN_VERSIONS" if all(row.get("classification") in
            ("EXPECTED_INSTALLED", "PREPARED_CANDIDATE_ALREADY_PRESENT") for row in report["files"]) else "DIFFERENCES_REQUIRE_REVIEW")
    except BaseException as error:
        report["status"] = "COMPARISON_STOPPED"
        report["errors"].append({"observed_at_utc": datetime.now(timezone.utc).isoformat(), "chain": safe_error(error)})
    finally:
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat(); report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        if output is not None:
            raw = json.dumps(report, ensure_ascii=False, indent=2) + "\n"; require(len(raw.encode()) <= MAX_REPORT_BYTES)
            with (output / "SOURCE_COMPARISON.json").open("x", encoding="utf-8", newline="\n") as handle: handle.write(raw)
        print(json.dumps({"job_id": JOB_ID, "status": report["status"], "files_observed": len(report["files"]), "sdk_calls": report["sdk_calls"]["total"], "site_writes": 0}))
    return 0 if report["status"] == "ALL_ENUMERATED_FILES_MATCH_KNOWN_VERSIONS" else 2

if __name__ == "__main__":
    raise SystemExit(run())
