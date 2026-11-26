"""AP-001 native-browser fixture; preparation is not browser/live acceptance.

Entry: run_today_fixture(driver, out, inputs_dir=None).
The caller exclusively owns the existing Cloud Agent Chrome profile/driver,
capability checks, and shutdown. This module creates only owned loopback tabs.
It neither imports sbx nor constructs a driver, publishes a job, requests the
site, reads cookies, sends mail, nor changes production files/database.

Full, pinned application core + Kit/lists/users execute unchanged against the
bounded synthetic GET API. The core adds the accepted Today-only interval ownership fix to the four original fixes.
Timer and time-format instrumentation observes native behavior without replacing
Date, accelerating time, changing document.hidden, or invoking app callbacks.
The prior native fixture observed two startup Today intervals; R2 keeps the exact-one gate and waits for settled sidebar geometry.
"""

import hashlib
import json
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


PINS = {
    "vs-dash.min.js": (175896, "5c523ab06a36c79403bc1b68568441516cbb384777042cc0d1b84119efa92b3e"),
    "vs-dash-kit.min.js": (33297, "2f92bd239c939dbf845e54daf9079ce0fe6df3bb5b29ef2d23cecc22cc75ccbe"),
    "vs-dash-lists.min.js": (38588, "c1350d4066076bf2fcb0f242dd35c81d0b8897f8cdeb378ba0b824aea28e7a5e"),
    "vs-dash-users.min.js": (52339, "8b2c59cbabc4951b6ddd4fb361e37b773c48795d3d194bad8f2c593f34e6d03a"),
    "vs-dash.min.css": (37392, "d66ed819798a872c3180820b3d52bff7f9631dc19bf572238688feeaeb409d8a"),
    "vs-dash-kit.min.css": (8052, "cf62efff58e881cd2875518870832eebf3cc915ca486ce44bde371329ac20130"),
    "menu59.json": (78042, "d79047918de3b450eb466972ed0db8caf088a535625fa5e5de66e957d2bb621d"),
    "acceptance_support_r5.py": (64835, "b999ecf240260f1e77fb00e05bd6fd3b4104565ad9e0c4d538d1e371bcbb69b5"),
}
NOTICE = "AP-001: тестовые данные. Проверка интерфейса без подключения к сайту."
BADGES = {"items": {}, "problems": 0, "notify_unread": 0,
          "gate": {"setup": False, "ok": {"login": True, "finance": False}, "fin_allowed": False}}
TODAY = {
    "online": {"total": 3, "guests": 2, "users": 1}, "reg_today": 4,
    "users_in_today": 5, "avg_time_sec": None,
    "avg_note": "Сбор времени пока не подключён", "ads_today": 7,
    "ads_moder": 2, "ads_by_hour": [7 if hour == 9 else 0 for hour in range(24)],
    "sus_uid": [{"uid": 12, "name": "AP001 synthetic user 12", "n": 6}],
    "sus_ip": [{"net": "AP001 synthetic network", "accounts": 2, "n": 7}],
    "clicks": {"total": 4, "top": "AP001 fixture",
               "by_campaign": [{"name": "AP001 fixture", "dest": "example.invalid", "clicks": 4}]},
    "orders_today": 1, "problems": [], "badges": BADGES,
    "data_status": {key: ("unavailable" if key == "avg_time_sec" else "ok") for key in
                    ("online", "reg_today", "users_in_today", "avg_time_sec", "ads_today", "ads_moder",
                     "ads_by_hour", "suspicious", "clicks", "orders_today", "problems")},
}


# Installed before the four actual defer scripts, on the owned loopback tab only.
# Native timer IDs remain native IDs and native callbacks retain this/arguments.
# Snapshots contain controlled enums, counters, and the synthetic clock only.
OBSERVE_JS = r"""
(() => {
  'use strict';
  if(window.__ap001Observe)return;
  const originalSet=window.setInterval, originalClear=window.clearInterval,
        originalFormat=Date.prototype.toLocaleTimeString;
  const timers=new Map();
  const clockSamples=[];
  let trustedClicks=0, untrustedClicks=0, trustedChanges=0,
      hiddenTransitions=0, visibleTransitions=0, clockCalls=0, clock=null;
  window.setInterval=function(callback, delay, ...args) {
    const core=String(new Error().stack||'').includes(location.origin+'/assets/vs-dash.min.js:');
    const record={ms:Number(delay),core,active:true,ticks:0,hiddenTicks:0};
    const wrapped=typeof callback==='function'?function(...values){
      record.ticks++;if(document.hidden)record.hiddenTicks++;
      return callback.apply(this,values);
    }:callback;
    const id=originalSet.call(this,wrapped,delay,...args);timers.set(id,record);return id;
  };
  window.clearInterval=function(id){
    const record=timers.get(id);if(record)record.active=false;
    return originalClear.call(this,id);
  };
  Date.prototype.toLocaleTimeString=function(locale,options){
    const result=originalFormat.apply(this,arguments);
    clockCalls++;
    clock={locale:locale==='ru-RU'?'ru-RU':'OTHER',
      explicit_zone:options&&options.timeZone==='Europe/Moscow'?'Europe/Moscow':'OTHER',
      text:/^\d{1,2}:\d{2}:\d{2}$/.test(result)?result:'OTHER'};
    clockSamples.push({...clock});if(clockSamples.length>4)clockSamples.shift();
    return result;
  };
  document.addEventListener('click',e=>{
    if(!e.target.closest||!e.target.closest('#vdContent,#vdSide,#vdTop'))return;
    if(e.isTrusted)trustedClicks++;else untrustedClicks++;
  },true);
  document.addEventListener('change',e=>{if(e.isTrusted&&e.target.closest('#vdContent'))trustedChanges++;},true);
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden)hiddenTransitions++;else visibleTransitions++;
  });
  window.__ap001Observe={snapshot(){
    const all=[...timers.values()], core20=all.filter(t=>t.core&&t.ms===20000),
          active=core20.filter(t=>t.active), state=window.VSDash?.state;
    const nativeState=(state?.timers||[]).map(id=>timers.get(id));
    return {core20_created:core20.length,core20_active:active.length,
      core20_cleared:core20.filter(t=>!t.active).length,
      core20_ticks:core20.reduce((n,t)=>n+t.ticks,0),
      core20_hidden_ticks:core20.reduce((n,t)=>n+t.hiddenTicks,0),
      active20_min_ticks:active.length?Math.min(...active.map(t=>t.ticks)):null,
      core30_active:all.filter(t=>t.core&&t.ms===30000&&t.active).length,
      other20_active:all.filter(t=>!t.core&&t.ms===20000&&t.active).length,
      state_timer_count:nativeState.length,
      state_active_core20:nativeState.filter(t=>t?.core&&t.active&&t.ms===20000).length,
      state_timer_unique:new Set(state?.timers||[]).size===nativeState.length,
      live:state?.live===true,hidden:document.hidden,hidden_transitions:hiddenTransitions,
      visible_transitions:visibleTransitions,trusted_clicks:trustedClicks,
      untrusted_clicks:untrustedClicks,trusted_changes:trustedChanges,
      clock_calls:clockCalls,clock,clock_samples:clockSamples.map(item=>({...item})),
      default_timezone:Intl.DateTimeFormat().resolvedOptions().timeZone};
  }};
})();
"""


STATE_JS = r"""
const main=document.getElementById('vdContent'), head=main?.querySelector('.vd-today-toolbar');
const tiles=[...document.querySelectorAll('#vdContent .vd-today .vd-tile')].map(e=>({
  label:e.querySelector('.vd-tile__l')?.textContent.trim(),
  value:e.querySelector('.vd-tile__v')?.textContent.trim(),
  note:e.querySelector('.vd-tile__s')?.textContent.trim()}));
const details=main?.querySelector('.vd-hourly-details'), wrap=details?.querySelector('.vd-hourly-table-wrap');
return {ready:document.readyState==='complete',fixture_notice:document.getElementById('ap001-fixture-notice')?.textContent,
  expected_origin:location.origin===arguments[0],owner:document.querySelector('[data-vd-root]')?.dataset.role==='owner',
  demo:document.querySelector('[data-vd-root]')?.hasAttribute('data-demo'),screen:window.VSDash?.state?.screen,
  scripts:[...document.querySelectorAll('script[src]')].map(e=>new URL(e.src).pathname),
  kit:!!window.VSDashKit?.cfg('ads')&&!!window.VSDashKit?.cfg('users'),tiles,
  toolbar:head?.children[1]?.textContent||'',checked:head?.querySelector('input[type=checkbox]')?.checked??null,
  hour_rows:main?.querySelectorAll('.vd-hourly-table tbody tr').length||0,
  hour_values:[...main?.querySelectorAll('.vd-hourly-table tbody td')||[]].map(e=>e.textContent.trim()),
  details_open:!!details?.open,table_scroll:wrap?.scrollTop||0,
  table_focused:!!wrap&&document.activeElement===wrap,
  observer:window.__ap001Observe?.snapshot()||null,
  guard:window.__ap125Guard?.snapshot()||null};
"""


GEOMETRY_JS = r"""
const main=document.getElementById('vdContent'), root=document.documentElement,
      shell=document.querySelector('[data-vd-root]'), side=document.getElementById('vdSide'),
      button=[...main.querySelectorAll('button')].find(e=>e.textContent.trim()==='Все подозрительные за сегодня'),
      r=button.getBoundingClientRect(), sr=side.getBoundingClientRect(), mr=main.getBoundingClientRect();
const rect=e=>[e.left,e.top,e.right,e.bottom,e.width,e.height];
let points=0,covered=0,sidebarCovered=0;
for(const tile of main.querySelectorAll('.vd-tile')){
  const tr=tile.getBoundingClientRect();
  const x=tr.left+Math.min(12,tr.width/2),y=tr.top+Math.min(12,tr.height/2);
  if(x<0||x>=innerWidth||y<0||y>=innerHeight)continue;
  points++;const hit=document.elementFromPoint(x,y);
  if(!hit||!main.contains(hit))covered++;
  if(hit&&side.contains(hit))sidebarCovered++;
}
return {width:innerWidth,document_width:root.scrollWidth,main_client:main.clientWidth,main_scroll:main.scrollWidth,
  button_left:r.left,button_right:r.right,button_width:r.width,button_client:button.clientWidth,button_scroll:button.scrollWidth,
  tiles:main.querySelectorAll('.vd-tile').length,hour_rows:main.querySelectorAll('.vd-hourly-table tbody tr').length,
  theme:root.dataset.theme,background:getComputedStyle(main.querySelector('.vd-tile')).backgroundColor,
  sidebar_closed:!shell.classList.contains('is-menu'),sidebar_right:sr.right,
  sidebar_box:rect(sr),main_box:rect(mr),button_box:rect(r),
  content_hit_points:points,content_covered_points:covered,sidebar_covered_points:sidebarCovered};
"""


def _wait_layout_stable(run, width, theme):
    last = None
    stable = []
    count = 0
    started = time.monotonic()

    def sample(_driver):
        nonlocal last, stable, count
        value = run.driver.execute_script(GEOMETRY_JS)
        count += 1
        run.report["pending_layout_observation"] = {"width_target": width, "theme_target": theme,
                                                     "sample_count": count, **value}
        # Include side/main/button boxes, scroll sizes and palette; no transition
        # override, no sleep-based assumption, no ignoring a visible sidebar.
        signature = json.dumps(value, sort_keys=True)
        valid = (value["width"] == width and value["theme"] == theme and
                 value["content_hit_points"] > 0 and value["content_covered_points"] == 0 and
                 value["sidebar_covered_points"] == 0 and
                 (width > 1023 or (value["sidebar_closed"] and value["sidebar_right"] <= 0)))
        boxes = {key: value[key] for key in ("sidebar_box", "main_box", "button_box")}
        stable = stable + [boxes] if valid and signature == last else ([boxes] if valid else [])
        last = signature
        if len(stable) < 3:
            return False
        value.update(stable_box_samples=stable[-3:], geometry_sample_count=count,
                     geometry_stable_samples=3, geometry_settle_seconds=round(time.monotonic() - started, 3))
        run.report.pop("pending_layout_observation", None)
        return value

    return run.wait.until(sample)


def _assert(ok, name):
    if not ok:
        raise AssertionError(name)


def _inputs(directory):
    base = Path(directory) if directory else Path(__file__).resolve().parent / "inputs"
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    _assert(manifest.get("schema") == "ap001-browser-fixture-inputs/v1" and
            manifest.get("scope") == "local_fixture_only_not_live", "input_manifest_scope")
    _assert(set(manifest.get("files", {})) == set(PINS), "input_manifest_exact_files")
    result = {}
    for name, (size, sha) in PINS.items():
        raw = (base / name).read_bytes()
        _assert(len(raw) == size and hashlib.sha256(raw).hexdigest() == sha, "pinned_" + name.replace(".", "_"))
        _assert(manifest["files"][name]["size_bytes"] == size and manifest["files"][name]["sha256"] == sha,
                "manifest_pin_" + name.replace(".", "_"))
        result[name] = raw
    return result


class _Fixture:
    """Only fixed in-memory assets and enumerated synthetic read endpoints."""

    def __init__(self, data):
        self.lock = threading.Lock()
        self.requests = []
        self.rejected = 0
        self.write_attempts = 0
        self.fail_today = False
        self.server = None
        self.thread = None
        menu = json.loads(data["menu59.json"])
        groups = []
        for group in menu["groups"]:
            selected = [item for item in group.get("items", []) if item.get("key") in {"today", "ads", "users"}]
            if selected:
                groups.append({**group, "items": selected})
        _assert(sorted(item["key"] for group in groups for item in group["items"]) == ["ads", "today", "users"],
                "three_actual_menu_entries")
        self.menu = json.dumps({**menu, "groups": groups}, ensure_ascii=False).replace("<", "\\u003c")
        self.assets = {"/assets/" + name: (raw, "text/css" if name.endswith(".css") else "text/javascript")
                       for name, raw in data.items() if name.endswith((".js", ".css"))}
        self.assets["/assets/logo.svg"] = (b'<svg xmlns="http://www.w3.org/2000/svg" width="133" height="40"><text x="0" y="28" fill="gray">AP001 fixture</text></svg>', "image/svg+xml")
        self.html = ('''<!doctype html><html lang="ru" data-theme="dark"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AP-001 fixture</title>
<link rel="icon" href="data:,">
<link rel="stylesheet" href="/assets/vs-dash.min.css"><link rel="stylesheet" href="/assets/vs-dash-kit.min.css">
</head><body class="vd-body"><div class="vd-demo" id="ap001-fixture-notice">''' + NOTICE + '''</div>
<div class="vd" data-vd-root data-api="/api/dash" data-kit-api="/api/dash-kit" data-role="owner" data-screen="today" data-refresh="20"
data-logo="/assets/logo.svg" data-logo-light="/assets/logo.svg"><div class="vd-app">
<aside class="vd-side" id="vdSide" aria-label="Меню админки"></aside><div class="vd-scrim"></div>
<div class="vd-main"><header class="vd-top" id="vdTop"></header><main class="vd-content" id="vdContent"></main></div>
</div></div><script type="application/json" id="vdMenu">''' + self.menu + '''</script>
<script defer src="/assets/vs-dash.min.js"></script><script defer src="/assets/vs-dash-kit.min.js"></script>
<script defer src="/assets/vs-dash-lists.min.js"></script><script defer src="/assets/vs-dash-users.min.js"></script>
</body></html>''').encode("utf-8")

    def snapshot(self):
        with self.lock:
            return {"requests": [dict(row) for row in self.requests], "rejected_count": self.rejected,
                    "write_attempt_count": self.write_attempts}

    def count(self, action="today", screen=None):
        return sum(row["action"] == action and (screen is None or row.get("screen") == screen)
                   for row in self.snapshot()["requests"])

    def set_failure(self, enabled):
        with self.lock:
            self.fail_today = bool(enabled)

    def response(self, method, target):
        """No raw URL, headers, cookies, unknown key/value, or response logging."""
        payload, mime, status = {"error": {"message": "Fixture rejected request"}}, "application/json", 403
        parsed = urlsplit(target)
        try:
            qs = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=20)
        except ValueError:
            qs = None
        safe = (not parsed.scheme and not parsed.netloc and len(target) < 1500 and qs is not None and
                all(len(values) == 1 for values in qs.values()))
        q = {key: values[0] for key, values in qs.items()} if safe else {}
        known = False
        if method == "GET" and safe:
            if parsed.path == "/admin2/" and set(q) <= {"s"} and q.get("s", "today") == "today":
                return 200, "text/html", self.html
            if parsed.path in self.assets and not q:
                raw, content_type = self.assets[parsed.path]
                return 200, content_type, raw
            action = q.get("action")
            if parsed.path == "/api/dash" and set(q) == {"action"} and action in {"today", "badges"}:
                known = True
                with self.lock:
                    failed = action == "today" and self.fail_today
                    self.requests.append({"action": action, "outcome": "503" if failed else "200"})
                status = 503 if failed else 200
                payload = {"error": {"message": "AP001 synthetic API temporarily unavailable"}} if failed else (TODAY if action == "today" else BADGES)
            elif parsed.path == "/api/dash-kit":
                screen = q.get("screen")
                if action == "views" and set(q) == {"action", "screen"} and screen == "ads":
                    known, status, payload = True, 200, {"items": []}
                elif (action == "list" and screen == "ads" and
                      set(q) <= {"action", "screen", "page", "sort", "period", "flag"} and
                      q.get("page") == "1" and q.get("sort") == "new" and
                      q.get("period") in {"today", "7"} and q.get("flag") == "sus"):
                    known, status, payload = True, 200, {"items": [], "total": 0, "pages": 1, "counts": {}}
                elif action == "card" and set(q) == {"action", "screen", "id"} and screen == "users" and q.get("id") == "12":
                    known, status, payload = True, 200, {"ok": True, "item": {"id": 12, "name": "AP001 synthetic user 12", "vsid": "AP001-USER-12", "status": "active"}}
                if known:
                    with self.lock:
                        # Every value here has already matched a finite enum above.
                        self.requests.append({key: q[key] for key in ("action", "screen", "id", "period", "flag") if key in q})
        if not known:
            with self.lock:
                self.rejected += 1
                self.write_attempts += method not in {"GET", "HEAD"}
        return status, mime, json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def start(self):
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def answer(self):
                status, mime, raw = fixture.response(self.command, self.path)
                self.send_response(status)
                self.send_header("Content-Type", mime + ("; charset=utf-8" if mime != "image/svg+xml" else ""))
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; font-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(raw)

            do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = answer

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return "http://127.0.0.1:" + str(self.server.server_address[1])

    def close(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.thread:
            self.thread.join(timeout=5)
            _assert(not self.thread.is_alive(), "loopback_thread_stopped")


def run_today_fixture(driver, out, inputs_dir=None):
    """Uses caller's existing Selenium driver; no automatic retry or live call."""
    data = _inputs(inputs_dir)
    support = types.ModuleType("ap001_pinned_ap125_support")
    exec(compile(data["acceptance_support_r5.py"], "acceptance_support_r5.py", "exec"), support.__dict__)
    run = support._Run(driver, out, "ap001_fixture")
    run.report.update(schema="viksale-today-browser-fixture/v1", stage_id="AP-001",
                      scope="synthetic_loopback_not_live", revision="R2", native_before_job="da5fe7b47c5443a49917fb6b68e218bb", installed=False, site_requests=False,
                      full_runtime_scripts=True, menu_subset=["today", "ads", "users"],
                      theme_scope="CSS presentation only; preference save not exercised",
                      gated_destinations="existing isolated fixture only; no native gate submission",
                      metric_collection_enabled=False, test_groups=[], timer_observations=[],
                      source_pins={name: {"size_bytes": pair[0], "sha256": pair[1]} for name, pair in PINS.items()})

    def save_report():
        (run.output / "ap001_browser_fixture_report.json").write_text(
            json.dumps(run.report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    run.save_report = save_report
    fixture = _Fixture(data)
    observe_preload = None
    blank_handle = None
    origin = None

    def state():
        return driver.execute_script(STATE_JS, origin)

    def observer():
        return driver.execute_script("return window.__ap001Observe?.snapshot()||null;")

    def note_timer(label):
        observed = observer()
        run.report["timer_observations"].append({"phase": label, **observed})
        return observed

    def button(text, scope="#vdContent"):
        matches = [e for e in driver.find_elements(run.By.CSS_SELECTOR, scope + " button") if e.text.strip() == text]
        run.check(len(matches) == 1, run.phase + "_one_button")
        return matches[0]

    def ready():
        return run.wait.until(lambda _d: (lambda s: s if s["ready"] and s["kit"] and len(s["tiles"]) == 9 else False)(state()))

    def poll_wait(predicate, seconds=32):
        from selenium.webdriver.support.ui import WebDriverWait
        return WebDriverWait(driver, seconds, poll_frequency=0.2).until(lambda _d: predicate())

    def toggle(value):
        element = driver.find_element(run.By.CSS_SELECTOR, ".vd-today-toolbar input[type=checkbox]")
        if element.is_selected() != value:
            run.click(driver.find_element(run.By.CSS_SELECTOR, ".vd-today-toolbar label.vsl-switch"))
        run.check(element.is_selected() == value, run.phase + "_native_switch_value")
        text = "автообновление включено" if value else "автообновление выключено"
        run.check(text in state()["toolbar"], run.phase + "_immediate_refresh_label")

    def nav_today():
        link = driver.find_element(run.By.CSS_SELECTOR, '#vdSide a[data-key="today"]')
        if not link.is_displayed():
            run.click(driver.find_element(run.By.CSS_SELECTOR, 'button[aria-label="Открыть меню"]'))
        run.click(link)
        return ready()

    def manual_success():
        count = fixture.count()
        completed = observer()["clock_calls"]
        run.click(button("Обновить"))
        poll_wait(lambda: fixture.count() > count and observer()["clock_calls"] > completed and
                  state()["toolbar"].startswith("Обновлено:"))
        run.check(fixture.count() == count + 1, run.phase + "_one_manual_GET")

    def group(name):
        run.report["test_groups"].append({"name": name, "passed": True, "scope": "native_browser_synthetic_API"})
        save_report()

    try:
        origin = fixture.start()
        run.open(origin)
        observe_preload = driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": OBSERVE_JS})["identifier"]
        driver.execute_cdp_cmd("Emulation.setTimezoneOverride", {"timezoneId": "UTC"})
        run.phase = "startup"
        driver.get(origin + "/admin2/")
        initial = ready()
        run.check(initial["expected_origin"] and initial["owner"] and initial["demo"] is False and
                  initial["fixture_notice"] == NOTICE, "exact_owned_fixture_not_demo")
        run.check(initial["scripts"] == ["/assets/" + name for name in
                  ("vs-dash.min.js", "vs-dash-kit.min.js", "vs-dash-lists.min.js", "vs-dash-users.min.js")],
                  "four_full_actual_runtime_scripts_in_order")
        start = note_timer("full_core_and_kit_startup")
        run.check(start["core20_active"] >= 1 and start["core30_active"] == 1 and
                  start["state_timer_unique"] and start["state_timer_count"] == start["state_active_core20"] == start["core20_active"],
                  "observed_native_core_intervals_and_state")
        # Do not stop here for a duplicate: preserve the four actual fix results.
        run.report["startup_single_today_interval"] = start["core20_active"] == 1
        # Settle every startup load (including a potential detached first render)
        # before off/error scenarios: a server receipt is not a painted response.
        poll_wait(lambda: observer()["clock_calls"] >= start["core20_created"])
        initial = state()
        run.report["startup_today_GET_count"] = fixture.count()
        save_report()

        run.phase = "values_and_time"
        values = {tile["label"]: tile for tile in initial["tiles"]}
        run.check(initial["hour_rows"] == 24 and initial["hour_values"] == [str(x) for x in TODAY["ads_by_hour"]],
                  "hour_table_24_exact_values_including_zero")
        run.check(values["Среднее время на сайте"]["value"] == "—" and
                  values["Среднее время на сайте"]["note"] == TODAY["avg_note"] and
                  values["Проблемы"]["value"] == "0", "unavailable_average_stays_null_and_true_zero_stays_zero")
        clocks = initial["observer"]["clock_samples"]
        run.check(initial["observer"]["default_timezone"] == "UTC" and clocks and
                  all(clock["locale"] == "ru-RU" and clock["explicit_zone"] == "Europe/Moscow" for clock in clocks) and
                  any(clock["text"] + " МСК" in initial["toolbar"] for clock in clocks),
                  "explicit_Moscow_time_in_UTC_browser")
        group("values_and_explicit_MSK")

        run.phase = "off_manual_and_transient_error"
        toggle(False)
        quiet = fixture.count()
        ticks = observer()["active20_min_ticks"]
        poll_wait(lambda: observer()["active20_min_ticks"] > ticks)
        run.check(fixture.count() == quiet, "actual_interval_ticks_do_not_fetch_while_off")
        manual_success()
        fixture.set_failure(True)
        failed_count = fixture.count()
        run.click(button("Обновить"))
        poll_wait(lambda: fixture.count() > failed_count and state()["toolbar"].startswith("Не удалось обновить данные"))
        failed_state = state()
        run.check(fixture.count() == failed_count + 1 and len(failed_state["tiles"]) == 9 and
                  failed_state["checked"] is False and "автообновление выключено" in failed_state["toolbar"] and
                  "через" not in failed_state["toolbar"], "503_retains_data_and_truthful_off_state")
        fixture.set_failure(False)
        manual_success()
        group("native_off_manual_refresh_and_503_recovery")

        run.phase = "network_route"
        run.click(button("Все подозрительные за сегодня"))
        period_css = '#vdContent select[data-f="period"][aria-label="Подано"]'
        flag_css = '#vdContent select[data-f="flag"][aria-label="Особое"]'
        period = run.wait.until(lambda d: d.find_element(run.By.CSS_SELECTOR, period_css))
        flag = driver.find_element(run.By.CSS_SELECTOR, flag_css)
        poll_wait(lambda: fixture.count("list", "ads") >= 1)
        run.check(period.get_attribute("value") == "today" and flag.get_attribute("value") == "sus", "real_ads_form_consumes_both_today_filters")
        run.check(any(row.get("period") == "today" and row.get("flag") == "sus" for row in fixture.snapshot()["requests"]),
                  "real_kit_list_GET_has_period_and_flag")
        run.click(period)
        period.send_keys(run.Keys.ARROW_DOWN, run.Keys.ENTER)
        poll_wait(lambda: any(row.get("period") == "7" and row.get("flag") == "sus" for row in fixture.snapshot()["requests"]))
        run.check(period.get_attribute("value") == "7", "native_period_selection_updates_real_list_request")
        away = note_timer("ads_after_native_click")
        run.check(away["core20_active"] == 0 and away["state_timer_count"] == 0 and away["core30_active"] == 1,
                  "leaving_today_clears_all_today_intervals_only")
        group("truthful_suspicious_today_route_and_real_filter_form")

        run.phase = "profile_route"
        nav_today()
        run.click(button("Профиль"))
        heading = run.wait.until(lambda d: d.find_element(run.By.CSS_SELECTOR, "#vdContent .vk-card .vk-rh__t > h2"))
        subtitle = driver.find_element(run.By.CSS_SELECTOR, "#vdContent .vk-card .vk-rh__t .vd-mute")
        vsid = driver.find_element(run.By.CSS_SELECTOR, "#vdContent .vk-card dl.vd-kv dd > span.vd-mono")
        run.check(heading.text == "AP001 synthetic user 12" and subtitle.text == "Пользователь № 12" and
                  vsid.text == "AP001-USER-12" and fixture.count("card", "users") == 1 and
                  fixture.count("list", "users") == 0, "real_users_card_for_exact_ID_without_fuzzy_search")
        away = note_timer("users_card_after_native_click")
        run.check(away["core20_active"] == 0 and away["core30_active"] == 1, "profile_transition_clears_today_intervals")
        group("exact_user_card_native_profile_button")

        run.phase = "real_polling_and_hidden_tab"
        nav_today()
        returned = note_timer("returned_today")
        run.check(returned["core20_active"] == 1, "one_today_interval_after_native_return")
        toggle(True)
        before_poll = fixture.count()
        completed_poll = observer()["clock_calls"]
        poll_wait(lambda: fixture.count() > before_poll and observer()["clock_calls"] > completed_poll)
        run.check(fixture.count() == before_poll + 1, "one_actual_20_second_poll_GET")
        before_hidden = note_timer("before_hidden")
        driver.switch_to.new_window("tab")
        blank_handle = driver.current_window_handle
        driver.get("about:blank")
        # Real background tab; no document.hidden override or app callback call.
        hidden_start = time.monotonic()
        hidden_count = fixture.count()
        poll_wait(lambda: time.monotonic() - hidden_start >= 23, seconds=28)
        run.check(fixture.count() == hidden_count, "hidden_tab_makes_no_today_GET")
        driver.switch_to.window(run.owned_handle)
        after_hidden = note_timer("after_real_background_tab")
        run.check(after_hidden["hidden_transitions"] > before_hidden["hidden_transitions"] and
                  after_hidden["visible_transitions"] > before_hidden["visible_transitions"] and
                  after_hidden["core20_hidden_ticks"] > before_hidden["core20_hidden_ticks"],
                  "real_hidden_interval_tick_observed")
        driver.switch_to.window(blank_handle)
        driver.close()
        blank_handle = None
        driver.switch_to.window(run.owned_handle)
        toggle(False)
        group("native_polling_hidden_pause_and_navigation_cleanup")

        run.phase = "responsive_and_themes"
        run.report["layout_observations"] = []
        for width in (1280, 768, 375):
            driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width": width, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
            run.metrics = True
            for theme in ("light", "dark"):
                # Presentation fixture only: native preference UI sends pref_save.
                driver.execute_script("document.documentElement.dataset.theme=arguments[0];document.body.classList.toggle('light-theme',arguments[0]==='light');window.scrollTo(0,0);", theme)
                geometry = _wait_layout_stable(run, width, theme)
                run.report["layout_observations"].append(geometry)
                run.check(geometry["geometry_stable_samples"] == 3 and
                          len(geometry["stable_box_samples"]) == 3 and
                          geometry["stable_box_samples"][0] == geometry["stable_box_samples"][1] == geometry["stable_box_samples"][2],
                          "three_stable_box_samples_" + str(width) + "_" + theme)
                run.check(geometry["content_hit_points"] > 0 and geometry["content_covered_points"] == 0 and
                          geometry["sidebar_covered_points"] == 0 and
                          (width > 1023 or (geometry["sidebar_closed"] and geometry["sidebar_right"] <= 0)),
                          "closed_sidebar_does_not_cover_content_" + str(width) + "_" + theme)
                run.check(geometry["width"] == width and geometry["theme"] == theme and geometry["tiles"] == 9 and geometry["hour_rows"] == 24,
                          "layout_content_" + str(width) + "_" + theme)
                run.check(geometry["document_width"] <= width + 1 and geometry["main_scroll"] <= geometry["main_client"] + 1 and
                          geometry["button_left"] >= -1 and geometry["button_right"] <= width + 1 and
                          geometry["button_width"] > 0 and geometry["button_scroll"] <= geometry["button_client"] + 1,
                          "no_horizontal_overflow_" + str(width) + "_" + theme)
                if (width, theme) in {(1280, "light"), (375, "dark")}:
                    current = state()
                    run.check(current["expected_origin"] and current["fixture_notice"] == NOTICE and len(current["tiles"]) == 9,
                              "synthetic_fixture_screenshot_guard_" + str(width))
                    filename = "ap001_today_" + str(width) + "_" + theme + ".png"
                    raw = driver.get_screenshot_as_png()
                    run.check(raw.startswith(b"\x89PNG\r\n\x1a\n"), "png_signature_" + str(width))
                    (run.output / filename).write_bytes(raw)
                    run.report["screenshots"].append({"path": filename, "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "scope": "synthetic_fixture_viewport_crop"})
        run.check(all(rows[0]["background"] != rows[1]["background"] for rows in
                      (run.report["layout_observations"][i:i + 2] for i in range(0, 6, 2))), "both_theme_CSS_palettes_observed")
        group("three_viewports_two_CSS_themes")

        run.phase = "initial_error_retry"
        run.guard(state()["guard"], "before_fixture_reload")
        run.drain_errors()
        run.report["before_reload_observer"] = observer()
        fixture.set_failure(True)
        driver.get(origin + "/admin2/")
        run.wait.until(lambda d: d.find_element(run.By.XPATH, '//main[@id="vdContent"]//button[normalize-space()="Повторить"]'))
        toggle(False)
        empty_failure = state()
        run.check(len(empty_failure["tiles"]) == 0 and "Не удалось обновить данные" in empty_failure["toolbar"], "initial_503_visible_retry_without_false_tiles")
        fixture.set_failure(False)
        retry_count = fixture.count()
        run.click(button("Повторить"))
        restored = ready()
        run.check(fixture.count() == retry_count + 1 and restored["checked"] is False and
                  "автообновление выключено" in restored["toolbar"], "native_retry_recovers_and_preserves_off")
        # Clicking at a narrow viewport also exercises actual content hit geometry.
        run.click(button("Все подозрительные за сегодня"))
        run.wait.until(lambda d: d.find_element(run.By.CSS_SELECTOR, period_css))
        final_timers = note_timer("final_navigation_away")
        run.check(final_timers["core20_active"] == 0 and final_timers["state_timer_count"] == 0 and final_timers["core30_active"] == 1,
                  "final_today_cleanup_preserves_badges_timer")
        group("initial_error_native_retry_and_final_cleanup")

        run.phase = "final_safety"
        observed = observer()
        previous = run.report["before_reload_observer"]
        run.check(observed["untrusted_clicks"] == previous["untrusted_clicks"] == 0 and
                  observed["trusted_clicks"] + previous["trusted_clicks"] >= 12 and
                  observed["trusted_changes"] + previous["trusted_changes"] >= 3,
                  "actual_trusted_browser_interactions")
        run.guard(driver.execute_script("return window.__ap125Guard.snapshot();"), "final_fixture")
        run.drain_errors()
        requests = fixture.snapshot()
        run.check(requests["write_attempt_count"] == requests["rejected_count"] == 0,
                  "only_explicit_synthetic_GET_routes_and_no_write_attempts")
        group("guard_no_unknown_requests_no_business_writes")
        run.phase = "startup_single_timer_acceptance"
        run.check(run.report["startup_single_today_interval"], "full_startup_must_have_exactly_one_today_interval")
        group("single_today_interval_under_actual_core_Kit_startup")
        run.report["ok"] = True
    except Exception as exc:
        run.error(exc)
    finally:
        run.report["synthetic_API"] = fixture.snapshot()
        cleanup_errors = []
        if blank_handle is not None:
            try:
                driver.switch_to.window(blank_handle)
                driver.close()
            except Exception as exc:
                cleanup_errors.append(type(exc).__name__)
        if run.owned_handle is not None:
            try:
                driver.switch_to.window(run.owned_handle)
                run.report["cleanup_observation"] = driver.execute_script("""
if(location.origin!==arguments[0]||!document.getElementById('ap001-fixture-notice'))return {captured:false};
return {captured:true,observer:window.__ap001Observe?.snapshot()||null,guard:window.__ap125Guard?.snapshot()||null};
""", origin)
                if observe_preload:
                    driver.execute_cdp_cmd("Page.removeScriptToEvaluateOnNewDocument", {"identifier": observe_preload})
                driver.execute_cdp_cmd("Emulation.setTimezoneOverride", {"timezoneId": ""})
            except Exception as exc:
                cleanup_errors.append(type(exc).__name__)
        try:
            fixture.close()
        except Exception as exc:
            cleanup_errors.append(type(exc).__name__)
        if cleanup_errors:
            run.failed = True
            run.report.update(ok=False, fixture_cleanup_error_types=sorted(set(cleanup_errors)))
        run.cleanup()
    if run.failed:
        raise AssertionError("ap001_fixture_failed_at_" + run.report.get("error_phase", "cleanup")) from None
    return run.report
