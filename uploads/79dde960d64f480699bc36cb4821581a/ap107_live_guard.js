/* One explicitly armed native UI mutation at a time, exact owned scope only.
   The worker never reads request headers, CSRF, cookies, or browser storage. */
(() => {
  const cfg = __AP107_GUARD_CONFIGURATION__;
  const originalFetch = window.fetch;
  const xhrOpen = XMLHttpRequest.prototype.open;
  const xhrSend = XMLHttpRequest.prototype.send;
  const xhrRequests = new WeakMap();
  let armed = null, fromMissId = null;
  const used = new Set(), events = [];
  const blocked = {foreign_get:0,foreign_write:0,unarmed_mutation:0,unexpected_payload:0,form:0,beacon:0,miss_telemetry:0};
  const object = x => x !== null && typeof x === 'object' && !Array.isArray(x);
  const owner = () => {
    const r=document.querySelector('[data-vd-root]');
    return location.origin===cfg.origin&&r&&r.getAttribute('data-role')==='owner'&&
      !r.hasAttribute('data-viewas')&&r.getAttribute('data-screen')==='catpick';
  };
  const url = input => {try{return new URL(typeof input==='string'?input:input.url,location.href);}catch(_){return null;}};
  const same = (a,b) => object(a)&&object(b)&&Object.keys(a).length===Object.keys(b).length&&
    Object.keys(b).every(k=>Object.prototype.hasOwnProperty.call(a,k)&&JSON.stringify(a[k])===JSON.stringify(b[k]));
  const expected = step => {
    if(cfg.mode==='rollback_cache_compensation'){
      if(step==='comp_guard_on')return {action:'syn_set',id:cfg.guardSynId,active:1};
      if(step==='comp_guard_off')return {action:'syn_set',id:cfg.guardSynId,active:0};
      return null;
    }
    const plans={
      first_pop_del:{action:'pop_del',cat_id:cfg.categoryId},
      popular_add:{action:'pop_add',cat_id:cfg.categoryId},
      popular_remove:{action:'pop_del',cat_id:cfg.categoryId},
      hide_miss:{action:'miss_set',ids:[cfg.missId],status:'hidden'},
      restore_miss:{action:'miss_set',ids:[cfg.missId],status:'new'},
      standalone_guard_upsert:{action:'syn_add',word:cfg.guardWord,cat_id:cfg.categoryId},
      guard_off:{action:'syn_set',id:cfg.guardSynId,active:0},
      guard_on:{action:'syn_set',id:cfg.guardSynId,active:1},
      guard_final_off:{action:'syn_set',id:cfg.guardSynId,active:0},
      from_miss_add:{action:'syn_add',word:cfg.missWord,cat_id:cfg.categoryId,from_miss:cfg.missId}
    };
    if(step==='miss_syn_off'&&Number.isSafeInteger(fromMissId)&&fromMissId>0)
      return {action:'syn_set',id:fromMissId,active:0};
    return plans[step]||null;
  };
  const permit = (input, method, rawBody) => {
    const u=url(input),m=String(method||'GET').toUpperCase();
    if(['GET','HEAD'].includes(m)){
      if(u&&u.origin===cfg.origin)return {read:true};
      blocked.foreign_get++;return null;
    }
    if(u&&u.origin===cfg.origin&&u.pathname==='/api/v7/suggest/miss'){
      blocked.miss_telemetry++;return null;
    }
    if(u&&u.origin!==cfg.origin){blocked.foreign_write++;return null;}
    if(!owner()||!u||u.origin!==cfg.origin||u.pathname!=='/api/v7/admin/catpick'||
       u.search!==''||m!=='POST'||!armed||armed.consumed||Date.now()>armed.expires){
      blocked.unarmed_mutation++;return null;
    }
    let body;try{body=typeof rawBody==='string'?JSON.parse(rawBody):null;}catch(_){body=null;}
    if(!same(body,expected(armed.step))){blocked.unexpected_payload++;return null;}
    armed.consumed=true;used.add(armed.step);
    const record={step:armed.step,action:body.action,request_sent:true,response_received:false,http_status:null};
    events.push(record);return record;
  };
  window.fetch=function(input,options){
    const method=(options&&options.method)||(input&&input.method)||'GET';
    const record=permit(input,method,options&&options.body);
    if(!record)return Promise.reject(new Error('AP107_OWNED_SCOPE_ONLY'));
    const promise=originalFetch.apply(this,arguments);
    if(record.read)return promise;
    return promise.then(response=>{record.response_received=true;record.http_status=response.status;return response;},
      error=>{record.network_error=true;throw error;});
  };
  XMLHttpRequest.prototype.open=function(method,target){
    xhrRequests.set(this,{method,target});return xhrOpen.apply(this,arguments);
  };
  XMLHttpRequest.prototype.send=function(body){
    const request=xhrRequests.get(this)||{};
    const record=permit(request.target,request.method,body);
    if(!record)throw new Error('AP107_OWNED_SCOPE_ONLY');
    if(!record.read)this.addEventListener('loadend',()=>{
      record.response_received=true;record.http_status=this.status;
    },{once:true});
    return xhrSend.apply(this,arguments);
  };
  navigator.sendBeacon=()=>{blocked.beacon++;return false;};
  for(const name of ['submit','requestSubmit'])HTMLFormElement.prototype[name]=function(){
    blocked.form++;throw new Error('AP107_NO_FORM_SUBMISSION');
  };
  document.addEventListener('submit',event=>{
    blocked.form++;event.preventDefault();event.stopImmediatePropagation();
  },true);
  Object.defineProperty(window,'__ap107LiveGuard',{configurable:false,writable:false,value:Object.freeze({
    arm(step){
      if(!owner()||!expected(step)||used.has(step)||armed&&!armed.consumed)
        throw new Error('AP107_ARM_REJECTED');
      armed={step,consumed:false,expires:Date.now()+30000};return true;
    },
    registerFromMissId(id){
      if(!owner()||cfg.mode!=='acceptance'||!used.has('from_miss_add')||fromMissId!==null||
         !Number.isSafeInteger(id)||id<=0||id===cfg.guardSynId)throw new Error('AP107_OWN_ID_REJECTED');
      fromMissId=id;return true;
    },
    state(){return {owner_context:!!owner(),armed_step:armed&&armed.step,
      armed_consumed:!!(armed&&armed.consumed),events:events.map(x=>({...x})),blocked:{...blocked}};}
  })});
})();
//# sourceURL=ap107-owned-live-guard.js
