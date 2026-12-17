import React, {useEffect, useMemo, useState} from 'react';
const STAGES = [['all','All stages'],['planning','Planning'],['design','Design'],['final-planning','Final planning'],['bidding','Bidding'],['permit','Permit / post-bid'],['post-bid','Post-bid']];
const TYPES = ['all','roof','siding','hail','wind','union','commercial','general'];
const stageLabel = s => (STAGES.find(x=>x[0]===s)||[])[1] || s || '';
const money = v => v ? '$'+Number(v).toLocaleString('en-US') : '';
const CSS = `.ix{margin:28px 0}.ix h2{margin:0 0 6px}.ix .sub{opacity:.8;margin:0 0 14px}.ixbar{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}.ixbar input,.ixbar select{padding:10px 12px;border-radius:10px;border:1px solid #cbd5e1;min-width:180px}.ixchip{padding:8px 12px;border-radius:999px;border:1px solid #cbd5e1;background:#fff;cursor:pointer}.ixchip.on{background:#0f4c81;color:#fff;border-color:#0f4c81}.ixgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px;margin-top:14px}.ixcard{border:1px solid #e2e8f0;border-radius:14px;padding:14px;background:#fff}.ixcard h3{margin:6px 0;font-size:17px;line-height:1.3}.ixmeta{font-size:13px;opacity:.85;line-height:1.5}.ixbadge{display:inline-block;padding:3px 8px;border-radius:999px;background:#e0f2fe;font-size:12px;margin-right:6px}.ixbadge.warn{background:#fef3c7}.ixbadge.stage{background:#dcfce7}.ixbtn{display:inline-block;margin-top:10px;padding:10px 14px;border-radius:10px;background:#0f4c81;color:#fff;text-decoration:none;font-weight:700}.ixmap{width:100%;height:420px;border:1px solid #e2e8f0;border-radius:14px;background:#f0f9ff}`;
export function BidButton({job, item, small}){
  const it = item || job || {};
  const url = it.bid_url || it.source_url || it.source || '';
  if(!url) return <span className="ixbadge warn">No bid link in source data</span>;
  const login = it.login_required;
  const portalSearch = it.link_kind && it.link_kind !== 'specific';
  const label = (it.stage==='permit'||it.stage==='post-bid') ? 'Open official bid / record page' : 'Open bid page / Submit bid';
  return <span onClick={e=>e.stopPropagation()}>
    <a className={small?'ixbtn':'btn primary'} style={small?{padding:'8px 12px'}:{}} href={url} target="_blank" rel="noreferrer">{label} ↗</a>
    <span className={'ixbadge '+(login?'warn':'')} style={{marginLeft:8}}>{login?'Login / registration required to submit':'Public page — check submission instructions'}</span>
    {portalSearch && <span className="ixbadge warn" style={{marginLeft:6}}>Portal search: search “{it.search_term||it.title}”</span>}
  </span>;
}
function useJson(path){
  const [data,setData]=useState(null); const [err,setErr]=useState('');
  useEffect(()=>{fetch(path).then(r=>{if(!r.ok)throw new Error(r.status);return r.json()}).then(setData).catch(e=>setErr(String(e)))},[path]);
  return [data,err];
}
function ScatterMap({items}){
  const pts = items.filter(i=>i.lat&&i.lng&&Math.abs(i.lat)<90);
  if(!pts.length) return <p className="ixmeta">No mapped coordinates in this filtered set; use the list (city/address shown on each card).</p>;
  const lats=pts.map(p=>p.lat), lngs=pts.map(p=>p.lng);
  const minLat=Math.min(...lats),maxLat=Math.max(...lats),minLng=Math.min(...lngs),maxLng=Math.max(...lngs);
  const X=v=>40+(v-minLng)/((maxLng-minLng)||1)*920, Y=v=>380-(v-minLat)/((maxLat-minLat)||1)*340;
  const color=t=>({roof:'#b45309',siding:'#7c3aed',hail:'#0284c7',wind:'#0f766e',union:'#be185d',commercial:'#0f4c81'}[t]||'#334155');
  return <svg className="ixmap" viewBox="0 0 1000 420" role="img" aria-label="Map of filtered records">
    <text x="40" y="28" fontSize="16" fill="#334155">Map — {pts.length} located records (hover a dot; list below has address/city)</text>
    {pts.slice(0,800).map(p=><circle key={p.id} cx={X(p.lng)} cy={Y(p.lat)} r="5" fill={color(p.type)} opacity="0.75"><title>{p.title} — {p.address||p.city} — {p.date||''}</title></circle>)}
  </svg>;
}
function Board({title, sub, items, counts, showStages}){
  const [q,setQ]=useState(''); const [stage,setStage]=useState('all'); const [type,setType]=useState('all');
  const [source,setSource]=useState('all'); const [city,setCity]=useState('all'); const [view,setView]=useState('list'); const [limit,setLimit]=useState(120);
  const sources=useMemo(()=>['all',...new Set(items.map(i=>i.source).filter(Boolean))].sort(),[items]);
  const cities=useMemo(()=>['all',...new Set(items.map(i=>i.city).filter(Boolean))].sort().slice(0,200),[items]);
  const filtered=useMemo(()=>items.filter(i=>{
    if(showStages&&stage!=='all'&&i.stage!==stage)return false;
    if(type!=='all'&&i.type!==type)return false;
    if(source!=='all'&&i.source!==source)return false;
    if(city!=='all'&&i.city!==city)return false;
    if(q){const hay=(i.title+' '+i.source+' '+i.city+' '+i.address+' '+i.detail+' '+i.type+' '+i.stage).toLowerCase(); if(!q.toLowerCase().split(/\s+/).every(w=>hay.includes(w)))return false;}
    return true;
  }),[items,q,stage,type,source,city,showStages]);
  return <section className="ix"><style>{CSS}</style><h2>{title}</h2><p className="sub">{sub}</p>
    {counts&&<p className="ixmeta"><strong>{counts.total}</strong> indexed{counts.by_stage?' · '+Object.entries(counts.by_stage).map(([k,v])=>stageLabel(k)+': '+v).join(' · '):''}{counts.by_type?' · '+Object.entries(counts.by_type).map(([k,v])=>k+': '+v).join(' · '):''}</p>}
    <div className="ixbar"><input aria-label="Search indexed records" placeholder="Search title, address, city, source, roof, hail…" value={q} onChange={e=>{setQ(e.target.value);setLimit(120)}}/>
      <select aria-label="Source" value={source} onChange={e=>setSource(e.target.value)}>{sources.map(s=><option key={s} value={s}>{s==='all'?'All sources':s}</option>)}</select>
      <select aria-label="City" value={city} onChange={e=>setCity(e.target.value)}>{cities.map(s=><option key={s} value={s}>{s==='all'?'All cities / counties':s}</option>)}</select>
      <button className={'ixchip '+(view==='list'?'on':'')} onClick={()=>setView('list')}>List</button>
      <button className={'ixchip '+(view==='map'?'on':'')} onClick={()=>setView('map')}>Map + list</button></div>
    {showStages&&<div className="ixbar">{STAGES.map(([k,label])=><button key={k} className={'ixchip '+(stage===k?'on':'')} onClick={()=>setStage(k)}>{label}{counts&&counts.by_stage&&counts.by_stage[k]?' ('+counts.by_stage[k]+')':''}</button>)}</div>}
    <div className="ixbar">{TYPES.map(t=><button key={t} className={'ixchip '+(type===t?'on':'')} onClick={()=>setType(t)}>{t==='all'?'All types':t}</button>)}</div>
    <p className="ixmeta">{filtered.length} matching records</p>
    {view==='map'&&<ScatterMap items={filtered}/>}
    <div className="ixgrid">{filtered.slice(0,limit).map(i=><article className="ixcard" key={i.id}>
      <span className="ixbadge stage">{stageLabel(i.stage)||i.board}</span><span className="ixbadge">{i.type}</span>{i.sector&&<span className="ixbadge">{i.sector}</span>}
      <h3>{i.title}</h3>
      <div className="ixmeta">{i.address&&<div>📍 {i.address}{i.city?', '+i.city:''}</div>}{!i.address&&i.city&&<div>📍 {i.city}</div>}
      {i.date&&<div>Date: {i.date}</div>}{i.closing_date&&<div>Closing: {i.closing_date}</div>}{i.value&&<div>Value: {money(i.value)}</div>}
      <div>Source: {i.source}{i.portal?' · '+i.portal:''}</div>{i.detail&&<div>{i.detail}</div>}</div>
      <BidButton item={i} small/>
      {i.lat&&i.lng&&<div className="ixmeta" style={{marginTop:8}}><a href={'https://www.openstreetmap.org/?mlat='+i.lat+'&mlon='+i.lng+'#map=14/'+i.lat+'/'+i.lng} target="_blank" rel="noreferrer">Open map location ↗</a></div>}
    </article>)}</div>
    {filtered.length>limit&&<button className="ixchip" style={{marginTop:14}} onClick={()=>setLimit(limit+120)}>Show more ({filtered.length-limit} remaining)</button>}
  </section>;
}
export function ProjectsBoard(){
  const [data,err]=useJson('data/projects.json');
  if(err) return <section className="ix"><style>{CSS}</style><h2>Projects by stage</h2><p className="sub">Indexed projects file not published yet ({err}). Run the rebuild workflow.</p></section>;
  if(!data) return <section className="ix"><style>{CSS}</style><h2>Projects by stage</h2><p className="sub">Loading indexed projects…</p></section>;
  return <Board title="Projects by stage — planning to post-bid" sub={"ConstructConnect-style coverage from public sources only: planning/design, bidding (SAM.gov, BidNet, Quest/county jobs), private commercial permits and post-bid. Deduped; every card links to the bid or official record page. Generated "+(data.generated_at||'')} items={data.projects||[]} counts={data.counts} showStages/>;
}
export function RecordsBoard({kind}){
  const [data,err]=useJson('data/records.json');
  const isStorm = kind==='storm';
  const title = isStorm ? 'Storm, roof & siding records' : 'Union / DLI / PLA records';
  if(err) return <section className="ix"><style>{CSS}</style><h2>{title}</h2><p className="sub">Indexed records file not published yet ({err}). Run the rebuild workflow.</p></section>;
  if(!data) return <section className="ix"><style>{CSS}</style><h2>{title}</h2><p className="sub">Loading indexed records…</p></section>;
  const items=(data.records||[]).filter(r=>r.board===kind);
  const counts={total:items.length,by_type:items.reduce((a,r)=>(a[r.type]=(a[r.type]||0)+1,a),{})};
  return <Board title={title} sub={isStorm?'Searchable NOAA hail/wind events plus Minneapolis/Saint Paul roof & siding permits — official source, date, city/address and map where available. No applicant names.':'Searchable MN DLI prevailing-wage lists and MN Trades PLA pages/documents — official source links. No private data.'} items={items} counts={counts}/>; 
}
