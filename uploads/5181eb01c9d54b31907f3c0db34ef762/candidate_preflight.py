"""Read-only preflight for AP-062 travel_stats and AP-043 shop_home.

Call run_candidate_preflight(driver, sbx.files_v2, output_dir) with the existing
authenticated owner driver. No browser lifecycle, forms, POST, export, cookies,
storage inspection, full API payloads or screenshots. The caller owns the
stream/configuration checks. This reports observations, never stage completion.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait


SITE = "https://cc131013.tw1.ru"
SOURCE_PINS = [
    ("admin2/assets/vs-dash-travel.min.js", 83630, "131909298514d78694c9449898339c1618416bc60c36df56ba44fe782659bac5"),
    ("admin2/assets/vs-dash-shop.min.js", 181109, "1fbdc55de59d15ccb7b09ea44bd4e58094350ffe6750c2c2ff871046cf41e574"),
    ("api/v7/admin-travel.php", 70819, "4d076cdf962c7e586968a03bbb42575e5c7623d0a401197ad8bb37819a0f91e2"),
    ("api/v7/admin-dash-shop.php", 7858, "3bcfc3275ff8c5ed651408641c91b50983c48e95995594c366b24d52b930eb98"),
    ("lib/dash/VsDashShop.php", 111009, "f5d23d50c1f88426e703282bafe1570209d4e8f50865b0760a9eae7ad3d78c0e"),
]
PAGES = [
    ("AP-062", "travel_stats", "Статистика переходов"),
    ("AP-043", "shop_home", "Сводка магазина"),
]


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def _route(driver):
    u = urlsplit(driver.current_url)
    query = parse_qs(u.query)
    allowed_paths = {"/admin2/", "/admin2", "/admin2/index.php", "/admin2/login.php",
                     "/admin/", "/admin/login.php", "/"}
    raw_key = query.get("s", [""])[0]
    return {"same_origin": u.scheme == "https" and u.netloc == "cc131013.tw1.ru",
            "path": u.path if u.path in allowed_paths else "<other>",
            "screen": raw_key if raw_key in {"", "today", "map", "travel_stats", "shop_home"} else "<other>"}


def _route_is(driver, key):
    r = _route(driver)
    return r["same_origin"] and r["path"] in {"/admin2/", "/admin2", "/admin2/index.php"} and r["screen"] == key


def _context(driver):
    state = driver.execute_script("""
        const r=document.querySelector('[data-vd-root]'), c=document.getElementById('vdContent');
        return {root_present:!!r,content_present:!!c,
            owner_without_view_as:!!(r && r.dataset.role==='owner' && !r.dataset.viewas),
            password_input_present:!!document.querySelector('input[type=password]'),
            modal_present:!!document.querySelector('[aria-modal=true]'),
            disabled_notice:!!document.querySelector('#vdContent [data-module-disabled]'),
            error_notice:!!document.querySelector('#vdContent .vd-note--bad'),
            unfilled_shell:!!(c && c.childElementCount===0),
            undefined_text:!!(c && /\\bundefined\\b|\\bNaN\\b/.test(c.textContent))};
    """)
    state["route"] = _route(driver)
    return state


def _js_counts(driver):
    try:
        rows = driver.get_log("browser")
        return {"available": True,
                "javascript_severe": sum(r.get("level") == "SEVERE" and r.get("source") == "javascript" for r in rows),
                "other_severe": sum(r.get("level") == "SEVERE" and r.get("source") != "javascript" for r in rows)}
    except Exception as exc:
        return {"available": False, "error_type": type(exc).__name__}


def _wait_screen(driver, wait, key):
    wait.until(lambda d: d.execute_script("""
        const key=arguments[0], c=document.getElementById('vdContent');
        if(document.readyState!=='complete') return false;
        if(document.querySelector('input[type=password]')) return true;
        if(!c) return false;
        if(c.querySelector('[data-module-disabled],.vd-note--bad') || document.querySelector('[aria-modal=true]')) return true;
        return key==='travel_stats' ? c.querySelectorAll('table.vd-table').length===3 :
            key==='shop_home' ? c.querySelectorAll('.vds-tiles .vd-tile').length===10 : c.querySelectorAll('table.vd-table').length>=2;
    """, key))


def _native_from_map(driver, wait, key, title):
    result = {"attempted": True, "native_click": False, "canonical_route": False}
    try:
        driver.get(SITE + "/admin2/?s=map")
        _wait_screen(driver, wait, "map")
        context = _context(driver)
        if not context["owner_without_view_as"] or context["modal_present"]:
            result["blocked_context"] = context
            return result
        # Validate the canonical URL from the server's permitted menu before click.
        result["menu_canonical_url_matches"] = bool(driver.execute_script("""
            const e=document.getElementById('vdMenu');
            if(!e) return false;
            try { const x=JSON.parse(e.textContent).groups.flatMap(g=>g.items||[]).filter(i=>i.key===arguments[0]);
                return x.length===1 && x[0].url===('/admin2/?s='+arguments[0]);
            } catch(e) { return false; }
        """, key))
        if not result["menu_canonical_url_matches"]:
            result["reason"] = "permitted_menu_route_missing_or_changed"
            return result
        matches = []
        for row in driver.find_elements(By.CSS_SELECTOR, "#vdContent table.vd-table tbody tr"):
            cells = row.find_elements(By.CSS_SELECTOR, "td")
            if cells and cells[0].text.strip() == title:
                matches.extend(row.find_elements(By.CSS_SELECTOR, "button"))
        if len(matches) != 1:
            result["reason"] = "unique_map_button_missing"
            return result
        button = matches[0]
        driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});", button)
        wait.until(lambda d: button.is_displayed() and button.is_enabled())
        button.click()
        result["native_click"] = True
        wait.until(lambda d: _route_is(d, key))
        result["canonical_route"] = True
        _wait_screen(driver, wait, key)
        result["context"] = _context(driver)
    except Exception as exc:
        result["error_type"] = type(exc).__name__
        result["context"] = _context(driver)
    return result


_API_SUMMARY = r"""
const path=arguments[0], mode=arguments[1], done=arguments[arguments.length-1];
const allowed=mode==='travel' ? /^\/api\/v7\/admin\/travel\?action=stats&days=(7|30|90)$/ :
    mode==='home' ? /^\/api\/v7\/admin\/dash-shop\?action=home$/ :
    mode==='watchers' ? /^\/api\/v7\/admin\/dash-shop\?action=watchers$/ : /^$/;
if(location.origin!=='https://cc131013.tw1.ru' || !allowed.test(path)){done({blocked:true});return;}
const ctl=new AbortController(), timer=setTimeout(()=>ctl.abort(),12000);
const num=x=>((typeof x==='number'||typeof x==='string') && x!=='' && Number.isFinite(Number(x)))?Number(x):null;
const len=x=>Array.isArray(x)?x.length:null;
fetch(path,{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',signal:ctl.signal})
.then(async response=>{
    const result={status:response.status,ok:response.ok,json:false};
    let j;try{j=await response.json();result.json=true;}catch(e){return result;}
    const known=['NOT_AVAILABLE','NOT_FOUND','FORBIDDEN','AUTH_REQUIRED','LOGIN_REQUIRED','CODE_REQUIRED','CONFIRM_REQUIRED','SERVER','METHOD','RATE_LIMIT','SETUP_REQUIRED'];
    if(j && j.error){result.error_code=known.includes(j.error.code)?j.error.code:'<other>';result.ok=false;return result;}
    if(!j || typeof j!=='object' || Array.isArray(j)){result.schema_valid=false;return result;}
    if(mode==='travel'){
        const keys=['by_kind','by_day','partners','top_offers','routes'];
        result.schema_valid=keys.every(k=>Array.isArray(j[k])) && num(j.days)!==null;
        result.days=num(j.days);result.rows={};keys.forEach(k=>result.rows[k]=len(j[k]));
        if(result.schema_valid){
            const nums=(a,k)=>a.every(x=>x && num(x[k])!==null);
            result.numeric_rows_valid=nums(j.by_kind,'n')&&nums(j.by_day,'n')&&nums(j.partners,'clicks')&&nums(j.partners,'orders')&&nums(j.top_offers,'views')&&nums(j.top_offers,'contacts')&&nums(j.routes,'n');
            result.total_by_kind=j.by_kind.reduce((s,x)=>s+(num(x.n)||0),0);
            result.total_by_day=j.by_day.reduce((s,x)=>s+(num(x.n)||0),0);
            result.zero_click_partner_rows=j.partners.filter(x=>num(x.clicks)===0).length;
        }
    }else if(mode==='home'){
        const c=j.c||{},o=c.o||{},rating=j.rating||{};
        const cs=['lateConfirm','lateShip','disp','dispLate','moder','revQ','cmp','cmpLate','sel'];
        const os=['new','confirmed','packed','shipped','ready','done','cancelled','awaiting_payment'];
        result.counts={};cs.forEach(k=>result.counts[k]=num(c[k]));
        result.orders={};os.forEach(k=>result.orders[k]=num(o[k]));
        result.rating={avg:num(rating.avg),rev30:num(rating.rev30),sus:num(rating.sus)};
        result.stage=num(j.stage);result.funnel_rows=len(j.funnel);
        result.funnel_values=Array.isArray(j.funnel)?j.funnel.map(x=>Array.isArray(x)?num(x[1]):null):null;
        result.task_rows=len(j.tasks);result.problem_rows=len(j.problem);
        result.watchers_rows=len(j.watchers);
        result.schema_valid=cs.every(k=>result.counts[k]!==null)&&os.every(k=>result.orders[k]!==null)&&
            Object.values(result.rating).every(x=>x!==null)&&result.stage!==null&&
            Array.isArray(result.funnel_values)&&result.funnel_values.every(x=>x!==null)&&
            result.task_rows!==null&&result.problem_rows!==null;
        result.expected_tiles=[num(o.new),num(o.confirmed)+num(o.packed),num(o.shipped)+num(o.ready),num(o.done),num(c.lateShip)+num(c.lateConfirm),num(c.disp),num(c.moder),num(c.revQ),num(rating.avg),num(c.cmp)];
    }else{
        const knownCodes=['shop_watch','review_guard','complaints_burst','automod'];
        const lamps=['on','wait','off','bad'];
        result.schema_valid=Array.isArray(j.items);result.rows=len(j.items);
        result.items=(Array.isArray(j.items)?j.items:[]).filter(x=>knownCodes.includes(x.code)).map(x=>({
            code:x.code,lamp:lamps.includes(x.lamp)?x.lamp:'<other>',
            waiting_first_run:x.s==='Ждёт первого запуска'}));
    }
    return result;
}).then(result=>{clearTimeout(timer);done(result);})
.catch(e=>{clearTimeout(timer);done({ok:false,error_type:e.name==='AbortError'?'timeout':'fetch_or_projection_error'});});
"""


def _get_summary(driver, mode, days=30):
    path = "/api/v7/admin/travel?action=stats&days=" + str(days) if mode == "travel" else "/api/v7/admin/dash-shop?action=" + mode
    return driver.execute_async_script(_API_SUMMARY, path, mode)


def _travel_ui(driver):
    return driver.execute_script(r"""
        const c=document.getElementById('vdContent');if(!c)return {missing:true};
        const num=s=>{s=String(s||'').replace(/\s/g,'').replace(',','.');return s!==''&&Number.isFinite(Number(s))?Number(s):null;};
        const titles=['По дням','Партнёры','Предложения: больше всего обращений','Направления'];
        const headings=[...c.querySelectorAll('h2')].map(x=>x.textContent.trim());
        const tables=[...c.querySelectorAll('table.vd-table')];
        const tabs=[...c.querySelectorAll('[role=tab]')];
        const selected=tabs.find(x=>x.getAttribute('aria-selected')==='true');
        const total=[...c.querySelectorAll('.vd-tile')].find(x=>x.querySelector('.vd-tile__l')?.textContent.trim()==='Всего переходов');
        return {static_headings:titles.map(t=>headings.includes(t)),table_count:tables.length,
            table_data_rows:tables.map(t=>[...t.querySelectorAll('tbody tr')].filter(r=>!r.querySelector('td[colspan]')).length),
            empty_table_rows:tables.map(t=>t.querySelectorAll('tbody td[colspan]').length),
            day_bar_count:c.querySelectorAll('.vtr-bar > i').length,
            total:num(total?.querySelector('.vd-tile__v')?.textContent),
            period_options:tabs.map(t=>t.getAttribute('data-tab')).filter(x=>['7','30','90'].includes(x)),
            selected_period:selected&&['7','30','90'].includes(selected.getAttribute('data-tab'))?Number(selected.getAttribute('data-tab')):null,
            no_undefined:!(/\bundefined\b|\bNaN\b/.test(c.textContent)),
            error_notice:!!c.querySelector('.vd-note--bad'),disabled_notice:!!c.querySelector('[data-module-disabled]')};
    """)


def _shop_ui(driver):
    return driver.execute_script(r"""
        const c=document.getElementById('vdContent');if(!c)return {missing:true};
        const num=s=>{s=String(s||'').replace(/\s/g,'').replace(',','.');return s!==''&&Number.isFinite(Number(s))?Number(s):null;};
        const labels=['Ждут подтверждения','В работе у продавцов','В пути и к выдаче','Получены','Просрочки продавцов','Возвраты и споры','Товары на проверке','Отзывы ждут решения','Рейтинг магазина','Жалобы магазина'];
        const tiles=[...c.querySelectorAll('.vds-tiles .vd-tile')];
        const headings=[...c.querySelectorAll('h2')].map(x=>x.textContent.trim());
        const titles=['Воронка заказа','Задачи на сегодня','Проблемные продавцы','Боты-наблюдатели','Этап магазина'];
        return {tile_count:tiles.length,
            static_tile_labels:labels.map((t,i)=>!!(tiles[i]&&tiles[i].querySelector('.vd-tile__l')?.textContent.trim().startsWith(t))),
            tile_values:tiles.map(x=>num(x.querySelector('.vd-tile__v')?.textContent)),
            static_headings:titles.map(t=>headings.includes(t)),
            funnel_rows:c.querySelectorAll('.vds-fun__r').length,
            funnel_values:[...c.querySelectorAll('.vds-fun__r > b')].map(x=>num(x.textContent)),
            task_rows:c.querySelectorAll('[aria-label="Задачи на сегодня"] .vd-list > li').length,
            problem_rows:c.querySelectorAll('[aria-label="Проблемные продавцы"] .vd-list > li').length,
            watcher_rows:c.querySelectorAll('.vds-watch__r').length,
            watcher_unavailable_notice:c.textContent.includes('Наблюдатели недоступны'),
            stage2_claim:c.textContent.includes('Этап 2: заказы без оплаты через ВикСейл'),
            funnel_stage2_claim:c.textContent.includes('Этап 2: оплата идёт продавцу напрямую'),
            no_undefined:!(/\bundefined\b|\bNaN\b/.test(c.textContent)),
            error_notice:!!c.querySelector('.vd-note--bad'),disabled_notice:!!c.querySelector('[data-module-disabled]')};
    """)


def run_candidate_preflight(driver, api, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    report = {"schema": "viksale-candidate-preflight/v1", "started_at": _stamp(),
              "status": "started", "site_mutations_requested": False,
              "stage_acceptance_complete": False, "server_sources": [], "pages": []}
    destination = out / "candidate_preflight.json"

    def checkpoint():
        destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    wait = WebDriverWait(driver, 12, poll_frequency=0.2)
    for remote, size, digest in SOURCE_PINS:
        row = {"path": remote, "expected_size_bytes": size, "expected_sha256": digest}
        try:
            target = out / "candidate_server_sources" / remote
            target.parent.mkdir(parents=True, exist_ok=True)
            api.read_to_file(remote, str(target))
            data = target.read_bytes()
            row.update(read=True, size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            row["source_match"] = row["size_bytes"] == size and row["sha256"] == digest
        except Exception as exc:
            row.update(read=False, source_match=False, error_type=type(exc).__name__)
        report["server_sources"].append(row)
        checkpoint()

    _js_counts(driver)  # Drain earlier messages; no text or URL is retained.
    for stage_id, key, title in PAGES:
        page = {"stage_id": stage_id, "menu_key": key, "status": "started"}
        report["pages"].append(page)
        try:
            page["native_navigation"] = _native_from_map(driver, wait, key, title)
            # Always perform direct opening separately. It never overrides native failure.
            driver.get(SITE + "/admin2/?s=" + key)
            try:
                _wait_screen(driver, wait, key)
            except Exception as exc:
                page["ready_error_type"] = type(exc).__name__
            page["direct_context"] = _context(driver)
            page["direct_canonical_route"] = _route_is(driver, key)
            if not page["direct_context"]["owner_without_view_as"]:
                page["status"] = "owner_session_required"
                break
            if page["direct_context"]["modal_present"]:
                page["status"] = "gate_or_modal_present"
                continue
            if not page["direct_canonical_route"]:
                page["status"] = "unexpected_direct_route"
                continue
            if key == "travel_stats":
                page["periods"] = []
                for days in (30, 7, 90):
                    observed = {"days": days, "native_tab_click": False}
                    page["periods"].append(observed)
                    if days != 30:
                        buttons = driver.find_elements(By.CSS_SELECTOR, '#vdContent [role="tab"][data-tab="' + str(days) + '"]')
                        if len(buttons) != 1:
                            observed["reason"] = "native_period_tab_missing"
                            continue
                        driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});", buttons[0])
                        buttons[0].click()
                        observed["native_tab_click"] = True
                        try:
                            _wait_screen(driver, wait, key)
                        except Exception as exc:
                            observed["ready_error_type"] = type(exc).__name__
                    observed["api"] = _get_summary(driver, "travel", days)
                    observed["ui"] = _travel_ui(driver)
                    a, u = observed["api"], observed["ui"]
                    if a.get("ok") and a.get("schema_valid"):
                        observed["comparison"] = {
                            "api_period_matches": a["days"] == days,
                            "native_selected_period_matches": u.get("selected_period") == days,
                            "total_matches": u.get("total") == a.get("total_by_kind"),
                            "bars_match": u.get("day_bar_count") == a["rows"]["by_day"],
                            "table_rows_match": u.get("table_data_rows") == [a["rows"]["partners"], a["rows"]["top_offers"], a["rows"]["routes"]],
                            "static_headings_present": all(u.get("static_headings", [])) and len(u.get("static_headings", [])) == 4,
                        }
            else:
                page["home_api"] = _get_summary(driver, "home")
                page["watchers_api"] = _get_summary(driver, "watchers")
                page["ui"] = _shop_ui(driver)
                a, u = page["home_api"], page["ui"]
                if a.get("ok") and a.get("schema_valid"):
                    page["comparison"] = {
                        "ten_tiles_present": u.get("tile_count") == 10,
                        "tile_values_match": u.get("tile_values") == a["expected_tiles"],
                        "static_tile_labels_present": len(u.get("static_tile_labels", [])) == 10 and all(u["static_tile_labels"]),
                        "funnel_matches": u.get("funnel_values") == a["funnel_values"],
                        "task_rows_match": u.get("task_rows") == a["task_rows"],
                        "problem_rows_match": u.get("problem_rows") == a["problem_rows"],
                        "stage2_claim_conflicts_with_api": a["stage"] != 2 and (u.get("stage2_claim") or u.get("funnel_stage2_claim")),
                    }
                page["known_source_issue"] = "stage2_text_is_hardcoded_even_when_api_stage_differs"
            page["status"] = "observed"
        except Exception as exc:
            page["status"] = "probe_error"
            page["error_type"] = type(exc).__name__
        finally:
            page["javascript_console_counts"] = _js_counts(driver)
            checkpoint()
    report["status"] = "preflight_observed"
    report["finished_at"] = _stamp()
    report["all_source_pins_match"] = all(x.get("source_match") for x in report["server_sources"])
    checkpoint()
    return report
