import React,{useEffect,useState} from 'react';
// Prospects live in the Cloudflare Worker+KV endpoint (monitors POST new
// non-cleaning leads there, authenticated); data/prospects.json is fallback.
// This tab fetches it (no-store) and re-checks every 5 minutes, so a newly
// published prospect appears without a rebuild or a manual refresh.
export function Prospects({kind}){
const [doc,setDoc]=useState(null);const [err,setErr]=useState(false);const [cat,setCat]=useState('All');
useEffect(()=>{let dead=false;const load=async()=>{for(const p of ['https://loyalty-prospects.loyalty-remodeling.workers.dev/prospects','data/prospects.json','./data/prospects.json']){try{const r=await fetch(p+'?v='+Date.now(),{cache:'no-store'});if(r.ok){const d=await r.json();if(!dead){setDoc(d);setErr(false);}return;}}catch{}}if(!dead)setErr(true);};
load();const t=setInterval(load,5*60*1000);return()=>{dead=true;clearInterval(t);};},[]);
const items=(doc&&doc[kind])||[];
const cats=['All',...new Set(items.map(i=>i.trade))];
const shown=cat==='All'?items:items.filter(i=>i.trade===cat);
const title=kind==='nextdoor'?'Nextdoor Prospect':'Facebook Prospect';
const updated=doc&&doc.generated_at?new Date(doc.generated_at).toLocaleString('en-US',{month:'numeric',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit'}):null;
return <section className="source-board" id={kind+'-prospect'}><div className="source-head"><div>
<p className="eyebrow">{kind==='nextdoor'?'Nextdoor · homeowner requests':'Facebook · homeowner requests'} · Twin Cities</p>
<h2>{title}</h2>
<p className="source-note">Real homeowner requests collected from {kind==='nextdoor'?'Nextdoor':'Facebook'} groups and search. Location is labeled exactly as published — city not stated means the post did not say. Budgets marked "Est." are estimates, not published prices. Open the original post to contact the homeowner.{updated?' Data updated '+updated+'.':''}</p>
</div></div>
{!doc&&!err&&<p className="source-note">Loading prospects…</p>}
{err&&<p className="source-note">Prospects data could not be loaded right now. It retries automatically every 5 minutes.</p>}
{doc&&items.length===0&&<p className="source-note">No current {title} requests published. New homeowner requests appear here automatically when collected.</p>}
{items.length>0&&<><div className="chips source-filters" role="group" aria-label={title+' filters'}>{cats.map(c=><button type="button" key={c} className={'chip '+(cat===c?'active':'')} aria-pressed={cat===c} onClick={()=>setCat(c)}>{c} ({c==='All'?items.length:items.filter(i=>i.trade===c).length})</button>)}</div>
<div className="source-grid">{shown.map(i=><article className="card source-card" key={i.url}><div className="card-top"><span className="city">{i.trade} · {i.area}</span><span className="value">{i.date}</span></div><h3>{i.name}</h3><p className="meta">{i.detail}</p><p className="note-preview">→ {i.budget}</p><p className="meta">Source: {i.source}</p><a className="btn small primary" href={i.url} target="_blank" rel="noreferrer">Open original post ↗</a></article>)}</div></>}
</section>;}
