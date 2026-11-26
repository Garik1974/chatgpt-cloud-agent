"""Targeted real-browser R3 resize/keyboard gate. No live site operations."""
import hashlib
import types
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE_SHA='2ec19e3928d853ca3bd3202d7aff156ca9cd6b299698090d1770709d6de9c8a9'
raw=(ROOT/'ap107_native_fixture.py').read_bytes()
if hashlib.sha256(raw).hexdigest()!=BASE_SHA:raise RuntimeError('native_base_hash_mismatch')
base=types.ModuleType('ap107_native_r3_base');base.__file__=str(ROOT/'ap107_native_fixture.py')
exec(compile(raw,base.__file__,'exec'),base.__dict__)

MEASURE=r"""
const rect=e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom};};
const root=document.documentElement,d=document.querySelector('[role="dialog"][aria-label="Добавить синоним"]'),p=document.querySelector('.vs-cp__pop:not([hidden])'),i=d&&d.querySelector('input[role="combobox"]');
const fields=Array.from(document.querySelectorAll('select[data-vs-catpick]')).map(s=>{
  const api=s.__vsCp,inp=api&&api.input,wrap=inp&&inp.parentNode,parent=wrap&&wrap.parentElement;
  return {label:s.getAttribute('aria-label'),value:s.value,api_ready:!!inp,wrapper:wrap?rect(wrap):null,parent:parent?rect(parent):null,
    wrapper_width:wrap?wrap.style.width:null,wrapper_max_width:wrap?wrap.style.maxWidth:null,comboboxes:wrap?wrap.querySelectorAll('input[role=combobox]').length:0};
});
return {viewport:{w:innerWidth,h:innerHeight,client:root.clientWidth,scroll:root.scrollWidth},theme:root.dataset.theme,
  dialog:d?rect(d):null,picker:p?rect(p):null,input:i?rect(i):null,popup_light:p?p.classList.contains('vs-cp--light'):null,
  word_preserved:!!d&&d.querySelector('input[aria-label="Слово или фраза"]').value==='проверка ширины',
  total_comboboxes:document.querySelectorAll('input[role=combobox]').length,fields};
"""

class R3State(base.State):
    def __init__(self):
        super().__init__()
        # A preselected miss dialog exercises the third explicit enhance call.
        self.miss=[{'id':71,'q':'пример из поиска','n':1,'st':'new','at':'26.11.2026 12:00','sg':[{'id':12,'path':base.PATHS[12]}]}]

class Acceptance(base.Native):
    def resize(self,width):
        self.d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride',{'width':width,'height':812 if width==375 else 1000,'deviceScaleFactor':1,'mobile':False})
        self.wait(lambda:self.d.execute_script('return innerWidth')==width)
        # Observe after layout and the shared picker's native resize handler.
        self.d.execute_async_script('const done=arguments[arguments.length-1];requestAnimationFrame(()=>requestAnimationFrame(()=>done()));')
    def exercise(self):
        self.r.update(phase='r3_targeted_keyboard',candidate_revision='R3',behavioral_checks_repeated=False,
            prior_behavior_evidence={'job_id':'2c3d148a46244ab9b60b4344a90c795f','passed_checks':7},
            diagnostic_evidence_job='ac42ca9460cc4846997432eb9d449902',layouts=[],
            fixture='exact real dashboard + shared picker + AP107 R3 JS; targeted loopback resize/keyboard acceptance')
        self.ready();self.resize(1440)
        self.select('Проверить подсказчик',base.WORD,12)
        base.need('id 12' in self.card('Проверить').text,'r3_try_enter_did_not_select')
        self.select('Добавить в популярные','инструменты',13)
        self.wait(lambda:'Заданы здесь' in self.card('Популярные').text)
        self.wait(lambda:self.el('#vdcpPop').get_attribute('value')=='')
        base.need(self.s.calls==[{'action':'pop_add','cat_id':13}],'r3_enhance_caused_unexpected_mutation')
        self.result('r3_try_popular_native_enter_and_single_dispatch')
    def capture(self,label,width,theme,dialog_id,selected,screenshot=False):
        self.r['phase']=label
        g=self.d.execute_script(MEASURE);v=g['viewport']
        row={'label':label,'geometry':g,'gates':{
            'expected_viewport':v['w']==width,'expected_theme':g['theme']==theme,
            'no_document_horizontal_overflow':v['scroll']<=v['client']+1,
            'same_dialog_still_open':self.dialog().id==dialog_id,
            'word_preserved':g['word_preserved'],'three_unique_comboboxes':g['total_comboboxes']==3 and len(g['fields'])==3,
            'picker_theme':g['popup_light']==(theme=='light')}}
        for key in ('dialog','picker','input'):
            r=g[key];row['gates'][key+'_horizontal_bounds']=bool(r) and r['x']>=-1 and r['right']<=v['w']+1 and r['w']>20
        p=g['picker'];row['gates']['picker_vertical_bounds']=bool(p) and p['y']>=-1 and p['bottom']<=v['h']+1
        row['gates']['all_three_wrappers_fit_parent']=all(f['api_ready'] and f['comboboxes']==1 and f['wrapper']['x']>=f['parent']['x']-1 and f['wrapper']['right']<=f['parent']['right']+1 for f in g['fields'])
        values={f['label']:f['value'] for f in g['fields']}
        row['gates']['selections_preserved']=values.get('Проверить подсказчик')=='12' and values.get('Добавить в популярные')=='' and values.get('Категория для синонима')==str(selected)
        self.r['layouts'].append(row)
        if screenshot:
            base.need(self.d.execute_script("return location.origin===arguments[0]&&!!document.querySelector('meta[name=ap107-synthetic-fixture]')",self.origin),'unsafe_screenshot_context')
            name='ap107_r3_'+label+'.png';base.need(self.d.save_screenshot(str(self.out/name)),'screenshot_failed');row['screenshot']=name
        base.need(row['gates']['no_document_horizontal_overflow'],'horizontal_document_overflow')
        base.need(all(row['gates'].values()),'r3_layout_selection_or_geometry_gate_failed')
    def layouts(self):
        for theme in ('dark','light'):
            self.resize(1440)
            if self.d.execute_script('return document.documentElement.dataset.theme')!=theme:
                self.click(self.el('button[aria-label="Тема оформления"]'))
                self.click(self.el('button[data-theme-set="'+theme+'"]'))
            if theme=='dark':
                self.open_dialog();self.select('Категория для синонима','телефоны',12)
            else:
                self.click(self.button('Добавить синоним',self.card('Что ищут и не находят')))
                self.wait(lambda:self.exists('[role="dialog"] input[role="combobox"]'))
                base.need(self.word().get_attribute('value')=='пример из поиска' and self.el('select[aria-label="Категория для синонима"]').get_attribute('value')=='12','r3_preselected_miss_changed_during_enhance')
            self.fill(self.word(),'проверка ширины');dialog_id=self.dialog().id
            inp=self.el('input[role="combobox"][aria-label="Категория для синонима"]')
            self.fill(inp,'инструменты')
            self.wait(lambda:self.el('.vs-cp__pop:not([hidden]) .vs-cp__sr').get_attribute('textContent').startswith('Найдено: '))
            self.capture(theme+'_desktop_start',1440,theme,dialog_id,12)
            self.resize(375);self.capture(theme+'_mobile',375,theme,dialog_id,12,True)
            inp.send_keys(self.K.ENTER)
            self.wait(lambda:self.el('select[aria-label="Категория для синонима"]').get_attribute('value')=='13')
            self.fill(inp,'телефоны')
            self.wait(lambda:self.el('.vs-cp__pop:not([hidden]) .vs-cp__sr').get_attribute('textContent').startswith('Найдено: '))
            self.resize(1440);self.capture(theme+'_desktop_return',1440,theme,dialog_id,13,True)
            inp.send_keys(self.K.ENTER)
            self.wait(lambda:self.el('select[aria-label="Категория для синонима"]').get_attribute('value')=='12')
            base.need(self.word().get_attribute('value')=='проверка ширины' and self.dialog().id==dialog_id,'r3_resize_lost_open_dialog_or_word')
            self.click(self.button('Отмена',self.dialog()))
            self.result('r3_'+theme+'_same_dialog_1440_375_1440_and_native_enter')
        base.need(self.s.calls==[{'action':'pop_add','cat_id':13}],'r3_resize_caused_unexpected_mutation')

base.Native=Acceptance;base.State=R3State;base.REPORT_NAME='ap107_r3_layout_acceptance_report.json'
if __name__=='__main__':raise SystemExit(base.main())
