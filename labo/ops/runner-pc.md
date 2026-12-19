# Runner self-hosted — PC tour Windows (juge Artémis)

But : faire tourner `juge.yml` (et idéalement `agents.yml`) sur le **PC tour Windows** de Kalis, sans minutes cloud.  
**Cible unique : PC tour Windows.** Pas de runner sur le Mac.

Invariants : `live: false`, `ordre_reel: false`, `INTERRUPTEUR` OFF. **Aucun token / secret dans le dépôt.**

## Principe

- Les workflows lisent la variable repo **`KRATOS_RUNS_ON`** (JSON).
- **Absente / vide** → cloud `ubuntu-latest` (comportement actuel, fallback).
- **PC tour prêt et online** → coller exactement :
  ```json
  ["self-hosted","Windows","artemis-juge"]
  ```
- Labels : `self-hosted` + `Windows` (OS du PC tour) + custom **`artemis-juge`** (évite qu’une autre machine prenne le job).
- Scripts du labo = bash (`publier.sh`, étapes `set -euo pipefail`) → **Git for Windows** (Git Bash) sur le PC tour.

## Prérequis — PC tour Windows seulement

1. **Git for Windows** (Git Bash dans le PATH).
2. **Python 3.12** + `pip` (vérifier dans Git Bash : `python --version`, `pip --version`).
3. Tour allumée ; veille / hibernation désactivées pendant les runs longs (juge jusqu’à ~350 min).
4. Accès admin pour installer le runner en **service Windows** (recommandé, pour rester online).

## Enregistrer le runner sur le PC tour (token collé une fois)

1. Sur le **PC tour**, repo **kaliscla5/kratos** → **Settings** → **Actions** → **Runners** → **New self-hosted runner**.
2. Choisir **Windows** / architecture du PC tour (souvent x64).
3. Suivre les commandes affichées (dossier dédié, ex. `C:\actions-runner`).
4. Dans ce dossier, config avec le label custom :

   ```bat
   .\config.cmd --url https://github.com/kaliscla5/kratos --token COLLE_LE_TOKEN_ICI --labels artemis-juge
   ```

   - Token d’enregistrement **court**, **à usage unique** : collé dans le terminal du PC tour seulement.
   - **Ne jamais** le committer, ni le mettre dans une issue / PR / chat.
   - GitHub ajoute déjà `self-hosted`, `Windows`, `X64` (ou équivalent) ; on ajoute `artemis-juge`.

5. Installer + démarrer en service Windows :

   ```bat
   .\svc.cmd install
   .\svc.cmd start
   ```

   Mode interactif (moins fiable) : `.\run.cmd` — s’arrête si la fenêtre se ferme.

6. Vérifier **Settings → Actions → Runners** : statut **Idle** / **Online**, labels dont `Windows` et `artemis-juge`.

Doc officielle : [Adding self-hosted runners](https://docs.github.com/en/actions/hosting-your-own-runners/managing-self-hosted-runners/adding-self-hosted-runners).

## Brancher les workflows (après runner online sur le PC tour)

1. Repo → **Settings** → **Secrets and variables** → **Actions** → onglet **Variables**.
2. **New repository variable** :
   - Nom : `KRATOS_RUNS_ON`
   - Valeur (une ligne JSON) :
     ```json
     ["self-hosted","Windows","artemis-juge"]
     ```
3. Smoke : **Actions** → **Passage du juge** → **Run workflow** (branche `main`).
4. Le job doit s’afficher sur le runner du **PC tour** (pas `ubuntu-latest`, pas une autre machine).

Pour **revenir au cloud** : supprimer la variable, ou remettre `["ubuntu-latest"]`.

Workflows concernés : `juge.yml`, `agents.yml` (même variable). Les autres (sonde, collecte, spreads, robot-demo, veille-robot, décisions) restent sur `ubuntu-latest` tant qu’on ne les bascule pas. Le robot démo **doit** rester cloud : si la tour dort, le papier s’arrêterait.

## Sécurité (court)

- Runner = PC tour de confiance uniquement.
- Ne pas router des PRs d’inconnus / forks vers ce runner.
- Pas de secrets TradeLocker / `XAI_API_KEY` dans des fichiers locaux versionnés ; secrets repo dans Settings → Secrets.
- Live / interrupteur : inchangés (OFF).

## Dépannage rapide

| Symptôme | Piste |
|----------|--------|
| Job en file « Waiting for a runner… » | Tour offline, mauvais labels, ou JSON `KRATOS_RUNS_ON` mal formé. |
| `bash: command not found` | Réinstaller Git for Windows sur la tour ; redémarrer le service runner. |
| `python` introuvable | Python 3.12 dans le PATH **système** (le service Windows ≠ session user). |
| Retour cloud urgent | Effacer / changer `KRATOS_RUNS_ON` → `["ubuntu-latest"]`. |

## Checklist manuelle Kalis — PC tour Windows

1. Sur la **tour** : installer Git for Windows + Python 3.12 (PATH OK dans Git Bash **et** pour le service Windows).
2. Créer le runner (Settings → Runners → New → **Windows**), coller le token **une fois** dans `config.cmd` avec `--labels artemis-juge`.
3. `svc.cmd install` + `svc.cmd start` ; confirmer **Online** + labels `Windows` + `artemis-juge`.
4. Créer la variable repo `KRATOS_RUNS_ON` = `["self-hosted","Windows","artemis-juge"]`.
5. Lancer **Passage du juge** à la main et vérifier que le job tourne sur le **PC tour**.
