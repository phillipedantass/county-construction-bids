#!/usr/bin/env python3
"""Fast stdlib backend: SQLite + JSON API + serves frontend/dist. No deps.

POST /api/collect runs the REAL collector (backend/collector.py): fetches
public portals, parses, dedupes and merges into SQLite, preserving user
stars/notes (user_marks, keyed by job identity). Returns a per-source report
(new/updated/errors). It no longer just re-reads the local TXT.
"""
import json, os, re, sqlite3, mimetypes, threading, gzip, hashlib
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
from pathlib import Path
from parser import parse_txt, parse_date, validate_jobs
from coords import MINNEAPOLIS, resolve
from collector import SOURCES, atomic_write_json, collect, merge, identity, haversine_mi

ROOT = Path(__file__).resolve().parent.parent
TXT = Path(os.environ.get('JOBS_TXT', ROOT/'data'/'jobs.txt'))
if not TXT.is_file():
    TXT = ROOT.parent/'jobs.txt'
DB = ROOT/'data'/'jobs.db'; DIST = ROOT/'frontend'/'dist'
LOCK = threading.Lock(); LAST_REPORT = None; VERSION = 1; _MARKS = None; _FACETS = None

def enrich(j):
    from parser import normalize_job, valid_coord
    j = normalize_job(j)
    if valid_coord(j.get('lat'), j.get('lng')) is None:
        c = resolve(j.get('city'))
        if c: j['lat'], j['lng'] = c
    if j.get('distance_mi') is None and j.get('lat') is not None:
        j['distance_mi'] = haversine_mi(*MINNEAPOLIS, j['lat'], j['lng'])
    j.setdefault('identity', identity(j))
    return j

def db():
    DB.parent.mkdir(exist_ok=True); con = sqlite3.connect(DB)
    con.execute('CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, identity TEXT UNIQUE, city TEXT, title TEXT, closing_date TEXT, value_max REAL, distance_mi REAL, payload TEXT)')
    con.execute('CREATE TABLE IF NOT EXISTS user_marks(identity TEXT PRIMARY KEY, star INTEGER DEFAULT 0, note TEXT DEFAULT "")')
    con.execute('CREATE TABLE IF NOT EXISTS collect_reports(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, report TEXT)')
    for ix in ('CREATE INDEX IF NOT EXISTS ix_jobs_city ON jobs(city)',
               'CREATE INDEX IF NOT EXISTS ix_jobs_closing ON jobs(closing_date)',
               'CREATE INDEX IF NOT EXISTS ix_jobs_value ON jobs(value_max)',
               'CREATE INDEX IF NOT EXISTS ix_jobs_distance ON jobs(distance_mi)'):
        con.execute(ix)
    con.execute('PRAGMA journal_mode=WAL'); con.execute('PRAGMA synchronous=NORMAL')
    con.execute('PRAGMA cache_size=-8000'); con.execute('PRAGMA temp_store=MEMORY')
    return con

def save(jobs):
    con = db()
    con.execute('DELETE FROM jobs')
    con.executemany('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)',
        [(j['id'], j['identity'], j['city'], j['title'], j.get('closing_date'),
          j.get('value_max'), j.get('distance_mi'), json.dumps(j, ensure_ascii=False)) for j in jobs])
    con.commit(); con.close()
    atomic_write_json(ROOT/'data'/'jobs.json', jobs)  # crash-safe, no torn file

_JSON_CACHE = {'mtime_ns': None, 'jobs': None}
def _seed_json():
    path = ROOT/'data'/'jobs.json'
    if not path.is_file(): return None
    mtime = path.stat().st_mtime_ns
    if _JSON_CACHE['mtime_ns'] != mtime:  # invalidate automatically on change
        try: _JSON_CACHE['jobs'] = json.loads(path.read_text(encoding='utf-8'))
        except Exception: _JSON_CACHE['jobs'] = None
        _JSON_CACHE['mtime_ns'] = mtime
    return _JSON_CACHE['jobs']

def load_jobs():
    con = db()
    rows = con.execute('SELECT payload FROM jobs ORDER BY id').fetchall(); con.close()
    if rows:
        return [enrich(json.loads(r[0])) for r in rows]
    # Prefer the larger seed so a collected base (jobs.json, 217) is never
    # shadowed by the older TXT seed (210) when jobs.db is absent (fresh zip).
    seeds = []
    seed = _seed_json()
    if seed: seeds.append(seed)
    if TXT.is_file(): seeds.append(parse_txt(TXT))
    jobs = [enrich(j) for j in max(seeds, key=len)] if seeds else []
    save(jobs); return jobs

def marks():
    global _MARKS
    if _MARKS is None:
        con = db(); rows = con.execute('SELECT identity,star,note FROM user_marks').fetchall(); con.close()
        _MARKS = {r[0]: {'star': bool(r[1]), 'note': r[2]} for r in rows}
    return _MARKS

SLIM = ('id','city','title','closing','walkthrough','value_max','trades','distance_mi','lat','lng','star','note')
def slim(j): return {k: j.get(k) for k in SLIM}

JOBS = load_jobs()

def with_marks(jobs):
    m = marks()
    return [{**j, 'star': m.get(j['identity'], {}).get('star', False),
             'note': m.get(j['identity'], {}).get('note', '')} for j in jobs]

class BadQuery(ValueError): pass

def _num(q, key, lo=None, hi=None):
    raw = q.get(key, [None])[0]
    if raw in (None, ''): return None
    try: value = float(raw)
    except (TypeError, ValueError): raise BadQuery(f"{key} deve ser numero")
    if value != value or value in (float('inf'), float('-inf')): raise BadQuery(f"{key} invalido")
    if lo is not None and value < lo: raise BadQuery(f"{key} abaixo do minimo {lo}")
    if hi is not None and value > hi: raise BadQuery(f"{key} acima do maximo {hi}")
    return value

def _int(q, key, default, lo, hi):
    raw = q.get(key, [None])[0]
    if raw in (None, ''): return default
    try: value = int(raw)
    except (TypeError, ValueError): raise BadQuery(f"{key} deve ser inteiro")
    if not lo <= value <= hi: raise BadQuery(f"{key} fora de {lo}..{hi}")
    return value

def _date(q, key):
    raw = q.get(key, [None])[0]
    if raw in (None, ''): return None
    iso = parse_date(raw)
    if not iso: raise BadQuery(f"{key} deve ser data valida (YYYY-MM-DD)")
    return iso

SORTS = ('closing','value_desc','distance','city')
def filtered(q):
    out = with_marks(JOBS)
    def one(k):
        v = q.get(k, [None])[0]
        return v[:200] if isinstance(v, str) else v
    if one('q'):
        needle = one('q').lower()
        out = [j for j in out if needle in ((j.get('title') or '')+' '+(j.get('city') or '')+' '+' '.join(j.get('trades') or [])).lower()]
    if one('city'): out = [j for j in out if j.get('city') == one('city')]
    if one('trade'):
        needle = one('trade').lower()
        out = [j for j in out if any(needle in t.lower() for t in (j.get('trades') or []))]
    min_v, max_v = _num(q,'min_value',0), _num(q,'max_value',0)
    if min_v is not None: out = [j for j in out if (j.get('value_max') or 0) >= min_v]
    if max_v is not None: out = [j for j in out if j.get('value_max') is not None and j['value_max'] <= max_v]
    before, after = _date(q,'closing_before'), _date(q,'closing_after')
    if before: out = [j for j in out if j.get('closing_date') and j['closing_date'] <= before]
    if after: out = [j for j in out if j.get('closing_date') and j['closing_date'] >= after]
    max_d = _num(q,'max_distance',0,1000)
    if max_d is not None: out = [j for j in out if j.get('distance_mi') is not None and j['distance_mi'] <= max_d]
    if one('starred') in ('1','true','yes'): out = [j for j in out if j['star']]
    sort = one('sort') or 'closing'
    if sort not in SORTS: raise BadQuery(f"sort deve ser um de {SORTS}")
    key = {'closing': lambda j: j.get('closing_date') or '9999',
           'value_desc': lambda j: -(j.get('value_max') or 0),
           'distance': lambda j: j['distance_mi'] if j.get('distance_mi') is not None else 999,
           'city': lambda j: j.get('city') or ''}[sort]
    return sorted(out, key=key)

def audit():
    """Real counts behind every filter/field - hollow functions get labelled."""
    n = len(JOBS)
    def cnt(f): return sum(1 for j in JOBS if j.get(f) not in (None, '', []))
    return {'total': n, 'fields': {f: cnt(f) for f in
            ('city','closing_date','value_max','distance_mi','walkthrough','bid_date','award','source','lat')},
            'filters': {
              'min_value_100k': sum(1 for j in JOBS if (j['value_max'] or 0) >= 100000),
              'min_value_1m': sum(1 for j in JOBS if (j['value_max'] or 0) >= 1_000_000),
              'min_value_10m': sum(1 for j in JOBS if (j['value_max'] or 0) >= 10_000_000),
              'distance_25mi': sum(1 for j in JOBS if j['distance_mi'] is not None and j['distance_mi'] <= 25),
              'distance_50mi': sum(1 for j in JOBS if j['distance_mi'] is not None and j['distance_mi'] <= 50),
              'distance_100mi': sum(1 for j in JOBS if j['distance_mi'] is not None and j['distance_mi'] <= 100),
              'closing_by_2027_01_31': sum(1 for j in JOBS if j['closing_date'] and j['closing_date'] <= '2027-01-31'),
              'starred': sum(1 for v in marks().values() if v['star'])}}

def run_collect():
    global JOBS, LAST_REPORT, VERSION, _FACETS
    with LOCK:
        known = set()
        for j in JOBS:
            known.update(re.findall(r'QuestCDN (\d{7,})', j['title']))
            known.update(re.findall(r'posting/(\d+)', j.get('source') or ''))
        incoming, report = collect(known_quest_ids=sorted(known))
        JOBS, stats = merge([dict(j) for j in JOBS], incoming)
        JOBS = [enrich(j) for j in JOBS]; save(JOBS); VERSION += 1; _FACETS = None
        from datetime import datetime, timezone
        LAST_REPORT = {'at': datetime.now(timezone.utc).isoformat(), 'total': len(JOBS),
                       **stats, 'sources': report}
        con = db(); con.execute('INSERT INTO collect_reports(at,report) VALUES(?,?)',
                                (LAST_REPORT['at'], json.dumps(LAST_REPORT, ensure_ascii=False)))
        con.commit(); con.close()
        return LAST_REPORT

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_bytes(self, b, ctype, code=200, cache='no-cache'):
        etag = '"' + hashlib.sha1(b).hexdigest()[:20] + '"'
        if self.headers.get('If-None-Match') == etag and code == 200:
            self.send_response(304); self.send_header('ETag', etag)
            self.send_header('Cache-Control', cache); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); return
        gz = 'gzip' in (self.headers.get('Accept-Encoding') or '') and len(b) > 1024
        if gz: b = gzip.compress(b, 6)
        self.send_response(code); self.send_header('Content-Type', ctype)
        self.send_header('ETag', etag); self.send_header('Cache-Control', cache)
        self.send_header('Vary', 'Accept-Encoding'); self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        if gz: self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', len(b)); self.end_headers(); self.wfile.write(b)
    def send_json(self, obj, code=200):
        # Short private cache + ETag revalidation: repeat filter = 304/instant,
        # collect/mark bump VERSION so stale data never survives a change.
        cache = 'private, max-age=30, stale-while-revalidate=120' if code == 200 else 'no-store'
        self.send_bytes(json.dumps(obj, ensure_ascii=False, separators=(',',':')).encode(),
                        'application/json; charset=utf-8', code, cache)
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path == '/api/health': return self.send_json({'ok': True, 'jobs': len(JOBS)})
        if u.path == '/api/jobs':
            try:
                r = filtered(q)
                limit = _int(q, 'limit', 0, 0, 500); offset = _int(q, 'offset', 0, 0, 100000)
            except BadQuery as e:
                return self.send_json({'codigo':'QUERY_INVALIDA','mensagem':str(e),'acao':'corrija os parametros'}, 400)
            page = r[offset:offset+limit] if limit else r[offset:]
            from collections import Counter
            first = {}
            for j in r: first.setdefault(j.get('city'), j)
            cities = [{'city':c,'count':n,'lat':first[c].get('lat'),'lng':first[c].get('lng'),
                       'first_id':first[c]['id']}
                      for c,n in Counter(j.get('city') for j in r).most_common()]
            return self.send_json({'total': len(r), 'jobs': [slim(j) for j in page],
              'cities': cities, 'offset': offset, 'limit': limit, 'version': VERSION,
              'center': MINNEAPOLIS, 'radius_mi': 100})
        if u.path.startswith('/api/jobs/'):
            raw_id = u.path.rsplit('/', 1)[1]
            if not raw_id.isdigit(): return self.send_json({'codigo':'ID_INVALIDO','mensagem':'id deve ser inteiro','acao':'use /api/jobs/{id numerico}'}, 400)
            j = next((x for x in with_marks(JOBS) if x['id'] == int(raw_id)), None)
            return self.send_json(j or {'error': 'not found'}, 200 if j else 404)
        if u.path == '/api/facets':
            global _FACETS
            if _FACETS is None:
                from collections import Counter
                _FACETS = {'cities': sorted(Counter(j['city'] for j in JOBS).items()),
                  'trades': Counter(t for j in JOBS for t in j['trades']).most_common(60),
                  'sources': SOURCES, 'audit': audit(), 'version': VERSION}
            return self.send_json(_FACETS)
        if u.path == '/api/audit': return self.send_json(audit())
        if u.path == '/api/collect/report':
            if LAST_REPORT: return self.send_json(LAST_REPORT)
            con = db(); row = con.execute('SELECT report FROM collect_reports ORDER BY id DESC LIMIT 1').fetchone(); con.close()
            return self.send_json(json.loads(row[0]) if row else {'at': None, 'sources': [], 'note': 'coleta ainda nao executada'})
        if u.path == '/api/stats':
            vals = [j['value_max'] for j in JOBS if j['value_max']]
            return self.send_json({'total': len(JOBS), 'with_value': len(vals), 'value_sum': sum(vals),
              'closing_soon': sum(1 for j in JOBS if j['closing_date'] and j['closing_date'] <= '2027-01-31')})
        p = (DIST/unquote(u.path.lstrip('/'))).resolve()
        if DIST.resolve() not in p.parents and p != DIST.resolve():
            return self.send_json({'codigo':'CAMINHO_INVALIDO','mensagem':'path fora do frontend','acao':'use a raiz do app'}, 400)
        if not p.is_file(): p = DIST/'index.html'
        if not p.is_file(): return self.send_json({'error': 'frontend not built: cd frontend && npm i && npm run build'}, 503)
        cache = 'public, max-age=31536000, immutable' if '/assets/' in u.path else 'no-cache'
        return self.send_bytes(p.read_bytes(),
            mimetypes.guess_type(p)[0] or 'application/octet-stream', 200, cache)
    def do_POST(self):
        path = urlparse(self.path).path
        if path == '/api/collect':
            try: return self.send_json({'ok': True, **run_collect()})
            except Exception as e:
                return self.send_json({'ok': False, 'codigo': 'COLETA_FALHOU',
                    'mensagem': f'{type(e).__name__}: {e}', 'acao': 'verifique rede e tente de novo; base atual preservada'}, 502)
        m = re.match(r'/api/jobs/(\d+)/mark$', path)
        if m:
            try:
                length = int(self.headers.get('Content-Length', 0))
                if length < 0 or length > 65536: raise ValueError('tamanho invalido')
                body = json.loads(self.rfile.read(length) or b'{}')
                if not isinstance(body, dict): raise ValueError('body deve ser objeto JSON')
                if 'note' in body and not isinstance(body['note'], str): raise ValueError('note deve ser texto')
                body['note'] = (body.get('note') or '')[:2000]
            except Exception as e:
                return self.send_json({'codigo':'BODY_INVALIDO','mensagem':str(e),'acao':'envie JSON {star, note}'}, 400)
            j = next((x for x in JOBS if x['id'] == int(m.group(1))), None)
            if not j: return self.send_json({'error': 'not found'}, 404)
            con = db()
            con.execute('INSERT INTO user_marks(identity,star,note) VALUES(?,?,?) '
                        'ON CONFLICT(identity) DO UPDATE SET star=excluded.star, note=excluded.note',
                        (j['identity'], 1 if body.get('star') else 0, body.get('note', '')))
            con.commit(); con.close()
            global _MARKS, _FACETS, VERSION
            _MARKS = None; _FACETS = None; VERSION += 1
            return self.send_json({'ok': True, 'version': VERSION})
        return self.send_json({'error': 'not found'}, 404)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', '8000')); print(f'http://localhost:{port}  ({len(JOBS)} jobs)')
    ThreadingHTTPServer(('0.0.0.0', port), H).serve_forever()
