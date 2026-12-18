"""Free storm-area scoring from public data already indexed.

Reads data/records.json (NOAA NCEI hail/wind events + Minneapolis/Saint Paul
roof/siding permits collected by backend/indexer.py) and writes
data/storms.json: one row per county/city area with a transparent 0-100
"opportunity score". This is NOT claim data: individual insurance claims are
not public and are never estimated here. The score only ranks where public
signals (hail size, wind, recency, event frequency, nearby roof/siding
permit activity) suggest canvassing/inspection demand is most likely.

Score (max 100, every component published in the output):
  hail size   0-40  max reported hail: 0.75in=12, 1in=22, 1.25in=30,
                    1.5in=36, >=2in=40 (linear between anchors)
  wind        0-15  max thunderstorm wind: 50kt=6, 60kt=10, >=75kt=15
  recency     0-20  newest event age vs data generation date:
                    <=30d=20, then linear decay to 0 at 365d
  frequency   0-10  hail+wind events in area: 1=3, 3=6, 5=8, >=8=10
  permits     0-15  roof/siding permits within 25 mi of area center,
                    log-scaled: 0=0, 10=6, 50=10, >=200=15
Also tries to fetch the current SPC Day 1 convective outlook text (free,
public) and stores the headline risk wording; failure is reported, never
invented.
"""
import json, math, re, urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'

LINKS = [
    {'label': 'NOAA Storm Events Database', 'url': 'https://www.ncei.noaa.gov/access/storm-events-database/'},
    {'label': 'NWS radar (Twin Cities)', 'url': 'https://radar.weather.gov/station/KMPX/standard'},
    {'label': 'SPC Day 1 convective outlook', 'url': 'https://www.spc.noaa.gov/products/outlook/day1otlk.html'},
    {'label': 'SPC hail reports', 'url': 'https://www.spc.noaa.gov/climo/reports/today_hail.html'},
    {'label': 'Minneapolis permits (open data)', 'url': 'https://opendata.minneapolismn.gov/datasets/ccs-permits/explore'},
    {'label': 'Saint Paul permits (open data)', 'url': 'https://information.stpaul.gov/datasets/stpaul::approved-building-permits/explore'},
]

def interp(x, anchors):
    if x is None:
        return 0.0
    if x <= anchors[0][0]:
        return anchors[0][1] * (x / anchors[0][0]) if anchors[0][0] else anchors[0][1]
    for (x0, y0), (x1, y1) in zip(anchors, anchors[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return anchors[-1][1]

def miles(lat1, lng1, lat2, lng2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lng2 - lng1) * p / 2) ** 2
    return 3959 * 2 * math.asin(math.sqrt(a))

def magnitude(title, kind):
    m = re.search(r'\(([\d.]+)\s*(?:in hail|kt wind)\)', title or '')
    return float(m.group(1)) if m else None

def spc_outlook():
    try:
        req = urllib.request.Request('https://www.spc.noaa.gov/products/outlook/day1otlk.txt',
                                     headers={'User-Agent': 'LoyaltyRemodelingBidBoard/1.0 (public data)'})
        text = urllib.request.urlopen(req, timeout=15).read().decode('utf-8', 'replace')
        risk = re.search(r'\.\.\.(.+?)\.\.\.', text, re.S)
        return {'ok': True, 'headline': ' '.join(risk.group(1).split())[:240] if risk else 'Outlook published; open SPC link for detail.',
                'url': 'https://www.spc.noaa.gov/products/outlook/day1otlk.html'}
    except Exception as e:
        return {'ok': False, 'headline': f'SPC outlook fetch failed ({type(e).__name__}); use the SPC link.', 'url': 'https://www.spc.noaa.gov/products/outlook/day1otlk.html'}

def build(records, generated_at):
    ref = datetime.fromisoformat(generated_at.replace('Z', '+00:00')) if generated_at else datetime.now(timezone.utc)
    permits = [r for r in records if r.get('type') in ('roof', 'siding') and r.get('lat') is not None]
    areas = defaultdict(list)
    for r in records:
        if r.get('type') in ('hail', 'wind') and r.get('city'):
            areas[r['city']].append(r)
    rows = []
    for city, evs in areas.items():
        hail = [magnitude(e['title'], 'hail') for e in evs if e['type'] == 'hail']
        wind = [magnitude(e['title'], 'wind') for e in evs if e['type'] == 'wind']
        max_hail = max([h for h in hail if h], default=None)
        max_wind = max([w for w in wind if w], default=None)
        dates = sorted(e['date'] for e in evs if e.get('date'))
        newest = dates[-1] if dates else None
        age_days = None
        if newest:
            age_days = max(0, (ref.date() - datetime.fromisoformat(newest).date()).days)
        lats = [e['lat'] for e in evs if e.get('lat') is not None]
        lngs = [e['lng'] for e in evs if e.get('lng') is not None]
        lat = sum(lats) / len(lats) if lats else None
        lng = sum(lngs) / len(lngs) if lngs else None
        near_permits = sum(1 for p in permits if lat is not None and miles(lat, lng, p['lat'], p['lng']) <= 25)
        # Hail-dominant score (owner rule): hail size 70 + hail frequency
        # 10 = hail 80/100, wind 5, hail recency 10, permits 5, rain 0.
        hail_dates = sorted(e['date'] for e in evs if e['type'] == 'hail' and e.get('date'))
        hail_age = None
        if hail_dates:
            hail_age = max(0, (ref.date() - datetime.fromisoformat(hail_dates[-1]).date()).days)
        parts = {
            'hail_size': round(interp(max_hail, [(0.75, 21), (1.0, 38.5), (1.25, 52.5), (1.5, 63), (2.0, 70)]), 1),
            'wind': round(interp(max_wind, [(50, 2), (60, 3.3), (75, 5)]), 1),
            'recency': round(10 if hail_age is not None and hail_age <= 30 else
                             max(0.0, 10 * (1 - (hail_age - 30) / 335)) if hail_age is not None else 0, 1),
            'frequency': round(interp(len(hail), [(1, 3), (3, 6), (5, 8), (8, 10)]), 1),
            'permit_density': round(interp(math.log10(near_permits + 1), [(0, 0), (1.04, 2), (1.71, 3.3), (2.3, 5)]), 1),
            'rain': 0,
        }
        score = round(min(100.0, sum(parts.values())), 1)
        tier = 'High' if score >= 55 else 'Medium' if score >= 35 else 'Watch'
        rows.append({
            'area': city, 'score': score, 'tier': tier, 'breakdown': parts,
            'max_hail_in': max_hail, 'max_wind_kt': max_wind,
            'hail_events': len(hail), 'wind_events': len(wind),
            'newest_event': newest, 'age_days': age_days,
            'permits_within_25mi': near_permits, 'lat': lat, 'lng': lng,
            'events': [{'title': e['title'], 'date': e.get('date'), 'type': e['type'],
                        'url': e.get('source_url') or e.get('bid_url')} for e in
                       sorted(evs, key=lambda x: x.get('date') or '', reverse=True)[:5]],
        })
    rows.sort(key=lambda r: -r['score'])
    return rows

def main():
    doc = json.loads((DATA / 'records.json').read_text(encoding='utf-8'))
    records = doc.get('records', [])
    generated = doc.get('generated_at')
    areas = build(records, generated)
    out = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'source_generated_at': generated,
        'method': ('Hail-dominant score 0-100 from public signals only: hail size 0-70 + '
                   'hail frequency 0-10 (hail = 80/100), wind 0-5, hail recency 0-10, '
                   'roof/siding permits within 25 mi 0-5, rain 0. This weight is not an '
                   'accuracy promise. Individual insurance claims are not public and are '
                   'not shown or estimated.'),
        'counts': {'areas': len(areas),
                   'hail_events': sum(1 for r in records if r.get('type') == 'hail'),
                   'wind_events': sum(1 for r in records if r.get('type') == 'wind'),
                   'roof_siding_permits': sum(1 for r in records if r.get('type') in ('roof', 'siding'))},
        'spc_day1_outlook': spc_outlook(),
        'links': LINKS,
        'areas': areas,
    }
    (DATA / 'storms.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(f"storms: {len(areas)} areas, top: " + ', '.join(f"{a['area']}={a['score']}" for a in areas[:5]))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
