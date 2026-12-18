# Deploy automático — falta 1 autorização única

O pipeline está pronto neste pacote/repo local:
`.github/workflows/daily-update.yml` roda todo dia 08:17 (America/Sao_Paulo):
testes -> collector (cidades/condados) -> indexer (BidNet/permits/planning/
NOAA/DLI) -> SAM.gov (MN + 200mi, construção + cleaning) -> classificação
cleaning/light-duty em todas as fontes/cidades -> storms (hail 80/100) ->
validate.py (dado quebrado/colapsado NÃO publica) -> rebuild frontend só
se mudou -> commit só se mudou -> GitHub Pages atualiza sozinho.

## O único clique que falta (escolha 1 caminho)
O push automático hoje retorna 403 "Resource not accessible by integration":
o repo `phillipedantass/county-construction-bids` está fora da seleção do
GitHub App do Muse. Para liberar:
1. Abra https://github.com/apps/meta-muse-ai/installations/new
2. Selecione a conta phillipedantass e marque o repositório
   `county-construction-bids` (Only select repositories).
3. Avise no chat: "liberei o repo" — o push + primeiro run são feitos e
   verificados sem você mexer em mais nada.

## Cloudflare automático (depois do push, 1 clique, sem token)
Cloudflare dashboard -> Workers & Pages -> loyalty-remodeling-bid-board ->
Settings -> Builds & deployments -> Connect to Git -> repo
county-construction-bids, branch main, build output directory `docs`,
sem build command. Cada commit diário publica no Cloudflare sozinho.
Alternativa: secrets CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID no repo
(o workflow já tem o passo wrangler condicional). Nunca mande token no chat.

## Fallback funcionando hoje
Cloudflare já está atualizado manualmente nesta rodada (SAM 24, cleaning,
storms hail-80). Enquanto a autorização não vem, o pacote
`loyalty-pipeline-automatico.zip` contém todos os arquivos para push pelo
PC/Claude: extrair sobre o clone do repo, commit, push. O workflow passa
a rodar sozinho a partir daí (GitHub Pages imediato; Cloudflare após o
Connect to Git acima).
