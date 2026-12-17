# Index public MN construction data into searchable project/record JSON.
# Public only: no applicant/owner/contractor names. Sources: existing jobs,
# SAM.gov, BidNet MN, Minneapolis/Saint Paul permits+planning ArcGIS,
# NOAA Storm Events, MN DLI lists, MN Trades PLA, official institution pages.
import csv, gzip, hashlib, html, io, json, re, sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlparse
from urllib.request import Request, urlopen
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
TODAY = date.today()
UA = {'User-Agent': 'LoyaltyRemodelingIndexer/1.0'}
ERRORS = []
CONSTRUCTION = re.compile('roof|siding|construction|renovation|remodel|building|facility|hvac|plumbing|electrical|concrete|masonry|window|flooring|demolition|addition|repair|capital|school|hospital|clinic|housing|apartment|development|site plan|architect|engineering|design|bridge|road|street|sewer|stormwater|library|warehouse|commercial', re.I)
LOGIN_DOMAINS = ('questcdn.com','bidnetdirect.com','demandstar.com','bonfirehub.com','ionwave.net','sam.gov','publicpurchase.com','bidsync.com','planetbids.com')
GENERIC = re.compile('^/?$|/(search|bids|solicitations|contracting|procurement|opportunities|open-bids)/?$|contracting-opportunities', re.I)
def fetch(url, timeout=45):
    with urlopen(Request(url, headers=UA), timeout=timeout) as r: return r.read()
def fetch_text(url, timeout=45): return fetch(url, timeout).decode('utf-8','replace')
def fetch_json(url, timeout=45): return json.loads(fetch_text(url, timeout))
def clean(v, limit=300):
    if v is None: return ''
    s = html.unescape(re.sub('<[^>]+>', ' ', str(v)))
    return re.sub('[ ]+', ' ', s.replace(chr(10),' ')).strip()[:limit]
def norm(s): return re.sub('[^a-z0-9]', '', str(s or '').lower())
def hid(*p): return hashlib.sha1('|'.join(str(x) for x in p).encode()).hexdigest()[:16]
def iso_date(v):
    if v in (None, '', 0): return None
    if isinstance(v, (int, float)):
        try: return datetime.fromtimestamp(v/1000 if v > 10000000000 else v, timezone.utc).date().isoformat()
        except Exception: return None
    s = str(v).strip()
    for fmt in ('%Y-%m-%d','%Y-%m-%dT%H:%M:%S','%m/%d/%Y','%m/%d/%y','%B %d, %Y'):
        try: return datetime.strptime(s[:19] if 'T' in s else s, fmt).date().isoformat()
        except Exception: pass
    m = re.search('20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]', s)
    return m.group(0) if m else None
def classify_type(text):
    t = str(text or '').lower()
    if 'hail' in t: return 'hail'
    if 'thunderstorm wind' in t: return 'wind'
    if 'siding' in t or 'stucco' in t: return 'siding'
    if 'roof' in t or 'shingle' in t: return 'roof'
    if 'prevailing wage' in t or 'project labor' in t or 'union' in t: return 'union'
    if re.search('commercial|office|retail|warehouse|industrial|apartment|hospital|school|university', t): return 'commercial'
    return 'general'
def stage_from_text(text, default='bidding'):
    t = str(text or '').lower()
    if re.search('award|post-bid|bid results|tabulation', t): return 'post-bid'
    if re.search('final planning|site plan|permit', t): return 'final-planning'
    if re.search('architect|engineering|design services|rfq|qualifications', t): return 'design'
    if re.search('planning|presolicitation|sources sought|development|master plan|capital plan', t): return 'planning'
    return default
def bid_meta(url, title=''):
    url = clean(url, 1000); host = urlparse(url).netloc.lower().replace('www.','')
    specific = bool(url) and not GENERIC.search(urlparse(url).path)
    if any(k in url for k in ('/posting/','/opp/','solicitation','event','project','bidid')): specific = True
    portal = host or 'Official source'
    for k, n in (('questcdn','QuestCDN'),('bidnetdirect','BidNet Direct'),('sam.gov','SAM.gov'),('demandstar','DemandStar'),('publicbidsearch','Public Bid Search'),('arcgis','ArcGIS Open Data'),('ncei.noaa','NOAA NCEI'),('dli.mn','MN DLI')):
        if k in host: portal = n
    return {'bid_url': url, 'source_url': url, 'portal': portal, 'link_kind': 'specific' if specific else 'portal-search', 'login_required': any(d in host for d in LOGIN_DOMAINS), 'search_term': '' if specific else clean(title, 140)}
def project(title, source, url, stage='bidding', city='', address='', date_=None, closing=None, value=None, detail='', lat=None, lng=None, sector='', typ=None):
    title = clean(title, 220)
    if len(title) < 4 or not url: return None
    p = {'id': hid(source, url, title), 'title': title, 'source': source, 'stage': stage, 'type': typ or classify_type(title+' '+detail), 'sector': sector, 'city': clean(city,80), 'address': clean(address,180), 'date': iso_date(date_), 'closing_date': iso_date(closing), 'value': value, 'detail': clean(detail,360), 'lat': lat, 'lng': lng}
    p.update(bid_meta(url, title)); return p
def dedupe(items):
    seen, out = set(), []
    for it in items:
        if not it: continue
        k1 = norm(it.get('bid_url')) if it.get('link_kind') == 'specific' else ''
        k2 = norm(it.get('title')) + norm(it.get('address') or it.get('city'))
        if (k1 and k1 in seen) or (k2 in seen and it.get('stage') != 'permit'): continue
        seen.add(k1); seen.add(k2); out.append(it)
    return out
def guard(name, fn):
    try:
        got = fn(); print(name, len(got)); return got
    except Exception as e:
        ERRORS.append(name + ': ' + type(e).__name__ + ': ' + str(e)); print('ERROR', name, e, file=sys.stderr); return []
def existing_jobs():
    raw = json.loads((DATA/'jobs.json').read_text())
    jobs = raw if isinstance(raw, list) else raw.get('jobs', [])
    projects, audit = [], []
    for j in jobs:
        url = j.get('source_url') or j.get('url') or j.get('bid_url') or ''
        meta = bid_meta(url, j.get('title',''))
        closing = iso_date(j.get('closing_date') or j.get('due_date'))
        stage = stage_from_text(j.get('title',''))
        if closing and closing < TODAY.isoformat() and stage == 'bidding': stage = 'post-bid'
        j.update({'bid_url': meta['bid_url'], 'link_kind': meta['link_kind'], 'login_required': meta['login_required'], 'portal': meta['portal'], 'search_term': meta['search_term'], 'stage': stage})
        audit.append({'id': j.get('id'), 'title': j.get('title'), 'county': j.get('county'), 'bid_url': meta['bid_url'], 'link_kind': meta['link_kind'], 'login_required': meta['login_required'], 'portal': meta['portal'], 'search_term': meta['search_term']})
        projects.append(project(j.get('title'), j.get('source_name') or j.get('source') or 'County / agency bids', url, stage=stage, city=j.get('county') or j.get('city') or '', closing=closing, date_=j.get('posted_date'), detail=j.get('description') or j.get('scope') or '', lat=j.get('lat'), lng=j.get('lng'), sector='public'))
    (DATA/'jobs.json').write_text(json.dumps(raw, indent=1))
    return [p for p in projects if p], audit, len(jobs)
def sam():
    out, seen = [], set()
    queries = ['Minnesota construction','Minnesota roofing','Minnesota renovation','Minnesota building repair','Camp Ripley construction','Minneapolis federal building','Minnesota HVAC','Fort Snelling construction']
    for q in queries:
        for page in range(3):
            url = 'https://sam.gov/api/prod/sgs/v1/search/?' + urlencode({'index':'opp','page':page,'sort':'-modifiedDate','size':100,'mode':'search','responseType':'json','q':q,'qMode':'ALL'})
            data = fetch_json(url)
            rows = data.get('_embedded', {}).get('results') or data.get('results') or []
            if not rows: break
            for raw in rows:
                r = raw.get('_source', raw); oid = r.get('_id') or raw.get('_id')
                if not oid or oid in seen or (r.get('responseDate') and str(r.get('responseDate'))[:10] < TODAY.isoformat()): continue
                title = clean(r.get('title')); blob = json.dumps(r)[:4000]
                if not CONSTRUCTION.search(title): continue
                if not re.search('Minnesota|Camp Ripley|Fort Snelling|Minneapolis|Saint Paul|Duluth|Rochester', blob): continue
                seen.add(oid)
                typ = clean((r.get('type') or {}).get('value') if isinstance(r.get('type'), dict) else r.get('type'))
                stage = 'planning' if re.search('presolicitation|sources sought|special notice', typ, re.I) else 'post-bid' if 'award' in typ.lower() else 'bidding'
                city = ''
                for org in r.get('organizationHierarchy') or []:
                    addr = (org or {}).get('address') or {}
                    if addr.get('state') == 'MN': city = addr.get('city','')
                out.append(project(title, 'SAM.gov (federal MN)', 'https://sam.gov/opp/' + str(oid) + '/view', stage=stage, city=city or 'Minnesota', closing=r.get('responseDate'), date_=r.get('publishDate') or r.get('modifiedDate'), detail=typ + '. Solicitation ' + clean(r.get('solicitationNumber')) + '. SAM.gov account required to submit.', sector='federal'))
    return [p for p in out if p][:220]
def bidnet():
    out = []
    for page in range(1, 13):
        url = 'https://www.bidnetdirect.com/minnesota?pageNumber=' + str(page)
        try: doc = fetch_text(url)
        except Exception: break
        found = 0
        for m in re.finditer('href="([^"]*/public/supplier/solicitations/[^"]+)"[^>]*>(.*?)</a>', doc, re.S|re.I):
            href, title = urljoin(url, html.unescape(m.group(1))), clean(m.group(2), 200)
            if len(title) < 8 or not CONSTRUCTION.search(title): continue
            near = clean(doc[m.end():m.end()+900], 500)
            dm = re.search('([0-9]{1,2}/[0-9]{1,2}/20[0-9][0-9])', near)
            out.append(project(title, 'BidNet Direct - Minnesota', href, stage=stage_from_text(title), city='Minnesota', closing=dm.group(1) if dm else None, detail='Public BidNet listing; vendor registration/login required to download documents and submit.', sector='public')); found += 1
        if found == 0 and page > 2: break
    return [p for p in out if p]
def arcgis_query(service, where, fields, order, count):
    url = service.rstrip('/') + '/query?' + urlencode({'where':where,'outFields':fields,'orderByFields':order,'resultRecordCount':count,'returnGeometry':'false','f':'json'})
    data = fetch_json(url, 60)
    if 'error' in data: raise RuntimeError(str(data['error'])[:200])
    return [f.get('attributes', {}) for f in data.get('features', [])]
def minneapolis_permits():
    svc = 'https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/CCS_Permits/FeatureServer/0'
    where = "(UPPER(comments) LIKE '%ROOF%' OR UPPER(comments) LIKE '%SIDING%' OR UPPER(workType) LIKE '%ROOF%' OR permit_Value >= 50000)"
    rows = arcgis_query(svc, where, 'Display,permitNumber,permitType,workType,comments,issueDate,Latitude,Longitude,permit_Value,status,occupancyType', 'issueDate DESC', 900)
    out = []
    for a in rows:
        desc = clean(a.get('comments'), 220) or clean(a.get('workType'))
        title = (desc or clean(a.get('permitType')) or 'Building permit') + ' - ' + clean(a.get('Display'))
        url = 'https://opendata.minneapolismn.gov/datasets/ccs-permits/explore?' + urlencode({'q': a.get('permitNumber') or ''})
        out.append(project(title, 'Minneapolis CCS Permits (open data)', url, stage='permit', city='Minneapolis', address=a.get('Display'), date_=a.get('issueDate'), value=a.get('permit_Value'), lat=a.get('Latitude'), lng=a.get('Longitude'), detail='Permit ' + clean(a.get('permitNumber')) + ' | ' + clean(a.get('permitType')) + ' | ' + clean(a.get('workType')) + ' | ' + clean(a.get('occupancyType')) + ' | status ' + clean(a.get('status')) + '. No applicant names indexed.', sector='private'))
    return [p for p in out if p]
def saint_paul_permits():
    svc = 'https://services1.arcgis.com/9meaaHE3uiba0zr8/arcgis/rest/services/New_Dwellings_-_Census_-_Approved_Building_Permits/FeatureServer/0'
    rows = arcgis_query(svc, '1=1', '*', 'ISSUEDATE DESC', 500)
    out = []
    for a in rows:
        desc = clean(a.get('FOLDERDESCRIPTION'), 220) or clean(a.get('WORK_TYPE'))
        title = (desc or 'Approved building permit') + ' - ' + clean(a.get('ADDRESS'))
        url = 'https://information.stpaul.gov/datasets/stpaul::approved-building-permits/explore?' + urlencode({'q': a.get('PERMITNUMBER') or ''})
        try: lat, lng = float(a.get('LATITUDE')), float(a.get('LONGITUDE'))
        except Exception: lat = lng = None
        out.append(project(title, 'Saint Paul Approved Building Permits (open data)', url, stage='permit', city='Saint Paul', address=a.get('ADDRESS'), date_=a.get('ISSUEDATE'), value=a.get('EST_VALUE_OF_WORK'), lat=lat, lng=lng, detail='Permit ' + clean(a.get('PERMITNUMBER')) + ' | ' + clean(a.get('FOLDER_TYPE')) + ' | ' + clean(a.get('SUB_TYPE')) + ' | ' + clean(a.get('WORK_TYPE')) + ' | Ward ' + clean(a.get('WARD')) + '. No contractor/owner names indexed.', sector='private'))
    return [p for p in out if p]
def hub_planning():
    out, used = [], set()
    searches = [('https://opendata.minneapolismn.gov','development Minneapolis','Minneapolis'),('https://opendata.minneapolismn.gov','planning commission Minneapolis','Minneapolis'),('https://information.stpaul.gov','site plan Saint Paul','Saint Paul'),('https://information.stpaul.gov','development Saint Paul','Saint Paul')]
    for base, q, city in searches:
        data = fetch_json(base + '/api/v3/search?' + urlencode({'q':q,'page[size]':10}))
        for item in data.get('data', []):
            at = item.get('attributes', {})
            svc, slug, name = at.get('url') or '', at.get('slug') or '', at.get('name') or ''
            if 'FeatureServer' not in svc or slug in used: continue
            if not re.search('develop|planning|site.plan|project', slug+' '+name, re.I): continue
            if re.search('permit|parcel|zoning|boundary|street|address', slug, re.I): continue
            used.add(slug)
            try: rows = arcgis_query(svc if re.search('/[0-9]+$', svc) else svc+'/0', '1=1', '*', '', 150)
            except Exception as e: ERRORS.append('hub '+slug+': '+str(e)); continue
            for a in rows:
                def pick(pat):
                    for k, v in a.items():
                        if re.search(pat, k, re.I) and v not in (None,'') and not re.search('owner|applicant|contact|email|phone', k, re.I): return v
                    return ''
                title = clean(pick('project.*name|name|title|description|address|location'), 180)
                if len(title) < 6: continue
                try: lat, lng = float(pick('^lat')), float(pick('^lon|^lng'))
                except Exception: lat = lng = None
                if lat is not None and abs(lat) > 90: lat = lng = None
                out.append(project(title+' ('+name+')', city+' planning open data', at.get('landingPage') or (base+'/datasets/'+slug), stage='planning', city=city, address=pick('address|location'), date_=pick('date|year'), lat=lat, lng=lng, detail='Planning/development dataset record from '+name+'; verify current status on the official dataset page.', sector='private'))
            if len(out) >= 300: return [p for p in out if p][:300]
    return [p for p in out if p][:300]
PAGES = [
 ('Minneapolis Planning Commission','https://www.minneapolismn.gov/government/meetings/planning-commission/','planning','Minneapolis'),
 ('Saint Paul Planning Commission','https://www.stpaul.gov/departments/planning-and-economic-development/planning/planning-commission','planning','Saint Paul'),
 ('University of Minnesota Capital Projects','https://cpm.umn.edu/','design','Minneapolis'),
 ('Minnesota State Procurement','https://www.minnstate.edu/system/finance/procurement/','bidding','Minnesota'),
 ('Minneapolis Public Schools Procurement','https://www.mpschools.org/departments/finance/procurement','bidding','Minneapolis'),
 ('Saint Paul Public Schools Procurement','https://www.spps.org/about/departments/business-office/procurement','bidding','Saint Paul'),
 ('Hennepin Healthcare Suppliers','https://www.hennepinhealthcare.org/about/suppliers/','bidding','Minneapolis')]
def official_pages():
    out = []
    for name, url, stage, city in PAGES:
        try: doc = fetch_text(url, 30)
        except Exception as e: ERRORS.append('page '+name+': '+str(e)); continue
        n = 0
        for m in re.finditer('href="([^"]+)"[^>]*>(.*?)</a>', doc, re.S|re.I):
            href, title = urljoin(url, html.unescape(m.group(1))), clean(m.group(2), 190)
            if len(title) < 14 or n >= 30: continue
            if not re.search('bid|rfp|rfq|project|construction|renovation|roof|agenda|development|capital|procurement|solicitation', title+' '+href, re.I): continue
            if re.search('privacy|accessibility|contact|login|facebook|twitter|instagram|youtube|translate|skip|downpayment|program|admission|tuition|calendar|directory|search', title, re.I): continue
            out.append(project(title, name, href, stage=stage_from_text(title, stage), city=city, detail='Official '+name+' page link; open for documents, deadlines and submission instructions.', sector='institutional')); n += 1
    return [p for p in out if p]
def noaa():
    out = []
    for year in (TODAY.year, TODAY.year-1):
        base = 'https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/'
        listing = fetch_text(base)
        fns = sorted(re.findall('href="(StormEvents_details-ftp_v1.0_d' + str(year) + '_c[0-9]+[.]csv[.]gz)"', listing), reverse=True)[:1]
        if not fns: continue
        text = gzip.decompress(fetch(urljoin(base, fns[0]), 120)).decode('utf-8', 'replace')
        pass  # monthly NOAA csv files concatenated; repeated headers filtered by STATE check
        for r in csv.DictReader(io.StringIO(text)):
            if (r.get('STATE') or '').strip().upper() != 'MINNESOTA' or r.get('EVENT_TYPE') not in ('Hail','Thunderstorm Wind'): continue
            ym, day = r.get('BEGIN_YEARMONTH',''), r.get('BEGIN_DAY','1')
            d = ym[:4]+'-'+ym[4:6]+'-'+format(int(day),'02d') if len(ym)==6 else None
            county = clean(r.get('CZ_NAME')).title(); mag = clean(r.get('MAGNITUDE'))
            unit = 'in hail' if r['EVENT_TYPE']=='Hail' else 'kt wind'
            try: lat, lng = float(r['BEGIN_LAT']), float(r['BEGIN_LON'])
            except Exception: lat = lng = None
            if lat == 0: lat = lng = None
            rec = {'id':'noaa-'+clean(r.get('EVENT_ID')),'board':'storm','title':r['EVENT_TYPE']+' - '+county+' County'+((' ('+mag+' '+unit+')') if mag else ''),'type':'hail' if r['EVENT_TYPE']=='Hail' else 'wind','stage':'storm','source':'NOAA NCEI Storm Events','city':county+' County','address':'','date':d,'closing_date':None,'value':None,'lat':lat,'lng':lng,'detail':('Damage property '+(clean(r.get('DAMAGE_PROPERTY')) or 'not reported')+'. '+clean(r.get('EVENT_NARRATIVE'),260)).strip()}
            rec.update(bid_meta('https://www.ncei.noaa.gov/access/storm-events-database/event?id='+clean(r.get('EVENT_ID')))); out.append(rec)
        if len(out) >= 400: break
    (ERRORS.append('noaa: no MN hail/wind rows parsed from monthly CSVs') if not out else None); out.sort(key=lambda x: x.get('date') or '', reverse=True)
    return out[:400]
def union_records():
    pages = [('MN DLI Prevailing Wage - Commercial Rates','https://www.dli.mn.gov/business/employment-practices/prevailing-wage-commercial-rates'),('MN DLI Prevailing Wage - Residential Rates','https://www.dli.mn.gov/business/employment-practices/prevailing-wage-residential-rates'),('MN DLI Prevailing Wage - Highway-Heavy Rates','https://www.dli.mn.gov/business/employment-practices/prevailing-wage-highway-and-heavy-rates'),('MN DLI Prevailing Wage','https://www.dli.mn.gov/business/employment-practices/prevailing-wage-highway-and-heavy-rates'),('MN Building and Construction Trades - Project Labor Agreements','https://mntrades.org/resources/project-labor-agreements/')]
    out = []
    for name, url in pages:
        rec = {'id':hid(name,url),'board':'union','title':name,'type':'union','stage':'union','source':name.split(' - ')[0],'city':'Minnesota','address':'','date':None,'closing_date':None,'value':None,'lat':None,'lng':None,'detail':'Official current list/page; open for county rates, classifications and PLA guidance.'}
        rec.update(bid_meta(url, name)); out.append(rec)
        try: doc = fetch_text(url, 30)
        except Exception as e: ERRORS.append('union '+name+': '+str(e)); continue
        n = 0
        for m in re.finditer('href="([^"]+)"[^>]*>(.*?)</a>', doc, re.S|re.I):
            href, title = urljoin(url, html.unescape(m.group(1))), clean(m.group(2), 180)
            if n >= 60 or len(title) < 5: continue
            if not (re.search('[.](pdf|xlsx|docx)', href, re.I) or re.search('county|rate|prevailing|project labor|agreement|classification|certified', title, re.I)): continue
            if re.search('privacy|accessibility|facebook|twitter|skip to', title, re.I): continue
            rec = {'id':hid(name,href,title),'board':'union','title':title+' - '+name,'type':'union','stage':'union','source':name.split(' - ')[0],'city':'Minnesota','address':'','date':None,'closing_date':None,'value':None,'lat':None,'lng':None,'detail':'Official DLI/PLA list document or rate page.'}
            rec.update(bid_meta(href, title)); out.append(rec); n += 1
    return dedupe(out)
def main():
    DATA.mkdir(exist_ok=True)
    existing, audit, n_jobs = existing_jobs()
    projects = list(existing)
    projects += guard('sam', sam); projects += guard('bidnet', bidnet)
    mpls = guard('minneapolis_permits', minneapolis_permits); projects += mpls
    stp = guard('saint_paul_permits', saint_paul_permits); projects += stp
    projects += guard('hub_planning', hub_planning); projects += guard('official_pages', official_pages)
    projects = dedupe(projects)
    order = {'planning':0,'design':1,'final-planning':2,'bidding':3,'permit':4,'post-bid':5}
    projects.sort(key=lambda p: (order.get(p['stage'],9), p.get('closing_date') or p.get('date') or '9999'))
    storm = guard('noaa', noaa)
    permit_records = []
    for p in mpls + stp:
        if p['type'] in ('roof','siding'):
            r = dict(p); r['board'] = 'storm'; permit_records.append(r)
    union = guard('union', union_records)
    records = dedupe(storm + permit_records + union)
    meta = {'generated_at': datetime.now(timezone.utc).isoformat(), 'errors': ERRORS, 'note': 'Public data only. Permit applicant/owner/contractor names are not indexed. DemandStar public pages redirect to login, so no DemandStar records are invented; QuestCDN postings are in existing jobs via collector groups.'}
    pcounts = {'total':len(projects),'existing_jobs':n_jobs,'by_stage':dict(Counter(p['stage'] for p in projects)),'by_source':dict(Counter(p['source'] for p in projects)),'by_type':dict(Counter(p['type'] for p in projects))}
    (DATA/'projects.json').write_text(json.dumps(dict(meta, counts=pcounts, projects=projects), indent=1))
    (DATA/'records.json').write_text(json.dumps(dict(meta, counts={'total':len(records),'by_board':dict(Counter(r.get('board') for r in records)),'by_type':dict(Counter(r['type'] for r in records))}, records=records), indent=1))
    acounts = {'total':len(audit),'specific':sum(a['link_kind']=='specific' for a in audit),'portal_search':sum(a['link_kind']!='specific' for a in audit),'login_required':sum(bool(a['login_required']) for a in audit),'by_portal':dict(Counter(a['portal'] for a in audit))}
    (DATA/'bid_link_audit.json').write_text(json.dumps(dict(meta, counts=acounts, jobs=audit), indent=1))
    print(json.dumps({'projects':pcounts,'records':len(records),'audit':acounts,'errors':ERRORS}, indent=1))
if __name__ == '__main__': main()
