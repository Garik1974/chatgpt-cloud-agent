"""Read-only final functional review for the imported VikSale demos.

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
        self.report = {"schema": "vik-demo-browser-final-review/v1", "base_origin": self.origin,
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
        file_name = "final_" + name + ".png"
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
        (self.out / "browser_final_review.json").write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding="utf-8")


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
                raise CheckFailure("click_remains_intercepted_after_scroll")
            item["after_scroll"] = self.geometry(element)
            try:
                element.click()
                item["recovered_by_scroll"] = True
            except ElementClickInterceptedException:
                item["recovered_by_scroll"] = False
                self.checkpoint()
                raise CheckFailure("click_intercepted_again")

    def type(self, element, value, observed, name):
        self.click(element, observed, name + "_focus")
        self.stage(observed, name + "_type")
        element.send_keys(Keys.CONTROL, "a")
        element.send_keys(Keys.BACKSPACE)
        element.send_keys(value)

    def click_option(self, field, option_name, observed, stage):
        for attempt in range(2):
            try:
                self.click(self.option(field, option_name), observed, stage)
                return
            except StaleElementReferenceException:
                if attempt == 1:
                    observed["stale_option_retry_exhausted"] = {"stage": stage, "option_name": option_name}
                    self.checkpoint()
                    raise
                observed.setdefault("stale_option_retries", []).append({
                    "stage": stage, "option_name": option_name, "failed_attempt": 1, "retry_attempt": 2})
                self.checkpoint()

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

    def wait_readable_metro(self):
        try:
            self.wait(lambda d: self.js("""var e=document.querySelector('[data-fid="tag:metro"]'),t=e?e.innerText:'';
              return (VSF.S.f.metro||[]).indexOf(arguments[0])>=0&&t.toLowerCase().indexOf('девяткино')>=0&&t.indexOf(arguments[0])<0;""", METRO_ID))
        except TimeoutException:
            # The caller still records the actual state and screenshot before
            # raising a precise selection/label assertion.
            pass

    def require_readable_metro(self, state):
        label = state.get("selected_label") or ""
        _require("девяткино" in label.casefold() and METRO_ID not in label,
                 "metro_selected_label_not_human_readable")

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
        self.click_option(field, "Девяткино", observed, "desktop_metro_option")
        self.stage(observed, "desktop_wait_selected_state")
        self.wait(lambda d: self.js("return (VSF.S.f.metro||[]).indexOf(arguments[0])>=0", METRO_ID))
        self.desktop_selected = True
        self.wait_readable_metro()
        observed["state"] = self.metro_selected_state()
        observed["screenshot"] = self.screenshot("metro_desktop_selected")
        _require(METRO_ID in observed["state"]["url_selected"], "metro_selection_not_encoded_in_url")
        self.require_readable_metro(observed["state"])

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
        self.wait_readable_metro()
        observed["after"] = self.metro_selected_state()
        observed["screenshot"] = self.screenshot("metro_" + kind + "_after_reload")
        if kind == "mobile":
            _require(observed["after"]["viewport"]["width"] == 390, "mobile_viewport_not_390_after_reload")
        _require(METRO_ID in observed["after"]["selected"], "full_dictionary_metro_selection_lost_after_reload")
        _require(METRO_ID in observed["after"]["url_selected"], "metro_selection_url_lost_after_reload")
        self.require_readable_metro(observed["after"])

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
        self.click_option(field, "Девяткино", observed, "mobile_metro_option")
        self.stage(observed, "mobile_wait_selected_state")
        self.wait(lambda d: self.js("return (VSF.S.f.metro||[]).indexOf(arguments[0])>=0", METRO_ID))
        self.mobile_selected = True
        self.wait_readable_metro()
        observed["state"] = self.metro_selected_state()
        observed["screenshot"] = self.screenshot("metro_mobile_selected")
        _require(METRO_ID in observed["state"]["url_selected"], "mobile_metro_selection_not_encoded_in_url")
        self.require_readable_metro(observed["state"])

    def city_ready(self):
        self.wait(lambda d: self.js("return !!(window.VsCity&&VsCity.__real)"))
        return self.driver.execute_async_script("""var done=arguments[arguments.length-1],sent=false;
          function finish(ready){if(sent)return;sent=true;done({callback_completed:ready,
            count:window.VsCity?VsCity.count():0,has_demo_data:!!window.VS_CITY_DATA});}
          setTimeout(function(){finish(false);},9000);VsCity.ready(function(){finish(true);});""")


    def geo_page(self, mobile=False):
        if not self.geo_ready:
            raise CheckSkipped("standalone_dictionary_unavailable_in_cold_baseline")
        self.viewport(mobile)
        self.load(GEO)
        if mobile:
            _require(self.js("return innerWidth") == 390, "mobile_geo_viewport_not_390")
        _require(self.city_ready()["count"] > 0, "standalone_dictionary_unavailable")


    def cold_geo(self, observed):
        # Exact loopback origin only; no dictionary/cache values are read or inserted.
        self.driver.execute_cdp_cmd("Storage.clearDataForOrigin", {"origin": self.origin, "storageTypes": "all"})
        observed["origin_storage_cleared"] = True
        self.viewport(False)
        self.load(GEO)
        self.click(self.visible("#cityBtn"), observed, "geo_cold_open_header")
        field = self.visible("dialog.vs-city-dlg[open] #vsCityDlgIn")
        ready = self.city_ready()
        observed.update(ready)
        self.geo_ready = bool(ready["callback_completed"] and ready["count"] > 0)
        self.type(field, "Москва", observed, "geo_cold_query")
        found = False
        try:
            self.option(field, "Москва", timeout=8)
            found = True
        except TimeoutException:
            pass
        observed["moscow_option_visible"] = found
        observed["screenshot"] = self.screenshot("geo_cold")
        _require(self.geo_ready and found, "cold_http_city_dictionary_or_moscow_option_missing")


    def geo_queries(self, observed):
        self.geo_page()
        results = []
        for query, expected in [("мск", "Москва"), ("vjc", "Москва"), ("moskva", "Москва"),
                                ("питер", "Санкт-Петербург"), ("екатиренбург", "Екатеринбург")]:
            field = self.visible("#f1")
            self.type(field, query, observed, "geo_normalized_query")
            good = False
            try:
                self.option(field, expected, timeout=7)
                good = True
            except TimeoutException:
                pass
            results.append({"query": query, "expected": expected, "visible": good})
            field.send_keys(Keys.ESCAPE)
        observed["queries"] = results
        _require(all(x["visible"] for x in results), "city_query_normalization_failed")


    def geo_strict(self, observed):
        self.geo_page()
        field = self.visible("#f2")
        self.type(field, "Москва", observed, "geo_strict_valid")
        self.click_option(field, "Москва", observed, "geo_strict_choose_moscow")
        self.wait(lambda d: self.js("return document.getElementById('f2id').value==='83567'"))
        observed["selected_id"] = self.js("return document.getElementById('f2id').value")
        field = self.visible("#f2")
        self.type(field, "Несуществующийгородтестzz", observed, "geo_strict_invalid")
        field.send_keys(Keys.TAB)
        self.wait(lambda d: self.js("return document.getElementById('f2').getAttribute('aria-invalid')==='true'"))
        observed["invalid_aria"] = self.js("return document.getElementById('f2').getAttribute('aria-invalid')")
        observed["hidden_id_cleared"] = self.js("return document.getElementById('f2id').value==='' ")
        _require(observed["hidden_id_cleared"], "strict_city_kept_stale_identifier")


    def geo_settlements(self, observed):
        self.geo_page()
        before = self.js("return VsCity.count()")
        field = self.visible("#f1")
        self.type(field, "Ивановка", observed, "geo_settlement_query")
        self.wait(lambda d: self.js("return VsCity.search('Ивановка',40).some(function(x){return x.name==='Ивановка'&&!!x.district;})"), 15)
        rows = self.js("return VsCity.search('Ивановка',40).map(function(x){return {name:x.name,district:x.district,type:x.type};})")
        observed.update(count_before=before, count_after=self.js("return VsCity.count()"),
                        result_count=len(rows), with_district_count=sum(bool(x.get("district")) for x in rows))
        observed["requested_part_paths"] = self.js("return [].slice.call(document.scripts).filter(function(s){return /\\/vs-city-parts\\/p[0-9]+\\.js(?:$|[?#])/.test(s.src);}).map(function(s){return decodeURI(new URL(s.src).pathname);});")
        _require(observed["count_after"] >= before, "settlement_dictionary_count_decreased")
        _require(any(x.get("district") and x.get("name") == "Ивановка" for x in rows), "settlement_district_disambiguation_missing")
        observed["screenshot"] = self.screenshot("geo_settlements")


    def geo_header(self, observed):
        self.geo_page()
        self.click(self.visible("#cityBtn"), observed, "geo_header_open")
        field = self.visible("dialog.vs-city-dlg[open] #vsCityDlgIn")
        self.type(field, "Санкт", observed, "geo_header_query")
        self.click_option(field, "Санкт-Петербург", observed, "geo_header_choose_spb")
        self.wait(lambda d: self.js("return document.getElementById('cityName').textContent==='Санкт-Петербург'"))
        self.driver.refresh()
        self.wait(lambda d: self.js("return document.getElementById('f4')&&document.getElementById('f4').value==='Санкт-Петербург'"))
        observed["header_after_reload"] = self.visible("#cityName").text
        observed["default_field_after_reload"] = self.visible("#f4").get_attribute("value")
        _require(observed["header_after_reload"] == "Санкт-Петербург", "header_city_not_restored")


    def dashboard_cities(self, observed):
        self.viewport(False)
        self.load(DASH + "#cities")
        self.wait(lambda d: self.js("return !!(window.VSDash&&VSDash.state&&VSDash.state.screen==='cities')"))
        field = self.visible('#vdContent input[data-f="q"]')
        self.wait(lambda d: self.js("var e=document.querySelector('#vdContent input[data-f=q]');return !!(e&&e.__vsCity&&window.VsCity&&VsCity.count()>0)"))
        self.type(field, "Москва", observed, "dashboard_city_query")
        self.click_option(field, "Москва", observed, "dashboard_choose_moscow")
        self.wait(lambda d: self.js("var cells=[].slice.call(document.querySelectorAll('#vdContent tbody td[data-l=Город]'));return cells.length>0&&cells.every(function(x){return x.textContent.trim()==='Москва';})"))
        observed["matching_city_rows"] = self.js("return document.querySelectorAll('#vdContent tbody td[data-l=Город]').length")
        observed["dictionary_count"] = self.js("return VsCity.count()")
        observed["settings_panel_visible"] = bool(self.driver.find_elements(By.CSS_SELECTOR, '[data-vcs="1"]'))


    def dashboard_metro(self, observed):
        self.viewport(False)
        self.load(DASH + "#metro")
        self.wait(lambda d: self.js("return !!(window.VSDash&&VSDash.state&&VSDash.state.screen==='metro')"))
        city = self.visible('#vdContent select[data-f="city"]')
        Select(city).select_by_visible_text("Санкт-Петербург")
        self.wait(lambda d: self.js("var cells=[].slice.call(document.querySelectorAll('#vdContent tbody td[data-l=Город]'));return cells.length>0&&cells.every(function(x){return x.textContent.trim()==='Санкт-Петербург';})"))
        station = self.visible('#vdContent tbody td[data-l="Станция"]').text.strip()
        field = self.visible('#vdContent input[data-f="q"]')
        self.type(field, station, observed, "dashboard_station_query")
        field.send_keys(Keys.ENTER)
        self.wait(lambda d: self.js("var q=arguments[0],cells=[].slice.call(document.querySelectorAll('#vdContent tbody td[data-l=Станция]'));return cells.length>0&&cells.every(function(x){return x.textContent.trim().indexOf(q)>=0;});", station))
        observed["city_filter"] = "Санкт-Петербург"
        observed["station_query"] = station
        observed["station_rows"] = len(self.driver.find_elements(By.CSS_SELECTOR, '#vdContent tbody td[data-l="Станция"]'))

    def geo_mobile(self, observed):
        self.geo_page(mobile=True)
        observed["viewport"] = self.js("return {width:innerWidth,height:innerHeight}")
        self.click(self.visible("#f1"), observed, "geo_mobile_open_picker")
        self.visible('[role="dialog"][aria-label="Выбор города"]')
        field = self.visible('[role="dialog"][aria-label="Выбор города"] input[role="combobox"]')
        self.type(field, "Москва", observed, "geo_mobile_query")
        self.click_option(field, "Москва", observed, "geo_mobile_choose_moscow")
        self.wait(lambda d: self.js("return document.getElementById('f1').value==='Москва'"))
        observed["selected_value"] = self.visible("#f1").get_attribute("value")
        observed["viewport_after_selection"] = self.js("return {width:innerWidth,height:innerHeight}")
        _require(observed["viewport_after_selection"]["width"] == 390, "mobile_geo_viewport_not_390")
        observed["screenshot"] = self.screenshot("geo_mobile")


def run_checks(driver, base_url, repo_root, output_dir):
    """Run 13 final cases without source mutation or injected application data.

    The caller supplies fresh incognito Chrome and a loopback HTTP server. A failed
    case is retained in the report; independent cases continue. Raw browser logs,
    cookies, application storage values, HTTP headers and source are not exported.
    """
    review = Review(driver, base_url, repo_root, output_dir)
    review.report["scope"] = "final geography, dashboard, admin navigation, and metro functional review"
    review.report["methodology"] = {
        "cold_standalone_geography_first": True,
        "dictionary_injection": False,
        "mobile_viewport": {"width": 390, "height": 844, "method": "CDP device metrics", "assert_inner_width": True},
        "corrected_test_expectations": [
            "Wait for actual iframe body content, not only document.readyState.",
            "Require the requested hash when explicitly specified; allow a page's own default hash otherwise.",
            "Wait for an actual settlement result with a district; dictionary count need not grow when a part is already loaded.",
            "Use outer station query in the table predicate instead of callback arguments.",
            "Run mobile selection and reload independently of desktop selection.",
        ],
        "clicks": "Real WebDriver clicks; capture interception before any scroll-and-retry. No JavaScript click or event dispatch.",
        "limitations": [
            "Admin menu checks document navigation and loaded content; they do not exercise every action inside each section.",
            "Dictionary checks validate supplied data loading and behavior, not the real-world completeness or currentness of geography.",
            "Zero demonstration listings at a valid station are allowed.",
        ],
    }
    cases = [
        ("geo_cold_http_dictionary", review.cold_geo),
        ("geo_typo_alias_layout_search", review.geo_queries),
        ("geo_strict_selection_and_invalid_input", review.geo_strict),
        ("geo_lazy_settlement_districts", review.geo_settlements),
        ("geo_header_and_default_after_reload", review.geo_header),
        ("geo_mobile_city_picker_390", review.geo_mobile),
        ("admin_routes_document_readiness", review.admin_navigation),
        ("dashboard_city_suggestion_and_filter", review.dashboard_cities),
        ("dashboard_metro_city_and_station_filter", review.dashboard_metro),
        ("metro_desktop_select", review.metro_desktop_select),
        ("metro_desktop_reload", lambda observed: review.metro_reload(observed, "desktop")),
        ("metro_mobile_390_select", review.metro_mobile_select),
        ("metro_mobile_390_reload", lambda observed: review.metro_reload(observed, "mobile")),
    ]
    for name, fn in cases:
        review.case(name, fn)
    counts = Counter(row["status"] for row in review.report["cases"])
    review.report["summary"] = {k: counts.get(k, 0) for k in ("passed", "failed", "skipped")}
    review.report["finished_unix"] = int(time.time())
    review.report["success"] = not counts.get("failed") and not counts.get("skipped")
    review.checkpoint()
    return {"report": "browser_final_review.json", "summary": review.report["summary"],
            "success": review.report["success"], "screenshots": review.report["screenshots"]}


