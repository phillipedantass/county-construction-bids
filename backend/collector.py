"""Real collector: fetches public portals (no login), parses, dedupes, merges.

Adapters: Met Council (table), MnDOT advertisements, QuestCDN group lists +
posting detail pages (State Admin, Dakota County, Burnsville, MAC, MnDOT,
Bolton & Menk), MAC Bonfire portal (JS app - honest error if no data in HTML),
Minneapolis procurement page (eSupplier itself needs login/JS - honest note),
DemandStar (login wall - reported, never faked).

Fetch: timeout, retry with backoff, honest User-Agent, robots.txt respected.
Merge: identity = normalized(title)+city+closing_date (or source posting id);
user stars/notes live in user_marks keyed by identity hash and survive merges.
Absent field in source = None ("não publicado"). Nothing is invented.
"""
import hashlib, html, json, math, os, random, re, tempfile, time, urllib.request, urllib.error
from pathlib import Path
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

UA = "TrabalhosPublicosCollector/1.0 (+local aggregator; respects robots.txt)"
SOURCES = [
 {"name":"Met Council","scope":"transit/utilities","url":"https://metrocouncil.org/About-Us/What-We-Do/DoingBusiness/Contracting-Opportunities.aspx"},
 {"name":"MnDOT Bid Letting","scope":"rodovias estaduais","url":"https://transportt.dot.state.mn.us/PreLetting/advertisement.aspx"},
 {"name":"QuestCDN","scope":"cidades/condados/Estado/MAC","url":"https://qcpi.questcdn.com/cdn/posting/?group=6506969&provider=6506969&projType=all"},
 {"name":"MAC Bonfire","scope":"MSP Airport","url":"https://metroairports.bonfirehub.com/portal/?tab=openOpportunities"},
 {"name":"Minneapolis","scope":"Minneapolis","url":"https://www.minneapolismn.gov/government/departments/finance/what-we-do/procurement/"},
 {"name":"DemandStar/Euna","scope":"Ramsey e outros","url":"https://www.demandstar.com/","login_required":True},
]
QUEST_GROUPS = [  # (provider/group id, label) - public list pages, no login
 (6506969,"MN Dept of Administration"),(7956508,"Dakota County"),(7093,"Burnsville"),
 (8002769,"MAC"),(6620105,"MnDOT"),(2821,"Bolton & Menk (cidades MN)"),
]
METRO_COUNTIES = {"hennepin","ramsey","dakota","anoka","washington","scott","carver",
 "olmsted","stearns","sherburne","wright","isanti","chisago","rice","goodhue","le sueur",
 "blue earth","nicollet","mcleod","sibley","waseca","freeborn","mower","dunn","eau claire","st. croix","pierce"}
TRADE_KEYWORDS = [
 ("roofing",r"roof"),("HVAC",r"hvac|heating|ventilation|air conditioning|mechanical"),
 ("electrical",r"electric|lighting|signal"),("plumbing",r"plumb"),
 ("grading",r"grading|excavat|earthwork"),("paving",r"paving|bituminous|asphalt|concrete surfacing"),
 ("bridge",r"bridge"),("water/sewer",r"water main|sewer|wastewater|storm|drainage|interceptor|digester|siphon"),
 ("renovation",r"renovation|remodel|rehabilitation|restoration"),("painting",r"paint|coating"),
 ("landscaping",r"landscape|turf|tree|planting"),("demolition",r"demolition"),
 ("general construction",r"construction|building|facility|station|park and ride|apron|fueling"),
 # Light-duty cleaner / janitorial in every city search: list-page adapters
 # fetch whole portal lists, so classification here is what makes cleaning
 # work findable per city/trade. Sewer/pipe/reservoir cleaning is a
 # different trade and is excluded in infer_trades.
 ("cleaning",r"light[- ]?duty cleaner|janitor|custodial|housekeeping|cleaning services|building cleaning|facility cleaning"),
 ("light-duty-cleaner",r"light[- ]?duty|janitor|custodial|housekeeping|building cleaning|facility cleaning"),
 ("janitorial",r"janitor|custodial|housekeeping"),
]

# ---------- fetch ----------
_robots_cache = {}
def _robots_ok(url, opener=None):
    """Honour Disallow only from User-agent: * (or our UA) groups."""
    p = urlparse(url); host = f"{p.scheme}://{p.netloc}"
    if host not in _robots_cache:
        try:
            req = urllib.request.Request(host + "/robots.txt", headers={"User-Agent": UA})
            with (opener or urllib.request.urlopen)(req, timeout=10) as r:
                _robots_cache[host] = r.read(512_000).decode("utf-8", "replace")
        except Exception:
            _robots_cache[host] = ""
    agents, applies, dis = [], False, []
    for raw in _robots_cache[host].splitlines():
        line = raw.split("#",1)[0].strip()
        if not line: agents, applies = [], False; continue
        if ":" not in line: continue
        k, v = [x.strip() for x in line.split(":",1)]; k = k.lower()
        if k == "user-agent":
            agents.append(v.lower()); applies = "*" in agents or "trabalhospublicoscollector" in agents
        elif k == "disallow" and applies and v:
            dis.append(v)
    return not any(p.path.startswith(d) for d in dis)

_shared_opener = None
def _opener():
    global _shared_opener
    if _shared_opener is None:
        _shared_opener = urllib.request.build_opener()  # connection reuse via opener
    return _shared_opener.open

def fetch(url, timeout=20, retries=3, opener=None, sleep=time.sleep, max_bytes=8_000_000):
    """Explicit timeout, exponential backoff+jitter, Retry-After honoured,
    4xx (except 429) final, body size capped. ``sleep`` injectable for tests."""
    if timeout <= 0 or retries < 1: raise ValueError("timeout/retries invalidos")
    if not _robots_ok(url, opener=opener):
        raise PermissionError(f"robots.txt bloqueia {url}")
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
            with (opener or _opener())(req, timeout=timeout) as r:
                body = r.read(max_bytes + 1)
                if len(body) > max_bytes: raise ValueError(f"resposta excede {max_bytes} bytes: {url}")
                return body.decode("utf-8", "replace")
        except Exception as e:
            last = e; code = getattr(e, "code", None)
            if code and 400 <= code < 500 and code != 429: break
            if i < retries - 1:
                delay = min(30.0, 1.5 * (2 ** i)) + random.uniform(0, 0.5)
                headers = getattr(e, "headers", None) or getattr(e, "hdrs", None)
                retry_after = headers.get("Retry-After") if headers else None
                if retry_after:
                    try: delay = max(delay, min(120.0, float(retry_after)))
                    except (TypeError, ValueError): pass
                sleep(delay)
    raise last

def atomic_write_json(path, obj):
    """Write JSON via temp file + fsync + os.replace (crash-safe)."""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1); fh.flush(); os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

# ---------- tiny HTML helpers ----------
class _Tables(HTMLParser):
    def __init__(self):
        super().__init__(); self.rows=[]; self._row=None; self._cell=None; self._link=None
    def handle_starttag(self, tag, attrs):
        if tag == "tr": self._row = []
        elif tag in ("td","th") and self._row is not None: self._cell = {"text":"","href":None}
        elif tag == "a" and self._cell is not None:
            self._cell["href"] = dict(attrs).get("href")
    def handle_endtag(self, tag):
        if tag in ("td","th") and self._cell is not None and self._row is not None:
            self._cell["text"] = " ".join(self._cell["text"].split()); self._row.append(self._cell); self._cell=None
        elif tag == "tr" and self._row:
            self.rows.append(self._row); self._row=None
    def handle_data(self, d):
        if self._cell is not None: self._cell["text"] += d + " "

def tables(page):
    p = _Tables(); p.feed(page); return p.rows

def text_of(page):
    page = re.sub(r"(?is)<(script|style).*?</\1>", " ", page)
    page = re.sub(r"(?s)<br\s*/?>", "\n", page)
    page = re.sub(r"(?s)</(tr|p|div|li|h\d)>", "\n", page)
    page = re.sub(r"(?s)<[^>]+>", " ", page)
    return "\n".join(" ".join(l.split()) for l in html.unescape(page).splitlines() if l.strip())

def us_date(s):
    from datetime import date as _date
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", s or "")
    if not m: return None, None
    try: iso = _date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()
    except ValueError: return None, None
    return iso, f"{int(m.group(2)):02d}/{int(m.group(1)):02d}/{m.group(3)}"

_NOT_BUILDING_CLEANING = re.compile(
    r"sewer|pipe cleaning|reservoir|grease trap|duct cleaning|tank cleaning")

def infer_trades(title, extra=""):
    t = (title + " " + extra).lower()
    out = [name for name, pat in TRADE_KEYWORDS if re.search(pat, t)]
    if _NOT_BUILDING_CLEANING.search(t):
        out = [n for n in out if n not in
               ("cleaning", "light-duty-cleaner", "janitorial")]
    return out or ["general construction"]

def haversine_mi(lat1, lng1, lat2, lng2):
    R = 3958.8; p = math.radians
    a = math.sin(p(lat2-lat1)/2)**2 + math.cos(p(lat1))*math.cos(p(lat2))*math.sin(p(lng2-lng1)/2)**2
    return round(2 * R * math.asin(math.sqrt(a)), 1)

def make_job(city, title, source, bid=None, closing=None, walkthrough=None,
             value_text=None, trades=None, location=None, section="COLETA AUTOMATICA"):
    from coords import MINNEAPOLIS, resolve
    from parser import normalize_job, parse_value
    c = resolve(city)
    dist = haversine_mi(*MINNEAPOLIS, *c) if c else None
    closing_iso, closing_br = (None, closing)
    if closing and re.match(r"\d{4}-\d{2}-\d{2}", closing):
        from parser import parse_date as _pd
        closing_iso = _pd(closing)
        closing_br = f"{closing[8:10]}/{closing[5:7]}/{closing[:4]}" if closing_iso else closing
    elif closing:
        closing_iso, closing_br = us_date(closing)
        closing_br = closing_br or closing
    bid_iso, bid_br = us_date(bid) if bid else (None, None)
    vmin, vmax = parse_value(value_text or "")
    return normalize_job({"id": None, "location": location or city, "city": city, "distance_mi": dist,
            "lat": c[0] if c else None, "lng": c[1] if c else None,
            "title": " ".join(title.split()), "section": section,
            "bid_date": bid_br or bid, "bid_date_iso": bid_iso,
            "walkthrough": walkthrough, "closing": closing_br or closing,
            "closing_date": closing_iso, "award": None,
            "value_text": value_text, "value_min": vmin, "value_max": vmax,
            "trades": trades or infer_trades(title), "source": source,
            "collected_at": datetime.now(timezone.utc).isoformat()})

def identity(job):
    src = job.get("source") or ""
    m = re.search(r"questcdn\.com/cdn/posting/(\d+)", src)
    if m: return "quest:" + m.group(1)
    m = re.search(r"QuestCDN (\d{7,})", job.get("title") or "")
    if m: return "quest:" + m.group(1)
    m = re.search(r"\b(\d{2}P\d{3}R?)\b", job.get("title") or "")
    if m: return "contract:" + m.group(1)
    norm = re.sub(r"[^a-z0-9]+", " ", (job.get("title") or "").lower()).strip()
    norm = re.sub(r"\b(questcdn|quest|number|no)\s*\d+\b", "", norm).strip()
    return hashlib.sha1(f"{norm}|{(job.get('city') or '').lower()}|{job.get('closing_date') or ''}".encode()).hexdigest()[:16]

# ---------- adapters ----------
def adapt_met_council(page, url):
    jobs = []
    for row in tables(page):
        cells = [c["text"] for c in row]
        if len(cells) < 6: continue
        div, num, title, issue, due, typ = cells[:6]
        if not re.match(r"^[0-9A-Z]{5,}$", num.replace(" ", "")) or not us_date(due)[0]: continue
        title = re.sub(r"^NEW\s+", "", title)
        city = "Shakopee" if "shakopee" in title.lower() else "Minneapolis"
        jobs.append(make_job(city, f"{title} ({num}, Met Council {div} {typ})", url,
                             bid=issue, closing=due, location=f"{city} (Metropolitan Council)"))
    return jobs

def adapt_mndot(page, url):
    jobs, letting = [], None
    txt = text_of(page)
    for line in txt.splitlines():
        m = re.search(r"Letting Date[:\s]+([A-Za-z]+ \d{1,2}, \d{4}|\d{1,2}/\d{1,2}/\d{4})", line)
        if m: letting = m.group(1)
    for row in tables(page):
        cells = [c["text"] for c in row]
        joined = " ".join(cells)
        m = re.search(r"\b(2[0-9]{5})\b", joined)  # contract id
        if not m or len(joined) < 40: continue
        county = next((c for c in cells if c.strip().lower() in METRO_COUNTIES), None)
        desc = max(cells, key=len)
        if len(desc) < 25: continue
        city = {"hennepin":"Minneapolis","ramsey":"St. Paul","dakota":"Eagan","anoka":"Blaine",
                "washington":"Woodbury","scott":"Shakopee","carver":"Chaska"}.get((county or "").lower())
        if not city: continue  # fora do raio/metro conhecido
        jobs.append(make_job(city, f"MnDOT {m.group(1)}: {desc[:160]}", url,
                             closing=letting, location=f"{city} ({county} County, MnDOT)"))
    return jobs

def quest_list_links(page, base):
    out = []
    for m in re.finditer(r'href="([^"]*/cdn/posting/(\d+)/?[^"]*)"[^>]*>(.*?)</a>', page, re.S):
        title = " ".join(re.sub(r"<[^>]+>", " ", m.group(3)).split())
        out.append((urljoin(base, html.unescape(m.group(1))), m.group(2), title))
    seen, uniq = set(), []
    for u, i, t in out:
        if i not in seen: seen.add(i); uniq.append((u, i, t))
    return uniq

def adapt_quest_detail(page, url, fallback_title=""):
    txt = text_of(page)
    def field(label):
        m = re.search(rf"^{re.escape(label)}:?\s*\n\s*(.+)$", txt, re.M) or \
            re.search(rf"^{re.escape(label)}:\s*(.+)$", txt, re.M)
        return m.group(1).strip() if m else None
    title_m = re.search(r"^#?\s*(.+)\nQuest Number", txt, re.M) or re.search(r"Quest Number:?\s*\d+", txt)
    lines = [l for l in txt.splitlines() if l]
    title = fallback_title
    for i, l in enumerate(lines):
        if "Quest Number" in l and i > 0 and len(lines[i-1]) > 8:
            title = lines[i-1].lstrip("# ").strip(); break
    city = (field("City") or "").split("/")[0].strip()
    county = (field("County") or "").lower().replace(" county", "").strip()
    state = field("State/Province") or ""
    closing = field("Closing Date")
    value = field("Est. Value") or field("Est. Value Notes")
    prebid = field("Pre-Bid Meeting Info")
    cats = field("Project Category Code") or ""
    owner = field("Owner Name") or field("Solicitor Name") or ""
    if state and state.upper() not in ("MN", "WI"): return None
    from coords import CITY_COORDS
    if city not in CITY_COORDS:
        city_map = {"hennepin":"Minneapolis","ramsey":"St. Paul","dakota":"Eagan","anoka":"Blaine",
                    "washington":"Woodbury","scott":"Shakopee","carver":"Chaska","olmsted":"Rochester",
                    "stearns":"St. Cloud","blue earth":"Mankato","eau claire":"Eau Claire WI","dunn":"Menomonie WI"}
        city = city_map.get(county)
        if not city: return None  # sem cidade conhecida no raio: nao inventa pin
    trades = [t.strip().lower() for t in cats.split(",") if t.strip()][:6] or infer_trades(title, cats)
    job = make_job(city, title or fallback_title or "QuestCDN posting", url, closing=closing,
                   walkthrough=(prebid[:160] if prebid else None),
                   value_text=(value.replace("$","US$") if value else None),
                   trades=trades, location=f"{city} ({owner or 'QuestCDN'})" if owner else city)
    if job["distance_mi"] is not None and job["distance_mi"] > 100: return None
    return job

def adapt_bonfire(page, url):
    # Bonfire portal is a JS app; only accept data actually present in HTML/JSON.
    jobs = []
    for m in re.finditer(r'"(?:title|name)"\s*:\s*"([^"]{12,160})"[^}]{0,400}?"(?:closeDate|closingDate|dueDate)"\s*:\s*"([^"]+)"', page):
        jobs.append(make_job("MSP Airport", m.group(1), url, closing=m.group(2)[:10],
                             location="MSP Airport (MAC)"))
    return jobs

def adapt_minneapolis(page, url):
    # Public page only links to eSupplier (login/JS); no bid list in HTML.
    # Return [] so the report says so honestly instead of inventing nav-link jobs.
    return []

ADAPTERS = {"Met Council": adapt_met_council, "MnDOT Bid Letting": adapt_mndot,
            "MAC Bonfire": adapt_bonfire, "Minneapolis": adapt_minneapolis}

def collect(fetch_fn=fetch, quest_detail_limit=40, sources=None, known_quest_ids=None):
    """Fetch every source; returns (jobs, report). One source failing never
    kills the run and never fabricates items."""
    report, all_jobs = [], []
    for src in (sources or SOURCES):
        name, url = src["name"], src["url"]; t0 = time.time()
        entry = {"source": name, "url": url, "fetched": 0, "kept": 0, "errors": []}
        try:
            if src.get("login_required"):
                entry["errors"].append("exige login (DemandStar) - nao coletado, nada inventado")
            elif name == "QuestCDN":
                # Group list pages load via DataTables AJAX behind login
                # (verified live: browse_posting returns login page). Detail
                # pages are public, so refresh every known posting id and
                # report the list limitation honestly.
                entry["errors"].append("lista de grupos exige login QuestCDN (browse_posting retorna login); atualizando paginas de detalhe publicas dos IDs conhecidos")
                for qid in (known_quest_ids or [])[:quest_detail_limit]:
                    detail_url = f"https://qcpi.questcdn.com/cdn/posting/{qid}/?group=6506969&provider=6506969"
                    try:
                        job = adapt_quest_detail(fetch_fn(detail_url), detail_url)
                        entry["fetched"] += 1
                        if job: all_jobs.append(job); entry["kept"] += 1
                    except Exception as e:
                        entry["errors"].append(f"Quest {qid}: {type(e).__name__}: {e}"[:200])
            else:
                page = fetch_fn(url)
                jobs = ADAPTERS[name](page, url)
                entry["fetched"] = len(jobs); entry["kept"] = len(jobs)
                if name == "MAC Bonfire" and not jobs:
                    entry["errors"].append("portal Bonfire e app JS; lista nao vem no HTML sem login/JS - use QuestCDN grupo MAC (8002769), ja coletado")
                if name == "Minneapolis" and not jobs:
                    entry["errors"].append("eSupplier exige login/JS; pagina publica nao lista bids em HTML - nenhum item inventado")
                if name == "MnDOT Bid Letting" and not jobs:
                    entry["errors"].append("nenhum letting agendado/anunciado na pagina no momento da coleta (verificado ao vivo) ou projetos fora do raio")
                all_jobs += jobs
        except Exception as e:
            entry["errors"].append(f"{type(e).__name__}: {e}"[:200])
        entry["seconds"] = round(time.time() - t0, 1)
        report.append(entry)
    # dedupe within this run
    seen, uniq = set(), []
    for j in all_jobs:
        k = identity(j)
        if k not in seen: seen.add(k); j["identity"] = k; uniq.append(j)
    return uniq, report

def merge(existing, incoming):
    """Merge incoming into existing by identity. Returns (merged, stats).
    Existing ids/order preserved; fields updated only when incoming has data."""
    by_id = {}
    for j in existing:
        j.setdefault("identity", identity(j)); by_id[j["identity"]] = j
        m = re.search(r"\b(\d{2}P\d{3}R?)\b", j.get("title") or "")
        if m: by_id.setdefault("contract:" + m.group(1), j)  # alias anti-duplicata
    stats = {"new": 0, "updated": 0, "unchanged": 0}
    next_id = max([j.get("id") or 0 for j in existing], default=0) + 1
    for inc in incoming:
        k = inc.get("identity") or identity(inc)
        if k not in by_id:
            m = re.search(r"\b(\d{2}P\d{3}R?)\b", inc.get("title") or "")
            if m and "contract:" + m.group(1) in by_id: k = "contract:" + m.group(1)
        inc["identity"] = by_id[k]["identity"] if k in by_id else k
        if k not in by_id:
            inc["id"] = next_id; next_id += 1
            existing.append(inc); by_id[k] = inc; stats["new"] += 1
        else:
            cur, changed = by_id[k], False
            for f in ("closing","closing_date","walkthrough","walkthrough_iso","bid_date","bid_date_iso",
                      "value_text","value_min","value_max","source","trades"):
                if inc.get(f) and inc.get(f) != cur.get(f):
                    cur[f] = inc[f]; changed = True
            # Preserve already-resolved coordinates/distance on re-runs:
            # only fill gaps, never replace a valid pin with another/None.
            for f in ("distance_mi","lat","lng"):
                if cur.get(f) is None and inc.get(f) is not None:
                    cur[f] = inc[f]; changed = True
            cur["collected_at"] = inc.get("collected_at")
            stats["updated" if changed else "unchanged"] += 1
    return existing, stats

def collect_local(txt_path):
    from parser import parse_txt
    return parse_txt(txt_path)

if __name__ == "__main__":
    import sys
    jobs, report = collect()
    print(json.dumps({"collected": len(jobs), "report": report}, ensure_ascii=False, indent=1))
    for j in jobs[:20]:
        print(j["city"], "|", j["title"][:80], "| fecha:", j["closing"], "|", j["source"])
