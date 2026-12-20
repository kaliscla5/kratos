# Installe la tâche Windows KratosVeilleRobot15min (toutes les 15 min).
# À lancer sur le PC tour, session de l'utilisateur gh. Pas le Mac.
# Usage : powershell -NoProfile -ExecutionPolicy Bypass -File .github\scripts\installer-planificateur-veille.ps1

$ErrorActionPreference = "Stop"

$nomTache = "KratosVeilleRobot15min"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ps1 = Join-Path $PSScriptRoot "planifier-veille.ps1"

if (-not (Test-Path $ps1)) {
    throw "script introuvable : $ps1"
}

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$ps1`"" `
    -WorkingDirectory $repo

$debut = (Get-Date).AddMinutes(1)
$trigger = New-ScheduledTaskTrigger -Once -At $debut `
    -RepetitionInterval (New-TimeSpan -Minutes 15) `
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
