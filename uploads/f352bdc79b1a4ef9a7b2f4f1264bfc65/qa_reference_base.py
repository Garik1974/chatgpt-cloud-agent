"""Bounded independent browser QA of the owner's exact Desktop reference.

No database APIs, server/launcher actions, login, forms, source edits, downloads,
or profile takeover. The ordinary links in the two reference strips are clicked.
Only fresh incognito demo/browser state and one new QA-owned storage key may change. Site GET side effects are
not asserted zero. The same browser/viewport observes the two guest previews.
"""
from datetime import datetime, timezone
from pathlib import Path
import base64
import hashlib
import importlib.util
import json
import logging
import os
import socket
import stat
import subprocess
import sys
import time
from urllib.parse import unquote, urlsplit

JOB_ID = "f832361d59f04e868c2ea94839b9f032"
STREAM = "stream_224b355297"
SOURCE_ROOT = Path(r"C:\Users\igor_\Desktop\ЛК ВикСейл — для Виктора (GPT)")
BOARD_REL = "44_Главная — варианты дизайна/Вариант_1_Витрина/index.html"
SHOP_REL = "55_Интернет-магазин ВикСейл/2_Демо/Демо_Магазин.html"
TRAVEL_REL = "72_Путешествия/2_Демо/Демо_Путешествия.html"
SOURCE_PINS = [['00_Демо-маршрутизатор (НЕ ставить на сайт)/demo-router.js', 67854, '292aa75d228518f6bf9f27cfd9ef38dbed31ab7f47f22fea2cd6a73b23703995'], ['00_Ядро_ЛК (ставить первым)/1_Файлы_для_сайта/css/vs-pick.min.css', 2647, '93714114b81300c05aeb086c86eb243f468753a12a3cb371cefcfc534fe07cae'], ['00_Ядро_ЛК (ставить первым)/1_Файлы_для_сайта/css/vs-suggest.min.css', 11188, '64531a13763ce22ec0aae320c1bb1f6e5927b497c99ccdb00652fce8b94da2df'], ['00_Ядро_ЛК (ставить первым)/1_Файлы_для_сайта/js/vs-city-boot.min.js', 2440, 'b57e641ea4ed4ba08409f568ef51af348ab7a62a79434d68da65bd5513b69ee0'], ['00_Ядро_ЛК (ставить первым)/1_Файлы_для_сайта/js/vs-pick.min.js', 17316, '23535784bdc978be7b1a791c49df12e18b4445ba60f79ef9a8db5f5ca09352eb'], ['00_Ядро_ЛК (ставить первым)/1_Файлы_для_сайта/js/vs-suggest.min.js', 63798, '3915bfc555558b530cdc4e1f63fcc82642e809a9a62393cc9a36d3626db7bac4'], ['00_Ядро_ЛК (ставить первым)/2_Демо/vs-suggest-demo-site.js', 24939, '102818d31a0d7978971c0b24b2a0e4517b3b4037257be16ca3977b5debbff81e'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/cat-nav.min.js', 1157, '263eff7e3b7d059a7f52ec0e24f1a010a9dee7f6e82bb6814ce41e20940fdfbe'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/demo-data.min.js', 10858, '2c5aedbe31a68506d67c33b9fd9428e4f6addb16196d43643814f1c18e4c1569'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/home-a.min.css', 42425, '417bba926aee24932e3c408e661240fde90674f1e1bf24b623092684c19eef2e'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/home-a.min.js', 44083, '1a48491652dafec87f488e62176516cf6522fa62bc9ea4525f9f36e99f27d3c3'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/infeed-demo.js', 5894, '4dec397ad6a51813591bc1a55f563fe4b1c6636e76127ec7e8e6b8d39aa652a4'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/sl-base.min.css', 3313, 'c271a40d9203336615a6d0e715154398aa9f3cf9dc56d1408868de777c2bad46'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/sl-v1.min.css', 1594, '620f763cf6144d68f3405817c9685e55c408b804e4f7459490bad705e1c2d48d'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/sl.min.js', 1060, '79fe07ebc06b2c907e2c4b83e1eddb776e8d488743802dba5f6ece90ced20a8a'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/theme-boot.min.js', 528, '0d6e775af010b7cd61075e24010b14cd7daed71bb3e6b2bce15f655470941452'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/tvba.min.css', 6513, '047a51d4323161cba4826acbafb5b56ff0407b300e32e4c5d70a4c1924ced7d9'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-acct.min.css', 2315, '2b0df55c0bf4a2251c6dae74ae99074c09f7037c4f587200c1a15f48691ba56e'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-acct.min.js', 2780, 'f164845ced96dcec3fa78db6acf28e522640fca9a2920078b81e922353176248'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-askhelp.min.js', 953, '287503ef5f7d7fcc88a3798740726131001c1282e91572e19c6374515cd0c6df'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-fav.min.css', 4338, 'ef0d0f79629c1f451ee8430be95d0ca868b190a318820d136771fc41bfa43d16'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-fav.min.js', 10598, 'bdf4d390f039264fee0b4d83db51c513bd08e267f099c4aa2afec3a6415575e8'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-infeed.min.css', 1237, 'e6ffce6a6f36901e9f21f14e6a70207392ce2b32000bc23a41bc5679b75897fd'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-infeed.min.js', 2718, '6117006be861ee017a2e0f77bc767d23da7d1ff31453a0d5559e8b80e297aaee'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-promo.min.css', 2368, '179c7e6f67ba8ae591562418620e2d4d73b5b222d8af72505d1c3eb2f1c30a8b'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-promo.min.js', 8541, '0ca04a42cf03325ef79df1b46963739bd501157b32d1e67416572c90df7b438e'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-ui.min.css', 16157, '54ce13d394f2f0fe616b83c6437a6d5e2ca8f84114dafbd1f2896616f39ecc8a'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/assets/vs-ui.min.js', 28174, 'ccba333234542ae3f46b674a817488724e29b0ad3cc4abece796018824e05864'], ['44_Главная — варианты дизайна/Вариант_1_Витрина/index.html', 83241, 'b11b135e1fe3198511d2b690c8fea9d2650c1e2a339a3af63cf8280934affbd2'], ['55_Интернет-магазин ВикСейл/2_Демо/Демо_Магазин.html', 956722, '3ab4962967b373e06e88238f2a3b6483b1fe6508e2769b0a83392cb1fa438e8b'], ['72_Путешествия/1_Файлы_для_сайта/css/vs-travel.min.css', 28787, '266ba802c437dedb6cac0c202833bd10fb68756fb28240e4da6fd136ba79a5f4'], ['72_Путешествия/1_Файлы_для_сайта/js/vs-travel.min.js', 44207, '44b69ed518806579ce867940d5c4a02d6f867c0ff675d64cd27841082c16966b'], ['72_Путешествия/2_Демо/demo-mock-travel.js', 21673, '80eafc108d85563ac559f141e6fbc16c3583db7b2e999fbb0841556a6f7d3c67'], ['72_Путешествия/2_Демо/demo-places.js', 69963, 'db06a5920f456473224d0ca0614bce717c1dc21f41aa409252e55a7cede9c7d2'], ['72_Путешествия/2_Демо/Демо_Путешествия.html', 3809, 'ac59c48b47e6eaec44de3fcf26ee05adaca97234df94f9017a8931f62e19194a']]
INPUT_PINS = {
    "profile_diagnostic.py": (17254, "5157b20169a74fc7d6a93b86fd01784d520e20b666bb5250fcf7d5c85d82b501"),
    "singleton_preflight.py": (13961, "6dedf68d992db856682363563133b9744da2a4b2d81e7b6f9479239e1d094905"),
}
PREVIEWS = {
    "BOARD": "https://viksale-review-cc131013.tw1.ru/",
    "SHOP": "https://viksale-shop-review-cc131013.tw1.ru/shop/",
}
SELECTORS = (".sl.sl1", ".sl1__run", ".sl1__c", ".tvba", ".tvba__st", ".tvba__sw",
             "#board", "#cats", "#shelf", "#shelf > .cat", "#vipRail", "#feed", "#grid",
             "#grid > .card", "#vsPromo", "body > .demo-bar", ".vsdr", ".vsdr-hdr",
             "#vss", "#vssMain", "#vssHelloH", "#vssPicksH", "#main", "#hdr", "#ftr")


class Stop(Exception):
    pass


def need(condition, code):
    if not condition:
        raise Stop(code)


def utc():
    return datetime.now(timezone.utc).isoformat()


def plain_file(path):
    for candidate in (path, *path.parents):
        info = candidate.lstat()
        need(not stat.S_ISLNK(info.st_mode)
             and not (getattr(info, "st_file_attributes", 0) & 0x400), "SOURCE_LINK_OR_REPARSE")
    info = path.stat()
    need(stat.S_ISREG(info.st_mode), "SOURCE_NOT_REGULAR")
    return info


def source_pins():
    records = []
    for rel, expected_size, expected_sha in SOURCE_PINS:
        path = SOURCE_ROOT / rel
        before = plain_file(path)
        need(before.st_size == expected_size, "SOURCE_SIZE_CHANGED")
        data = path.read_bytes()
        after = plain_file(path)
        need((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
             == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), "SOURCE_CHANGED_DURING_READ")
        digest = hashlib.sha256(data).hexdigest()
        need(digest == expected_sha, "SOURCE_SHA_CHANGED")
        records.append({"path": rel, "bytes": len(data), "sha256": digest})
    return records


METRICS_JS = """
return (()=>{
 const selectors=arguments[0],local=arguments[1],visible=e=>!!(e&&e.getClientRects().length&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden');
 const parts={};
 for(const s of selectors){const es=Array.from(document.querySelectorAll(s));const e=es[0],r=e?.getBoundingClientRect();parts[s]={count:es.length,visible_count:es.filter(visible).length,computed_display:e?getComputedStyle(e).display:null,first_rect:r?{x:Math.round(r.x),y:Math.round(r.y+scrollY),width:Math.round(r.width),height:Math.round(r.height)}:null};}
 const strips=Array.from(document.querySelectorAll('a.sl.sl1,a.tvba')).map(e=>({class:e.className,text:e.innerText,href:e.getAttribute('href'),resolved_href:e.href,images:Array.from(e.querySelectorAll('img')).map(i=>({src:i.getAttribute('src'),complete:i.complete,natural_width:i.naturalWidth,natural_height:i.naturalHeight}))}));
 const routeheaders=Array.from(document.querySelectorAll('[class]')).filter(e=>Array.from(e.classList).some(c=>c.startsWith('vsdr'))).slice(0,40).map(e=>({tag:e.tagName,classes:e.className,visible:visible(e)}));
 return {ready:document.readyState,url:location.href,title:document.title,viewport_width:innerWidth,viewport_height:innerHeight,document_width:document.documentElement.scrollWidth,document_height:document.documentElement.scrollHeight,horizontal_overflow:document.documentElement.scrollWidth>innerWidth+1,theme_is_dark:document.documentElement.getAttribute('data-theme')==='dark',images:Array.from(document.images).length,broken_images:Array.from(document.images).filter(i=>i.complete&&i.naturalWidth===0).length,headings:Array.from(document.querySelectorAll('h1,h2')).filter(visible).map(e=>e.innerText).slice(0,32),selectors:parts,strips: strips,router_nodes:routeheaders,visible_demo_bars:Array.from(document.querySelectorAll('body>.demo-bar')).filter(visible).length,local_static_source:local};
})();
"""


def capture(driver, output, label, width, height, local):
    metrics = driver.execute_script(METRICS_JS, list(SELECTORS), local)
    need(isinstance(metrics, dict) and metrics.get("ready") == "complete", "PAGE_NOT_READY")
    capture_height = min(2200 if width < 500 else 1800, max(height, metrics["document_height"]))
    encoded = driver.execute_cdp_cmd("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True,
               "clip": {"x": 0, "y": 0, "width": width, "height": capture_height, "scale": 1}})["data"]
    png = base64.b64decode(encoded, validate=True)
    need(png.startswith(b"\x89PNG\r\n\x1a\n") and 0 < len(png) <= 8388608, "SCREENSHOT_LIMIT")
    filename = label + ".png"
    with (output / filename).open("xb") as handle:
        handle.write(png)
    return {"file": filename, "bytes": len(png), "sha256": hashlib.sha256(png).hexdigest(),
            "viewport_requested": [width, height], "captured_height": capture_height,
            "full_document_captured": metrics["document_height"] <= capture_height, "metrics": metrics}


def exact_local_url(url, rel):
    parsed = urlsplit(url)
    wanted = urlsplit((SOURCE_ROOT / rel).as_uri())
    return parsed.scheme == "file" and not parsed.netloc and unquote(parsed.path) == unquote(wanted.path)


def ordinary_link(driver, selector, expected_rel):
    from selenium.webdriver.common.by import By
    links = driver.find_elements(By.CSS_SELECTOR, selector)
    need(len(links) == 1, "REFERENCE_LINK_NOT_UNIQUE")
    link = links[0]
    need(link.is_displayed() and link.is_enabled(), "REFERENCE_LINK_NOT_INTERACTIVE")
    before_url = driver.current_url
    # Native WebDriver click: no JS click, event injection, login or form action.
    link.click()
    deadline = time.monotonic() + 8
    while driver.current_url == before_url and time.monotonic() < deadline:
        time.sleep(0.1)
    need(len(driver.window_handles) == 1, "LINK_OPENED_UNEXPECTED_WINDOW")
    need(exact_local_url(driver.current_url, expected_rel), "LINK_DESTINATION_DIFFERS_FROM_PINNED_ROUTER")
    time.sleep(0.6)
    return {"selector": selector, "method": "native_WebDriver_click", "destination": driver.current_url,
            "expected_file_verified": True}


def own_storage_probe(driver, key, nonce, mode):
    # Only this newly created QA key is addressed. No enumeration or unrelated
    # owner/app storage value is read. An unexpected collision is never changed.
    return driver.execute_script("""
      const key=arguments[0],value=arguments[1],mode=arguments[2],result={};
      for(const name of ['localStorage','sessionStorage']){
        try{
          const store=window[name],current=store.getItem(key);
          if(mode==='create'){
            if(current!==null){result[name]={status:'COLLISION_UNCHANGED'};continue;}
            store.setItem(key,value);
          } else if(mode==='cleanup'&&current===value){store.removeItem(key);}
          const own=store.getItem(key)===value;
          result[name]={status:'OBSERVED',own_nonce_present:own};
        }catch(e){result[name]={status:'STORAGE_UNAVAILABLE',error_class:e.name};}
      }
      return result;
    """, key, nonce, mode)


def observe(output, input_dir):
    report = {"status": "STARTED", "screenshots": [], "link_actions": [], "driver_quit_requested": False,
              "profile_mode": "existing stream user-data-dir, one new incognito session",
              "existing_browser_attach_attempted": False, "profile_lock_files_touched": False}
    driver = None
    nonce = os.urandom(16).hex()
    probe_key = "__viksale_qa_" + JOB_ID
    visited_probe_files = []
    report["own_storage_probe"] = {"key_is_new_job_scoped": True, "other_storage_values_read": False, "observations": [], "cleanup": []}
    try:
        report["source_before"] = source_pins()
        for name, (size, sha) in INPUT_PINS.items():
            data = (input_dir / name).read_bytes()
            need(len(data) == size and hashlib.sha256(data).hexdigest() == sha, "INPUT_PIN")
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("parity_singleton", input_dir / "singleton_preflight.py")
        need(spec is not None and spec.loader is not None, "PREFLIGHT_MODULE_UNAVAILABLE")
        singleton = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(singleton)
        profile = Path(os.environ["CLOUD_AGENT_BROWSER_PROFILE_DIR"])
        downloads = Path(os.environ["CLOUD_AGENT_BROWSER_DOWNLOAD_DIR"])
        need(profile.is_absolute() and profile.is_dir() and downloads.is_absolute() and downloads.is_dir(), "EXISTING_STREAM_DIRECTORIES")
        executable = Path(sys.executable).resolve()
        need(executable.parent.name.lower() == "python" and executable.parent.parent.name.lower() == "sandbox", "DOCUMENTED_RUNTIME_LAYOUT")
        browser = executable.parent.parent / "browser"
        chrome, chromedriver = browser / "chrome/chrome.exe", browser / "chromedriver.exe"
        need(chrome.is_file() and chromedriver.is_file(), "EXISTING_BROWSER_BINARIES")
        need(importlib.util.find_spec("selenium") is not None, "SELENIUM_UNAVAILABLE")
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        logging.getLogger("selenium").setLevel(logging.CRITICAL)
        options = webdriver.ChromeOptions()
        options.binary_location = str(chrome)
        for option in ("--user-data-dir=" + str(profile), "--incognito", "--no-first-run",
                       "--no-default-browser-check", "--disable-background-networking", "--disable-extensions"):
            options.add_argument(option)
        options.add_experimental_option("prefs", {"download.default_directory": str(downloads)})
        report["profile_preflight"] = singleton.run_singleton_preflight(str(profile))
        need(report["profile_preflight"].get("launch_eligible_snapshot") is True, "PROFILE_SNAPSHOT_NOT_ELIGIBLE_NO_RETRY")
        report["browser_launch_attempted"] = True
        try:
            driver = webdriver.Chrome(service=Service(str(chromedriver), log_output=subprocess.DEVNULL), options=options)
        except Exception:
            raise Stop("BROWSER_START_OR_PROFILE_LOCK_FAILED_NO_RETRY") from None
        need(len(driver.window_handles) == 1 and driver.current_url in ("data:,", "about:blank", "chrome://newtab/", "chrome://new-tab-page/"), "ONE_NEW_BLANK_TARGET_REQUIRED")
        driver.set_page_load_timeout(20)
        driver.set_script_timeout(5)
        client = getattr(driver.command_executor, "client_config", None)
        need(client is not None and hasattr(client, "timeout"), "BOUNDED_WEBDRIVER_TIMEOUT_UNAVAILABLE")
        client.timeout = 25
        driver.execute_cdp_cmd("Network.enable", {})
        driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": ["http://*", "https://*", "ws://*", "wss://*"]})
        driver.execute_cdp_cmd("Network.setBypassServiceWorker", {"bypass": True})
        report["static_target_http_network_blocked"] = True
        driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]})
        board_url = (SOURCE_ROOT / BOARD_REL).as_uri() + "?theme=dark"
        for label, width, height, mobile in (("DESKTOP", 1365, 1000, False), ("MOBILE", 390, 844, True)):
            driver.set_window_size(1365, 1000)
            driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": mobile})
            driver.execute_cdp_cmd("Emulation.setTouchEmulationEnabled", {"enabled": mobile})
            driver.get(board_url)
            need(driver.current_url == board_url and len(driver.window_handles) == 1, "REFERENCE_NAVIGATION_CHANGED")
            time.sleep(1)
            if label == "DESKTOP":
                visited_probe_files.append(BOARD_REL)
                state = own_storage_probe(driver, probe_key, nonce, "create")
                report["own_storage_probe"]["observations"].append({"page": "board_initial", "result": state})
                need(all(x.get("status") == "OBSERVED" and x.get("own_nonce_present") is True for x in state.values()), "QA_NONCE_CREATE_FAILED")
            report["screenshots"].append(capture(driver, output, "REFERENCE_BOARD_" + label, width, height, True))
            action = ordinary_link(driver, "a.sl.sl1", SHOP_REL)
            action["viewport"] = label
            report["link_actions"].append(action)
            if label == "DESKTOP":
                visited_probe_files.append(SHOP_REL)
                report["own_storage_probe"]["observations"].append({"page": "shop_after_board_link", "result": own_storage_probe(driver, probe_key, nonce, "read")})
            report["screenshots"].append(capture(driver, output, "REFERENCE_SHOP_" + label, width, height, True))
            if label == "DESKTOP":
                driver.get(board_url)
                time.sleep(0.5)
                report["own_storage_probe"]["observations"].append({"page": "board_before_travel", "result": own_storage_probe(driver, probe_key, nonce, "read")})
                report["link_actions"].append(ordinary_link(driver, "a.tvba", TRAVEL_REL))
                visited_probe_files.append(TRAVEL_REL)
                report["own_storage_probe"]["observations"].append({"page": "travel_after_board_link", "result": own_storage_probe(driver, probe_key, nonce, "read")})
                report["screenshots"].append(capture(driver, output, "REFERENCE_TRAVEL_DESKTOP", width, height, True))
                driver.get(board_url)
                time.sleep(0.4)
                report["own_storage_probe"]["observations"].append({"page": "board_return", "result": own_storage_probe(driver, probe_key, nonce, "read")})
        report["source_after"] = source_pins()
        need(report["source_before"] == report["source_after"], "SOURCE_CHANGED_AFTER_CAPTURE")
        # These are independently authorised public guest previews. No account,
        # settings, forms or login pages are opened; only two exact main URLs.
        driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": ["ws://*", "wss://*"]})
        report["preview_observations"] = []
        for label, width, height, mobile in (("DESKTOP", 1365, 1000, False), ("MOBILE", 390, 844, True)):
            driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": mobile})
            driver.execute_cdp_cmd("Emulation.setTouchEmulationEnabled", {"enabled": mobile})
            for site, url in PREVIEWS.items():
                observation = {"site": site, "url": url, "viewport": label, "status": "STARTED"}
                try:
                    driver.get(url)
                    need(driver.current_url == url and len(driver.window_handles) == 1, "PREVIEW_NAVIGATION_CHANGED")
                    time.sleep(0.8)
                    # Do not bypass browser security warnings or authentication.
                    need(not driver.find_elements("id", "main-frame-error") and not driver.find_elements("id", "privacy-error"), "BROWSER_ERROR_NO_BYPASS")
                    landmarks = "#cats,#shelf" if site == "BOARD" else "#main,#vss"
                    need(driver.find_elements("css selector", landmarks), "EXPECTED_GUEST_LANDMARKS_ABSENT")
                    shot = capture(driver, output, "TIMEWEB_" + site + "_" + label, width, height, False)
                    report["screenshots"].append(shot)
                    observation["status"] = "GUEST_PAGE_CAPTURED"
                except Stop as error:
                    observation["status"], observation["code"] = "NOT_CAPTURED", str(error)
                except Exception as error:
                    observation["status"], observation["error_class"] = "NOT_CAPTURED", type(error).__name__
                report["preview_observations"].append(observation)
        report["status"] = "EXACT_REFERENCE_AND_PREVIEWS_OBSERVED" if all(x["status"] == "GUEST_PAGE_CAPTURED" for x in report["preview_observations"]) else "EXACT_REFERENCE_OBSERVED_PREVIEW_LIMITATIONS"
    except Stop as error:
        report["status"], report["stop_code"] = "OBSERVATION_INCOMPLETE", str(error)
    except Exception as error:
        report["status"], report["error_class"] = "OBSERVATION_INCOMPLETE", type(error).__name__
    finally:
        if driver is not None:
            # Cleanup is attempted for each exact file visited during the probe.
            # It removes our key only when its value is still our own nonce.
            cleanup_network_ready = False
            try:
                driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": ["http://*", "https://*", "ws://*", "wss://*"]})
                cleanup_network_ready = True
            except Exception as error:
                report["own_storage_probe"]["cleanup_network_error"] = type(error).__name__
            for rel in dict.fromkeys(visited_probe_files if cleanup_network_ready else []):
                item = {"page": rel, "status": "STARTED"}
                try:
                    driver.get((SOURCE_ROOT / rel).as_uri() + "?theme=dark")
                    need(exact_local_url(driver.current_url, rel), "QA_CLEANUP_DESTINATION_CHANGED")
                    item["result"] = own_storage_probe(driver, probe_key, nonce, "cleanup")
                    item["status"] = "OWN_NONCE_ABSENT" if all(v.get("status") == "OBSERVED" and v.get("own_nonce_present") is False for v in item["result"].values()) else "CLEANUP_UNCONFIRMED"
                except Exception as error:
                    item["status"], item["error_class"] = "CLEANUP_UNCONFIRMED", type(error).__name__
                report["own_storage_probe"]["cleanup"].append(item)
            if (visited_probe_files and not cleanup_network_ready) or any(x["status"] != "OWN_NONCE_ABSENT" for x in report["own_storage_probe"]["cleanup"]):
                report["status"] = "OWN_NONCE_CLEANUP_UNCONFIRMED"
            report["driver_quit_requested"] = True
            try:
                client = getattr(driver.command_executor, "client_config", None)
                if client is not None:
                    client.timeout = 8
                driver.quit()
                report["driver_quit_acknowledged"] = True
            except Exception as error:
                report["driver_quit_acknowledged"] = False
                report["cleanup_error_class"] = type(error).__name__
                report["status"] = "BROWSER_CLEANUP_UNCONFIRMED"
    return report


def main():
    binding = {"CLOUD_AGENT_JOB_ID": JOB_ID, "CLOUD_AGENT_STREAM_ID": STREAM,
               "CLOUD_AGENT_REPOSITORY": "Garik1974/chatgpt-cloud-agent", "CLOUD_AGENT_BRANCH": "main"}
    need(all(os.environ.get(key) == value for key, value in binding.items()), "STREAM_BINDING")
    need(sys.platform == "win32" and socket.gethostname().upper() == "GARIK", "MACHINE_BINDING")
    need(urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", "")).hostname == "cc131013.tw1.ru", "STREAM_SITE_BINDING")
    output, input_dir = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"]), Path(os.environ["CLOUD_AGENT_INPUT_DIR"])
    need(output.is_absolute() and output.is_dir() and input_dir.is_absolute() and input_dir.is_dir(), "JOB_DIRECTORIES")
    report = {"schema": "viksale-owner-selected-reference-qa/v1", "job_id": JOB_ID, "started_at_utc": utc(),
              "owner_selected_reference": str(SOURCE_ROOT / BOARD_REL) + "?theme=dark", "login_actions": 0,
              "form_actions": 0, "launchers_executed": 0, "database_api_calls": 0, "site_file_writes": 0,
              "runtime_config_reads": 0, "limitations": [
                  "The owner explicitly selected this exact file as the visual/interaction reference.",
                  "File-mode demo behavior is observed; no assertion of real authentication/payment/backend functionality is made.",
                  "Static HTTP/WebSocket requests are blocked; resources outside the pinned direct dependency list are not asserted pinned.",
                  "New incognito browser state may change through ordinary scripts/clicks and one new job-scoped QA key; no unrelated storage values or existing owner session/profile data are read.",
                  "Guest GETs may update server logs/session/counters. No zero implicit database-write claim is made.",
                  "Responsive screenshots are limited to the upper 1800/2200 pixels, not whole-site acceptance.",
                  "Original user data has not been imported; visual differences remain for root/agents to review."]}
    report["observation"] = observe(output, input_dir)
    report["status"] = report["observation"]["status"]
    report["finished_at_utc"] = utc()
    with (output / "EXACT_REFERENCE_QA.json").open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({"status": report["status"], "screenshots": len(report["observation"]["screenshots"]),
                      "ordinary_reference_links": len(report["observation"]["link_actions"]),
                      "login_actions": 0, "form_actions": 0, "database_api_calls": 0}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Stop as error:
        print(json.dumps({"status": "STOPPED_BEFORE_SCOPE", "code": str(error)}))
        raise SystemExit(2)
