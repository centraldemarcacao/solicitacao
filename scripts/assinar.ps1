<#
 Assina digitalmente um ou mais executáveis (Authenticode) com o certificado de assinatura de código.
 Uso:  powershell -File scripts\assinar.ps1 -Arquivos dist\Anotacoes.exe,dist\Anotacoes-Instalador.exe
 O certificado vem de variáveis de ambiente (nunca grave a senha em arquivo):
   ASSINAR_PFX         caminho do arquivo .pfx
   ASSINAR_PFX_BASE64  (alternativa) conteúdo do .pfx em Base64 (usado pelo GitHub Actions)
   ASSINAR_SENHA       senha do .pfx
 Sem certificado configurado, não faz nada (não é erro).
#>
param([Parameter(Mandatory = $true)][string[]]$Arquivos)

$ErrorActionPreference = "Stop"
$pfx = $env:ASSINAR_PFX
$temporario = $null
if (-not $pfx -and $env:ASSINAR_PFX_BASE64) {
    $temporario = Join-Path ([IO.Path]::GetTempPath()) ("assinatura-" + [guid]::NewGuid().ToString("N") + ".pfx")
    [IO.File]::WriteAllBytes($temporario, [Convert]::FromBase64String($env:ASSINAR_PFX_BASE64))
    $pfx = $temporario
}
if (-not $pfx) { Write-Host "Sem certificado de assinatura configurado: arquivos mantidos sem assinatura."; exit 0 }

$signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1
if (-not $signtool) { throw "signtool.exe nao encontrado (instale o Windows SDK)." }

try {
    foreach ($arq in $Arquivos) {
        if (-not (Test-Path $arq)) { throw "Arquivo nao encontrado: $arq" }
        & $signtool.FullName sign /f $pfx /p $env:ASSINAR_SENHA /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /d "Solicitacoes" $arq
        if ($LASTEXITCODE -ne 0) { throw "Falha ao assinar $arq" }
        & $signtool.FullName verify /pa $arq | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Assinatura de $arq nao confere" }
        Write-Host "Assinado: $arq"
    }
} finally {
    if ($temporario -and (Test-Path $temporario)) { Remove-Item $temporario -Force }
}
