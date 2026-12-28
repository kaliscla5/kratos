# Planificateur veille robot — PC tour Windows

But : relancer `veille-robot.yml` **toutes les 15 minutes** depuis le **PC tour Windows** (PC-Kalis).  
Le cron GitHub `*/15` dans `veille-robot.yml` **reste** le filet. GitHub retarde souvent ce cron ; la tâche Windows comble l’écart.

**Cible unique : PC tour Windows.** Pas le Mac.

Invariants : live OFF, `GEL_BASCULE` inchangé, aucun swap, aucun secret dans le dépôt.

## Principe

Toutes les 15 min, `.github/scripts/relancer-veille.py` :

1. Lit les runs de `veille-robot.yml` via `gh`.
2. S’il en existe un `queued` / `in_progress` / `pending` / `waiting` / `requested` : **ne dispatch pas**.
3. Sinon : `gh workflow run veille-robot.yml --ref main`.

Le job continue de tourner sur `ubuntu-latest` (`python -m labo.robot.sante`). La tâche ne fait que le dispatch.

Auth : `gh` déjà connecté (keyring Windows). Si `GH_CONFIG_DIR` est défini, le script le retire pour cette session. **Aucun token** dans le dépôt, les logs, ni la tâche.

## Prérequis — PC tour seulement

1. Session Windows de l’utilisateur `gh` ouverte (la tâche est Interactive : le keyring n’est pas dispo en SYSTEM).
2. `gh auth status` → compte du dépôt, keyring. Ne pas coller de token.
3. Python 3.12+ et `gh` dans un chemin trouvable par le script.
4. Clone kratos à jour (ce dossier sert de working directory à la tâche).

## Installer

PowerShell, depuis la racine du clone :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .github\scripts\installer-planificateur-veille.ps1
```

La tâche s’appelle `KratosVeilleRobot15min`. Elle tourne cachée, toutes les 15 min, sans nouvelle instance si la précédente n’est pas finie.

Vérifier :

```powershell
Get-ScheduledTask -TaskName KratosVeilleRobot15min
Get-ScheduledTaskInfo -TaskName KratosVeilleRobot15min
```

Premier tir manuel (inutile d’attendre 15 min) :

```powershell
Start-ScheduledTask -TaskName KratosVeilleRobot15min
```

Journal local (hors dépôt) : `%LOCALAPPDATA%\kratos-veille\planificateur.log`.

Puis Actions : un run `workflow_dispatch` de **Veille robot démo** doit partir et finir `success`, avec `live=false` dans la santé.

## Arrêter

```powershell
Disable-ScheduledTask -TaskName KratosVeilleRobot15min
Unregister-ScheduledTask -TaskName KratosVeilleRobot15min -Confirm:$false
```

Le cron GitHub continue tout seul.

Collecte horaire (`donnees.yml`) : même mécanisme, tâche à part, voir [`planificateur-collecte.md`](planificateur-collecte.md). Ne pas fusionner les deux tâches.

## Dépannage

| Symptôme | Piste |
|----------|--------|
| `gh` refuse l’auth | Session Windows ouverte ; retirer `GH_CONFIG_DIR` ; `gh auth status`. |
| Tâche Ready mais rien dans Actions | Lire `%LOCALAPPDATA%\kratos-veille\planificateur.log`. |
| Dispatch sauté | Un run veille est déjà queued ou in_progress : comportement voulu. |
| Tour éteinte | Le cron GitHub reste le filet, avec le retard déjà connu. |
