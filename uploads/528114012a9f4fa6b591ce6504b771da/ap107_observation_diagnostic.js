/* Read-only AP107 transport/shape diagnostic. No raw payload or row is returned.
   GET options, 12s deadline and 2MiB body limit match the failed live observer. */
const cfg=arguments[0],done=arguments[arguments.length-1];
(async()=>{
 const root=document.querySelector('[data-vd-root]');
 if(location.origin!==cfg.origin||!root||root.getAttribute('data-role')!=='owner'||
    root.hasAttribute('data-viewas')||root.getAttribute('data-screen')!=='catpick'||
    !window.__ap107LiveGuard||!window.__ap107ReadOnly){
   done({state:'owner_context_missing',raw_payload_or_rows_exported:false});return;
 }
 const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
 const count=x=>Number.isSafeInteger(x)&&x>=0?x:null;
 const kind=x=>x===null?'null':Array.isArray(x)?(x.length===0?'empty_array':'nonempty_array'):
   object(x)?'object':typeof x==='undefined'?'missing':typeof x==='string'?'string':
   typeof x==='number'?'number':typeof x==='boolean'?'boolean':'other';
 async function get(path){
   const start=performance.now(),controller=new AbortController();
   const transport={state:'started',phase:'fetching',http_status:null,expected_response_route:false,
     redirected:null,response_body_present:false,bytes_received:0,chunks_received:0,
     response_ms:null,first_chunk_ms:null,elapsed_ms:null,json_parse_succeeded:false,error_class:null};
   const timer=setTimeout(()=>controller.abort(),12000);
   try{
     const response=await fetch(path,{method:'GET',credentials:'same-origin',cache:'no-store',
       redirect:'error',signal:controller.signal});
     transport.phase='headers';transport.response_ms=Math.round(performance.now()-start);
     transport.http_status=Number.isInteger(response.status)?response.status:null;
     transport.redirected=!!response.redirected;transport.response_body_present=!!response.body;
     const actual=new URL(response.url,location.origin),expected=new URL(path,location.origin);
     transport.expected_response_route=actual.href===expected.href;
     if(!transport.expected_response_route||response.status!==200||!response.body){
       transport.state='route_or_status_unconfirmed';return {transport};
     }
     transport.phase='reading';
     const reader=response.body.getReader(),decoder=new TextDecoder('utf-8');let text='';
     while(true){
       const chunk=await reader.read();if(chunk.done)break;
       if(transport.first_chunk_ms===null)transport.first_chunk_ms=Math.round(performance.now()-start);
       transport.chunks_received++;transport.bytes_received+=chunk.value.byteLength;
       if(transport.bytes_received>2097152){await reader.cancel();transport.state='response_over_limit';return {transport};}
       text+=decoder.decode(chunk.value,{stream:true});
     }
     text+=decoder.decode();transport.phase='parsing';let body;
     try{body=JSON.parse(text);}catch(_){transport.state='not_json';return {transport};}
     transport.json_parse_succeeded=true;transport.state='received';transport.phase='completed';
     return {transport,body};
   }catch(error){
     const name=error&&error.name;
     transport.error_class=['AbortError','TypeError','SyntaxError'].includes(name)?name:'other';
     transport.state=name==='AbortError'?'timeout':'request_failed';return {transport};
   }finally{clearTimeout(timer);transport.elapsed_ms=Math.round(performance.now()-start);}
 }
 const admin=await get('/api/v7/admin/catpick?action=get'),publicResult=await get('/api/v7/cats');
 const s=admin.body,p=publicResult.body,tree=object(s)&&object(s.tree)?s.tree:null;
 const adminFields={body_object:object(s),tree_object:!!tree,can_edit_true:object(s)&&s.can_edit===true,
   syn_array:object(s)&&Array.isArray(s.syn),miss_array:object(s)&&Array.isArray(s.miss),
   pop_array:object(s)&&Array.isArray(s.pop),pop_now_array:object(s)&&Array.isArray(s.pop_now),
   picker_object:object(s)&&object(s.picker),miss_hidden_array:object(s)&&Array.isArray(s.miss_hidden)};
 const publicFields={body_object:object(p),nodes_array:object(p)&&Array.isArray(p.n),
   popular_array:object(p)&&Array.isArray(p.pop),public_syn_type:kind(object(p)?p.syn:undefined),
   public_syn_empty_array:object(p)&&Array.isArray(p.syn)&&p.syn.length===0,
   public_syn_count:object(p)?(object(p.syn)?Object.keys(p.syn).length:Array.isArray(p.syn)?p.syn.length:null):null,
   node_count:object(p)&&Array.isArray(p.n)?p.n.length:null,
   popular_count:object(p)&&Array.isArray(p.pop)?p.pop.length:null};
 const originalAdminShape=adminFields.body_object&&adminFields.tree_object&&adminFields.can_edit_true&&
   adminFields.syn_array&&adminFields.miss_array&&adminFields.pop_array&&adminFields.pop_now_array;
 const originalPublicShape=publicFields.body_object&&publicFields.nodes_array&&publicFields.popular_array&&
   publicFields.public_syn_type==='object';
 const initialEmptyShape=publicFields.body_object&&publicFields.nodes_array&&publicFields.popular_array&&
   (publicFields.public_syn_type==='object'||publicFields.public_syn_empty_array);
 done({state:'diagnostic_observed',raw_payload_or_rows_exported:false,request_count:2,
   admin_transport:admin.transport,public_transport:publicResult.transport,
   admin_fields:adminFields,public_fields:publicFields,
   tree:tree?{n:count(tree.n),leaf:count(tree.leaf),syn:count(tree.syn),base_syn:count(tree.base_syn)}:null,
   original_admin_shape:originalAdminShape,original_public_shape:originalPublicShape,
   initial_public_shape_allowing_only_empty_syn_array:initialEmptyShape,
   original_observation_shape_passes:originalAdminShape&&originalPublicShape});
})().catch(()=>done({state:'diagnostic_script_failed',raw_payload_or_rows_exported:false}));
