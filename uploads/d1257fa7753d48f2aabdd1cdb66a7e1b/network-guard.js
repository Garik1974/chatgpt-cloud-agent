/* Based on the accepted checklist R5 guard: injected telemetry is classified,
   but always remains blocked. Only the synthetic same-origin API may mutate. */
(() => {
  const g=window.__ap107FixtureGuard={blocked:0,events:[],javascript_errors:[]};
  const safeURL=target=>{try{return new URL(typeof target==='string'?target:(target&&target.url)||'',location.href);}catch(_){return null;}};
  const allowed=(target,method)=>{
    const u=safeURL(target),m=String(method||'GET').toUpperCase();
    return !!u&&location.hostname==='127.0.0.1'&&location.protocol==='http:'&&u.origin===location.origin&&
      (['GET','HEAD'].includes(m)||(m==='POST'&&['/fixture/catpick','/fixture/dash','/api/v7/suggest/miss'].includes(u.pathname)));
  };
  const record=(kind,target)=>{
    const prior=Error.stackTraceLimit;let stack='';
    try{Error.stackTraceLimit=80;stack=String(new Error().stack||'');}finally{Error.stackTraceLimit=prior;}
    const lines=stack.trim().split('\n').slice(1),frames=[];let unknown=0;
    for(const line of lines){
      const matches=Array.from(line.matchAll(/https?:\/\/[^\s)]+/g));
      if(matches.length!==1){
        if(!(matches.length===0&&(line.includes('ap107-loopback-guard.js:')||/^\s*at Array\.forEach \(<anonymous>\)$/.test(line))))unknown++;
        continue;
      }
      try{const u=new URL(matches[0][0].replace(/:\d+(?::\d+)?$/,''));frames.push({host:u.hostname,file:u.pathname.split('/').pop(),scheme:u.protocol});}catch(_){unknown++;}
    }
    const destination=safeURL(target),complete=lines.length>0&&lines.length<80&&unknown===0;
    const scheme=p=>p==='https:'||(p==='http:'&&location.hostname==='127.0.0.1'&&location.protocol==='http:');
    const known=['beacon','fetch','xhr'].includes(kind)&&destination&&scheme(destination.protocol)&&destination.hostname==='gc.kis.v2.scr.kaspersky-labs.com'
      &&complete&&frames.length>0&&frames.every(f=>scheme(f.scheme)&&f.host==='gc.kis.v2.scr.kaspersky-labs.com'&&f.file==='main.js');
    g.blocked++;
    if(g.events.length<30)g.events.push({kind,known_security_script:Boolean(known),destination_origin:destination?destination.origin:'unparsed',
      stack_hosts:[...new Set(frames.map(f=>f.host))],stack_files:[...new Set(frames.map(f=>f.file))],stack_complete:complete,unknown_frames:unknown});
  };
  const f=window.fetch;
  window.fetch=function(input,options){const method=(options&&options.method)||(input&&input.method)||'GET';
    if(!allowed(input,method)){record('fetch',input);return Promise.reject(new Error('ap107_loopback_only'));}
    return f.apply(this,arguments);
  };
  const xo=XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open=function(method,target){if(!allowed(target,method)){record('xhr',target);throw new Error('ap107_loopback_only');}return xo.apply(this,arguments);};
  navigator.sendBeacon=target=>{record('beacon',target);return false;};
  HTMLFormElement.prototype.submit=()=>{record('form_submit');throw new Error('ap107_no_forms');};
  HTMLFormElement.prototype.requestSubmit=()=>{record('form_request_submit');throw new Error('ap107_no_forms');};
  document.addEventListener('submit',event=>{event.preventDefault();event.stopImmediatePropagation();record('submit_event');},true);
  window.addEventListener('error',event=>{if(event instanceof ErrorEvent&&g.javascript_errors.length<20){const u=safeURL(event.filename);g.javascript_errors.push({file:u?u.pathname.split('/').pop():'unknown',line:event.lineno||0});}});
})();
//# sourceURL=ap107-loopback-guard.js
