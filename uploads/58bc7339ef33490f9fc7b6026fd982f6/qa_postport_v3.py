"""Paired exact-HTML browser QA; no DB, launcher or site-file operations.

One fresh incognito browser, ordinary visible controls only. Mock buyer actions
change only this isolated demo state. Existing owner storage is never read.
The reviewed baseline module is imported for its pinned source/PNG helpers;
its main/observation routines are not run.
"""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import importlib.util
import json
import logging
import os
import re
import socket
import subprocess
import sys
import time
from urllib.parse import quote, unquote, urlsplit

JOB_ID = "8f05be5f5ef242b78680ce84ffb08c55"
STREAM = "stream_224b355297"
CANONICAL = "https://viksale-review-cc131013.tw1.ru"
SHOP_ENTRY = "https://viksale-shop-review-cc131013.tw1.ru/shop/"
ROOT_LABEL = "ЛК ВикСейл — для Виктора (GPT)"
PREFIX = "/__local_source/"
LOGIN_REL = "00_Демо-маршрутизатор (НЕ ставить на сайт)/Вход.html"
ADMIN_REL = "55_Интернет-магазин ВикСейл/2_Демо/Демо_Админка_Магазин.html"
EXTRA_SOURCE_PINS = [
    [LOGIN_REL, 106421, "65a3a5135c8b919478bc3a9f3683c19b924a8f64045478554ebb4f0936a6fdbd"],
    [ADMIN_REL, 242659, "895500cfe9de15106ea300a0298acd820a9fd4f3909f283741fcb224037b91dd"],
]
EXPECTED_MANIFEST_SHA256 = "7afb34611e6ff643c22ffd6a72cf817db72eaaedc00f580c4a4b3cfeaf3ebec2"
HOSTED_PAGE_PINS = {'44_Главная — варианты дизайна/Вариант_1_Витрина/index.html': [83486, '5c69c90802c5dfc6233c2c34e235ee17d03fa347441b5da5b6a5dc2f703b0bae'], '55_Интернет-магазин ВикСейл/2_Демо/Демо_Магазин.html': [957303, 'edf64e1cf007c043f9428d3beec70e6f0ac133fd1eb445dcce8901e9d95d9009'], '72_Путешествия/2_Демо/Демо_Путешествия.html': [3809, 'ac59c48b47e6eaec44de3fcf26ee05adaca97234df94f9017a8931f62e19194a'], '00_Демо-маршрутизатор (НЕ ставить на сайт)/Вход.html': [106421, '65a3a5135c8b919478bc3a9f3683c19b924a8f64045478554ebb4f0936a6fdbd'], '55_Интернет-магазин ВикСейл/2_Демо/Демо_Админка_Магазин.html': [243147, '38a99f22dcb8a1e4302f417df9c15efdc965ef764bb4fc81019f86eb7a311af7']}
INPUT_PINS = {
    "profile_diagnostic.py": [17254, "5157b20169a74fc7d6a93b86fd01784d520e20b666bb5250fcf7d5c85d82b501"],
    "singleton_preflight.py": [13961, "6dedf68d992db856682363563133b9744da2a4b2d81e7b6f9479239e1d094905"],
    "qa_reference_base.py": [28744, "2e721143b3b9cc3fbb9d686d5f5ce80fb1cb2280824b12ba907c44223b25e082"],
}
VIEWPORTS = [("DESKTOP", 1365, 1000, False), ("MOBILE", 390, 844, True)]
PNG_TOTAL_LIMIT = 60 * 1024 * 1024
BASE = None
LAST_READINESS = None


class Stop(Exception):
    pass


def need(condition, code):
    if not condition:
        raise Stop(code)


def utc():
    return datetime.now(timezone.utc).isoformat()


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    need(spec is not None and spec.loader is not None, "INPUT_MODULE_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def checked_sources():
    original = BASE.source_pins()
    extra = []
    for relative, size, wanted in EXTRA_SOURCE_PINS:
        path = BASE.SOURCE_ROOT / relative
        before = BASE.plain_file(path)
        need(before.st_size == size, "EXTRA_SOURCE_SIZE")
        body = path.read_bytes()
        after = BASE.plain_file(path)
        need((before.st_ino, before.st_size, before.st_mtime_ns) ==
             (after.st_ino, after.st_size, after.st_mtime_ns), "EXTRA_SOURCE_RACE")
        need(hashlib.sha256(body).hexdigest() == wanted, "EXTRA_SOURCE_SHA")
        extra.append({"path": relative, "bytes": size, "sha256": wanted})
    return original + extra


def source_url(relative, suffix="?theme=dark"):
    return (BASE.SOURCE_ROOT / relative).as_uri() + suffix


def hosted_url(relative, suffix="?theme=dark"):
    return CANONICAL + PREFIX + quote(ROOT_LABEL + "/" + relative, safe="/") + suffix


def is_page(url, kind, relative):
    parsed = urlsplit(url)
    if kind == "SOURCE":
        return BASE.exact_local_url(url, relative)
    return (parsed.scheme == "https" and parsed.netloc == urlsplit(CANONICAL).netloc
            and unquote(parsed.path) == PREFIX + ROOT_LABEL + "/" + relative)


def bound_graph(driver, kind):
    need(len(driver.window_handles) == 1, "UNEXPECTED_BROWSER_WINDOW")
    parsed = urlsplit(driver.current_url)
    if kind == "SOURCE":
        prefix = unquote(urlsplit(BASE.SOURCE_ROOT.as_uri()).path).rstrip("/") + "/"
        need(parsed.scheme == "file" and not parsed.netloc and unquote(parsed.path).startswith(prefix),
             "SOURCE_LEFT_EXACT_GRAPH")
    else:
        need(parsed.scheme == "https" and parsed.netloc == urlsplit(CANONICAL).netloc
             and unquote(parsed.path).startswith(PREFIX + ROOT_LABEL + "/"), "HOST_LEFT_CANONICAL_GRAPH")
    need(not driver.find_elements("id", "main-frame-error")
         and not driver.find_elements("id", "privacy-error"), "BROWSER_ERROR_NO_BYPASS")


def set_network(driver, kind):
    blocked = ["http://*", "ws://*", "wss://*"]
    if kind == "SOURCE":
        blocked.append("https://*")
    else:
        # The pinned client mocks intercept these URLs before networking. A
        # missing mock must not turn a QA click into a real API/payment action.
        blocked += ["*/api/*", "*/api.php*", "*/pay/*", "*/payment/*"]
    driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": blocked})


def viewport(driver, item):
    label, width, height, mobile = item
    driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {
        "width": width, "height": height, "deviceScaleFactor": 1, "mobile": mobile})
    driver.execute_cdp_cmd("Emulation.setTouchEmulationEnabled", {"enabled": mobile})
    return label, width, height


def wait_ready(driver, kind, landmark="body", timeout=12):
    global LAST_READINESS
    deadline = time.monotonic() + timeout
    previous = None
    stable = 0
    last = None
    while time.monotonic() < deadline:
        bound_graph(driver, kind)
        last = driver.execute_script("""
          const e=document.querySelector(arguments[0]),b=document.body,h=document.documentElement;
          const visible=!!(b&&getComputedStyle(b).visibility!=='hidden'&&getComputedStyle(b).display!=='none');
          const r=e?e.getBoundingClientRect():null;
          const images=Array.from(document.images).filter(i=>{const x=i.getBoundingClientRect();return x.bottom>0&&x.top<innerHeight*1.5;});
          return {ready:document.readyState,boot:h.classList.contains('vsdr-boot'),visible,
            landmark:!!e,fonts:!document.fonts||document.fonts.status==='loaded',
            images_ready:images.every(i=>i.complete),rect:r?[Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)]:null,
            viewport:[innerWidth,innerHeight],height:h.scrollHeight};
        """, landmark)
        LAST_READINESS = {"kind": kind, "url": driver.current_url, "landmark_selector": landmark, "observation": last}
        signature = (last.get("rect"), last.get("viewport"), last.get("height"))
        ready = (last.get("ready") == "complete" and not last.get("boot") and last.get("visible")
                 and last.get("landmark") and last.get("rect")
                 and last["rect"][2] > 0 and last["rect"][3] > 0)
        # Animation, lazy images, font status and scrollHeight are evidence, not readiness gates.
        stable = stable + 1 if ready else 0
        previous = signature
        if ready and stable >= 2:
            return last
        time.sleep(0.2)
    raise Stop("PAGE_READINESS_OR_BOOT_TIMEOUT")


def visible(driver, selector):
    return [element for element in driver.find_elements("css selector", selector)
            if element.is_displayed() and element.is_enabled()]


def click(driver, kind, selector, report, timeout=6):
    deadline = time.monotonic() + timeout
    elements = []
    while time.monotonic() < deadline:
        bound_graph(driver, kind)
        elements = visible(driver, selector)
        if elements:
            break
        time.sleep(0.1)
    need(elements, "VISIBLE_CONTROL_ABSENT:" + selector)
    # Native WebDriver click only: no JS click or synthetic DOM events.
    label = elements[0].text[:160]
    elements[0].click()
    report["actions"].append({"kind": kind, "action": "native_click", "selector": selector, "label": label})
    time.sleep(0.18)
    bound_graph(driver, kind)


def fill(driver, kind, selector, value, report):
    bound_graph(driver, kind)
    elements = visible(driver, selector)
    need(len(elements) == 1, "INPUT_NOT_UNIQUE_OR_VISIBLE:" + selector)
    need(elements[0].get_attribute("type") != "password", "UNEXPECTED_PASSWORD_FIELD")
    from selenium.webdriver.common.keys import Keys
    elements[0].send_keys(Keys.CONTROL, "a")
    elements[0].send_keys(Keys.BACKSPACE)
    elements[0].send_keys(value)
    elements[0].send_keys(Keys.TAB)
    # Values are fixed synthetic test inputs and need not be repeated in output.
    report["actions"].append({"kind": kind, "action": "native_input", "selector": selector, "synthetic": True})


def tick(driver, kind, selector, report):
    elements = visible(driver, selector)
    need(len(elements) == 1, "CHECKBOX_NOT_UNIQUE_OR_VISIBLE:" + selector)
    if not elements[0].is_selected():
        click(driver, kind, selector, report)


def page_details(driver):
    return driver.execute_script("""
      const visible=e=>!!(e&&e.getClientRects().length&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden');
      const body=document.body,main=document.querySelector('#vssMain,#vtr,main')||body;
      return {url:location.href,body_text:(body?.innerText||'').slice(0,20000),
        main_text:(main?.innerText||'').slice(0,16000),body_text_truncated:(body?.innerText||'').length>20000,
        cards:Array.from(document.querySelectorAll('article.vss-card[data-pc]')).slice(0,80).map(e=>({id:e.getAttribute('data-pc'),text:e.innerText})),
        cart_lines:Array.from(document.querySelectorAll('.vss-li[data-pc]')).slice(0,20).map(e=>({id:e.getAttribute('data-pc'),text:e.innerText})),
        quantity:Array.from(document.querySelectorAll('[data-step]')).slice(0,40).map(e=>({id:e.getAttribute('data-step'),text:e.innerText})),
        selected_options:Array.from(document.querySelectorAll('input[data-chg=pay]:checked,input[data-chg=dlv]:checked')).map(e=>({kind:e.getAttribute('data-chg'),value:e.value})),
        links:Array.from(document.querySelectorAll('a[href]')).filter(visible).slice(0,320).map(e=>({text:e.innerText.slice(0,180),href:e.getAttribute('href'),resolved:e.href})),
        controls:Array.from(document.querySelectorAll('button,input,select')).filter(visible).slice(0,100).map(e=>({tag:e.tagName,type:e.type||null,id:e.id||null,action:e.getAttribute('data-act'),label:(e.innerText||e.getAttribute('aria-label')||'').slice(0,100),disabled:e.disabled===true})),
        image_states:Array.from(document.images).slice(0,400).map(i=>({src:i.getAttribute('src')?.startsWith('data:')?'data:length='+i.getAttribute('src').length:i.getAttribute('src'),complete:i.complete,width:i.naturalWidth,height:i.naturalHeight})),
        mock_shop_present:!!window.VSS_DEMO,mock_enter_present:!!window.VSEnterDemo};
    """)


def snapshot(driver, output, report, kind, label, size, landmark="body"):
    readiness = wait_ready(driver, kind, landmark)
    shot = BASE.capture(driver, output, label, size[0], size[1], kind == "SOURCE")
    shot["readiness"] = readiness
    shot["details"] = page_details(driver)
    report["screenshots"].append(shot)
    need(sum(item["bytes"] for item in report["screenshots"]) <= PNG_TOTAL_LIMIT, "PNG_TOTAL_BUDGET")
    return shot


def verify_hosted_page(driver, relative, report):
    need(is_page(driver.current_url, "HOST", relative), "HOSTED_PAGE_ROUTE")
    result = driver.execute_async_script("""
      const done=arguments[arguments.length-1];
      fetch(location.href.split('#')[0],{method:'GET',credentials:'omit',cache:'no-store',redirect:'error'})
      .then(async r=>{const b=await r.arrayBuffer();const h=await crypto.subtle.digest('SHA-256',b);
        done({status:r.status,bytes:b.byteLength,sha256:Array.from(new Uint8Array(h)).map(x=>x.toString(16).padStart(2,'0')).join('')});})
      .catch(e=>done({error_class:e.name}));
    """)
    pin = HOSTED_PAGE_PINS[relative]
    need(result.get("status") == 200 and result.get("bytes") == pin[0]
         and result.get("sha256") == pin[1], "HOSTED_PAGE_BYTE_PIN")
    report["hosted_page_pins"].append({"path": relative, **result})


def navigate(driver, kind, relative, suffix="?theme=dark"):
    driver.get(source_url(relative, suffix) if kind == "SOURCE" else hosted_url(relative, suffix))
    need(is_page(driver.current_url, kind, relative), "EXACT_PAGE_NAVIGATION")
    bound_graph(driver, kind)


def strip_link(driver, kind, selector, expected, report):
    click(driver, kind, selector, report)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline and not is_page(driver.current_url, kind, expected):
        time.sleep(0.1)
    need(is_page(driver.current_url, kind, expected), "STRIP_DESTINATION_MISMATCH")


def baselines(driver, output, report, kind):
    set_network(driver, kind)
    for item in VIEWPORTS:
        label, width, height = viewport(driver, item)
        navigate(driver, kind, BASE.BOARD_REL)
        if kind == "HOST":
            verify_hosted_page(driver, BASE.BOARD_REL, report)
        snapshot(driver, output, report, kind, kind + "_BOARD_" + label, (width, height), "#shelf")
        strip_link(driver, kind, "a.sl.sl1", BASE.SHOP_REL, report)
        if kind == "HOST":
            verify_hosted_page(driver, BASE.SHOP_REL, report)
        snapshot(driver, output, report, kind, kind + "_SHOP_" + label, (width, height), "#vssMain article.vss-card[data-pc]")
        navigate(driver, kind, BASE.BOARD_REL)
        wait_ready(driver, kind, "a.tvba")
        strip_link(driver, kind, "a.tvba", BASE.TRAVEL_REL, report)
        if kind == "HOST":
            verify_hosted_page(driver, BASE.TRAVEL_REL, report)
        snapshot(driver, output, report, kind, kind + "_TRAVEL_" + label, (width, height), "#vtr")
    if kind == "HOST":
        driver.get(SHOP_ENTRY)
        need(is_page(driver.current_url, "HOST", BASE.SHOP_REL), "SHOP_ENTRY_NOT_SAME_ORIGIN")
        report["shop_alias"] = {"input": SHOP_ENTRY, "actual": driver.current_url,
                                "canonical_origin": True, "status": "OBSERVED"}


def wait_quantity(driver, kind, product, wanted):
    deadline = time.monotonic() + 5
    selector = '[data-step="' + product + '"] span'
    while time.monotonic() < deadline:
        bound_graph(driver, kind)
        items = visible(driver, selector)
        if items and items[0].text.strip() == str(wanted) + " шт":
            return
        time.sleep(0.1)
    raise Stop("QUANTITY_DID_NOT_REACH_" + str(wanted))


def login_validation(driver, kind, phase, report):
    bound_graph(driver, kind)
    need(is_page(driver.current_url, kind, LOGIN_REL), "LOGIN_DIAGNOSTIC_SCOPE")
    # Only the fresh synthetic login form is inspected. No password, code,
    # existing profile or storage values are returned.
    state = driver.execute_script("""
      const visible=e=>!!(e&&e.getClientRects().length&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden');
      const id=document.querySelector('input[data-f=id]'),privacy=document.querySelector('input[data-f=privacy]');
      return {id_value:id&&id.type!=='password'?id.value:null,privacy_checked:!!privacy?.checked,
        visible_sections:Array.from(document.querySelectorAll('[data-s]')).filter(visible).map(e=>e.getAttribute('data-s')),
        errors:Array.from(document.querySelectorAll('[role=alert],[data-f=e1],[data-f=e2]')).filter(visible).map(e=>e.innerText).filter(Boolean).slice(0,8),
        code_visible:Array.from(document.querySelectorAll('input[data-f=code]')).some(e=>visible(e)&&!e.disabled),
        send_buttons:Array.from(document.querySelectorAll('button[data-f=go1]')).map(e=>({visible:visible(e),disabled:e.disabled,text:e.innerText})),
        mock_present:!!window.VSEnterDemo};
    """)
    report.setdefault("login_validation", []).append({"kind": kind, "phase": phase, "state": state})
    return state


def capture_stop(driver, output, report, kind, label):
    evidence = {"kind": kind, "label": label, "last_readiness": LAST_READINESS}
    try:
        bound_graph(driver, kind)
        evidence["details"] = page_details(driver)
        width, height = driver.execute_script("return [innerWidth,innerHeight];")
        shot = BASE.capture(driver, output, label, width, height, kind == "SOURCE")
        shot["failure_evidence"] = True
        report["screenshots"].append(shot)
        evidence["screenshot"] = shot["file"]
        need(sum(item["bytes"] for item in report["screenshots"]) <= PNG_TOTAL_LIMIT, "PNG_TOTAL_BUDGET")
    except Exception as error:
        evidence["capture_error_class"] = type(error).__name__
    report.setdefault("stop_evidence", []).append(evidence)


def mock_login_if_needed(driver, kind, report):
    # A local shop listener may complete the login directly. If the original
    # router navigates to its login file, use only its visible demo controls.
    deadline = time.monotonic() + 7
    while time.monotonic() < deadline:
        if is_page(driver.current_url, kind, LOGIN_REL):
            break
        if visible(driver, '#vssRn[data-chg="rname"]'):
            return {"route": "shop_native_demo_listener", "status": "LOGIN_UI_OBSERVED"}
        time.sleep(0.15)
    need(is_page(driver.current_url, kind, LOGIN_REL), "LOGIN_ROUTE_NOT_OBSERVED")
    wait_ready(driver, kind, 'input[data-f="id"]')
    if kind == "HOST":
        verify_hosted_page(driver, LOGIN_REL, report)
    need(driver.execute_script("return !!(window.VSEnterDemo&&typeof VSEnterDemo.send==='function'&&typeof VSEnterDemo.check==='function');"),
         "ORIGINAL_LOCAL_ENTER_MOCK_ABSENT")
    # The source provides this ordinary visible demo scenario selector; no
    # application function, storage key, permission or role is set by QA code.
    need(visible(driver, '[data-who="known"]'), "ORIGINAL_KNOWN_DEMO_CONTROL_NOT_VISIBLE")
    click(driver, kind, '[data-who="known"]', report)
    fill(driver, kind, 'input[data-f="id"]', '+7 900 000-00-11', report)
    tick(driver, kind, 'input[data-f="privacy"]', report)
    click(driver, kind, 'button[data-f="go1"]', report)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not visible(driver, '.vse-cells[data-f="cells"]'):
        time.sleep(0.1)
    state = login_validation(driver, kind, "after_phone_submit", report)
    if not state["code_visible"]:
        need(state["mock_present"] and visible(driver, 'input[data-f="id"]'), "LOGIN_STOP_DIAGNOSTIC_RECORDED")
        # One normal visible-field retry in the same known demo scenario, using
        # a syntactically valid example-domain email. The source's mocked send
        # never sends mail. Record the original UI validation before retrying.
        fill(driver, kind, 'input[data-f="id"]', 'viksale-copy-qa@mail.ru', report)
        tick(driver, kind, 'input[data-f="privacy"]', report)
        click(driver, kind, 'button[data-f="go1"]', report)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not visible(driver, '.vse-cells[data-f="cells"]'):
            time.sleep(0.1)
        state = login_validation(driver, kind, "after_email_submit", report)
        need(state["code_visible"], "LOGIN_CODE_ABSENT_VALIDATION_RECORDED")
    # The original code input is intentionally opacity:0 over six visible
    # cells. Use the real pointer/keyboard surface, not a CSS/DOM modification.
    from selenium.webdriver.common.action_chains import ActionChains
    cells = visible(driver, '.vse-cells[data-f="cells"]')
    need(len(cells) == 1, "VISIBLE_CODE_CELLS_NOT_UNIQUE")
    ActionChains(driver).move_to_element(cells[0]).click().perform()
    active = driver.switch_to.active_element
    need(active.tag_name.lower() == 'input' and active.get_attribute('data-f') == 'code'
         and active.is_enabled(), "NATIVE_CODE_FOCUS_NOT_ESTABLISHED")
    ActionChains(driver).send_keys('123456').perform()
    report["actions"].append({"kind": kind, "action": "native_pointer_and_keys",
        "selector": '.vse-cells[data-f="cells"]', "active_control": 'input[data-f=code]',
        "synthetic_demo_code": True, "source_auto_submit_on_sixth_digit": True})
    deadline = time.monotonic() + 7
    while time.monotonic() < deadline:
        if not is_page(driver.current_url, kind, LOGIN_REL):
            bound_graph(driver, kind)
            return {"route": "original_known_demo_controls", "status": "LOGIN_UI_NAVIGATED", "actual": driver.current_url}
        time.sleep(0.15)
    raise Stop("LOGIN_UI_DID_NOT_RETURN")


def client_flow(driver, output, report, kind, wanted_product=None):
    result = {"kind": kind, "status": "STARTED", "steps": []}
    report["client_flows"].append(result)
    set_network(driver, kind)
    viewport(driver, VIEWPORTS[0])
    try:
        navigate(driver, kind, BASE.SHOP_REL)
        wait_ready(driver, kind, '#vssMain article.vss-card[data-pc]')
        if kind == "HOST":
            verify_hosted_page(driver, BASE.SHOP_REL, report)
        need(driver.execute_script("return !!(window.VSS_DEMO&&window.VSS&&window.VSS_DEMO_LOGIN);"), "ORIGINAL_LOCAL_SHOP_MOCK_ABSENT")
        selector = 'article.vss-card button[data-act="add"][data-id]'
        buttons = visible(driver, selector)
        need(buttons, "NO_AVAILABLE_SIMPLE_PRODUCT")
        product = wanted_product or buttons[0].get_attribute("data-id")
        need(isinstance(product, str) and re.fullmatch(r"\d{1,8}", product), "PRODUCT_ID_SCOPE")
        result["product_id"] = product
        selector = 'button[data-act="add"][data-id="' + product + '"]'
        click(driver, kind, selector, report)
        wait_quantity(driver, kind, product, 1)
        click(driver, kind, 'button[data-act="inc"][data-id="' + product + '"]', report)
        wait_quantity(driver, kind, product, 2)
        click(driver, kind, 'button[data-act="dec"][data-id="' + product + '"]', report)
        wait_quantity(driver, kind, product, 1)
        result["steps"].append({"name": "cart_quantity", "observed": [1, 2, 1]})
        click(driver, kind, 'a[data-nav][href="#/market/cart/"]', report)
        need(urlsplit(driver.current_url).fragment == "/market/cart/", "CART_HASH_ROUTE")
        snapshot(driver, output, report, kind, kind + "_GUEST_CART_DESKTOP", (1365, 1000), '.vss-li[data-pc]')
        click(driver, kind, 'button[data-act="login"]', report)
        click(driver, kind, '#vslDlg a[data-login]', report)
        result["login"] = mock_login_if_needed(driver, kind, report)
        # Return through the observed exact shop file and its original cart link.
        navigate(driver, kind, BASE.SHOP_REL)
        wait_ready(driver, kind, '#vssMain')
        click(driver, kind, 'a[data-nav][href="#/market/cart/"]', report)
        wait_ready(driver, kind, 'button[data-act="order"]')
        need(visible(driver, '#vssRn[data-chg="rname"]'), "LOGIN_CART_RECEIVER_ABSENT")
        snapshot(driver, output, report, kind, kind + "_BUYER_CART_DESKTOP", (1365, 1000), '.vss-li[data-pc]')
        # Default stage-2 demo payment is offline. Do not select or trigger an
        # online payment option, provider or real checkout transport.
        selected = driver.execute_script("return Array.from(document.querySelectorAll('input[data-chg=pay]:checked')).map(e=>e.value);")
        need(selected and all(value == 'on_receipt' for value in selected),
             "OFFLINE_PAYMENT_NOT_SOURCE_CONFIRMED")
        fill(driver, kind, '#vssRn[data-chg="rname"]', 'Проверка Переноса', report)
        # Native blur/change happens on the following checkbox click.
        tick(driver, kind, 'input[data-chg="agree"]', report)
        click(driver, kind, 'button[data-act="order"]', report)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and not re.fullmatch(r"/market/done/\d+/", urlsplit(driver.current_url).fragment):
            time.sleep(0.15)
        need(re.fullmatch(r"/market/done/\d+/", urlsplit(driver.current_url).fragment), "LOCAL_ORDER_SUCCESS_ROUTE_ABSENT")
        done = snapshot(driver, output, report, kind, kind + "_LOCAL_ORDER_DESKTOP", (1365, 1000), '#vssMain h1')
        need(any("Заказ оформлен" in heading for heading in done["metrics"]["headings"]), "LOCAL_ORDER_HEADING_ABSENT")
        result["steps"].append({"name": "local_order", "status": "UI_SUCCESS", "route": driver.current_url})
        navigate(driver, kind, BASE.BOARD_REL)
        snapshot(driver, output, report, kind, kind + "_BOARD_AFTER_LOGIN", (1365, 1000), '#shelf')
        # Mobile state is the consequence of the same original desktop actions.
        viewport(driver, VIEWPORTS[1])
        navigate(driver, kind, BASE.SHOP_REL)
        wait_ready(driver, kind, '#vssMain')
        click(driver, kind, 'a[data-nav][href="#/market/cart/"]', report)
        snapshot(driver, output, report, kind, kind + "_CART_MOBILE_AFTER_ORDER", (390, 844), '#vssMain')
        result["status"] = "NATIVE_CLIENT_FLOW_OBSERVED"
    except Stop as error:
        result["status"], result["stop_code"] = "INCOMPLETE", str(error)
        capture_stop(driver, output, report, kind, kind + "_CLIENT_FLOW_STOP")
    except Exception as error:
        result["status"], result["error_class"] = "INCOMPLETE", type(error).__name__
        capture_stop(driver, output, report, kind, kind + "_CLIENT_FLOW_STOP")
    # Admin is a separate native demo. Observe its existing default/guard state;
    # do not change a role, grant permission or perform any admin write.
    try:
        viewport(driver, VIEWPORTS[0])
        navigate(driver, kind, BASE.SHOP_REL)
        wait_ready(driver, kind, '#vssMain')
        click(driver, kind, 'button.vsdsh-g[aria-label="Демо-панели"]', report)
        click(driver, kind, '.demo-bar a[href="Демо_Админка_Магазин.html"]', report)
        need(is_page(driver.current_url, kind, ADMIN_REL), "ORIGINAL_ADMIN_LINK_DESTINATION")
        if kind == "HOST":
            verify_hosted_page(driver, ADMIN_REL, report)
        snapshot(driver, output, report, kind, kind + "_ADMIN_NAVIGATION", (1365, 1000), 'body')
        result["admin_navigation"] = "OBSERVED_WITHOUT_ROLE_CHANGE"
    except Exception as error:
        result["admin_navigation"] = "INCOMPLETE"
        result["admin_error_class"] = type(error).__name__
    return result


def normalized_url(value):
    if not isinstance(value, str):
        return value
    value = unquote(value)
    local = unquote(BASE.SOURCE_ROOT.as_uri()).rstrip("/") + "/"
    hosted = CANONICAL + PREFIX + ROOT_LABEL + "/"
    return value.replace(local, "GRAPH/").replace(hosted, "GRAPH/")


def compare_observations(report):
    pairs = []
    shots = {item["file"].removesuffix(".png"): item for item in report["screenshots"]}
    for page in ("BOARD", "SHOP", "TRAVEL"):
        for size in ("DESKTOP", "MOBILE"):
            left = shots.get("SOURCE_" + page + "_" + size)
            right = shots.get("HOST_" + page + "_" + size)
            if not left or not right:
                pairs.append({"page": page, "viewport": size, "status": "INCOMPLETE"})
                continue
            a, b = left["metrics"], right["metrics"]
            differences = []
            for key in ("viewport_width", "viewport_height", "horizontal_overflow", "theme_is_dark", "headings", "images", "broken_images", "selectors", "visible_demo_bars"):
                if a.get(key) != b.get(key):
                    differences.append({"field": key, "source": a.get(key), "host": b.get(key)})
            for key in ("body_text", "cards", "cart_lines", "quantity", "selected_options"):
                if left["details"].get(key) != right["details"].get(key):
                    differences.append({"field": key, "exact_equal": False})
            strips_a = [{"text": x["text"], "href": x["href"], "images": x["images"]} for x in a["strips"]]
            strips_b = [{"text": x["text"], "href": x["href"], "images": x["images"]} for x in b["strips"]]
            if strips_a != strips_b:
                differences.append({"field": "strips", "source": strips_a, "host": strips_b})
            pairs.append({"page": page, "viewport": size, "status": "OBSERVED_FIELDS_MATCH" if not differences else "DIFFERENCES",
                          "differences": differences, "pixel_or_whole_site_acceptance": False})
    report["paired_baseline_fields"] = pairs
    flows = report["client_flows"]
    report["paired_client_flow"] = {
        "source_status": flows[0].get("status") if flows else "MISSING",
        "host_status": flows[1].get("status") if len(flows) > 1 else "MISSING",
        "same_product": len(flows) == 2 and bool(flows[0].get("product_id")) and flows[0].get("product_id") == flows[1].get("product_id"),
        "requires_human_review_of_step_evidence": True,
    }


def observe(output, input_dir):
    report = {"status": "STARTED", "screenshots": [], "actions": [], "client_flows": [], "hosted_page_pins": [],
              "profile_mode": "one new incognito session in the existing stream profile", "existing_owner_storage_read": False,
              "database_api_calls": 0, "site_file_writes": 0, "launchers_executed": 0, "runtime_configs_read": 0}
    driver = None
    try:
        report["source_before"] = checked_sources()
        singleton = load_module("postport_singleton", input_dir / "singleton_preflight.py")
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
        need(report["profile_preflight"].get("launch_eligible_snapshot") is True, "PROFILE_NOT_ELIGIBLE_NO_RETRY")
        try:
            driver = webdriver.Chrome(service=Service(str(chromedriver), log_output=subprocess.DEVNULL), options=options)
        except Exception:
            raise Stop("BROWSER_START_OR_PROFILE_LOCK_FAILED_NO_RETRY") from None
        need(len(driver.window_handles) == 1 and driver.current_url in ("data:,", "about:blank", "chrome://newtab/", "chrome://new-tab-page/"), "ONE_NEW_BLANK_TARGET_REQUIRED")
        driver.set_page_load_timeout(20)
        driver.set_script_timeout(12)
        client = getattr(driver.command_executor, "client_config", None)
        need(client is not None and hasattr(client, "timeout"), "BOUNDED_WEBDRIVER_TIMEOUT_UNAVAILABLE")
        client.timeout = 25
        driver.set_window_size(1365, 1000)
        driver.execute_cdp_cmd("Network.enable", {})
        driver.execute_cdp_cmd("Network.setBypassServiceWorker", {"bypass": True})
        driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]})
        report["baseline_groups"] = []
        report["baseline_not_repeated"] = {"job_id": "310e8008dc3149f8a89e5864151bf412",
            "reason": "All six original/host baseline field comparisons already observed equal; current task resolves native code entry and order only."}
        source_flow = client_flow(driver, output, report, "SOURCE")
        client_flow(driver, output, report, "HOST", source_flow.get("product_id"))
        report["source_after"] = checked_sources()
        need(report["source_before"] == report["source_after"], "SOURCE_CHANGED_AFTER_QA")
        report["paired_client_flow"] = {"source_status": report["client_flows"][0]["status"],
            "host_status": report["client_flows"][1]["status"],
            "same_product": bool(report["client_flows"][0].get("product_id")) and report["client_flows"][0].get("product_id") == report["client_flows"][1].get("product_id"),
            "requires_human_review_of_step_evidence": True}
        report["status"] = "PAIRED_OBSERVATIONS_READY_FOR_REVIEW"
        if (any(x["status"] != "CAPTURED" for x in report["baseline_groups"])
            or any(x["status"] != "NATIVE_CLIENT_FLOW_OBSERVED" or x.get("admin_navigation") != "OBSERVED_WITHOUT_ROLE_CHANGE"
                   for x in report["client_flows"])):
            report["status"] = "PAIRED_OBSERVATIONS_WITH_LIMITATIONS"
    except Stop as error:
        report["status"], report["stop_code"] = "OBSERVATION_INCOMPLETE", str(error)
    except Exception as error:
        report["status"], report["error_class"] = "OBSERVATION_INCOMPLETE", type(error).__name__
    finally:
        if driver is not None:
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
    global BASE
    binding = {"CLOUD_AGENT_JOB_ID": JOB_ID, "CLOUD_AGENT_STREAM_ID": STREAM,
               "CLOUD_AGENT_REPOSITORY": "Garik1974/chatgpt-cloud-agent", "CLOUD_AGENT_BRANCH": "main"}
    need(all(os.environ.get(key) == value for key, value in binding.items()), "STREAM_BINDING")
    need(sys.platform == "win32" and socket.gethostname().upper() == "GARIK", "MACHINE_BINDING")
    need(urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", "")).hostname == "cc131013.tw1.ru", "STREAM_SITE_BINDING")
    output, input_dir = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"]), Path(os.environ["CLOUD_AGENT_INPUT_DIR"])
    need(output.is_absolute() and output.is_dir() and input_dir.is_absolute() and input_dir.is_dir(), "JOB_DIRECTORIES")
    for name, (size, wanted) in INPUT_PINS.items():
        body = (input_dir / name).read_bytes()
        need(len(body) == size and hashlib.sha256(body).hexdigest() == wanted, "INPUT_PIN")
    sys.dont_write_bytecode = True
    BASE = load_module("postport_reference_base", input_dir / "qa_reference_base.py")
    report = {"schema": "viksale-postport-reference-qa/v3", "job_id": JOB_ID, "started_at_utc": utc(),
              "expected_install_manifest_sha256": EXPECTED_MANIFEST_SHA256,
              "limitations": ["Fresh incognito mock behavior; no claim of real backend identity, orders or payments.",
                "Only newly created isolated demo state is changed by ordinary visible UI controls.",
                "No existing owner storage values or credentials are read; no app function or role is forced.",
                "Source HTTP/WebSocket networking is blocked; hosted API/payment URL patterns are blocked.",
                "Public static GETs can affect server logs; zero implicit backend side effects is not asserted.",
                "Screenshots cover the upper 1800/2200 pixels and field equality is not full pixel/site acceptance."]}
    report["observation"] = observe(output, input_dir)
    report["status"] = report["observation"]["status"]
    report["finished_at_utc"] = utc()
    with (output / "POSTPORT_REFERENCE_QA.json").open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({"status": report["status"], "screenshots": len(report["observation"]["screenshots"]),
                      "native_ui_actions": len(report["observation"]["actions"]), "database_api_calls": 0,
                      "site_file_writes": 0}))


if __name__ == "__main__":
    try:
        main()
    except Stop as error:
        print(json.dumps({"status": "STOPPED_BEFORE_SCOPE", "code": str(error)}))
        raise SystemExit(2)
