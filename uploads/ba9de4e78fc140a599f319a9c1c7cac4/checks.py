"""Read-only focused diagnostics for the imported VikSale demos.

Entrypoint: run_checks(driver, base_url, repo_root, output_dir).
The caller owns Chrome, a fresh incognito profile, and the loopback static server.
This module does not launch processes, publish files, change source, use credentials,
or inject dictionaries.  Only demo UI state and loopback-origin browser storage change.
"""

import json
import re
import time
from collections import Counter
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit

from selenium.common.exceptions import ElementClickInterceptedException, NoSuchElementException, StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select, WebDriverWait


PROJECT = "ЛК ВикСейл — для Виктора (GPT)"
ADMIN = PROJECT + "/00_АДМИНКА — все разделы (демо).html"
GEO = PROJECT + "/00_Ядро_ЛК (ставить первым)/2_Демо/Демо_Подсказка_городов.html"
DASH = PROJECT + "/59_Новый дашборд ВикСейл Admin/2_Демо/Демо_Новый_дашборд_ВикСейл_Admin.html"
FILTER = PROJECT + "/48_Фильтры недвижимости и авто — варианты/Вариант_1/index.html"
METRO_ID = "sankt-peterburg-devyatkino"


class CheckFailure(Exception):
    pass


class CheckSkipped(Exception):
    pass


def _require(condition, code):
    if not condition:
        raise CheckFailure(code)


class Review:
    def __init__(self, driver, base_url, repo_root, output_dir):
        parsed = urlsplit(base_url)
        _require(parsed.scheme in ("http", "https") and parsed.hostname in ("127.0.0.1", "localhost", "::1"), "loopback_http_origin_required")
        _require(not parsed.username and not parsed.password and not parsed.query and not parsed.fragment, "plain_loopback_base_url_required")
        self.driver = driver
        self.base = base_url.rstrip("/") + "/"
        self.origin = parsed.scheme + "://" + parsed.netloc
        self.repo = Path(repo_root)
        self.out = Path(output_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.geo_ready = False
        self.metro_selected = False
        self.report = {"schema": "vik-demo-browser-diagnostic/v1", "base_origin": self.origin,
                       "cases": [], "source_files_modified": False, "dictionary_injection": False,
                       "screenshots": [], "started_unix": int(time.time())}
        self.driver.set_script_timeout(20)


    def url(self, path):
        return self.base + quote(path, safe="/#")


    def wait(self, fn, timeout=12):
        return WebDriverWait(self.driver, timeout, poll_frequency=0.15,
                             ignored_exceptions=(NoSuchElementException, StaleElementReferenceException)).until(fn)


    def js(self, script, *args):
        return self.driver.execute_script(script, *args)


    def load(self, path):
        self.driver.switch_to.default_content()
        self.driver.get(self.url(path))
        self.wait(lambda d: self.js("return document.readyState==='complete'"), 20)


    def visible(self, selector):
        def find(d):
            for el in d.find_elements(By.CSS_SELECTOR, selector):
                if el.is_displayed():
                    return el
            return False
        return self.wait(find)


    def option(self, field, name, timeout=10):
        def find(d):
            list_id = field.get_attribute("aria-controls")
            if not list_id:
                return False
            lists = d.find_elements(By.ID, list_id)
            if not lists or not lists[0].is_displayed():
                return False
            for el in lists[0].find_elements(By.CSS_SELECTOR, '[role="option"]'):
                spans = el.find_elements(By.CSS_SELECTOR, ".vs-city__n, .vs-sg__n")
                text = spans[0].text if spans else el.text
                if text.strip() == name and el.is_displayed():
                    return el
            return False
        return self.wait(find, timeout)


    def screenshot(self, name):
        # Screenshots are limited to geography/filter UI and the initial bot index.
        # We never screenshot payment/authentication/integration settings.
        file_name = "diagnostic_" + name + ".png"
        if self.driver.save_screenshot(str(self.out / file_name)):
            self.report["screenshots"].append(file_name)
            return file_name
        return None


    def resources(self):
        try:
            data = self.js("""return performance.getEntriesByType('resource').map(function(r){
              var u=new URL(r.name,location.href); return {local:u.origin===location.origin,
              path:u.origin===location.origin?u.pathname:null,status:r.responseStatus||0,
              type:r.initiatorType};});""")
            failed = []
            geo = []
            for row in data:
                if not row.get("local"):
                    continue
                path = unquote(row.get("path", ""))[:450]
                safe = {"path": path, "status": row.get("status", 0), "type": row.get("type", "")}
                if row.get("status", 0) >= 400:
                    failed.append(safe)
                if "vs-city" in path or "/cities/" in path or "dict-metro" in path:
                    geo.append(safe)
            return {"failed_local_resources": failed[:100], "geography_resources": geo[:60],
                    "external_resource_count": sum(not x.get("local") for x in data)}
        except Exception as exc:
            return {"diagnostic_error_type": type(exc).__name__}


    def console_summary(self):
        # Do not return raw console text: application logs may contain credentials.
        try:
            kinds = Counter()
            for row in self.driver.get_log("browser"):
                if row.get("level") not in ("SEVERE", "WARNING"):
                    continue
                msg = row.get("message", "")
                match = re.search(r"\b(SyntaxError|ReferenceError|TypeError|RangeError|URIError|EvalError)\b", msg)
                kind = match.group(1) if match else "browser_" + str(row.get("source", "unknown"))
                kinds[row.get("level", "") + ":" + kind] += 1
            return dict(kinds)
        except Exception as exc:
            return {"unavailable": type(exc).__name__}


    def checkpoint(self):
        (self.out / "browser_diagnostic_review.json").write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding="utf-8")


    def case(self, name, fn):
        row = {"name": name, "status": "running", "observed": {}}
        self.report["cases"].append(row)
        self.checkpoint()
        start = time.monotonic()
        try:
            fn(row["observed"])
            row["status"] = "passed"
        except CheckSkipped as exc:
            row.update(status="skipped", reason=str(exc))
        except CheckFailure as exc:
            row.update(status="failed", reason=str(exc))
        except Exception as exc:
            # Exception messages can contain DOM/source snippets; record class only.
            row.update(status="failed", reason="webdriver_or_runtime_error", error_type=type(exc).__name__)
        finally:
            row["duration_seconds"] = round(time.monotonic() - start, 2)
            row["resources"] = self.resources()
            row["console_summary"] = self.console_summary()
            try:
                self.driver.switch_to.default_content()
            except Exception:
                pass
            self.checkpoint()


    def metro_input(self):
        field = self.visible('input[data-fid="find:metro"]')
        self.wait(lambda d: self.js("var e=document.querySelector('input[data-fid=\"find:metro\"]');return !!(e&&e.__vsPk&&e.__vsPk.ready)"), 15)
        return field

    def stage(self, observed, name):
        observed["stage"] = name
        observed.setdefault("stages", []).append(name)
        self.checkpoint()

    def viewport(self, mobile):
        self.driver.switch_to.default_content()
        if mobile:
            self.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {
                "width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
        else:
            self.driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})
            self.driver.set_window_size(1440, 1050)

    def geometry(self, element):
        # Only geometry and DOM identifiers; no values, text, source, or credentials.
        try:
            return self.js("""var el=arguments[0],r=el.getBoundingClientRect();
              function box(e){if(!e)return null;var b=e.getBoundingClientRect(),s=getComputedStyle(e);
                return {tag:e.tagName,id:(e.id||'').slice(0,100),classes:typeof e.className==='string'?e.className.slice(0,200):'',
                  role:e.getAttribute('role'),data_fid:e.getAttribute('data-fid'),x:b.x,y:b.y,width:b.width,height:b.height,
                  position:s.position,z_index:s.zIndex,display:s.display,visibility:s.visibility,pointer_events:s.pointerEvents};}
              var x=(Math.max(0,r.left)+Math.min(innerWidth,r.right))/2,
                  y=(Math.max(0,r.top)+Math.min(innerHeight,r.bottom))/2,
                  top=document.elementFromPoint(x,y),chain=[],p=top;
              for(var i=0;p&&i<6;i++,p=p.parentElement)chain.push(box(p));
              return {target:box(el),connected:el.isConnected,viewport:{width:innerWidth,height:innerHeight},
                scroll:{x:scrollX,y:scrollY},click_point:{x:x,y:y},top:box(top),top_ancestors:chain,
                target_receives_pointer:!!top&&(top===el||el.contains(top))};""", element)
        except Exception as exc:
            return {"geometry_error_type": type(exc).__name__}

    def click(self, element, observed, name):
        self.stage(observed, name)
        try:
            element.click()
            return
        except ElementClickInterceptedException:
            rows = observed.setdefault("click_interceptions", [])
            item = {"stage": name, "before_recovery": self.geometry(element)}
            rows.append(item)
            safe_name = re.sub(r"[^a-z0-9_]+", "_", name.lower())
            item["screenshot"] = self.screenshot(safe_name + "_intercept_" + str(len(rows)))
            self.checkpoint()
            # This is scrolling only. The eventual click remains a real WebDriver
            # click with Chrome's normal hit testing; no JS click or event dispatch.
            self.js("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});", element)
            try:
                self.wait(lambda d: self.geometry(element).get("target_receives_pointer"), 3)
            except TimeoutException:
                item["after_scroll"] = self.geometry(element)
                item["recovered_by_scroll"] = False
                self.checkpoint()
                raise CheckFailure("metro_click_remains_intercepted_after_scroll")
            item["after_scroll"] = self.geometry(element)
            try:
                element.click()
                item["recovered_by_scroll"] = True
            except ElementClickInterceptedException:
                item["recovered_by_scroll"] = False
                self.checkpoint()
                raise CheckFailure("metro_click_intercepted_again")

    def type(self, element, value, observed, name):
        self.click(element, observed, name + "_focus")
        self.stage(observed, name + "_type")
        element.send_keys(Keys.CONTROL, "a")
        element.send_keys(Keys.BACKSPACE)
        element.send_keys(value)

    def document_state(self):
        return self.js("""var b=document.body,s=b?getComputedStyle(b):null;
          return {ready_state:document.readyState,path:decodeURI(location.pathname),hash:decodeURI(location.hash),
            body_length:b?b.innerText.trim().length:0,body_text_content_length:b?b.textContent.length:0,
            body_child_elements:b?b.childElementCount:0,
            body_style:s?{display:s.display,visibility:s.visibility,opacity:s.opacity}:null,
            viewport:{width:innerWidth,height:innerHeight},
            http_error:document.title==='Error response',browser_error:location.protocol==='chrome-error:'};""")

    def admin_navigation(self, observed):
        self.viewport(False)
        source = (self.repo / ADMIN).read_text(encoding="utf-8-sig")
        match = re.search(r"\bconst\s+S\s*=\s*(\[.*?\]);", source, re.S)
        _require(match is not None, "admin_menu_source_format_changed")
        groups = json.loads(match.group(1))
        entries = [(group, label, href) for group, items in groups for label, href in items]
        self.load(ADMIN)
        self.wait(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#nav a")) == len(entries))
        observed["entries"] = []
        observed["category_count"] = len(groups)
        for index, (category, label, href) in enumerate(entries):
            row = {"category": category, "label": label, "path": href, "status": "running"}
            observed["entries"].append(row)
            entered_frame = False
            started = time.monotonic()
            try:
                self.driver.switch_to.default_content()
                self.driver.find_elements(By.CSS_SELECTOR, "#nav a")[index].click()
                self.wait(lambda d: self.driver.find_element(By.ID, "ttl").text == label)
                if href == "#bots":
                    self.visible("#bots")
                else:
                    frame = self.visible("#fr")
                    expected = urlsplit(urljoin(self.url(ADMIN), quote(href, safe="/#")))
                    actual = urlsplit(frame.get_attribute("src"))
                    wanted_hash = "#" + unquote(expected.fragment) if expected.fragment else ""
                    row["explicit_hash_required"] = bool(expected.fragment)
                    _require(unquote(actual.path) == unquote(expected.path), "iframe_src_path_mismatch")
                    if expected.fragment:
                        _require(unquote(actual.fragment) == unquote(expected.fragment), "iframe_src_explicit_hash_mismatch")
                    _require("embed=1" in actual.query and "theme=" in actual.query, "iframe_embed_theme_query_missing")
                    self.driver.switch_to.frame(frame)
                    entered_frame = True
                    def document_ready(d):
                        state = self.document_state()
                        row["last_document_state"] = state
                        return (state["ready_state"] == "complete"
                                and state["path"] == unquote(expected.path)
                                and (not expected.fragment or state["hash"] == wanted_hash)
                                and state["body_length"] > 20)
                    self.wait(document_ready, 25)
                    state = row["last_document_state"]
                    _require(not state["http_error"] and not state["browser_error"], "iframe_error_document")
                    row["default_hash_allowed"] = not bool(expected.fragment)
                    row.update(self.resources())
                row["status"] = "passed"
            except Exception as exc:
                row.update(status="failed", reason=str(exc) if isinstance(exc, CheckFailure) else "iframe_readiness_failed", error_type=type(exc).__name__)
                if entered_frame:
                    try:
                        row["last_document_state"] = self.document_state()
                        row.update(self.resources())
                    except Exception as diagnostic_error:
                        row["diagnostic_error_type"] = type(diagnostic_error).__name__
            finally:
                row["duration_seconds"] = round(time.monotonic() - started, 2)
                row["console_summary"] = self.console_summary()
                self.driver.switch_to.default_content()
                self.checkpoint()
        observed["entry_count"] = len(entries)
        observed["failed_count"] = sum(x["status"] != "passed" for x in observed["entries"])
        _require(observed["failed_count"] == 0, "one_or_more_admin_routes_still_failed")

    def metro_selected_state(self):
        return self.js("""var p=new URLSearchParams(location.search),e=document.querySelector('[data-fid="tag:metro"]');
          return {selected:(VSF.S.f.metro||[]).slice(),url_selected:(p.get('metro')||'').split(',').filter(Boolean),
            selected_label:e?e.innerText.trim():null,result_count:VSF.total(),viewport:{width:innerWidth,height:innerHeight}};""")

    def metro_desktop_select(self, observed):
        self.desktop_selected = False
        self.viewport(False)
        self.stage(observed, "desktop_navigate")
        self.load(FILTER)
        self.stage(observed, "desktop_wait_dictionary")
        field = self.metro_input()
        observed["dictionary"] = self.js("var a=document.querySelector('input[data-fid=\"find:metro\"]').__vsPk.items();return {count:a.length,devyatkino:a.some(function(x){return x.n==='Девяткино';}),shushary:a.some(function(x){return x.n==='Шушары';})}")
        _require(observed["dictionary"]["devyatkino"] and observed["dictionary"]["shushary"], "full_metro_dictionary_missing")
        observed["field_geometry_before_focus"] = self.geometry(field)
        self.type(field, "Девяткино", observed, "desktop_metro_input")
        self.stage(observed, "desktop_wait_option")
        option = self.option(field, "Девяткино")
        self.click(option, observed, "desktop_metro_option")
        self.stage(observed, "desktop_wait_selected_state")
        self.wait(lambda d: self.js("return (VSF.S.f.metro||[]).indexOf(arguments[0])>=0", METRO_ID))
        self.desktop_selected = True
        observed["state"] = self.metro_selected_state()
        observed["screenshot"] = self.screenshot("metro_desktop_selected")
        _require(METRO_ID in observed["state"]["url_selected"], "metro_selection_not_encoded_in_url")

    def metro_reload(self, observed, kind):
        if not getattr(self, kind + "_selected", False):
            raise CheckSkipped(kind + "_selection_not_available")
        self.stage(observed, kind + "_before_reload")
        observed["before"] = self.metro_selected_state()
        self.driver.refresh()
        self.stage(observed, kind + "_wait_after_reload")
        if kind == "mobile":
            self.wait(lambda d: self.js("return innerWidth===390"))
            self.click(self.visible('[data-fid="mfilters"]'), observed, "mobile_reopen_filters_after_reload")
        self.metro_input()
        observed["after"] = self.metro_selected_state()
        observed["screenshot"] = self.screenshot("metro_" + kind + "_after_reload")
        if kind == "mobile":
            _require(observed["after"]["viewport"]["width"] == 390, "mobile_viewport_not_390_after_reload")
        _require(METRO_ID in observed["after"]["selected"], "full_dictionary_metro_selection_lost_after_reload")

    def metro_mobile_select(self, observed):
        self.mobile_selected = False
        self.viewport(True)
        self.stage(observed, "mobile_navigate")
        self.load(FILTER)
        observed["viewport"] = self.js("return {width:innerWidth,height:innerHeight}")
        _require(observed["viewport"]["width"] == 390, "mobile_viewport_not_390")
        self.click(self.visible('[data-fid="mfilters"]'), observed, "mobile_open_filters")
        self.stage(observed, "mobile_wait_dictionary")
        field = self.metro_input()
        self.click(field, observed, "mobile_open_metro_picker")
        field = self.visible('[role="dialog"][aria-label="Метро"] input[role="combobox"]')
        self.type(field, "Девяткино", observed, "mobile_metro_input")
        self.stage(observed, "mobile_wait_option")
        self.click(self.option(field, "Девяткино"), observed, "mobile_metro_option")
        self.stage(observed, "mobile_wait_selected_state")
        self.wait(lambda d: self.js("return (VSF.S.f.metro||[]).indexOf(arguments[0])>=0", METRO_ID))
        self.mobile_selected = True
        observed["state"] = self.metro_selected_state()
        observed["screenshot"] = self.screenshot("metro_mobile_selected")
        _require(METRO_ID in observed["state"]["url_selected"], "mobile_metro_selection_not_encoded_in_url")


def run_checks(driver, base_url, repo_root, output_dir):
    """Diagnose menu readiness, real-click interception, and metro reload.

    Provide a fresh incognito Chrome and a loopback HTTP server over repo_root.
    No source mutation, forced clicks, dictionary injection, or credential access.
    """
    review = Review(driver, base_url, repo_root, output_dir)
    review.report["scope"] = "admin routes and metro selection/reload diagnostics"
    cases = [
        ("admin_routes_document_readiness", review.admin_navigation),
        ("metro_desktop_select_diagnostic", review.metro_desktop_select),
        ("metro_desktop_reload_diagnostic", lambda observed: review.metro_reload(observed, "desktop")),
        ("metro_mobile_390_select_diagnostic", review.metro_mobile_select),
        ("metro_mobile_390_reload_diagnostic", lambda observed: review.metro_reload(observed, "mobile")),
    ]
    for name, fn in cases:
        review.case(name, fn)
    counts = Counter(row["status"] for row in review.report["cases"])
    review.report["summary"] = {k: counts.get(k, 0) for k in ("passed", "failed", "skipped")}
    review.report["finished_unix"] = int(time.time())
    review.report["success"] = not counts.get("failed") and not counts.get("skipped")
    review.checkpoint()
    return {"report": "browser_diagnostic_review.json", "summary": review.report["summary"],
            "success": review.report["success"], "screenshots": review.report["screenshots"]}


