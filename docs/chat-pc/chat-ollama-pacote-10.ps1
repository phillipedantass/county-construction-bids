# PACOTE 10 ITENS - Chat do PC / Ollama - Phillipe
# Um paste no PowerShell. Log de sucesso/falha por item + fallback.
$ErrorActionPreference = "Continue"
$log = "$env:USERPROFILE\Desktop\chat-ollama-log.txt"
function Item($n,$nome,$ok,$detalhe){
  $s = if($ok){"OK  "}else{"FALHA"}
  $linha = "[$n/10] $s $nome - $detalhe"
  Write-Host $linha -ForegroundColor $(if($ok){"Green"}else{"Red"})
  Add-Content $log $linha
}
"" | Out-File $log -Encoding utf8
Write-Host "=== PACOTE 10 ITENS CHAT OLLAMA ===" -ForegroundColor Cyan

# 1 Tailscale ligado + IP
$tsIp = (tailscale ip -4 2>$null | Select-Object -First 1)
Item 1 "Tailscale" ([bool]$tsIp) "IP=$tsIp"

# 2 Matar conflito porta 11434 (proxy/Ollama velho)
$pids = netstat -ano | Select-String ":11434\s.*LISTENING" | ForEach-Object { ($_ -split "\s+")[-1] } | Sort-Object -Unique
foreach($p in $pids){ if($p -match "^\d+$"){ Stop-Process -Id $p -Force -ErrorAction SilentlyContinue } }
Get-Process ollama -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep 2
$livre = -not (netstat -ano | Select-String ":11434\s.*LISTENING")
Item 2 "Porta 11434 livre" $livre "PIDs mortos: $($pids -join ',')"

# 3 Variaveis permanentes
setx OLLAMA_HOST "127.0.0.1:11434" | Out-Null
setx OLLAMA_ORIGINS "*" | Out-Null
$env:OLLAMA_HOST = "127.0.0.1:11434"; $env:OLLAMA_ORIGINS = "*"
Item 3 "setx HOST/ORIGINS" $true "127.0.0.1:11434 / *"

# 4 Achar ollama.exe
$exe = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if(-not $exe){ $exe = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" }
Item 4 "ollama.exe" (Test-Path $exe) $exe

# 5 Subir Ollama serve
Start-Process $exe -ArgumentList "serve" -WindowStyle Hidden
Start-Sleep 5
Item 5 "Ollama serve subiu" ([bool](Get-Process ollama -ErrorAction SilentlyContinue)) "processo ollama"

# 6 Teste local
$local = $false
for($i=0;$i -lt 6 -and -not $local;$i++){
  try{ $r = Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 5; $local = [bool]$r.models }catch{ Start-Sleep 3 }
}
if(-not $local){ # fallback host 0.0.0.0
  Get-Process ollama -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 2
  $env:OLLAMA_HOST = "0.0.0.0:11434"; setx OLLAMA_HOST "0.0.0.0:11434" | Out-Null
  Start-Process $exe -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep 6
  try{ $r = Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 5; $local = [bool]$r.models }catch{}
}
Item 6 "Curl local /api/tags" $local "modelos: $($r.models.Count)"

# 7 Tailscale Serve HTTPS
tailscale serve --bg --https=443 http://127.0.0.1:11434 | Out-Null
$serve = tailscale serve status 2>$null | Out-String
Item 7 "Tailscale Serve" ($serve -match "11434") ($serve.Trim() -split "`n")[0]

# 8 Teste HTTPS MagicDNS
$dns = "desktop-963vfm0.tail2898ff.ts.net"
$https = $false
for($i=0;$i -lt 4 -and -not $https;$i++){
  try{ $r2 = Invoke-RestMethod "https://$dns/api/tags" -TimeoutSec 8; $https = [bool]$r2.models }catch{ Start-Sleep 3 }
}
Item 8 "HTTPS /api/tags" $https "https://$dns"

# 9 CORS preflight da pagina GitHub
$cors = $false; $det = ""
try{
  $resp = Invoke-WebRequest "https://$dns/api/chat" -Method Options -Headers @{
    "Origin"="https://phillipedantass.github.io"
    "Access-Control-Request-Method"="POST"
    "Access-Control-Request-Headers"="content-type"
  } -UseBasicParsing -TimeoutSec 8
  $acao = $resp.Headers["Access-Control-Allow-Origin"]
  $cors = [bool]$acao; $det = "Allow-Origin=$acao"
}catch{ $det = $_.Exception.Message }
Item 9 "CORS preflight" $cors $det

# 10 Geracao real + abre pagina
$gen = $false; $txt = ""
try{
  $body = @{model="qwen3:4b-instruct"; prompt="Diga apenas: oi mundo"; stream=$false} | ConvertTo-Json
  $g = Invoke-RestMethod "https://$dns/api/generate" -Method Post -Body $body -ContentType "application/json" -TimeoutSec 120
  $txt = $g.response; $gen = [bool]$txt
}catch{ $txt = $_.Exception.Message }
Item 10 "Ollama gerou" $gen $txt

Start-Process "https://phillipedantass.github.io/county-construction-bids/chat-pc/"
Write-Host ""
Write-Host "Log salvo em $log" -ForegroundColor Cyan
Write-Host "Pagina aberta. Tailscale ligado no celular e manda um oi." -ForegroundColor Cyan
if(-not ($local -and $https -and $cors -and $gen)){
  Write-Host "FALLBACK: confira itens FALHA no log, reinicie o PC e rode o pacote de novo." -ForegroundColor Yellow
}
