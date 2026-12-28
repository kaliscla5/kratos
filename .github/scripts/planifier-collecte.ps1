# Relance donnees.yml depuis la tache planifiee Windows (horaire, seance or).
# Meme enveloppe que planifier-veille.ps1. Keyring gh de la session. Aucun secret ici.
# GH_CONFIG_DIR est retire s'il est present.

$ErrorActionPreference = "Stop"

if (Test-Path Env:GH_CONFIG_DIR) {
    Remove-Item Env:GH_CONFIG_DIR
}

$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$script = Join-Path $PSScriptRoot "relancer-collecte.py"
$logDir = Join-Path $env:LOCALAPPDATA "kratos-collecte"
$logFile = Join-Path $logDir "planificateur.log"

New-Item -ItemType Directory -Force -Path $logDir | Out-Null

function Write-Log([string]$texte) {
    $ligne = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $texte
    Add-Content -Path $logFile -Value $ligne -Encoding UTF8
}

function Find-Python {
    $candidats = @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"
    )
    foreach ($c in $candidats) {
        if (Test-Path $c) { return $c }
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    throw "python introuvable"
}

try {
    $python = Find-Python
    $env:PYTHONIOENCODING = "utf-8"
    $sortie = & $python $script 2>&1
    $code = $LASTEXITCODE
    $texte = (($sortie | ForEach-Object { "$_" }) -join " ").Trim()
    if (-not $texte) { $texte = "(sans sortie)" }
    Write-Log ("exit={0} {1}" -f $code, $texte)
    if ($code -ne 0) { exit $code }
    exit 0
}
catch {
    Write-Log ("erreur {0}" -f $_.Exception.Message)
    exit 1
}
