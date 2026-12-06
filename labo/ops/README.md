# Ops — règles écrites (Artémis / lab Kratos)

Papier only. `INTERRUPTEUR = False`. Pas de secrets dans le dépôt. Pas de prix inventés.

## Garde-fou vs juge

**Règle actuelle (papier) :** le journal compte comme le **juge** (`simuler_detail`, taille à la clôture de décision). Le garde-fou est annoté sur chaque entrée (`ok` ou motif de refus) ; un refus garde-fou **n'empêche pas** de compter le trade papier.

**Implication pour un futur réel :** aujourd'hui le papier peut diverger du chemin robot (ex. entrée notée « garde-fou aurait refusé »). Avant tout ordre réel, trancher une seule règle écrite : (A) exiger garde-fou OK pour envoyer, ou (B) aligner le garde-fou sur la taille/risque du juge. Tant que ce n'est pas tranché, l'interrupteur reste éteint.

## Deux tailles

- **Papier / juge :** taille au risque compte (~1 %), ~1,12 oz sur l'entrée ouverte — c'est le P&L à lire.
- **Battement robot (`robot.json`) :** ~2,63 oz = spot public × stop à 1 % pour valider une demande démo. Pas le lot papier ; ne pas alerter ops sur ce chiffre comme s'il était le journal.

## Spread / coûts

`labo/moteur/couts.json` : photo unique (fiche TradeLocker, 2 déc. 2026), écart 0,11 USD/once recopié 24 h. Sonde : `bid_ask: false`, Parquet `bid_c`/`ask_c` présents mais vides → **pas de profil horaire mesurable** dans le dépôt. Remplacer seulement après relevés bid/ask réels (sonde ou démo) ; un coût inconnu arrête le moteur. Détail : `labo/moteur/README.md`.
