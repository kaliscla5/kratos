# Ops — règles écrites (Artémis / lab Kratos)

Papier only. `INTERRUPTEUR = False`. Pas de secrets dans le dépôt. Pas de prix inventés.

## Runner PC tour (juge / agents)

Self-hosted GitHub Actions sur le **PC tour Windows** uniquement (pas le Mac).  
Doc + checklist : [`runner-pc.md`](runner-pc.md). Variable repo `KRATOS_RUNS_ON` ; absent = cloud.

## Veille robot (~15 min)

Le cron GitHub de `veille-robot.yml` reste le filet. Cadence ~15 min : tâche Windows sur le PC tour, [`planificateur-veille.md`](planificateur-veille.md). Live OFF.

## Collecte (`donnees.yml`, horaire en séance)

Les crons GitHub de `donnees.yml` restent le filet. Cadence horaire pendant la séance or : tâche Windows sur le PC tour, [`planificateur-collecte.md`](planificateur-collecte.md). Même mécanisme que la veille (dispatch `gh`, pas de doublon si un run est déjà en file ou en cours). Live OFF.

## Champion papier (swap)

Championne papier **official** : `pausegain-1j` (4 / 1,7 / 6) + shadows dans `labo/papier/papers.json` (carnets isolés). Swap official seulement si confirmée bat au score **et** gel/`preuve_stats` OK (`labo/papier/champion.py`). Post-juge : `labo/sorties/champion.json`. Preuve stats papier : `labo/sorties/preuve.json` (séances, trades, PnL/DD vs official) — seuils dans `labo/papier/README.md`. Aucun ordre, aucun swap auto. Live OFF. Gel inchangé tant que GO Kalis absent.

## Garde-fou vs juge

**Règle actuelle (papier) :** le journal compte comme le **juge** (`simuler_detail`, taille à la clôture de décision). Le garde-fou est annoté sur chaque entrée (`ok` ou motif de refus) ; un refus garde-fou **n'empêche pas** de compter le trade papier.

**Implication pour un futur réel :** aujourd'hui le papier peut diverger du chemin robot (ex. entrée notée « garde-fou aurait refusé »). Avant tout ordre réel, trancher une seule règle écrite : (A) exiger garde-fou OK pour envoyer, ou (B) aligner le garde-fou sur la taille/risque du juge. Tant que ce n'est pas tranché, l'interrupteur reste éteint.

## Deux tailles

- **Papier / juge :** taille au risque compte (~1 %), ~1,12 oz sur l'entrée ouverte — c'est le P&L à lire.
- **Battement robot (`robot.json`) :** ~2,63 oz = spot public × stop à 1 % pour valider une demande démo. Pas le lot papier ; ne pas alerter ops sur ce chiffre comme s'il était le journal.

## Spread / coûts

`labo/moteur/couts.json` : profil mesuré (médiane ask−bid par heure UTC via `get_quotes` / workflow **Mesure spread live**). Journal : `labo/sorties/spreads.json`. Heures absentes non inventées ; réappliquer avec `python -m labo.donnees.mesurer_spread --sans-echantillon --appliquer` quand la couverture le justifie. Swaps / frais d'ouverture = fiche. Un coût inconnu arrête le moteur. Détail : `labo/moteur/README.md`.
