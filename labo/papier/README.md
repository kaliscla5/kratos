# Journal papier

Ouvert seulement après un **oui** de Kalis dans `labo/decisions/` (écran Décisions). La décision est « Suivre pausegain-1j en papier ». Produit **Artémis**, dépôt lab **Kratos**.

## Champion (une seule)

Aujourd'hui : **pausegain-1j** (pause 3, amplitude 1,6, tenue 5). Live / `ordre_reel` / interrupteur restent OFF.

On **ne change pas** la strat papier sauf si une grille jugée **confirmée sous V4** bat clairement cette championne :

- barre en vigueur (v4) : DD ≤ 9 %, hasard ≤ 0,15, trades ≥ 40, plancher USD, coffre OK → verdict `confirmee` ;
- la championne a elle-même un **score V4 comparable** (même barre) ; sans score → aucune confirmée ne la bat ;
- `score` candidate **strictement supérieur** à celui de la championne ;
- **une seule** candidate proposée (meilleur score) ;
- **gel bascule** (`GEL_BASCULE`) : même une confirmée (ex. pausegain 2,2/5/5) ne passe pas sans `preuve_stats: true` sur le oui Décisions — preuve stats papier hors juge.

Gate : `labo/papier/champion.py` (branchée dans `labo/decisions/appliquer.py`). Audit post-juge : `python -m labo.papier.champion` → `labo/sorties/champion.json`. Aucun swap automatique.

### Leviers pour ≥1 confirmée V4 (sans forcer le swap)

Diagnostic registre (559 V4 / 0 confirmée) : le plus proche est **pausegain amp 1,8** (DD 9,3 % — 0,3 pt au-dessus). Chaîne lab :

1. **Catalogue** `pausegain` densifié (amp 1,7–2,2, pause 4, tenue 6) → juge au push `labo/strategies/**`.
2. **Faiseur** : élargir amplitude sur DD pause*-1j (plus seulement tenue/pause) ; trades pause = amp large / pause courte.
3. **prochaines** : ultra-proches (note ≥ 0,9) jusqu’à 4 / racine ; materialiser batch **16**.
4. Ops : laisser tourner juge self-hosted PC tour ; ne pas swap hors critère gate #72.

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
