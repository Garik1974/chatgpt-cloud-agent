"""AP-001 fixture-only runner for the one configured Windows Chrome profile.

Derived from the accepted AP125 R5 runner. No SDK API, site or DB operation.
Import sbx provides the standard Cloud Agent job context only.
"""

import ast
import hashlib
import importlib.util
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
import sbx
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service


JOB = "11db49df11f5436b8027693b055d6e98"
STREAM = "stream_224b355297"
SITE = "https://cc131013.tw1.ru"
INPUT_PINS = {
  "vs-dash.min.js": {
    "size_bytes": 175896,
    "sha256": "5c523ab06a36c79403bc1b68568441516cbb384777042cc0d1b84119efa92b3e"
  },
  "vs-dash-kit.min.js": {
    "size_bytes": 33297,
    "sha256": "2f92bd239c939dbf845e54daf9079ce0fe6df3bb5b29ef2d23cecc22cc75ccbe"
  },
  "vs-dash-lists.min.js": {
    "size_bytes": 38588,
    "sha256": "c1350d4066076bf2fcb0f242dd35c81d0b8897f8cdeb378ba0b824aea28e7a5e"
  },
  "vs-dash-users.min.js": {
    "size_bytes": 52339,
    "sha256": "8b2c59cbabc4951b6ddd4fb361e37b773c48795d3d194bad8f2c593f34e6d03a"
  },
  "vs-dash.min.css": {
    "size_bytes": 37392,
    "sha256": "d66ed819798a872c3180820b3d52bff7f9631dc19bf572238688feeaeb409d8a"
  },
  "menu59.json": {
    "size_bytes": 78042,
    "sha256": "d79047918de3b450eb466972ed0db8caf088a535625fa5e5de66e957d2bb621d"
  },
  "acceptance_support_r5.py": {
    "size_bytes": 64835,
    "sha256": "b999ecf240260f1e77fb00e05bd6fd3b4104565ad9e0c4d538d1e371bcbb69b5"
  },
  "vs-dash-kit.min.css": {
    "size_bytes": 8052,
    "sha256": "cf62efff58e881cd2875518870832eebf3cc915ca486ce44bde371329ac20130"
  },
  "manifest.json": {
    "size_bytes": 2390,
    "sha256": "c3eac5c88be1bbb05dd0f69357c307b6bf7794d28acc75aca857ea24c3855065"
  },
  "today_browser_fixture.py": {
    "size_bytes": 39449,
    "sha256": "809a84ed76d558159d082c82845565d56726bf808e789785367acf2a0bd25093"
  }
}
IN = Path(os.environ["CLOUD_AGENT_INPUT_DIR"]).resolve()
OUT = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"]).resolve()
REPORT_NAME = "ap001_fixture_runner_report.json"
REPORT = {
    "schema": "viksale-today-fixture-runner/v1", "stage_id": "AP-001",
    "job_id": JOB, "stream_id": STREAM, "status": "started", "phase": "context",
    "scope": "loopback_browser_fixture_only", "site_mutations": False,
    "SDK_API_calls": 0, "site_API_calls": 0, "database_access": False,
    "live_acceptance": False, "candidate_installed": False,
    "cookies_read_or_exported": False, "input_pins": [],
    "browser_launch_attempted": False, "browser_session_acquired": False,
    "profile_source": "CLOUD_AGENT_BROWSER_PROFILE_DIR_exact_value",
    "download_source": "CLOUD_AGENT_BROWSER_DOWNLOAD_DIR_exact_value",
    "source_ref_runtime_basis": "03afc67175e3dffa8dba3eb582e3e24805a9c0c7",
    "started_at_utc": datetime.now(timezone.utc).isoformat(),
}
driver = None
service = None


class FixtureRunnerError(RuntimeError):
    pass


def require(condition, code):
    if not condition:
        raise FixtureRunnerError(code)


def fp(path):
    raw = Path(path).read_bytes()
    return {"size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def save(phase=None):
    if phase:
        REPORT["phase"] = phase
    (OUT / REPORT_NAME).write_text(json.dumps(REPORT, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ensure_no_driver():
    import ctypes
    from ctypes import wintypes
    if os.name != "nt":
        raise RuntimeError("windows_runtime_required")
    class _ProcessEntry(ctypes.Structure):
        _fields_ = [("dwSize",wintypes.DWORD),("cntUsage",wintypes.DWORD),("th32ProcessID",wintypes.DWORD),
                    ("th32DefaultHeapID",ctypes.c_size_t),("th32ModuleID",wintypes.DWORD),("cntThreads",wintypes.DWORD),
                    ("th32ParentProcessID",wintypes.DWORD),("pcPriClassBase",wintypes.LONG),("dwFlags",wintypes.DWORD),
                    ("szExeFile",wintypes.WCHAR*260)]
    _kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    _kernel.CreateToolhelp32Snapshot.argtypes=[wintypes.DWORD,wintypes.DWORD]
    _kernel.CreateToolhelp32Snapshot.restype=wintypes.HANDLE
    _kernel.Process32FirstW.argtypes=[wintypes.HANDLE,ctypes.POINTER(_ProcessEntry)]
    _kernel.Process32FirstW.restype=wintypes.BOOL
    _kernel.Process32NextW.argtypes=[wintypes.HANDLE,ctypes.POINTER(_ProcessEntry)]
    _kernel.Process32NextW.restype=wintypes.BOOL
    _kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    _kernel.CloseHandle.restype=wintypes.BOOL
    _snapshot=_kernel.CreateToolhelp32Snapshot(2,0)
    if _snapshot == ctypes.c_void_p(-1).value:
        raise RuntimeError("process_inventory_unavailable")
    _driver_count=0
    try:
        _entry=_ProcessEntry();_entry.dwSize=ctypes.sizeof(_entry)
        if not _kernel.Process32FirstW(_snapshot,ctypes.byref(_entry)):
            raise RuntimeError("process_inventory_unavailable")
        while True:
            if _entry.szExeFile.lower()=="chromedriver.exe":
                _driver_count+=1
            ctypes.set_last_error(0)
            if not _kernel.Process32NextW(_snapshot,ctypes.byref(_entry)):
                if ctypes.get_last_error()!=18:
                    raise RuntimeError("process_inventory_incomplete")
                break
    finally:
        _kernel.CloseHandle(_snapshot)
    if _driver_count:
        raise RuntimeError("existing_chromedriver_do_not_start_parallel")


try:
    expected = {
        "CLOUD_AGENT_JOB_ID": JOB, "CLOUD_AGENT_STREAM_ID": STREAM,
        "CLOUD_AGENT_REPOSITORY": "Garik1974/chatgpt-cloud-agent", "CLOUD_AGENT_BRANCH": "main",
        "CLOUD_AGENT_SITE_URL": SITE,
    }
    require(all(os.environ.get(key, "").rstrip("/") == value for key, value in expected.items()), "context_mismatch")
    require(os.name == "nt", "windows_required")
    require(IN.is_dir() and OUT.is_dir(), "job_directories_unavailable")
    save("input_integrity")
    for name, expected_pin in INPUT_PINS.items():
        require(Path(name).name == name, "input_basename_required")
        actual = fp(IN / name)
        require(actual == expected_pin, "input_integrity_mismatch")
        REPORT["input_pins"].append({"name": name, **actual})
        if name.endswith(".py"):
            ast.parse((IN / name).read_text(encoding="utf-8"), filename=name)
    REPORT["python_inputs_parsed"] = sum(name.endswith(".py") for name in INPUT_PINS)
    path = IN / "today_browser_fixture.py"
    spec = importlib.util.spec_from_file_location("ap001_native_fixture", path)
    acceptance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(acceptance)
    # Revalidate the module's own immutable asset pins before starting Chrome.
    acceptance._inputs(IN)

    save("browser_start")
    ensure_no_driver()
    browser_root = Path(sys.executable).resolve().parent.parent / "browser"
    chrome = browser_root / "chrome" / "chrome.exe"
    chromedriver = browser_root / "chromedriver.exe"
    profile = os.environ.get("CLOUD_AGENT_BROWSER_PROFILE_DIR", "")
    downloads = os.environ.get("CLOUD_AGENT_BROWSER_DOWNLOAD_DIR", "")
    require(chrome.is_file() and chromedriver.is_file(), "bundled_browser_unavailable")
    require(bool(profile) and Path(profile).is_absolute() and Path(profile).is_dir(), "configured_profile_unavailable")
    require(bool(downloads) and Path(downloads).is_absolute() and Path(downloads).is_dir(), "configured_download_directory_unavailable")
    options = Options()
    options.binary_location = str(chrome)
    options.add_argument("--user-data-dir=" + profile)
    options.add_argument("--restore-last-session")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--window-size=1440,1100")
    options.add_experimental_option("prefs", {"download.default_directory": downloads, "download.prompt_for_download": True})
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    service = Service(str(chromedriver), log_output=os.devnull)
    REPORT["browser_launch_attempted"] = True
    save()
    driver = webdriver.Chrome(service=service, options=options)
    REPORT["browser_session_acquired"] = True
    driver.set_page_load_timeout(60)
    driver.set_script_timeout(30)
    # Same accepted R5 handling of --restore-last-session: blank existing tabs
    # before opening the owned fixture tab. Do not inspect their URL or content.
    existing = list(driver.window_handles)
    require(bool(existing), "browser_window_unavailable")
    for handle in existing:
        driver.switch_to.window(handle)
        driver.get("about:blank")
    REPORT["restored_tabs_blanked_count"] = len(existing)
    REPORT["browser_scope"] = "Configured visible profile; existing tabs blanked before loopback fixture. Restored-tab background traffic before blanking is not measured."

    save("loopback_native_fixture")
    checks = acceptance.run_today_fixture(driver, OUT, IN)
    require(checks.get("schema") == "viksale-today-browser-fixture/v1" and
            checks.get("stage_id") == "AP-001" and checks.get("scope") == "synthetic_loopback_not_live" and
            checks.get("ok") is True and checks.get("business_writes") is False and
            checks.get("installed") is False and checks.get("startup_single_today_interval") is True,
            "native_fixture_not_passed")
    REPORT["status"] = "passed"
except Exception as exc:
    REPORT.update(status="failed", failure_phase=REPORT["phase"], error_type=type(exc).__name__)
    if isinstance(exc, FixtureRunnerError):
        REPORT["error_code"] = str(exc)
    elif str(exc) in {"windows_runtime_required", "process_inventory_unavailable", "process_inventory_incomplete",
                      "existing_chromedriver_do_not_start_parallel"}:
        REPORT["error_code"] = str(exc)
    elif isinstance(exc, AssertionError) and re.fullmatch(r"ap001_fixture_failed_at_[a-zA-Z0-9_]{1,80}", str(exc)):
        REPORT["error_code"] = str(exc)
finally:
    cleanup = {
        "driver_created": driver is not None, "quit_attempted": False, "quit_succeeded": False,
        "browser_closed_confirmed": not REPORT["browser_launch_attempted"],
        "partial_launch_service_stop_attempted": False,
    }
    if driver is not None:
        try:
            for handle in list(driver.window_handles):
                driver.switch_to.window(handle)
                driver.get("about:blank")
            cleanup["remaining_tabs_blanked"] = True
        except Exception as exc:
            cleanup["tabs_error_type"] = type(exc).__name__
        try:
            cleanup["quit_attempted"] = True
            driver.quit()
            cleanup["quit_succeeded"] = True
            cleanup["browser_closed_confirmed"] = True
        except Exception as exc:
            cleanup["quit_error_type"] = type(exc).__name__
    elif service is not None and REPORT["browser_launch_attempted"]:
        # Stop only the Service instance we created, never an arbitrary process.
        # A constructor failure cannot prove that Chrome itself closed.
        try:
            cleanup["partial_launch_service_stop_attempted"] = True
            service.stop()
            cleanup["partial_launch_service_stopped"] = True
        except Exception as exc:
            cleanup["service_error_type"] = type(exc).__name__
    REPORT["cleanup"] = cleanup
    if not cleanup["browser_closed_confirmed"] or "tabs_error_type" in cleanup:
        REPORT["status"] = "failed"
    artifacts = []
    for name in ("ap001_browser_fixture_report.json", "ap001_today_1280_light.png", "ap001_today_375_dark.png"):
        if (OUT / name).is_file():
            artifacts.append({"path": name, **fp(OUT / name)})
    REPORT["fixture_artifacts"] = artifacts
    REPORT["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    save("finished")
    print(json.dumps({"status": REPORT["status"], "stage_id": "AP-001", "report": REPORT_NAME}))
if REPORT["status"] != "passed":
    raise SystemExit(1)
