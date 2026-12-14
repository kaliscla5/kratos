# Journal papier

Ouvert seulement après un **oui** de Kalis dans `labo/decisions/` (écran Décisions). La décision est « Suivre pausegain-1j en papier ». Produit **Artémis**, dépôt lab **Kratos**.

## Champion (une seule)

Aujourd'hui : **pausegain-1j** (pause 3, amplitude 1,6, tenue 5). Live / `ordre_reel` / interrupteur restent OFF.

On **ne change pas** la strat papier sauf si une grille jugée **confirmée sous la barre en vigueur** bat clairement cette championne :

- barre en vigueur (**v5**) : DD <= 9 %, hasard <= 0,15, trades >= 40, plancher USD, coffre OK → verdict `confirmee` ;
- la championne a elle-même un **score comparable** (même barre) ; sans score → aucune confirmée ne la bat ;
- `score` candidate **strictement supérieur** à celui de la championne ;
- **une seule** candidate proposée (meilleur score) ;
- **gel bascule** (`GEL_BASCULE`) : même une confirmée (ex. pausegain 2,2/5/5) ne passe pas sans `preuve_stats: true` sur le oui Décisions — preuve stats papier hors juge.

Gate : `labo/papier/champion.py` (branchée dans `labo/decisions/appliquer.py`). Audit post-juge : `python -m labo.papier.champion` → `labo/sorties/champion.json`. Aucun swap automatique. Live OFF.

### Chemin « confirmée comparable » sous v5 (sans lever le gel)

État observé (juge #43) : championne `3/1,6/5` **jetee** v5 (DD recherche 10,1 % > 9 %) → `score` null → `qui_battent=0` même s’il existe des confirmées v5 (ex. `2,2/5/5`). `champion.json` expose `chemin_comparable` (étapes).

Pour qu’une confirmée soit **comparable** (règle score, ENG-144 inchangée) :

1. La grille suivie (ou une variante **suivie**) doit obtenir un score sous v5 (passer zones → garde+) — on n’invente pas de score pour une jetee.
2. Relancer / laisser tourner le juge, puis `python -m labo.papier.champion` (UTF-8 stdout ; fix cp1252 run #43).
3. Gel + `preuve_stats` restent un second verrou : comparable ≠ swap autorisé.

Hors scope volontaire : lever `GEL_BASCULE`, swap papier auto, live, inventer un score shadow pour jetee.

### Leviers pour confirmées v5 (sans forcer le swap)

Confirmées v5 déjà au registre (ex. pausegain `2,2/5/5`, `1,7/4/6`). Championne papier reste `3/1,6/5` tant que gel + score manquant.

1. **Catalogue** `pausegain` densifié → juge au push `labo/strategies/**`.
2. **Faiseur** : élargir amplitude sur DD pause*-1j ; materialiser reste en pause Actions par défaut.
3. Ops : juge self-hosted PC tour ; ne pas swap hors critère gate.

- `journal.json` : stratégie suivie (`pausegain-1j`), paramètres, date d'ouverture, lignes de trades, position ouverte.
- `suivre.py` : rejoue la stratégie avec le **moteur du juge** (`simuler_detail`) séance après séance :
  - **décision** seulement sur les bougies **1j closes** (calendrier NY / pause 17:00–18:00) ;
  - **exécution** (fill à l'ouverture, stop sur H/L) aussi sur la **séance courante** dès que des minutes TradeLocker existent — pas de clôture inventée ;
  - achat au ask, vente au bid ; coûts du juge : spread, glissement, frais de nuit, frais d'ouverture ;
  - taille au risque du compte (1 %), comme au juge (~1,12 oz sur l'entrée ouverte — pas les ~2,63 oz du battement robot).
- Fraîcheur : `donnees.yml` collecte les jours UTC clos à `35 0 * * *` **et** rafraîchit la séance ouverte chaque heure lun–ven (`20 * * * 1-5`). `robot-demo.yml` rejoue le papier en boucle (~1 min), **publie** journal / `papier.json` / latent dès qu'ils bougent (filet 5 min). Mark latent = spot public (ou last labo) écrit sur `journal.position`. Live OFF.
- Aucune entrée n'est décidée par une bougie close avant `ouvert_le`.
- Les lignes déjà écrites ne sont **jamais réécrites** : chaque passage n'ajoute que les entrées et sorties nouvelles.
- `garde_fou` sur une entrée dit ce que le garde-fou du robot aurait répondu. **Règle actuelle :** le trade est compté comme au juge même si le garde-fou l'aurait refusé ; la ligne le note. Règle écrite et implication réel futur : `labo/ops/README.md`.
- `archive_1h` : l'ancien suivi sur bougies 1h (avant le 2026-12-06). Le stop n'y était pas lu, l'entrée se faisait au prix de clôture, sans coûts. Gardé pour mémoire, **hors résultat**.
- Mode **papier** uniquement. `live` et `ordre_reel` restent `false`. Aucune clé dans le dépôt.
- La page lit ce journal via `labo/sorties/papier.json`, sans le recalculer.
