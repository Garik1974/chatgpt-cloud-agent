"""LOCAL UNBOUND CANDIDATE: native Kit moderation in a fresh incognito session.

Adapted from board-actions V2. No photo/draft/shop-frame block is run.
Only one fixed mock ad is approved per SOURCE/HOST through its visible dialog.
Application source is unchanged; browser runtime execution is not part of preparation.
"""
from pathlib import Path
from urllib.parse import urlsplit
import hashlib
import importlib.util
import json
import os
import socket
import sys
import time

JOB_ID = '58bc7339ef33490f9fc7b6026fd982f6'  # Bound after Stage16 hosting delivery verification.
STREAM = "stream_224b355297"
EXPECTED_MANIFEST_SHA256 = "3978febd8bbed894a0ceafa65a9ea280c7f4b086d2be80993f95e03edc1a744a"
INPUT_PINS = {'profile_diagnostic.py': [17254, '5157b20169a74fc7d6a93b86fd01784d520e20b666bb5250fcf7d5c85d82b501'], 'singleton_preflight.py': [13961, '6dedf68d992db856682363563133b9744da2a4b2d81e7b6f9479239e1d094905'], 'qa_reference_base.py': [28744, '2e721143b3b9cc3fbb9d686d5f5ce80fb1cb2280824b12ba907c44223b25e082'], 'qa_postport_v3.py': [37556, '934ac76204996a3efe26829c05db53180313e40580723686500eb18972f2df09']}
SOURCE_PINS = [['59_Новый дашборд ВикСейл Admin/2_Демо/Демо_Вход.html', 1938, '21314334f033e5a49b21355a1544665542b41ca39379b3d855a4db3f5fa3879f'], ['59_Новый дашборд ВикСейл Admin/2_Демо/Демо_Новый_дашборд_ВикСейл_Admin.html', 65249, 'f69fa4572cd5e78413c11de5a7a8447e14ff945f5b53e14fa82d7d1330c19a98'], ['59_Новый дашборд ВикСейл Admin/2_Демо/demo-mock.js', 128440, '0434255b819de45f559558af03e6de3ba67b628ad618eab23b1aa9e683998e07'], ['59_Новый дашборд ВикСейл Admin/2_Демо/demo-mock-sec.js', 15983, '0f1d8f9e3877e355257f0f41ac6b725b94d38463459febd748100f9b83556489'], ['59_Новый дашборд ВикСейл Admin/2_Демо/vs-dash.min.js', 197549, '6f4b99d6bb313d67bc57f64ddbf8518d4bf3f787d1134db58cab2e60302708a1'], ['59_Новый дашборд ВикСейл Admin/2_Демо/menu59.js', 57607, '0a47b2d9f193deb045113a889ee6031a1fe14d059f0b1523961646ea215ec6b2'], ['59_Новый дашборд ВикСейл Admin/2_Демо/vs-dash-kit.js', 44371, '38f6156fecde437974ca34ea1763879fba227dc81e61cd11fd749112e27b9e81'], ['59_Новый дашборд ВикСейл Admin/2_Демо/vs-dash-lists.js', 44549, '31c00f53e70ed0f6c0dc59db3c0502d9d78490fbc882b77848fd9b38544af930'], ['59_Новый дашборд ВикСейл Admin/2_Демо/demo-mock-kit.js', 50271, 'ec68efaa8cd28ebde12c9b97bb0fc3f96e208a5c65ef8606241ebcd6d4174259']]
HOST_PINS = {relative: [size, digest] for relative, size, digest in SOURCE_PINS}
ADMIN_LOGIN = "59_Новый дашборд ВикСейл Admin/2_Демо/Демо_Вход.html"
DASHBOARD = "59_Новый дашборд ВикСейл Admin/2_Демо/Демо_Новый_дашборд_ВикСейл_Admin.html"
FIXTURE_ID = "62404"
FIXTURE_TITLE = "Профнастил С8 оцинкованный"
ADS_FUNCTION_SHA256 = "24f67e392ee2c3ba35eeeed376704749a5ac439727728e77fefe6d1919f6be9a"
Q = None


def wait_value(driver, kind, read, accept, code, timeout=7):
    end = time.monotonic() + timeout
    value = None
    while time.monotonic() < end:
        Q.bound_graph(driver, kind)
        value = read()
        if accept(value):
            return value
        time.sleep(0.1)
    raise Q.Stop(code)

def click_label(driver, kind, selector, label, report):
    Q.bound_graph(driver, kind)
    found = [e for e in Q.visible(driver, selector) if e.text.strip() == label]
    Q.need(len(found) == 1, "EXACT_VISIBLE_LABEL_NOT_UNIQUE:" + label)
    found[0].click()
    report["actions"].append({"kind": kind, "action": "native_click", "selector": selector, "label": label})
    time.sleep(0.15)
    Q.bound_graph(driver, kind)

def evidence(driver, output, report, kind, label):
    """Actual visible viewport, including native scroll from the last click."""
    Q.bound_graph(driver, kind)
    Q.need(len(report["screenshots"]) < 12, "SCREENSHOT_COUNT_BOUND")
    details = Q.page_details(driver)
    image = driver.get_screenshot_as_png()
    Q.need(image.startswith(b"\x89PNG\r\n\x1a\n") and 0 < len(image) <= 8 * 1024 * 1024,
           "SCREENSHOT_BYTES_BOUND")
    Q.need(sum(x["bytes"] for x in report["screenshots"]) + len(image) <= 32 * 1024 * 1024,
           "SCREENSHOT_TOTAL_BOUND")
    filename = label + ".png"
    with (output / filename).open("xb") as handle:
        handle.write(image)
    record = {"file": filename, "bytes": len(image), "sha256": hashlib.sha256(image).hexdigest(),
              "actual_visible_viewport": True, "details": details,
              "last_readiness": Q.LAST_READINESS}
    report["screenshots"].append(record)
    return filename

def verify_page(driver, kind, relative, report):
    Q.need(Q.is_page(driver.current_url, kind, relative), "EXACT_EXPECTED_PAGE")
    if kind == "HOST":
        Q.verify_hosted_page(driver, relative, report)

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module



def checked_admin_sources():
    records = []
    for relative, size, digest in SOURCE_PINS:
        path = Q.BASE.SOURCE_ROOT / relative
        before = Q.BASE.plain_file(path)
        Q.need(before.st_size == size, "ADMIN_SOURCE_SIZE")
        body = path.read_bytes()
        after = Q.BASE.plain_file(path)
        Q.need((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) ==
               (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), "ADMIN_SOURCE_RACE")
        Q.need(hashlib.sha256(body).hexdigest() == digest, "ADMIN_SOURCE_SHA")
        records.append({"path": relative, "bytes": size, "sha256": digest})
    return records


def kit_view(driver, kind):
    """Existing function fingerprint plus DOM/performance reads; no app calls."""
    Q.bound_graph(driver, kind)
    view = driver.execute_script(r"""
      const box=document.getElementById('vdContent'), root=document.querySelector('[data-vd-root]');
      const v=window.VSDash,k=window.VSDashKit,f=v&&v.SCREENS&&v.SCREENS.ads;
      const text=e=>e?e.innerText.trim():null;
      const table=box?.querySelector('.vk-table'), head=box?.querySelector('.vk-rh__t');
      const visible=e=>!!(e.getClientRects().length&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden');
      return {
        url:location.href,demo:!!root?.hasAttribute('data-demo'),
        module_types:{VSDash:typeof v,VSDashKit:typeof k,ads:typeof f},
        ads_source:typeof f==='function'?Function.prototype.toString.call(f):null,
        mock_kit_declared:!!document.querySelector('script[src="demo-mock-kit.js"]'),
        resources:performance.getEntriesByType('resource').filter(e=>
          ['vs-dash.min.js','vs-dash-kit.js','vs-dash-lists.js','demo-mock-kit.js']
          .some(n=>e.name.split('?')[0].endsWith('/'+n))).map(e=>
          ({name:e.name.split('?')[0].split('/').pop(),status:e.responseStatus??null,decoded_bytes:e.decodedBodySize})),
        filter:box?.querySelector('select[data-f="status"]')?.value??null,
        list_title:text(table?.closest('.vd-card')?.querySelector('.vd-card__h h2')),
        rows:table?Array.from(table.querySelectorAll('tbody tr.vk-tr')).slice(0,25).map(e=>({
          id:e.querySelector('input[data-id]')?.getAttribute('data-id')??null,
          title:text(e.querySelector('td[data-l="Объявление"]')),
          status:text(e.querySelector('td[data-l="Состояние"]'))})):[],
        tiles:box?Array.from(box.querySelectorAll('.vd-tiles .vd-tile')).map(e=>({
          label:e.getAttribute('aria-label')?.split(':')[0]??'',value:text(e.querySelector('.vd-tile__v'))})):[],
        card:{title:text(head?.querySelector('h2')),status:text(head?.querySelector('.vs-status')),
          record:text(head?.querySelector('.vd-mute')),
          history:box?Array.from(box.querySelectorAll('.vk-hist > li')).slice(0,20).map(e=>({
            at:text(e.querySelector('.vd-row .vd-mute')),who:text(e.querySelector('.vd-row span:not(.vd-mute)')),
            what:text(e.querySelector(':scope > p:not(.vk-diff)')),
            before:text(e.querySelector('.vk-diff__b')),after:text(e.querySelector('.vk-diff__a'))})):[]},
        dialogs:Array.from(document.querySelectorAll('.vd-dlg[role="dialog"][aria-modal="true"]'))
          .filter(visible).map(e=>({title:e.getAttribute('aria-label'),text:e.innerText.slice(0,3000),
            buttons:Array.from(e.querySelectorAll('.vd-dlg__f button')).filter(visible).map(text)})),
        toasts:Array.from(document.querySelectorAll('.vd-toasts .vd-toast')).filter(visible).map(text)
      };
    """)
    source = view.pop("ads_source")
    Q.need(source is None or len(source) <= 16384, "ADS_FUNCTION_SIZE")
    view["ads_function_sha256"] = hashlib.sha256(source.encode()).hexdigest() if source is not None else None
    return view


def require_kit(view, kind):
    Q.need(view["demo"] and view["mock_kit_declared"], "KIT_DEMO_SCOPE_ABSENT")
    Q.need(view["module_types"] == {"VSDash": "object", "VSDashKit": "object", "ads": "function"}
           and view["ads_function_sha256"] == ADS_FUNCTION_SHA256, "ADVANCED_ADS_RUNTIME_REQUIRED")
    if kind == "HOST":
        for name in ("vs-dash.min.js", "vs-dash-kit.js", "vs-dash-lists.js", "demo-mock-kit.js"):
            matches = [r for r in view["resources"] if r["name"] == name]
            wanted_size = next(size for relative, size, digest in SOURCE_PINS if relative.endswith("/" + name))
            Q.need(len(matches) == 1 and matches[0]["status"] == 200
                   and matches[0]["decoded_bytes"] == wanted_size, "HOST_KIT_RESOURCE_NOT_READY:" + name)


def read_errors(driver):
    try:
        entries = driver.get_log("browser")
        relevant = [e for e in entries if e.get("level") in ("SEVERE", "WARNING")]
        return {"status": "READ", "entries": [{"level": e.get("level"), "source": e.get("source"),
                "message": str(e.get("message", ""))[:2500]} for e in relevant[:60]],
                "truncated": len(relevant) > 60}
    except Exception as error:
        return {"status": "UNAVAILABLE", "error_class": type(error).__name__}


def native_status(driver, kind, value, report):
    from selenium.webdriver.support.ui import Select
    Q.bound_graph(driver, kind)
    controls = Q.visible(driver, '#vdContent select[data-f="status"]')
    Q.need(len(controls) == 1, "KIT_STATUS_FILTER_NOT_UNIQUE")
    Select(controls[0]).select_by_value(value)
    report["actions"].append({"kind": kind, "action": "native_select", "selector": 'select[data-f="status"]', "value": value})


def fixture_row(driver, kind):
    Q.bound_graph(driver, kind)
    xpath = "//*[@id='vdContent']//table[contains(@class,'vk-table')]//tr[.//input[@data-id='" + FIXTURE_ID + "']]"
    rows = [e for e in driver.find_elements("xpath", xpath) if e.is_displayed()]
    Q.need(len(rows) == 1, "KIT_FIXED_FIXTURE_NOT_UNIQUE")
    title = rows[0].find_elements("css selector", 'td[data-l="Объявление"]')
    Q.need(len(title) == 1 and title[0].is_displayed() and title[0].text.strip() == FIXTURE_TITLE,
           "KIT_FIXED_FIXTURE_TITLE_CHANGED")
    return title[0]


def open_fixture_card(driver, kind, report):
    fixture_row(driver, kind).click()
    report["actions"].append({"kind": kind, "action": "native_click", "fixture_id": FIXTURE_ID,
                              "selector": 'td[data-l="Объявление"]', "label": FIXTURE_TITLE})


def same_card(view):
    return view["card"]["title"] == FIXTURE_TITLE and view["card"]["record"] == "Объявление № " + FIXTURE_ID


def transition_entries(view):
    return [r for r in view["card"]["history"] if r["what"] == "Одобрено модератором"
            and r["before"] == "на модерации" and r["after"] == "активно"]


def tile_values(view):
    return {x["label"]: int(x["value"].replace("\u00a0", "").replace(" ", "")) for x in view["tiles"]}


def admin_moderation_ack(driver, output, report, kind, proof):
    Q.navigate(driver, kind, ADMIN_LOGIN)  # original default code-off; no role/mode query
    Q.wait_ready(driver, kind, '.vd-login input[aria-label="Логин или почта"]')
    verify_page(driver, kind, ADMIN_LOGIN, report)
    Q.need(driver.execute_script("return !!document.querySelector('[data-vd-root][data-demo][data-login]');"),
           "ORIGINAL_DEMO_ADMIN_LOGIN_FLAG_ABSENT")
    Q.fill(driver, kind, '.vd-login input[aria-label="Логин или почта"]', "vasilkov", report)
    password = Q.visible(driver, '.vd-login input[type="password"][aria-label="Пароль"]')
    Q.need(len(password) == 1 and Q.is_page(driver.current_url, kind, ADMIN_LOGIN),
           "PUBLIC_ORIGINAL_DEMO_PASSWORD_FIELD_SCOPE")
    # Public test credential printed in the exact original HTML, never an owner
    # credential. Do not read the input value or save it in observations.
    password[0].send_keys("1234")
    report["actions"].append({"kind": kind, "action": "native_public_demo_password_input",
                              "selector": '.vd-login input[aria-label="Пароль"]', "owner_credential": False})
    click_label(driver, kind, ".vd-login button", "Войти", report)
    wait_value(driver, kind, lambda: Q.is_page(driver.current_url, kind, DASHBOARD), bool,
               "ORIGINAL_ADMIN_LOGIN_DID_NOT_NAVIGATE")
    Q.wait_ready(driver, kind, 'a[data-key="ads"]')
    verify_page(driver, kind, DASHBOARD, report)
    demo_state = driver.execute_script("""
      const r=document.querySelector('[data-vd-root]');return {demo:!!r?.hasAttribute('data-demo'),
        dashboard_loaded:!!window.VSDash,mock_script_declared:!!document.querySelector('script[src="demo-mock.js"]')};
    """)
    Q.need(all(demo_state.values()), "ORIGINAL_DEMO_ADMIN_DASHBOARD_FLAG_ABSENT")


    proof["demo_state"] = demo_state
    proof["runtime_before"] = kit_view(driver, kind)
    require_kit(proof["runtime_before"], kind)
    Q.click(driver, kind, 'a[data-key="ads"]', report)
    Q.wait_ready(driver, kind, '#vdContent .vk-table')
    before = wait_value(driver, kind, lambda: kit_view(driver, kind),
        lambda x: x["filter"] == "" and x["list_title"] == "Все объявления — 64" and len(x["rows"]) == 20,
        "KIT_INITIAL_64_AND_20_REQUIRED")
    require_kit(before, kind)
    Q.need(tile_values(before).get("На модерации") == 12 and tile_values(before).get("Опубликованы") == 41,
           "KIT_INITIAL_COUNTS_CHANGED")
    proof["initial_list"] = before
    native_status(driver, kind, "moderation", report)
    filtered = wait_value(driver, kind, lambda: kit_view(driver, kind),
        lambda x: x["filter"] == "moderation" and x["list_title"] == "Все объявления — 12 по фильтрам"
                  and len(x["rows"]) == 12 and all(r["status"] == "на модерации" for r in x["rows"]),
        "KIT_MODERATION_FILTER_REQUIRED")
    Q.need(sum(r["id"] == FIXTURE_ID and r["title"] == FIXTURE_TITLE for r in filtered["rows"]) == 1,
           "KIT_FIXTURE_BEFORE_REQUIRED")
    proof["filtered_before"] = filtered
    proof["screenshots"].append(evidence(driver, output, report, kind, kind + "_KIT_FILTERED_BEFORE"))
    open_fixture_card(driver, kind, report)
    card_before = wait_value(driver, kind, lambda: kit_view(driver, kind),
        lambda x: same_card(x) and x["card"]["status"] == "на модерации" and len(x["card"]["history"]) == 1,
        "KIT_INITIAL_CARD_HISTORY_REQUIRED")
    Q.need(card_before["card"]["history"][0]["what"] == "Подано объявление"
           and card_before["card"]["history"][0]["after"] == "на модерации"
           and not transition_entries(card_before), "KIT_FIXTURE_HISTORY_CHANGED")
    proof["card_before"] = card_before
    click_label(driver, kind, '#vdContent .vk-acts[aria-label="Действия с записью"] button', "Одобрить", report)
    expected_title = "Одобрить: «" + FIXTURE_TITLE + "»?"
    confirmation = wait_value(driver, kind, lambda: kit_view(driver, kind),
        lambda x: len(x["dialogs"]) == 1 and x["dialogs"][0]["title"] == expected_title
            and x["dialogs"][0]["buttons"] == ["Отмена", "Одобрить"], "KIT_EXACT_CONFIRMATION_REQUIRED")
    Q.need("Объявление появится на сайте" in confirmation["dialogs"][0]["text"], "KIT_CONFIRMATION_COPY_CHANGED")
    Q.need(same_card(confirmation) and confirmation["card"]["status"] == "на модерации"
           and not transition_entries(confirmation), "KIT_CHANGED_BEFORE_CONFIRMATION")
    proof["confirmation_before"] = confirmation
    proof["screenshots"].append(evidence(driver, output, report, kind, kind + "_KIT_CONFIRMATION"))
    require_kit(confirmation, kind)
    proof["native_confirmation_attempts"] += 1
    click_label(driver, kind, '.vd-dlg[role="dialog"][aria-modal="true"] .vd-dlg__f button', "Одобрить", report)
    ack = wait_value(driver, kind, lambda: kit_view(driver, kind),
        lambda x: not x["dialogs"] and "Одобрено · записано в журнал" in x["toasts"], "KIT_APPROVE_ACK_ABSENT")
    proof["ack"] = ack["toasts"]
    card_after = wait_value(driver, kind, lambda: kit_view(driver, kind),
        lambda x: same_card(x) and x["card"]["status"] == "опубликовано"
            and len(x["card"]["history"]) == 2 and len(transition_entries(x)) == 1,
        "KIT_STATUS_AND_NEW_HISTORY_REQUIRED")
    Q.need(any(r["what"] == "Подано объявление" and r["after"] == "на модерации"
               for r in card_after["card"]["history"]), "KIT_ORIGINAL_HISTORY_LOST")
    Q.need(all(r["at"] and r["who"] for r in card_after["card"]["history"]), "KIT_HISTORY_METADATA_ABSENT")
    proof["card_after"] = card_after
    proof["screenshots"].append(evidence(driver, output, report, kind, kind + "_KIT_APPROVED_CARD"))
    from selenium.webdriver.common.action_chains import ActionChains
    history = [e for e in driver.find_elements("css selector", "#vdContent .vk-hist > li")
               if "Одобрено модератором" in e.text]
    Q.need(len(history) == 1, "KIT_HISTORY_ELEMENT_NOT_UNIQUE")
    ActionChains(driver).scroll_to_element(history[0]).perform()
    report["actions"].append({"kind": kind, "action": "native_scroll", "target": "approval_history"})
    proof["screenshots"].append(evidence(driver, output, report, kind, kind + "_KIT_APPROVAL_HISTORY"))
    # Native document navigation after the evidence scroll. The original
    # sticky header may cover WebDriver's automatically scrolled click point.
    from selenium.webdriver.common.keys import Keys
    Q.bound_graph(driver, kind)
    driver.find_element("tag name", "body").send_keys(Keys.CONTROL, Keys.HOME, Keys.NULL)
    report["actions"].append({"kind": kind, "action": "native_keyboard", "keys": "Ctrl+Home", "target": "body"})
    proof["back_click_readiness"] = wait_value(driver, kind, lambda: driver.execute_script(r"""
      const buttons=Array.from(document.querySelectorAll('#vdContent .vk-rh button'))
        .filter(e=>e.innerText.trim()==='К списку');
      if(buttons.length!==1) return {ready:false,button_count:buttons.length};
      const b=buttons[0],r=b.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
      const hit=document.elementFromPoint(x,y),header=document.querySelector('.vd-top');
      const h=header?.getBoundingClientRect();
      return {ready:r.width>0&&r.height>0&&x>=0&&y>=0&&x<innerWidth&&y<innerHeight
          &&scrollY<=1&&!!hit&&(hit===b||b.contains(hit)),
        scroll_y:scrollY,back_rect:[r.x,r.y,r.width,r.height],center:[x,y],
        header_rect:h?[h.x,h.y,h.width,h.height]:null,
        hit:hit?{tag:hit.tagName,id:hit.id,classes:hit.getAttribute('class')}:null};
    """), lambda x: x.get("ready") is True, "KIT_BACK_BUTTON_OCCLUDED_AFTER_NATIVE_HOME")
    click_label(driver, kind, "#vdContent .vk-rh button", "К списку", report)
    after_list = wait_value(driver, kind, lambda: kit_view(driver, kind),
        lambda x: x["filter"] == "moderation" and x["list_title"] == "Все объявления — 11 по фильтрам"
            and len(x["rows"]) == 11 and not any(r["id"] == FIXTURE_ID for r in x["rows"]),
        "KIT_PENDING_REMOVAL_REQUIRED")
    Q.need(tile_values(after_list).get("На модерации") == 11 and tile_values(after_list).get("Опубликованы") == 42,
           "KIT_COUNT_TRANSITION_REQUIRED")
    proof["filtered_after"] = after_list
    proof["screenshots"].append(evidence(driver, output, report, kind, kind + "_KIT_FILTERED_AFTER"))
    native_status(driver, kind, "active", report)
    published = wait_value(driver, kind, lambda: kit_view(driver, kind),
        lambda x: x["filter"] == "active" and x["list_title"] == "Все объявления — 42 по фильтрам"
            and len(x["rows"]) == 20 and any(r["id"] == FIXTURE_ID and r["title"] == FIXTURE_TITLE
                and r["status"] == "опубликовано" for r in x["rows"]), "KIT_PUBLISHED_FIXTURE_REQUIRED")
    proof["published_list"] = published
    open_fixture_card(driver, kind, report)
    proof["card_reopened"] = wait_value(driver, kind, lambda: kit_view(driver, kind),
        lambda x: same_card(x) and x["card"]["status"] == "опубликовано"
            and len(x["card"]["history"]) == 2 and len(transition_entries(x)) == 1,
        "KIT_SAME_DOCUMENT_HISTORY_REOPEN_REQUIRED")
    proof.update(status="KIT_MODERATION_STATE_AND_HISTORY_OBSERVED", fixture_id=FIXTURE_ID,
                 fixture_title=FIXTURE_TITLE, semantic_scope="IN_MEMORY_SAME_DOCUMENT",
                 reload_persistence_claim=False, real_publication_claim=False, linked_draft_claim=False)
    return proof


def board_flow(driver, output, report, kind, unused_product=None):
    proof = {"status": "STARTED", "screenshots": [], "native_confirmation_attempts": 0}
    result = {"kind": kind, "status": "STARTED", "blocks": {"admin_kit_moderation": proof}}
    report["client_flows"].append(result)
    Q.set_network(driver, kind)
    Q.viewport(driver, Q.VIEWPORTS[0])
    result["prior_browser_errors"] = read_errors(driver)
    try:
        admin_moderation_ack(driver, output, report, kind, proof)
        result["status"] = "NATIVE_CLIENT_FLOW_OBSERVED"
        result["admin_navigation"] = "OBSERVED_WITHOUT_ROLE_CHANGE"
    except Exception as error:
        proof.update(status="INCOMPLETE", error_class=type(error).__name__, last_readiness=Q.LAST_READINESS)
        result.update(status="INCOMPLETE", admin_navigation="INCOMPLETE")
        if isinstance(error, Q.Stop):
            proof["stop_code"] = str(error)
        try:
            proof["failure_view"] = kit_view(driver, kind)
            proof["screenshots"].append(evidence(driver, output, report, kind, kind + "_STOP_KIT_MODERATION"))
        except Exception as capture_error:
            proof["capture_error_class"] = type(capture_error).__name__
    finally:
        result["browser_errors"] = read_errors(driver)
    return result


def main():
    global Q
    if JOB_ID is None:
        raise RuntimeError("LOCAL_CANDIDATE_UNBOUND_NO_RUN")
    binding = {"CLOUD_AGENT_JOB_ID": JOB_ID, "CLOUD_AGENT_STREAM_ID": STREAM,
               "CLOUD_AGENT_REPOSITORY": "Garik1974/chatgpt-cloud-agent", "CLOUD_AGENT_BRANCH": "main"}
    if not all(os.environ.get(k) == v for k, v in binding.items()):
        raise RuntimeError("STREAM_BINDING")
    if sys.platform != "win32" or socket.gethostname().upper() != "GARIK":
        raise RuntimeError("MACHINE_BINDING")
    if urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL", "")).hostname != "cc131013.tw1.ru":
        raise RuntimeError("STREAM_SITE_BINDING")
    output, inputs = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"]), Path(os.environ["CLOUD_AGENT_INPUT_DIR"])
    if not output.is_absolute() or not output.is_dir() or not inputs.is_absolute() or not inputs.is_dir():
        raise RuntimeError("JOB_DIRECTORIES")
    for name, (size, digest) in INPUT_PINS.items():
        body = (inputs / name).read_bytes()
        if len(body) != size or hashlib.sha256(body).hexdigest() != digest:
            raise RuntimeError("INPUT_PIN")
    sys.dont_write_bytecode = True
    Q = load("kit_moderation_pinned_v3", inputs / "qa_postport_v3.py")
    Q.BASE = load("kit_moderation_pinned_base", inputs / "qa_reference_base.py")
    Q.checked_sources = checked_admin_sources
    Q.HOSTED_PAGE_PINS = HOST_PINS
    Q.EXPECTED_MANIFEST_SHA256 = EXPECTED_MANIFEST_SHA256
    Q.client_flow = board_flow
    started = Q.utc()
    observation = Q.observe(output, inputs)
    observation.pop("paired_client_flow", None)
    observation["baseline_not_repeated"] = {"reason": "Only Kit moderation; photo/draft, shop-frame, public and cart/order blocks are not repeated."}
    flows = observation.pop("client_flows", [])
    for flow in flows:
        if flow.get("status") == "NATIVE_CLIENT_FLOW_OBSERVED":
            flow["status"] = "NATIVE_KIT_MODERATION_OBSERVED"
    observation["kit_moderation_flows"] = flows
    observation["paired_kit_moderation"] = {
        "source_status": flows[0]["blocks"]["admin_kit_moderation"]["status"] if flows else "MISSING",
        "host_status": flows[1]["blocks"]["admin_kit_moderation"]["status"] if len(flows) > 1 else "MISSING",
        "fixture_id": FIXTURE_ID, "requires_review_of_visible_evidence": True}
    report = {"schema": "viksale-kit-moderation-qa/candidate-v1", "job_id": JOB_ID,
              "started_at_utc": started, "finished_at_utc": Q.utc(), "status": observation["status"],
              "expected_install_manifest_sha256": EXPECTED_MANIFEST_SHA256,
              "limitations": ["One fixed synthetic ad per SOURCE/HOST, approved only through the original visible confirmation.",
                "Kit mutates page-memory records/history. No reload durability, real publication or draft linkage is claimed.",
                "No app calls, role changes, CSS/DOM injection, user storage reads or direct state writes.",
                "Only native login/select/click/scroll operations and bounded DOM/function/performance observations.",
                "Exact reviewed V3 lifecycle and API/payment network blocks are reused.",
                "Host HTML byte pins and four module Resource Timing checks complement, not replace, prior hosting delivery proof."],
              "observation": observation}
    with (output / "KIT_MODERATION_QA.json").open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({"status": report["status"], "screenshots": len(observation["screenshots"]),
                      "native_actions": len(observation["actions"]), "site_file_writes": 0}))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(json.dumps({"status": "STOPPED_BEFORE_OR_OUTSIDE_OBSERVATION", "error_class": type(error).__name__}))
        raise SystemExit(2)
