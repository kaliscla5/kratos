# Juge Artémis

Barre écrite d'avance (`barre.json`), versionnée dans `barres/v<N>.json`. Un verdict porte la version qui l'a produit et ne change plus.

## Passage vers « confirmée »

1. **Gardée** — recherche et validation : `trades ≥ trades_min`, `resultat_usd > 0`, `resultat_usd ≥ resultat_min_usd` (si fixé), `perte_max_pct ≤ perte_max_pct`.
2. **Retenue** — part de hasard ≤ `hasard_max` (séries de contrôle sur tout le registre de la version).
3. **Confirmée** — coffre : mêmes exigences de trades / gain / plancher USD / perte max (`perte_max_pct_coffre`).

Le coffre s'ouvre une fois par identité **et** par fenêtre `zones_coffre` (aussi une fois par stratégie+params+source sur cette fenêtre). Même dates + barre plus stricte → rejugement sans rouvrir. Nouvelles dates (coffre neuf) → réouverture.

## Barre en vigueur

| | v4 | v5 (après) |
|---|---|---|
| Horizon (fin coffre, exclusive) | 2026-12-09 | **2026-12-12** |
| Répartition R/V/C | ~50/25/25 | ~50/25/25 (R/V inchangées) |
| `trades_min` | 40 | 40 |
| `perte_max_pct` / coffre | 9 / 9 | 9 / 9 |
| `hasard_max` | 0,15 | 0,15 |
| `resultat_min_usd` | 100 | 100 |
| Coffre | une fois / identité | une fois / identité × fenêtre |

`resultat_min_usd` est le plancher de stabilité OOS : un gain mince (ex. +10 USD au coffre) ne confirme plus. Le journal paper live n'a pas assez de trades clos pour servir de baseline chiffrée ; le proxy est ce plancher sur les trois zones du juge.

## Taux de surapprentissage

Mesuré par `labo/juge/surapprentissage.py` à chaque passage, repris dans `dernier_passage.json` et `apercu.json` (chip Aperçu à côté de Web allowlist) :

- **IS+** : `recherche.resultat_usd > 0`
- **Tombe OOS** : parmi les IS+, `validation.resultat_usd ≤ 0`
- **Taux** : `tombes / is_positifs` (sinon `null` — on n'invente pas de %)

Même définition que l'ancien moteur démo (`risque_de_surapprentissage`). Le juge continue de jeter ces essais ; le taux les rend visibles. Live OFF.

## Champion papier (post-juge)

Après un passage, `python -m labo.papier.champion` écrit `labo/sorties/champion.json` :
swap papier **seulement** si une grille **confirmée** sous cette barre bat clairement la championne actuelle (`pausegain-1j` aujourd'hui) au score. Une seule championne. Aucun swap automatique — la gate refuse aussi un oui Décisions hors critère (`labo/decisions/appliquer.py`).

## Hors périmètre

Pas d'activation live. L'interrupteur reste éteint. Pas de prix inventés.
