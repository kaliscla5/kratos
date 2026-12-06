# Ops — règles écrites (Artémis / lab Kratos)

Papier only. `INTERRUPTEUR = False`. Pas de secrets dans le dépôt. Pas de prix inventés.

## Garde-fou vs juge

**Règle actuelle (papier) :** le journal compte comme le **juge** (`simuler_detail`, taille à la clôture de décision). Le garde-fou est annoté sur chaque entrée (`ok` ou motif de refus) ; un refus garde-fou **n'empêche pas** de compter le trade papier.

**Implication pour un futur réel :** aujourd'hui le papier peut diverger du chemin robot (ex. entrée notée « garde-fou aurait refusé »). Avant tout ordre réel, trancher une seule règle écrite : (A) exiger garde-fou OK pour envoyer, ou (B) aligner le garde-fou sur la taille/risque du juge. Tant que ce n'est pas tranché, l'interrupteur reste éteint.

## Deux tailles

- **Papier / juge :** taille au risque compte (~1 %), ~1,12 oz sur l'entrée ouverte — c'est le P&L à lire.
- **Battement robot (`robot.json`) :** ~2,63 oz = spot public × stop à 1 % pour valider une demande démo. Pas le lot papier ; ne pas alerter ops sur ce chiffre comme s'il était le journal.

## Spread / coûts

`labo/moteur/couts.json` : encore la photo unique (fiche TradeLocker, 2 déc. 2026), 0,11 USD/once × 24 h. Historique bougies sans bid/ask ; mesure live via `get_quotes` (workflow **Mesure spread live** / `python -m labo.donnees.mesurer_spread`). Journal : `labo/sorties/spreads.json`. Remplacer la photo seulement avec `--appliquer` quand assez d'heures sont couvertes — **pas d'heures inventées**. Un coût inconnu arrête le moteur. Détail : `labo/moteur/README.md`.
