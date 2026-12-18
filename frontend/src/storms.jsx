import React,{useEffect,useMemo,useRef,useState} from 'react';
const fmt=v=>{if(!v)return '—';const m=String(v).match(/^(\d{4})-(\d{2})-(\d{2})/);return m?m[2]+'/'+m[3]+'/'+m[1]:v;};

const STOPS=[[0,'#1e3a8a'],[35,'#2563eb'],[50,'#06b6d4'],[62,'#22c55e'],[72,'#eab308'],[82,'#f97316'],[92,'#ef4444'],[100,'#991b1b']];
function grad(v){for(let i=1;i<STOPS.length;i++){if(v<=STOPS[i][0]){const[a,ca]=STOPS[i-1],[b,cb]=STOPS[i],t=(v-a)/(b-a||1);
const h=c=>[1,3,5].map(k=>parseInt(c.slice(k,k+2),16));const A=h(ca),B=h(cb);
return `rgb(${A.map((x,j)=>Math.round(x+(B[j]-x)*t)).join(',')})`;}}return STOPS.at(-1)[1];}

let stormMapLoading=null;
function loadStormMap(){if(window.MapHelpers)return Promise.resolve(true);
if(!stormMapLoading)stormMapLoading=new Promise(res=>{
if(!document.querySelector('link[href="assets/maps.css"]')){const css=document.createElement('link');css.rel='stylesheet';css.href='assets/maps.css';document.head.append(css);}
const s1=document.createElement('script');s1.async=true;s1.src='assets/maps.js';
s1.onload=()=>{const s2=document.createElement('script');s2.async=true;s2.src='assets/map_helpers.js';
s2.onload=()=>res(!!window.MapHelpers);s2.onerror=()=>{stormMapLoading=null;res(false)};document.head.append(s2)};
s1.onerror=()=>{stormMapLoading=null;res(false)};document.head.append(s1);});
return stormMapLoading;}
function StormMap({areas,onPick}){
const pts=areas.filter(a=>a.lat!=null&&a.lng!=null);
const hostRef=useRef(null),cleanupRef=useRef(null),pickRef=useRef(onPick);pickRef.current=onPick;
const [failed,setFailed]=useState(false),[retry,setRetry]=useState(0);
const sig=pts.map(a=>a.area+':'+a.score).join('|');
useEffect(()=>{let cancelled=false;
loadStormMap().then(ok=>{if(cancelled||!hostRef.current)return;
try{cleanupRef.current&&cleanupRef.current();}catch{} cleanupRef.current=null;hostRef.current.innerHTML='';
if(!pts.length){setFailed(false);return;}
if(!ok||!window.MapHelpers){setFailed(true);return;} setFailed(false);
// gradient points: each area expanded to a small grid so hail color fades like a swath
const feats=[];
for(const a of pts){const w=Math.max(0,Math.min(1,a.score/100));
for(let i=-2;i<=2;i++)for(let j=-2;j<=2;j++){const d=Math.hypot(i,j);if(d>2.4)continue;
feats.push({type:'Feature',properties:{weight:w*Math.exp(-d*d/2.2)},geometry:{type:'Point',coordinates:[a.lng+j*.16,a.lat+i*.13]}});}}
const heat={type:'FeatureCollection',features:feats};
const top=[...pts].sort((a,b)=>b.score-a.score).slice(0,12);
const layer=document.createElement('div');layer.style.cssText='position:absolute;inset:0;touch-action:pan-y';layer.className='storm-map-layer';hostRef.current.append(layer);
let cleanup=null;
try{cleanup=window.MapHelpers.mountMap(layer,{
places:top.map(a=>({label:a.area.replace(' County','')+' '+Math.round(a.score),lat:a.lat,lng:a.lng})),
baseStyle:'dark',minZoom:5,maxZoom:18,scrollZoom:true,touchZoomRotate:true,dragPan:true,cooperativeGestures:true,
mapView:{center:[44.9778,-93.265],zoom:7},
overlays:[{id:'hail-heat',data:heat,layers:[{id:'hail-heat-layer',type:'heatmap',source:'hail-heat',paint:{
'heatmap-weight':['get','weight'],
'heatmap-intensity':['interpolate',['linear'],['zoom'],5,1,10,1.4,14,1.8],
'heatmap-radius':['interpolate',['linear'],['zoom'],5,42,9,70,13,110,16,150],
'heatmap-opacity':['interpolate',['linear'],['zoom'],5,.78,13,.55,16,.38],
'heatmap-color':['interpolate',['linear'],['heatmap-density'],0,'rgba(17,24,39,0)',.18,'rgba(37,99,235,.55)',.38,'rgba(6,182,212,.70)',.55,'rgba(34,197,94,.78)',.70,'rgba(234,179,8,.85)',.84,'rgba(249,115,22,.90)',1,'rgba(220,38,38,.95)']}}]}],
onSelectPlace:i=>{if(i!=null&&top[i])pickRef.current(top[i].area);}
},()=>setFailed(true));}catch{setFailed(true);layer.remove();return;}
cleanupRef.current=typeof cleanup==='function'?cleanup:()=>{try{cleanup&&cleanup.remove&&cleanup.remove();}catch{}};
});
return ()=>{cancelled=true;};
},[sig,retry]);
useEffect(()=>()=>{try{cleanupRef.current&&cleanupRef.current();}catch{}},[]);
if(!pts.length)return <div className="empty"><h2>No storm areas on the map</h2><p>Clear the filters to see storm areas.</p></div>;
return <div style={{background:'#0b1220',borderRadius:16,padding:12,margin:'12px 0',border:'1px solid #1e293b'}}>
<div style={{display:'flex',justifyContent:'space-between',color:'#e2e8f0',flexWrap:'wrap',gap:8}}><b>⛈ Storm map — hail gradient over dark street map</b><span style={{color:'#94a3b8',fontSize:13}}>zoom in: city → neighborhood → street names · colored = hail chance · dark = no storm signal</span></div>
<div style={{position:'relative',height:480,borderRadius:12,overflow:'hidden',marginTop:8,background:'#0f172a'}} ref={hostRef} role="region" aria-label="Interactive dark street map with hail gradient — zoom to see neighborhoods and streets"/>
{failed&&<div style={{color:'#e2e8f0',padding:12}}><p>Street map could not load. The area list below still works.</p><button type="button" className="btn small" onClick={()=>setRetry(r=>r+1)}>Retry map</button></div>}
<div style={{display:'flex',alignItems:'center',gap:8,color:'#cbd5e1',fontSize:12,marginTop:8}}><span>Low / none</span>
<div aria-hidden="true" style={{flex:1,height:10,borderRadius:999,background:'linear-gradient(90deg,#111827,#2563eb,#06b6d4,#22c55e,#eab308,#f97316,#dc2626)'}}/><span>High hail chance</span></div>
<p style={{color:'#94a3b8',fontSize:12,margin:'6px 0 0'}}>Real dark basemap underneath: scroll page with one finger · pinch with two fingers to zoom the map — city labels first, then neighborhoods, then street names at high zoom so you can see which streets to canvass. Hail gradient (hail 80/100, rain 0) stays on top and fades as you zoom to streets. Tap a top-area pin to open its breakdown below.</p>
</div>;}


export function Storms(){
const [data,setData]=useState(null),[err,setErr]=useState(''),[tier,setTier]=useState('All'),[q,setQ]=useState(''),[open,setOpen]=useState(null),[retry,setRetry]=useState(0);
useEffect(()=>{let dead=false;setErr('');
const paths=['data/storms.json','./data/storms.json','../data/storms.json'];
(async()=>{for(const p of paths){try{const r=await fetch(p+(retry?'?v='+Date.now():''),{cache:retry?'no-store':'default'});if(r.ok){const d=await r.json();if(!dead)setData(d);return;}}catch{}}
if(!dead)setErr('Storm data could not load. Check your connection and tap Retry.');})();
return ()=>{dead=true;};},[retry]);
const areas=useMemo(()=>{if(!data)return [];const s=q.trim().toLowerCase();
return data.areas.filter(a=>(tier==='All'||a.tier===tier)&&(!s||a.area.toLowerCase().includes(s)));},[data,tier,q]);
if(err)return <div className="error" role="alert"><p>{err}</p><button type="button" className="btn primary" onClick={()=>setRetry(r=>r+1)}>Retry</button></div>;
if(!data)return <div aria-busy="true">{[1,2,3].map(i=><div className="skel" key={i}/>)}</div>;
const c=data.counts||{};
return <section className="source-board" aria-label="Storm areas">
<div className="source-head"><div>
<p className="eyebrow">Free public data · NOAA / NWS / SPC / city permits</p>
<h2>⛈ Storms — Hail &amp; Wind Opportunity Areas</h2>
<p className="source-note">{data.method} Ranked from {c.hail_events} hail + {c.wind_events} wind events and {c.roof_siding_permits} roof/siding permits already indexed. Score = hail size (70) + hail frequency (10) + wind (5) + hail recency (10) + permit density within 25 mi (5). Rain = 0. Tap an area to see the exact breakdown and official event pages.</p>
<p className="source-note"><b>SPC Day 1 outlook:</b> {data.spc_day1_outlook?.headline} <a href={data.spc_day1_outlook?.url} target="_blank" rel="noreferrer">Open SPC outlook ↗</a></p>
<div className="chips" style={{flexWrap:'wrap'}}>{(data.links||[]).map(l=><a key={l.url} className="chip" href={l.url} target="_blank" rel="noreferrer">{l.label} ↗</a>)}</div>
</div></div>
<div className="chips source-filters" role="group" aria-label="Storm tier filters">
{['All','High','Medium','Watch'].map(t=><button type="button" key={t} className={'chip '+(tier===t?'active':'')} aria-pressed={tier===t} onClick={()=>setTier(t)}>{t} ({t==='All'?data.areas.length:data.areas.filter(a=>a.tier===t).length})</button>)}
<input type="search" value={q} onChange={e=>setQ(e.target.value)} placeholder="Search county / area…" aria-label="Search storm area" style={{padding:'10px 14px',borderRadius:999,minWidth:200}}/>
</div>
<StormMap areas={areas} onPick={name=>{setOpen(name);}}/><p className="toolbar" aria-live="polite"><span>Showing {areas.length} of {data.areas.length} storm areas · updated {fmt(String(data.generated_at||'').slice(0,10))}</span></p>
{areas.length===0?<div className="empty"><h2>No storm areas match</h2><button type="button" className="btn primary" onClick={()=>{setTier('All');setQ('');}}>Clear storm filters</button></div>:
<div className="source-grid">{areas.map(a=><article className="card source-card" key={a.area}>
<div className="card-top"><span className="city">{a.tier} chance</span><span className="value">{a.score}/100</span></div>
<h3>{a.area}</h3>
<div aria-hidden="true" style={{height:10,borderRadius:999,background:'rgba(127,127,127,.25)',overflow:'hidden'}}><div style={{height:'100%',width:a.score+'%',background:a.tier==='High'?'#d97706':a.tier==='Medium'?'#2563eb':'#64748b'}}/></div>
<p className="meta">Max hail: <b>{a.max_hail_in?a.max_hail_in+' in':'—'}</b> · Max wind: <b>{a.max_wind_kt?a.max_wind_kt+' kt':'—'}</b><br/>
Events: {a.hail_events} hail + {a.wind_events} wind · Newest: {fmt(a.newest_event)}{a.age_days!=null?' ('+a.age_days+' days before collection)':''}<br/>
Roof/siding permits within 25 mi: <b>{a.permits_within_25mi}</b></p>
<button type="button" className="btn small" aria-expanded={open===a.area} onClick={()=>setOpen(open===a.area?null:a.area)}>{open===a.area?'Hide score breakdown':'Why this score?'}</button>
{open===a.area&&<div><p className="meta">Hail size {a.breakdown.hail_size}/70 · Hail frequency {a.breakdown.frequency}/10 · Wind {a.breakdown.wind}/5 · Hail recency {a.breakdown.recency}/10 · Permit density {a.breakdown.permit_density}/5 · Rain 0</p>
<ul>{a.events.map(e=><li key={e.url+e.title}><a href={e.url} target="_blank" rel="noreferrer">{e.title} — {fmt(e.date)} ↗</a></li>)}</ul></div>}
</article>)}</div>}
<p className="source-note">Legal next step: canvass/inspect with homeowner consent in high-score areas, confirm damage on site, and use the NOAA event page for date-of-loss documentation. Never buy private claim lists.</p>
</section>;}
