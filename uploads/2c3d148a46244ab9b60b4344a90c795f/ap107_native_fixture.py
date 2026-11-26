"""AP107 R2 native DOM fixture, loopback and synthetic data only.

Loads exact pinned dashboard UI/CSS, unchanged shared picker, and candidate min JS.
Never imports the site SDK, logs credentials, or visits the live site. This is a
frontend gate, not live acceptance of PHP, access controls, or database behavior.
"""
import base64
import contextlib
import ctypes
import hashlib
import io
import json
import os
import re
import sys
import threading
from copy import deepcopy
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

STREAM = 'stream_224b355297'
QUEUE = 'Garik1974/chatgpt-cloud-agent'
REPORT_NAME = 'ap107_native_fixture_report.json'
ROOT = Path(__file__).resolve().parent
WORD = 'квазипредмет'
PATHS = {12: 'Товары → Телефоны', 13: 'Товары → Инструменты'}

class CheckError(RuntimeError): pass

def need(condition, code):
    if not condition: raise CheckError(code)

def error_info(exc):
    return {'code':str(exc)} if isinstance(exc,CheckError) else {'code':'external_error','exception_type':type(exc).__name__}

def pin(data):
    return {'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),
            'git_blob':hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()}

class Discard(io.TextIOBase):
    def __init__(self): self.count=0
    def write(self,value): self.count+=len(value);return len(value)
    def flush(self): pass

def ensure_no_driver():
    # Same Win32 inventory guard as the accepted checklist R5 worker.
    from ctypes import wintypes
    need(os.name=='nt','windows_runtime_required')
    class Entry(ctypes.Structure):
        _fields_=[('dwSize',wintypes.DWORD),('cntUsage',wintypes.DWORD),('th32ProcessID',wintypes.DWORD),
            ('th32DefaultHeapID',ctypes.c_size_t),('th32ModuleID',wintypes.DWORD),('cntThreads',wintypes.DWORD),
            ('th32ParentProcessID',wintypes.DWORD),('pcPriClassBase',wintypes.LONG),('dwFlags',wintypes.DWORD),('szExeFile',wintypes.WCHAR*260)]
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes=[wintypes.DWORD,wintypes.DWORD];k.CreateToolhelp32Snapshot.restype=wintypes.HANDLE
    for name in ('Process32FirstW','Process32NextW'):
        getattr(k,name).argtypes=[wintypes.HANDLE,ctypes.POINTER(Entry)];getattr(k,name).restype=wintypes.BOOL
    k.CloseHandle.argtypes=[wintypes.HANDLE];k.CloseHandle.restype=wintypes.BOOL
    snapshot=k.CreateToolhelp32Snapshot(2,0);need(snapshot!=ctypes.c_void_p(-1).value,'process_inventory_unavailable')
    count=0
    try:
        entry=Entry();entry.dwSize=ctypes.sizeof(entry)
        need(k.Process32FirstW(snapshot,ctypes.byref(entry)),'process_inventory_unavailable')
        while True:
            count+=entry.szExeFile.lower()=='chromedriver.exe';ctypes.set_last_error(0)
            if not k.Process32NextW(snapshot,ctypes.byref(entry)):
                need(ctypes.get_last_error()==18,'process_inventory_incomplete');break
    finally:k.CloseHandle(snapshot)
    need(count==0,'existing_chromedriver_do_not_start_parallel')

class State:
    def __init__(self):
        self.lock=threading.RLock();self.release=threading.Event();self.started=threading.Event()
        self.hold=False;self.fail=False;self.calls=[];self.unexpected=[];self.theme='dark'
        self.syn=[{'id':31,'word':WORD,'cat_id':12,'path':PATHS[12],'active':1,'at':'26.11.2026 12:00'}]
        self.miss=[]
        self.hidden=[{'id':72,'q':'скрытыйпример','n':1,'st':'hidden','at':'26.11.2026 12:00','sg':[{'id':12,'path':PATHS[12]}]}]
        self.pop=[]
    def response(self):
        with self.lock:
            synonyms={}
            for s in self.syn:
                if s['active']:synonyms.setdefault(s['word'],[]).append(s['cat_id'])
            return deepcopy({'can_edit':True,'tree':{'v':'synthetic-r2','n':3,'leaf':2,'syn':len(synonyms),'base_syn':0},
                'picker':{'v':'synthetic-r2','n':[[1,0,'goods','Товары',''],[12,1,'phones','Телефоны',''],[13,1,'tools','Инструменты','']],
                          'syn':synonyms,'pop':[p['id'] for p in self.pop] or [12]},
                'syn':self.syn,'miss':self.miss,'miss_hidden':self.hidden,'pop':self.pop,'pop_now':[{'id':12,'path':PATHS[12]}]})
    def pending(self):
        with self.lock:self.release.clear();self.started.clear();self.hold=True
    def mutate(self,body):
        action=body.get('action')
        need(action in ('syn_add','syn_set','miss_set','pop_add','pop_del'),'unexpected_synthetic_action')
        with self.lock:
            self.calls.append(deepcopy(body));held=self.hold;fail=self.fail
            self.hold=False;self.fail=False
        if held:
            self.started.set();need(self.release.wait(25),'synthetic_pending_not_released')
        if fail:return 500,{'error':{'code':'SYNTHETIC_FAILURE','message':'Синтетическая ошибка сохранения'}}
        with self.lock:
            if action=='syn_add':
                cat=int(body['cat_id']);need(cat in PATHS,'invalid_synthetic_category')
                self.syn.append({'id':max(s['id'] for s in self.syn)+1,'word':body['word'],'cat_id':cat,'path':PATHS[cat],'active':1,'at':'26.11.2026 12:01'})
                for miss in self.miss:
                    if miss['id']==body.get('from_miss'):miss['st']='done'
            elif action=='syn_set':
                next(s for s in self.syn if s['id']==int(body['id']))['active']=int(body['active'])
            elif action=='miss_set':
                rows=self.miss+self.hidden
                for row in rows:
                    if row['id'] in body['ids']:row['st']=body['status']
                self.miss=[r for r in rows if r['st']!='hidden'];self.hidden=[r for r in rows if r['st']=='hidden']
            elif action=='pop_add':
                cat=int(body['cat_id']);need(cat in PATHS,'invalid_synthetic_category')
                if not any(p['id']==cat for p in self.pop):self.pop.append({'id':cat,'path':PATHS[cat]})
            elif action=='pop_del':self.pop=[p for p in self.pop if p['id']!=int(body['cat_id'])]
        return 200,self.response()

def start_server(assets,state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send_data(self,code,data,mime='application/json; charset=utf-8'):
            if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
            self.send_response(code);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.send_header('X-Content-Type-Options','nosniff');self.end_headers()
            try:self.wfile.write(data)
            except (BrokenPipeError,ConnectionResetError):pass
        def do_GET(self):
            u=urlsplit(self.path);path=u.path
            if path in ('/','/admin2/'):return self.send_data(200,assets['fixture.html'],'text/html; charset=utf-8')
            if path.startswith('/assets/') and path[8:] in assets:
                name=path[8:];mime='text/css' if name.endswith('.css') else 'application/javascript'
                return self.send_data(200,assets[name],mime+'; charset=utf-8')
            if path=='/fixture/catpick' and parse_qs(u.query).get('action')==['get']:return self.send_data(200,state.response())
            if path=='/api/v7/cats':return self.send_data(200,state.response()['picker'])
            if path=='/fixture/dash' and parse_qs(u.query).get('action')==['badges']:
                return self.send_data(200,{'items':{},'problems':0,'notify_unread':0,'prefs':{'theme':state.theme,'dim':0},'gate':{'setup':True,'ok':{'login':True}}})
            if path=='/fixture/logo.svg' or path.startswith('/uploads/ad_categories/icons/'):
                return self.send_data(200,b'<svg xmlns="http://www.w3.org/2000/svg" width="133" height="40"><rect width="133" height="40" fill="#565287"/><text x="6" y="26" fill="white" font-size="18">AP107 fixture</text></svg>','image/svg+xml')
            if path=='/favicon.ico':return self.send_data(204,b'','image/x-icon')
            with state.lock:state.unexpected.append({'method':'GET','path':path[:100]})
            return self.send_data(404,{'error':{'message':'Unknown synthetic route'}})
        def do_POST(self):
            u=urlsplit(self.path)
            try:
                size=int(self.headers.get('Content-Length','0'));need(0<size<5000,'unexpected_body_size')
                body=json.loads(self.rfile.read(size))
                if u.path=='/fixture/catpick':
                    code,data=state.mutate(body);return self.send_data(code,data)
                if u.path=='/fixture/dash' and parse_qs(u.query).get('action')==['pref_save'] and body.get('k')=='theme' and body.get('v') in ('light','dark'):
                    state.theme=body['v'];return self.send_data(200,{'ok':True})
                if u.path=='/api/v7/suggest/miss':return self.send_data(200,{'ok':True})
                with state.lock:state.unexpected.append({'method':'POST','path':u.path[:100]})
                return self.send_data(403,{'error':{'message':'Unknown synthetic mutation'}})
            except Exception as exc:
                with state.lock:state.unexpected.append({'method':'POST','error':error_info(exc)})
                return self.send_data(500,{'error':{'message':'Synthetic server contract failed'}})
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.daemon_threads=True
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server,'http://127.0.0.1:'+str(server.server_port)

class Native:
    def __init__(self,driver,state,report,out,origin):
        from selenium.common.exceptions import StaleElementReferenceException
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support.ui import WebDriverWait
        self.d=driver;self.s=state;self.r=report;self.out=out;self.origin=origin;self.By=By;self.K=Keys;self.Wait=WebDriverWait
        self.Stale=StaleElementReferenceException
    def wait(self,fn):
        # Observations only: fn reacquires DOM elements on each bounded poll.
        # An async paint may detach a node between find_element and its read.
        # Native clicks/key actions are deliberately never retried here.
        def observe(_):
            try:return fn()
            except self.Stale:
                self.r['stale_observation_retries']=self.r.get('stale_observation_retries',0)+1
                return False
        return self.Wait(self.d,10,poll_frequency=.1).until(observe)
    def el(self,selector):return self.d.find_element(self.By.CSS_SELECTOR,selector)
    def exists(self,selector):return bool(self.d.find_elements(self.By.CSS_SELECTOR,selector))
    def button(self,text,scope=None):
        root=scope or self.d
        return root.find_element(self.By.XPATH,'.//button[normalize-space(.)="'+text+'"]')
    def click(self,element):
        # Native pointer click only after instant scroll and a stable hit test.
        self.d.execute_script("arguments[0].scrollIntoView({block:'center',inline:'center',behavior:'instant'});",element)
        self.Wait(self.d,5,poll_frequency=.1).until(lambda d:d.execute_script("const e=arguments[0],r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2,h=document.elementFromPoint(x,y);return r.width>0&&r.height>0&&x>=0&&y>=0&&x<innerWidth&&y<innerHeight&&(h===e||e.contains(h));",element))
        element.click();self.r['native_clicks']+=1
    def fill(self,element,text):
        self.click(element);element.send_keys(self.K.CONTROL,'a');element.send_keys(self.K.BACKSPACE)
        if text:element.send_keys(text)
    def card(self,label):return self.el('section[aria-label="'+label+'"]')
    def select(self,label,query,category):
        inp=self.el('input[role="combobox"][aria-label="'+label+'"]');self.fill(inp,query)
        self.wait(lambda:self.exists('.vs-cp__pop:not([hidden]) [role="option"][aria-selected="true"]'))
        inp.send_keys(self.K.ENTER)
        if label=='Добавить в популярные':
            # The real module immediately clears this input after dispatching
            # pop_add; its selected value is intentionally transient.
            self.wait(lambda:any(p['id']==category for p in self.s.pop))
        else:self.wait(lambda:self.el('select[aria-label="'+label+'"]').get_attribute('value')==str(category))
        return inp
    def dialog(self):return self.el('[role="dialog"][aria-label="Добавить синоним"]')
    def open_dialog(self):
        self.click(self.button('Добавить синоним',self.card('Синонимы из админки')))
        self.wait(lambda:self.exists('[role="dialog"] input[aria-label="Слово или фраза"]'))
    def word(self):return self.el('[role="dialog"] input[aria-label="Слово или фраза"]')
    def save(self):self.click(self.button('Сохранить',self.dialog()))
    def result(self,name,details=None):self.r['checks'].append({'check':name,'passed':True,**(details or {})})
    def ready(self):
        self.wait(lambda:self.exists('#vdcpTry-cp') and self.exists('input[role="switch"]'))
        need(self.d.execute_script('return location.origin')==self.origin,'fixture_origin_changed')
        need(self.exists('meta[name="ap107-synthetic-fixture"]'),'fixture_marker_missing')
    def exercise(self):
        self.r['phase']='initial_dom_and_keyboard'
        self.ready()
        # Search and keyboard, followed by exact DOM no-result behavior after toggle.
        inp=self.select('Проверить подсказчик',WORD,12)
        need('id 12' in self.card('Проверить').text,'enter_did_not_update_selection')
        self.fill(inp,'инструменты');inp.send_keys(self.K.ESCAPE)
        self.wait(lambda:self.el('#vdcpTry-cp').get_attribute('aria-expanded')=='false')
        need(self.el('#vdcpTry').get_attribute('value')=='12','escape_changed_selection')
        self.result('real_picker_search_enter_escape')
        self.r['phase']='synonym_toggle'
        for active in (False,True):
            control=self.el('input[role="switch"][aria-label="Синоним «'+WORD+'» работает"]')
            prior_switch_id=control.id
            self.click(control.find_element(self.By.XPATH,'..'))
            def switched():
                fresh=self.el('input[role="switch"][aria-label="Синоним «'+WORD+'» работает"]')
                # paint() feeds the picker, then paintSyn() replaces this table.
                # The old native checkbox already has its new checked value;
                # wait for the response-rendered control before searching.
                return fresh.id!=prior_switch_id and fresh.is_selected()==active and self.s.syn[0]['active']==int(active)
            self.wait(switched)
            self.fill(self.el('#vdcpTry-cp'),WORD)
            def search_rendered():
                if self.el('#vdcpTry-cp').get_attribute('value')!=WORD:return False
                live=self.el('.vs-cp__pop:not([hidden]) .vs-cp__sr').get_attribute('textContent')
                return live.startswith('Найдено: ') if active else live=='Ничего не нашли'
            self.wait(search_rendered)
            empty=self.d.find_elements(self.By.CSS_SELECTOR,'.vs-cp__pop:not([hidden]) .vs-cp__empty')
            need(bool(empty)!=active,'synonym_toggle_did_not_replace_picker_search_data')
            self.el('#vdcpTry-cp').send_keys(self.K.ESCAPE)
        self.result('disable_reenable_synonym_updates_real_picker_same_page')
        self.r['phase']='popular_add_remove'
        # Manual popularity replaces fallback and removal restores fallback.
        self.select('Добавить в популярные','инструменты',13)
        self.wait(lambda:'Заданы здесь' in self.card('Популярные').text)
        need(self.s.pop==[{'id':13,'path':PATHS[13]}],'popular_add_wrong_payload')
        self.click(self.button('Убрать',self.card('Популярные')))
        self.wait(lambda:not self.s.pop and 'Не заданы' in self.card('Популярные').text)
        self.result('popular_manual_add_remove_and_fallback')
        self.r['phase']='empty_current_hidden_restore_hide'
        # The initial current list is empty: standalone Add must still be present.
        need('Слов без результата пока нет.' in self.card('Что ищут и не находят').text,'fixture_current_list_not_empty')
        self.open_dialog();self.click(self.button('Отмена',self.dialog()))
        self.click(self.button('Скрытые',self.card('Что ищут и не находят')))
        self.wait(lambda:'скрытыйпример' in self.card('Что ищут и не находят').text)
        self.click(self.button('Вернуть',self.card('Что ищут и не находят')))
        self.wait(lambda:len(self.s.miss)==1 and not self.s.hidden)
        self.click(self.button('Текущие',self.card('Что ищут и не находят')))
        self.wait(lambda:'скрытыйпример' in self.card('Что ищут и не находят').text)
        self.click(self.button('Добавить синоним',self.card('Что ищут и не находят')))
        self.wait(lambda:self.word().get_attribute('value')=='скрытыйпример')
        need(self.el('select[aria-label="Категория для синонима"]').get_attribute('value')=='12','suggested_category_not_prefilled')
        self.click(self.button('Отмена',self.dialog()))
        self.click(self.button('Не нужно',self.card('Что ищут и не находят')))
        self.wait(lambda:not self.s.miss and len(self.s.hidden)==1)
        self.result('standalone_add_empty_current_and_hidden_restore_hide')
        self.r['phase']='failed_save_preserves_form'
        # Failed save must retain raw text + chosen category; payload is scrubbed.
        self.open_dialog();raw='кот person@example.invalid https://example.invalid 2026'
        self.fill(self.word(),raw);self.select('Категория для синонима','телефоны',12)
        self.s.fail=True;self.save()
        self.wait(lambda:any('Синтетическая ошибка сохранения' in e.text for e in self.d.find_elements(self.By.CSS_SELECTOR,'.vd-toast')))
        need(self.word().get_attribute('value')==raw and self.el('select[aria-label="Категория для синонима"]').get_attribute('value')=='12','error_did_not_preserve_form')
        need(self.s.calls[-1]['word']=='кот','sensitive_like_synthetic_parts_not_scrubbed')
        self.result('failed_save_retains_form_and_scrubs_email_url_digits')
        self.r['phase']='slow_save_duplicate_guard'
        # A held response, native double click, and successful close without edits.
        self.s.pending();before=len(self.s.calls);self.save()
        self.wait(lambda:self.s.started.is_set());self.save()
        need(len(self.s.calls)==before+1 and self.exists('[role="dialog"][aria-label="Добавить синоним"]'),'duplicate_save_or_premature_close')
        self.s.release.set();self.wait(lambda:not self.exists('[role="dialog"][aria-label="Добавить синоним"]'))
        need('кот' in self.card('Синонимы из админки').text,'successful_add_not_visible')
        self.result('slow_response_prevents_duplicate_and_closes_only_on_success')
        self.r['phase']='late_success_preserves_new_edits'
        # Edits during the first save must survive that earlier successful reply.
        self.open_dialog();self.fill(self.word(),'первое слово');self.select('Категория для синонима','телефоны',12)
        self.s.pending();self.save();self.wait(lambda:self.s.started.is_set())
        self.fill(self.word(),'несохранённая правка');self.select('Категория для синонима','инструменты',13)
        self.s.release.set();self.wait(lambda:'первое слово' in self.card('Синонимы из админки').text)
        need(self.word().get_attribute('value')=='несохранённая правка' and self.el('select[aria-label="Категория для синонима"]').get_attribute('value')=='13','late_success_lost_new_edits')
        self.save();self.wait(lambda:not self.exists('[role="dialog"][aria-label="Добавить синоним"]'))
        need(any(s['word']=='несохраненная правка' and s['cat_id']==13 for s in self.s.syn),'new_edits_not_saved')
        self.select('Проверить подсказчик','несохранённая правка',13)
        self.result('late_success_preserves_new_word_category_and_subsequent_save')
    def layouts(self):
        rows=[]
        for width,height in ((1440,1000),(375,812)):
            self.d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride',{'width':width,'height':height,'deviceScaleFactor':1,'mobile':False})
            for theme in ('dark','light'):
                self.r['phase']='layout_'+str(width)+'_'+theme
                if self.d.execute_script('return document.documentElement.dataset.theme')!=theme:
                    self.click(self.el('button[aria-label="Тема оформления"]'))
                    self.click(self.el('button[data-theme-set="'+theme+'"]'))
                self.open_dialog();self.fill(self.word(),'пример для формы')
                inp=self.el('input[role="combobox"][aria-label="Категория для синонима"]')
                self.fill(inp,'инструменты');self.wait(lambda:self.exists('.vs-cp__pop:not([hidden]) [role="option"]'))
                geometry=self.d.execute_script("""
                  const d=document.querySelector('[role="dialog"][aria-label="Добавить синоним"]'),p=document.querySelector('.vs-cp__pop:not([hidden])'),i=d.querySelector('input[role="combobox"]');
                  const rect=e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom};};
                  return {viewport:{w:innerWidth,h:innerHeight,client:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth},theme:document.documentElement.dataset.theme,
                    dialog:rect(d),picker:rect(p),input:rect(i),popup_light:p.classList.contains('vs-cp--light'),input_bg:getComputedStyle(i).backgroundColor,input_fg:getComputedStyle(i).color};
                """)
                v=geometry['viewport'];need(v['w']==width and geometry['theme']==theme,'viewport_or_theme_not_applied')
                need(v['scroll']<=v['client']+1,'horizontal_document_overflow')
                for key in ('dialog','picker','input'):
                    rect=geometry[key];need(rect['x']>=-1 and rect['right']<=v['w']+1 and rect['w']>20,key+'_outside_horizontal_viewport')
                need(geometry['picker']['y']>=-1 and geometry['picker']['bottom']<=v['h']+1,'picker_outside_vertical_viewport')
                need(geometry['popup_light']==(theme=='light'),'picker_theme_not_following_real_input')
                need(self.d.execute_script('return location.origin')==self.origin and self.exists('meta[name="ap107-synthetic-fixture"]'),'unsafe_screenshot_context')
                name='ap107_fixture_'+str(width)+'_'+theme+'.png'
                need(self.d.save_screenshot(str(self.out/name)),'screenshot_failed')
                rows.append({'width':width,'theme':theme,'geometry':geometry,'screenshot':name})
                inp.send_keys(self.K.ESCAPE)
                self.click(self.button('Отмена',self.dialog()))
        self.r['layouts']=rows
        self.result('desktop_mobile375_light_dark_real_dialog_and_picker',{'variants':4,'synthetic_screenshots':4})

def main():
    job=os.environ.get('CLOUD_AGENT_JOB_ID','');need(re.fullmatch(r'[0-9a-f]{32}',job) is not None,'invalid_job_context')
    need(os.environ.get('CLOUD_AGENT_STREAM_ID')==STREAM,'stream_mismatch')
    need(os.environ.get('CLOUD_AGENT_REPOSITORY')==QUEUE and os.environ.get('CLOUD_AGENT_BRANCH')=='main','queue_context_mismatch')
    site=urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL',''))
    need(site.scheme=='https' and site.netloc=='cc131013.tw1.ru' and site.path in ('','/') and not site.query and not site.fragment,'site_context_mismatch')
    out=Path(os.environ['CLOUD_AGENT_OUTPUT_DIR']).resolve();need(out.is_dir() and not (out/REPORT_NAME).exists(),'output_invalid_or_existing')
    report={'schema':'viksale-ap107-native-fixture/v1','job_id':job,'stream_id':STREAM,'status':'started',
        'started_at':datetime.now(timezone.utc).isoformat(),'checks':[],'native_clicks':0,'live_acceptance':False,
        'site_navigations':0,'site_writes':False,'database_calls':0,'files_api_calls':0,
        'fixture':'exact real dashboard UI/CSS + unchanged shared picker + candidate R2 min JS; synthetic loopback API only',
        'limitations':['Does not exercise PHP or live database','Does not establish owner access','No existing-record synonym edit UI exists; pending dialog edits are exercised']}
    driver=service=server=None;original=task=origin=None;handles=[];sink=Discard();state=State()
    with contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):
        try:
            manifest=json.loads((ROOT/'native_inputs_manifest.json').read_text(encoding='utf-8'))
            assets={}
            for entry in manifest['inputs']:
                path=ROOT/entry['stage_name'];raw=path.read_bytes()
                need(pin(raw)==entry['file_pin'],'fixture_input_pin_mismatch')
                data=base64.b64decode(raw,validate=False) if entry['encoding']=='base64' else raw
                need(pin(data)==entry['decoded_pin'],'fixture_decoded_pin_mismatch')
                assets[entry['asset']]=data
            report['verified_inputs']=[{'asset':e['asset'],**e['decoded_pin']} for e in manifest['inputs']]
            ensure_no_driver()
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            bundle=Path(sys.executable).resolve().parent.parent/'browser';chrome=bundle/'chrome'/'chrome.exe';driverbin=bundle/'chromedriver.exe'
            need(chrome.is_file() and driverbin.is_file(),'bundled_browser_unavailable')
            p=os.environ.get('CLOUD_AGENT_BROWSER_PROFILE_DIR','');d=os.environ.get('CLOUD_AGENT_BROWSER_DOWNLOAD_DIR','')
            need(bool(p) and Path(p).is_absolute() and Path(p).is_dir() and bool(d) and Path(d).is_absolute() and Path(d).is_dir(),'selected_browser_directories_unavailable')
            options=Options();options.binary_location=str(chrome)
            for arg in ('--user-data-dir='+p,'--restore-last-session','--no-first-run','--no-default-browser-check','--window-size=1440,1100'):options.add_argument(arg)
            options.add_experimental_option('prefs',{'download.default_directory':d,'download.prompt_for_download':True})
            service=Service(str(driverbin),log_output=os.devnull);driver=webdriver.Chrome(service=service,options=options)
            driver.set_page_load_timeout(40);driver.set_script_timeout(15)
            handles=list(driver.window_handles);original=driver.current_window_handle
            driver.switch_to.new_window('tab');task=driver.current_window_handle
            driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument',{'source':assets['network-guard.js'].decode()})
            server,origin=start_server(assets,state)
            driver.get(origin+'/admin2/?s=catpick')
            native=Native(driver,state,report,out,origin);native.exercise();native.layouts()
            guard=driver.execute_script('return window.__ap107FixtureGuard');report['network_guard']=guard
            need(isinstance(guard,dict) and guard['blocked']==len(guard['events']) and all(e['known_security_script'] for e in guard['events']),'unexpected_blocked_network_or_incomplete_guard_log')
            need(not guard['javascript_errors'],'javascript_error_on_fixture')
            need(not state.unexpected,'unexpected_loopback_request')
            report['synthetic_mutations']=deepcopy(state.calls)
            report['unexpected_loopback_requests']=state.unexpected
            report['phase']='complete'
            report['status']='passed'
        except Exception as exc:
            report.update(status='incomplete',error=error_info(exc));report['checks_completed']=len(report['checks'])
            if driver is not None and task:
                try:
                    if driver.current_window_handle==task:report['network_guard']=driver.execute_script('return window.__ap107FixtureGuard||null')
                except Exception:pass
                try:
                    if origin and driver.current_window_handle==task and driver.execute_script("return location.origin===arguments[0]&&!!document.querySelector('meta[name=ap107-synthetic-fixture]')",origin):
                        name='ap107_fixture_failure.png'
                        if driver.save_screenshot(str(out/name)):report['failure_screenshot']=name
                        report['failure_ui']=driver.execute_script("return {ready:document.readyState,dialogs:document.querySelectorAll('[role=dialog]').length,comboboxes:document.querySelectorAll('[role=combobox]').length,viewport:innerWidth,theme:document.documentElement.dataset.theme};")
                except Exception:pass
            report['unexpected_loopback_requests']=state.unexpected
        finally:
            state.release.set()
            cleanup={'task_tab_closed':driver is None,'original_tabs_preserved':driver is None,'browser_closed':driver is None,'loopback_stopped':server is None}
            if driver is not None:
                try:
                    if task and task in driver.window_handles:
                        driver.switch_to.window(task)
                        driver.execute_cdp_cmd('Emulation.clearDeviceMetricsOverride',{})
                        driver.close()
                    cleanup['task_tab_closed']=not task or task not in driver.window_handles
                    cleanup['original_tabs_preserved']=all(h in driver.window_handles for h in handles)
                    if original in driver.window_handles:driver.switch_to.window(original)
                except Exception as exc:cleanup['tab_error']=error_info(exc)
                try:driver.quit();cleanup['browser_closed']=True
                except Exception as exc:cleanup['quit_error']=error_info(exc)
            elif service is not None:
                try:service.stop()
                except Exception:pass
            if server is not None:
                try:server.shutdown();server.server_close();cleanup['loopback_stopped']=True
                except Exception as exc:cleanup['server_error']=error_info(exc)
            report['cleanup']=cleanup
            if not all(cleanup.get(k) is True for k in ('task_tab_closed','original_tabs_preserved','browser_closed','loopback_stopped')):report['status']='incomplete'
    report['suppressed_runtime_output_characters']=sink.count;report['finished_at']=datetime.now(timezone.utc).isoformat()
    (out/REPORT_NAME).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'report':REPORT_NAME,'status':report['status'],'checks':len(report['checks']),'live_acceptance':False}))
    return 0 if report['status']=='passed' else 2

if __name__=='__main__':sys.exit(main())
