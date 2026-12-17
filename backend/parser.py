"""Pure, deterministic parser for the public-jobs TXT seed.

Contracts preserved: integer ``id`` and legacy ``hash`` stay compatible;
``uid`` adds the requested SHA-256 deterministic identifier. Absent source
fields remain ``None`` ("não publicado") — never invented.
"""
import hashlib, math, re, unicodedata
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

_WS = re.compile(r"\s+")
_VALUE = re.compile(r"US\$\s*([\d][\d.,]*)(?:\s*([MK]))?", re.I)
_BR_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")

def normalize_text(value):
    if value is None: return None
    text = _WS.sub(" ", str(value).replace("\x00", " ")).strip()
    return text or None

def _fold(value):
    text = unicodedata.normalize("NFKD", value or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()

def clean(value):
    text = normalize_text(value)
    if text is None: return None
    folded = _fold(text)
    return None if folded.startswith("nao publicado") and "us$" not in folded else text

def parse_value(value):
    if not value: return (None, None)
    text = str(value)
    if "nao publicado" in _fold(text) and "us$" not in _fold(text): return (None, None)
    numbers = []
    for match in _VALUE.finditer(text):
        raw = match.group(1).rstrip(".,")
        try:
            if "," in raw and "." in raw:
                raw = raw.replace(",", "") if raw.rfind(".") > raw.rfind(",") else raw.replace(".", "").replace(",", ".")
            elif "," in raw:
                raw = raw.replace(",", ".") if len(raw.rsplit(",", 1)[-1]) != 3 else raw.replace(",", "")
            elif "." in raw and len(raw.rsplit(".", 1)[-1]) == 3 and not raw.startswith("0."):
                raw = raw.replace(".", "")  # BR thousands: 397.440 -> 397440
            number = float(raw)
        except (TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(number) or number < 0: continue
        suffix = (match.group(2) or "").upper()
        if suffix == "M": number *= 1_000_000
        elif suffix == "K": number *= 1_000
        numbers.append(number)
    return (min(numbers), max(numbers)) if numbers else (None, None)

def _valid_iso(year, month, day):
    try: return date(int(year), int(month), int(day)).isoformat()
    except (TypeError, ValueError): return None

def parse_date(value):
    """BR dd/mm/yyyy or ISO -> ISO; fake dates (99/99/2026) rejected."""
    text = str(value or "")
    m = _ISO_DATE.search(text)
    if m: return _valid_iso(m.group(1), m.group(2), m.group(3))
    m = _BR_DATE.search(text)
    if m: return _valid_iso(m.group(3), m.group(2), m.group(1))
    return None

def valid_coord(lat, lng):
    try: lat, lng = float(lat), float(lng)
    except (TypeError, ValueError): return None
    if not (math.isfinite(lat) and math.isfinite(lng)): return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180): return None
    if lat == 0.0 and lng == 0.0: return None
    return (lat, lng)

def deterministic_uid(job):
    parts = [_fold(normalize_text(job.get("title")) or ""),
             _fold(normalize_text(job.get("location")) or ""),
             _fold(normalize_text(job.get("city")) or ""),
             (normalize_text(job.get("source")) or "").lower()]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()

def normalize_job(job):
    """Schema-consistent copy; unknown fields preserved."""
    if not isinstance(job, dict): raise TypeError("job must be a dict")
    out = dict(job)
    for field in ("location","city","title","section","bid_date","walkthrough","closing","award","source"):
        out[field] = clean(out.get(field))
    out["value_text"] = normalize_text(out.get("value_text"))
    if out["value_text"] and _fold(out["value_text"]).startswith("nao publicado") and "us$" not in _fold(out["value_text"]):
        out["value_text"] = "nao publicado"
    trades, seen = [], set()
    raw = out.get("trades") or []
    if isinstance(raw, str): raw = raw.split(",")
    for trade in raw if isinstance(raw, (list, tuple, set)) else []:
        text = normalize_text(trade)
        if text and _fold(text) not in seen:
            seen.add(_fold(text)); trades.append(text)
    out["trades"] = trades
    for raw_f, iso_f in (("closing","closing_date"),("bid_date","bid_date_iso"),
                         ("walkthrough","walkthrough_iso"),("award","award_iso")):
        out[iso_f] = parse_date(out.get(raw_f)) or parse_date(out.get(iso_f))
    if out.get("value_min") is None and out.get("value_max") is None:
        out["value_min"], out["value_max"] = parse_value(out.get("value_text") or "")
    for field in ("value_min","value_max","distance_mi"):
        try:
            n = float(out[field]) if out.get(field) is not None else None
            out[field] = n if n is not None and math.isfinite(n) and n >= 0 else None
        except (TypeError, ValueError): out[field] = None
    if out["value_min"] is not None and out["value_max"] is not None and out["value_min"] > out["value_max"]:
        out["value_min"], out["value_max"] = out["value_max"], out["value_min"]
    coord = valid_coord(out.get("lat"), out.get("lng"))
    out["lat"], out["lng"] = coord if coord else (None, None)
    if out.get("source"):
        p = urlparse(out["source"])
        if p.scheme not in ("http","https") or not p.netloc: out["source"] = None
    try: out["id"] = int(out["id"]) if out.get("id") is not None else None
    except (TypeError, ValueError): out["id"] = None
    out["uid"] = deterministic_uid(out)
    out["hash"] = hashlib.sha1(f"{out.get('location') or ''}|{out.get('title') or ''}".encode()).hexdigest()[:12]
    return out

def validate_jobs(jobs):
    out, seen = [], set()
    for job in jobs or []:
        n = normalize_job(job)
        if n["uid"] in seen: continue
        seen.add(n["uid"]); out.append(n)
    return out

def _city(location):
    city = re.sub(r"\s*\(~[\d.]+ mi\)", "", location)
    city = re.sub(r"\s+(Hennepin|Ramsey|Dakota|Anoka|Washington|Scott|Carver|Olmsted|Stearns|Sherburne|Dunn) County.*$", "", city)
    city = city.split(" ISD")[0].split(" (")[0].split("/")[0].strip()
    city = re.sub(r"\s+(MPHA|MPS|PHA|Capitol Complex|area|Olmsted|Stearns|Dakota CDA)$", "", city)
    return "St. Paul" if city == "Saint Paul" else normalize_text(city)

def parse_text(text):
    """Pure: same text in -> same jobs out, no I/O/global state."""
    section, jobs, cur = "", [], None
    for line in str(text or "").splitlines():
        if line.startswith("SECAO"): section = normalize_text(line) or ""; continue
        m = re.match(r"^(\d+)\.\s+(.+?)\s*\|\s*(.+)$", line)
        if m:
            if cur: jobs.append(cur)
            loc = normalize_text(m.group(2))
            dist = re.search(r"\(~([\d.]+) mi\)", loc or "")
            cur = {"id": int(m.group(1)), "location": loc, "city": _city(loc or ""),
                   "distance_mi": float(dist.group(1)) if dist else None,
                   "title": normalize_text(m.group(3)), "section": section,
                   "bid_date": None, "walkthrough": None, "closing": None, "award": None,
                   "value_text": None, "trades": [], "source": None}
            continue
        if not cur: continue
        s = line.strip()
        if s.startswith("Data do bid:"):
            for part in [p.strip() for p in s.split("|")]:
                if ":" not in part: continue
                label, value = part.split(":", 1); label = _fold(label).strip()
                if label == "data do bid": cur["bid_date"] = clean(value)
                elif label == "walkthrough": cur["walkthrough"] = clean(value)
                elif label.startswith("fechamento"): cur["closing"] = clean(value)
                elif label == "award": cur["award"] = clean(value)
                elif label == "valor": cur["value_text"] = normalize_text(value)
        elif s.startswith("Trades:"):
            cur["trades"] = [t.strip() for t in s.split(":",1)[1].split(",") if t.strip()]
        elif s.startswith("Fonte:"):
            cur["source"] = normalize_text(s.split(":",1)[1])
    if cur: jobs.append(cur)
    return validate_jobs(jobs)

def parse_txt(path):
    return parse_text(Path(path).read_text(encoding="utf-8", errors="replace"))

if __name__ == "__main__":
    import sys
    parsed = parse_txt(sys.argv[1]); print(len(parsed))
    print(sorted({j["city"] for j in parsed if j["city"]}))
