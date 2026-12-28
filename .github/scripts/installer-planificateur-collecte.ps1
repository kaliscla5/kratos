# Installe la tache Windows KratosCollecteDonnees1h (toutes les heures).
# A lancer sur le PC tour, session de l'utilisateur gh. Pas le Mac.
# Ne pas lancer depuis un agent cloud : documentation seulement tant que le merge n'est pas fait.
# Usage : powershell -NoProfile -ExecutionPolicy Bypass -File .github\scripts\installer-planificateur-collecte.ps1

$ErrorActionPreference = "Stop"

$nomTache = "KratosCollecteDonnees1h"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ps1 = Join-Path $PSScriptRoot "planifier-collecte.ps1"

if (-not (Test-Path $ps1)) {
    throw "script introuvable : $ps1"
}

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$ps1`"" `
    -WorkingDirectory $repo

$debut = (Get-Date).AddMinutes(1)
$trigger = New-ScheduledTaskTrigger -Once -At $debut `
    -RepetitionInterval (New-TimeSpan -Hours 1) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

$principal = New-ScheduledTaskPrincipal `
    -UserId $env:USERNAME `
    -LogonType Interactive `
    -RunLevel Limited

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5) `
    -Hidden

Register-ScheduledTask `
    -TaskName $nomTache `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Settings $settings `
    -Force | Out-Null

Enable-ScheduledTask -TaskName $nomTache | Out-Null

$tache = Get-ScheduledTask -TaskName $nomTache
$info = Get-ScheduledTaskInfo -TaskName $nomTache
Write-Output ("tache={0} etat={1} prochaine={2}" -f $tache.TaskName, $tache.State, $info.NextRunTime)
