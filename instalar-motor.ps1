# Ultra Studio - Motor de Render (RTX 4080 Super 16GB)
# Comando unico no PowerShell:
#   irm https://raw.githubusercontent.com/phillipedantass/ultra-studio/main/motor-render/instalar-motor.ps1 | iex
# Baixa/atualiza ComfyUI portable + nos GGUF/VideoHelperSuite + Wan2.2 I2V A14B
# GGUF Q5_K_M + UMT5 + VAE (download retoma), verifica tudo e inicia na 8188.
# ASCII puro de proposito: PowerShell 5.1 nao quebra acento.

$ErrorActionPreference = 'Continue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Host.UI.RawUI.WindowTitle = 'Ultra Studio - Motor de Render'

function Log($msg) {
    $linha = '[{0}] {1}' -f (Get-Date -Format 'HH:mm:ss'), $msg
    Write-Host $linha -ForegroundColor Cyan
    if ($script:LogFile) { Add-Content -Path $script:LogFile -Value $linha -Encoding UTF8 }
}
function Ok($msg)   { Write-Host ('[OK] ' + $msg) -ForegroundColor Green }
function Aviso($msg){ Write-Host ('[AVISO] ' + $msg) -ForegroundColor Yellow }
function Falha($msg){
    Write-Host ''
    Write-Host ('[ERRO] ' + $msg) -ForegroundColor Red
    Write-Host 'Rode o mesmo comando de novo: o download RETOMA de onde parou.' -ForegroundColor Yellow
    if ($script:LogFile) { Write-Host ('Log completo: ' + $script:LogFile) }
    throw $msg
}

Write-Host '============================================================'
Write-Host ' ULTRA STUDIO - MOTOR DE RENDER (RTX 4080 Super)'
Write-Host ' ComfyUI + Wan2.2 I2V A14B GGUF Q5_K_M 720p | ~30,7 GB total'
Write-Host ' Pode fechar e rodar de novo: download RETOMA.'
Write-Host '============================================================'

# --- 1. Achar instalacao existente (pra retomar) ou criar nova no Desktop ---
$candidatos = @(
    (Join-Path $env:USERPROFILE 'Desktop\ultra-studio-main\motor-render'),
    (Join-Path $env:USERPROFILE 'Desktop\motor-render'),
    (Join-Path $env:USERPROFILE 'Downloads\ultra-studio-main\motor-render'),
    (Join-Path $env:USERPROFILE 'Documents\ultra-studio-main\motor-render'),
    (Join-Path (Get-Location).Path 'motor-render'),
    (Get-Location).Path
)
$Base = $null
foreach ($c in $candidatos) {
    if (Test-Path (Join-Path $c 'UltraStudioRender')) { $Base = $c; break }
}
if (-not $Base) {
    $Base = Join-Path $env:USERPROFILE 'Desktop\ultra-studio-main\motor-render'
    New-Item -ItemType Directory -Force -Path $Base | Out-Null
    Log "Instalacao nova em: $Base"
} else {
    Log "Instalacao existente encontrada, retomando: $Base"
}
$Root  = Join-Path $Base 'UltraStudioRender'
$Dl    = Join-Path $Root 'downloads'
$Port  = Join-Path $Root 'ComfyUI_windows_portable'
$Comfy = Join-Path $Port 'ComfyUI'
$Py    = Join-Path $Port 'python_embeded\python.exe'
New-Item -ItemType Directory -Force -Path $Dl | Out-Null
$script:LogFile = Join-Path $Base 'instalar.log'
Log "Log: $script:LogFile"

if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) { Falha 'curl.exe nao encontrado. Atualize o Windows.' }
if (-not (Get-Command tar.exe  -ErrorAction SilentlyContinue)) { Falha 'tar.exe nao encontrado. Atualize o Windows.' }

# --- 2. Parar Comfy vazio/velho na 8188 (senao nos novos nao carregam) ---
try {
    $ouvindo = Get-NetTCPConnection -LocalPort 8188 -State Listen -ErrorAction Stop
    foreach ($o in $ouvindo) {
        $proc = Get-Process -Id $o.OwningProcess -ErrorAction SilentlyContinue
        if ($proc -and $proc.ProcessName -match 'python') {
            Log "Parando Comfy antigo na 8188 (PID $($proc.Id)) pra instalar nos/modelos..."
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
            Start-Sleep -Seconds 2
        }
    }
} catch { }

# --- 3. Download com resume + verificacao de tamanho minimo ---
function Baixar($Url, $Destino, $MinBytes, $Nome) {
    if ((Test-Path $Destino) -and ((Get-Item $Destino).Length -ge $MinBytes)) {
        Ok "$Nome ja baixado ($([math]::Round((Get-Item $Destino).Length/1GB,2)) GB), pulando."
        return
    }
    $part = $Destino + '.part'
    if ((Test-Path $Destino) -and -not (Test-Path $part)) {
        Move-Item $Destino $part -Force   # arquivo truncado vira .part e retoma
    }
    Log "Baixando $Nome ..."
    & curl.exe -L --fail --retry 10 --retry-delay 5 -C - --progress-bar -o $part $Url
    if ($LASTEXITCODE -ne 0) { Falha "Download falhou: $Nome (curl $LASTEXITCODE)" }
    if (-not (Test-Path $part) -or (Get-Item $part).Length -lt $MinBytes) {
        Falha "$Nome veio menor que o esperado. Rode de novo pra retomar/completar."
    }
    Move-Item $part $Destino -Force
    Ok "$Nome pronto ($([math]::Round((Get-Item $Destino).Length/1GB,2)) GB)."
}

Baixar 'https://github.com/Comfy-Org/ComfyUI/releases/latest/download/ComfyUI_windows_portable_nvidia.7z' `
       (Join-Path $Dl 'ComfyUI_windows_portable_nvidia.7z') 1400000000 'ComfyUI portable NVIDIA'

if (-not (Test-Path (Join-Path $Comfy 'main.py'))) {
    Log 'Extraindo ComfyUI portable...'
    & tar.exe -xf (Join-Path $Dl 'ComfyUI_windows_portable_nvidia.7z') -C $Root
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $Comfy 'main.py'))) {
        Falha 'Extracao do ComfyUI falhou. Instale o 7-Zip, extraia o .7z em UltraStudioRender e rode de novo.'
    }
}
Ok 'ComfyUI extraido.'

foreach ($d in @('models\unet','models\text_encoders','models\vae','models\loras','input','output','custom_nodes','user\default\workflows')) {
    New-Item -ItemType Directory -Force -Path (Join-Path $Comfy $d) | Out-Null
}

# --- 4. Modelos Wan2.2 Q5_K_M + UMT5 + VAE ---
Baixar 'https://huggingface.co/QuantStack/Wan2.2-I2V-A14B-GGUF/resolve/main/HighNoise/Wan2.2-I2V-A14B-HighNoise-Q5_K_M.gguf' `
       (Join-Path $Comfy 'models\unet\Wan2.2-I2V-A14B-HighNoise-Q5_K_M.gguf') 9000000000 'Wan2.2 HighNoise Q5_K_M'
Baixar 'https://huggingface.co/QuantStack/Wan2.2-I2V-A14B-GGUF/resolve/main/LowNoise/Wan2.2-I2V-A14B-LowNoise-Q5_K_M.gguf' `
       (Join-Path $Comfy 'models\unet\Wan2.2-I2V-A14B-LowNoise-Q5_K_M.gguf') 9000000000 'Wan2.2 LowNoise Q5_K_M'
Baixar 'https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors' `
       (Join-Path $Comfy 'models\text_encoders\umt5_xxl_fp8_e4m3fn_scaled.safetensors') 6000000000 'UMT5-XXL FP8'
Baixar 'https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan_2.1_vae.safetensors' `
       (Join-Path $Comfy 'models\vae\wan_2.1_vae.safetensors') 200000000 'Wan VAE'

# --- 5. Nos customizados: GGUF (UnetLoaderGGUF) + VideoHelperSuite ---
function Instalar-No($Nome, $Url, $PastaExtraida) {
    $destino = Join-Path $Comfy ('custom_nodes\' + $Nome)
    if (Test-Path (Join-Path $destino '__init__.py')) { Ok "No $Nome ja instalado."; return }
    if (Test-Path $destino) { Remove-Item $destino -Recurse -Force }
    $zip = Join-Path $Dl ($Nome + '.zip')
    Log "Baixando no $Nome ..."
    & curl.exe -L --fail --retry 5 --progress-bar -o $zip $Url
    if ($LASTEXITCODE -ne 0) { Falha "Download do no $Nome falhou." }
    $tmp = Join-Path $Dl ($Nome + '-tmp')
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive -Path $zip -DestinationPath $tmp -Force
    $extraida = Join-Path $tmp $PastaExtraida
    if (-not (Test-Path (Join-Path $extraida '__init__.py'))) { Falha "No $Nome extraiu sem __init__.py." }
    Move-Item $extraida $destino
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Ok "No $Nome instalado."
}
Instalar-No 'ComfyUI-GGUF' 'https://github.com/city96/ComfyUI-GGUF/archive/refs/heads/main.zip' 'ComfyUI-GGUF-main'
Instalar-No 'ComfyUI-VideoHelperSuite' 'https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite/archive/refs/heads/main.zip' 'ComfyUI-VideoHelperSuite-main'

if (-not (Test-Path $Py)) { Falha "python_embeded nao encontrado: $Py" }
Log 'Instalando dependencias Python dos nos (gguf, sentencepiece, protobuf, VHS)...'
& $Py -m pip install --quiet --upgrade gguf sentencepiece protobuf
if ($LASTEXITCODE -ne 0) { Falha 'pip install gguf/sentencepiece/protobuf falhou.' }
$vhsReq = Join-Path $Comfy 'custom_nodes\ComfyUI-VideoHelperSuite\requirements.txt'
if (Test-Path $vhsReq) {
    & $Py -m pip install --quiet -r $vhsReq
    if ($LASTEXITCODE -ne 0) { Aviso 'pip do VideoHelperSuite retornou erro; seguindo pra verificacao real no Comfy.' }
}
& $Py -c 'import gguf; print("gguf ok")'
if ($LASTEXITCODE -ne 0) { Falha 'Modulo gguf nao importa no python_embeded.' }
Ok 'Dependencias Python ok.'

# Workflow pronto pra fila
try {
    Invoke-WebRequest -UseBasicParsing `
      -Uri 'https://raw.githubusercontent.com/phillipedantass/ultra-studio/main/motor-render/workflows/anime-dark-hunter-720p.json' `
      -OutFile (Join-Path $Comfy 'user\default\workflows\anime-dark-hunter-720p.json')
    Ok 'Workflow anime-dark-hunter-720p.json atualizado.'
} catch { Aviso 'Nao baixou o workflow (sem internet pro GitHub?); motor sobe mesmo assim.' }

# --- 6. Firewall: 8188 SO pra rede Tailscale ---
& netsh.exe advfirewall firewall delete rule name='UltraStudio ComfyUI 8188 Tailscale' | Out-Null
& netsh.exe advfirewall firewall add rule name='UltraStudio ComfyUI 8188 Tailscale' dir=in action=allow protocol=TCP localport=8188 remoteip=100.64.0.0/10 | Out-Null
if ($LASTEXITCODE -ne 0) { Aviso 'Firewall nao aplicado (rode PowerShell como administrador uma vez se o Muse nao alcancar).' }
else { Ok 'Firewall: 8188 liberada so pra Tailscale (100.64.0.0/10).' }

# --- 7. Iniciar Comfy e VERIFICAR de verdade (no GGUF + modelos visiveis) ---
$logOut = Join-Path $Base 'comfy.log'
$logErr = Join-Path $Base 'comfy-erro.log'
Log 'Iniciando ComfyUI na porta 8188...'
$proc = Start-Process -FilePath $Py -PassThru -WindowStyle Hidden -WorkingDirectory $Port `
    -ArgumentList @('-s', (Join-Path $Comfy 'main.py'), '--windows-standalone-build', '--listen', '0.0.0.0', '--port', '8188', '--preview-method', 'auto') `
    -RedirectStandardOutput $logOut -RedirectStandardError $logErr

$pronto = $false
for ($i = 1; $i -le 48; $i++) {
    Start-Sleep -Seconds 5
    if ($proc.HasExited) { break }
    try {
        $gguf = Invoke-RestMethod -Uri 'http://127.0.0.1:8188/object_info/UnetLoaderGGUF' -TimeoutSec 5
        $clip = Invoke-RestMethod -Uri 'http://127.0.0.1:8188/object_info/CLIPLoader' -TimeoutSec 5
        $vae  = Invoke-RestMethod -Uri 'http://127.0.0.1:8188/object_info/VAELoader' -TimeoutSec 5
        $vhs  = Invoke-RestMethod -Uri 'http://127.0.0.1:8188/object_info/VHS_VideoCombine' -TimeoutSec 5
        $temGguf = $null -ne $gguf.UnetLoaderGGUF
        $temClip = ($clip.CLIPLoader.input.required.clip_name[0] -join ' ') -match 'umt5'
        $temVae  = ($vae.VAELoader.input.required.vae_name[0] -join ' ') -match 'wan_2.1_vae'
        $temVhs  = $null -ne $vhs.VHS_VideoCombine
        if ($temGguf -and $temClip -and $temVae -and $temVhs) { $pronto = $true; break }
        Log "Comfy subiu, aguardando nos/modelos (GGUF=$temGguf UMT5=$temClip VAE=$temVae VHS=$temVhs)..."
    } catch {
        Log "Aguardando Comfy responder... ($($i*5)s)"
    }
}

if (-not $pronto) {
    Write-Host '--- ultimas linhas comfy-erro.log ---' -ForegroundColor Yellow
    if (Test-Path $logErr) { Get-Content $logErr -Tail 30 }
    Write-Host '--- ultimas linhas comfy.log ---' -ForegroundColor Yellow
    if (Test-Path $logOut) { Get-Content $logOut -Tail 30 }
    Falha 'Comfy nao verificou (no GGUF/modelos). Veja os logs acima e rode o comando de novo.'
}

Write-Host ''
Write-Host '============================================================' -ForegroundColor Green
Write-Host ' PRONTO! MOTOR LIGADO E VERIFICADO' -ForegroundColor Green
Write-Host '  UnetLoaderGGUF ok | UMT5 ok | VAE ok | VideoHelperSuite ok'
Write-Host '  Local: http://127.0.0.1:8188  (Tailscale: porta 8188)'
Write-Host '  Fale pro Muse: "motor ligado"'
Write-Host '  Pra parar depois: feche o python no Gerenciador de Tarefas'
Write-Host '  ou rode:  Get-Process python | Stop-Process'
Write-Host '============================================================' -ForegroundColor Green
