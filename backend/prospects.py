"""Prospects sync for the Loyalty board (Facebook / Nextdoor tabs).

The board is static (GitHub Pages / Cloudflare Pages), so prospects live in
data/prospects.json and are mirrored into the published docs/data/ copy by
the daily pipeline. This module is the automatic gatekeeper: every run it
normalizes, dedupes (by post URL), sorts newest-first, prunes stale posts
(>60 days), and drops anything that does not belong on Loyalty — cleaning /
house-cleaner requests (separate site, Phillipe 2026-12-19), contractor ads
without a real post link, and rows missing name/trade/date/detail/url.

Honest limit: Facebook groups and Nextdoor require a logged-in account
(Nextdoor also his Edge browser + US VPN), so no GitHub Actions job can
collect new posts by itself. Collection stays with the monitors; once a new
prospect lands in data/prospects.json, validation + publish are automatic.
"""
import json, re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
MAX_AGE_DAYS = 60
CLEANING = re.compile(r'light[- ]?duty|janitor|custodial|housekeep|house clean|'
                      r'cleaning service|building cleaning|facility cleaning|'
                      r'\bcleaner\b|\bcleaning\b', re.I)
HOSTS = {'facebook': ('facebook.com', 'www.facebook.com', 'm.facebook.com'),
         'nextdoor': ('nextdoor.com', 'www.nextdoor.com')}
FIELDS = ('name', 'trade', 'area', 'date', 'detail', 'budget', 'url', 'source')


def _date(v):
    for fmt in ('%m/%d/%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(str(v).strip(), fmt).replace(tzinfo=timezone.utc)
        except Exception:
            pass
    return None


def clean_rows(rows, kind, now=None):
    """Return (kept, dropped_reasons) for one prospect list."""
    now = now or datetime.now(timezone.utc)
    kept, dropped, seen = [], [], set()
    for r in rows or []:
        if not isinstance(r, dict):
            dropped.append('not-an-object'); continue
        row = {k: str(r.get(k) or '').strip() for k in FIELDS}
        if not row['area']:
            row['area'] = 'City not stated'
        if not row['budget']:
            row['budget'] = 'Not published'
        if not row['source']:
            row['source'] = 'Facebook' if kind == 'facebook' else 'Nextdoor'
        if not all(row[k] for k in ('name', 'trade', 'date', 'detail', 'url')):
            dropped.append(f"missing-fields:{row['name'] or row['url']}"); continue
        host = (urlparse(row['url']).hostname or '').lower()
        if host not in HOSTS[kind]:
            dropped.append(f"bad-host:{row['url']}"); continue
        if CLEANING.search(row['trade'] + ' ' + row['detail']):
            dropped.append(f"cleaning-excluded:{row['name']}"); continue
        d = _date(row['date'])
        if d is None:
            dropped.append(f"bad-date:{row['name']}"); continue
        if (now - d).days > MAX_AGE_DAYS:
            dropped.append(f"stale>{MAX_AGE_DAYS}d:{row['name']}"); continue
        key = row['url'].lower()
        if key in seen:
            dropped.append(f"duplicate:{row['url']}"); continue
        seen.add(key)
        kept.append(row)
    kept.sort(key=lambda r: _date(r['date']), reverse=True)
    return kept, dropped


def sync(root=ROOT, now=None):
    root = Path(root)
    path = root / 'data' / 'prospects.json'
    doc = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    out = {'generated_at': (now or datetime.now(timezone.utc)).isoformat(),
           'source_note': doc.get('source_note') or
           'Homeowner requests collected from Facebook/Nextdoor. Location '
           'labeled as published; Est. budgets are estimates. Cleaning/'
           'house-cleaner prospects are excluded from Loyalty (separate site).'}
    dropped = []
    for kind in ('facebook', 'nextdoor'):
        kept, drop = clean_rows(doc.get(kind), kind, now=now)
        out[kind] = kept
        dropped += [f'{kind}:{d}' for d in drop]
    out['counts'] = {k: len(out[k]) for k in ('facebook', 'nextdoor')}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n',
                    encoding='utf-8')
    return {'counts': out['counts'], 'dropped': dropped}


if __name__ == '__main__':
    print(json.dumps(sync(), indent=1))
