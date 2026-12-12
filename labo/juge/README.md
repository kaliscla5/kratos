# Juge Artémis

Barre écrite d'avance (`barre.json`), versionnée dans `barres/v<N>.json`. Un verdict porte la version qui l'a produit et ne change plus.

## Passage vers « confirmée »

1. **Gardée** — recherche et validation : `trades ≥ trades_min`, `resultat_usd > 0`, `resultat_usd ≥ resultat_min_usd` (si fixé), `perte_max_pct ≤ perte_max_pct`.
2. **Retenue** — part de hasard ≤ `hasard_max` (séries de contrôle sur tout le registre de la version).
3. **Confirmée** — coffre : mêmes exigences de trades / gain / plancher USD / perte max (`perte_max_pct_coffre`).

Le coffre ne s'ouvre qu'une fois par identité (et une fois par stratégie+params+source). Une barre plus stricte rejuges un résultat déjà enregistré sans rouvrir.

## Barre en vigueur

| | v3 (avant) | v4 (après) |
|---|---|---|
| Horizon (fin coffre) | 2026-12-02 | 2026-12-09 |
| Répartition R/V/C | ~60/20/20 | ~50/25/25 |
| `trades_min` | 30 | 40 |
| `perte_max_pct` / coffre | 10 / 10 | 9 / 9 |
| `hasard_max` | 0,25 | 0,15 |
| `resultat_min_usd` | — | 100 |

`resultat_min_usd` est le plancher de stabilité OOS : un gain mince (ex. +10 USD au coffre) ne confirme plus. Le journal paper live n'a pas assez de trades clos pour servir de baseline chiffrée ; le proxy est ce plancher sur les trois zones du juge.

## Champion papier (post-juge)

Après un passage, `python -m labo.papier.champion` écrit `labo/sorties/champion.json` :
swap papier **seulement** si une grille **confirmée** sous cette barre bat clairement la championne actuelle (`pausegain-1j` aujourd'hui) au score. Une seule championne. Aucun swap automatique — la gate refuse aussi un oui Décisions hors critère (`labo/decisions/appliquer.py`).

## Hors périmètre

Pas d'activation live. L'interrupteur reste éteint. Pas de prix inventés.
