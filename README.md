# County Construction MN — Public Works Bid Board

Public bid opportunities within 100 miles of Minneapolis, with map, search,
filters by city/trade/value/distance/closing date, and full detail for each
project (bid date, walkthrough, closing, award, value, trades, official source).

Prepared for Loyalty Remodeling.

## Live site
GitHub Pages serves the static build in `docs/` (data in `docs/data/jobs.json`).

## Run locally (full version with live collection)
```bash
cd frontend && npm install && npm run build && cd ..
python3 backend/app.py        # http://localhost:8000
```
Backend: Python standard library only. It serves the API, the frontend, and
collects from official public portals (Met Council, QuestCDN detail pages,
MnDOT), deduplicating and preserving saved stars/notes.

## Rebuild the static site
```bash
cd frontend && npm run build && cd ..
rm -rf docs && cp -r frontend/dist docs && mkdir -p docs/data && cp data/jobs.json docs/data/
touch docs/.nojekyll
```

## Tests
```bash
python3 -m unittest discover tests -v
```

Always confirm deadlines and addenda on the owner's official portal before bidding.
