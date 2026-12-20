"""Publish gate for the daily pipeline: broken data never ships.

Fails (exit 1) when a dataset is missing/unparseable, counts collapse
versus the previously committed data (>60% drop), SAM.gov
coverage disappears, or SAM records lack direct sam.gov links. The
GitHub Actions workflow runs this before committing/deploying, so a
failed collection leaves the last good board live.
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(rel):
    path = ROOT / rel
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def rows(doc, key):
    if isinstance(doc, list):
        return doc
    return (doc or {}).get(key) or []


def validate(root=ROOT):
    global ROOT
    ROOT = Path(root)
    errors, stats = [], {}
    jobs = rows(load("data/jobs.json"), "jobs")
    projects_doc = load("data/projects.json")
    projects = rows(projects_doc, "projects")
    records = rows(load("data/records.json"), "records")
    storms = load("data/storms.json") or {}
    stats.update(jobs=len(jobs), projects=len(projects), records=len(records))
    if len(jobs) < 100:
        errors.append(f"jobs collapsed: {len(jobs)} < 100")
    if len(projects) < 400:
        errors.append(f"projects collapsed: {len(projects)} < 400")
    if len(records) < 100:
        errors.append(f"records collapsed: {len(records)} < 100")
    sam = [p for p in projects if "sam.gov" in str(p.get("source", "")).lower()]
    stats["sam"] = len(sam)
    stats["sam_open"] = sum(1 for p in sam if p.get("status") == "open")
    if len(sam) < 10:
        errors.append(f"SAM.gov coverage lost: {len(sam)} < 10")
    bad_links = [p.get("title") for p in sam
                 if "sam.gov/opp/" not in str(p.get("bid_url", ""))]
    if bad_links:
        errors.append(f"SAM records without direct link: {bad_links[:3]}")
    areas = storms.get("areas") or storms.get("counties") or []
    stats["storm_areas"] = len(areas) if isinstance(areas, list) else 0
    if stats["storm_areas"] < 10:
        errors.append(f"storm areas collapsed: {stats['storm_areas']} < 10")
    # Loyalty has no cleaning/house-cleaner (separate site, 2026-12-19).
    import re as _re
    _ct = _re.compile(r'light[- ]?duty|janitor|custodial|housekeep|'
                      r'cleaning services|facility cleaning|laundry', _re.I)
    clean = [p.get('title') for p in projects
             if set(p.get('trades') or []) & {'cleaning','light-duty-cleaner',
             'janitorial','custodial','commercial-cleaning','office-cleaning'}
             or str(p.get('type') or '') in {'cleaning','light-duty-cleaner',
             'janitorial','custodial','commercial-cleaning','office-cleaning',
             'laundry'}
             or (_ct.search(str(p.get('title') or ''))
                 and not _re.search(r'sewer|pipe|reservoir|duct|tank|grease',
                                    str(p.get('title') or ''), _re.I))]
    stats['cleaning_records'] = len(clean)
    if clean:
        errors.append(f'cleaning records on Loyalty: {clean[:3]}')
    # Prospects tabs: real post links only, no cleaning, both tabs present.
    prosp = load('data/prospects.json') or {}
    for kind, host in (('facebook', 'facebook.com'), ('nextdoor', 'nextdoor.com')):
        rows_p = prosp.get(kind) or []
        stats[f'prospects_{kind}'] = len(rows_p)
        if not rows_p:
            errors.append(f'prospects {kind} empty')
        for r in rows_p:
            if host not in str(r.get('url', '')):
                errors.append(f'prospect {kind} bad url: {r.get("url")}')
            if 'clean' in str(r.get('trade', '')).lower():
                errors.append(f'cleaning prospect on Loyalty: {r.get("name")}')
    # No silent >30% drop versus the docs/ copy of the last publish.
    prev = rows(load("docs/data/projects.json"), "projects")
    if prev and len(projects) < 0.4 * len(prev):
        errors.append(f"projects dropped {len(prev)} -> {len(projects)} (>60%)")
    return stats, errors


def main():
    stats, errors = validate()
    print(json.dumps({"stats": stats, "errors": errors}, indent=1))
    if errors:
        print("VALIDATION FAILED - not publishing", file=sys.stderr)
        return 1
    print("validation ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
