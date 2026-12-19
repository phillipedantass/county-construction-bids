# Loyalty — auto-atualização sem intervenção

Workflow real no GitHub: `.github/workflows/rebuild-docs.yml`
- Todo dia 08:17 America/Sao_Paulo (11:17 UTC) + a cada push em
  `frontend/**` ou `backend/**`.
- Roda `backend/daily_update.py`: testes unitários (gate) -> collector
  (cidades/condados) -> indexer (BidNet/permits/planning/NOAA/DLI) ->
  SAM.gov MN+200mi -> storms (hail 80/100) -> strip de cleaning/house-cleaner
  (saiu do Loyalty 2026-12-19, site separado) -> sync de prospects
  (`backend/prospects.py`: dedupe por URL, poda >60 dias, sem cleaning,
  só link real facebook.com/nextdoor.com) -> `validate.py` (gate: contagens,
  SAM com link direto, storms, 0 cleaning, prospects válidos; dado quebrado
  NÃO publica, último board bom fica no ar) -> relatório em
  `data/update_report.md`.
- Depois rebuilda o frontend pra `docs/` (inclui `docs/data/*.json` via
  `frontend/public/data/`) e commita `data + docs` como github-actions[bot].
  GitHub Pages publica sozinho: https://phillipedantass.github.io/county-construction-bids/
- As abas Nextdoor Prospect / Facebook Prospect leem `data/prospects.json`
  com cache desligado e rechecagem a cada 5 min: prospect novo publicado
  aparece sem rebuild e sem refresh manual.

## Limite real (não automatizável no GitHub Actions)
Facebook (grupos) e Nextdoor exigem conta logada; Nextdoor ainda exige o
Edge do Phillipe + VPN EUA. Nenhum job em nuvem coleta esses posts sozinho
sem violar login/ToS. A coleta continua nos monitores; assim que um prospect
novo entra em `data/prospects.json`, validação e publicação são automáticas.
Todo o resto (bids, SAM, cidades, storms, deploy GitHub Pages) já é 100%
automático, sem Muse e sem humano.

## Cloudflare — 1 clique único que falta
Cloudflare dashboard -> Workers & Pages -> loyalty-remodeling-bid-board ->
Settings -> Builds & deployments -> Connect to Git -> repo
county-construction-bids, branch main, output directory `docs`, sem build
command. Depois disso cada commit diário publica no Cloudflare sozinho.
Até lá, a fonte automática é o GitHub Pages acima.
