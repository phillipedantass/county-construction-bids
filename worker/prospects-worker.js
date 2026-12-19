// Loyalty prospects endpoint: public read, authenticated write.
// Token is a Worker secret (PROSPECTS_TOKEN), never in this repo.
const CLEANING=/light[- ]?duty|janitor|custodial|housekeep|house clean|cleaning service|\bcleaner\b|\bcleaning\b/i;
const PHONE=/(\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}/;
const HOSTS={facebook:['facebook.com','www.facebook.com','m.facebook.com'],nextdoor:['nextdoor.com','www.nextdoor.com']};
const FIELDS=['name','trade','area','date','detail','budget','url','source'];
const cors={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Methods':'GET,POST,DELETE,OPTIONS','Access-Control-Allow-Headers':'Authorization,Content-Type,X-Prospects-Token'};
const json=(o,s=200)=>new Response(JSON.stringify(o),{status:s,headers:{...cors,'Content-Type':'application/json','Cache-Control':'no-store'}});
function parseDate(v){const m=String(v||'').match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);if(m)return new Date(Date.UTC(+m[3],+m[1]-1,+m[2]));const d=new Date(v);return isNaN(d)?null:d;}
function cleanRow(r,kind){
  if(!r||typeof r!=='object')return null;
  const row={};for(const k of FIELDS)row[k]=String(r[k]||'').trim().slice(0,500);
  if(!row.area)row.area='City not stated'; if(!row.budget)row.budget='Not published';
  if(!row.source)row.source=kind==='facebook'?'Facebook':'Nextdoor';
  if(!row.name||!row.trade||!row.date||!row.detail||!row.url)return null;
  let host='';try{host=new URL(row.url).hostname.toLowerCase();}catch{return null;}
  if(!HOSTS[kind].includes(host))return null;
  if(CLEANING.test(row.trade+' '+row.detail))return null;
  if(PHONE.test(JSON.stringify(row)))return null;
  const d=parseDate(row.date);if(!d)return null;
  if((Date.now()-d.getTime())/864e5>60)return null;
  return row;
}
async function load(env){try{return JSON.parse(await env.PROSPECTS.get('doc')||'{}');}catch{return{};}}
function prune(doc){
  const out={generated_at:new Date().toISOString(),source_note:'Homeowner requests collected from Facebook/Nextdoor. Location labeled as published; Est. budgets are estimates. Cleaning/house-cleaner prospects are excluded from Loyalty (separate site).'};
  for(const kind of['facebook','nextdoor']){
    const seen=new Set(),kept=[];
    for(const r of doc[kind]||[]){const row=cleanRow(r,kind);if(!row)continue;const k=row.url.toLowerCase();if(seen.has(k))continue;seen.add(k);kept.push(row);}
    kept.sort((a,b)=>parseDate(b.date)-parseDate(a.date));out[kind]=kept;
  }
  out.counts={facebook:out.facebook.length,nextdoor:out.nextdoor.length};return out;
}
export default{async fetch(req,env){
  const url=new URL(req.url);
  if(req.method==='OPTIONS')return new Response(null,{headers:cors});
  if(url.pathname!=='/prospects')return json({error:'not found'},404);
  if(req.method==='GET')return json(prune(await load(env)));
  const auth=req.headers.get('Authorization')||'';const alt=req.headers.get('X-Prospects-Token')||'';
  if(!env.PROSPECTS_TOKEN||(auth!=='Bearer '+env.PROSPECTS_TOKEN&&alt!==env.PROSPECTS_TOKEN))return json({error:'unauthorized'},401);
  const doc=prune(await load(env));
  if(req.method==='POST'){
    let body;try{body=await req.json();}catch{return json({error:'bad json'},400);}
    const kind=body.kind;if(!HOSTS[kind])return json({error:'bad kind'},400);
    const row=cleanRow(body.prospect,kind);if(!row)return json({error:'rejected: cleaning/phone/host/fields/date'},422);
    if(doc[kind].some(r=>r.url.toLowerCase()===row.url.toLowerCase()))return json({ok:true,duplicate:true,counts:doc.counts});
    doc[kind].unshift(row);const out=prune(doc);
    await env.PROSPECTS.put('doc',JSON.stringify(out));
    return json({ok:true,counts:out.counts});
  }
  if(req.method==='DELETE'){
    let body;try{body=await req.json();}catch{return json({error:'bad json'},400);}
    for(const kind of['facebook','nextdoor'])doc[kind]=doc[kind].filter(r=>r.url!==body.url);
    const out=prune(doc);await env.PROSPECTS.put('doc',JSON.stringify(out));
    return json({ok:true,counts:out.counts});
  }
  return json({error:'method'},405);
}};
