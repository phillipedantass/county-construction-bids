"""Daily integrated update: collector -> indexer (merge/dedupe) -> report.

Run by GitHub Actions on a daily schedule (and manually). Snapshots the
previous datasets, runs backend/collector.py (public portals, merge/dedupe
into data/jobs.json), then backend/indexer.py (SAM/BidNet/permits/planning/
NOAA/DLI, dedupe, bid-link audit), and writes data/update_report.json +
data/update_report.md with new/removed counts and every error. A collector
failure is reported but does not block indexing the existing data; an
indexer failure fails the run. Nothing is invented: failed sources are
listed in the report.
"""
import json, os, re, subprocess, sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'

def load(name):
    try:
        return json.loads((DATA / name).read_text(encoding='utf-8'))
    except Exception:
        return {}

def ids(doc, *keys):
    rows = []
    if isinstance(doc, list):
        rows = doc
    else:
        for k in keys:
            if isinstance(doc.get(k), list):
                rows = doc[k]; break
    out = set()
    for r in rows:
        if isinstance(r, dict):
            out.add(str(r.get('id') or r.get('title') or ''))
    out.discard('')
    return out

def snapshot():
    return {
        'jobs': ids(load('jobs.json'), 'jobs'),
        'projects': ids(load('projects.json'), 'projects'),
        'records': ids(load('records.json'), 'records'),
    }

def run_step(label, script, errors, timeout=600):
    print(f'=== {label}: python3 backend/{script} ===', flush=True)
    try:
        p = subprocess.run([sys.executable, str(ROOT / 'backend' / script)], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        errors.append(f'{label} timed out after {timeout}s'); print(errors[-1], flush=True); return False
    tail = (p.stdout or '')[-3000:]
    if tail:
        print(tail, flush=True)
    if p.returncode != 0:
        err = (p.stderr or p.stdout or '').strip()[-1500:]
        errors.append(f'{label} failed (exit {p.returncode}): {err}')
        print(errors[-1], flush=True)
    return p.returncode == 0

CLEAN_TRADES = {'cleaning','light-duty-cleaner','janitorial','custodial',
                'commercial-cleaning','office-cleaning','laundry'}
CLEAN_TITLE = re.compile(r'light[- ]?duty|janitor|custodial|housekeep|'
                         r'cleaning services|facility cleaning|laundry', re.I)

def strip_cleaning():
    """House-cleaner/cleaning left Loyalty 2026-12-19 (separate site):
    remove cleaning records and trades from every published dataset so the
    daily collection can never reintroduce them. Forced rerun 2026-12-20
    at Phillipe's request to republish without waiting for the daily."""
    removed = 0
    for name, key in (('jobs.json', None), ('projects.json', 'projects'),
                      ('records.json', 'records')):
        path = DATA / name
        if not path.exists():
            continue
        doc = json.loads(path.read_text(encoding='utf-8'))
        rows = doc if isinstance(doc, list) else doc.get(key) or []
        kept = []
        for r in rows:
            trades = [t for t in (r.get('trades') or []) if t not in CLEAN_TRADES]
            title = str(r.get('title') or '')
            # Title/type alone also removes: BidNet rows arrive with no
            # trades, so requiring a cleaning trade let "Facility
            # Cleaning Services" survive in published data (2026-12-20).
            # Sewer/pipe/reservoir cleaning is construction, never removed.
            if (CLEAN_TITLE.search(title)
                    and not re.search(r'sewer|pipe|reservoir|duct|tank|grease',
                                      title, re.I)) \
                    or str(r.get('type') or '') in CLEAN_TRADES:
                removed += 1
                continue
            r['trades'] = trades
            kept.append(r)
        if isinstance(doc, list):
            doc = kept
        else:
            doc[key] = kept
            counts = doc.get('counts') or {}
            counts['total'] = len(kept)
            counts.pop('cleaning', None); counts.pop('sam_cleaning', None)
            if key == 'projects':
                counts['by_stage'] = dict(Counter(r.get('stage') for r in kept))
                sam = [r for r in kept if 'sam.gov' in str(r.get('source','')).lower()]
                counts['sam_gov'] = len(sam)
                counts['sam_open'] = sum(1 for r in sam if r.get('status') == 'open')
                if isinstance(counts.get('by_type'), dict):
                    counts['by_type'].pop('cleaning', None)
            doc['counts'] = counts
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + '\n',
                        encoding='utf-8')
    return removed


def main():
    before = snapshot()
    errors = []
    # Publish gate 1: unit tests. Broken code never ships new data.
    tests_ok = run_step('tests', '../tests/run_all.py', errors, timeout=300) \
        if (ROOT / 'tests' / 'run_all.py').exists() else True
    collector_ok = run_step('collector', 'collector.py', errors)
    indexer_ok = run_step('indexer', 'indexer.py', errors, timeout=900)
    # SAM.gov federal construction, MN + 200 mi, official public
    # daily extract (no API key); replaces stale SAM entries.
    sam_ok = run_step('sam', 'sam.py', errors, timeout=600) if indexer_ok else False
    storms_ok = run_step('storms', 'storms.py', errors, timeout=300) if indexer_ok else False
    # House-cleaner/cleaning removed from Loyalty 2026-12-19 (separate
    # site): strip from published datasets, then sync prospects tabs.
    cleaning_removed = strip_cleaning() if indexer_ok else 0
    prospects = {'counts': {}, 'dropped': []}
    if indexer_ok:
        sys.path.insert(0, str(ROOT / 'backend'))
        import prospects as prospects_mod
        prospects = prospects_mod.sync(ROOT)
    # Publish gate 2: validate counts/coverage/no-cleaning/prospects.
    validation = {'stats': {}, 'errors': []}
    if indexer_ok:
        import validate as validate_mod
        stats, verrs = validate_mod.validate(ROOT)
        validation = {'stats': stats, 'errors': verrs}
        errors += [f'validate: {e}' for e in verrs]
    # Publish copies: docs/data mirrors data/ (GitHub Pages + Cloudflare).
    import shutil
    docs_data = ROOT / 'docs' / 'data'; docs_data.mkdir(parents=True, exist_ok=True)
    for name in ('jobs.json','projects.json','records.json','storms.json','prospects.json','bid_link_audit.json','update_report.json','update_report.md'):
        src = DATA / name
        if src.exists(): shutil.copyfile(src, docs_data / name)
    # Existing rebuild-docs workflow wipes docs/ and copies a fixed file
    # list that omits storms.json; Vite copies frontend/public/** into
    # dist/, so staging storms there keeps the Storms tab published.
    pub_data = ROOT / 'frontend' / 'public' / 'data'
    pub_data.mkdir(parents=True, exist_ok=True)
    for name in ('storms.json', 'prospects.json', 'jobs.json',
                 'projects.json', 'records.json'):
        if (DATA / name).exists():
            shutil.copyfile(DATA / name, pub_data / name)
    after = snapshot()
    projects, records, audit = load('projects.json'), load('records.json'), load('bid_link_audit.json')
    for doc in (projects, records):
        for e in (doc.get('meta') or {}).get('errors') or []:
            if e not in errors:
                errors.append(e)
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'collector_ok': collector_ok,
        'indexer_ok': indexer_ok,
        'sam_ok': sam_ok,
        'sam_gov_records': (projects.get('counts') or {}).get('sam_gov'),
        'sam_open': (projects.get('counts') or {}).get('sam_open'),
        'storms_ok': storms_ok,
        'tests_ok': tests_ok,
        'cleaning_removed': cleaning_removed,
        'prospects': prospects,
        'validation': validation,
        'counts': {
            'jobs': len(after['jobs']),
            'projects': (projects.get('counts') or {}).get('total', len(after['projects'])),
            'records': (records.get('counts') or {}).get('total', len(after['records'])),
            'projects_by_stage': (projects.get('counts') or {}).get('by_stage', {}),
            'records_by_type': (records.get('counts') or {}).get('by_type', {}),
            'bid_link_audit': audit.get('counts', {}),
        },
        'new': {k: len(after[k] - before[k]) for k in after},
        'removed': {k: len(before[k] - after[k]) for k in after},
        'new_project_ids_sample': sorted(after['projects'] - before['projects'])[:50],
        'errors': errors,
    }
    DATA.mkdir(exist_ok=True)
    (DATA / 'update_report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    lines = ['# Loyalty daily update report', '',
             f"Generated: {report['generated_at']}",
             f"Collector: {'ok' if collector_ok else 'FAILED (see errors)'} · Indexer: {'ok' if indexer_ok else 'FAILED'}",
             f"Jobs: {report['counts']['jobs']} (+{report['new']['jobs']} new, -{report['removed']['jobs']} removed)",
             "SAM.gov federal MN+200mi construction: %s records, %s open (%s)" % ((projects.get('counts') or {}).get('sam_gov'), (projects.get('counts') or {}).get('sam_open'), 'ok' if sam_ok else 'FAILED'),
             f"Indexed projects: {report['counts']['projects']} (+{report['new']['projects']} new, -{report['removed']['projects']} removed) by stage {report['counts']['projects_by_stage']}",
             f"Storm/union records: {report['counts']['records']} (+{report['new']['records']} new, -{report['removed']['records']} removed) by type {report['counts']['records_by_type']}",
             f"Bid-link audit: {report['counts']['bid_link_audit']}",
             f"Prospects: Facebook {prospects['counts'].get('facebook')} / Nextdoor {prospects['counts'].get('nextdoor')} (dropped {len(prospects['dropped'])})",
             f"Cleaning records removed from Loyalty: {cleaning_removed}",
             f"Tests: {'ok' if tests_ok else 'FAILED'} · Validation: {'ok' if not validation['errors'] else 'FAILED'} {validation['stats']}",
             '', '## Errors']
    lines += [f'- {e}' for e in errors] or ['- none']
    md = '\n'.join(lines) + '\n'
    (DATA / 'update_report.md').write_text(md, encoding='utf-8')
    print(md, flush=True)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write(md)
    return 0 if (indexer_ok and tests_ok and not validation['errors']) else 1

if __name__ == '__main__':
    sys.exit(main())
