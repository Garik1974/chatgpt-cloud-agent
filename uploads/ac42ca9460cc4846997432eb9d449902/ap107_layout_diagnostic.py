"""Narrow AP107 mobile layout diagnosis; reuse the pinned native fixture.

No repeated behavioral mutations, no production navigation, no CSS corrections.
Geometry and bounded structural overflow data are saved before unchanged gates.
"""
import hashlib
import json
import re
import types
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE_SHA='2ec19e3928d853ca3bd3202d7aff156ca9cd6b299698090d1770709d6de9c8a9'
data=(ROOT/'ap107_native_fixture.py').read_bytes()
if hashlib.sha256(data).hexdigest()!=BASE_SHA:raise RuntimeError('native_base_hash_mismatch')
base=types.ModuleType('ap107_pinned_native_base')
base.__file__=str(ROOT/'ap107_native_fixture.py')
exec(compile(data,base.__file__,'exec'),base.__dict__)

MEASURE=r"""
const rect=e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom};};
const describe=e=>({tag:e.tagName.toLowerCase(),classes:typeof e.className==='string'?e.className.slice(0,120):'',rect:rect(e)});
const root=document.documentElement,v={w:innerWidth,h:innerHeight,client:root.clientWidth,scroll:root.scrollWidth,bodyClient:document.body.clientWidth,bodyScroll:document.body.scrollWidth,scrollX};
const d=document.querySelector('[role="dialog"][aria-label="Добавить синоним"]'),p=document.querySelector('.vs-cp__pop:not([hidden])'),i=d&&d.querySelector('input[role="combobox"]');
const offenders=[];
for(const e of document.querySelectorAll('[data-vd-root],[data-vd-root] *, .vs-cp__pop, .vs-cp__pop *')){
  if(['SCRIPT','STYLE','SVG','PATH'].includes(e.tagName))continue;
  const r=e.getBoundingClientRect(),s=getComputedStyle(e);
  if(!r.width||!r.height||s.display==='none'||s.visibility==='hidden')continue;
  if(r.right<=v.client+1&&r.left>=-1&&e.scrollWidth<=e.clientWidth+1)continue;
  let a=e.parentElement,clip=null;
  while(a&&a!==document.body){const cs=getComputedStyle(a);if(['hidden','clip','auto','scroll'].includes(cs.overflowX)){clip={...describe(a),overflowX:cs.overflowX};break;}a=a.parentElement;}
  offenders.push({...describe(e),client:e.clientWidth,scroll:e.scrollWidth,overflowX:s.overflowX,position:s.position,boxSizing:s.boxSizing,minWidth:s.minWidth,transform:s.transform,clipped_by:clip});
}
offenders.sort((a,b)=>(!!a.clipped_by-!!b.clipped_by)||(b.rect.right-a.rect.right));
return {viewport:v,theme:root.dataset.theme,dialog:d?rect(d):null,picker:p?rect(p):null,input:i?rect(i):null,
  popup_light:p?p.classList.contains('vs-cp--light'):null,input_bg:i?getComputedStyle(i).backgroundColor:null,input_fg:i?getComputedStyle(i).color:null,
  toast_count:document.querySelectorAll('.vd-toast').length,offender_count:offenders.length,offenders:offenders.slice(0,45),offenders_truncated:offenders.length>45};
"""

class SeedState(base.State):
    def __init__(self):
        super().__init__()
        # Exact synthetic row content reached by the already-passed seven checks.
        for ident,word,cat in ((32,'кот',12),(33,'первое слово',12),(34,'несохраненная правка',13)):
            self.syn.append({'id':ident,'word':word,'cat_id':cat,'path':base.PATHS[cat],'active':1,'at':'26.11.2026 12:01'})

class Diagnostic(base.Native):
    def exercise(self):
        self.r['phase']='layout_diagnostic_ready';self.ready()
        self.r['diagnostic_only']=True
        self.r['prior_behavior_evidence_job']='2c3d148a46244ab9b60b4344a90c795f'
        self.r['behavioral_checks_repeated']=False
        self.r['layout_diagnostic']=[]
    def snapshot(self,label,screenshot=False):
        row={'label':label,'geometry':self.d.execute_script(MEASURE)}
        g=row['geometry'];v=g['viewport']
        row['gates']={'width375':v['w']==375,'no_document_horizontal_overflow':v['scroll']<=v['client']+1}
        if g['picker']:
            row['gates'].update({key+'_horizontal_bounds':g[key]['x']>=-1 and g[key]['right']<=v['w']+1 and g[key]['w']>20 for key in ('dialog','picker','input')})
            row['gates']['picker_vertical_bounds']=g['picker']['y']>=-1 and g['picker']['bottom']<=v['h']+1
            row['gates']['picker_theme']=g['popup_light']==(g['theme']=='light')
        # Append measurements before any gate can stop execution.
        self.r['layout_diagnostic'].append(row)
        if screenshot:
            base.need(self.d.execute_script("return location.origin===arguments[0]&&!!document.querySelector('meta[name=ap107-synthetic-fixture]')",self.origin),'unsafe_screenshot_context')
            name='ap107_layout_'+label+'.png'
            base.need(self.d.save_screenshot(str(self.out/name)),'diagnostic_screenshot_failed');row['screenshot']=name
        return row
    def popup(self):
        self.open_dialog();self.fill(self.word(),'пример для формы')
        inp=self.el('input[role="combobox"][aria-label="Категория для синонима"]')
        self.fill(inp,'инструменты')
        self.wait(lambda:self.el('.vs-cp__pop:not([hidden]) .vs-cp__sr').get_attribute('textContent').startswith('Найдено: '))
        return inp
    def layouts(self):
        self.d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride',{'width':375,'height':812,'deviceScaleFactor':1,'mobile':False})
        self.r['phase']='mobile_dark_baseline';self.snapshot('dark_baseline')
        inp=self.popup();self.r['phase']='mobile_dark_popup';self.snapshot('dark_popup',True)
        # Reproduce only the known synthetic toast stack, without API mutations.
        self.d.execute_script("arguments[0].forEach(t=>window.VSDash.toast(t));",['Скрыто','Синтетическая ошибка сохранения','Синоним «кот» добавлен','Синоним «первое слово» добавлен','Синоним «несохраненная правка» добавлен'])
        self.snapshot('dark_popup_toasts',True)
        self.wait(lambda:not self.exists('.vd-toast'))
        self.snapshot('dark_popup_toasts_expired')
        inp.send_keys(self.K.ESCAPE);self.click(self.button('Отмена',self.dialog()))
        self.click(self.el('button[aria-label="Тема оформления"]'))
        self.click(self.el('button[data-theme-set="light"]'))
        self.r['phase']='mobile_light_baseline';self.snapshot('light_baseline')
        inp=self.popup();self.r['phase']='mobile_light_popup';self.snapshot('light_popup',True)
        inp.send_keys(self.K.ESCAPE);self.click(self.button('Отмена',self.dialog()))
        self.r['phase']='layout_diagnostic_gates'
        rows=self.r['layout_diagnostic']
        base.need(all(r['gates']['no_document_horizontal_overflow'] for r in rows),'horizontal_document_overflow')
        base.need(all(all(r['gates'].values()) for r in rows),'layout_geometry_or_theme_gate_failed')
        self.result('layout_diagnostic_mobile375_all_geometry_gates')

base.Native=Diagnostic
base.State=SeedState
base.REPORT_NAME='ap107_layout_diagnostic_report.json'
if __name__=='__main__':raise SystemExit(base.main())
