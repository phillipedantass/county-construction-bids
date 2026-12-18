"""SAM.gov federal opportunities: MN + 200 mi, construction + cleaning.

Source: SAM.gov Data Services public daily extract
(ContractOpportunitiesFullCSV.csv) -- official, free, no API key/login.
Scope (expanded 2026-12-18; MN-only/12mo/deadline-180d left only 10):
  * all of MN + WI/IA/ND/SD cities within 200 mi of Minneapolis
    (city/state/distance labelled; unplaceable neighbour rows dropped)
  * construction NAICS 236/238, 237110, 237310, PSC Y/Z; building
    maintenance 561730/561210 only with facility evidence; cleaning /
    light-duty cleaner NAICS 561720, PSC S201/S299, janitorial/
    custodial/housekeeping/light-duty title keywords (keyword-only
    matches must hit in the title, not lease boilerplate)
  * Solicitation, Combined Synopsis, Presolicitation, Sources Sought,
    Special Notice, Award Notice; cancellations dropped
  * open + planning (18mo), closed solicitations 12mo and awards 24mo
    labelled post-bid. Amendments collapse to one record. Value is
    only the published award amount; nothing invented.
"""
import csv, hashlib, io, json, math, re, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXTRACT_URL = ("https://sam.gov/api/prod/fileextractservices/v1/api/download/"
               "Contract%20Opportunities/datagov/ContractOpportunitiesFullCSV.csv"
               "?privacy=Public")
SOURCE_NAME = "SAM.gov (federal MN + 200 mi)"
MINNEAPOLIS = (44.9778, -93.2650)
MAX_NEIGHBOR_MI = 200
NEIGHBOR_STATES = ("WI", "IA", "ND", "SD")
CITY_COORDS = {
    ("Minneapolis","MN"):(44.9778,-93.2650),("Saint Paul","MN"):(44.9537,-93.0900),
    ("St. Paul","MN"):(44.9537,-93.0900),("Arden Hills","MN"):(45.0622,-93.1566),
    ("Saint Cloud","MN"):(45.5608,-94.1622),("St. Cloud","MN"):(45.5608,-94.1622),
    ("Duluth","MN"):(46.7867,-92.1005),("Little Falls","MN"):(45.9760,-94.3600),
    ("Makinen","MN"):(47.4060,-92.3540),("Rochester","MN"):(44.0121,-92.4802),
    ("Bloomington","MN"):(44.8408,-93.2983),("Fort Snelling","MN"):(44.8930,-93.1800),
    ("International Falls","MN"):(48.6010,-93.4100),("Bemidji","MN"):(47.4736,-94.8803),
    ("Sandstone","MN"):(46.1340,-92.8680),("Fridley","MN"):(45.0861,-93.2633),
    ("Deer River","MN"):(47.3330,-93.7920),("Maple Grove","MN"):(45.0725,-93.4558),
    ("Red Lake","MN"):(47.8780,-95.0180),("Perham","MN"):(46.5920,-95.5770),
    ("Eagan","MN"):(44.8041,-93.1669),("Walker","MN"):(47.1010,-94.5880),
    ("Grand Marais","MN"):(47.7510,-90.3340),("Willmar","MN"):(45.1210,-95.0430),
    ("Waseca","MN"):(44.0770,-93.5070),("Owatonna","MN"):(44.0830,-93.2260),
    ("Hutchinson","MN"):(44.8911,-94.3686),("Lakeville","MN"):(44.6497,-93.2427),
    ("Winona","MN"):(44.0500,-91.6390),("Mankato","MN"):(44.1636,-93.9994),
    ("Brainerd","MN"):(46.3580,-94.2010),("Alexandria","MN"):(45.8850,-95.3780),
    ("Moorhead","MN"):(46.8740,-96.7680),("St. Peter","MN"):(44.3240,-93.9580),
    ("Austin","MN"):(43.6666,-92.9746),("Albert Lea","MN"):(43.6480,-93.3680),
    ("Faribault","MN"):(44.2950,-93.2690),("Red Wing","MN"):(44.5640,-92.5350),
    ("Stillwater","MN"):(45.0560,-92.8060),("Cambridge","MN"):(45.5730,-93.2240),
    ("Hudson","WI"):(44.9750,-92.7580),("River Falls","WI"):(44.8620,-92.6240),
    ("Menomonie","WI"):(44.8760,-91.9190),("Eau Claire","WI"):(44.8110,-91.4990),
    ("Chippewa Falls","WI"):(44.9370,-91.3920),("Superior","WI"):(46.7210,-92.1040),
    ("La Crosse","WI"):(43.8010,-91.2390),("Sparta","WI"):(43.9430,-90.8120),
    ("Tomah","WI"):(43.9810,-90.5040),("Fort McCoy","WI"):(43.9540,-90.7170),
    ("Rhinelander","WI"):(45.6370,-89.4120),("Harshaw","WI"):(45.6830,-89.6570),
    ("Grand Marsh","WI"):(43.9570,-89.7130),("Madison","WI"):(43.0730,-89.4010),
    ("Stevens Point","WI"):(44.5240,-89.5740),("Wausau","WI"):(44.9600,-89.6300),
    ("Ashland","WI"):(46.5940,-90.8840),("Rice Lake","WI"):(45.5030,-91.7380),
    ("Mason City","IA"):(43.1540,-93.2010),("Waterloo","IA"):(42.4930,-92.3430),
    ("Charles City","IA"):(43.0660,-92.6720),("Decorah","IA"):(43.3030,-91.7850),
    ("Ames","IA"):(42.0310,-93.6100),("Cedar Rapids","IA"):(41.9780,-91.6650),
    ("Dubuque","IA"):(42.5010,-90.6510),("Fort Dodge","IA"):(42.5060,-94.1690),
    ("Sioux Falls","SD"):(43.5500,-96.7280),("Brookings","SD"):(44.3110,-96.7980),
    ("Watertown","SD"):(44.8990,-97.1150),("Mitchell","SD"):(43.7090,-98.0300),
    ("Yankton","SD"):(42.8710,-97.3980),("Aberdeen","SD"):(45.4650,-98.4870),
    ("Fargo","ND"):(46.8770,-96.7900),("Grand Forks","ND"):(47.9130,-97.0320),
    ("Bismarck","ND"):(46.8080,-100.7840),("Jamestown","ND"):(46.9110,-98.7080),
    ("Valley City","ND"):(46.9230,-98.0030),("Wahpeton","ND"):(46.2650,-96.6060),
}
NAICS_TRADES = {
    "236115":"residential","236116":"residential","236117":"residential",
    "236118":"residential","236210":"general construction",
    "236220":"general construction","237110":"plumbing","237310":"paving",
    "238110":"concrete","238120":"steel","238130":"framing","238140":"masonry",
    "238150":"windows","238160":"roofing","238170":"siding",
    "238190":"general construction","238210":"electrical","238220":"hvac",
    "238290":"general construction","238310":"drywall","238320":"painting",
    "238330":"flooring","238340":"tile","238350":"carpentry",
    "238390":"general construction","238910":"site work",
    "238990":"general construction","561720":"cleaning",
    "561730":"landscaping","561210":"facility maintenance",
}
KEYWORD_TRADES = [
    (r"\broof","roofing"),(r"\bsiding\b","siding"),(r"\bwindow","windows"),
    (r"\bhousing\b|\bresidential\b|\bdormitor|\bbarracks\b","residential"),
    (r"\brenovat|\bremodel","renovation"),(r"\bhvac\b|\bchiller\b|\bboiler\b","hvac"),
    (r"\belectric","electrical"),(r"\bplumb|\bwell replacement\b","plumbing"),
    (r"\bfacade\b|\bstucco\b","stucco"),(r"\bconcrete\b","concrete"),
    (r"\bfacilit|\bbuilding maintenance\b","facility maintenance"),
]
CLEANING_TITLE = re.compile(r"light[-\s]?duty cleaner|janitor|custodial|"
    r"housekeeping|cleaning services|building cleaning|facility cleaning", re.I)
LIGHT_DUTY = re.compile(r"light[-\s]?duty|janitor|custodial|housekeeping|"
    r"building cleaning|facility cleaning|admin\w*/?visitor center cleaning", re.I)
NOT_BUILDING_CLEANING = re.compile(r"sewer|pipe|reservoir|grease|"
    r"range cleaning|duct cleaning|tank cleaning", re.I)
TITLE_KEYWORD = re.compile(r"\broof\w*|\bsiding\b|\bwindows?\b|\bhousing\b|"
    r"\brenovat\w*|\bremodel\w*|\bdormitor\w*|\bbarracks\b|"
    r"facility maintenance|building maintenance|janitor\w*|custodial|"
    r"housekeeping|cleaning services", re.I)
TITLE_EXCLUDE = re.compile(r"lease for|residential reentry|grease trap|autoclave", re.I)
ALLOWED_TYPES = {"Solicitation","Combined Synopsis/Solicitation",
    "Presolicitation","Sources Sought","Special Notice","Award Notice"}
PLANNING_TYPES = {"Presolicitation","Sources Sought","Special Notice"}
LAST_STATS = {}

def _date(value):
    value = (value or "").strip()
    if not value: return None
    try: return datetime.fromisoformat(value.replace("Z","+00:00")).date()
    except ValueError:
        try: return datetime.strptime(value[:10],"%Y-%m-%d").date()
        except ValueError: return None

def _norm(text):
    return re.sub(r"[^a-z0-9]+"," ",(text or "").lower()).strip()

def _distance_mi(lat,lng):
    if lat is None or lng is None: return None
    p1,p2 = math.radians(MINNEAPOLIS[0]),math.radians(lat)
    dp,dl = math.radians(lat-MINNEAPOLIS[0]),math.radians(lng-MINNEAPOLIS[1])
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return round(3958.8*2*math.asin(math.sqrt(a)),1)

def _city(row):
    city = " ".join((row.get("PopCity") or "").split()).title()
    state = (row.get("PopState") or "").strip().upper()
    if not city and state and (row.get("State") or "").strip().upper() == state:
        city = " ".join((row.get("City") or "").split()).title()
    return city.replace(" Afb"," AFB").replace("Mccoy","McCoy").rstrip(","), state

def is_cleaning(row):
    naics = (row.get("NaicsCode") or "").strip()
    psc = (row.get("ClassificationCode") or "").strip().upper()
    title = row.get("Title") or ""
    if naics == "561720" or psc in ("S201","S299"): return True
    if CLEANING_TITLE.search(title) and not NOT_BUILDING_CLEANING.search(title):
        return True
    return bool(naics == "561210" and re.search(r"janitor|custodial",title,re.I))

def is_relevant(row):
    naics = (row.get("NaicsCode") or "").strip()
    psc = (row.get("ClassificationCode") or "").strip().upper()
    title = row.get("Title") or ""
    if TITLE_EXCLUDE.search(title): return False
    if is_cleaning(row): return True
    if naics[:3] in ("236","238") or naics in ("237110","237310"): return True
    if naics == "561210":
        return True  # facilities support services by definition
    if naics == "561730":
        blob = title + " " + (row.get("Description") or "")[:800]
        return bool(psc in ("S208","S218") or re.search(
            r"facilit|building|grounds|snow removal|tree care|"
            r"operations (and|&) maintenance",blob,re.I))
    if psc in ("S207","S208","S209","S218"):
        return True  # pest/landscaping/laundry/snow facility services
    if re.search(r"mold abatement|asbestos abatement",title,re.I):
        return True
    if psc[:1] in ("Y","Z") and naics[:3] not in ("541","562","621","531"):
        return True
    return bool(TITLE_KEYWORD.search(title))

def is_construction(row):  # backwards-compatible name
    return is_relevant(row)

def row_to_record(row, today=None):
    today = today or date.today()
    posted, deadline = _date(row.get("PostedDate")), _date(row.get("ResponseDeadLine"))
    archive, award_date = _date(row.get("ArchiveDate")), _date(row.get("AwardDate"))
    notice_type = (row.get("Type") or "").strip()
    if notice_type == "Award Notice": stage,status = "post-bid","award"
    elif notice_type in PLANNING_TYPES:
        stage = "planning"
        status = "open" if (deadline and deadline >= today) else "planning"
    elif deadline and deadline >= today: stage,status = "bidding","open"
    else: stage,status = "post-bid","closed"
    city,state = _city(row)
    city = city or ("Minnesota" if state == "MN" else state)
    lat,lng = CITY_COORDS.get((city,state),(None,None))
    distance = _distance_mi(lat,lng)
    city_label = city if state == "MN" else f"{city}, {state}"
    naics = (row.get("NaicsCode") or "").strip()
    psc = (row.get("ClassificationCode") or "").strip().upper()
    title = (row.get("Title") or "").strip()
    cleaning = is_cleaning(row)
    trades = ["sam.gov","federal"] + ([state.lower()] if state else [])
    primary = NAICS_TRADES.get(naics)
    if psc == "S209" and not cleaning:
        primary = "cleaning"
        trades += ["cleaning","laundry"]
    if cleaning:
        primary = "cleaning"
        for t in ("cleaning","janitorial","custodial"):
            if t not in trades: trades.append(t)
        if naics == "561720" or psc == "S201" or LIGHT_DUTY.search(title):
            trades.append("light-duty-cleaner")
    elif primary: trades.append(primary)
    blob = title + " " + (row.get("Description") or "")[:1500]
    for pattern,trade in KEYWORD_TRADES:
        if re.search(pattern,blob,re.I) and trade not in trades: trades.append(trade)
    if "general construction" not in trades and naics[:3] == "236":
        trades.append("general construction")
    try: award_value = float(row.get("Award$") or "") or None
    except ValueError: award_value = None
    notice_id = (row.get("NoticeId") or "").strip()
    link = f"https://sam.gov/opp/{notice_id}/view" if notice_id else (row.get("Link") or "")
    agency = " · ".join(x.strip() for x in (row.get("Department/Ind.Agency"),
        row.get("Sub-Tier"),row.get("Office")) if x and x.strip())
    bits = [f"SAM.gov {notice_type}" if notice_type else "SAM.gov",
            city_label + (f" (~{distance:.0f} mi from Minneapolis)" if distance is not None else ""),
            {"open":"Open now","planning":"Planning / forecast",
             "award":"Award notice (post-bid)","closed":"Closed (post-bid)"}[status]]
    if (row.get("Sol#") or "").strip(): bits.append("Solicitation " + row["Sol#"].strip())
    if naics: bits.append("NAICS " + naics)
    if psc: bits.append("PSC " + psc)
    if (row.get("SetASide") or "").strip(): bits.append("Set-aside: " + row["SetASide"].strip())
    if agency: bits.append(agency)
    if posted: bits.append("Posted " + posted.isoformat())
    if deadline: bits.append("Response due " + deadline.isoformat())
    if archive: bits.append("Archive " + archive.isoformat())
    if award_value:
        bits.append("Award $" + f"{award_value:,.0f}" +
            ((" to " + row["Awardee"].strip()) if (row.get("Awardee") or "").strip() else ""))
    bits.append("SAM.gov account required to submit")
    description = re.sub(r"\s+"," ",(row.get("Description") or "")).strip()
    detail = " · ".join(bits) + (". " + description[:320] if description else "")
    return {
        "id":"sam-"+hashlib.sha1((notice_id or title+city_label).encode()).hexdigest()[:16],
        "title":title,"source":SOURCE_NAME,"stage":stage,"status":status,
        "type":primary or "general","sector":"federal","city":city_label,
        "state":state or None,"address":(row.get("PopStreetAddress") or "").strip(),
        "date":posted.isoformat() if posted else None,
        "closing_date":deadline.isoformat() if deadline else None,
        "archive_date":archive.isoformat() if archive else None,
        "award_date":award_date.isoformat() if award_date else None,
        "awardee":(row.get("Awardee") or "").strip() or None,
        "value":award_value,"detail":detail,"lat":lat,"lng":lng,
        "distance_mi":distance,"bid_url":link,"source_url":link,
        "portal":"SAM.gov","link_kind":"specific","login_required":True,
        "search_term":"","trades":trades,"naics":naics or None,"psc":psc or None,
        "solicitation":(row.get("Sol#") or "").strip() or None,
        "notice_type":notice_type or None,
        "set_aside":(row.get("SetASide") or "").strip() or None,
        "set_aside_code":(row.get("SetASideCode") or "").strip() or None,
        "agency":agency or None,
    }

def _in_window(row,today):
    posted,deadline = _date(row.get("PostedDate")),_date(row.get("ResponseDeadLine"))
    notice_type = (row.get("Type") or "").strip()
    if not posted or posted > today + timedelta(days=7): return False
    if notice_type == "Award Notice":
        return (_date(row.get("AwardDate")) or posted) >= today - timedelta(days=730)
    if deadline and deadline >= today:
        return posted >= today - timedelta(days=730)
    if notice_type in PLANNING_TYPES:
        return (posted >= today - timedelta(days=540)
                and (deadline is None or deadline >= today - timedelta(days=365)))
    if deadline: return deadline >= today - timedelta(days=365)
    return posted >= today - timedelta(days=365)

_PRIORITY = {"award":4,"open":3,"planning":2,"closed":1}

def select_records(rows,today=None):
    """Filter+dedupe; open first (soonest deadline), planning, then newest."""
    today = today or date.today()
    cancelled = {(r.get("Sol#") or "").strip().lower() for r in rows
                 if "cancel" in (r.get("Title") or "").lower()
                 and (r.get("Sol#") or "").strip()}
    stats = {"rows":len(rows),"dropped_far_or_unplaced":0,
             "dropped_irrelevant":0,"dropped_window":0}
    best = {}
    for row in rows:
        state = (row.get("PopState") or "").strip().upper()
        if state != "MN" and state not in NEIGHBOR_STATES: continue
        if (row.get("Active") or "Yes").strip().lower() != "yes": continue
        notice_type = (row.get("Type") or "").strip()
        if notice_type not in ALLOWED_TYPES: continue
        if "cancel" in (row.get("Title") or "").lower(): continue
        if (row.get("Sol#") or "").strip().lower() in cancelled \
                and notice_type != "Award Notice": continue
        if state != "MN":
            city,_ = _city(row)
            coords = CITY_COORDS.get((city,state))
            if not coords or _distance_mi(*coords) > MAX_NEIGHBOR_MI:
                stats["dropped_far_or_unplaced"] += 1; continue
        if not is_relevant(row):
            stats["dropped_irrelevant"] += 1; continue
        if not _in_window(row,today):
            stats["dropped_window"] += 1; continue
        record = row_to_record(row,today)
        key = _norm(record["title"]) + "|" + _norm(record["city"])
        rank = (_PRIORITY.get(record["status"],0),record["date"] or "")
        if key not in best or rank > best[key][0]: best[key] = (rank,record)
    records = [r for _,r in best.values()]
    stats.update(records=len(records),
        open=sum(1 for r in records if r["status"]=="open"),
        cleaning=sum(1 for r in records if "cleaning" in r["trades"]))
    LAST_STATS.clear(); LAST_STATS.update(stats)
    order = {"open":0,"planning":1,"closed":2,"award":3}
    return sorted(records,key=lambda r:(order.get(r["status"],9),
        r["closing_date"] or "9999-12-31" if r["status"]=="open" else "",
        tuple(-int(x) for x in (r["date"] or "0000-00-00").split("-"))))

def fetch_records(today=None,url=EXTRACT_URL):
    req = urllib.request.Request(url,headers={
        "User-Agent":"LoyaltyBidBoard/1.0 (+SAM.gov public extract)"})
    rows = []
    with urllib.request.urlopen(req,timeout=300) as resp:
        text = io.TextIOWrapper(resp,encoding="cp1252",errors="replace",newline="")
        for row in csv.DictReader(text):
            if (row.get("PopState") or "").strip().upper() in ("MN",)+NEIGHBOR_STATES:
                rows.append(row)
    return select_records(rows,today)

def merge_into_projects(path,records):
    path = Path(path)
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"projects":[]}
    kept = [p for p in doc.get("projects",[])
            if "sam.gov" not in str(p.get("source","")).lower()
            and "sam.gov" not in str(p.get("portal","")).lower()]
    removed = len(doc.get("projects",[])) - len(kept)
    doc["projects"] = records + kept
    counts = doc.get("counts") or {}
    by_stage,by_type,by_source = {},{},{}
    for p in doc["projects"]:
        by_stage[p.get("stage") or "unknown"] = by_stage.get(p.get("stage") or "unknown",0)+1
        by_type[p.get("type") or "general"] = by_type.get(p.get("type") or "general",0)+1
        by_source[p.get("source") or "unknown"] = by_source.get(p.get("source") or "unknown",0)+1
    by_state,by_status = {},{}
    for r in records:
        by_state[r.get("state") or "?"] = by_state.get(r.get("state") or "?",0)+1
        by_status[r.get("status") or "?"] = by_status.get(r.get("status") or "?",0)+1
    counts.update(total=len(doc["projects"]),by_stage=by_stage,by_type=by_type,
        by_source=by_source,sam_gov=len(records),sam_open=by_status.get("open",0),
        sam_cleaning=sum(1 for r in records if "cleaning" in r["trades"]),
        sam_by_state=by_state,sam_by_status=by_status)
    doc["counts"] = counts
    doc["generated_at"] = datetime.now(timezone.utc).isoformat()
    doc["note"] = ("SAM.gov federal construction + cleaning/light-duty from the official "
        "public daily extract (no API key): all of MN plus WI/IA/ND/SD within 200 mi "
        "of Minneapolis (state labelled); open + planning, closed 12mo, awards 24mo "
        "(post-bid labelled); value = published award only.")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(doc,ensure_ascii=False),encoding="utf-8")
    return {"path":str(path),"sam_records":len(records),"removed_old_sam":removed,
            "sam_open":counts["sam_open"],"sam_cleaning":counts["sam_cleaning"],
            "sam_by_state":by_state,"sam_by_status":by_status,
            "total_projects":len(doc["projects"])}

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    records = fetch_records()
    targets = argv or [str(ROOT/"data"/"projects.json"),str(ROOT/"docs"/"data"/"projects.json")]
    for target in targets:
        if Path(target).exists() or not argv:
            print(json.dumps(merge_into_projects(target,records)))
    for r in records:
        print(r["status"],r["closing_date"] or "-",r["city"],
              f"~{r['distance_mi']}mi" if r["distance_mi"] is not None else "-",
              "|",r["title"][:80],"|",r["bid_url"])
    print(f"SAM.gov: {len(records)} records ({LAST_STATS.get('open',0)} open, "
          f"{LAST_STATS.get('cleaning',0)} cleaning) MN + 200 mi; stats={LAST_STATS}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
