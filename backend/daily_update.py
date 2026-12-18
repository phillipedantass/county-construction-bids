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
import json, os, subprocess, sys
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

def main():
    before = snapshot()
    errors = []
    collector_ok = run_step('collector', 'collector.py', errors)
    indexer_ok = run_step('indexer', 'indexer.py', errors, timeout=900)
    # SAM.gov federal construction+cleaning, MN + 200 mi, official public
    # daily extract (no API key); replaces stale SAM entries.
    sam_ok = run_step('sam', 'sam.py', errors, timeout=600) if indexer_ok else False
    # Light-duty cleaner/janitorial classification across every source/city.
    cleaning_ok = run_step('cleaning', 'cleaning.py', errors, timeout=120) if indexer_ok else False
    storms_ok = run_step('storms', 'storms.py', errors, timeout=300) if indexer_ok else False
    # Publish copies: docs/data mirrors data/ (GitHub Pages + Cloudflare).
    import shutil
    docs_data = ROOT / 'docs' / 'data'; docs_data.mkdir(parents=True, exist_ok=True)
    for name in ('jobs.json','projects.json','records.json','storms.json','bid_link_audit.json'):
        src = DATA / name
        if src.exists(): shutil.copyfile(src, docs_data / name)
    # Existing rebuild-docs workflow wipes docs/ and copies a fixed file
    # list that omits storms.json; Vite copies frontend/public/** into
    # dist/, so staging storms there keeps the Storms tab published.
    pub_data = ROOT / 'frontend' / 'public' / 'data'
    pub_data.mkdir(parents=True, exist_ok=True)
    if (DATA / 'storms.json').exists():
        shutil.copyfile(DATA / 'storms.json', pub_data / 'storms.json')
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
        'sam_cleaning': (projects.get('counts') or {}).get('sam_cleaning'),
        'cleaning_ok': cleaning_ok,
        'cleaning_records': (projects.get('counts') or {}).get('cleaning'),
        'storms_ok': storms_ok,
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
             "SAM.gov federal MN+200mi construction+cleaning: %s records, %s open, %s cleaning (%s)" % ((projects.get('counts') or {}).get('sam_gov'), (projects.get('counts') or {}).get('sam_open'), (projects.get('counts') or {}).get('sam_cleaning'), 'ok' if sam_ok else 'FAILED'),
             "Cleaning/light-duty classified: %s records (%s)" % ((projects.get('counts') or {}).get('cleaning'), 'ok' if cleaning_ok else 'FAILED'),
             f"Indexed projects: {report['counts']['projects']} (+{report['new']['projects']} new, -{report['removed']['projects']} removed) by stage {report['counts']['projects_by_stage']}",
             f"Storm/union records: {report['counts']['records']} (+{report['new']['records']} new, -{report['removed']['records']} removed) by type {report['counts']['records_by_type']}",
             f"Bid-link audit: {report['counts']['bid_link_audit']}", '', '## Errors']
    lines += [f'- {e}' for e in errors] or ['- none']
    md = '\n'.join(lines) + '\n'
    (DATA / 'update_report.md').write_text(md, encoding='utf-8')
    print(md, flush=True)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write(md)
    return 0 if indexer_ok else 1

if __name__ == '__main__':
    sys.exit(main())
