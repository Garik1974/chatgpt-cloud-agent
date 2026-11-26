"""AP-125 recovery builder r2. Pure local generation from five pinned Git inputs.
No site, SQL, browser, queue or deployment calls. New endpoint must be linted and
accepted in real Chrome; four other production outputs preserve original SHA.
Call run_ap125_build(input_dir, destination), with a new destination directory.
"""
import base64
import hashlib
import json
import os
import re
import stat
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

SITE = "https://cc131013.tw1.ru"
REPOSITORY = "Garik1974/COPY-VikSale"
REF = "0a82f4d02137889fab8e1ed8a337eab4bf1e44b3"
PINS = [{"name":"index.php","git_path":"admin2/index.php","size_bytes":9424,"sha256":"c185edf94accd5a1de22c4ecc14f06cf87568062d1eb7d30679b44b9ec1e8670"},{"name":"menu59.json","git_path":"lib/dash/menu59.json","size_bytes":78007,"sha256":"7cb3462134281a9d4964c986c9cce243ef267427f0eab67c347e99c9534ff5d0"},{"name":"admin-checklist.html","git_path":"admin-checklist.html","size_bytes":374782,"sha256":"3fe4c0733b90f6f74c5034a1f627bc80f1a632b7b3d4298476823923c7e18430"},{"name":"package30-demo.html","git_path":"30_Админка — ПРЕДЛОЖЕНИЕ что добавить/04_Макет_новой_админки.html","size_bytes":173045,"sha256":"d107d5a1aa3c444fa5a6398dc81944e8f923fc30c6dcc907b86427a1c21f1bce"},{"name":"vs-bg-pattern.svg","git_path":"img/brand/vs-bg-pattern.svg","size_bytes":7682,"sha256":"e6f52375c066e933f357847b3abf37cb2bde18d88c20fb78bf2fb8456f60415a"}]
EXACT_AFTER = {"admin2/index.php":{"size_bytes":9579,"sha256":"8e1259ecb899fa268e46ed30f546e54c3f47299b0e1310f983b0b7b5ca6d23e0"},"lib/dash/menu59.json":{"size_bytes":78042,"sha256":"d79047918de3b450eb466972ed0db8caf088a535625fa5e5de66e957d2bb621d"},"admin-checklist.html":{"size_bytes":374792,"sha256":"9e7d1ce10fa13fda69d85bf3414ff5d149c59b2664497f19684e558268f99033"},"admin2/assets/vs-dash-proposal.js":{"size_bytes":5717,"sha256":"eae4b20998aaa96b430a6a66c3fa8ef63db3c27c33a1923c3e01ae624e521ff8"}}
PARTS = {"plugin":"/* AP-125: isolated package-30 mock. Its controls never call business APIs. */\n(function () {\n  'use strict';\n  function install(VD) {\n    var root = document.querySelector('[data-vd-root]');\n    if (!root || VD.demo || VD.role !== 'owner' || root.getAttribute('data-viewas')) return;\n    var active = null;\n    function theme() {\n      var t = document.documentElement.getAttribute('data-theme');\n      return t === 'light' || (t === 'system' && window.matchMedia &&\n        window.matchMedia('(prefers-color-scheme: light)').matches) ? 'light' : 'dark';\n    }\n    function sendTheme() {\n      if (active && active.frame && active.frame.isConnected && active.ready) {\n        // Opaque sandbox origin: only this non-sensitive, validated theme word is sent.\n        active.frame.contentWindow.postMessage({ vsTheme: theme() }, '*');\n      }\n    }\n    function receive(event) {\n      if (!active || !active.frame || !active.frame.isConnected ||\n          event.source !== active.frame.contentWindow || event.origin !== 'null') return;\n      var data = event.data;\n      if (!data || data.type !== 'viksale-proposal-ready' || data.version !== 1 ||\n          data.screens !== 21 || data.navigation !== 21) return;\n      active.ready = true;\n      window.clearTimeout(active.timer);\n      active.status.textContent = 'Макет загружен. Все показанные данные вымышлены.';\n      active.status.setAttribute('data-proposal-state', 'ready');\n      active.retry.hidden = true;\n      active.frame.style.visibility = 'visible';\n      active.frame.removeAttribute('aria-hidden');\n      active.frame.removeAttribute('aria-busy');\n      sendTheme();\n    }\n    function screen(box) {\n      if (active) window.clearTimeout(active.timer);\n      var notice = document.createElement('div');\n      notice.className = 'vd-note vd-note--info';\n      notice.setAttribute('role', 'note');\n      notice.setAttribute('data-proposal-notice', '');\n      notice.textContent = 'Макет-предложение, пакет 30. Данные вымышлены. Кнопки показывают демонстрационные сценарии: они не изменяют сайт и не отправляют сообщения.';\n      var tools = document.createElement('div');\n      tools.className = 'vd-row';\n      tools.style.margin = '12px 0';\n      var status = document.createElement('p');\n      status.className = 'vd-tx2';\n      status.setAttribute('role', 'status');\n      status.setAttribute('aria-live', 'polite');\n      var retry = document.createElement('button');\n      retry.type = 'button';\n      retry.className = 'vd-btn vd-btn--sm';\n      retry.textContent = 'Повторить загрузку макета';\n      retry.setAttribute('data-proposal-retry', '');\n      retry.hidden = true;\n      var host = document.createElement('div');\n      host.setAttribute('data-proposal-host', '');\n      tools.appendChild(status);\n      tools.appendChild(retry);\n      box.appendChild(notice);\n      box.appendChild(tools);\n      box.appendChild(host);\n      var state = { frame: null, status: status, retry: retry, ready: false, timer: null };\n      active = state;\n      function load() {\n        window.clearTimeout(state.timer);\n        while (host.firstChild) host.removeChild(host.firstChild);\n        var frame = document.createElement('iframe');\n        frame.className = 'vd-proposal-frame';\n        frame.title = 'Макет админки, пакет 30 — вымышленные данные';\n        frame.setAttribute('sandbox', 'allow-scripts');\n        frame.setAttribute('referrerpolicy', 'no-referrer');\n        frame.setAttribute('aria-busy', 'true');\n        frame.style.cssText = 'display:block;width:100%;height:78vh;min-height:520px;border:1px solid var(--line);border-radius:12px;background:var(--bg)';\n        frame.style.visibility = 'hidden';\n        frame.setAttribute('aria-hidden', 'true');\n        state.frame = frame;\n        state.ready = false;\n        status.textContent = 'Загружаем макет…';\n        status.setAttribute('data-proposal-state', 'loading');\n        retry.hidden = true;\n        frame.src = '/admin2/proposal-frame.php?embed=1&theme=' + theme();\n        host.appendChild(frame);\n        state.timer = window.setTimeout(function () {\n          if (active !== state || state.ready || !host.isConnected) return;\n          status.textContent = 'Не удалось загрузить макет. Повторите загрузку; если сеанс закончился, снова откройте админку.';\n          status.setAttribute('data-proposal-state', 'unavailable');\n          retry.hidden = false;\n          frame.style.visibility = 'hidden';\n          frame.setAttribute('aria-hidden', 'true');\n        }, 12000);\n        if (VD.state && Array.isArray(VD.state.timers)) VD.state.timers.push(state.timer);\n      }\n      retry.addEventListener('click', load);\n      load();\n    }\n    if (!VD.registerScreen('proposal', screen)) return;\n    window.addEventListener('message', receive);\n    if (window.MutationObserver) new MutationObserver(sendTheme).observe(document.documentElement,\n      { attributes: true, attributeFilter: ['data-theme'] });\n    if (window.matchMedia) {\n      var media = window.matchMedia('(prefers-color-scheme: light)');\n      if (media.addEventListener) media.addEventListener('change', sendTheme);\n      else if (media.addListener) media.addListener(sendTheme);\n    }\n    if (VD.state && VD.state.screen === 'proposal' && VD.rerender) VD.rerender();\n  }\n  if (window.VSDash) install(window.VSDash);\n  else (window.VSDashPlugins = window.VSDashPlugins || []).push(install);\n})();\n","php_header":"<?php\n/** AP-125. Authenticated, isolated package-30 mock; no business API operations. */\ndeclare(strict_types=1);\nini_set('display_errors', '0');\ndefine('VSL_NO_JSON', true);\nrequire_once $_SERVER['DOCUMENT_ROOT'] . '/bootstrap.php';\nrequire_once $_SERVER['DOCUMENT_ROOT'] . '/lib/dash/VsDashAccess.php';\nheader('Content-Type: text/html; charset=UTF-8');\nheader('Cache-Control: no-store, private');\nheader('X-Robots-Tag: noindex, nofollow');\nheader('X-Content-Type-Options: nosniff');\nheader('X-Frame-Options: SAMEORIGIN');\nheader('Referrer-Policy: no-referrer');\nif (!vsdOn() || !function_exists('currentAdmin') || !currentAdmin()) {\n    http_response_code(404); exit('Страница не найдена');\n}\n$A = vsdAdmin();\nif ($A['role'] !== 'owner' || !empty($A['view_as'])) {\n    http_response_code(404); exit('Страница не найдена');\n}\nvsdGate($A, 'login', false);\n$method = strtoupper((string)($_SERVER['REQUEST_METHOD'] ?? 'GET'));\nif ($method !== 'GET' && $method !== 'HEAD') {\n    header('Allow: GET, HEAD'); http_response_code(405); exit('Метод не поддерживается');\n}\n$nonce = base64_encode(random_bytes(18));\nheader(\"Content-Security-Policy: default-src 'none'; script-src 'nonce-$nonce'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; font-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'; sandbox allow-scripts\");\nif ($method === 'HEAD') exit;\n// The following immutable payload is generated from the pinned package-30 demo.\n","php_suffix":"if ($html === false || $bridge === false) {\n    http_response_code(503); exit('Макет временно недоступен');\n}\n$nonceAttr = htmlspecialchars($nonce, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');\n$scripts = 0;\n$html = preg_replace('/<script(?=\\s|>)/i', '<script nonce=\"' . $nonceAttr . '\"', $html, -1, $scripts);\nif ($html === null || $scripts !== 3) {\n    http_response_code(503); exit('Макет временно недоступен');\n}\n$bodies = 0;\n$html = str_replace('</body>', '<script nonce=\"' . $nonceAttr . '\">' . $bridge . '</script></body>', $html, $bodies);\nif ($bodies !== 1) {\n    http_response_code(503); exit('Макет временно недоступен');\n}\necho $html;\n","bridge":"/* AP-125: payload-loaded signal, not a substitute for interactive acceptance. */\n(function () {\n  'use strict';\n  if (window.parent === window) return;\n  function loaded() {\n    var screens = document.querySelectorAll('section.scr[id^=\"s-\"]');\n    var navigation = document.querySelectorAll('#nav button[data-go]');\n    if (screens.length !== 21 || navigation.length !== 21 ||\n        !document.querySelector('#s-today.on')) return;\n    window.parent.postMessage({\n      type: 'viksale-proposal-ready', version: 1, screens: 21, navigation: 21\n    }, '*');\n  }\n  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', loaded, { once: true });\n  else loaded();\n})();\n","notice":"<p id=\"ap125-mock-notice\" role=\"note\" class=\"note\"><b>Макет-предложение, пакет 30.</b> Данные вымышлены. Кнопки показывают демонстрационные сценарии: они не изменяют сайт и не отправляют сообщения.</p>"}


def require(value, code):
    if not value:
        raise AssertionError(code)


def pin(data):
    return {"size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


class Markup(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.screens, self.nav, self.scripts = [], [], 0
        self.in_nav = False

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        require(tag not in {"iframe", "object", "embed", "form", "base"}, "demo_active_element")
        for key in ("src", "href", "action"):
            if key in attrs:
                require((attrs[key] or "").startswith("data:image/"), "demo_external_attribute")
        if tag == "script":
            require("src" not in attrs and "nonce" not in attrs, "demo_script_attribute")
            self.scripts += 1
        if tag == "nav" and attrs.get("id") == "nav":
            self.in_nav = True
        if tag == "button" and self.in_nav and "data-go" in attrs:
            self.nav.append(attrs["data-go"])
        if tag == "section" and "scr" in attrs.get("class", "").split():
            self.screens.append(attrs.get("id", ""))

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_nav = False


def validate_svg(raw):
    require(b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(), "svg_entities")
    root = ET.fromstring(raw)
    allowed = {"svg", "defs", "g", "path", "circle", "text", "use", "rect"}
    require(root.tag.rsplit("}", 1)[-1] == "svg", "svg_root")
    for node in root.iter():
        require(node.tag.rsplit("}", 1)[-1] in allowed, "svg_active_element")
        for name, value in node.attrib.items():
            name = name.rsplit("}", 1)[-1]
            require(not name.lower().startswith("on"), "svg_event_attribute")
            if name.lower() == "href":
                require(value.startswith("#"), "svg_external_href")
            for match in re.findall(r"url\((.*?)\)", value, re.I):
                require(match.strip(" \t\r\n\"'").startswith("#"), "svg_external_url")


def checked_input(source, descriptor):
    path = source / descriptor["name"]
    require(not path.is_symlink() and not (hasattr(path, "is_junction") and path.is_junction()), "input_link")
    require(path.resolve().parent == source and path.is_file(), "input_path")
    info = path.stat()
    require(stat.S_ISREG(info.st_mode) and info.st_size == descriptor["size_bytes"], "input_size")
    with path.open("rb") as stream:
        data = stream.read(descriptor["size_bytes"] + 1)
    require(pin(data) == {key: descriptor[key] for key in ("size_bytes", "sha256")}, "input_pin")
    return data


def write_new(root, relative, data):
    target = root.joinpath(*relative.split("/"))
    require(target.resolve().is_relative_to(root), "output_path")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(data)
    require(pin(target.read_bytes()) == pin(data), "output_readback")


def run_ap125_build(input_dir, destination):
    expected = {
        "CLOUD_AGENT_STREAM_ID": "stream_224b355297",
        "CLOUD_AGENT_REPOSITORY": "Garik1974/chatgpt-cloud-agent",
        "CLOUD_AGENT_BRANCH": "main",
        "CLOUD_AGENT_SITE_URL": SITE,
    }
    require(all((os.environ.get(k, "").rstrip("/") if k == "CLOUD_AGENT_SITE_URL" else os.environ.get(k, "")) == v
                for k, v in expected.items()), "context_mismatch")
    source, output = Path(input_dir).resolve(), Path(destination).resolve()
    job_input = Path(os.environ["CLOUD_AGENT_INPUT_DIR"]).resolve()
    job_output = Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"]).resolve()
    require(source.is_dir() and source.is_relative_to(job_input), "input_scope")
    require((output.is_relative_to(job_input) or output.is_relative_to(job_output)) and output != source, "output_scope")
    require(not output.exists(), "output_exists")
    data = {row["name"]: checked_input(source, row) for row in PINS}
    demo = data["package30-demo.html"].decode("utf-8")
    original_scripts = re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", demo, re.I)
    markup = Markup()
    markup.feed(demo)
    require(markup.scripts == len(original_scripts) == 3, "demo_script_count")
    require(len(markup.screens) == len(set(markup.screens)) == 21, "demo_screen_count")
    require(len(markup.nav) == len(set(markup.nav)) == 21 and
            set(markup.screens) == {"s-" + key for key in markup.nav}, "demo_nav_contract")
    require(not re.search(r"\b(?:fetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon|document\.cookie)", demo),
            "demo_business_network")
    require("try{localStorage.setItem('vsAdmTheme',t)}catch(e){}" in demo and
            "try{saved=localStorage.getItem('vsAdmTheme')||'dark'}catch(e){}" in demo, "storage_fallback_contract")
    validate_svg(data["vs-bg-pattern.svg"])
    css_url = 'url("../img/brand/vs-bg-pattern.svg")'
    require(demo.count(css_url) == 1 and demo.count('<main class="main">') == 1 and
            demo.count("</body>") == 1, "demo_transform_anchors")
    adapted = demo.replace(css_url, 'url("data:image/svg+xml;base64,' +
                           base64.b64encode(data["vs-bg-pattern.svg"]).decode("ascii") + '")')
    adapted = adapted.replace('<main class="main">', '<main class="main">\n' + PARTS["notice"])
    require(re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", adapted, re.I) == original_scripts,
            "original_scripts_changed")
    for quote, value in re.findall(r"url\(\s*([\"']?)(.*?)\1\s*\)", adapted, re.I):
        require(value.startswith("data:image/"), "remaining_external_css_resource")
    endpoint = (PARTS["php_header"] + "$html = base64_decode('" +
                base64.b64encode(adapted.encode("utf-8")).decode("ascii") + "', true);\n" +
                "$bridge = base64_decode('" + base64.b64encode(PARTS["bridge"].encode("utf-8")).decode("ascii") +
                "', true);\n" + PARTS["php_suffix"])

    index = data["index.php"].decode("utf-8")
    guard = ("if ($s === 'proposal' && ($A['role'] !== 'owner' || !empty($A['view_as']))) {\n"
             "    http_response_code(404); exit('Страница не найдена');\n}\n")
    require(index.count("$A = vsdAdmin();\n") == 1 and "'proposal' => 'Макет-предложение (пакет 30)'" in index,
            "index_transform_anchor")
    index = index.replace("$A = vsdAdmin();\n", "$A = vsdAdmin();\n" + guard)

    menu = json.loads(data["menu59.json"])
    items = [item for group in menu["groups"] for item in group["items"]]
    require(len(items) == 128 and sum(not item.get("nomenu") for item in items) == 126, "menu_count")
    keys = [item["key"] for item in items]
    require(len(set(keys)) == 128 and keys.count("proposal") == 1, "menu_keys")
    for group in menu["groups"]:
        for number, item in enumerate(group["items"]):
            if item["key"] != "proposal":
                continue
            require(item["url"] == "/admin2/?s=map" and item["roles"] == ["owner"] and
                    "owner_only" not in item, "proposal_original_menu")
            changed = {}
            for key, value in item.items():
                changed[key] = "/admin2/?s=proposal" if key == "url" else value
                if key == "url":
                    changed["owner_only"] = True
            group["items"][number] = changed

    checklist = data["admin-checklist.html"].decode("utf-8")
    match = re.search(r'<article class="checklist-item" data-key="proposal">[\s\S]*?</article>', checklist)
    require(match is not None and match.group().count("/admin2/?s=map") == 2, "checklist_transform_anchor")
    after_checklist = (checklist[:match.start()] +
                       match.group().replace("/admin2/?s=map", "/admin2/?s=proposal") +
                       checklist[match.end():])
    before_keys = re.findall(r'<article class="checklist-item" data-key="([^"]+)">', checklist)
    require(len(before_keys) == len(set(before_keys)) == 126 and
            re.findall(r'<article class="checklist-item" data-key="([^"]+)">', after_checklist) == before_keys,
            "checklist_keys")
    require(re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", checklist, re.I) ==
            re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", after_checklist, re.I), "checklist_scripts")

    after = {
        "admin2/index.php": index.encode("utf-8"),
        "lib/dash/menu59.json": json_bytes(menu),
        "admin-checklist.html": after_checklist.encode("utf-8"),
        "admin2/assets/vs-dash-proposal.js": PARTS["plugin"].encode("utf-8"),
        "admin2/proposal-frame.php": endpoint.encode("utf-8"),
    }
    for path, expected_pin in EXACT_AFTER.items():
        require(pin(after[path]) == expected_pin, "recovered_after_pin_mismatch")
    inputs = {
        "plugin.js": after["admin2/assets/vs-dash-proposal.js"],
        "proposal-frame.php": after["admin2/proposal-frame.php"],
        "menu-before.json": data["menu59.json"], "menu-after.json": after["lib/dash/menu59.json"],
        "checklist-before.html": data["admin-checklist.html"], "checklist-after.html": after["admin-checklist.html"],
    }
    output.mkdir(parents=True, exist_ok=False)
    for path, raw in after.items():
        write_new(output, "after/" + path, raw)
    for name, raw in inputs.items():
        write_new(output, "acceptance_inputs/" + name, raw)
    acceptance_manifest = {
        "schema": "ap125-selenium-inputs/v1", "stage_id": "AP-125",
        "source_repository": REPOSITORY, "source_ref": REF, "status": "prepared_recovery_r2_not_deployed",
        "files": {name: pin(raw) for name, raw in inputs.items()},
    }
    write_new(output, "acceptance_inputs/manifest.json", json_bytes(acceptance_manifest))
    integration = ('Fresh layout required; this builder does not change layout/core.\n'
                   '<script src="/admin2/assets/vs-dash-proposal.js?v=125.20261125.r2" nonce="<?= $n ?>"></script>\n'
                   'Install this script after the VSDash core with the existing layout nonce.\n')
    write_new(output, "LAYOUT_INTEGRATION.txt", integration.encode("utf-8"))
    report = {
        "schema": "viksale-ap125-recovery-build/v2", "stage_id": "AP-125",
        "status": "prepared_not_php_or_browser_verified", "source_repository": REPOSITORY, "source_ref": REF,
        "inputs": PINS, "outputs": {path: pin(raw) for path, raw in after.items()},
        "exact_original_outputs": sorted(EXACT_AFTER), "endpoint_revision": "recovery_r2",
        "demo_original_scripts_byte_identical": True, "checklist_scripts_keys_byte_identical": True,
        "checklist_url_replacements": 2, "native_screens": 21, "site_writes": False,
        "layout_changed": False, "php_lint": "pending", "browser_acceptance": "pending",
        "endpoint_replaces_old_sha": "a9382ae943c40769051fd11c674b1784829fb8fdc48ff24b162a080ba30d1c07",
    }
    write_new(output, "build_report.json", json_bytes(report))
    return report


if __name__ == "__main__":
    import sbx
    result = run_ap125_build(os.environ["CLOUD_AGENT_INPUT_DIR"],
                            Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"]) / "ap125-recovery-r2")
    print(json.dumps({"status": result["status"], "stage_id": "AP-125", "site_writes": False}))
