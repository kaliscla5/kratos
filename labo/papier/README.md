# Journal papier

Ouvert seulement après un **oui** de Kalis dans `labo/decisions/` (écran Décisions). La décision est « Suivre pausegain-1j en papier ». Produit **Artémis**, dépôt lab **Kratos**.

## Multi-paper (official + shadows)

Config : `labo/papier/papers.json`. Module : `labo/papier/carnets.py`.

| Carnet | Rôle | Params | Journal |
|--------|------|--------|---------|
| `official` | championne gelée | pause 4 / amp 1,7 / tenue 6 | `journal.json` |
| `shadow-2255` | shadow | 2,2 / 5 / 5 | `carnets/shadow-2255.json` |
| `shadow-2155` | shadow | 2,1 / 5 / 5 | `carnets/shadow-2155.json` |

- **Activer / avancer** : le robot démo appelle `suivre_tous` ; ou `python -m labo.papier.carnets`.
- **Lire les PnL** : `labo/sorties/papier.json` → `journal_meta.resultat_net_usd` (official) et `multi_paper.carnets[]` / `multi_paper.comparaison` (deltas shadow vs official). Aussi dans `robot.json` → `papier.carnets`.
- **Preuve stats** : `python -m labo.papier.preuve` → `labo/sorties/preuve.json` (aussi embarqué dans `papier.json` → `multi_paper.preuve_stats`). Dashboard : bloc **Preuve stats** sous les carnets. Seuils écrits ci-dessous. Mesurer ≠ lever le gel.
- **Dashboard** : vue **Papier et live** (`index.html#papier`) — bloc « Stratégies en cours » (rôle Officielle / Shadow, grille, PnL, delta vs official, gel) puis **Preuve stats**. Aperçu station 07 indique le nombre de carnets.
- **Gel** : `GEL_BASCULE` ne s'applique qu'à l'official (`appliquer` / gate). Les shadows ne swapent rien.
- Live / `ordre_reel` / interrupteur restent OFF.

## Champion (une seule official)

Aujourd'hui : **pausegain-1j** (pause 4, amplitude 1,7, tenue 6) — variante v5
confirmée scorante (ENG-158) ; l'ancienne ligne 3/1,6/5 reste jetée DD. Live /
`ordre_reel` / interrupteur restent OFF. `GEL_BASCULE` inchangé.

On **ne change pas** la strat papier sauf si une grille jugée **confirmée sous la barre en vigueur** bat clairement cette championne :

- barre en vigueur (**v5**) : DD <= 9 %, hasard <= 0,15, trades >= 40, plancher USD, coffre OK → verdict `confirmee` ;
- la championne a elle-même un **score comparable** (même barre) ; sans score → aucune confirmée ne la bat ;
- `score` candidate **strictement supérieur** à celui de la championne ;
- **une seule** candidate proposée (meilleur score) ;
- **gel bascule** (`GEL_BASCULE`) : même une confirmée (ex. pausegain 2,2/5/5) ne passe pas sans `preuve_stats: true` sur le oui Décisions — preuve stats papier hors juge.

Gate : `labo/papier/champion.py` (branchée dans `labo/decisions/appliquer.py`). Audit post-juge : `python -m labo.papier.champion` → `labo/sorties/champion.json`. Aucun swap automatique. Live OFF.

### Chemin « confirmée comparable » sous v5 (sans lever le gel)

ENG-158 : grille suivie basculée sur variante **`4/1,7/6`** (confirmée v5, score
~695) — score comparable OK. L’ancienne `3/1,6/5` reste jetée (DD 10,1 %). Catalogue
`pausegain` densifié (amp 1,85 / 1,95 / 2,1) pour le prochain passage juge. Gel
inchangé → même si `2,2/5/5` (score ~1059) bat au score, `swap_autorise=false`
sans `preuve_stats`.

Pour qu’une confirmée soit **comparable** (règle score, ENG-144 inchangée) :

1. La grille suivie (ou une variante **suivie**) doit obtenir un score sous v5 (passer zones → garde+) — on n’invente pas de score pour une jetee.
2. Relancer / laisser tourner le juge, puis `python -m labo.papier.champion` (UTF-8 stdout ; fix cp1252 run #43).
3. Gel + `preuve_stats` restent un second verrou : comparable ≠ swap autorisé.

Hors scope volontaire : lever `GEL_BASCULE`, swap papier auto, live, inventer un score shadow pour jetee, auto-`preuve_stats` depuis un delta shadow (reste manuel).

## Preuve stats papier (avant tout GO de gel)

Le score juge **ne suffit pas**. La preuve se lit sur les **3 carnets** (official + 2 shadows), même fenêtre, live OFF.

| Critère | Seuil |
| --- | --- |
| Live / ordre réel | OFF sur papers + journaux |
| Carnets | official + 2 shadows ouverts |
| Alignement | même `ouvert_le` et même dernière bougie 1j fermée |
| Séances | ≥ **20** séances 1j closes depuis `ouvert_le` |
| Trades | ≥ **8** trades fermés **par** carnet |
| PnL | shadow bat official d’au moins **+50 USD** (trades fermés) |
| DD plafond | DD shadow ≤ **9 %** (même plafond que la barre v5) |
| DD vs official | DD shadow ≤ DD official **+ 1,5 pt** |
| Gel / swap | `GEL_BASCULE` reste True ; aucun swap auto ; `preuve_stats` manuel |

`preuve_atteinte: true` veut dire **seuils atteints**. Ça n’écrit pas `preuve_stats: true` et ça ne swap pas. Lever le gel = PR dédiée **après GO Kalis**.

40 trades = barre du **juge** (backtest). Le papier 1j n’a pas ce volume en quelques semaines ; 8 trades / 20 séances est le plancher forward, pas un substitut au juge.

CLI : `python -m labo.papier.preuve`.

### Leviers pour confirmées v5 (sans forcer le swap)

Confirmées v5 au registre : `1,7/4/6` (suivie), `2,2/5/5`, `2,2/5/4`, `1,7/4/5,5`.

1. **Catalogue** `pausegain` densifié (crans amp fins) → juge au push `labo/strategies/**`.
2. **Faiseur** : élargir amplitude sur DD pause*-1j ; materialiser actif par défaut (`KRATOS_PAUSE_MATERIALISER||0`).
3. Ops : juge self-hosted PC tour ; ne pas swap hors critère gate.

- `journal.json` : stratégie suivie (`pausegain-1j`), paramètres, date d'ouverture, lignes de trades, position ouverte.
- `suivre.py` : rejoue la stratégie avec le **moteur du juge** (`simuler_detail`) séance après séance :
  - **décision** seulement sur les bougies **1j closes** (calendrier NY / pause 17:00–18:00) ;
  - **exécution** (fill à l'ouverture, stop sur H/L) aussi sur la **séance courante** dès que des minutes TradeLocker existent — pas de clôture inventée ;
  - achat au ask, vente au bid ; coûts du juge : spread, glissement, frais de nuit, frais d'ouverture ;
  - taille au risque du compte (1 %), comme au juge (~1,12 oz sur l'entrée ouverte — pas les ~2,63 oz du battement robot).
- Fraîcheur : `donnees.yml` collecte les jours UTC clos à `35 0 * * *` **et** rafraîchit la séance ouverte chaque heure lun–ven (`20 * * * 1-5`). Les crons GitHub restent le filet ; la tâche Windows `KratosCollecteDonnees1h` dispatch `donnees.yml` chaque heure en séance or s’il n’y a pas déjà un run en file ou en cours (`labo/ops/planificateur-collecte.md`). `robot-demo.yml` rejoue le papier en boucle (~1 min), **publie** journal / `papier.json` / latent dès qu'ils bougent (filet 5 min). Mark latent = spot public (ou last labo) écrit sur `journal.position`. Alerte dashboard + `veille-robot.yml` si battement > 20 min ou bougies > 3 h en séance. Live OFF.
- Aucune entrée n'est décidée par une bougie close avant `ouvert_le`.
- Les lignes déjà écrites ne sont **jamais réécrites** : chaque passage n'ajoute que les entrées et sorties nouvelles.
- `garde_fou` sur une entrée dit ce que le garde-fou du robot aurait répondu. **Règle actuelle :** le trade est compté comme au juge même si le garde-fou l'aurait refusé ; la ligne le note. Règle écrite et implication réel futur : `labo/ops/README.md`.
- `archive_1h` : l'ancien suivi sur bougies 1h (avant le 2026-12-06). Le stop n'y était pas lu, l'entrée se faisait au prix de clôture, sans coûts. Gardé pour mémoire, **hors résultat**.
- Mode **papier** uniquement. `live` et `ordre_reel` restent `false`. Aucune clé dans le dépôt.
- La page lit ce journal via `labo/sorties/papier.json`, sans le recalculer.
