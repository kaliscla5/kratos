# Journal papier

Ouvert seulement après un **oui** de Kalis dans `labo/decisions/` (écran Décisions). La décision est « Suivre pausegain-1j en papier ». Produit **Artémis**, dépôt lab **Kratos**.

- `journal.json` : stratégie suivie (`pausegain-1j`), paramètres, date d'ouverture, lignes de trades, position ouverte.
- `suivre.py` : rejoue la stratégie avec le **moteur du juge** (`simuler_detail`) sur ses bougies **1j déjà fermées** :
  - décision à la clôture, exécution à l'ouverture suivante, achat au ask, vente au bid ;
  - **stop lu sur le haut et le bas de chaque bougie** ;
  - coûts du juge : spread, glissement, frais de nuit, frais d'ouverture ;
  - taille au risque du compte (1 %), comme au juge (~1,12 oz sur l'entrée ouverte — pas les ~2,63 oz du battement robot).
- Aucune entrée n'est décidée par une bougie close avant `ouvert_le`.
- Les lignes déjà écrites ne sont **jamais réécrites** : chaque passage n'ajoute que les entrées et sorties nouvelles.
- `garde_fou` sur une entrée dit ce que le garde-fou du robot aurait répondu. **Règle actuelle :** le trade est compté comme au juge même si le garde-fou l'aurait refusé ; la ligne le note. Règle écrite et implication réel futur : `labo/ops/README.md`.
- `archive_1h` : l'ancien suivi sur bougies 1h (avant le 2026-12-06). Le stop n'y était pas lu, l'entrée se faisait au prix de clôture, sans coûts. Gardé pour mémoire, **hors résultat**.
- Mode **papier** uniquement. `live` et `ordre_reel` restent `false`. Aucune clé dans le dépôt.
- La page lit ce journal via `labo/sorties/papier.json`, sans le recalculer.
