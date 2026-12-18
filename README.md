# County Construction MN — Public Works Bid Board

Public bid opportunities within 100 miles of Minneapolis, with map, search,
filters by city/trade/value/distance/closing date, and full detail for each
project (bid date, walkthrough, closing, award, value, trades, official source).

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

## SAM.gov federal data
`backend/sam.py` streams the official SAM.gov Data Services public daily
extract (ContractOpportunitiesFullCSV.csv, no API key/login) and filters to
all of Minnesota plus WI/IA/ND/SD cities within 200 mi of Minneapolis
(state/distance labelled), construction (NAICS 236/238, 237110, 237310,
PSC Y/Z), building maintenance and cleaning / light-duty cleaner work
(NAICS 561720, PSC S201/S299, janitorial/custodial/housekeeping keywords).
Open + planning notices, solicitations closed within 12 months and awards
within 24 months (post-bid labelled); amendments deduped; value is only
the published award amount. UI: "SAM.gov federal" chip, "Cleaning / light
duty" chip, or search SAM / cleaner / janitorial / custodial / light duty
(synonyms, every city). `backend/cleaning.py` classifies cleaning work
from every other source too.

## Automatic daily pipeline (no manual deploy)
`.github/workflows/daily-update.yml` runs daily 08:17 America/Sao_Paulo
(and on manual dispatch): unit tests -> collector (city/county portals)
-> indexer (BidNet/permits/planning/NOAA/DLI) -> SAM.gov -> cleaning
classification -> storms -> `backend/validate.py` publish gate (broken
or collapsed data never ships) -> frontend rebuild only if source
changed -> commit only if something changed. GitHub Pages then serves
the new `docs/` automatically.

Cloudflare Pages (loyalty-remodeling-bid-board.pages.dev) updates with
zero further work after ONE of these one-time setups:
1. Preferred, no token: Cloudflare dashboard -> Workers & Pages ->
   loyalty-remodeling-bid-board -> Settings -> Builds & deployments ->
   Connect to Git -> choose this repo, production branch `main`,
   build output directory `docs`, no build command. Every pipeline
   commit then deploys to Cloudflare automatically.
2. Or add repo secrets `CLOUDFLARE_API_TOKEN` (Pages Edit) and
   `CLOUDFLARE_ACCOUNT_ID`; the workflow's wrangler step then deploys.
