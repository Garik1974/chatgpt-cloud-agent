"""AP-125 read-only recovery build, PHP lint and loopback browser preflight."""
import ast
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
import sbx
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

SITE="https://cc131013.tw1.ru"
JOB="469553108f28731f7cfe0fdc89fd951e"
INPUT_PINS={"index.php":{"size_bytes":9424,"sha256":"c185edf94accd5a1de22c4ecc14f06cf87568062d1eb7d30679b44b9ec1e8670"},"menu59.json":{"size_bytes":78007,"sha256":"7cb3462134281a9d4964c986c9cce243ef267427f0eab67c347e99c9534ff5d0"},"admin-checklist.html":{"size_bytes":374782,"sha256":"3fe4c0733b90f6f74c5034a1f627bc80f1a632b7b3d4298476823923c7e18430"},"package30-demo.html":{"size_bytes":173045,"sha256":"d107d5a1aa3c444fa5a6398dc81944e8f923fc30c6dcc907b86427a1c21f1bce"},"vs-bg-pattern.svg":{"size_bytes":7682,"sha256":"e6f52375c066e933f357847b3abf37cb2bde18d88c20fb78bf2fb8456f60415a"},"php_runtime_helpers.py":{"size_bytes":42530,"sha256":"326920c6966df8b6379fe8391fc09ad7e871387224fbe5dd866f7b477ef04299"},"build_proposal_r2.py":{"size_bytes":22709,"sha256":"114cbd11d7c262de6477c0fd72135bb98f0a389b111593340288f8905621a19e"},"proposal_acceptance.py":{"size_bytes":49649,"sha256":"2e7e4b7d5a21722c12c4407b8b25d031f654693ca16341c47c3be80501071bbc"},"proposal_php_preflight.py":{"size_bytes":12567,"sha256":"99430bc93c232dff2ae314373e4328b0dbccb20f9f1ea267c2fbfa7145b65e57"}}
SOURCE_PINS=[["admin2/index.php",9424,"c185edf94accd5a1de22c4ecc14f06cf87568062d1eb7d30679b44b9ec1e8670"],["lib/dash/menu59.json",78007,"7cb3462134281a9d4964c986c9cce243ef267427f0eab67c347e99c9534ff5d0"],["admin-checklist.html",374782,"3fe4c0733b90f6f74c5034a1f627bc80f1a632b7b3d4298476823923c7e18430"],["admin2/_layout.php",15859,"9599a94ed7bfcebc83b6ada84a5e3c72281608ba73dbacc78a37de3dcba3e675"],["admin2/assets/vs-dash.min.js",175310,"a4c867f54ee3a8468c126742421cf9db9c443430fcf987af112a6c65d6ad4f2c"],["lib/dash/VsDash.php",57911,"acae05fb1c05a86ad0ec045a2282638a3fbdbf91873a3be147de9b2406046ae7"],["lib/dash/VsDashAccess.php",42848,"3fbd199c209d958091fc0bbab369791672210e688fdf5d6d063849b4105e34bc"]]
IN=Path(os.environ["CLOUD_AGENT_INPUT_DIR"]).resolve()
OUT=Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"]).resolve()
REPORT={"schema":"viksale-proposal-recovery-preflight/v2","stage_id":"AP-125",
"job_id":JOB,"stream_id":"stream_224b355297","status":"started","phase":"context",
"site_writes":False,"database_access":False,"live_acceptance":False,
"started_at":datetime.now(timezone.utc).isoformat(),"input_pins":[],"server_sources":[]}
driver=None
temporary=None

class PreflightError(RuntimeError):pass
def require(value,code):
    if not value:raise PreflightError(code)
def fp(path):
    raw=Path(path).read_bytes()
    return {"size_bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
def save(phase=None):
    if phase:REPORT["phase"]=phase
    (OUT/"proposal_recovery_preflight.json").write_text(json.dumps(REPORT,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def module(name):
    path=IN/name
    spec=importlib.util.spec_from_file_location("ap125_"+path.stem,path)
    result=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result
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
    expected={"CLOUD_AGENT_JOB_ID":JOB,"CLOUD_AGENT_STREAM_ID":"stream_224b355297",
    "CLOUD_AGENT_REPOSITORY":"Garik1974/chatgpt-cloud-agent","CLOUD_AGENT_BRANCH":"main","CLOUD_AGENT_SITE_URL":SITE}
    require(all(os.environ.get(k,"").rstrip("/")==v for k,v in expected.items()),"context_mismatch")
    require(os.name=="nt","windows_required")
    for name,pin in INPUT_PINS.items():
        actual=fp(IN/name);require(actual==pin,"input_integrity_mismatch")
        REPORT["input_pins"].append({"name":name,**actual})
        if name.endswith(".py"):ast.parse((IN/name).read_text(encoding="utf-8"),filename=name)
    REPORT["python_modules_parsed"]=4
    temporary=tempfile.TemporaryDirectory(prefix="ap125-preflight-",dir=str(IN))
    work=Path(temporary.name);private=work/"private";private.mkdir()
    api=sbx.files_v2;caps=api.capabilities()
    require(isinstance(caps,dict) and caps.get("features",{}).get("sha256") is True,"sdk_hash_required")
    save("server_source_preflight")
    for path,size,sha in SOURCE_PINS:
        local=private/path.replace("/","__")
        api.read_to_file(path,str(local));actual=fp(local)
        require(actual=={"size_bytes":size,"sha256":sha},"server_baseline_changed")
        REPORT["server_sources"].append({"path":path,**actual,"matches":True})
    REPORT["new_paths"]=[]
    for path in ["admin2/proposal-frame.php","admin2/assets/vs-dash-proposal.js"]:
        value=api.exists(path)
        require(type(value) is bool,"exists_contract_unexpected")
        REPORT["new_paths"].append({"path":path,"exists":value})
        require(value is False,"proposal_target_already_exists")
    save("recovery_build")
    builder=module("build_proposal_r2.py")
    prepared=work/"prepared"
    built=builder.run_ap125_build(IN,prepared)
    require(built["outputs"]["admin2/proposal-frame.php"]=={"size_bytes":248064,"sha256":"a17505d0ab8fa01547229738669fc3b12e7fc0ed37f1ab982126efeae56978ff"},"endpoint_recovery_pin_mismatch")
    (OUT/"proposal_build_report.json").write_bytes((prepared/"build_report.json").read_bytes())
    REPORT["build"]={"status":built["status"],"outputs":built["outputs"],"exact_original_outputs":built["exact_original_outputs"]}
    save("php_only_preflight")
    php_module=module("proposal_php_preflight.py")
    php_report=php_module.run_proposal_php_preflight(prepared,OUT,IN/"php_runtime_helpers.py")
    require(php_report.get("status")=="passed","proposal_php_not_passed")
    REPORT["php_report"]={"path":"proposal_php_preflight_report.json",**fp(OUT/"proposal_php_preflight_report.json")}
    save("browser_start")
    ensure_no_driver()
    browser_root=Path(sys.executable).resolve().parent.parent/"browser"
    chrome=browser_root/"chrome"/"chrome.exe";chromedriver=browser_root/"chromedriver.exe"
    profile=os.environ.get("CLOUD_AGENT_BROWSER_PROFILE_DIR")
    require(chrome.is_file() and chromedriver.is_file() and bool(profile),"bundled_browser_unavailable")
    options=Options();options.binary_location=str(chrome)
    options.add_argument("--user-data-dir="+profile);options.add_argument("--restore-last-session")
    options.add_argument("--no-first-run");options.add_argument("--no-default-browser-check")
    options.add_argument("--window-size=1440,1100")
    options.set_capability("goog:loggingPrefs",{"browser":"ALL"})
    driver=webdriver.Chrome(service=Service(str(chromedriver),log_output=os.devnull),options=options)
    driver.set_page_load_timeout(60);driver.set_script_timeout(30)
    for handle in driver.window_handles:
        driver.switch_to.window(handle);driver.get("about:blank")
    REPORT["browser_scope"]="Visible configured profile; existing tabs blanked before loopback test. Restored-tab background traffic before blanking not measured."
    save("loopback_mock_preflight")
    acceptance=module("proposal_acceptance.py")
    checks=acceptance.run_proposal_mock_preflight(driver,OUT,prepared/"acceptance_inputs")
    require(checks.get("ok") is True and checks.get("business_writes") is False,"proposal_mock_not_passed")
    REPORT["mock_report"]={"path":"proposal_mock_preflight.json",**fp(OUT/"proposal_mock_preflight.json")}
    REPORT["status"]="passed"
except Exception as exc:
    REPORT.update(status="failed",failure_phase=REPORT["phase"],error_type=type(exc).__name__)
    if isinstance(exc,PreflightError):REPORT["error_code"]=str(exc)
finally:
    cleanup={"browser_closed":driver is None,"temporary_removed":temporary is None}
    if driver is not None:
        try:
            for handle in driver.window_handles:
                driver.switch_to.window(handle);driver.get("about:blank")
        except Exception as exc:cleanup["tabs_error_type"]=type(exc).__name__
        try:driver.quit();cleanup["browser_closed"]=True
        except Exception as exc:cleanup["browser_error_type"]=type(exc).__name__
    if temporary is not None:
        try:
            location=Path(temporary.name);temporary.cleanup();cleanup["temporary_removed"]=not location.exists()
        except Exception as exc:cleanup["temporary_error_type"]=type(exc).__name__
    REPORT["cleanup"]=cleanup
    if not cleanup["browser_closed"] or not cleanup["temporary_removed"] or "tabs_error_type" in cleanup:REPORT["status"]="failed"
    REPORT["finished_at"]=datetime.now(timezone.utc).isoformat()
    save("finished")
    print(json.dumps({"status":REPORT["status"],"stage_id":"AP-125","report":"proposal_recovery_preflight.json"}))
if REPORT["status"]!="passed":raise SystemExit(1)
