import React,{memo,useCallback,useDeferredValue,useEffect,useMemo,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import './styles.css';
const money=v=>v?new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0}).format(v):'Not published';
const PAGE=40, cache=new Map(), detailCache=new Map();
const CACHE_MAX=60;
function cacheSet(map,key,value){map.set(key,value);if(map.size>CACHE_MAX)map.delete(map.keys().next().value)}
const safeSource=u=>{try{const x=new URL(u);return['http:','https:'].includes(x.protocol)?x.href:null}catch{return null}};
function circleGeoJSON(lat,lng,mi){const pts=[];for(let i=0;i<=72;i++){const a=i/72*2*Math.PI;pts.push([lng+(mi/69.17)*Math.sin(a)/Math.cos(lat*Math.PI/180),lat+(mi/69.0)*Math.cos(a)]);}
 return {type:'FeatureCollection',features:[{type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[pts]}}]};}
let mapLoading=null;
function loadMap(){ // lazy: 1.3MB map lib loads after first paint, never blocks list
 if(window.MapHelpers)return Promise.resolve(true);
 if(!mapLoading)mapLoading=new Promise(res=>{
  if(!document.querySelector('link[href="assets/maps.css"]')){const css=document.createElement('link');css.rel='stylesheet';css.href='assets/maps.css';document.head.append(css)}
  const s1=document.createElement('script');s1.async=true;s1.src='assets/maps.js';
  s1.onload=()=>{const s2=document.createElement('script');s2.async=true;s2.src='assets/map_helpers.js';
   s2.onload=()=>res(!!window.MapHelpers);s2.onerror=()=>res(false);document.head.append(s2)};
  s1.onerror=()=>res(false);document.head.append(s1);});
 return mapLoading;}

let STATIC=null;
const IS_STATIC_HOST=typeof location!=='undefined'&&location.hostname.endsWith('.github.io');
async function staticData(){
 if(STATIC)return STATIC;
 const paths=['data/jobs.json','./data/jobs.json','../data/jobs.json'];
 for(const p of paths){try{const r=await fetch(p);if(r.ok){STATIC=await r.json();try{const m=JSON.parse(localStorage.getItem('ccm-marks')||'{}');STATIC.forEach(j=>{if(m[j.id]){j.star=m[j.id].star;j.note=m[j.id].note}})}catch(e){}return STATIC}}catch{}}
 throw new Error('data unavailable');
}
function applyFilters(all,f){
 let jobs=all.filter(j=>{
  const q=(f.q||'').toLowerCase();
  if(q&&!JSON.stringify(j).toLowerCase().includes(q))return false;
  if(f.city&&j.city!==f.city)return false;
  if(f.trade&&!(j.trades||[]).includes(f.trade))return false;
  if(f.min_value&&!(j.value_max>=+f.min_value))return false;
  if(f.max_distance&&j.distance_mi!=null&&j.distance_mi>+f.max_distance)return false;
  if(f.closing_before&&(!j.closing_date||j.closing_date>f.closing_before))return false;
  if(f.starred&&!j.star)return false;
  return true});
 const sort=f.sort||'closing';
 jobs.sort((a,b)=>sort==='value_desc'?(b.value_max||0)-(a.value_max||0):sort==='distance'?(a.distance_mi??999)-(b.distance_mi??999):sort==='city'?String(a.city).localeCompare(String(b.city)):String(a.closing_date||'9999').localeCompare(String(b.closing_date||'9999')));
 const cmap=new Map();
 for(const j of jobs){if(j.lat==null)continue;const c=cmap.get(j.city)||{city:j.city,lat:j.lat,lng:j.lng,count:0,first_id:j.id};c.count++;cmap.set(j.city,c)}
 return {jobs,total:jobs.length,cities:[...cmap.values()]};
}
async function fetchJobs(p,f){
 try{if(IS_STATIC_HOST)throw 0;const r=await fetch('/api/jobs?'+p);const x=await r.json();if(!r.ok)throw new Error(x.mensagem||('HTTP '+r.status));return x}
 catch(e){return applyFilters(await staticData(),f)}
}
async function fetchFacets(){
 try{if(IS_STATIC_HOST)throw 0;const r=await fetch('/api/facets');if(r.ok)return await r.json();throw 0}
 catch{const all=await staticData();const count=k=>{const m=new Map();for(const j of all){const vals=k==='trades'?(j.trades||[]):[j[k]];for(const v of vals)if(v)m.set(v,(m.get(v)||0)+1)}return[...m].sort((a,b)=>b[1]-a[1])};
 return {cities:count('city'),trades:count('trades'),audit:{total:all.length,fields:{value_max:all.filter(j=>j.value_max).length,walkthrough:all.filter(j=>j.walkthrough).length,award:all.filter(j=>j.award).length},filters:{starred:all.filter(j=>j.star).length}}}}
}

function Skeleton(){return <div aria-busy="true">{[1,2,3,4,5].map(i=><div className="skel" key={i}/>)}</div>}
function App(){
 const [jobs,setJobs]=useState([]),[total,setTotal]=useState(0),[cities,setCities]=useState([]),
  [facets,setFacets]=useState({cities:[],trades:[]}),[sel,setSel]=useState(null),
  [mapOk,setMapOk]=useState(null),[loading,setLoading]=useState(true),[visible,setVisible]=useState(PAGE),
  [saved,setSaved]=useState(''),[error,setError]=useState('');
 const [f,setF]=useState({q:'',city:'',trade:'',min_value:'',max_distance:'100',closing_before:'',sort:'closing'});const[updatedAt,setUpdatedAt]=useState('');
 const mapRef=useRef(null),sentinel=useRef(null),seq=useRef(0),openJobRef=useRef(()=>{});
 const deferredF=useDeferredValue(f); // typing stays responsive; fetch uses deferred filters
 const load=useCallback(async(filters,force=false)=>{
  const p=new URLSearchParams(Object.entries(filters).filter(([,v])=>v));p.set('limit','500');
  const key=p.toString(),my=++seq.current;
  if(!force&&cache.has(key)){const d=cache.get(key);setJobs(d.jobs);setTotal(d.total);setCities(d.cities);setLoading(false);return}
  setLoading(true); // keep previous results visible: no blank flash
  try{const d=await fetchJobs(p,filters);
   if(my!==seq.current)return;cacheSet(cache,key,d);setError('');
   setJobs(d.jobs);setTotal(d.total);setCities(d.cities||[]);setVisible(PAGE);
  }catch(e){if(my===seq.current)setError('Failed to load: '+e.message)}finally{if(my===seq.current)setLoading(false)}},[]);
 useEffect(()=>{fetchFacets().then(setFacets).catch(()=>{})},[]);
 useEffect(()=>{if(IS_STATIC_HOST)staticData().then(all=>{const d=all.map(j=>j.collected_at).filter(Boolean).sort().pop();if(d)setUpdatedAt(new Date(d).toLocaleDateString('en-US'))}).catch(()=>{})},[]);
 useEffect(()=>{const t=setTimeout(()=>load(deferredF),deferredF.q?250:60);return()=>clearTimeout(t)},[deferredF,load]);
 useEffect(()=>{ // incremental rendering (virtualization-lite): 40 cards, more on scroll
  const el=sentinel.current;if(!el)return;
  const io=new IntersectionObserver(e=>{if(e[0].isIntersecting)setVisible(v=>Math.min(v+PAGE,jobs.length))},{rootMargin:'600px'});
  io.observe(el);return()=>io.disconnect()},[jobs.length]);
 useEffect(()=>{let dead=false;
  const start=()=>loadMap().then(ok=>{if(!dead)setMapOk(ok)});
  if('requestIdleCallback'in window)requestIdleCallback(start,{timeout:1200});else setTimeout(start,300);
  return()=>{dead=true}},[]);
 const places=useMemo(()=>cities.filter(c=>c.lat!=null&&c.lng!=null).map(c=>({label:`${c.city} (${c.count})`,lat:c.lat,lng:c.lng,id:c.first_id})),[cities]);
 const visibleJobs=useMemo(()=>jobs.slice(0,visible),[jobs,visible]);
 useEffect(()=>{if(!mapOk||!mapRef.current||!window.MapHelpers)return;mapRef.current.innerHTML='';
  window.MapHelpers.mountMap(mapRef.current,{places,baseStyle:'light',
   overlays:[{id:'radius100',data:circleGeoJSON(44.9778,-93.2650,100),layers:[
    {id:'radius-fill',type:'fill',source:'radius100',paint:{'fill-color':'#2563eb','fill-opacity':0.07}},
    {id:'radius-line',type:'line',source:'radius100',paint:{'line-color':'#2563eb','line-width':2,'line-dasharray':[3,2]}}]}],
   onSelectPlace:i=>{if(i!=null&&places[i])openJobRef.current(places[i].id)}},()=>setMapOk(false));
 },[places,mapOk]);
 const openJob=useCallback(async id=>{
  if(detailCache.has(id)){setSel(detailCache.get(id));return}
  const slimJob=jobs.find(j=>j.id===id);if(slimJob)setSel(slimJob); // instant drawer, enrich after
  const d=IS_STATIC_HOST?null:await fetch('/api/jobs/'+id).then(r=>r.ok?r.json():null).catch(()=>null);
  if(d&&!d.error){cacheSet(detailCache,id,d);setSel(s=>s&&s.id===id?d:s)}},[jobs]);
 const prefetch=useCallback(id=>{if(!IS_STATIC_HOST&&!detailCache.has(id))fetch('/api/jobs/'+id).then(r=>r.ok?r.json():null).then(d=>{if(d&&!d.error)cacheSet(detailCache,id,d)}).catch(()=>{})},[]);
 openJobRef.current=openJob;
 const set=useCallback((k,v)=>setF(s=>s[k]===v?s:{...s,[k]:v}),[]);
 const mark=async patch=>{ // optimistic UI with rollback
  const prev=sel,next={...sel,...patch};setSel(next);setSaved('Saving…');
  setJobs(js=>js.map(j=>j.id===next.id?{...j,star:next.star,note:next.note}:j));
  cacheSet(detailCache,next.id,next);
  if(IS_STATIC_HOST){try{const k='ccm-marks';const all=JSON.parse(localStorage.getItem(k)||'{}');all[next.id]={star:next.star,note:next.note};localStorage.setItem(k,JSON.stringify(all))}catch(e){}if(STATIC){const sj=STATIC.find(j=>j.id===next.id);if(sj){sj.star=next.star;sj.note=next.note}}setSaved('Saved in this browser ✓');fetchFacets().then(setFacets).catch(()=>{});return}try{const r=await fetch(`/api/jobs/${next.id}/mark`,{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({star:!!next.star,note:next.note||''})});
   if(!r.ok)throw 0;cache.clear();setSaved('Saved ✓');
  }catch{setSel(prev);setSaved('Failed — try again')}};
 return <div className="app"><header><div><h1>Loyalty Remodeling</h1>
  <p>Public Works Bid Board · Within 100 miles of Minneapolis · {total} {total===1?'project':'projects'}{loading?' · updating…':''}
  {facets.audit?` · value published for ${facets.audit.fields.value_max}/${facets.audit.total} · walkthrough for ${facets.audit.fields.walkthrough} · award for ${facets.audit.fields.award} (the rest = not published by the source)`:''}</p></div>
  {IS_STATIC_HOST?<div className="updated-note">{updatedAt?'Updated on '+updatedAt:'Atualizado'}</div>:<button onClick={async e=>{const b=e.target;b.disabled=true;b.textContent='Collecting from portals…';
   const r=await fetch('/api/collect',{method:'POST'}).then(x=>x.json()).catch(()=>null);
   alert(r&&r.ok?`Collection complete: ${r.new} new, ${r.updated} updated, total ${r.total}.\n`+r.sources.map(x=>`${x.source}: ${x.kept} collected${x.errors.length?' — '+x.errors[0]:''}`).join('\n'):'Collection failed: '+(r?.mensagem||'network'));
   cache.clear();detailCache.clear();b.disabled=false;b.textContent='↻ Refresh collection (official portals)';
   load(f,true);fetchFacets().then(setFacets)}}>↻ Refresh collection (official portals)</button>}</header>
 <section className="filters">
  <input placeholder="Search project, city, trade…" value={f.q} onChange={e=>set('q',e.target.value)}/>
  <select value={f.city} onChange={e=>set('city',e.target.value)}><option value="">All cities</option>
   {facets.cities.map(([c,n])=><option key={c} value={c}>{c} ({n})</option>)}</select>
  <select value={f.trade} onChange={e=>set('trade',e.target.value)}><option value="">All trades</option>
   {facets.trades.map(([t,n])=><option key={t} value={t}>{t} ({n})</option>)}</select>
  <select value={f.min_value} onChange={e=>set('min_value',e.target.value)}><option value="">Any value</option>
   <option value="100000">≥ $100k</option><option value="1000000">≥ $1M</option><option value="10000000">≥ $10M</option></select>
  <label><input type="checkbox" checked={!!f.starred} onChange={e=>set('starred',e.target.checked?'1':'')}/> ★ Watching ({facets.audit?.filters?.starred??0})</label>
  <label>Distance ≤ <b>{f.max_distance} mi</b><input type="range" min="10" max="100" step="5" value={f.max_distance} onChange={e=>set('max_distance',e.target.value)}/></label>
  <label>Closes by<input type="date" value={f.closing_before} onChange={e=>set('closing_before',e.target.value)}/></label>
  <select value={f.sort} onChange={e=>set('sort',e.target.value)}>
   <option value="closing">Closing date ↑</option><option value="value_desc">Highest value</option>
   <option value="distance">Nearest</option><option value="city">City A–Z</option></select>
 </section>
 <main>
  <section className="mapwrap">{mapOk===false
   ?<div className="map fallback">Map unavailable in this browser — the list beside it is still complete.</div>
   :<div ref={mapRef} className="map">{mapOk===null&&<div className="fallback">Loading map…</div>}</div>}
   <div className="legend">● pin = grouped city (click to open a project) · dashed circle = 100 mi · pins reflect the filters</div></section>
  <section className="list" style={{opacity:loading&&jobs.length?0.65:1}}>
   {loading&&!jobs.length?<Skeleton/>:visibleJobs.map(j=>
    <article key={j.id} onClick={()=>openJob(j.id)} onMouseEnter={()=>prefetch(j.id)} className={sel?.id===j.id?'on':''}>
    <div className="top"><span className="city">{j.star?'★ ':''}{j.city}{j.distance_mi!=null?` · ~${j.distance_mi} mi`:''}</span><b>{money(j.value_max)}</b></div>
    <h3>{j.title}</h3><p>Closes: <b>{j.closing||'Not published'}</b> · Walkthrough: {j.walkthrough||'—'}</p>
    <div>{(j.trades||[]).slice(0,4).map(t=><span className="tag" key={t}>{t}</span>)}</div></article>)}
   {visible<jobs.length&&<div ref={sentinel} className="empty">Showing {visible} of {jobs.length} — scroll for more…</div>}
   {error&&<p className="empty" role="alert">{error}</p>}
   {!loading&&!jobs.length&&!error&&<p className="empty">No projects match these filters.</p>}</section>
 </main>
 {sel&&<aside className="drawer"><button className="x" onClick={()=>setSel(null)}>×</button>
  <span className="city">{sel.location||sel.city}</span><h2>{sel.title}</h2>
  <dl><dt>Bid date</dt><dd>{sel.bid_date||'Not published'}</dd>
  <dt>Walkthrough</dt><dd>{sel.walkthrough||'Not published'}</dd>
  <dt>Bid closing</dt><dd>{sel.closing||'Not published'}</dd>
  <dt>Award</dt><dd>{sel.award||'Not published'}</dd>
  <dt>Project value</dt><dd>{sel.value_text||money(sel.value_max)}</dd>
  <dt>Trades</dt><dd>{(sel.trades||[]).join(', ')}</dd></dl>
  {safeSource(sel.source)&&<a href={safeSource(sel.source)} target="_blank" rel="noopener noreferrer">Open official source ↗</a>}
  <div><button onClick={()=>mark({star:!sel.star})}>{sel.star?'★ Watching':'☆ Watch'}</button>
  <textarea placeholder="Note (kept across collections)" defaultValue={sel.note||''} key={sel.id}
   onBlur={e=>{if(e.target.value!==(sel.note||''))mark({note:e.target.value})}}/>
  {saved&&<span className="note"> {saved}</span>}</div>
  <p className="note">Pin is at the city center. Confirm the deadline and addenda on the owner's portal before bidding.</p></aside>}
 </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
