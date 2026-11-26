"""Read-only AP001 details/keyboard diagnostic on the restored original core.

Caller owns the one configured native Chrome driver and its final quit.
Only native WebElement click/send_keys are used for the interaction sequence.
No candidate install, SDK request, screenshot, raw DOM/API/profile export, or
JavaScript focus/scroll mutation. Normal existing GET cache effects may occur.
"""

import hashlib
import json
import time
import types
from pathlib import Path


SITE = "https://cc131013.tw1.ru"
EXPECTED_CORE = {"size_bytes": 175310, "sha256": "a4c867f54ee3a8468c126742421cf9db9c443430fcf987af112a6c65d6ad4f2c"}
SUPPORT_PIN = (64835, "b999ecf240260f1e77fb00e05bd6fd3b4104565ad9e0c4d538d1e371bcbb69b5")
MENU_PIN = (78042, "d79047918de3b450eb466972ed0db8caf088a535625fa5e5de66e957d2bb621d")
API_JS = "/* AP001 live acceptance observer. Install after the R5 fetch guard and before\n * page scripts. No requests are initiated here; original fetch responses and\n * network rejections pass through. Only exact configured Today GETs are parsed.\n * Success means HTTP ok plus a valid aggregate projection. failures includes\n * HTTP/API/schema failures, network rejection and clone/JSON parse failure;\n * parse_failures is the subset for clone/JSON failure. last_seq is the request\n * ordinal of the last delivered Today response (not necessarily monotonic when\n * responses arrive out of order). No raw payload is retained in observer state.\n */\n(function () {\n  'use strict';\n\n  if (Object.prototype.hasOwnProperty.call(window, '__ap001Live')) {\n    throw new Error('ap001_live_observer_already_installed');\n  }\n  var originalFetch = window.fetch;\n  if (typeof originalFetch !== 'function') {\n    throw new Error('ap001_live_fetch_unavailable');\n  }\n  var statusKeys = [\n    'online', 'reg_today', 'users_in_today', 'avg_time_sec', 'ads_today',\n    'ads_moder', 'ads_by_hour', 'suspicious', 'clicks', 'orders_today', 'problems'\n  ];\n  var valueKeys = [\n    'online_total', 'online_guests', 'online_users', 'reg_today',\n    'users_in_today', 'avg_time_sec', 'ads_today', 'ads_moder',\n    'clicks_total', 'orders_today', 'problems_count'\n  ];\n  var counts = {\n    today_started: 0, today_completed: 0, inflight: 0,\n    successes: 0, failures: 0, parse_failures: 0, badges_reads: 0,\n    api_config_valid: false, last_seq: 0\n  };\n  var lastProjection = null;\n\n  function record(value) {\n    return value !== null && typeof value === 'object' && !Array.isArray(value);\n  }\n\n  function countValue(value) {\n    return typeof value === 'number' && Number.isFinite(value) &&\n      Number.isInteger(value) && value >= 0;\n  }\n\n  function emptyProjection() {\n    var values = {}, status = {};\n    valueKeys.forEach(function (key) { values[key] = null; });\n    statusKeys.forEach(function (key) { status[key] = 'INVALID'; });\n    return {valid: false, values: values, status: status, hours: null,\n      avg_note_present: false};\n  }\n\n  function project(body) {\n    var result = emptyProjection();\n    if (!record(body) || body.error) return result;\n    var valid = true;\n    var online = record(body.online) ? body.online : {};\n    var clicks = record(body.clicks) ? body.clicks : {};\n    var status = record(body.data_status) ? body.data_status : {};\n    function nullable(key, value) {\n      if (value === null || countValue(value)) result.values[key] = value;\n      else valid = false;\n    }\n    nullable('online_total', online.total);\n    nullable('online_guests', online.guests);\n    nullable('online_users', online.users);\n    nullable('reg_today', body.reg_today);\n    nullable('users_in_today', body.users_in_today);\n    nullable('avg_time_sec', body.avg_time_sec);\n    nullable('ads_today', body.ads_today);\n    nullable('ads_moder', body.ads_moder);\n    nullable('clicks_total', clicks.total);\n    nullable('orders_today', body.orders_today);\n    // The server can retain confirmed partial problems when its status is\n    // unavailable. Only length is copied; entries are never traversed.\n    if (Array.isArray(body.problems)) result.values.problems_count = body.problems.length;\n    else valid = false;\n    statusKeys.forEach(function (key) {\n      if (status[key] === 'ok' || status[key] === 'unavailable') result.status[key] = status[key];\n      else valid = false;\n    });\n    if (body.ads_by_hour === null) result.hours = null;\n    else if (Array.isArray(body.ads_by_hour) && body.ads_by_hour.length === 24 &&\n             body.ads_by_hour.every(countValue)) result.hours = body.ads_by_hour.slice();\n    else valid = false;\n    result.avg_note_present = typeof body.avg_note === 'string' && body.avg_note.trim().length > 0;\n    result.valid = valid;\n    return result;\n  }\n\n  function configuredAPI() {\n    counts.api_config_valid = false;\n    try {\n      var root = document.querySelector('[data-vd-root]');\n      if (!root) return null;\n      var raw = root.getAttribute('data-api');\n      if (typeof raw !== 'string' || raw.length === 0) return null;\n      var api = new URL(raw, location.href);\n      if (api.origin !== location.origin || api.username || api.password || api.search || api.hash ||\n          (api.pathname !== '/admin2/api/dash' && api.pathname !== '/api/v7/admin/dash')) return null;\n      counts.api_config_valid = true;\n      return api;\n    } catch (_) {\n      return null;\n    }\n  }\n\n  function classify(input, init) {\n    try {\n      // The configured branch is resolved at request time, not at preload;\n      // the root element can be absent while the document is being created.\n      var api = configuredAPI();\n      if (!api) return null;\n      var method = 'GET', raw;\n      if (typeof input === 'string') raw = input;\n      else if (typeof Request === 'function' && input instanceof Request) {\n        raw = input.url; method = input.method;\n      } else if (input instanceof URL) raw = input.href;\n      else return null;\n      if (init && init.method !== undefined) {\n        if (typeof init.method !== 'string') return null;\n        method = init.method;\n      }\n      if (typeof method !== 'string' || method.toUpperCase() !== 'GET') return null;\n      var requested = new URL(raw, location.href);\n      if (requested.origin !== api.origin || requested.pathname !== api.pathname ||\n          requested.username || requested.password || requested.hash) return null;\n      var actions = requested.searchParams.getAll('action');\n      if (actions.length !== 1) return null;\n      return actions[0] === 'today' || actions[0] === 'badges' ? actions[0] : null;\n    } catch (_) {\n      // Observation must not alter native fetch validation or exception data.\n      return null;\n    }\n  }\n\n  function finish(sequence, projection, successful, parseFailed) {\n    counts.today_completed += 1;\n    counts.inflight -= 1;\n    counts.last_seq = sequence;\n    if (successful) counts.successes += 1;\n    else counts.failures += 1;\n    if (parseFailed) counts.parse_failures += 1;\n    lastProjection = projection;\n  }\n\n  function snapshot() {\n    configuredAPI();\n    var output = {};\n    Object.keys(counts).forEach(function (key) { output[key] = counts[key]; });\n    output.last_projection = null;\n    if (lastProjection) {\n      var copy = emptyProjection();\n      copy.valid = lastProjection.valid;\n      valueKeys.forEach(function (key) { copy.values[key] = lastProjection.values[key]; });\n      statusKeys.forEach(function (key) { copy.status[key] = lastProjection.status[key]; });\n      copy.hours = lastProjection.hours === null ? null : lastProjection.hours.slice();\n      copy.avg_note_present = lastProjection.avg_note_present;\n      output.last_projection = copy;\n    }\n    return output;\n  }\n\n  window.fetch = function (input, init) {\n    var kind = classify(input, init);\n    if (kind === 'badges') counts.badges_reads += 1;\n    if (kind !== 'today') return originalFetch.apply(this, arguments);\n    counts.today_started += 1;\n    counts.inflight += 1;\n    var sequence = counts.today_started;\n    var originalPromise;\n    try {\n      originalPromise = originalFetch.apply(this, arguments);\n    } catch (networkError) {\n      finish(sequence, emptyProjection(), false, false);\n      throw networkError;\n    }\n    return originalPromise.then(function (response) {\n      var parsed;\n      try {\n        parsed = response.clone().json();\n      } catch (_) {\n        finish(sequence, emptyProjection(), false, true);\n        return response;\n      }\n      return parsed.then(function (body) {\n        var projection;\n        try { projection = project(body); }\n        catch (_) { projection = emptyProjection(); }\n        finish(sequence, projection, response.ok === true && projection.valid, false);\n        // Projection is committed before the unchanged response reaches the\n        // application. Its body has not been consumed by this observer.\n        return response;\n      }, function (_) {\n        finish(sequence, emptyProjection(), false, true);\n        return response;\n      });\n    }, function (networkError) {\n      finish(sequence, emptyProjection(), false, false);\n      throw networkError;\n    });\n  };\n\n  Object.defineProperty(window, '__ap001Live', {\n    value: Object.freeze({snapshot: snapshot}), configurable: true, writable: false\n  });\n}());\n"

TRACE_JS = r"""
(() => {
  let nextId=0,total=0,truncated=0;const ids=new WeakMap(),events=[];
  function nodeId(e){if(!e)return null;if(!ids.has(e))ids.set(e,++nextId);return ids.get(e);}
  function kind(e){
    const details=document.querySelector('#vdContent .vd-hourly-details'),wrap=details?.querySelector('.vd-hourly-table-wrap');
    if(e===wrap)return 'table';
    if(e===details?.querySelector('summary'))return 'summary';
    if(e?.matches?.('.vd-today-toolbar input[type=checkbox]'))return 'auto_checkbox';
    if(e?.closest?.('.vd-today-toolbar label.vsl-switch'))return 'auto_switch';
    if(e?.closest?.('.vd-today-toolbar button'))return 'toolbar_button';
    return 'OTHER';
  }
  for(const type of ['focusin','focusout','keydown','keyup','click','scroll','toggle']){
    document.addEventListener(type,event=>{
      const target=kind(event.target);
      if(target==='OTHER'&&type!=='scroll'&&type!=='toggle')return;
      if(type==='scroll'&&event.target!==document&&target!=='table')return;
      if(type==='toggle'&&!event.target?.matches?.('#vdContent .vd-hourly-details'))return;
      total++;
      if(events.length>=80){truncated++;return;}
      events.push({type,target,at_ms:Math.round(performance.now()),trusted:event.isTrusted===true,
        key:type==='keydown'||type==='keyup'?(event.key==='Tab'?'Tab':event.key==='PageDown'?'PageDown':'OTHER'):null,
        focus:kind(document.activeElement)});
    },true);
  }
  window.__ap001DetailsTrace={nodeId,kind,
    counts(){return {total,truncated,stored:events.length,untrusted:events.filter(e=>!e.trusted).length};},
    snapshot(){return {total,truncated,events:events.slice()};}};
})();
"""

STATE_JS = r"""
const shell=document.querySelector('[data-vd-root]'),main=document.getElementById('vdContent'),
  details=main?.querySelector('.vd-hourly-details'),summary=details?.querySelector('summary'),
  wrap=details?.querySelector('.vd-hourly-table-wrap'),table=wrap?.querySelector('table'),
  trace=window.__ap001DetailsTrace,api=window.__ap001Live?.snapshot(),css=wrap?getComputedStyle(wrap):null;
const finite=v=>Number.isFinite(v)?Math.round(v*1000)/1000:null,
  rect=e=>{if(!e)return null;const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom,r.width,r.height].map(finite);},
  cssEnum=(v,allowed)=>allowed.includes(v)?v:'OTHER';
const checkbox=main?.querySelector('.vd-today-toolbar input[type=checkbox]');
return {at_ms:Math.round(performance.now()),ready:document.readyState==='complete',expected_origin:location.origin===arguments[0],
  owner:shell?.getAttribute('data-role')==='owner'&&!shell?.getAttribute('data-viewas')&&!shell?.hasAttribute('data-login'),
  demo:shell?.hasAttribute('data-demo')||false,native_today_route:location.pathname==='/admin2/'&&(!new URLSearchParams(location.search).get('s')||new URLSearchParams(location.search).get('s')==='today'),
  today_screen:window.VSDash?.state?.screen==='today',blocking_dialog_count:document.querySelectorAll('.vd-ovl[role=presentation]').length,
  tiles_count:main?.querySelectorAll('.vd-today .vd-tiles > .vd-tile').length||0,
  hour_rows:table?.querySelectorAll('tbody tr').length||0,details_exists:!!details,details_open:!!details?.open,
  summary_box:rect(summary),details_box:rect(details),table_box:rect(wrap),inner_table_box:rect(table),
  table_id:trace?.nodeId(wrap)??null,table_scroll:finite(wrap?.scrollTop),table_scroll_height:wrap?.scrollHeight??null,
  table_client_height:wrap?.clientHeight??null,table_offset_height:wrap?.offsetHeight??null,
  table_scroll_width:wrap?.scrollWidth??null,table_client_width:wrap?.clientWidth??null,
  table_tabindex:wrap?.tabIndex??null,table_region:wrap?.getAttribute('role')==='region',
  table_overflow_y:css?cssEnum(css.overflowY,['auto','scroll','hidden','visible','clip']):null,
  table_max_height:css?finite(parseFloat(css.maxHeight)):null,table_font_size:css?finite(parseFloat(css.fontSize)):null,
  table_scroll_behavior:css?cssEnum(css.scrollBehavior,['auto','smooth']):null,
  focus_kind:trace?.kind(document.activeElement)||'OTHER',focus_inside_details:!!details?.contains(document.activeElement),
  document_scroll:finite(document.scrollingElement?.scrollTop),viewport_width:innerWidth,viewport_height:innerHeight,
  checkbox:checkbox?.checked??null,live:typeof window.VSDash?.state?.live==='boolean'?window.VSDash.state.live:null,
  api:api?{config_valid:api.api_config_valid,started:api.today_started,completed:api.today_completed,
    inflight:api.inflight,successes:api.successes,failures:api.failures,parse_failures:api.parse_failures}:null,
  trace:trace?.counts()||null,guard_present:!!window.__ap125Guard};
"""

HASH_CORE_JS = r"""
const done=arguments[arguments.length-1];
const items=[...document.querySelectorAll('script[src]')].filter(e=>{try{const u=new URL(e.src,location.href);return u.origin===location.origin&&u.pathname==='/admin2/assets/vs-dash.min.js';}catch(_){return false;}});
if(items.length!==1){done({ok:false,reason:'core_script_not_unique'});return;}
fetch(items[0].src,{method:'GET',credentials:'same-origin',cache:'no-store'}).then(async response=>{
 if(!response.ok){done({ok:false,reason:'core_asset_HTTP_error'});return;}
 const bytes=await response.arrayBuffer(),digest=await crypto.subtle.digest('SHA-256',bytes);
 done({ok:true,size_bytes:bytes.byteLength,sha256:Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('')});
}).catch(()=>done({ok:false,reason:'core_asset_hash_failed'}));
"""


def _pin(raw):
    return len(raw), hashlib.sha256(raw).hexdigest()


def _require(condition, name):
    if not condition:
        raise AssertionError(name)


def run_today_details_diagnostic(driver, out, inputs_dir):
    inputs_dir = Path(inputs_dir)
    support_raw = (inputs_dir / "acceptance_support_r5.py").read_bytes()
    menu_raw = (inputs_dir / "menu59.json").read_bytes()
    _require(_pin(support_raw) == SUPPORT_PIN, "diagnostic_support_pin_mismatch")
    _require(_pin(menu_raw) == MENU_PIN, "diagnostic_menu_pin_mismatch")
    menu = json.loads(menu_raw)
    entries = [item for group in menu["groups"] for item in group.get("items", []) if item.get("key") == "today"]
    _require(len(entries) == 1 and entries[0]["url"] == "/admin2/", "diagnostic_native_today_route_mismatch")
    support = types.ModuleType("ap001_details_pinned_support")
    exec(compile(support_raw, "acceptance_support_r5.py", "exec"), support.__dict__)
    run = support._Run(driver, out, "ap001_details_diagnostic")
    run.report.update(schema="viksale-today-details-diagnostic/v1", stage_id="AP-001", diagnostic_only=True,
                      scope="restored_original_core_native_details_keyboard_observations", business_writes=False,
                      explicit_POSTs=False, sends=False, SDK_calls=0, site_file_writes=0, candidate_installed=False,
                      normal_GET_service_cache_effects="possible_existing_cache_and_rate_records",
                      raw_DOM_or_API_exported=False, personal_rows_exported=False, screenshots=[],
                      javascript_focus_or_scroll_mutation=False, expected_core=EXPECTED_CORE, timeline=[],
                      page_acceptance=False, diagnostic_completed=False)
    preload = None
    cache_disabled = False

    def save_report():
        raw = json.dumps(run.report, ensure_ascii=False, indent=2) + "\n"
        target = run.output / "ap001_details_diagnostic.json"
        pending = target.with_suffix(".pending.json")
        pending.write_text(raw, encoding="utf-8")
        pending.replace(target)

    run.save_report = save_report

    def state():
        return driver.execute_script(STATE_JS, SITE)

    def sample(label):
        current = state()
        run.report["timeline"].append({"phase": label, **current})
        save_report()
        return current

    def predicates(current):
        return {"details_open": current["details_open"] is True,
                "table_scroll_positive": type(current["table_scroll"]) in (int, float) and current["table_scroll"] > 0,
                "focus_is_table": current["focus_kind"] == "table"}

    def observe_settle(label, max_seconds=2.0):
        # Observe only. Fixed minimum duration avoids accepting the initial zero
        # before Chrome's native smooth PageDown animation has begun.
        started = time.monotonic()
        previous = None
        same_count = 0
        stable_at = None
        current = None
        while True:
            current = sample(label)
            signature = tuple(json.dumps(current[key], sort_keys=True) for key in
                              ("details_open", "table_id", "table_scroll", "focus_kind", "document_scroll",
                               "summary_box", "table_box", "inner_table_box"))
            same_count = same_count + 1 if signature == previous else 1
            previous = signature
            elapsed = time.monotonic() - started
            if elapsed >= 0.6 and same_count >= 3:
                stable_at = round(elapsed, 3)
                break
            if elapsed >= max_seconds:
                break
            time.sleep(0.1)
        run.report.setdefault("settles", []).append({"phase": label, "elapsed_seconds": round(time.monotonic() - started, 3),
                                                     "stable_samples": same_count, "stable": stable_at is not None,
                                                     "observation_only": True})
        save_report()
        return current

    try:
        run.phase = "guarded_original_today"
        run.open(SITE)
        preload = driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": API_JS + "\n" + TRACE_JS})["identifier"]
        driver.execute_cdp_cmd("Network.enable", {})
        driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": True})
        cache_disabled = True
        driver.get(SITE + entries[0]["url"])
        ready = run.wait.until(lambda _driver: (lambda s: s if s["ready"] else False)(state()))
        sample("document_ready")
        run.check(ready["expected_origin"] and ready["owner"] and not ready["demo"], "diagnostic_actual_owner_without_view_as")
        run.check(ready["blocking_dialog_count"] == 0, "diagnostic_no_code_or_action_dialog")
        source = driver.execute_async_script(HASH_CORE_JS)
        run.report["browser_core_source"] = source
        save_report()
        run.check(source.get("ok") is True and {key: source.get(key) for key in EXPECTED_CORE} == EXPECTED_CORE,
                  "diagnostic_exact_restored_original_core")
        run.wait.until(lambda _driver: (lambda s: s if s["native_today_route"] and s["today_screen"] and s["tiles_count"] == 9 and
                       s["hour_rows"] == 24 and s["api"] and s["api"]["inflight"] == 0 and s["api"]["successes"] >= 1 else False)(state()))
        run.guard(driver.execute_script("return window.__ap125Guard.snapshot();"), "before_details_diagnostic")

        run.phase = "native_auto_off"
        before_off = sample("before_native_off")
        if before_off["checkbox"] is True:
            driver.find_element(run.By.CSS_SELECTOR, ".vd-today-toolbar label.vsl-switch").click()
        off = sample("immediate_after_native_off")
        run.check(off["checkbox"] is False and off["live"] is False, "diagnostic_native_auto_off")
        run.wait.until(lambda _driver: state()["api"]["inflight"] == 0)
        observe_settle("off_before_details")

        run.phase = "native_summary_tab_pagedown"
        before = sample("before_native_summary")
        summary = driver.find_element(run.By.CSS_SELECTOR, ".vd-hourly-details > summary")
        if not before["details_open"]:
            summary.click()
        sample("immediate_after_native_summary")
        summary.send_keys(run.Keys.TAB)
        sample("immediate_after_native_tab")
        table = driver.find_element(run.By.CSS_SELECTOR, ".vd-hourly-table-wrap")
        table.send_keys(run.Keys.PAGE_DOWN)
        immediate = sample("immediate_after_native_pagedown")
        run.report["original_assertion_immediate"] = predicates(immediate)
        run.report["original_assertion_immediate"]["all_pass"] = all(predicates(immediate).values())
        save_report()
        settled = observe_settle("after_native_pagedown_observation")
        run.report["original_assertion_settled"] = predicates(settled)
        run.report["original_assertion_settled"]["all_pass"] = all(predicates(settled).values())
        run.report["observation_comparison"] = {
            "same_table_node": immediate["table_id"] == settled["table_id"],
            "table_scroll_changed_after_immediate": immediate["table_scroll"] != settled["table_scroll"],
            "API_started_during_sequence": settled["api"]["started"] - before["api"]["started"],
            "API_completed_during_sequence": settled["api"]["completed"] - before["api"]["completed"],
            "auto_remained_off": settled["checkbox"] is False and settled["live"] is False,
        }
        save_report()
        run.guard(driver.execute_script("return window.__ap125Guard.snapshot();"), "after_details_diagnostic")
        run.drain_errors()
        run.report.update(ok=True, diagnostic_completed=True)
    except Exception as exc:
        run.error(exc)
    finally:
        cleanup_errors = []
        if run.owned_handle is not None:
            try:
                driver.switch_to.window(run.owned_handle)
                driver.switch_to.default_content()
                if driver.execute_script("return location.origin===arguments[0];", SITE):
                    sample("final_safe_observation_even_on_failure")
                    run.report["native_event_trace"] = driver.execute_script("return window.__ap001DetailsTrace?.snapshot()||null;")
                    run.report["final_guard"] = driver.execute_script("return window.__ap125Guard?.snapshot()||null;")
                if preload:
                    driver.execute_cdp_cmd("Page.removeScriptToEvaluateOnNewDocument", {"identifier": preload})
                if cache_disabled:
                    driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": False})
            except Exception as exc:
                cleanup_errors.append(type(exc).__name__)
        if cleanup_errors:
            run.failed = True
            run.report.update(ok=False, diagnostic_cleanup_error_types=sorted(set(cleanup_errors)))
        run.cleanup()
    if run.failed:
        raise AssertionError("ap001_details_diagnostic_failed_at_" + run.report.get("error_phase", "cleanup")) from None
    return run.report
