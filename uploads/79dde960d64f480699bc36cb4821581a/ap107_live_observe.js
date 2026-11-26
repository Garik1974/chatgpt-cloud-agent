/* Normal GETs; only own synthetic rows and aggregate/public mapping evidence
   leave this script. No cookie/storage/header/CSRF inspection. */
const cfg=arguments[0],base=arguments[1],needDictionary=arguments[2],allowEmptyInitial=arguments[3]===true,
 done=arguments[arguments.length-1];
(async()=>{
 const root=document.querySelector('[data-vd-root]');
 if(location.origin!==cfg.origin||!root||root.getAttribute('data-role')!=='owner'||
    root.hasAttribute('data-viewas')||root.getAttribute('data-screen')!=='catpick'||
    !window.__ap107LiveGuard){done({state:'owner_context_missing'});return;}
 const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
 const count=x=>Number.isSafeInteger(x)&&x>=0?x:null;
 async function get(path){
   const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000);
   try{
     const response=await fetch(path,{method:'GET',credentials:'same-origin',cache:'no-store',
       redirect:'error',signal:controller.signal});
     const u=new URL(response.url,location.origin),expected=new URL(path,location.origin);
     if(u.href!==expected.href||response.status!==200||!response.body)
       return {http_status:response.status,state:'route_or_status_unconfirmed'};
     const reader=response.body.getReader(),decoder=new TextDecoder('utf-8');let size=0,text='';
     while(true){const chunk=await reader.read();if(chunk.done)break;size+=chunk.value.byteLength;
       if(size>2097152){await reader.cancel();return {state:'response_over_limit'};}
       text+=decoder.decode(chunk.value,{stream:true});}
     text+=decoder.decode();
     let body;try{body=JSON.parse(text);}catch(_){return {state:'not_json'};}
     return {http_status:200,state:'received',body};
   }catch(e){return {state:e&&e.name==='AbortError'?'timeout':'request_failed'};}
   finally{clearTimeout(timer);}
 }
 const a=await get('/api/v7/admin/catpick?action=get'),p=await get('/api/v7/cats');
 const out={state:'unconfirmed',admin_http_status:a.http_status||null,public_http_status:p.http_status||null,
   raw_payload_or_unowned_rows_exported:false,admin_transport_state:a.state,public_transport_state:p.state};
 const s=a.body,publicBody=p.body;
 out.admin_shape=!!(object(s)&&object(s.tree)&&s.can_edit===true&&Array.isArray(s.syn)&&
   Array.isArray(s.miss)&&Array.isArray(s.pop)&&Array.isArray(s.pop_now));
 const emptySynArray=object(publicBody)&&Array.isArray(publicBody.syn)&&publicBody.syn.length===0;
 out.public_syn_type=object(publicBody)&&object(publicBody.syn)?'object':emptySynArray?'empty_array':
   object(publicBody)&&Array.isArray(publicBody.syn)?'nonempty_array':'other';
 out.initial_empty_syn_exception_used=allowEmptyInitial&&emptySynArray;
 out.public_shape=!!(object(publicBody)&&Array.isArray(publicBody.n)&&
   (object(publicBody.syn)||out.initial_empty_syn_exception_used)&&Array.isArray(publicBody.pop));
 if(!out.admin_shape||!out.public_shape){done(out);return;}
 out.can_edit=true;
 out.tree={n:count(s.tree.n),leaf:count(s.tree.leaf),syn:count(s.tree.syn),base_syn:count(s.tree.base_syn)};
 out.candidate_state_fields={picker:object(s.picker),miss_hidden:Array.isArray(s.miss_hidden)};
 const ownSyn=s.syn.filter(x=>object(x)&&(x.word===cfg.guardWord||x.word===cfg.missWord));
 const ownMiss=[...s.miss,...(Array.isArray(s.miss_hidden)?s.miss_hidden:[])].filter(x=>object(x)&&x.q===cfg.missWord);
 out.own={syn:ownSyn.map(x=>({id:x.id,word:x.word,cat_id:x.cat_id,active:x.active})),
   miss:ownMiss.map(x=>({id:x.id,q:x.q,n:x.n,st:x.st})),popular:s.pop.filter(x=>object(x)&&x.id===cfg.categoryId).map(x=>({id:x.id}))};
 const bySlug=new Map(),byId=new Map(),parents=new Set();let invalidNodes=0;
 for(const n of publicBody.n){
   if(!Array.isArray(n)||!Number.isSafeInteger(n[0])||!Number.isSafeInteger(n[1])||typeof n[2]!=='string'||typeof n[3]!=='string'||byId.has(n[0])){invalidNodes++;continue;}
   byId.set(n[0],n);parents.add(n[1]);
   const entries=bySlug.get(n[2])||[];entries.push(n[0]);bySlug.set(n[2],entries);
 }
 const node=byId.get(cfg.categoryId),current=window.VsCatPick&&window.VsCatPick.node(cfg.categoryId);
 out.owned_category=node&&current?{id:node[0],parent_id:node[1],slug:node[2],
   title:current.title,path:current.path,leaf:current.leaf}:null;
 const norm=word=>window.VsCatPick&&typeof window.VsCatPick.norm==='function'?window.VsCatPick.norm(word):null;
 const guardKey=norm(cfg.guardWord),missKey=norm(cfg.missWord);
 const synIds=key=>typeof key==='string'&&Array.isArray(publicBody.syn[key])?publicBody.syn[key]:[];
 out.synthetic={guard_key_matches:guardKey===cfg.guardWord,miss_key_matches:missKey===cfg.missWord,
   guard_key_present:Object.prototype.hasOwnProperty.call(publicBody.syn,guardKey),
   miss_key_present:Object.prototype.hasOwnProperty.call(publicBody.syn,missKey),
   guard_target_present:synIds(guardKey).includes(cfg.categoryId),
   miss_target_present:synIds(missKey).includes(cfg.categoryId)};
 out.synthetic_both_absent=!out.synthetic.guard_key_present&&!out.synthetic.miss_key_present;
 out.dictionary={checked:!!needDictionary};
 if(needDictionary){
   if(!object(base)||!object(base.syn)){out.state='dictionary_input_invalid';done(out);return;}
   let words=0,relations=0,missingWords=0,missingRelations=0,ambiguousSlugs=0,invalidEntries=0;
   for(const [word,slugs] of Object.entries(base.syn)){
     words++;const key=norm(word);
     if(typeof key!=='string'||!Array.isArray(slugs)){invalidEntries++;continue;}
     const found=synIds(key);if(!Object.prototype.hasOwnProperty.call(publicBody.syn,key))missingWords++;
     for(const slug of slugs){relations++;const ids=typeof slug==='string'?bySlug.get(slug):null;
       if(!ids||ids.length!==1){ambiguousSlugs++;missingRelations++;continue;}
       if(!found.includes(ids[0]))missingRelations++;}
   }
   const known=[['айфон','mobilnye-telefony'],['тачка','avtomobili'],['холодос','dlya-kukhni']].map(([word,slug])=>{
     const ids=bySlug.get(slug)||[];return {word,slug,target_id:ids.length===1?ids[0]:null,
       mapping_matches:ids.length===1&&synIds(norm(word)).includes(ids[0])};});
   out.dictionary={checked:true,words_checked:words,relations_checked:relations,missing_words:missingWords,
     missing_relations:missingRelations,ambiguous_or_missing_slugs:ambiguousSlugs,invalid_entries:invalidEntries,
     invalid_nodes:invalidNodes,base_syn_matches:s.tree.base_syn===458,known};
   out.dictionary.confirmed=words===458&&relations===508&&missingWords===0&&missingRelations===0&&
     ambiguousSlugs===0&&invalidEntries===0&&invalidNodes===0&&s.tree.base_syn===458&&known.every(x=>x.mapping_matches);
 }
 out.state='observed';done(out);
})().catch(()=>done({state:'observation_failed',raw_payload_or_unowned_rows_exported:false}));
