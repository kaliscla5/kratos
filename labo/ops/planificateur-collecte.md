# Planificateur collecte — PC tour Windows

But : relancer `donnees.yml` **toutes les heures pendant la séance or** depuis le **PC tour Windows** (PC-Kalis).  
Les crons GitHub de `donnees.yml` (`20 * * * 1-5` et `35 0 * * *`) **restent** le filet. GitHub retarde souvent ces crons ; la tâche Windows comble l’écart, comme [`planificateur-veille.md`](planificateur-veille.md) pour la veille.

**Cible unique : PC tour Windows.** Pas le Mac.

Invariants : live OFF, `GEL_BASCULE` inchangé, aucun swap, aucun secret dans le dépôt. Cette page **n’installe rien** : l’installation se fait sur le PC après merge, sur GO.

## Principe

Toutes les heures, `.github/scripts/relancer-collecte.py` (même mécanisme que `relancer-veille.py`) :

1. Lit le calendrier or (`minute_ouverte`). Hors séance (week-end, pause 17:00–18:00 New York, férié) : **ne dispatch pas**.
2. Lit les runs de `donnees.yml` via `gh`.
3. S’il en existe un `queued` / `in_progress` / `pending` / `waiting` / `requested` : **ne dispatch pas**.
4. Sinon : `gh workflow run donnees.yml --ref main`.

`donnees.yml` accepte `workflow_dispatch` sans entrée. Le job continue de tourner sur `ubuntu-latest`. La tâche ne fait que le dispatch. Elle ne touche pas `KratosVeilleRobot15min`.

Auth : `gh` déjà connecté (keyring Windows). Si `GH_CONFIG_DIR` est défini, le script le retire pour cette session. **Aucun token** dans le dépôt, les logs, ni la tâche.

## Prérequis — PC tour seulement

1. Session Windows de l’utilisateur `gh` ouverte (la tâche est Interactive : le keyring n’est pas dispo en SYSTEM).
2. `gh auth status` → compte du dépôt, keyring. Ne pas coller de token.
3. Python 3.12+ et `gh` dans un chemin trouvable par le script. pandas du clone (`pip install -r requirements.txt`) pour lire le calendrier.
4. Clone kratos à jour sur `main` après merge (ce dossier sert de working directory à la tâche).

## Installer (après merge, sur le PC)

Ne pas lancer depuis un agent. PowerShell, depuis la racine du clone à jour :

```powershell
git pull origin main
powershell -NoProfile -ExecutionPolicy Bypass -File .github\scripts\installer-planificateur-collecte.ps1
```

La tâche s’appelle `KratosCollecteDonnees1h`. Elle tourne cachée, toutes les heures, sans nouvelle instance si la précédente n’est pas finie. La tâche veille `KratosVeilleRobot15min` reste inchangée.

Vérifier :

```powershell
Get-ScheduledTask -TaskName KratosCollecteDonnees1h
Get-ScheduledTaskInfo -TaskName KratosCollecteDonnees1h
```

Premier tir manuel (inutile d’attendre une heure), seulement si la séance or est ouverte :

```powershell
Start-ScheduledTask -TaskName KratosCollecteDonnees1h
```

Journal local (hors dépôt) : `%LOCALAPPDATA%\kratos-collecte\planificateur.log`.

Puis Actions : un run `workflow_dispatch` de **Collecte quotidienne** doit partir et finir `success` si aucun run `donnees` n’était déjà en file ou en cours. Hors séance, le journal doit dire `dispatch inutile, seance or fermee`.

## Arrêter

```powershell
Disable-ScheduledTask -TaskName KratosCollecteDonnees1h
Unregister-ScheduledTask -TaskName KratosCollecteDonnees1h -Confirm:$false
```

Les crons GitHub de `donnees.yml` continuent tout seuls.

## Dépannage

| Symptôme | Piste |
|----------|--------|
| `gh` refuse l’auth | Session Windows ouverte ; retirer `GH_CONFIG_DIR` ; `gh auth status`. |
| `calendrier indisponible` | pandas absent pour le Python de la tâche ; `pip install -r requirements.txt` dans le clone. |
| Tâche Ready mais rien dans Actions | Lire `%LOCALAPPDATA%\kratos-collecte\planificateur.log`. |
| Dispatch sauté | Un run `donnees` est déjà queued ou in_progress, ou la séance or est fermée : comportement voulu. |
| Tour éteinte | Les crons GitHub restent le filet, avec le retard déjà connu. |
