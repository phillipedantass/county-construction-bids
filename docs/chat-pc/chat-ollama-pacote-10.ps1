# PACOTE 10 ITENS v2 - Chat do PC / Ollama - Phillipe
# Fix v2: 403 via MagicDNS = Ollama em 127.0.0.1 rejeita Host externo.
# HOST 0.0.0.0 + ORIGINS *, Serve proxy 127.0.0.1, geracao local,
# HTTPS com retry longo (cert do Serve demora a provisionar).
$ErrorActionPreference = "Continue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$log = "$env:USERPROFILE\Desktop\chat-ollama-log.txt"
$dns = "desktop-963vfm0.tail2898ff.ts.net"
function Item($n,$nome,$ok,$detalhe){
  $s = if($ok){"OK  "}else{"FALHA"}
  $linha = "[$n/10] $s $nome - $detalhe"
  Write-Host $linha -ForegroundColor $(if($ok){"Green"}else{"Red"})
  Add-Content $log $linha
}
"" | Out-File $log -Encoding utf8
Write-Host "=== PACOTE 10 ITENS CHAT OLLAMA v2 ===" -ForegroundColor Cyan

# 1 Tailscale ligado + IP
$tsIp = (tailscale ip -4 2>$null | Select-Object -First 1)
Item 1 "Tailscale" ([bool]$tsIp) "IP=$tsIp"

# 2 Matar conflito porta 11434 (proxy/Ollama app/serve velhos)
$pids = netstat -ano | Select-String ":11434\s.*LISTENING" | ForEach-Object { ($_ -split "\s+")[-1] } | Sort-Object -Unique
foreach($p in $pids){ if($p -match "^\d+$"){ Stop-Process -Id $p -Force -ErrorAction SilentlyContinue } }
Get-Process "ollama*" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
for($i=0;$i -lt 10;$i++){
  if(-not (netstat -ano | Select-String ":11434\s.*LISTENING")){ break }
  Start-Sleep 2
}
$livre = -not (netstat -ano | Select-String ":11434\s.*LISTENING")
Item 2 "Porta 11434 livre" $livre "PIDs mortos: $($pids -join ',')"

# 3 Variaveis permanentes - 0.0.0.0 aceita Host do MagicDNS (fix 403)
setx OLLAMA_HOST "0.0.0.0:11434" | Out-Null
setx OLLAMA_ORIGINS "*" | Out-Null
$env:OLLAMA_HOST = "0.0.0.0:11434"; $env:OLLAMA_ORIGINS = "*"
Item 3 "setx HOST/ORIGINS" $true "0.0.0.0:11434 / *"

# 4 Achar ollama.exe
$exe = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if(-not $exe){ $exe = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" }
Item 4 "ollama.exe" (Test-Path $exe) $exe

# 5 Subir Ollama serve (env novo, sem app da bandeja)
Start-Process $exe -ArgumentList "serve" -WindowStyle Hidden
Start-Sleep 5
Item 5 "Ollama serve subiu" ([bool](Get-Process ollama -ErrorAction SilentlyContinue)) "processo ollama"

# 6 Teste local /api/tags
$local = $false; $r = $null
for($i=0;$i -lt 10 -and -not $local;$i++){
  try{ $r = Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 5; $local = [bool]$r.models }catch{ Start-Sleep 3 }
}
Item 6 "Local /api/tags" $local "modelos: $($r.models.Count)"

# 7 Tailscale Serve HTTPS -> proxy 127.0.0.1:11434 (reset antes)
tailscale serve --https=443 off 2>$null | Out-Null
Start-Sleep 2
tailscale serve --bg --https=443 http://127.0.0.1:11434 | Out-Null
$serve = tailscale serve status 2>$null | Out-String
Item 7 "Tailscale Serve" ($serve -match "127.0.0.1:11434") (($serve.Trim() -split "`n") -join " | ")

# 8 HTTPS MagicDNS com retry longo (cert provisionando) + codigo HTTP
$https = $false; $code = "000"
for($i=0;$i -lt 15 -and -not $https;$i++){
  $code = (& curl.exe -s -o NUL -w "%{http_code}" --max-time 10 "https://$dns/api/tags" 2>$null)
  if($code -eq "200"){ $https = $true } else { Start-Sleep 4 }
}
Item 8 "HTTPS /api/tags" $https "https://$dns HTTP $code"

# 9 CORS preflight da pagina GitHub (via HTTPS, igual navegador)
$cors = $false; $det = ""
try{
  $resp = Invoke-WebRequest "https://$dns/api/chat" -Method Options -Headers @{
    "Origin"="https://phillipedantass.github.io"
    "Access-Control-Request-Method"="POST"
    "Access-Control-Request-Headers"="content-type"
  } -UseBasicParsing -TimeoutSec 10
  $acao = $resp.Headers["Access-Control-Allow-Origin"]
  $cors = [bool]$acao; $det = "Allow-Origin=$acao"
}catch{ $det = $_.Exception.Message }
Item 9 "CORS preflight" $cors $det

# 10 Geracao LOCAL (prova Ollama) + geracao HTTPS (prova caminho da pagina)
$body = @{model="qwen3:4b-instruct"; prompt="Diga apenas: oi mundo"; stream=$false} | ConvertTo-Json
$genLocal = $false; $txt = ""
try{
  $g = Invoke-RestMethod "http://127.0.0.1:11434/api/generate" -Method Post -Body $body -ContentType "application/json" -TimeoutSec 180
  $txt = $g.response; $genLocal = [bool]$txt
}catch{ $txt = $_.Exception.Message }
$genHttps = $false; $txtH = ""
try{
  $g2 = Invoke-RestMethod "https://$dns/api/generate" -Method Post -Body $body -ContentType "application/json" -Headers @{"Origin"="https://phillipedantass.github.io"} -TimeoutSec 180
  $txtH = $g2.response; $genHttps = [bool]$txtH
}catch{ $txtH = $_.Exception.Message }
Item 10 "Ollama gerou" ($genLocal -and $genHttps) "local=$genLocal [$txt] https=$genHttps [$txtH]"

Start-Process "https://phillipedantass.github.io/county-construction-bids/chat-pc/"
Write-Host ""
Write-Host "Log salvo em $log" -ForegroundColor Cyan
Write-Host "Pagina aberta. Tailscale ligado no celular e manda um oi." -ForegroundColor Cyan
if(-not ($local -and $https -and $cors -and $genLocal -and $genHttps)){
  Write-Host "FALLBACK: confira itens FALHA no log e me cola o log." -ForegroundColor Yellow
}
