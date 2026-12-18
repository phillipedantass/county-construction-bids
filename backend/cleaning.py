"""Classify light-duty cleaner / janitorial work in every dataset.

Runs after collector+indexer+SAM in the daily pipeline so cleaning work
is searchable by trade and city no matter which source produced the
record (municipal/county/school/housing portals, BidNet, SAM.gov...).
Sewer/pipe/reservoir/grease cleaning is a different trade and is never
labelled building cleaning. Classification only adds trades; it never
invents records, dates or values.
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLEANING = re.compile(
    r"light[-\s]?duty|janitor|custodial|housekeeping|cleaning services|"
    r"building cleaning|facility cleaning", re.I)
NOT_BUILDING = re.compile(
    r"sewer|pipe cleaning|reservoir|grease trap|duct cleaning|tank cleaning", re.I)
TRADES = ("cleaning", "light-duty-cleaner", "janitorial", "custodial")


def classify_record(record):
    title = record.get("title") or ""
    blob = title + " " + (record.get("detail") or record.get("description") or "")
    if NOT_BUILDING.search(title) or not CLEANING.search(blob):
        return False
    trades = list(record.get("trades") or [])
    changed = False
    for trade in TRADES:
        if trade not in trades:
            trades.append(trade)
            changed = True
    record["trades"] = trades
    return changed


def classify_file(path, key):
    path = Path(path)
    if not path.exists():
        return {"path": str(path), "classified": 0, "total_cleaning": 0}
    doc = json.loads(path.read_text(encoding="utf-8"))
    rows = doc.get(key, []) if isinstance(doc, dict) else doc
    changed = sum(1 for r in rows if isinstance(r, dict) and classify_record(r))
    total = sum(1 for r in rows if isinstance(r, dict)
                and "cleaning" in (r.get("trades") or []))
    if isinstance(doc, dict) and isinstance(doc.get("counts"), dict):
        doc["counts"]["cleaning"] = total
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return {"path": str(path), "classified": changed, "total_cleaning": total}


def main(argv=None):
    targets = [("data/projects.json", "projects"), ("docs/data/projects.json", "projects"),
               ("data/jobs.json", "jobs"), ("docs/data/jobs.json", "jobs"),
               ("data/records.json", "records"), ("docs/data/records.json", "records")]
    for rel, key in targets:
        path = ROOT / rel
        if path.exists():
            print(json.dumps(classify_file(path, key)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
