"""UI checks for the standalone VikSale checklist.

The caller owns the WebDriver. This module never creates a driver, publishes files,
follows administrative links, or reads cookies or unrelated storage keys.
"""
from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait


STORAGE_KEY = "viksale-admin-checklist-v1"


def run_checks(driver, url, output_dir, phase):
    """Return a concise report; raise AssertionError on failure after restoring state.

    Existing checklist storage is held only in memory and restored in ``finally``.
    Screenshots contain only a clean checklist and the synthetic test state.
    The function normally completes in well under two minutes per invocation.
    """
    started = time.monotonic()
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    phase_name = re.sub(r"[^A-Za-z0-9_-]+", "_", str(phase)).strip("_") or "check"
    report = {"phase": str(phase), "ok": False, "checks": {}, "screenshots": {}}
    previous_value = None
    captured_previous = False
    mobile_override = False
    original_rect = None
    error = None
    stage = "loading"
    last_action = "starting"
    isolation_active = False
    note_text = "Selenium test note.\nSecond line."
    wait = WebDriverWait(driver, 12, poll_frequency=0.1)

    def ensure(condition, description):
        if not condition:
            raise AssertionError(description)

    def ready():
        nonlocal last_action
        last_action = "wait for page initialization"
        wait.until(lambda d: d.execute_script(
            "return document.readyState === 'complete' && "
            "!!document.getElementById('search') && "
            "!document.querySelector('.tools').hidden;"
        ))

    def element(selector):
        return driver.find_element(By.CSS_SELECTOR, selector)

    def scroll_and_click(target):
        # The page intentionally uses smooth scrolling. Test clicks must wait
        # until the element is actually at its final, unobstructed position.
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});",
            target,
        )
        wait.until(lambda d: d.execute_script("""
            const el = arguments[0];
            const rect = el.getBoundingClientRect();
            if (!rect.width || !rect.height) return false;
            const x = rect.left + rect.width / 2;
            const y = rect.top + rect.height / 2;
            if (x < 0 || x >= innerWidth || y < 0 || y >= innerHeight) return false;
            const top = document.elementFromPoint(x, y);
            return top === el || (top !== null && el.contains(top));
        """, target))
        target.click()

    def click(selector):
        nonlocal last_action
        last_action = "click " + selector
        target = wait.until(lambda d: (
            d.find_element(By.CSS_SELECTOR, selector)
            if d.find_element(By.CSS_SELECTOR, selector).is_displayed()
            and d.find_element(By.CSS_SELECTOR, selector).is_enabled()
            else False
        ))
        scroll_and_click(target)

    def open_group(key):
        target = element('details.checklist-group[data-group="' + key + '"]')
        if not target.get_attribute("open"):
            click('details.checklist-group[data-group="' + key + '"] > summary')

    def count_visible_rows():
        return driver.execute_script(
            "return Array.from(document.querySelectorAll('.checklist-item'))"
            ".filter(el => !el.hidden).length;"
        )

    def set_search(value):
        nonlocal last_action
        last_action = "enter synthetic search query"
        target = element("#search")
        scroll_and_click(target)
        target.send_keys(Keys.CONTROL, "a")
        target.send_keys(Keys.BACKSPACE)
        if value:
            target.send_keys(value)

    def set_filter(value):
        nonlocal last_action
        last_action = "select status filter " + value
        radio = element('input[name="status-filter"][value="' + value + '"]')
        label = radio.find_element(By.XPATH, "..")
        scroll_and_click(label)

    def full_screenshot(path):
        # The Chromium CDP fallback is not needed for functionality, only for a
        # complete visual record. No content is sent to an external service.
        try:
            metrics = driver.execute_cdp_cmd("Page.getLayoutMetrics", {})
            size = metrics.get("cssContentSize", metrics["contentSize"])
            data = driver.execute_cdp_cmd("Page.captureScreenshot", {
                "format": "png",
                "fromSurface": True,
                "captureBeyondViewport": True,
                "clip": {"x": 0, "y": 0, "width": size["width"],
                         "height": min(size["height"], 16000), "scale": 1},
            })
            path.write_bytes(base64.b64decode(data["data"]))
        except Exception:
            ensure(driver.save_screenshot(str(path)), "Screenshot could not be saved")

    try:
        original_rect = driver.get_window_rect()
        driver.set_window_size(1440, 1100)
        driver.get(url)
        ready()
        previous_value = driver.execute_script(
            "return window.localStorage.getItem(arguments[0]);", STORAGE_KEY
        )
        captured_previous = True
        driver.execute_script("window.localStorage.removeItem(arguments[0]);", STORAGE_KEY)
        driver.refresh()
        ready()
        isolation_active = True

        stage = "structure and initial state"
        counts = driver.execute_script("""
            const rows = [...document.querySelectorAll('.checklist-item')];
            const links = [...document.querySelectorAll('a.item-link')];
            return {
                groups: document.querySelectorAll('details.checklist-group').length,
                rows: rows.length,
                keys: new Set(rows.map(el => el.dataset.key)).size,
                links: links.length,
                urls: new Set(links.map(el => el.href)).size,
                checkboxes: document.querySelectorAll('input[data-check]').length,
                checked: document.querySelectorAll('input[data-check]:checked').length,
                notes: document.querySelectorAll('textarea[data-note]').length,
                nonemptyNotes: [...document.querySelectorAll('textarea[data-note]')]
                    .filter(el => el.value !== '').length,
                safeLinks: links.every(el => el.target === '_blank' &&
                    el.relList.contains('noopener') && el.relList.contains('noreferrer'))
            };
        """)
        ensure(counts["groups"] == 13, "Expected 13 groups")
        ensure(all(counts[name] == 126 for name in ("rows", "keys", "links", "checkboxes", "notes")),
               "Expected 126 rows, unique keys, links, checkboxes and note fields")
        ensure(counts["urls"] == 125 and counts["safeLinks"], "Link structure differs")
        ensure(counts["checked"] == 0 and counts["nonemptyNotes"] == 0,
               "Fresh checklist must have no checked items or notes")
        ensure(element("#checked-count").text == "0", "Initial progress must be zero")
        report["checks"]["structure"] = {"groups": 13, "items": 126, "unique_urls": 125}
        report["checks"]["initial_empty"] = True

        stage = "checkbox, note and reload persistence"
        open_group("main")
        click("#check-today")
        click("#note-toggle-today")
        click("#note-today")
        element("#note-today").send_keys(note_text)
        wait.until(lambda d: d.execute_script("""
            const raw = localStorage.getItem(arguments[0]);
            if (!raw) return false;
            const p = JSON.parse(raw);
            return p.items.today.checked === true && p.items.today.note === arguments[1];
        """, STORAGE_KEY, note_text))
        driver.refresh()
        ready()
        ensure(element("#check-today").is_selected(), "Checkbox did not survive reload")
        ensure(driver.execute_script("return document.getElementById('note-today').value === arguments[0];", note_text),
               "Synthetic note did not survive reload")
        ensure(element("#checked-count").text == "1", "Progress should count one checked item")
        report["checks"]["checkbox_note_reload"] = True

        stage = "search by group, title and URL"
        set_search("Финансы")
        wait.until(lambda d: count_visible_rows() == 22)
        ensure(element('details[data-group="finance"]').get_attribute("open") is not None,
               "Search should reveal the matching group")
        set_search("ПЛАТЕЖНЫЕ")
        wait.until(lambda d: count_visible_rows() == 1)
        ensure(not element('[data-key="paysys"]').get_attribute("hidden"),
               "Case and yo-normalized title search should find payment systems")
        set_search("?s=map")
        wait.until(lambda d: count_visible_rows() == 2)
        set_search("selenium_no_such_item_983741")
        wait.until(lambda d: count_visible_rows() == 0)
        ensure(element("#empty-state").is_displayed(), "Empty search result should be shown")
        click("#clear-search")
        wait.until(lambda d: count_visible_rows() == 126)
        report["checks"]["search_group_title_url_empty"] = True

        stage = "status filters"
        set_filter("remaining")
        wait.until(lambda d: count_visible_rows() == 125)
        ensure(element('[data-key="today"]').get_attribute("hidden") is not None,
               "Remaining filter should hide checked rows")
        set_filter("checked")
        wait.until(lambda d: count_visible_rows() == 1)
        ensure(element('[data-key="today"]').is_displayed(), "Checked filter should reveal the checked row")
        set_filter("all")
        wait.until(lambda d: count_visible_rows() == 126)
        report["checks"]["status_filters"] = True

        stage = "independent items with the same URL"
        open_group("system")
        ensure(element('[data-key="proposal"] a.item-link').get_attribute("href") ==
               element('[data-key="map"] a.item-link').get_attribute("href"),
               "Expected shared URL for proposal and map")
        click("#check-proposal")
        ensure(element("#check-proposal").is_selected() and not element("#check-map").is_selected(),
               "Checking proposal must not check map")
        click("#note-toggle-proposal")
        click("#note-proposal")
        element("#note-proposal").send_keys("Independent synthetic note.")
        ensure(driver.execute_script("return document.getElementById('note-map').value === '';"),
               "Proposal note must not populate map note")
        click("#check-map")
        click("#check-proposal")
        ensure(not element("#check-proposal").is_selected() and element("#check-map").is_selected(),
               "Unchecking proposal must not uncheck map")
        driver.refresh()
        ready()
        ensure(not element("#check-proposal").is_selected() and element("#check-map").is_selected(),
               "Independent checkbox state must survive reload")
        ensure(driver.execute_script("""
            return document.getElementById('note-proposal').value === 'Independent synthetic note.'
                && document.getElementById('note-map').value === '';
        """), "Independent note state must survive reload")
        report["checks"]["duplicate_url_independence"] = True

        stage = "reset and clean screenshots"
        click("#reset-progress")
        wait.until(lambda d: d.switch_to.alert)
        driver.switch_to.alert.accept()
        wait.until(lambda d: d.find_element(By.ID, "checked-count").text == "0")
        ensure(driver.execute_script("""
            return [...document.querySelectorAll('textarea[data-note]')].every(el => el.value === '')
                && localStorage.getItem(arguments[0]) === null;
        """, STORAGE_KEY), "Reset must clear notes and only the checklist storage entry")
        click("#collapse-all")
        open_group("main")
        driver.execute_script("window.scrollTo({top: 0, left: 0, behavior: 'instant'});")
        desktop_path = output / (phase_name + "-desktop.png")
        full_screenshot(desktop_path)
        report["screenshots"]["desktop"] = str(desktop_path)
        report["checks"]["reset"] = True

        stage = "mobile 390px viewport"
        driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {
            "width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True,
        })
        mobile_override = True
        driver.execute_script("window.scrollTo({top: 0, left: 0, behavior: 'instant'});")
        dimensions = driver.execute_script("""
            return {
                width: window.innerWidth,
                clientWidth: document.documentElement.clientWidth,
                scrollWidth: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth)
            };
        """)
        ensure(dimensions["width"] == 390, "Mobile viewport must be exactly 390px wide")
        ensure(dimensions["scrollWidth"] <= dimensions["clientWidth"] + 1,
               "Mobile layout has horizontal overflow")
        # Check controls after reflow, not just the document dimensions.
        ensure(driver.execute_script("""
            return ['search', 'check-today', 'note-toggle-today'].every(id => {
                const r = document.getElementById(id).getBoundingClientRect();
                return r.width > 0 && r.left >= -1 && r.right <= innerWidth + 1;
            });
        """), "Mobile controls must remain within the viewport")
        mobile_path = output / (phase_name + "-mobile.png")
        full_screenshot(mobile_path)
        report["screenshots"]["mobile"] = str(mobile_path)
        report["checks"]["mobile_390_no_overflow"] = True

    except Exception as exc:
        # Avoid including WebDriver dumps or any accidentally exposed note text.
        detail = str(exc) if isinstance(exc, AssertionError) else type(exc).__name__
        error = AssertionError(f"Checklist checks failed at {stage}: {detail}")
        report["failure"] = {"stage": stage, "last_action": last_action,
                             "kind": type(exc).__name__, "detail": detail}
        if isolation_active:
            try:
                failure_path = output / (phase_name + "-failure.png")
                if driver.save_screenshot(str(failure_path)):
                    report["screenshots"]["failure"] = str(failure_path)
            except Exception:
                pass
    finally:
        cleanup_errors = []
        if mobile_override:
            try:
                driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})
            except Exception:
                cleanup_errors.append("mobile viewport restoration")
        if original_rect:
            try:
                driver.set_window_rect(**original_rect)
            except Exception:
                cleanup_errors.append("window size restoration")
        if captured_previous:
            try:
                # Let this page's 250ms save debounce finish before restoring the
                # previous value. Only this one storage entry is ever touched.
                driver.execute_async_script("const done = arguments[arguments.length - 1]; setTimeout(done, 400);")
                driver.execute_script("""
                    if (arguments[1] === null) localStorage.removeItem(arguments[0]);
                    else localStorage.setItem(arguments[0], arguments[1]);
                """, STORAGE_KEY, previous_value)
                driver.refresh()
                ready()
                restored = driver.execute_script("""
                    return localStorage.getItem(arguments[0]) === arguments[1];
                """, STORAGE_KEY, previous_value)
                ensure(restored, "Previous checklist storage value was not restored")
                report["storage_restored"] = True
            except Exception:
                report["storage_restored"] = False
                cleanup_errors.append("checklist storage restoration")
        if cleanup_errors:
            cleanup_detail = ", ".join(cleanup_errors)
            error = AssertionError((str(error) + "; " if error else "") + "Cleanup failed: " + cleanup_detail)
    report["elapsed_seconds"] = round(time.monotonic() - started, 2)
    if error is not None:
        try:
            (output / (phase_name + "-checks-failure.json")).write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception:
            pass
        raise error
    report["ok"] = True
    return report
