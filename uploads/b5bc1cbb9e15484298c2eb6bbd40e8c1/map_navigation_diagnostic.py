"""Read-only routing probe for the original map and direct mod_overview URL.

Caller supplies an already authenticated owner WebDriver. No form values,
cookies, storage, page text, response payloads or screenshots are collected.
The result describes navigation only; it never accepts a destination module.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait


BASE = "https://cc131013.tw1.ru"
MAP_URL = BASE + "/admin2/?s=map"
DIRECT_URL = BASE + "/admin2/?s=mod_overview"
SAFE_PATHS = {"/", "/admin", "/admin/", "/admin/index.php", "/admin/login.php",
              "/admin2", "/admin2/", "/admin2/index.php", "/admin2/login.php"}
SAFE_KEYS = {"map", "today", "mod_overview", "complaints", "lexicon", "avatars",
             "modbots", "plates", "connect", "mediaguard", "pagecats", "adclicks"}
SAFE_LEGACY = {"moderation", "moderation_text", "moderation_images", "moderation_cron",
               "moderation_plate", "settings", "image_settings", "sms_settings"}


def safe_route(url):
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    filtered = {}
    for name, allowed in (("s", SAFE_KEYS), ("page", SAFE_LEGACY)):
        values = query.get(name)
        if values:
            filtered[name] = values[0] if len(values) == 1 and values[0] in allowed else "<other>"
    return {"same_origin": parsed.scheme == "https" and parsed.netloc == "cc131013.tw1.ru",
            "path": parsed.path if parsed.path in SAFE_PATHS else "<other>", "query": filtered}


def structural_state(driver):
    result = driver.execute_script("""
        const r=document.querySelector('[data-vd-root]');
        const c=document.getElementById('vdContent');
        const h=document.querySelector('#vdTop h1');
        return {
            ready_complete: document.readyState==='complete',
            root_present: !!r, content_present: !!c,
            content_has_elements: !!(c && c.childElementCount),
            owner_without_view_as: !!(r && r.dataset.role==='owner' && !r.dataset.viewas),
            map_tables_present: document.querySelectorAll('#vdContent table.vd-table').length===2,
            active_map: !!document.querySelector('#vdSide [data-key="map"][aria-current="page"]'),
            active_mod_overview: !!document.querySelector('#vdSide [data-key="mod_overview"][aria-current="page"]'),
            active_complaints: !!document.querySelector('#vdSide [data-key="complaints"][aria-current="page"]'),
            heading_mod_overview: !!(h && h.textContent.trim()==='Обзор модерации'),
            heading_complaints: !!(h && h.textContent.trim()==='Жалобы'),
            module_disabled_notice: !!document.querySelector('#vdContent [data-module-disabled]'),
            error_notice: !!document.querySelector('#vdContent .vd-note--bad'),
            info_notice: !!document.querySelector('#vdContent .vd-note--info'),
            password_input_present: !!document.querySelector('input[type="password"]'),
            modal_present: !!document.querySelector('[aria-modal="true"]')
        };
    """)
    result["route"] = safe_route(driver.current_url)
    return result


def run_map_navigation_diagnostic(driver, output_dir):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    wait = WebDriverWait(driver, 8, poll_frequency=0.1)
    original_rect = driver.get_window_rect()
    report = {"schema": "viksale-map-routing-probe/v1", "completed": False,
              "scope": "Observed navigation only; no destination module acceptance",
              "module_acceptance": False, "probes": {}, "javascript_errors": 0}

    def errors():
        entries = driver.get_log("browser")
        report["javascript_errors"] += sum(
            e.get("level") == "SEVERE" and e.get("source") == "javascript" for e in entries)

    def ready_map():
        wait.until(lambda d: d.execute_script("""
            const r=document.querySelector('[data-vd-root]');
            return document.readyState==='complete' && r && r.dataset.role==='owner' &&
                !r.dataset.viewas && new URLSearchParams(location.search).get('s')==='map' &&
                document.querySelectorAll('#vdContent table.vd-table').length===2;
        """))

    def settled_destination():
        previous = {"signature": None, "since": 0}
        def check(d):
            current = structural_state(d)
            route = current["route"]
            usable = current["ready_complete"] and route["query"].get("s") != "map" and (
                current["content_has_elements"] or route["path"].endswith("login.php"))
            signature = json.dumps(current, sort_keys=True)
            if signature != previous["signature"]:
                previous.update(signature=signature, since=time.monotonic())
                return False
            return current if usable and time.monotonic() - previous["since"] >= 0.3 else False
        return wait.until(check)

    def record_probe(name, action):
        item = {"substage": "start", "module_acceptance": False}
        report["probes"][name] = item
        try:
            action(item)
            item["substage"] = "destination_settle"
            item["observed"] = settled_destination()
            route = item["observed"]["route"]
            item["route_is_mod_overview"] = route["same_origin"] and route["path"].rstrip("/") == "/admin2" and route["query"].get("s") == "mod_overview"
            item["route_is_complaints"] = route["same_origin"] and route["path"].rstrip("/") == "/admin2" and route["query"].get("s") == "complaints"
            item["substage"] = "observed"
        except Exception as exc:
            item["error_type"] = type(exc).__name__
            try:
                item["observed"] = structural_state(driver)
            except Exception as state_exc:
                item["state_error_type"] = type(state_exc).__name__
        errors()

    def original_map_click(item):
        item["substage"] = "open_original_map"
        driver.get(MAP_URL)
        ready_map()
        rows = driver.find_elements(By.CSS_SELECTOR, "#vdContent table.vd-table")[0].find_elements(By.CSS_SELECTOR, "tbody tr")
        matches = [r for r in rows if r.find_elements(By.CSS_SELECTOR, "td")[0].text.strip() == "Модерация → Обзор"]
        if len(matches) != 1:
            raise AssertionError("unique_static_map_row")
        buttons = matches[0].find_elements(By.CSS_SELECTOR, "button")
        if len(buttons) != 1:
            raise AssertionError("single_navigation_button")
        item["before"] = structural_state(driver)
        item["substage"] = "scroll_hit_target"
        button = buttons[0]
        driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});", button)
        wait.until(lambda d: d.execute_script("""
            const e=arguments[0], r=e.getBoundingClientRect(), x=r.left+r.width/2, y=r.top+r.height/2;
            if (!r.width || !r.height || x<0 || y<0 || x>=innerWidth || y>=innerHeight) return false;
            const top=document.elementFromPoint(x,y);
            return top===e || !!(top && e.contains(top));
        """, button))
        item["substage"] = "native_click"
        button.click()
        item["native_click_sent"] = True

    def direct_open(item):
        item["substage"] = "direct_get"
        driver.get(DIRECT_URL)
        item["direct_get_sent"] = True

    try:
        driver.get_log("browser")
        driver.set_window_size(1440, 1050)
        record_probe("original_map_mod_overview", original_map_click)
        record_probe("direct_mod_overview", direct_open)
        report["completed"] = True
    finally:
        try:
            driver.get(MAP_URL)
            ready_map()
            report["returned_to_map"] = True
        except Exception as exc:
            report["return_error_type"] = type(exc).__name__
        try:
            errors()
            driver.set_window_rect(**original_rect)
        finally:
            report["elapsed_seconds"] = round(time.monotonic() - started, 2)
            (out / "map_navigation_diagnostic.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
