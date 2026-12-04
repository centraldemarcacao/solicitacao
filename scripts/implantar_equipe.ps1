<#
 Implantação para a equipe (GPO, script de logon do usuário ou execução manual).

 O que faz, a cada logon:
   1. Se o programa não está instalado, ou se o instalador da pasta de origem mudou desde a última
      instalação, instala/atualiza em modo silencioso (sem janelas e SEM pedir administrador:
      o instalador grava só na pasta do usuário).
   2. Copia o configuracao.json da pasta de origem para a pasta do programa (sempre, para toda a
      equipe receber a mesma configuração: pasta de atualização, trava da anonimização etc.).
   3. Copia os certificados (.pem/.crt/.cer) da subpasta "certificados" da origem, se houver.
 Se o programa estiver aberto, deixa para o próximo logon (não fecha o trabalho de ninguém).
 Registro: %LOCALAPPDATA%\AnotacoesHospitalares\implantacao.log

 Uso (exemplo):
   powershell -NoProfile -ExecutionPolicy Bypass -File implantar_equipe.ps1 -Origem \\servidor\solicitacoes\instalacao

 A pasta de origem deve conter: Anotacoes-Instalador.exe (da Release) e, opcionalmente,
 configuracao.json e a subpasta certificados\.
#>
param(
    [Parameter(Mandatory = $true)][string]$Origem,
    [string]$NomeInstalador = "Anotacoes-Instalador.exe"
)

$ErrorActionPreference = "Stop"
$dadosDir  = Join-Path $env:LOCALAPPDATA "AnotacoesHospitalares"
$appDir    = Join-Path $env:LOCALAPPDATA "Programs\Anotacoes"
$exe       = Join-Path $appDir "Anotacoes.exe"
$marca     = Join-Path $dadosDir "implantacao.hash"
$logArq    = Join-Path $dadosDir "implantacao.log"

New-Item -ItemType Directory -Force -Path $dadosDir | Out-Null

function Registrar([string]$texto) {
    $linha = "{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $texto
    Add-Content -Path $logArq -Value $linha -Encoding UTF8
    Write-Host $linha
}

try {
    if (-not (Test-Path -LiteralPath $Origem)) { Registrar "Origem inacessivel: $Origem (tentara no proximo logon)"; exit 0 }

    $instalador = Join-Path $Origem $NomeInstalador
    $precisaInstalar = $false
    if (Test-Path -LiteralPath $instalador) {
        $hashOrigem = (Get-FileHash -LiteralPath $instalador -Algorithm SHA256).Hash
        $hashFeito = if (Test-Path $marca) { (Get-Content $marca -Raw).Trim() } else { "" }
        if (-not (Test-Path $exe) -or $hashOrigem -ne $hashFeito) { $precisaInstalar = $true }
    } else {
        Registrar "Instalador nao encontrado em $Origem"
    }

    if ($precisaInstalar) {
        if (Get-Process -Name "Anotacoes" -ErrorAction SilentlyContinue) {
            Registrar "Programa aberto: instalacao adiada para o proximo logon."
        } else {
            Registrar "Instalando/atualizando..."
            $p = Start-Process -FilePath $instalador -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait -PassThru
            if ($p.ExitCode -eq 0) { Set-Content -Path $marca -Value $hashOrigem; Registrar "Instalacao concluida." }
            else { Registrar "Instalador terminou com codigo $($p.ExitCode)." }
        }
    }

    if (Test-Path $appDir) {
        $cfg = Join-Path $Origem "configuracao.json"
        if (Test-Path -LiteralPath $cfg) {
            Copy-Item -LiteralPath $cfg -Destination (Join-Path $appDir "configuracao.json") -Force
            Registrar "configuracao.json copiado."
        }
        $certs = Join-Path $Origem "certificados"
        if (Test-Path -LiteralPath $certs) {
            $destCerts = Join-Path $appDir "certificados"
            New-Item -ItemType Directory -Force -Path $destCerts | Out-Null
            Get-ChildItem -LiteralPath $certs -File | Where-Object { $_.Extension -in ".pem", ".crt", ".cer" } |
                ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $destCerts -Force }
        }
    }
} catch {
    Registrar "Erro: $($_.Exception.Message)"
}
exit 0
