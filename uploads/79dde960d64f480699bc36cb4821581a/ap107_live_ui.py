"""AP107 live native UI acceptance / explicit owned cache compensation.

Preparation only until root pins execution inputs and publishes a job. All
mutations are ordinary native UI events, singly armed for exact seed objects.
SDK is used only for fresh source pins and exact owned SELECT readbacks.
"""
import contextlib
import copy
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SITE = 'https://cc131013.tw1.ru'
STREAM = 'stream_224b355297'
RUN = 'c59ecdf2e9e9423e8987933fa073080c'
LIVE_JOB = '79dde960d64f480699bc36cb4821581a'
PREVIOUS_LIVE_JOB = '018199bf237e468f96b43468bd5e4a38'
PREVIOUS_FAILURE_PIN = '5206f668417a32917c7856efd7b4f4ab9e522678897a5b44f5ccd1e3827c3f77'
COMMON_PIN = 'c224d1474c4d00d2d6da4b559bc0ffac5fd2423f63560684a0ee244c1538adea'
OWNER_PIN = 'c428ee1b369c2a8aee222dc96fc1491f2596b25d7456be9b7aea1a4002a56e46'
SCOPE_PIN = '69d9c10d9dd42031302aefc35885db9a53804d8ab626d9dfb07dff4fd7601e7c'
DICTIONARY_PIN = 'f64540cd67c4e0b614cb43628036ab6015053f77bc55d4e0fceb29a0455c4e34'
REPORT_NAME = 'ap107_live_crud.json'
ORIGINALS = {
 'api/v7/admin-catpick.php': (9393, '026dcbefaebbd5ab4b2522a63a6a2d5b4f72350edd9f814370ecc51ea4e33dfe'),
 'admin2/assets/vs-dash-catpick.min.js': (12673, '3a335439894cfcc974b95b8deadce0bf8c99212f530f1cd79a9ed69eae287cd6'),
 'admin2/_layout.php': (15973, '9d2155235dd10b9d28fc2eefc2c5485020936b13160019f1ceaa99bdf9f62c0b'),
}
STEPS = ['first_pop_del','popular_add','popular_remove','hide_miss','restore_miss',
         'standalone_guard_upsert','guard_off','guard_on','guard_final_off','from_miss_add','miss_syn_off']


class Stop(RuntimeError): pass
def need(condition, code):
    if not condition: raise Stop(code)
def digest(value): return hashlib.sha256(value).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()
def failure(exc):
    trusted = (isinstance(exc, Stop) or type(exc).__module__ in
               ('ap107_reviewed_db_common','ap107_reviewed_owner_helper'))
    return ({'code':str(exc)} if trusted and re.fullmatch(r'[a-z0-9_]+',str(exc))
            else {'code':'external_error','exception_type':type(exc).__name__})
def write_new(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2); handle.write('\n'); handle.flush(); os.fsync(handle.fileno())


def module_from(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    need(spec is not None and spec.loader is not None, 'module_loader_missing')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module


def pinned_inputs(inp):
    path = inp / 'ap107_live_execution.json'
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 65536, 'execution_input_invalid')
    execution = json.loads(path.read_text(encoding='utf-8'))
    need(execution.get('schema') == 'viksale-ap107-live-execution/v1'
         and execution.get('run_id') == RUN and execution.get('site') == SITE
         and execution.get('stream_id') == STREAM, 'execution_context_invalid')
    need(execution.get('mode') in ('acceptance','rollback_cache_compensation'), 'execution_mode_invalid')
    names = {'scope':'owned_scope.json','common':'ap107_db_common.py','owner':'owner_probe_v2.py',
             'guard':'ap107_live_guard.js','observe':'ap107_live_observe.js','dictionary':'cat-synonyms.json',
             'seed':'ap107_owned_seed.json','installation':'ap107_install_receipt.json',
             'previous_failure':'ap107_previous_live_failure.json'}
    rows = execution.get('inputs')
    need(type(rows) is dict and set(rows) == set(names), 'execution_input_roles_invalid')
    loaded = {}
    for key, name in names.items():
        row = rows[key]
        need(type(row) is dict and row.get('input_name') == name and type(row.get('size_bytes')) is int
             and 0 < row['size_bytes'] <= 2*1024*1024 and type(row.get('sha256')) is str
             and re.fullmatch(r'[a-f0-9]{64}',row['sha256']), 'input_descriptor_invalid')
        item = inp / name
        need(item.is_file() and not item.is_symlink() and item.stat().st_size == row['size_bytes'], 'input_file_invalid')
        raw = item.read_bytes(); need(digest(raw) == row['sha256'], 'input_pin_mismatch'); loaded[key] = raw
    for key, expected in (('common',COMMON_PIN),('owner',OWNER_PIN),('scope',SCOPE_PIN),
                          ('dictionary',DICTIONARY_PIN),('previous_failure',PREVIOUS_FAILURE_PIN)):
        need(digest(loaded[key]) == expected, 'frozen_input_drift')
    return execution, loaded


def single(rows, code):
    need(type(rows) is list and len(rows) == 1, code); return rows[0]


def verify_previous_failure(raw, seed, seed_sha, installation_sha):
    prior=json.loads(raw)
    need(prior.get('schema')=='viksale-ap107-live-crud/v1'
         and prior.get('status')=='failed_review_required' and prior.get('job_id')==PREVIOUS_LIVE_JOB
         and prior.get('run_id')==RUN and prior.get('site')==SITE and prior.get('stream_id')==STREAM
         and prior.get('mode')=='acceptance' and prior.get('error')=={'code':'admin_public_observation_failed'},
         'previous_failure_identity_unconfirmed')
    for key in ('native_clicks','native_text_inputs','native_keyboard_selections','db_execute_calls','site_file_writes'):
        need(type(prior.get(key)) is int and prior[key]==0,'previous_attempt_had_actions')
    guard=prior.get('last_guard_state')
    need(prior.get('steps')==[] and type(guard) is dict and guard.get('events')==[]
         and guard.get('owner_context') is True and guard.get('armed_step') is None
         and guard.get('armed_consumed') is False,'previous_guard_was_not_idle')
    blocked=guard.get('blocked')
    need(type(blocked) is dict and all(blocked.get(key)==0 for key in
         ('foreign_write','form','beacon','miss_telemetry','unarmed_mutation','unexpected_payload')),
         'previous_mutation_attempt_unconfirmed')
    need(all(prior.get('cleanup',{}).get(key) is True for key in
         ('task_tab_closed','original_tabs_preserved','browser_closed')),'previous_browser_cleanup_unconfirmed')
    objects=seed['objects']
    expected={'guard_synonym':[objects['guard_synonym']],'miss_synonym':[],
              'miss':[objects['miss']],'popular':[objects['popular']]}
    need(prior.get('owned_rows_after_failure')==expected,'previous_owned_rows_changed')
    evidence=prior.get('input_evidence',{})
    need(evidence.get('seed',{}).get('sha256')==seed_sha
         and evidence.get('installation',{}).get('sha256')==installation_sha,
         'previous_attempt_lineage_changed')
    return {'previous_job_id':PREVIOUS_LIVE_JOB,'receipt_sha256':digest(raw),
            'no_native_actions_or_guard_events':True,'owned_rows_equal_seed':True,'browser_cleanup_confirmed':True}


class Native:
    def __init__(self, driver, report):
        from selenium.common.exceptions import StaleElementReferenceException, NoSuchElementException
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support.ui import WebDriverWait
        self.d=driver; self.r=report; self.By=By; self.K=Keys; self.Wait=WebDriverWait
        self.observation_errors=(StaleElementReferenceException,NoSuchElementException)
    def wait(self, function, seconds=12):
        def observe(_):
            try: return function()
            except self.observation_errors:
                self.r['stale_or_missing_observation_retries'] = self.r.get('stale_or_missing_observation_retries',0)+1
                return False
        return self.Wait(self.d, seconds, poll_frequency=.15).until(observe)
    def el(self, selector): return self.d.find_element(self.By.CSS_SELECTOR, selector)
    def exists(self, selector): return bool(self.d.find_elements(self.By.CSS_SELECTOR,selector))
    def card(self, label): return self.el('section[aria-label="'+label+'"]')
    def button(self, label, scope):
        return scope.find_element(self.By.XPATH,'.//button[normalize-space(.)="'+label+'"]')
    def click(self, element):
        self.d.execute_script("arguments[0].scrollIntoView({block:'center',inline:'center',behavior:'instant'});",element)
        self.Wait(self.d,5,poll_frequency=.1).until(lambda d:d.execute_script(
            "const e=arguments[0],r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2,h=document.elementFromPoint(x,y);return r.width>0&&r.height>0&&x>=0&&y>=0&&x<innerWidth&&y<innerHeight&&(h===e||e.contains(h));",element))
        element.click(); self.r['native_clicks']+=1
    def fill(self, element, text):
        self.click(element); element.send_keys(self.K.CONTROL,'a'); element.send_keys(self.K.BACKSPACE)
        if text: element.send_keys(text)
        self.r['native_text_inputs']+=1
    def own_row(self, section, word):
        need(re.fullmatch(r'[a-z]+',word) is not None,'own_locator_word_invalid')
        return self.card(section).find_element(self.By.XPATH,'.//tr[.//b[normalize-space(.)="'+word+'"]]')
    def switch(self, word):
        return self.el('input[role="switch"][aria-label="Синоним «'+word+'» работает"]')
    def toggle(self, word): self.click(self.switch(word).find_element(self.By.XPATH,'..'))
    def popular_row(self, path):
        result=self.d.execute_script("""
          const card=document.querySelector('section[aria-label="Популярные"]');
          const rows=card?[...card.querySelectorAll('li')].filter(li=>
            li.firstElementChild&&li.firstElementChild.tagName==='SPAN'&&li.firstElementChild.textContent.trim()===arguments[0]):[];
          return rows.length===1?rows[0]:null;
        """,path)
        need(result is not None,'own_popular_control_not_unique'); return result
    def prepare_category(self, label, query, category):
        inp=self.el('input[role="combobox"][aria-label="'+label+'"]'); self.fill(inp,query)
        parent=category['path'].rsplit(' › ',1)[0] if ' › ' in category['path'] else ''
        def target():
            return self.d.execute_script("""
              const rows=[...document.querySelectorAll('.vs-cp__pop:not([hidden]) [role="option"]')].filter(row=>
                row.querySelector('.vs-cp__n')?.textContent===arguments[0]&&
                (row.querySelector('.vs-cp__p')?.textContent||'')===arguments[1]);
              return rows.length===1?rows[0].id:null;
            """,category['title'],parent)
        wanted=self.wait(target)
        for _ in range(15):
            if inp.get_attribute('aria-activedescendant') == wanted: break
            inp.send_keys(self.K.ARROW_DOWN)
        need(inp.get_attribute('aria-activedescendant') == wanted,'keyboard_target_not_selected')
        return inp
    def enter_category(self, inp):
        inp.send_keys(self.K.ENTER); self.r['native_keyboard_selections']+=1
    def choose_category(self, label, category):
        inp=self.prepare_category(label,category['title'],category); self.enter_category(inp)
        self.wait(lambda:self.el('select[aria-label="'+label+'"]').get_attribute('value')==str(category['id']))
    def dialog(self): return self.el('[role="dialog"][aria-label="Добавить синоним"]')
    def word(self): return self.el('[role="dialog"] input[aria-label="Слово или фраза"]')
    def standalone(self, word, category):
        self.click(self.button('Добавить синоним',self.card('Синонимы из админки')))
        self.wait(lambda:self.exists('[role="dialog"] input[aria-label="Слово или фраза"]'))
        self.fill(self.word(),word); self.choose_category('Категория для синонима',category)
    def from_miss(self, word, category):
        self.click(self.button('Добавить синоним',self.own_row('Что ищут и не находят',word)))
        self.wait(lambda:self.exists('[role="dialog"] input[aria-label="Слово или фраза"]'))
        need(self.word().get_attribute('value') == word,'from_miss_dialog_word_changed')
        self.choose_category('Категория для синонима',category)
    def save(self): self.click(self.button('Сохранить',self.dialog()))


class Run:
    def __init__(self, driver, api, common, scope, seed, base, observer, report, out, mode):
        self.d=driver;self.api=api;self.c=common;self.scope=scope;self.seed=seed;self.base=base
        self.observer=observer;self.r=report;self.out=out;self.mode=mode;self.n=Native(driver,report)
        objects=common.exact_seed(seed,scope)
        self.expected={'guard_synonym':[objects['guard_synonym']],'miss_synonym':[],
                       'miss':[objects['miss']],'popular':[objects['popular']]}
        self.cfg={'origin':SITE,'guardWord':scope['guard_word'],'missWord':scope['miss_word'],
                  'categoryId':scope['category']['id']}
        self.started=time.monotonic();self.number=0;self.observation_number=0
    def check_owner(self):
        current=self.d.execute_script("""
          const r=document.querySelector('[data-vd-root]'),n=performance.getEntriesByType('navigation')[0];
          return {origin:location.origin==='https://cc131013.tw1.ru',http:n?.responseStatus||null,
            owner:!!r&&r.getAttribute('data-role')==='owner',no_viewas:!!r&&!r.hasAttribute('data-viewas'),
            screen:!!r&&r.getAttribute('data-screen')==='catpick',guard:!!window.__ap107LiveGuard};
        """)
        need(current == {'origin':True,'http':200,'owner':True,'no_viewas':True,'screen':True,'guard':True},'owner_context_unconfirmed')
        need(time.monotonic()-self.started < 1080,'live_worker_deadline')
        return current
    def observe(self, dictionary=True, allow_empty_initial=False):
        self.check_owner()
        if allow_empty_initial:
            need(self.mode=='acceptance' and self.number==0 and self.observation_number==0
                 and self.r['steps']==[] and self.r['native_clicks']==0,'empty_initial_shape_out_of_scope')
        value=self.d.execute_async_script(self.observer,self.cfg,self.base,dictionary,allow_empty_initial)
        self.observation_number+=1
        record={'observation_number':self.observation_number,'after_mutation_step':self.number,
                'allow_empty_initial':allow_empty_initial,'observed_at_utc':now(),'observation':value}
        self.r['last_observation']=record
        write_new(self.out/('ui_observation_%02d.json'%self.observation_number),record)
        need(type(value) is dict and value.get('state')=='observed' and value.get('can_edit') is True,'admin_public_observation_failed')
        need(value.get('synthetic',{}).get('guard_key_matches') is True
             and value['synthetic'].get('miss_key_matches') is True,'synthetic_normalization_changed')
        return value
    def db(self): return self.c.read_owned(self.api,self.r,self.scope)
    def baseline(self):
        before=self.seed.get('baseline_popular'); now_rows=self.c.manual_popular(self.api,self.r)
        need(type(before) is list and all(row in now_rows for row in before),'baseline_popular_drift')
        need(all(row['cat_id']!=self.scope['category']['id'] for row in now_rows),'own_popular_remains')
        return now_rows
    def server_time(self):
        row=self.c.one(self.api,self.r,'SELECT DATE_FORMAT(UTC_TIMESTAMP(), \'%Y-%m-%d %H:%i:%s\') AS at_utc')
        value=row.get('at_utc');need(type(value) is str and re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}',value),'server_time_invalid')
        return value
    def step(self, name, action, transform, dom_check=None, new_row=False):
        self.check_owner(); before=self.db(); need(before==self.expected,'owned_row_drift_before_'+name)
        before_paint_id=self.n.switch(self.scope['guard_word']).id
        started=self.server_time() if new_row else None
        self.number+=1
        record={'sequence':self.number,'step':name,'at_utc':now(),'owned_before':copy.deepcopy(before),
                'automatic_retry':False,'native_event_attempted':False}
        # An immutable durable attempt exists before arming/clicking.
        write_new(self.out/('ui_attempt_%02d_%s.json'%(self.number,name)),record)
        self.r['steps'].append(record);self.r['last_step']=name
        need(self.d.execute_script('return window.__ap107LiveGuard.arm(arguments[0]);',name) is True,'mutation_arm_failed')
        record['native_event_attempted']=True
        action()
        def response_seen():
            state=self.d.execute_script('return window.__ap107LiveGuard.state();')
            events=[event for event in state['events'] if event['step']==name]
            return len(events)==1 and events[0].get('response_received') is True
        self.n.wait(response_seen,20)
        guard=self.d.execute_script('return window.__ap107LiveGuard.state();')
        event=[event for event in guard['events'] if event['step']==name]
        need(len(event)==1 and event[0].get('http_status')==200,'native_response_unconfirmed_'+name)
        need(guard['blocked']['unexpected_payload']==0 and guard['blocked']['unarmed_mutation']==0,
             'unexpected_application_write_blocked')
        after=self.db(); ended=self.server_time() if new_row else None
        expected=transform(copy.deepcopy(before),after,started,ended)
        need(after==expected,'owned_postcondition_failed_'+name)
        self.expected=copy.deepcopy(after)
        # Every reviewed paint() replaces paintSyn controls. Reacquire a fresh
        # marker so the next native action cannot race the response DOM paint.
        self.n.wait(lambda:self.n.switch(self.scope['guard_word']).id!=before_paint_id)
        if dom_check is not None:self.n.wait(dom_check)
        record.update(verified=True,owned_after=copy.deepcopy(after),native_response=event[0])
        write_new(self.out/('ui_postcondition_%02d_%s.json'%(self.number,name)),record)
        return after
    def toggle(self, name, word, group, active):
        old=self.n.switch(word).id
        def change(before,after,start,end):before[group][0]['active']=active;return before
        self.step(name,lambda:self.n.toggle(word),change,
                  lambda:self.n.switch(word).id!=old and self.n.switch(word).is_selected()==bool(active))
    def positive_lookup(self, query, category):
        inp=self.n.prepare_category('Проверить подсказчик',query,category)
        self.n.enter_category(inp)
        self.n.wait(lambda:self.n.el('#vdcpTry').get_attribute('value')==str(category['id']))
        inp.send_keys(self.n.K.ESCAPE)
    def acceptance(self):
        self.check_owner(); need(self.db()==self.expected,'initial_seed_rows_drifted')
        initial=self.observe(True,allow_empty_initial=True)
        need(initial['candidate_state_fields']=={'picker':True,'miss_hidden':True},'candidate_state_shape_missing')
        category=initial.get('owned_category')
        need(type(category) is dict and category['id']==2 and category['parent_id']==1
             and category['slug']=='avtomobili' and category['leaf'] is True,'owned_category_not_current_leaf')
        self.r['initial_observation']=initial
        def remove_pop(before,after,start,end):before['popular']=[];return before
        self.step('first_pop_del',lambda:self.n.click(self.n.button('Убрать',self.n.popular_row(category['path']))),remove_pop)
        first=self.observe(True);need(first['dictionary'].get('confirmed') is True,'full_dictionary_mapping_not_confirmed')
        self.r['dictionary_first_refresh']=first['dictionary']
        check=next(row for row in first['dictionary']['known'] if row['word']=='тачка')
        need(check['target_id']==category['id'],'known_owned_category_mapping_changed')
        self.positive_lookup(check['word'],category)
        self.r['known_native_keyboard_lookups']=1
        def add_pop(before,after,start,end):
            row=single(after['popular'],'popular_add_did_not_create_one_row')
            need(row['cat_id']==2 and type(row['added_by']) is int and row['added_by']>0
                 and start<=row['created_at']<=end,'popular_add_ownership_unconfirmed')
            before['popular']=[row];return before
        inp=self.n.prepare_category('Добавить в популярные',category['title'],category)
        self.step('popular_add',lambda:self.n.enter_category(inp),add_pop,new_row=True)
        self.step('popular_remove',lambda:self.n.click(self.n.button('Убрать',self.n.popular_row(category['path']))),remove_pop)
        def miss_state(status):
            def changed(before,after,start,end):before['miss'][0]['status']=status;return before
            return changed
        word=self.scope['miss_word']
        self.step('hide_miss',lambda:self.n.click(self.n.button('Не нужно',self.n.own_row('Что ищут и не находят',word))),miss_state('hidden'))
        self.n.click(self.n.button('Скрытые',self.n.card('Что ищут и не находят')))
        self.n.wait(lambda:self.n.own_row('Что ищут и не находят',word))
        self.step('restore_miss',lambda:self.n.click(self.n.button('Вернуть',self.n.own_row('Что ищут и не находят',word))),miss_state('new'))
        self.n.click(self.n.button('Текущие',self.n.card('Что ищут и не находят')))
        self.n.wait(lambda:self.n.own_row('Что ищут и не находят',word))
        guard=self.scope['guard_word'];self.n.standalone(guard,category)
        def enable_guard(before,after,start,end):before['guard_synonym'][0]['active']=1;return before
        self.step('standalone_guard_upsert',self.n.save,enable_guard,
                  lambda:not self.n.exists('[role="dialog"][aria-label="Добавить синоним"]'))
        enabled=self.observe(True);need(enabled['synthetic']['guard_target_present'],'guard_mapping_not_enabled')
        self.positive_lookup(guard,category)
        self.toggle('guard_off',guard,'guard_synonym',0)
        need(not self.observe(True)['synthetic']['guard_key_present'],'guard_mapping_not_removed')
        self.toggle('guard_on',guard,'guard_synonym',1)
        need(self.observe(True)['synthetic']['guard_target_present'],'guard_mapping_not_reenabled')
        self.positive_lookup(guard,category)
        self.toggle('guard_final_off',guard,'guard_synonym',0)
        need(not self.observe(True)['synthetic']['guard_key_present'],'guard_mapping_not_removed_final')
        self.n.from_miss(word,category)
        def add_miss_syn(before,after,start,end):
            row=single(after['miss_synonym'],'from_miss_synonym_not_unique')
            need(row['word']==word and row['cat_id']==2 and row['active']==1
                 and row['from_miss']==before['miss'][0]['id'] and row['id']!=before['guard_synonym'][0]['id']
                 and type(row['added_by']) is int and row['added_by']>0 and start<=row['created_at']<=end,
                 'from_miss_synonym_ownership_unconfirmed')
            before['miss_synonym']=[row];before['miss'][0]['status']='done';return before
        self.step('from_miss_add',self.n.save,add_miss_syn,
                  lambda:not self.n.exists('[role="dialog"][aria-label="Добавить синоним"]'),new_row=True)
        from_id=self.expected['miss_synonym'][0]['id']
        need(self.d.execute_script('return window.__ap107LiveGuard.registerFromMissId(arguments[0]);',from_id) is True,
             'from_miss_guard_binding_failed')
        need(self.observe(True)['synthetic']['miss_target_present'],'from_miss_mapping_not_enabled')
        self.positive_lookup(word,category)
        self.toggle('miss_syn_off',word,'miss_synonym',0)
        final=self.observe(True)
        need(final['dictionary'].get('confirmed') is True and final['synthetic_both_absent'] is True,
             'final_public_dictionary_or_synthetic_absence_failed')
        self.r['guard_before_reload']=self.d.execute_script('return window.__ap107LiveGuard.state();')
        events=self.r['guard_before_reload']['events']
        need([row['step'] for row in events]==STEPS and all(row.get('http_status')==200 for row in events),
             'native_mutation_sequence_mismatch')
        self.d.refresh();self.n.wait(lambda:self.n.exists('#vdcpTry-cp'))
        self.check_owner();reloaded=self.observe(True)
        need(reloaded['dictionary'].get('confirmed') is True and reloaded['synthetic_both_absent'] is True,
             'reload_public_postconditions_failed')
        need(self.db()==self.expected,'owned_rows_drifted_after_reload')
        self.r['final_observation']=reloaded
        self.r['objects']={key:(rows[0] if rows else None) for key,rows in self.expected.items()}
        self.r['baseline_popular']=self.seed['baseline_popular']
        self.r['manual_popular_after']=self.baseline()
        self.r.update(status='live_crud_verified',cleanup_allowed=True,public_synthetic_absent=True)
    def compensate(self, installation):
        self.expected=self.db()
        current=single(self.expected['guard_synonym'],'compensation_guard_not_unique')
        original=self.c.exact_seed(self.seed,self.scope)['guard_synonym']
        need({**current,'active':0}==original and current['active'] in (0,1)
             and current==installation['cache_compensation']['guard_synonym'], 'compensation_guard_ownership_drift')
        guard=self.scope['guard_word']
        if current['active']==0:self.toggle('comp_guard_on',guard,'guard_synonym',1)
        self.toggle('comp_guard_off',guard,'guard_synonym',0)
        state=self.observe(False)
        need(state['tree']['base_syn']==0 and state['synthetic_both_absent'] is True,
             'rollback_cache_compensation_unconfirmed')
        need(self.db()==self.expected,'owned_rows_drifted_after_compensation')
        self.r.update(schema='viksale-ap107-cache-compensation/v1',status='cache_compensation_verified',
                      public_synthetic_absent=True,cache_compensation_complete=True,
                      cleanup_allowed=False,final_observation=state,
                      objects={key:(rows[0] if rows else None) for key,rows in self.expected.items()})


def main():
    report={'schema':'viksale-ap107-live-crud/v1','status':'started','started_at_utc':now(),
            'run_id':RUN,'site':SITE,'stream_id':STREAM,'select_queries':0,'db_execute_calls':0,
            'site_file_writes':0,'native_clicks':0,'native_text_inputs':0,'native_keyboard_selections':0,
            'steps':[],'automatic_mutation_retry':False,'cleanup_allowed':False,'public_synthetic_absent':False,
            'cookies_storage_credentials_or_csrf_read':False,'raw_real_search_rows_exported':False,
            'full_page_screenshots_taken':False}
    inp=Path(os.environ.get('CLOUD_AGENT_INPUT_DIR',''));out=Path(os.environ.get('CLOUD_AGENT_OUTPUT_DIR',''))
    driver=service=owner=run=None; original=None; original_handles=[];task=None
    sink=None; result=2
    try:
        need(inp.is_absolute() and inp.is_dir() and out.is_absolute() and out.is_dir()
             and not (out/REPORT_NAME).exists(),'job_directories_invalid')
        execution,inputs=pinned_inputs(inp);job=execution.get('job_id');mode=execution['mode']
        need(type(job) is str and re.fullmatch(r'[a-f0-9]{32}',job),'job_id_invalid')
        if mode=='acceptance':need(job==LIVE_JOB,'live_job_identity_invalid')
        report.update(job_id=job,mode=mode,input_evidence=execution['inputs'])
        common=module_from(inp/'ap107_db_common.py','ap107_reviewed_db_common')
        owner=module_from(inp/'owner_probe_v2.py','ap107_reviewed_owner_helper')
        _,_,scope=common.context(job)
        seed=json.loads(inputs['seed']);common.exact_seed(seed,scope)
        installation=json.loads(inputs['installation'])
        need(installation.get('schema')=='viksale-ap107-install-result/v1'
             and installation.get('run_id')==RUN and installation.get('site')==SITE
             and installation.get('stream_id')==STREAM
             and installation.get('seed_receipt_sha256')==digest(inputs['seed']), 'installation_seed_binding_invalid')
        if mode=='acceptance':
            need(installation.get('status')=='dictionary_created_verified_cache_pending'
                 and installation.get('mode')=='dictionary_create'
                 and installation.get('job_id')==scope['dictionary_job_id']
                 and installation.get('creation_ownership_verified') is True
                 and installation.get('owned_seed_readback_verified') is True
                 and installation.get('cache_refresh_pending') is True
                 and installation.get('dictionary')=={'path':'content/cat-synonyms.json','size_bytes':19114,'sha256':DICTIONARY_PIN},
                 'dictionary_creation_receipt_unconfirmed')
            report['previous_failure_review']=verify_previous_failure(
                inputs['previous_failure'],seed,digest(inputs['seed']),digest(inputs['installation']))
        else:
            need(installation.get('status')=='dictionary_removed_verified_cache_pending'
                 and installation.get('originals_restored') is True
                 and installation.get('cache_compensation',{}).get('required') is True
                 and installation['cache_compensation'].get('state')=='pending'
                 and installation['cache_compensation'].get('normal_ui_only') is True,
                 'dictionary_rollback_receipt_unconfirmed')
            rows=installation.get('originals_restored_pins')
            need(type(rows) is list and len(rows)==3 and {r.get('path') for r in rows}==set(ORIGINALS), 'rollback_original_pin_scope_invalid')
            for row in rows:need((row.get('size_bytes'),row.get('sha256'))==ORIGINALS[row['path']], 'rollback_original_pin_mismatch')
        base=json.loads(inputs['dictionary']);need(type(base) is dict and type(base.get('syn')) is dict,'dictionary_input_shape_invalid')
        observer=inputs['observe'].decode('utf-8')
        config={'origin':SITE,'mode':mode,'categoryId':scope['category']['id'],
                'guardWord':scope['guard_word'],'missWord':scope['miss_word'],
                'guardSynId':seed['objects']['guard_synonym']['id'],'missId':seed['objects']['miss']['id']}
        guard=inputs['guard'].decode('utf-8');need(guard.count('__AP107_GUARD_CONFIGURATION__')==1,'guard_placeholder_invalid')
        guard=guard.replace('__AP107_GUARD_CONFIGURATION__',json.dumps(config,ensure_ascii=True))
        sink=owner.Discard()
        with contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):
            import sbx
            api=sbx.files_v2
            capabilities=common.unpack(api.capabilities())
            need(type(capabilities.get('features')) is dict
                 and capabilities['features'].get('database') is True,'database_read_capability_missing')
            ping=common.unpack(api.db_ping())
            need(ping.get('connected') is not False,'database_ping_explicit_failure')
            report['database_read_capability_confirmed']=True
            report['database_ping_completed_without_explicit_failure']=True
            checked_scope=copy.deepcopy(scope)
            if mode!='acceptance':
                for row in checked_scope['source_pins']:
                    if row['path'] in ORIGINALS:row['size_bytes'],row['sha256']=ORIGINALS[row['path']]
            common.source_gate(api,checked_scope,report,mode=='acceptance')
            need(os.name=='nt','windows_runtime_required')
            bundle=Path(sys.executable).resolve().parent.parent/'browser'
            chrome=bundle/'chrome'/'chrome.exe';chromedriver=bundle/'chromedriver.exe'
            need(chrome.is_file() and chromedriver.is_file(),'bundled_browser_missing')
            processes=owner.concurrency_metadata(chrome);report['preflight_process_counts']=processes
            need(not any(processes.values()),'competing_browser_or_driver')
            profile=Path(os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR',''))
            downloads=Path(os.environ.get('CLOUD_AGENT_BROWSER_DOWNLOAD_DIR',''))
            need(profile.is_absolute() and profile.is_dir() and downloads.is_absolute() and downloads.is_dir(), 'selected_browser_directories_invalid')
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            options=Options();options.binary_location=str(chrome)
            for arg in ('--user-data-dir='+str(profile),'--restore-last-session','--no-first-run',
                        '--no-default-browser-check','--window-size=1440,1100'):options.add_argument(arg)
            options.add_experimental_option('prefs',{'download.default_directory':str(downloads),'download.prompt_for_download':True})
            service=Service(str(chromedriver),log_output=os.devnull);driver=webdriver.Chrome(service=service,options=options)
            driver.set_page_load_timeout(40);driver.set_script_timeout(30)
            original_handles=list(driver.window_handles);original=driver.current_window_handle
            driver.switch_to.new_window('tab');task=driver.current_window_handle
            driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument',{'source':guard})
            driver.get(SITE+'/admin2/?s=catpick')
            run=Run(driver,api,common,scope,seed,base,observer,report,out,mode)
            run.n.wait(lambda:run.n.exists('#vdcpTry-cp'))
            if mode=='acceptance':run.acceptance()
            else:run.compensate(installation)
            result=0
    except Exception as exc:
        report.update(status='failed_review_required',cleanup_allowed=False,error=failure(exc))
        # No compensating clicks, mutation replay, SQL cleanup, or global restore.
        if run is not None:
            try:
                with contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):
                    report['owned_rows_after_failure']=run.db()
            except Exception as second:report['failure_readback_error']=failure(second)
    finally:
        if driver is not None:
            try:report['last_guard_state']=driver.execute_script('return window.__ap107LiveGuard?.state()||null;')
            except Exception as exc:report['guard_readback_error']=failure(exc)
        cleanup={'task_tab_closed':driver is None,'original_tabs_preserved':driver is None,'browser_closed':driver is None}
        if driver is not None:
            try:
                if task in driver.window_handles:driver.switch_to.window(task);driver.close()
                cleanup['task_tab_closed']=task not in driver.window_handles
                if original in driver.window_handles:
                    driver.switch_to.window(original)
                    cleanup['original_tabs_preserved']=all(h in driver.window_handles for h in original_handles)
            except Exception as exc:cleanup['tabs_error']=failure(exc)
            try:driver.quit();cleanup['browser_closed']=True
            except Exception as exc:cleanup['browser_error']=failure(exc)
        elif service is not None:
            try:service.stop();cleanup['browser_closed']=True
            except Exception as exc:cleanup['service_error']=failure(exc)
        report['cleanup']=cleanup
        if not all(cleanup.get(k) is True for k in ('task_tab_closed','original_tabs_preserved','browser_closed')):
            report.update(status='cleanup_incomplete_review_required',cleanup_allowed=False);result=2
        if sink is not None:report['suppressed_output_characters']=sink.count
        report['finished_at_utc']=now()
        report['limitations']=[
            'Ordinary UI writes have no atomic compare-and-mutate; fresh exact owned readbacks cannot eliminate every concurrent race.',
            'No mutation is retried after an uncertain result; partial owned state is retained for review.',
            'Site scripts may use their own storage and auth headers normally; the worker does not inspect them.',
            'Known no-result telemetry is blocked; disabled synthetic words are not typed in live search.',
            'Normal GETs can update cache/rate counters; this is not a network or OS sandbox.',
        ]
        if out.is_absolute() and out.is_dir() and not (out/REPORT_NAME).exists():write_new(out/REPORT_NAME,report)
    print(json.dumps({'status':report['status'],'cleanup_allowed':report['cleanup_allowed'],'report':REPORT_NAME}))
    return result


if __name__=='__main__':raise SystemExit(main())
