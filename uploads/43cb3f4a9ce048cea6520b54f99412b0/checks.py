"""Read-only HTTP smoke checks for the imported VikSale demos.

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

from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException, TimeoutException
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
        self.report = {"schema": "vik-demo-browser-review/v1", "base_origin": self.origin,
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

    def type(self, element, value):
        element.click()
        element.send_keys(Keys.CONTROL, "a")
        element.send_keys(Keys.BACKSPACE)
        element.send_keys(value)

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
        file_name = "demo_" + name + ".png"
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
        (self.out / "browser_review.json").write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding="utf-8")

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

    def city_ready(self):
        self.wait(lambda d: self.js("return !!(window.VsCity&&VsCity.__real)"))
        return self.driver.execute_async_script("""var done=arguments[arguments.length-1],sent=false;
          function finish(ready){if(sent)return;sent=true;done({callback_completed:ready,
            count:window.VsCity?VsCity.count():0,has_demo_data:!!window.VS_CITY_DATA});}
          setTimeout(function(){finish(false);},9000);VsCity.ready(function(){finish(true);});""")

    def geo_page(self):
        if not self.geo_ready:
            raise CheckSkipped("standalone_dictionary_unavailable_in_cold_baseline")
        self.driver.set_window_size(1440, 1050)
        self.load(GEO)
        _require(self.city_ready()["count"] > 0, "standalone_dictionary_unavailable")

    def cold_geo(self, observed):
        # Exact loopback origin only; no dictionary/cache values are read or inserted.
        self.driver.execute_cdp_cmd("Storage.clearDataForOrigin", {"origin": self.origin, "storageTypes": "all"})
        observed["origin_storage_cleared"] = True
        self.driver.set_window_size(1440, 1050)
        self.load(GEO)
        self.visible("#cityBtn").click()
        field = self.visible("dialog.vs-city-dlg[open] #vsCityDlgIn")
        ready = self.city_ready()
        observed.update(ready)
        self.geo_ready = bool(ready["callback_completed"] and ready["count"] > 0)
        self.type(field, "Москва")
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
            self.type(field, query)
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
        self.type(field, "Москва")
        self.option(field, "Москва").click()
        self.wait(lambda d: self.js("return document.getElementById('f2id').value==='83567'"))
        observed["selected_id"] = self.js("return document.getElementById('f2id').value")
        field = self.visible("#f2")
        self.type(field, "Несуществующийгородтестzz")
        field.send_keys(Keys.TAB)
        self.wait(lambda d: self.js("return document.getElementById('f2').getAttribute('aria-invalid')==='true'"))
        observed["invalid_aria"] = self.js("return document.getElementById('f2').getAttribute('aria-invalid')")
        observed["hidden_id_cleared"] = self.js("return document.getElementById('f2id').value==='' ")
        _require(observed["hidden_id_cleared"], "strict_city_kept_stale_identifier")

    def geo_settlements(self, observed):
        self.geo_page()
        before = self.js("return VsCity.count()")
        field = self.visible("#f1")
        self.type(field, "Ивановка")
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
        self.visible("#cityBtn").click()
        field = self.visible("dialog.vs-city-dlg[open] #vsCityDlgIn")
        self.type(field, "Санкт")
        self.option(field, "Санкт-Петербург").click()
        self.wait(lambda d: self.js("return document.getElementById('cityName').textContent==='Санкт-Петербург'"))
        self.driver.refresh()
        self.wait(lambda d: self.js("return document.getElementById('f4')&&document.getElementById('f4').value==='Санкт-Петербург'"))
        observed["header_after_reload"] = self.visible("#cityName").text
        observed["default_field_after_reload"] = self.visible("#f4").get_attribute("value")
        _require(observed["header_after_reload"] == "Санкт-Петербург", "header_city_not_restored")

    def geo_mobile(self, observed):
        self.geo_page()
        self.driver.set_window_size(390, 844)
        self.visible("#f1").click()
        self.visible('[role="dialog"][aria-label="Выбор города"]')
        field = self.visible('[role="dialog"][aria-label="Выбор города"] input[role="combobox"]')
        self.type(field, "Москва")
        self.option(field, "Москва").click()
        self.wait(lambda d: self.js("return document.getElementById('f1').value==='Москва'"))
        observed["viewport_width"] = self.js("return innerWidth")
        observed["selected_value"] = self.visible("#f1").get_attribute("value")
        observed["screenshot"] = self.screenshot("geo_mobile")

    def admin_navigation(self, observed):
        self.driver.set_window_size(1440, 1050)
        source = (self.repo / ADMIN).read_text(encoding="utf-8-sig")
        match = re.search(r"\bconst\s+S\s*=\s*(\[.*?\]);", source, re.S)
        _require(match is not None, "admin_menu_source_format_changed")
        groups = json.loads(match.group(1))
        entries = [(group, label, href) for group, items in groups for label, href in items]
        self.load(ADMIN)
        self.wait(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#nav a")) == len(entries))
        _require(self.visible("#bots").is_displayed(), "initial_bot_index_missing")
        observed["initial_screenshot"] = self.screenshot("admin_index")
        observed["categories"] = [{"name": group, "entries": len(items)} for group, items in groups]
        observed["entries"] = []
        for index, (category, label, href) in enumerate(entries):
            row = {"category": category, "label": label, "path": href, "status": "running"}
            observed["entries"].append(row)
            try:
                self.driver.switch_to.default_content()
                self.driver.find_elements(By.CSS_SELECTOR, "#nav a")[index].click()
                self.wait(lambda d: self.visible("#ttl").text == label)
                if href == "#bots":
                    _require(self.visible("#bots").is_displayed(), "inline_bot_index_missing")
                else:
                    frame = self.visible("#fr")
                    expected = urlsplit(urljoin(self.url(ADMIN), quote(href, safe="/#")))
                    actual = urlsplit(frame.get_attribute("src"))
                    _require(unquote(actual.path) == unquote(expected.path) and unquote(actual.fragment) == unquote(expected.fragment), "iframe_route_mismatch")
                    _require("embed=1" in actual.query and "theme=" in actual.query, "iframe_embed_theme_query_missing")
                    external = self.driver.find_element(By.ID, "ext")
                    _require(external.get_attribute("target") == "_blank" and "noopener" in (external.get_attribute("rel") or ""), "external_link_attributes_missing")
                    self.driver.switch_to.frame(frame)
                    self.wait(lambda d: self.js("return document.readyState==='complete'&&decodeURI(location.pathname)===arguments[0]&&decodeURI(location.hash)===arguments[1]", unquote(expected.path), "#" + unquote(expected.fragment) if expected.fragment else ""), 18)
                    state = self.js("return {body_length:document.body?document.body.innerText.trim().length:0,http_error:document.title==='Error response',browser_error:location.protocol==='chrome-error:'}")
                    row.update(state)
                    _require(state["body_length"] > 20 and not state["http_error"] and not state["browser_error"], "iframe_content_missing_or_error_document")
                    row.update(self.resources())
                row["status"] = "passed"
            except Exception as exc:
                row.update(status="failed", reason=str(exc) if isinstance(exc, CheckFailure) else "iframe_navigation_failed", error_type=type(exc).__name__)
            finally:
                self.driver.switch_to.default_content()
                self.checkpoint()
        observed["entry_count"] = len(entries)
        observed["failed_count"] = sum(x["status"] != "passed" for x in observed["entries"])
        _require(observed["failed_count"] == 0, "one_or_more_admin_routes_failed")

    def dashboard_cities(self, observed):
        self.driver.set_window_size(1440, 1050)
        self.load(DASH + "#cities")
        self.wait(lambda d: self.js("return !!(window.VSDash&&VSDash.state&&VSDash.state.screen==='cities')"))
        field = self.visible('#vdContent input[data-f="q"]')
        self.wait(lambda d: self.js("var e=document.querySelector('#vdContent input[data-f=q]');return !!(e&&e.__vsCity&&window.VsCity&&VsCity.count()>0)"))
        self.type(field, "Москва")
        self.option(field, "Москва").click()
        self.wait(lambda d: self.js("var cells=[].slice.call(document.querySelectorAll('#vdContent tbody td[data-l=Город]'));return cells.length>0&&cells.every(function(x){return x.textContent.trim()==='Москва';})"))
        observed["matching_city_rows"] = self.js("return document.querySelectorAll('#vdContent tbody td[data-l=Город]').length")
        observed["dictionary_count"] = self.js("return VsCity.count()")
        observed["settings_panel_visible"] = bool(self.driver.find_elements(By.CSS_SELECTOR, '[data-vcs="1"]'))

    def dashboard_metro(self, observed):
        self.load(DASH + "#metro")
        self.wait(lambda d: self.js("return !!(window.VSDash&&VSDash.state&&VSDash.state.screen==='metro')"))
        city = self.visible('#vdContent select[data-f="city"]')
        Select(city).select_by_visible_text("Санкт-Петербург")
        self.wait(lambda d: self.js("var cells=[].slice.call(document.querySelectorAll('#vdContent tbody td[data-l=Город]'));return cells.length>0&&cells.every(function(x){return x.textContent.trim()==='Санкт-Петербург';})"))
        station = self.visible('#vdContent tbody td[data-l="Станция"]').text.strip()
        field = self.visible('#vdContent input[data-f="q"]')
        self.type(field, station)
        field.send_keys(Keys.ENTER)
        self.wait(lambda d: self.js("var q=arguments[0],cells=[].slice.call(document.querySelectorAll('#vdContent tbody td[data-l=Станция]'));return cells.length>0&&cells.every(function(x){return x.textContent.trim().indexOf(q)>=0;});", station))
        observed["city_filter"] = "Санкт-Петербург"
        observed["station_query"] = station
        observed["station_rows"] = len(self.driver.find_elements(By.CSS_SELECTOR, '#vdContent tbody td[data-l="Станция"]'))

    def metro_input(self):
        field = self.visible('input[data-fid="find:metro"]')
        self.wait(lambda d: self.js("var e=document.querySelector('input[data-fid=\"find:metro\"]');return !!(e&&e.__vsPk&&e.__vsPk.ready)"), 15)
        return field

    def metro_select(self, observed):
        self.driver.set_window_size(1440, 1050)
        self.load(FILTER)
        field = self.metro_input()
        meta = self.js("var a=document.querySelector('input[data-fid=\"find:metro\"]').__vsPk.items();return {count:a.length,devyatkino:a.some(function(x){return x.n==='Девяткино';}),shushary:a.some(function(x){return x.n==='Шушары';})}")
        observed.update(meta)
        _require(meta["devyatkino"] and meta["shushary"] and meta["count"] >= 70, "full_metro_dictionary_missing")
        self.type(field, "Девяткино")
        self.option(field, "Девяткино").click()
        self.wait(lambda d: self.js("return (VSF.S.f.metro||[]).indexOf(arguments[0])>=0", METRO_ID))
        self.metro_selected = True
        observed["selected_id"] = METRO_ID
        observed["url_has_selection"] = self.js("return (new URLSearchParams(location.search).get('metro')||'').split(',').indexOf(arguments[0])>=0", METRO_ID)
        observed["result_count"] = self.js("return VSF.total()")
        observed["screenshot"] = self.screenshot("metro_selected")
        _require(observed["url_has_selection"], "metro_selection_not_encoded_in_url")

    def metro_reload(self, observed):
        if not self.metro_selected:
            raise CheckSkipped("full_metro_selection_not_available")
        self.driver.refresh()
        self.metro_input()
        selected = self.js("return (VSF.S.f.metro||[]).slice()")
        observed["selected_after_reload"] = selected
        observed["url_has_selection"] = self.js("return (new URLSearchParams(location.search).get('metro')||'').split(',').indexOf(arguments[0])>=0", METRO_ID)
        observed["screenshot"] = self.screenshot("metro_after_reload")
        _require(METRO_ID in selected, "full_dictionary_metro_selection_lost_after_reload")

    def metro_mobile(self, observed):
        self.driver.set_window_size(390, 844)
        self.load(FILTER)
        self.visible('[data-fid="mfilters"]').click()
        field = self.metro_input()
        field.click()
        # VsSuggest creates a separate search field in the mobile picker.
        field = self.visible('[role="dialog"][aria-label="Метро"] input[role="combobox"]')
        self.type(field, "Девяткино")
        self.option(field, "Девяткино").click()
        self.wait(lambda d: self.js("return (VSF.S.f.metro||[]).indexOf(arguments[0])>=0", METRO_ID))
        observed["viewport_width"] = self.js("return innerWidth")
        observed["selected_id"] = METRO_ID
        observed["screenshot"] = self.screenshot("metro_mobile")


def run_checks(driver, base_url, repo_root, output_dir):
    """Run independent baseline cases; always write browser_review.json.

    Return a JSON-compatible summary. Individual failed assertions do not abort the
    suite. The caller should provide a fresh incognito Chrome window and serve the
    repository root at base_url. Do not reuse a live-site origin for this test.
    """
    review = Review(driver, base_url, repo_root, output_dir)
    cases = [
        ("geo_cold_http_dictionary", review.cold_geo),
        ("geo_typo_alias_layout_search", review.geo_queries),
        ("geo_strict_selection_and_invalid_input", review.geo_strict),
        ("geo_lazy_settlement_districts", review.geo_settlements),
        ("geo_header_and_default_after_reload", review.geo_header),
        ("geo_mobile_city_picker", review.geo_mobile),
        ("admin_all_menu_routes", review.admin_navigation),
        ("dashboard_city_suggestion_and_filter", review.dashboard_cities),
        ("dashboard_metro_city_and_station_filter", review.dashboard_metro),
        ("filter_full_metro_selection", review.metro_select),
        ("filter_full_metro_reload_persistence", review.metro_reload),
        ("filter_mobile_metro_picker", review.metro_mobile),
    ]
    for name, fn in cases:
        review.case(name, fn)
    counts = Counter(row["status"] for row in review.report["cases"])
    review.report["summary"] = {k: counts.get(k, 0) for k in ("passed", "failed", "skipped")}
    review.report["finished_unix"] = int(time.time())
    review.report["success"] = not counts.get("failed") and not counts.get("skipped")
    review.checkpoint()
    return {"report": "browser_review.json", "summary": review.report["summary"],
            "success": review.report["success"], "screenshots": review.report["screenshots"]}
