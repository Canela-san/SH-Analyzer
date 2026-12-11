# O MSIX da loja instalado de verdade (DIS-01): assinado com um certificado desta máquina (o da loja quem assina é a Microsoft),
# instalado, aberto, conferido por dentro e removido. Roda na CI dos instaladores, que tem o administrador:
#
#   powershell -File empacotamento/testar_msix.ps1 ARQUIVO.msix PASTA_DO_SDK
param([Parameter(Mandatory)][string]$Msix, [Parameter(Mandatory)][string]$Sdk)
$ErrorActionPreference = "Stop"

$editor = if ($env:SH_LOJA_EDITOR) { $env:SH_LOJA_EDITOR } else { "CN=SH-Analyzer Teste" }
$pasta = Join-Path $env:RUNNER_TEMP "msix-teste"
New-Item -ItemType Directory -Force $pasta | Out-Null

Write-Output "==> o certificado de teste ($editor)"
$certificado = New-SelfSignedCertificate -Type Custom -Subject $editor -KeyUsage DigitalSignature `
    -FriendlyName "SH-Analyzer (teste da CI)" -CertStoreLocation "Cert:\CurrentUser\My" `
    -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}")
$cer = Join-Path $pasta "teste.cer"
Export-Certificate -Cert $certificado -FilePath $cer | Out-Null
Import-Certificate -FilePath $cer -CertStoreLocation "Cert:\LocalMachine\TrustedPeople" | Out-Null

Write-Output "==> assinar uma cópia e instalar"
$assinado = Join-Path $pasta "assinado.msix"
Copy-Item $Msix $assinado -Force
& (Join-Path $Sdk "signtool.exe") sign /fd SHA256 /sha1 $certificado.Thumbprint $assinado
if ($LASTEXITCODE -ne 0) { throw "o signtool falhou ($LASTEXITCODE)" }
Add-AppxPackage -Path $assinado
$instalado = Get-AppxPackage | Where-Object { $_.Publisher -eq $editor }
if (-not $instalado) { throw "o pacote não aparece entre os instalados" }
Write-Output "$($instalado.PackageFullName) em $($instalado.InstallLocation)"

# Pelo nome que o pacote põe no PATH (o alias), como num terminal; é também o caminho do clique no menu Iniciar.
$exe = Join-Path $env:LOCALAPPDATA "Microsoft\WindowsApps\sh-analyzer.exe"
function Rodar([string[]]$Argumentos, [int]$PrazoS) {
    $saida = Join-Path $pasta "saida.txt"
    $erros = Join-Path $pasta "erros.txt"
    $opcoes = @{ FilePath = $exe; PassThru = $true; NoNewWindow = $true
                 RedirectStandardOutput = $saida; RedirectStandardError = $erros }
    if ($Argumentos) { $opcoes.ArgumentList = $Argumentos }
    $processo = Start-Process @opcoes
    $null = $processo.Handle   # sem isto, o ExitCode fica vazio
    if (-not $processo.WaitForExit($PrazoS * 1000)) { $processo.Kill(); throw "passou de $PrazoS s: $Argumentos" }
    $texto = (Get-Content $saida -Raw -Encoding utf8) + (Get-Content $erros -Raw -Encoding utf8)
    if ($processo.ExitCode -ne 0) { throw "saiu com $($processo.ExitCode): $Argumentos`n$texto" }
    $texto
}

$env:PYTHON_KEYRING_BACKEND = "keyring.backends.fail.Keyring"
$env:QT_QPA_PLATFORM = "offscreen"
$env:PYTHONUTF8 = "1"
Write-Output "==> a versão"
$versao = Rodar @("--versao") 120
Write-Output $versao
if ($versao -notmatch "SH-Analyzer") { throw "a versão não saiu" }
Write-Output "==> a janela abre e pinta o primeiro quadro (sem tela)"
Rodar @("--sair-ao-abrir") 300
Write-Output "==> por dentro: o aplicativo sabe que veio da loja (quem atualiza é ela)"
$conferencia = Join-Path $pasta "conferir.py"
Set-Content -Encoding utf8 $conferencia @"
import sys
from sh_analyzer_gui.servicos import versao_nova
modo = versao_nova.como_foi_instalado()
print(sys.executable, modo)
assert modo == "loja", modo
"@
$env:SHAN_COMO_PYTHON = "1"
Rodar @($conferencia) 120
Remove-Item Env:SHAN_COMO_PYTHON

Write-Output "==> remover"
Remove-AppxPackage $instalado.PackageFullName
if (Get-AppxPackage | Where-Object { $_.Publisher -eq $editor }) { throw "o pacote ficou instalado" }
Write-Output "instalado, aberto e removido"
