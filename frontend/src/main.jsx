import React,{memo,useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import './styles.css';import {BidButton} from './indexed.jsx';import {Storms} from './storms.jsx';
const money=v=>v?new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0}).format(v):'Not published';
const PAGE=40;
const safeSource=u=>{try{const x=new URL(u);return ['http:','https:'].includes(x.protocol)?x.href:null}catch{return null}};
const norm=s=>String(s||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
function fmtDate(v){if(!v)return 'Not published';const s=String(v);let m=s.match(/^(\d{2})\/(\d{2})\/(\d{4})(.*)$/);if(m)return m[2]+'/'+m[1]+'/'+m[3]+m[4];m=s.match(/^(\d{4})-(\d{2})-(\d{2})(.*)$/);if(m)return m[2]+'/'+m[3]+'/'+m[1]+m[4];return s;}
function circleGeoJSON(lat,lng,mi){const pts=[];for(let i=0;i<=72;i++){const a=i/72*2*Math.PI;pts.push([lng+(mi/69.17)*Math.sin(a)/Math.cos(lat*Math.PI/180),lat+(mi/69.0)*Math.cos(a)]);}
return {type:'FeatureCollection',features:[{type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[pts]}}]};}
let mapLoading=null;
function loadMap(){if(window.MapHelpers)return Promise.resolve(true);
if(!mapLoading)mapLoading=new Promise(res=>{
if(!document.querySelector('link[href="assets/maps.css"]')){const css=document.createElement('link');css.rel='stylesheet';css.href='assets/maps.css';document.head.append(css);}
const s1=document.createElement('script');s1.async=true;s1.src='assets/maps.js';
s1.onload=()=>{const s2=document.createElement('script');s2.async=true;s2.src='assets/map_helpers.js';
s2.onload=()=>res(!!window.MapHelpers);s2.onerror=()=>{mapLoading=null;res(false)};document.head.append(s2)};
s1.onerror=()=>{mapLoading=null;res(false)};document.head.append(s1);});
return mapLoading;}
const isResidential=j=>/\b(residential|single[- ]family|multi[- ]family|multifamily|dwelling|townhome|townhouse|duplex|triplex|fourplex|apartment|condominium|condo|housing)\b/i.test([j.title,j.description,j.detail,j.address,j.source,j.sector,j.type,(j.trades||[]).join(' ')].filter(Boolean).join(' '));const isCleaning=j=>{const t=[j.title,j.description,j.detail,(j.trades||[]).join(' ')].filter(Boolean).join(' ');if(/sewer|pipe cleaning|reservoir|grease trap|duct cleaning|tank cleaning/i.test(j.title||''))return false;return /light[- ]?duty|janitor|custodial|housekeeping|cleaning services|building cleaning|facility cleaning|\bcleaning\b/i.test(t);};
const CLEAN_TRADES=['cleaning','light-duty-cleaner','janitorial','custodial','commercial-cleaning','office-cleaning'];const stripClean=a=>(a||[]).filter(t=>!CLEAN_TRADES.includes(t));
let STATIC=null;
const isPermitPulled=j=>j.stage==='permit'||(j.trades||[]).includes('permit')||/permit/i.test(j.source||'');const IS_STATIC_HOST=typeof location!=='undefined'&&(location.hostname.endsWith('.github.io')||location.hostname.endsWith('.pages.dev'));
async function staticData(force){
if(STATIC&&!force)return STATIC;
const paths=['data/jobs.json','./data/jobs.json','../data/jobs.json'];
for(const p of paths){try{const r=await fetch(force?p+'?v='+Date.now():p,{cache:force?'no-store':'default'});if(r.ok){STATIC=(await r.json()).filter(j=>!isCleaning(j));STATIC.forEach(j=>{j.closes_display=j.closing;j.walkthrough_display=j.walkthrough;j.bid_date_display=j.bid_date;j.award_display=j.award;j.source_url=j.source;if(typeof j.value_max==='string')j.value_max=parseFloat(j.value_max.replace(/[^0-9.]/g,''))||null;});try{const m=JSON.parse(localStorage.getItem('ccm-marks')||'{}');STATIC.forEach(j=>{if(m[j.id]){j.star=m[j.id].star;j.note=m[j.id].note;}});}catch{}try{const base=p.replace(/jobs\.json.*$/,'');const docs=await Promise.all(['projects.json','records.json'].map(async n=>{try{const rr=await fetch(base+n,{cache:force?'no-store':'default'});return rr.ok?await rr.json():{}}catch{return{}}}));const seen=new Set();const keyOf=j=>{const u=String(j.bid_url||j.source_url||j.url||'').toLowerCase();return (j.link_kind==='specific'&&u)?'u:'+u:'t:'+norm(j.title)+'|'+norm(j.city)};STATIC.forEach(j=>{j.trades=stripClean([...new Set([...(j.trades||[]),j.type,j.stage,isResidential(j)?'residential':null].filter(Boolean))]);seen.add(keyOf(j));});const add=p=>{if(isCleaning(p))return;const j={id:'u-'+(p.id||norm(p.title)),title:p.title||'Untitled',city:p.city||'',trades:stripClean([...new Set([...(p.trades||[]),p.type,p.stage,p.sector,isResidential(p)?'residential':null].filter(Boolean))]),source:p.source||'',source_name:p.source||'',owner:p.source||'',description:[p.detail,p.address,p.stage,p.type].filter(Boolean).join(' · '),address:p.address||'',stage:p.stage||'',type:p.type||'',date:p.date||'',closing_date:p.closing_date||p.date||'',closes_display:p.closing_date||p.date||'',closing:p.closing_date||p.date||'',walkthrough_display:'Not published',value_max:(typeof p.value==='number'?p.value:(parseFloat(String(p.value||'').replace(/[^0-9.]/g,''))||null)),lat:p.lat??null,lng:p.lng??null,distance_mi:p.distance_mi??null,bid_date_display:p.date||'Not published',award_display:p.stage==='post-bid'?(p.date||'Not published'):'Not published',bid_url:p.bid_url||p.source_url||'',source_url:p.source_url||p.bid_url||'',url:p.bid_url||p.source_url||'',login_required:!!p.login_required,link_kind:p.link_kind||'',search_term:p.search_term||'',portal:p.portal||'',updated_at:p.date||'',state:p.state||'',status:p.status||'',notice_type:p.notice_type||'',solicitation:p.solicitation||'',set_aside:p.set_aside||'',agency:p.agency||'',naics:p.naics||'',psc:p.psc||'',archive_date:p.archive_date||'',awardee:p.awardee||''};const k=keyOf(j);if(!seen.has(k)){seen.add(k);STATIC.push(j);}};(docs[0].projects||[]).forEach(add);(docs[1].records||[]).forEach(add);}catch{}return STATIC;}}catch{}}
throw new Error('Data unavailable. Check your connection and tap Retry.');}
function haystack(j){if(!j._hay)j._hay=norm([j.title,j.city,j.state,j.status,j.notice_type,j.solicitation,j.set_aside,j.agency,(j.trades||[]).join(' '),j.source,j.owner,j.description].join(' '));return j._hay;}
function applyFilters(all,f){
const tokens=norm(f.q).split(/\s+/).filter(Boolean);
let jobs=all.filter(j=>{
if(tokens.length&&!tokens.every(t=>haystack(j).includes(t)))return false;
if(f.city&&j.city!==f.city)return false;
if(f.trade&&!(j.trades||[]).includes(f.trade))return false;if(f.hide_permit&&isPermitPulled(j))return false;
if(f.min_value==='published'){if(!j.value_max)return false;}
else if(f.min_value){const p=String(f.min_value);const lo=p.endsWith('+')?+p.slice(0,-1):+p.split('-')[0];const hi=p.endsWith('+')?Infinity:+p.split('-')[1];if(!(j.value_max>lo&&j.value_max<=hi))return false;}
if(f.max_distance&&j.distance_mi!=null&&j.distance_mi>+f.max_distance)return false;
if(f.closing_before&&(!j.closing_date||j.closing_date>f.closing_before))return false;
if(f.starred&&!j.star)return false;
return true;});
const sort=f.sort||'closing';const today=new Date();today.setHours(0,0,0,0);
const closeRank=j=>{if(!j.closing_date)return 2;return new Date(j.closing_date+'T12:00:00')>=today?0:1;};
jobs.sort((a,b)=>{
if(sort==='value_desc')return (b.value_max||0)-(a.value_max||0);
if(sort==='value_asc')return (a.value_max||Infinity)-(b.value_max||Infinity);
if(sort==='distance')return (a.distance_mi??999)-(b.distance_mi??999);
if(sort==='city')return String(a.city).localeCompare(String(b.city))||String(a.closing_date||'9999').localeCompare(String(b.closing_date||'9999'));
const ra=closeRank(a),rb=closeRank(b);if(ra!==rb)return ra-rb;
if(ra===1)return String(b.closing_date).localeCompare(String(a.closing_date));
return String(a.closing_date||'9999').localeCompare(String(b.closing_date||'9999'));});
const cmap=new Map();
for(const j of jobs){if(j.lat==null)continue;const c=cmap.get(j.city)||{city:j.city,lat:j.lat,lng:j.lng,count:0,first:j};c.count++;cmap.set(j.city,c);}
return {jobs,total:jobs.length,cities:[...cmap.values()]};}
async function fetchJobs(f,force){
try{if(IS_STATIC_HOST)throw 0;const p=new URLSearchParams();Object.entries(f).forEach(([k,v])=>{if(v!==''&&v!=null&&v!==false)p.set(k,v)});const r=await fetch('/api/jobs?'+p,{cache:force?'no-store':'default'});const x=await r.json();if(!r.ok)throw new Error(x.detail||'Request failed');return x;}
catch(e){if(e&&e.message&&e.message!=='0'&&!IS_STATIC_HOST&&String(e.message).length>2&&!(e instanceof TypeError))throw e;return applyFilters(await staticData(force),f);}}
async function fetchFacets(force){
try{if(IS_STATIC_HOST)throw 0;const r=await fetch('/api/facets',{cache:force?'no-store':'default'});if(r.ok)return await r.json();throw 0;}
catch{const all=await staticData(force);const count=k=>{const m=new Map();for(const j of all){const vals=k==='trades'?(j.trades||[]):[j[k]];vals.forEach(v=>{if(v)m.set(v,(m.get(v)||0)+1)});}return [...m.entries()].sort((a,b)=>b[1]-a[1]).map(([name,n])=>({name,count:n}));};
const dates=all.map(j=>j.updated_at||j.collected_at).filter(Boolean).sort();
return {cities:count('city'),trades:count('trades'),values:{'':all.length,published:all.filter(j=>j.value_max).length,'0-100000':all.filter(j=>j.value_max>0&&j.value_max<=100000).length,'100000-200000':all.filter(j=>j.value_max>100000&&j.value_max<=200000).length,'200000-400000':all.filter(j=>j.value_max>200000&&j.value_max<=400000).length,'400000-600000':all.filter(j=>j.value_max>400000&&j.value_max<=600000).length,'600000-800000':all.filter(j=>j.value_max>600000&&j.value_max<=800000).length,'800000-1000000':all.filter(j=>j.value_max>800000&&j.value_max<=1000000).length,'1000000+':all.filter(j=>j.value_max>1000000).length},updated_at:dates[dates.length-1]||null,audit:{total:all.length,fields:{value_max:all.filter(j=>j.value_max).length,walkthrough:all.filter(j=>j.walkthrough_display).length,award:all.filter(j=>j.award_display).length}}};}}
function Skeleton(){return <div aria-busy="true">{[1,2,3,4,5].map(i=><div className="skel" key={i}/>)}</div>;}
const MapView=memo(function MapView({places,onSelect,empty}){
const hostRef=useRef(null),cleanupRef=useRef(null),layerRef=useRef(null),selectRef=useRef(onSelect),firstRef=useRef(true);
const [failed,setFailed]=useState(false);const [retry,setRetry]=useState(0);
selectRef.current=onSelect;
const sig=places.map(p=>p.city+':'+p.count).join('|');
useEffect(()=>{
let cancelled=false;
const timer=setTimeout(()=>{loadMap().then(ok=>{
if(cancelled||!hostRef.current)return;
try{cleanupRef.current&&cleanupRef.current();}catch{}
cleanupRef.current=null;layerRef.current=null;hostRef.current.innerHTML='';
if(!places.length){setFailed(false);return;}
if(!ok||!window.MapHelpers){setFailed(true);return;}
setFailed(false);
const layer=document.createElement('div');layer.className='map-layer';hostRef.current.append(layer);
let cleanup=null;
try{cleanup=window.MapHelpers.mountMap(layer,{places:places.map(p=>({label:p.city+' ('+p.count+')',lat:p.lat,lng:p.lng,id:p.first&&p.first.id})),baseStyle:'light',overlays:[{id:'radius100',data:circleGeoJSON(44.9778,-93.265,100),layers:[{id:'radius-fill',type:'fill',source:'radius100',paint:{'fill-color':'#2563eb','fill-opacity':0.06}},{id:'radius-line',type:'line',source:'radius100',paint:{'line-color':'#2563eb','line-width':2,'line-dasharray':[3,2]}}]}],onSelectPlace:i=>{if(i!=null&&places[i])selectRef.current(places[i].first);}},()=>setFailed(true));}catch{setFailed(true);layer.remove();return;}
layer.querySelectorAll('.pin').forEach((el,i)=>{el.style.cursor='pointer';el.addEventListener('click',()=>{if(places[i])selectRef.current(places[i].first);});});
layerRef.current=layer;cleanupRef.current=typeof cleanup==='function'?cleanup:()=>{try{cleanup&&cleanup.remove&&cleanup.remove();}catch{}};firstRef.current=false;
});},0);
return ()=>{cancelled=true;clearTimeout(timer);};
},[sig,retry]);
useEffect(()=>()=>{try{cleanupRef.current&&cleanupRef.current();}catch{}},[]);
return <div className="mapwrap"><div className="mapbox" ref={hostRef} role="region" aria-label="Map of project cities"/>
{failed&&<div className="map-fallback"><p>Map could not load. The project list still works.</p><button type="button" className="btn small" onClick={()=>setRetry(r=>r+1)}>Retry map</button></div>}
{empty&&<div className="map-badge">No pins for these filters</div>}
<p className="map-note">● pin = grouped city (tap to open a project) · dashed circle = 100 mi · pins reflect the filters</p></div>;});
function Detail({job,onClose,onToggleStar,onSaveNote}){
const [note,setNote]=useState(job.note||'');const [status,setStatus]=useState(job.note?'Saved in this browser ✓':'');
useEffect(()=>{setNote(job.note||'');setStatus(job.note?'Saved in this browser ✓':'');},[job.id]);
useEffect(()=>{const h=e=>{if(e.key==='Escape')onClose();};window.addEventListener('keydown',h);return ()=>window.removeEventListener('keydown',h);},[onClose]);
useEffect(()=>{if(note===(job.note||''))return;setStatus('Saving…');const t=setTimeout(()=>{onSaveNote(job,note);setStatus('Saved in this browser ✓');},450);return ()=>clearTimeout(t);},[note]);
const src=safeSource(job.bid_url||job.source_url||job.url);
const rows=[['Bid date',fmtDate(job.bid_date_display)],['Walkthrough',fmtDate(job.walkthrough_display)],['Bid closing',fmtDate(job.closes_display||job.closing_display)],['Award',fmtDate(job.award_display)],['Project value',money(job.value_max)],['Trades',(job.trades||[]).join(', ')||'Not published'],['Distance',job.distance_mi!=null?'~'+job.distance_mi+' mi from Minneapolis':'Not published'],...(job.notice_type?[['Notice type',job.notice_type+(job.status?' · '+job.status:'')],['Solicitation',job.solicitation||'Not published'],['Set-aside',job.set_aside||'Not published'],['Agency',job.agency||'Not published'],['NAICS / PSC',[job.naics,job.psc].filter(Boolean).join(' / ')||'Not published'],['Archive date',fmtDate(job.archive_date)]]:[])];
return <div className="detail-backdrop" onClick={onClose}><aside className="detail" role="dialog" aria-modal="true" aria-label={job.title} onClick={e=>e.stopPropagation()}>
<button type="button" className="close" aria-label="Close details" onClick={onClose}>×</button>
<p className="detail-city">{job.city}</p><h2>{job.title}</h2>
<dl>{rows.map(([k,v])=><div className="row" key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
<div className="detail-actions">
{src?<><a className="btn primary" href={src} target="_blank" rel="noreferrer">Open bid page / Submit bid ↗</a>{job.login_required&&<span className="badge"> Login / registration required to submit</span>}{job.link_kind==='portal-search'&&<span className="badge"> Portal search: search {job.search_term}</span>}</>:<span className="muted">Official source link not published</span>}
<button type="button" className={'btn '+(job.star?'active':'')} aria-pressed={!!job.star} onClick={()=>onToggleStar(job)}>{job.star?'★ Watching':'☆ Watch this project'}</button></div>
<label className="note-label">Note (kept across collections)<textarea value={note} onChange={e=>setNote(e.target.value)} placeholder="Add a note…" rows={4}/></label>
<p className="muted" aria-live="polite">{status}</p>
<p className="muted">Pin is at the city center. Confirm the deadline and addenda on the owner's portal before bidding.</p>
</aside></div>;}
function badge(j){const m=String(j.closes_display||'').match(/^(\d{2})\/(\d{2})\/(\d{4})/);const iso=m?m[3]+'-'+m[2]+'-'+m[1]:j.closing_date;if(!iso)return null;const d=Math.floor((new Date(iso+'T12:00:00')-new Date(new Date().toDateString()))/86400000);if(d<0)return <span className="badge closed">Closed</span>;if(d===0)return <span className="badge urgent">Closes today</span>;if(d<=7)return <span className="badge urgent">Closes in {d} day{d===1?'':'s'}</span>;if(d<=30)return <span className="badge soon">Closes in {d} days</span>;return null;} const STORM=[ {title:'June 19, 2026 afternoon hail and wind — Twin Cities',type:'Hail',area:'Twin Cities metro',date:'06/19/2026',detail:'NWS Twin Cities event summary for afternoon hail/wind. Use the hail swath to pick roof/siding inspection neighborhoods; confirm addresses by permit and door-knock consent, not claim data.',action:'Canvass hail swath, offer free roof/siding inspection',url:'https://www.weather.gov/mpx/19June2026_AfternoonHail_Wind',source:'NOAA / NWS Twin Cities'}, {title:'June 9–10, 2026 large hail and damaging winds — MN/WI',type:'Wind',area:'Minnesota / western Wisconsin',date:'06/09/2026',detail:'Multiple rounds of large hail and damaging winds documented by NWS Twin Cities. Cross-check NOAA Storm Events for county-level hail size and damage estimates before targeting.',action:'Prioritize counties with ≥1 inch hail reports',url:'https://www.weather.gov/mpx/June9-10_2026',source:'NOAA / NWS Twin Cities'}, {title:'NOAA Storm Events Database — hail, wind, damage estimates',type:'Hail',area:'Minnesota (county filter)',date:'Updated continuously',detail:'Official NCEI database of storm events with location, magnitude and damage estimates. This is the legal public substitute for private claim maps.',action:'Query Hail + Thunderstorm Wind, MN, last 12 months',url:'https://www.ncei.noaa.gov/access/storm-events-database/',source:'NOAA NCEI'}, {title:'Minneapolis CCS Permits — roof/siding permit activity',type:'Permit data',area:'Minneapolis',date:'Open dataset',detail:'City open dataset of construction permits. Filter residential roofing/siding permits to see where storm work is already being permitted and which blocks are active.',action:'Filter permit type/work description for roof and siding',url:'https://opendata.minneapolismn.gov/datasets/ccs-permits/explore',source:'City of Minneapolis Open Data'}, {title:'Saint Paul Approved Building Permits (2015–present)',type:'Permit data',area:'Saint Paul',date:'Open dataset',detail:'Approved building permits from 2015 to present. Use recent residential re-roof/siding permits as a legal signal of storm-repair demand by neighborhood.',action:'Filter recent residential permits, map clusters',url:'https://information.stpaul.gov/datasets/stpaul::approved-building-permits/explore',source:'Saint Paul Open Information'}, {title:'Minnesota homeowner insurance reporting — aggregate only',type:'Aggregate',area:'Minnesota statewide',date:'Annual statutory reporting',detail:'Minn. Stat. §§65A.28–65A.29 require insurers to submit homeowner data annually to Commerce. Claim-level homeowner data is NOT public and is not shown here — never buy or use private claim lists.',action:'Use only for market sizing, not lead generation',url:'https://mn.gov/commerce/insurance/industry/homeowners-insurance-reporting/',source:'Minnesota Department of Commerce'}]; const UNION=[ {title:'Minnesota prevailing wage — commercial rates (DLI)',type:'Non-union can bid',area:'State-funded / public works, MN',date:'Rates by county/trade',detail:'Prevailing wage (Minn. Stat. 177.41–177.44) does not require union membership. A non-union sub can bid if it pays the required wage + fringe, keeps certified payroll and meets licensing/insurance.',action:'Price labor at DLI commercial rate for the county/trade',url:'https://www.dli.mn.gov/business/employment-practices/prevailing-wage-commercial-rates',source:'Minnesota DLI'}, {title:'Minnesota prevailing wage — residential rates (DLI)',type:'Non-union can bid',area:'Residential public projects, MN',date:'Rates by county/trade',detail:'Residential prevailing-wage rates for covered housing projects. Same rule: eligibility turns on paying the rate and compliance, not on being signatory — unless the solicitation adds a PLA.',action:'Check residential rate before bidding housing work',url:'https://www.dli.mn.gov/business/employment-practices/prevailing-wage-residential-rates',source:'Minnesota DLI'}, {title:'University of Minnesota — Minneapolis PLA template',type:'PLA signatory',area:'UMN Twin Cities capital projects',date:'Template updated 04/12/2022',detail:'PLA template: contractors/subcontractors are typically bound by letter of assent and CBA terms for the project, with core-employee and referral provisions. A non-union sub usually must sign the PLA for that project — verify signatory, core-employee cap, fringe/trust-fund and referral clauses in the bid docs before pricing.',action:'Ask GC/owner: letter of assent? core employees allowed? fringe to funds?',url:'https://cpm.umn.edu/sites/cpm.umn.edu/files/2024-11/Minneapolis%20PLA%20Template%20-%20Updated%2004.12.2022.pdf',source:'University of Minnesota CPM'}, {title:'Minnesota Building Trades — PLA project list',type:'Verify first',area:'Minnesota',date:'Project list',detail:'State building-trades council list of projects covered by project labor agreements. If a job is on a PLA, assume signatory/assent requirements until the solicitation proves otherwise.',action:'Cross-check every target job against PLA list',url:'https://mntrades.org/resources/project-labor-agreements/',source:'MN Building & Construction Trades Council'}, {title:'Prevailing-wage information hub (DLI)',type:'Verify first',area:'Minnesota',date:'Official guidance',detail:'DLI hub for which projects are covered, rate types (commercial/highway/residential) and contractor obligations. Federal Davis-Bacon adopted MN rates for many classifications in 2024 — check which rate the bid specifies.',action:'Confirm state vs federal rate in bid documents',url:'https://www.dli.mn.gov/prevailing-wage',source:'Minnesota DLI'}]; function SourceBoard({kind}){const items=kind==='storm'?STORM:UNION;const cats=['All',...new Set(items.map(i=>i.type))];const [cat,setCat]=useState('All');const shown=cat==='All'?items:items.filter(i=>i.type===cat); return <section className="source-board" id={kind}><div className="source-head"><div><p className="eyebrow">{kind==='storm'?'Insurance-claims adjacent · public data only':'Union / PLA · subcontractor eligibility'}</p><h2>{kind==='storm'?'Storm Roofing & Siding Leads':'Union & PLA Jobs — Can a Non-Union Sub Bid?'}</h2><p className="source-note">{kind==='storm'?'Honest label: individual insurance claims, homeowner names and adjuster data are NOT public and are never shown here. These are legal public signals — NOAA/NWS storm events, city permit datasets and aggregate state reporting — to choose neighborhoods to canvass with consent.':'Honest label: union membership is not a state bidding license. Prevailing-wage jobs are open to non-union subs who pay the rate and comply; PLA jobs usually require signing the project agreement (letter of assent) and CBA terms for that project. Always verify signatory, core-employee, referral and fringe clauses in the actual bid documents.'}</p></div></div> <div className="chips source-filters" role="group" aria-label={kind+' filters'}>{cats.map(c=><button type="button" key={c} className={'chip '+(cat===c?'active':'')} aria-pressed={cat===c} onClick={()=>setCat(c)}>{c} ({c==='All'?items.length:items.filter(i=>i.type===c).length})</button>)}</div> <div className="source-grid">{shown.map(i=><article className="card source-card" key={i.title}><div className="card-top"><span className="city">{i.type} · {i.area}</span><span className="value">{i.date}</span></div><h3>{i.title}</h3><p className="meta">{i.detail}</p><p className="note-preview">→ {i.action}</p><p className="meta">Source: {i.source}</p><a className="btn small primary" href={i.url} target="_blank" rel="noreferrer">Open bid page / Submit bid ↗</a>{job.login_required&&<span className="badge"> Login / registration required to submit</span>}{job.link_kind==='portal-search'&&<span className="badge"> Portal search: search {job.search_term}</span>}</article>)}</div></section>;} const DEFAULTS={q:'',city:'',trade:'',min_value:'',max_distance:500,closing_before:'',starred:false,hide_permit:false,sort:'closing'};
function App(){
const [jobs,setJobs]=useState([]),[total,setTotal]=useState(0),[cities,setCities]=useState([]);
const [facets,setFacets]=useState({cities:[],trades:[],audit:null,updated_at:null});
const [sel,setSel]=useState(null),[loading,setLoading]=useState(true),[visible,setVisible]=useState(PAGE);
const [error,setError]=useState(''),[busy,setBusy]=useState(''),[toast,setToast]=useState('');
const [tab,setTab]=useState('bids');const [f,setF]=useState(DEFAULTS);const [draft,setDraft]=useState(DEFAULTS);const listRef=useRef(null),toastTimer=useRef(null),reqRef=useRef(0);
const showToast=useCallback(msg=>{setToast(msg);clearTimeout(toastTimer.current);toastTimer.current=setTimeout(()=>setToast(''),3600);},[]);
const load=useCallback(async(force)=>{
const req=++reqRef.current;setLoading(true);
try{const [res,fac]=await Promise.all([fetchJobs(f,force),fetchFacets(force)]);
if(req!==reqRef.current)return;
setJobs(res.jobs||[]);setTotal(res.total??(res.jobs||[]).length);setCities(res.cities||[]);setFacets(fac);setError('');
}catch(e){if(req===reqRef.current)setError(e.message||'Could not load projects.');}
finally{if(req===reqRef.current)setLoading(false);}},[f]);
useEffect(()=>{const t=setTimeout(()=>load(false),f.q?120:0);return ()=>clearTimeout(t);},[load]);
useEffect(()=>{setVisible(PAGE);if(listRef.current)listRef.current.scrollTop=0;},[f]);
const set=(k,v)=>setDraft(prev=>({...prev,[k]:v}));const pending=JSON.stringify(draft)!==JSON.stringify(f);const applyNow=()=>{setF(draft);showToast('Filters applied');setTimeout(()=>{const el=document.querySelector('.toolbar');if(el)el.scrollIntoView({behavior:'smooth',block:'start'});},80);};
const hasFilters=JSON.stringify({...draft,sort:'closing'})!==JSON.stringify(DEFAULTS)||JSON.stringify({...f,sort:'closing'})!==JSON.stringify(DEFAULTS);
const clearFilters=()=>{setDraft(DEFAULTS);setF(DEFAULTS);showToast('Filters cleared');};
const watchingCount=useMemo(()=>jobs.filter(j=>j.star).length,[jobs]);
const persistMark=useCallback(job=>{try{const m=JSON.parse(localStorage.getItem('ccm-marks')||'{}');m[job.id]={star:!!job.star,note:job.note||''};localStorage.setItem('ccm-marks',JSON.stringify(m));}catch{}},[]);
const patchJob=useCallback((job,patch)=>{Object.assign(job,patch);persistMark(job);setJobs(prev=>[...prev]);setSel(prev=>prev&&prev.id===job.id?{...job}:prev);},[persistMark]);
const toggleStar=useCallback(job=>{patchJob(job,{star:!job.star});showToast(job.star?'★ Added to Watching':'Removed from Watching');},[patchJob,showToast]);
const saveNote=useCallback((job,note)=>patchJob(job,{note}),[patchJob]);
const refresh=async()=>{if(busy)return;setBusy('refresh');try{await load(true);showToast(IS_STATIC_HOST?'Checked for the latest published collection':'Data refreshed');}finally{setBusy('');}};
const collect=async()=>{if(busy)return;setBusy('collect');try{const r=await fetch('/api/collect',{method:'POST'});const x=await r.json().catch(()=>({}));if(!r.ok)throw new Error(x.detail||'Collection failed');showToast(x.message||'Collection finished');await load(true);}catch(e){showToast(e.message||'Collection failed');}finally{setBusy('');}};
const exportCsv=()=>{
if(!jobs.length){showToast('Nothing to export — clear the filters first');return;}
const esc=v=>'"'+String(v??'').replace(/"/g,'""')+'"';
const head=['Title','City','Distance (mi)','Project value (USD)','Bid closing','Walkthrough','Trades','Watching','Note','Official source'];
const lines=[head.join(',')].concat(jobs.map(j=>[j.title,j.city,j.distance_mi??'',j.value_max??'',fmtDate(j.closes_display||j.closing_display),fmtDate(j.walkthrough_display),(j.trades||[]).join('; '),j.star?'Yes':'',j.note||'',j.source_url||j.url||''].map(esc).join(',')));
const blob=new Blob(['\ufeff'+lines.join('\n')],{type:'text/csv;charset=utf-8'});
const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='loyalty-remodeling-bids-'+new Date().toISOString().slice(0,10)+'.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
showToast('Exported '+jobs.length+' project'+(jobs.length===1?'':'s')+' to CSV');};
const closesIn=days=>{const d=new Date();d.setDate(d.getDate()+days);set('closing_before',d.toISOString().slice(0,10));};
const audit=facets.audit;const[indexedTotal,setIndexedTotal]=useState(null);useEffect(()=>{fetch('data/projects.json').then(r=>r.json()).then(d=>setIndexedTotal((d.meta&&d.meta.total)||(d.projects&&d.projects.length)||null)).catch(()=>{});},[]);
const updated=facets.updated_at?fmtDate(String(facets.updated_at).slice(0,10)):null;
return <div className="shell">
<header className="top"><div className="brand"><div className="logo" aria-hidden="true">L</div><div><p className="eyebrow">Minneapolis · 100-mile radius</p><h1>Loyalty Remodeling</h1>
<p className="sub">Public Works Bid Board · Everything indexed in one search — bids, SAM.gov federal, planning, permits, storm, union{audit?' · '+audit.total+' indexed records in one unified search (public bids, planning/design/post-bid, permits, storm, union — deduped)'+' · value published for '+audit.fields.value_max+'/'+audit.total+' · walkthrough for '+audit.fields.walkthrough+' · award for '+audit.fields.award+' (the rest = not published by the source)':''}</p></div></div>
<div className="actions">
<span className="updated">{updated?'Updated on '+updated:'Updated with the latest collection'}</span>
<button type="button" className="btn" onClick={refresh} disabled={!!busy}>{busy==='refresh'?'Refreshing…':'↻ Refresh data'}</button>
{!IS_STATIC_HOST&&<button type="button" className="btn primary" onClick={collect} disabled={!!busy}>{busy==='collect'?'Collecting…':'Run collection'}</button>}

</div></header>
<nav className="chips" role="tablist" aria-label="Board sections" style={{margin:'14px 0'}}><button type="button" role="tab" aria-selected={tab==='bids'} className={'chip '+(tab==='bids'?'active':'')} style={{fontSize:'1rem',padding:'12px 20px',fontWeight:700}} onClick={()=>setTab('bids')}>📋 Bid Board</button><button type="button" role="tab" aria-selected={tab==='storms'} className={'chip '+(tab==='storms'?'active':'')} style={{fontSize:'1rem',padding:'12px 20px',fontWeight:700}} onClick={()=>setTab('storms')}>⛈ Storms</button></nav>{tab==='storms'&&<Storms/>}{tab==='bids'&&<>{IS_STATIC_HOST&&<p className="static-note">Everything in one place: public bids, planning/design/final-planning/post-bid, private commercial permits, storm hail/wind, roof/siding and union/DLI/PLA — deduped. Pick your filters, then tap the big Apply filters button. Watching and notes work in your browser. New projects appear when a new collection is published — Refresh data checks for it.</p>}
<section className="filters" aria-label="Filters">
<label className="field search"><span>Search</span><input type="search" value={draft.q} onChange={e=>set('q',e.target.value)} placeholder="Search everything: project, city, SAM.gov, hail, union…" aria-label="Search everything: project, city, address, source, stage, hail, union" onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();applyNow();}}}/></label>
<div className="field"><span>Residential</span><button type="button" className={'chip '+(draft.trade==='residential'?'active':'')} style={{fontSize:'1rem',padding:'10px 16px',fontWeight:700}} aria-pressed={draft.trade==='residential'} onClick={()=>{set('trade',draft.trade==='residential'?'':'residential');showToast(draft.trade==='residential'?'Residential cleared — tap Apply filters':'🏠 Residential selected — tap Apply filters');}}>🏠 Residential ({(facets.trades.find(c=>c.name==='residential')||{}).count||0})</button><button type="button" className={'chip '+(draft.trade==='sam.gov'?'active':'')} style={{fontSize:'1rem',padding:'10px 16px',fontWeight:700}} aria-pressed={draft.trade==='sam.gov'} onClick={()=>{set('trade',draft.trade==='sam.gov'?'':'sam.gov');showToast(draft.trade==='sam.gov'?'SAM.gov cleared — tap Apply filters':'🇺🇸 SAM.gov federal selected — tap Apply filters');}}>🇺🇸 SAM.gov federal ({(facets.trades.find(c=>c.name==='sam.gov')||{}).count||0})</button></div><div className="field"><span>Permit pulled / issued</span><button type="button" className={'chip '+(draft.hide_permit?'':'active')} style={{fontSize:'1rem',padding:'10px 16px',fontWeight:700}} aria-pressed={!draft.hide_permit} onClick={()=>{set('hide_permit',!draft.hide_permit);showToast(draft.hide_permit?'Permit pulled shown — tap Apply filters':'Permit pulled hidden — tap Apply filters');}}>{draft.hide_permit?'🚫 Permit pulled hidden':'✅ Permit pulled shown'} ({(facets.trades.find(c=>c.name==='permit')||{}).count||0})</button></div><label className="field"><span>City</span><select value={draft.city} onChange={e=>set('city',e.target.value)} aria-label="City"><option value="">All cities</option>{facets.cities.map(c=><option key={c.name} value={c.name}>{c.name} ({c.count})</option>)}</select></label>
<label className="field"><span>Type / stage / trade</span><select value={draft.trade} onChange={e=>set('trade',e.target.value)} aria-label="Trade"><option value="">All types / stages / trades</option>{facets.trades.map(c=><option key={c.name} value={c.name}>{c.name} ({c.count})</option>)}</select></label>
<div className="field value-field"><span>Value</span><div className="chips value-chips" role="group" aria-label="Minimum value">{[['','Any'],['published','Published'],['0-100000','Up to $100k'],['100000-200000','$100,001–$200k'],['200000-400000','$200,001–$400k'],['400000-600000','$400,001–$600k'],['600000-800000','$600,001–$800k'],['800000-1000000','$800,001–$1M'],['1000000+','$1,000,001+']].map(([v,label])=><button type="button" key={label} className={'chip '+(String(draft.min_value)===v?'active':'')} aria-pressed={String(draft.min_value)===v} onClick={()=>{set('min_value',v);showToast(v?'Selected '+label+' — tap Apply filters':'Value cleared — tap Apply filters');}}>{label}{facets.values&&facets.values[v]!=null?' ('+facets.values[v]+')':''}</button>)}</div></div>
<button type="button" className={'btn watch-toggle '+(draft.starred?'active':'')} aria-pressed={draft.starred} onClick={()=>set('starred',!draft.starred)}>{draft.starred?'★':'☆'} Watching</button>
<div className="field"><span>Distance ≤ <b>{draft.max_distance} mi</b></span><input type="range" min="10" max="500" step="5" value={draft.max_distance} onChange={e=>set('max_distance',+e.target.value)} aria-label="Maximum distance in miles"/>
<div className="chips">{[25,50,100,500].map(d=><button type="button" key={d} className={'chip '+(draft.max_distance===d?'active':'')} onClick={()=>set('max_distance',d)}>{d} mi</button>)}</div></div>
<div className="field"><span>Closes by</span><input type="date" value={draft.closing_before} onChange={e=>set('closing_before',e.target.value)} aria-label="Closes by date"/>
<div className="chips"><button type="button" className="chip" onClick={()=>closesIn(7)}>Next 7 days</button><button type="button" className="chip" onClick={()=>closesIn(30)}>Next 30 days</button>{draft.closing_before&&<button type="button" className="chip" onClick={()=>set('closing_before','')}>Clear date</button>}</div></div>
<label className="field"><span>Sort by</span><select value={draft.sort} onChange={e=>set('sort',e.target.value)} aria-label="Sort by"><option value="closing">Closing date ↑ (upcoming first)</option><option value="value_desc">Highest value</option><option value="value_asc">Lowest value</option><option value="distance">Nearest</option><option value="city">City A–Z</option></select></label>
</section>
<div className="toolbar" aria-live="polite"><span>{loading?'Loading projects…':'Showing '+Math.min(visible,total)+' of '+total.toLocaleString()+' indexed records'+(watchingCount?' · ★ '+watchingCount+' watching in view':'')}</span>
<span className="toolbar-btns"><button type="button" className="btn small primary" onClick={applyNow}>Apply filters</button><button type="button" className="btn small" onClick={clearFilters} disabled={!hasFilters&&draft.sort==='closing'}>Clear filters</button>
</span></div>
{error?<div className="error" role="alert"><p>{error}</p><button type="button" className="btn primary" onClick={()=>load(true)}>Retry</button></div>:
<main className="grid">
<MapView places={cities} onSelect={setSel} empty={!loading&&total===0}/>
<section className="list" ref={listRef} aria-label="Projects">
{loading&&!jobs.length?<Skeleton/>:total===0?<div className="empty"><h2>No projects match these filters</h2><p>Try a shorter search, a wider distance, or clear everything.</p><button type="button" className="btn primary" onClick={clearFilters}>Clear all filters</button></div>:
<>{jobs.slice(0,visible).map(j=><article className="card" key={j.id} tabIndex={0} role="button" aria-label={'Open details: '+j.title} onClick={()=>setSel(j)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setSel(j);}}}>
<div className="card-top"><span className="city">{j.star?'★ ':''}{j.city}{j.distance_mi!=null?' · ~'+j.distance_mi+' mi':''}</span>
<span className="card-right"><b className="value">{money(j.value_max)}</b>
<button type="button" className={'star-btn '+(j.star?'active':'')} aria-label={(j.star?'Remove from Watching: ':'Watch: ')+j.title} aria-pressed={!!j.star} onClick={e=>{e.stopPropagation();toggleStar(j);}}>{j.star?'★':'☆'}</button></span></div>
<h3>{j.title}</h3>{badge(j)}
<p className="meta">Closes: <b>{fmtDate(j.closes_display||j.closing_display)}</b> · Walkthrough: {fmtDate(j.walkthrough_display)==='Not published'?'—':fmtDate(j.walkthrough_display)}</p>
<div className="tags">{(j.trades||[]).slice(0,5).map(t=><button type="button" className="tag" key={t} onClick={e=>{e.stopPropagation();setDraft(prev=>({...prev,trade:t}));setF(prev=>({...prev,trade:t}));showToast('Filtered by trade: '+t);}}>{t}</button>)}</div>
{j.note&&<p className="note-preview">📝 {j.note}</p>}<div style={{marginTop:10}}><BidButton job={j} small/></div>
</article>)}
{visible<total&&<button type="button" className="btn show-more" onClick={()=>setVisible(v=>v+PAGE)}>Show more projects ({total-visible} remaining)</button>}
</>}
</section></main>}
{sel&&<Detail job={sel} onClose={()=>setSel(null)} onToggleStar={toggleStar} onSaveNote={saveNote}/>}
</>}<div className="apply-bar" role="region" aria-label="Apply filters"><span className="apply-status">{pending?'● Changes not applied yet':'✓ Filters applied'}</span><button type="button" className="btn apply-btn" onClick={applyNow}>Apply filters</button><button type="button" className="btn apply-clear" onClick={clearFilters}>Clear</button></div>{toast&&<div className="toast" role="status">{toast}</div>}
</div>;}
createRoot(document.getElementById('root')).render(<App/>);
