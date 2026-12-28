# Kratos (lab Artémis)

[![Dashboard Artémis](https://img.shields.io/badge/dashboard-Vercel-000000?logo=vercel&logoColor=white)](https://kratos-kalis11.vercel.app/)
[![Artémis](https://img.shields.io/website?url=https%3A%2F%2Fkratos-kalis11.vercel.app%2F&up_message=up&down_message=down&label=Art%C3%A9mis)](https://kratos-kalis11.vercel.app/)

**Dashboard (référence) :** [https://kratos-kalis11.vercel.app/](https://kratos-kalis11.vercel.app/) — auto-deploy depuis `main` (projet Vercel `kratos` / team `kalis11`). Chaque merge sur `main` met à jour cette URL. Live OFF.

Ancien miroir GitHub Pages (secondaire) : https://kaliscla5.github.io/kratos/ — préférer Vercel.

Kratos est le dépôt labo du produit **Artémis** : recherche papier sur l'or, instrument XAUUSD, lu sur un compte démo TradeLocker. Il ne passe aucun ordre, même en démo : le robot démo prépare des demandes avec stop, les fait contrôler par le garde-fou, et l'interrupteur d'ordre réel (éteint) les refuse toutes. Le juge teste des stratégies contre une barre écrite d'avance. La page à la racine affiche seulement des fichiers produits par le labo.

Le dépôt est la seule référence. Ce qui n'y est pas n'existe pas pour le système.

## Arborescence

- `labo/donnees` : sonde, collecte, calendrier, contrôles. Une bougie ouverte n'entre pas. Un trou est signalé, jamais bouché.
- `labo/moteur` : simulation d'exécution et coûts. Décision à la clôture, exécution à l'ouverture suivante. Achat au ask, vente au bid. Stop et objectif dans la même bougie : le stop.
- `labo/strategies` : une stratégie par fichier, grille écrite dans le fichier.
- `labo/juge` : barre, zones, registre, test du hasard, coffre, ancres.
- `labo/sorties` : JSON lus par la page.
- `labo/decisions` : décisions écrites par un commit, pas par la page.
- `labo/papier` : journal papier de la stratégie choisie, rejouée par le moteur du juge sur ses bougies fermées.
- `labo/robot` : robot démo, garde-fou, interrupteur d'ordre réel éteint.
- `labo/agents` : Éclaireur + Lecteur + Résumeur + Faiseur (étape 4) — propose, pas d'ordre / pas de live.
- `labo/ops` : règles ops écrites (garde-fou vs juge, tailles, spread).
- `donnees/xauusd/` : bougies minute, un fichier Parquet par jour et par source. Créé par la collecte.
- `ancien/` : l'ancien labo GC=F. Il ne tourne plus.

## Lancer

Les workflows sont dans `.github/workflows/`. Ils ne partent que depuis la branche principale. Sonde, collecte et juge partagent le groupe `kratos` et ne tournent pas en même temps. La mesure de spread a son groupe `kratos-spreads`. Tous publient par `.github/scripts/publier.sh` : sur un conflit avec un autre workflow, le script repart de la branche distante, régénère les fichiers produits et réessaie.

**Runner juge / agents :** cloud (`ubuntu-latest`) par défaut. Pour enchaîner sur le **PC tour Windows** (pas le Mac) : enregistrer un runner self-hosted avec le label `artemis-juge`, puis poser la variable repo `KRATOS_RUNS_ON` = `["self-hosted","Windows","artemis-juge"]`. Détail : `labo/ops/runner-pc.md`.

- Sonde : `sonde.yml`, à la main (Run workflow). Commande : `python -m labo.donnees.sonde`. Écrit `labo/sorties/sonde.json` (historique + une cotation live `get_quotes` si dispo).
- Spread live : `spreads.yml`, cron horaire UTC + à la main. Commande : `python -m labo.donnees.mesurer_spread`. Accumule `labo/sorties/spreads.json` ; **ne touche pas** `couts.json` tant qu'on n'a pas lancé `--appliquer` (voir `labo/moteur/README.md`).
- Collecte : `donnees.yml`, chaque jour à 00:35 UTC, rafraîchissement horaire lun–ven à :20 UTC, ou à la main. Commande : `python -m labo.donnees.collecter`. Seul ce workflow écrit les bougies. Les crons GitHub restent le filet. Relance horaire en séance or : tâche Windows sur le PC tour, voir `labo/ops/planificateur-collecte.md`.
- Juge : `juge.yml`, quand une stratégie ou la barre change sur la branche principale (push humain), après un run agents réussi qui a poussé des grilles (`declencher-juge.yml`, le push du bot ne déclenche rien), en cron 08:47 / 20:47 UTC, ou à la main. Commandes : `python -m labo.juge.passage enregistrer`, puis `python -m labo.juge.passage juger`.
- Robot démo : `robot-demo.yml`, en continu (relance automatique et filet horaire). Commande : `python -m labo.robot.tourner`. Il avance le journal papier. Concurrence sans annuler le run en cours. Veille : `veille-robot.yml` / `python -m labo.robot.sante` (battement ou données stale). Cron GitHub `*/15` conservé en filet. Relance ~15 min : tâche Windows sur le PC tour, voir `labo/ops/planificateur-veille.md`. Reste sur `ubuntu-latest` pour que le papier continue si PC-KALIS dort. Live OFF.
- Décision : `decisions.yml`, à la main ou depuis la page. Commande : `python -m labo.decisions.ecrire_reponse <id> oui|non`.
- Agents (Éclaireur / Lecteur / Résumeur / Faiseur) : `agents.yml`, à la main (Run workflow). Local : `python -m labo.agents` / `.eclaireur` / `.lecteur <source>` / `.resumeur` puis `python -m labo.sorties.ecrire`. Pas de merge auto.

En local, les identifiants se lisent dans l'environnement. Sans eux, la sonde et la collecte s'arrêtent.

## Secrets

Uniquement dans GitHub : dépôt, Settings, Secrets and variables, Actions. Trois secrets, pour le compte démo (sonde et collecte seulement) :

- `TL_EMAIL`
- `TL_MOT_DE_PASSE`
- `TL_SERVEUR`

Optionnel — résumé LLM Éclaireur (`agents.yml`) :

- `XAI_API_KEY` — clé API xAI ([console.x.ai](https://console.x.ai)). Absent ou vide : soft-skip, allowlist seule, aucun faux résumé. Détail : `labo/agents/README.md`.
- `APINEX_API_KEY` — volume free via routeur (`LLM_ROUTER=1` dans Actions).

Optionnel — scrape allowlist Éclaireur (Firecrawl / « Firecrawler ») :

- `FIRECRAWL_API_KEY` — clé [Firecrawl](https://www.firecrawl.dev/). Absent ou vide : fetch HTTPS naïf seul. Présent : secours si le fetch naïf échoue ou est trop pauvre. `FIRECRAWL=0` force off. Détail : `labo/agents/README.md`, noms aussi dans `.env.example`.

Noms locaux (sans valeurs) : voir [`.env.example`](.env.example). Jamais de secret dans un fichier versionné, jamais dans une conversation.

Le bouton « Jeton GitHub » de la page sert seulement à lancer `decisions.yml`. Utiliser un jeton à grain fin, limité à ce dépôt, droit « Actions : écriture » seulement, avec une expiration courte. Il reste dans la session du navigateur.

## Tests

```bash
pytest -q
node tests/page/verifier_page.js
```
