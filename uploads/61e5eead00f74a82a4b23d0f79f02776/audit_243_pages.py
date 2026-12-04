"""Paired original/Timeweb page census and native UI-edge observations.

No application/source/server writes; original HTML is rendered on its real Windows
file URLs. Address-bar diagnostic coverage and clicked UI coverage are separate.
Only a new incognito session is used. Existing owner browser values are not read.
"""
from pathlib import Path
from urllib.parse import urlsplit, unquote, quote
import base64
import hashlib
import gzip
import importlib.util
import json
import os
import re
import socket
import sys
import time
import zipfile

JOB_ID = '61e5eead00f74a82a4b23d0f79f02776'
STREAM = 'stream_224b355297'
ORIGIN = 'https://viksale-review-cc131013.tw1.ru'
PREFIX = '/__local_source/'
ROOT_NAME = 'ЛК ВикСейл — для Виктора (GPT)'
DESKTOP = Path(r'C:\Users\igor_\Desktop')
ROOT = DESKTOP / ROOT_NAME
MAIN = ROOT_NAME + '/44_Главная — варианты дизайна/Вариант_1_Витрина/index.html'
INPUT_PINS = {'profile_diagnostic.py': [17254, '5157b20169a74fc7d6a93b86fd01784d520e20b666bb5250fcf7d5c85d82b501'], 'singleton_preflight.py': [13961, '6dedf68d992db856682363563133b9744da2a4b2d81e7b6f9479239e1d094905'], 'qa_reference_base.py': [28744, '2e721143b3b9cc3fbb9d686d5f5ce80fb1cb2280824b12ba907c44223b25e082'], 'qa_postport_v3.py': [37556, '934ac76204996a3efe26829c05db53180313e40580723686500eb18972f2df09'], 'HTML_243_INVENTORY.json': [67473, '57687658f5d680154e098ae4bf9dcceb165b59766e71728e86cef07e13e69dc5']}
PAGES = []
BY_PATH = {}
Q = None
BASE = None
SCREEN_BYTES = 0
SOURCE_UI_EDGES = []


class CaptureVolumes:
    def __init__(self, output, kind):
        self.output,self.kind,self.paths,self.current,self.used=output,kind,[],None,0
    def __enter__(self):return self
    def __exit__(self,*args):
        if self.current:self.current.close()
    def writestr(self,name,raw):
        if self.current is None or self.used+len(raw)>20*1024*1024:
            if self.current:self.current.close()
            path=self.output/(self.kind+'_PAGE_CAPTURES_'+str(len(self.paths)+1).zfill(2)+'.zip')
            self.paths.append(path);self.current=zipfile.ZipFile(path,'x',zipfile.ZIP_DEFLATED,compresslevel=2);self.used=0
        self.current.writestr(name,raw);self.used+=len(raw)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(ok, code):
    if not ok:
        raise RuntimeError(code)


def norm(url):
    p = urlsplit(url)
    path = unquote(p.path)
    if p.scheme == 'file':
        start = unquote(urlsplit(DESKTOP.as_uri()).path).rstrip('/') + '/'
        if path.startswith(start):
            return path[len(start):]
    if p.scheme == 'https' and p.netloc == urlsplit(ORIGIN).netloc and path.startswith(PREFIX):
        return path[len(PREFIX):]
    return None


def target(kind, path):
    return ((DESKTOP / path).as_uri() if kind == 'SOURCE' else ORIGIN + PREFIX + quote(path, safe='/')) + '?theme=dark'


def safe_context(driver, kind):
    p = urlsplit(driver.current_url)
    if p.scheme == 'chrome-error':
        raise Q.Stop('BROWSER_ERROR_NO_BYPASS')
    if kind == 'HOST':
        check(p.scheme == 'https' and p.netloc == urlsplit(ORIGIN).netloc, 'HOST_LEFT_PREVIEW')
    else:
        check(norm(driver.current_url) in BY_PATH, 'SOURCE_LEFT_PINNED_HTML_GRAPH')


def source_pins():
    result = []
    for row in PAGES:
        p = DESKTOP / row['path']
        try:
            st = p.lstat()
            check(not p.is_symlink() and not (getattr(st, 'st_file_attributes', 0) & 0x400), 'SOURCE_REPARSE')
            b = p.read_bytes()
            actual = hashlib.sha1(b'blob ' + str(len(b)).encode() + b'\0' + b).hexdigest()
            result.append({'id': row['id'], 'path': row['path'], 'bytes': len(b), 'git_blob_sha1': actual,
                           'match': len(b) == row['bytes'] and actual == row['git_blob_sha1']})
        except Exception as e:
            result.append({'id': row['id'], 'path': row['path'], 'error': type(e).__name__, 'match': False})
    check(next(x for x in result if x['path'] == MAIN)['match'], 'MAIN_SOURCE_PIN_MISMATCH')
    return result


DOM = r'''
const h=document.documentElement,b=document.body;
function vis(e){const r=e.getBoundingClientRect(),s=getComputedStyle(e);return !!(r.width&&r.height&&s.display!=='none'&&s.visibility!=='hidden'&&Number(s.opacity)!==0)}
function sel(e){const parts=[];while(e&&e.nodeType===1){const tag=e.tagName.toLowerCase();if(e.id&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1){parts.unshift('#'+CSS.escape(e.id));break}let i=1,n=e;while(n=n.previousElementSibling){if(n.tagName===e.tagName)i++}parts.unshift(tag+':nth-of-type('+i+')');e=e.parentElement;if(parts.length>18)break}return parts.join(' > ')}
function box(e){let r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(n=>Math.round(n*10)/10)}
const as=Array.from(document.querySelectorAll('a[href]')).slice(0,2000).map(e=>({selector:sel(e),text:e.innerText.trim().slice(0,250),aria:e.getAttribute('aria-label'),raw:e.getAttribute('href'),href:e.href,target:e.target,visible:vis(e),box:box(e)}));
const controls=Array.from(document.querySelectorAll('button,input,select,textarea,[role=button],[role=tab],summary')).slice(0,1500).map(e=>({selector:sel(e),tag:e.tagName,type:e.getAttribute('type'),text:(e.innerText||e.getAttribute('aria-label')||e.getAttribute('placeholder')||'').trim().slice(0,200),aria:e.getAttribute('aria-label'),name:e.getAttribute('name'),role:e.getAttribute('role'),disabled:!!e.disabled,visible:vis(e),box:box(e),options:e.tagName==='SELECT'?Array.from(e.options).map(o=>({value:o.value,text:o.text,selected:o.selected})):undefined}));
const styles=Array.from(document.querySelectorAll('h1,h2,h3,h4,header,footer,main,nav,section,button,a,input,select,table,iframe,img')).filter(vis).slice(0,1800).map(e=>{let s=getComputedStyle(e);return {selector:sel(e),tag:e.tagName,box:box(e),style:[s.color,s.backgroundColor,s.fontFamily,s.fontSize,s.fontWeight,s.lineHeight,s.borderRadius,s.display,s.position]}});
return {url:location.href,title:document.title,ready:document.readyState,boot:h.classList.contains('vsdr-boot'),body_visible:!!b&&vis(b),text:b?b.innerText.slice(0,100000):'',text_truncated:b?b.innerText.length>100000:false,viewport:[innerWidth,innerHeight],document:[h.scrollWidth,h.scrollHeight],theme:h.getAttribute('data-theme'),links:as,controls,styles,images:Array.from(document.images).slice(0,500).map(e=>({src:e.currentSrc||e.src,alt:e.alt,complete:e.complete,natural:[e.naturalWidth,e.naturalHeight],box:box(e)})),frames:Array.from(document.querySelectorAll('iframe')).map(e=>({selector:sel(e),src:e.src,title:e.title,visible:vis(e)})),resources:performance.getEntriesByType('resource').map(e=>({name:e.name,kind:e.initiatorType,status:e.responseStatus||null,transfer:e.transferSize,body:e.decodedBodySize})).slice(0,1200)};
'''


def ready(driver, kind, timeout=9):
    until=time.monotonic()+timeout
    last={}
    stable=0
    while time.monotonic()<until:
        safe_context(driver,kind)
        last=driver.execute_script("const b=document.body,h=document.documentElement;return {ready:document.readyState,boot:h.classList.contains('vsdr-boot'),visible:!!b&&getComputedStyle(b).visibility!=='hidden'&&getComputedStyle(b).display!=='none',length:b?b.innerText.length:0};")
        good=last['ready']!='loading' and not last['boot'] and last['visible']
        stable=stable+1 if good else 0
        if stable>=3:return last
        time.sleep(.2)
    return dict(last,readiness_timeout=True)


def logs(driver):
    try:
        return [{'level':x.get('level'),'message':x.get('message','')[:2000]} for x in driver.get_log('browser')][-70:]
    except Exception:
        return []


def snap(driver, archive, label, full=True):
    global SCREEN_BYTES
    if SCREEN_BYTES>75*1024*1024:
        return {'omitted':'JOB_SCREENSHOT_BUDGET_75MIB'}
    dims=driver.execute_script('return {w:innerWidth,h:innerHeight,total:document.documentElement.scrollHeight};')
    height=min(max(dims['h'],dims['total']),7000) if full else dims['h']
    # Capture original layout; JPEG quality changes only the evidence encoding.
    params={'format':'jpeg','quality':45,'captureBeyondViewport':True,
            'clip':{'x':0,'y':0,'width':dims['w'],'height':height,'scale':1}}
    raw=base64.b64decode(driver.execute_cdp_cmd('Page.captureScreenshot',params)['data'])
    name=label+'.jpg';archive.writestr(name,raw);SCREEN_BYTES+=len(raw)
    return {'file':name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'captured_height':height,'document_height':dims['total'],'full_height':height>=dims['total']}


def navigate_diagnostic(driver,kind,path):
    Q.set_network(driver,kind)
    driver.get(target(kind,path))
    return ready(driver,kind)


def close_owned_children(driver, original, known):
    for handle in driver.window_handles:
        if handle not in known:
            driver.switch_to.window(handle)
            driver.close()
    driver.switch_to.window(original)


def native_edge(driver,kind,parent,edge):
    from selenium.webdriver.common.keys import Keys
    result={'parent':parent,'selector':edge['selector'],'label':edge.get('text'),'raw_href':edge.get('raw'),'navigation':'NATIVE_CLICK'}
    original=driver.current_window_handle;known=list(driver.window_handles)
    try:
        navigate_diagnostic(driver,kind,parent)
        # A recorded control is located afresh; never synthesize links or clicks.
        elements=driver.find_elements('css selector',edge['selector'])
        if len(elements)!=1 or not elements[0].is_displayed() or not elements[0].is_enabled():
            result['status']='CONTROL_NOT_VISIBLE_OR_UNIQUE';return result
        result['actual_before']={'text':elements[0].text[:250],'href':elements[0].get_attribute('href')}
        elements[0].click()
        time.sleep(.25)
        new=[h for h in driver.window_handles if h not in known]
        if len(new)>1:raise RuntimeError('MULTIPLE_UNEXPECTED_WINDOWS')
        if new:driver.switch_to.window(new[0])
        result['readiness']=ready(driver,kind)
        result['url']=driver.current_url;result['destination']=norm(driver.current_url)
        result['title']=driver.title
        result['status']='OBSERVED'
        result['dialogs']=[]
    except Exception as e:
        result['status']='FAILED';result['error_class']=type(e).__name__;result['error']=str(e)[:250]
        try:result['url']=driver.current_url;result['destination']=norm(driver.current_url)
        except Exception:pass
        try:
            alert=driver.switch_to.alert;result['dialog_text']=alert.text[:1000];alert.dismiss()
        except Exception:pass
    finally:
        close_owned_children(driver,original,known)
    return result


def flow(driver,output,report,kind,unused=None):
    global SOURCE_UI_EDGES
    part={'kind':kind,'status':'STARTED','pages':[],'ui_edges':[],
          'coverage_definition':{'address_diagnostics':'Each listed file opened at its exact file/HTTPS URL; not counted as UI reachability.',
                                 'ui_edges':'Existing visible anchors clicked natively from observed parent pages. Parent reloads are test setup, not claimed root-to-page journeys.'}}
    report['client_flows'].append(part)
    inputs=json.loads((Path(os.environ['CLOUD_AGENT_INPUT_DIR'])/'HTML_243_INVENTORY.json').read_text(encoding='utf-8'))
    pin_rows={x['path']:x for x in source_pins()}
    candidates=[];candidate_keys=set()
    ordered=sorted(PAGES,key=lambda x:(x['path']!=MAIN,x['id']))
    with CaptureVolumes(output,kind) as archive:
        for row in ordered:
            item={'id':row['id'],'path':row['path'],'source_pin_match':pin_rows[row['path']]['match'],'entry_method':'ADDRESS_DIAGNOSTIC'}
            part['pages'].append(item)
            if not pin_rows[row['path']]['match']:
                item['status']='SOURCE_PIN_MISMATCH_NOT_RENDERED';continue
            try:
                Q.viewport(driver,('desktop',1365,900,False))
                item['readiness']=navigate_diagnostic(driver,kind,row['path'])
                item['desktop']=driver.execute_script(DOM)
                item['desktop_capture']=snap(driver,archive,f"{row['id']:03d}_desktop")
                item['browser_errors']=logs(driver)
                # All original hrefs are inventoried; safe visible internal anchors
                # become concrete candidates for a subsequent real click.
                for e in item['desktop']['links']:
                    raw=e.get('raw') or '';parsed=urlsplit(e.get('href') or '')
                    allowed=(raw.startswith('/') and not raw.startswith('//')) or norm(e.get('href') or '') in BY_PATH
                    if not allowed or not e['visible'] or raw.startswith('#') or parsed.scheme in ('javascript','mailto','tel'):
                        continue
                    dest=norm(e.get('href') or '')
                    key=('path',dest) if dest in BY_PATH else ('route',raw)
                    if key not in candidate_keys and dest!=row['path']:
                        candidate_keys.add(key);candidates.append({'parent':row['path'],'edge':e,'expected_destination':dest})
                Q.viewport(driver,('mobile',390,844,True))
                time.sleep(.25)
                item['mobile']=driver.execute_script(DOM)
                item['mobile_capture']=snap(driver,archive,f"{row['id']:03d}_mobile")
                item['status']='RENDERED' if item['desktop']['body_visible'] and not item['desktop']['boot'] else 'VISIBLE_RENDER_UNCONFIRMED'
            except Exception as e:
                item.update(status='FAILED',error_class=type(e).__name__,error=str(e)[:300])
                try:item['url_after_failure']=driver.current_url;item['browser_errors']=logs(driver)
                except Exception:pass
            if row['id']%25==0:
                print(json.dumps({'progress':kind,'listed_page':row['id'],'observed':len(part['pages'])}),flush=True)
        Q.viewport(driver,('desktop',1365,900,False))
        if kind=='SOURCE':
            # One candidate per explicit target file/route, retained for exact
            # paired replay on Timeweb. No model-created testing navigation page.
            SOURCE_UI_EDGES=candidates
        else:
            candidates=SOURCE_UI_EDGES
        part['candidate_count']=len(candidates)
        for i,c in enumerate(candidates):
            result=native_edge(driver,kind,c['parent'],c['edge'])
            result['expected_destination']=c.get('expected_destination')
            part['ui_edges'].append(result)
            if result['status']=='OBSERVED' and i<8:
                try:result['capture']=snap(driver,archive,'ui_'+str(i),False)
                except Exception:pass
        part['ui_clicked_destinations']=sorted({x['destination'] for x in part['ui_edges'] if x.get('status')=='OBSERVED' and x.get('destination') in BY_PATH})
        part['pages_not_reached_by_recorded_anchor']=sorted(set(BY_PATH)-set(part['ui_clicked_destinations']))
    part['capture_archives']=[{'name':p.name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in archive.paths]
    part['status']='NATIVE_PAGE_CENSUS_OBSERVED'
    part['admin_navigation']='NOT_RUN_IN_PAGE_CENSUS'
    part['audit_status']='PAGE_AND_ANCHOR_OBSERVATIONS_COMPLETE'
    return part


def main():
    global Q,BASE,PAGES,BY_PATH
    binding={'CLOUD_AGENT_JOB_ID':JOB_ID,'CLOUD_AGENT_STREAM_ID':STREAM,'CLOUD_AGENT_REPOSITORY':'Garik1974/chatgpt-cloud-agent','CLOUD_AGENT_BRANCH':'main'}
    check(all(os.environ.get(k)==v for k,v in binding.items()),'STREAM_BINDING')
    check(sys.platform=='win32' and socket.gethostname().upper()=='GARIK','MACHINE_BINDING')
    check(urlsplit(os.environ.get('CLOUD_AGENT_SITE_URL','')).hostname=='cc131013.tw1.ru','SITE_BINDING')
    inputs,output=Path(os.environ['CLOUD_AGENT_INPUT_DIR']),Path(os.environ['CLOUD_AGENT_OUTPUT_DIR'])
    check(inputs.is_dir() and output.is_dir(),'JOB_DIRS')
    for name,pin in INPUT_PINS.items():
        b=(inputs/name).read_bytes();check(len(b)==pin[0] and hashlib.sha256(b).hexdigest()==pin[1],'INPUT_PIN_'+name)
    inv=json.loads((inputs/'HTML_243_INVENTORY.json').read_text(encoding='utf-8'))
    PAGES=inv['pages'];BY_PATH={r['path']:r for r in PAGES}
    check(len(PAGES)==243 and len(BY_PATH)==243,'HTML_SCOPE_243')
    check(all(not p.startswith('/') and '..' not in p.split('/') and (p.startswith(ROOT_NAME+'/') or p=='ВикСейл — САЙТ ЦЕЛИКОМ (открыть).html') for p in BY_PATH),'SOURCE_PATH_SCOPE')
    sys.dont_write_bytecode=True
    BASE=load('stage17_base',inputs/'qa_reference_base.py')
    Q=load('stage17_framework',inputs/'qa_postport_v3.py')
    Q.BASE=BASE;Q.client_flow=flow;Q.checked_sources=source_pins;Q.bound_graph=safe_context
    report={'schema':'viksale-all-pages-ui-audit/v1','job_id':JOB_ID,'started_at_utc':Q.utc(),'inventory_commit':inv['commit'],'expected_pages':243,
            'scope':'Exact original and Timeweb diagnostics plus native visible anchor transitions. Role/action chains are separate subsequent checks.',
            'owner_storage_read':False,'server_file_writes':0,'database_writes':0,'source_writes':0}
    report['observation']=Q.observe(output,inputs)
    report['finished_at_utc']=Q.utc()
    flows=report['observation'].get('client_flows',[])
    report['status']='OBSERVATIONS_FOR_REVIEW' if len(flows)==2 and all(x.get('audit_status')=='PAGE_AND_ANCHOR_OBSERVATIONS_COMPLETE' for x in flows) else 'INCOMPLETE'
    report['summary']=[{'kind':f['kind'],'listed_pages':len(f['pages']),'rendered':sum(x.get('status')=='RENDERED' for x in f['pages']),
                       'native_anchor_attempts':len(f['ui_edges']),'native_anchor_observed':sum(x.get('status')=='OBSERVED' for x in f['ui_edges']),
                       'unique_ui_destinations':len(f.get('ui_clicked_destinations',[]))} for f in flows]
    with gzip.open(output/'ALL_PAGES_UI_AUDIT.json.gz','xt',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,separators=(',',':'))
    with (output/'SUMMARY.json').open('x',encoding='utf-8') as f:json.dump({k:v for k,v in report.items() if k!='observation'},f,ensure_ascii=False,indent=2)
    print(json.dumps({'status':report['status'],'summary':report['summary'],'driver_quit':report['observation'].get('driver_quit_acknowledged')}))


if __name__=='__main__':
    main()
