# Moteur — exécution et coûts

Simulation pessimiste partagée par le juge et le journal papier. Aucun coût inventé : une valeur absente arrête le calcul (`couts.py`).

## Spread actuel

`couts.json` porte une **photo unique** (fiche TradeLocker XAUUSD, 2 déc. 2026, 13:29 Paris) : offre/demande → écart **0,11 USD/once**, recopié sur chaque heure UTC. `glissement` = demi-écart. Swaps et frais d'ouverture viennent de la même fiche, ramenés à l'once.

La sonde (`labo/sorties/sonde.json`) a `bid_ask: false` et `spread_median_par_heure_utc: null`. Les Parquet versionnés ont les colonnes `bid_c` / `ask_c` mais **sans valeurs** → on ne peut pas dériver un profil horaire depuis les données du dépôt. **Les chiffres de `couts.json` restent donc inchangés** tant qu'aucune mesure bid/ask réelle n'est écrite ici.

## Pour remplacer la photo

1. Obtenir des cotations bid/ask horaires (sonde TradeLocker avec colonnes bid/ask peuplées, ou relevés démo horodatés versionnés).
2. Remplir `spread_median_par_heure_utc` (ou écrire le dict dans `couts.json`) **sans inventer** d'heure manquante.
3. Garder l'arrêt si une heure ou un swap manque.
