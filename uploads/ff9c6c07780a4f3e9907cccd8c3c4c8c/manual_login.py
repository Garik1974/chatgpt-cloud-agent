"""Open the selected Cloud Agent Chrome profile for owner-operated login.

No Selenium, debugging port, DOM access, credentials, cookie/profile-file reads,
form automation, Git writes, or process-lifetime escape. The worker observes only
its own Chrome process after a metadata-only concurrency check. Output receipts
are ordinary job artifacts; the protocol does not provide live publication.
"""
import ctypes
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

STREAM = "stream_224b355297"
QUEUE = "Garik1974/chatgpt-cloud-agent"
SITE = "https://cc131013.tw1.ru"
LOGIN_URL = SITE + "/admin2/login.php"
WAIT_SECONDS = 1800
LAUNCH_OBSERVE_SECONDS = 3
RECEIPT_NAME = "ap107_manual_login_launch_receipt.json"
REPORT_NAME = "ap107_manual_login_report.json"


class CheckError(RuntimeError):
    pass


def need(condition, code):
    if not condition:
        raise CheckError(code)


def now():
    return datetime.now(timezone.utc).isoformat()


def safe_error(exc):
    if isinstance(exc, CheckError):
        return {"code": str(exc)}
    return {"code": "external_error", "exception_type": type(exc).__name__}


def write_once(path, value):
    # Only the job's output artifacts are opened by the worker.
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def concurrency_metadata(chrome):
    """Inspect executable names/paths only; never command lines or profiles.

    Any bundled Chrome or ChromeDriver blocks this launch. This intentionally
    also blocks another stream using the bundled binary. Unresolvable Chrome
    identities fail closed. Other installed Chrome binaries are not conflicts.
    No process is terminated or otherwise controlled by this check.
    """
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    for name in ("Process32FirstW", "Process32NextW"):
        method = getattr(kernel, name)
        method.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
        method.restype = wintypes.BOOL
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL

    metadata = {"bundled_chrome": 0, "chromedriver": 0,
                "unresolved_chrome_identity": 0}
    target = os.path.normcase(os.path.abspath(str(chrome)))
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    need(snapshot != ctypes.c_void_p(-1).value,
         "process_inventory_unavailable")
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(entry)
        need(kernel.Process32FirstW(snapshot, ctypes.byref(entry)),
             "process_inventory_unavailable")
        while True:
            name = entry.szExeFile.casefold()
            if name == "chromedriver.exe":
                metadata["chromedriver"] += 1
            elif name == "chrome.exe":
                process = kernel.OpenProcess(0x1000, False, entry.th32ProcessID)
                if not process:
                    # ERROR_INVALID_PARAMETER means the process has vanished.
                    if ctypes.get_last_error() != 87:
                        metadata["unresolved_chrome_identity"] += 1
                else:
                    try:
                        size = wintypes.DWORD(32768)
                        buffer = ctypes.create_unicode_buffer(size.value)
                        if kernel.QueryFullProcessImageNameW(
                                process, 0, buffer, ctypes.byref(size)):
                            actual = os.path.normcase(os.path.abspath(buffer.value))
                            metadata["bundled_chrome"] += actual == target
                        else:
                            metadata["unresolved_chrome_identity"] += 1
                    finally:
                        kernel.CloseHandle(process)
            ctypes.set_last_error(0)
            if not kernel.Process32NextW(snapshot, ctypes.byref(entry)):
                need(ctypes.get_last_error() == 18,
                     "process_inventory_incomplete")
                break
    finally:
        kernel.CloseHandle(snapshot)
    return metadata


def main():
    job = os.environ.get("CLOUD_AGENT_JOB_ID", "")
    need(re.fullmatch(r"[0-9a-f]{32}", job) is not None, "invalid_job_context")
    raw_output = os.environ.get("CLOUD_AGENT_OUTPUT_DIR", "")
    output = Path(raw_output)
    need(bool(raw_output) and output.is_absolute() and output.is_dir(),
         "output_directory_unavailable")
    need(not (output / REPORT_NAME).exists()
         and not (output / RECEIPT_NAME).exists(), "output_already_exists")
    report = {
        "schema": "viksale-ap107-manual-login/v1", "job_id": job,
        "stream_id": STREAM, "started_at": now(), "status": "preflight",
        "own_process_started": False, "own_process_exit_observed": False,
        "window_visibility_verified": False, "page_load_verified": False,
        "manual_login_result": "not_observed",
        "worker_credentials_or_cookies_read": False,
        "worker_profile_file_contents_read": False,
        "process_command_lines_read": False,
        "automated_form_submissions": False,
        "selenium_or_remote_debugging_used": False,
        "worker_site_requests": 0, "worker_site_or_database_writes": 0,
        "process_termination_requested": False,
        "process_lifetime_escape_requested": False,
        "wait_limit_seconds": WAIT_SECONDS,
        "progress_transport": "ordinary_output_artifacts_and_captured_stdout_only",
        "live_progress_publication_documented": False,
    }
    process = None
    start = None
    result = 1
    try:
        need(os.name == "nt", "windows_runtime_required")
        need(os.environ.get("CLOUD_AGENT_STREAM_ID") == STREAM, "stream_mismatch")
        need(os.environ.get("CLOUD_AGENT_REPOSITORY") == QUEUE, "queue_mismatch")
        need(os.environ.get("CLOUD_AGENT_BRANCH") == "main", "branch_mismatch")
        site = urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", ""))
        need(site.scheme == "https" and site.netloc == "cc131013.tw1.ru"
             and site.path in ("", "/") and not site.query and not site.fragment,
             "site_mismatch")
        raw_profile = os.environ.get("CLOUD_AGENT_BROWSER_PROFILE_DIR", "")
        profile = Path(raw_profile)
        need(bool(raw_profile) and profile.is_absolute() and profile.is_dir(),
             "selected_profile_directory_unavailable")
        chrome = (Path(sys.executable).resolve().parent.parent
                  / "browser" / "chrome" / "chrome.exe")
        need(chrome.is_file(), "bundled_chrome_missing")
        report["preflight_process_counts"] = concurrency_metadata(chrome)
        need(not any(report["preflight_process_counts"].values()),
             "potential_competing_browser_or_driver_do_not_launch")
        report["selected_profile_source"] = "CLOUD_AGENT_BROWSER_PROFILE_DIR"
        start = time.monotonic()
        process = subprocess.Popen(
            [str(chrome), "--user-data-dir=" + str(profile),
             "--restore-last-session", "--no-first-run",
             "--no-default-browser-check", LOGIN_URL],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, shell=False,
        )
        report["own_process_started"] = True
        report["own_process_id"] = process.pid
        while (time.monotonic() - start < LAUNCH_OBSERVE_SECONDS
               and process.poll() is None):
            time.sleep(0.25)
        alive = process.poll() is None
        receipt = {
            "schema": "viksale-ap107-manual-login-launch/v1", "job_id": job,
            "stream_id": STREAM, "recorded_at": now(),
            "popen_returned": True, "own_process_id": process.pid,
            "own_process_alive_after_observation": alive,
            "observation_seconds": round(time.monotonic() - start, 3),
            "own_process_exit_code": process.returncode,
            "requested_path": "/admin2/login.php",
            "selected_profile_source": "CLOUD_AGENT_BROWSER_PROFILE_DIR",
            "window_visibility_verified": False, "page_load_verified": False,
            "manual_login_result": "not_observed",
            "live_publication_documented": False,
        }
        write_once(output / RECEIPT_NAME, receipt)
        report["launch_receipt_name"] = RECEIPT_NAME
        print(json.dumps({"event": "manual_login_launch_observed",
                          "job_id": job, "own_process_alive": alive,
                          "window_visibility_verified": False}), flush=True)
        if not alive:
            report["status"] = "browser_process_exited_during_launch_observation"
        else:
            while process.poll() is None and time.monotonic() - start < WAIT_SECONDS:
                time.sleep(1)
            if process.poll() is None:
                report["status"] = "wait_limit_reached_browser_process_still_running"
            else:
                report["status"] = "browser_process_exited_login_unverified"
                result = 0 if process.returncode == 0 else 1
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = safe_error(exc)
    finally:
        if process is not None:
            report["own_process_exit_code"] = process.poll()
            report["own_process_exit_observed"] = process.returncode is not None
            report["own_process_alive_at_report"] = process.returncode is None
        if start is not None:
            report["elapsed_since_launch_seconds"] = round(time.monotonic() - start, 3)
        report["finished_at"] = now()
        report["limitations"] = [
            "Process liveness does not prove a visible window or successful page load.",
            "Process exit does not prove user closure or successful authentication.",
            "Chrome may keep a process alive after windows close; wait is bounded.",
            "Normal Chrome can restore existing tabs and perform normal page activity.",
            "The protocol documents artifact publication after worker execution, not live progress.",
            "At timeout no process is force-terminated by this worker; Cloud Agent owns lifecycle cleanup.",
            "Before Selenium resumes, manual Chrome must be closed and concurrency checked again.",
        ]
        write_once(output / REPORT_NAME, report)
    return result


if __name__ == "__main__":
    try:
        code = main()
    except Exception as exc:
        print(json.dumps({"status": "failed_before_report", "error": safe_error(exc)}),
              flush=True)
        code = 1
    sys.exit(code)
