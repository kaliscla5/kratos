# Moteur — exécution et coûts

Simulation pessimiste partagée par le juge et le journal papier. Aucun coût inventé : une valeur absente arrête le calcul (`couts.py`).

## Spread actuel

`couts.json` porte un **profil mesuré** (TradeLocker `get_quotes` bp/ap, compte démo) : médiane ask−bid par heure UTC réellement échantillonnée. Heures absentes **non inventées** (le moteur prend le max connu). `glissement` = moitié de la médiane des spreads mesurés. Swaps et frais d'ouverture restent ceux de la fiche TradeLocker (2 déc. 2026), ramenés à l'once.

L'historique de bougies (`get_price_history`) n'a **ni bid ni ask** (`bid_ask: false` dans la sonde ; Parquet `bid_c`/`ask_c` vides). La voie mesurable est la cotation live : `get_quotes` → `bp` / `ap`.

## Pipeline de mesure (câblé)

1. Journal : `labo/sorties/spreads.json` — échantillons `{t, heure_utc, bid, ask, spread}` + médiane **seulement** pour les heures UTC réellement vues.
2. Module : `python -m labo.donnees.mesurer_spread` (secrets `TL_*`, comme la sonde).
3. Workflow : `.github/workflows/spreads.yml` — cron horaire UTC + `workflow_dispatch`. **N'écrit pas** `couts.json` (accumulation seule).
4. Application manuelle / PR : `python -m labo.donnees.mesurer_spread --sans-echantillon --appliquer` quand `heures_couvertes` ≥ 12.

### Re-mesurer / réappliquer

1. Vérifier les secrets Actions `TL_EMAIL`, `TL_MOT_DE_PASSE`, `TL_SERVEUR`.
2. GitHub → Actions → **Mesure spread live** → **Run workflow** (branche `main`), ou laisser le cron `12 * * * *`.
3. Suivre `labo/sorties/spreads.json` (`heures_couvertes`). Week-end / pause marché : certaines heures resteront vides — **ne pas les inventer**.
4. Pour remplacer le profil dans `couts.json` (≥ 12 h UTC distinctes, réglable) :

```bash
python -m labo.donnees.mesurer_spread --sans-echantillon --appliquer
# ou, après un nouvel échantillon :
python -m labo.donnees.mesurer_spread --appliquer
```

`--appliquer` refuse si la couverture est insuffisante ; écrit dans `couts.json` uniquement les heures mesurées. Swaps / frais d'ouverture restent ceux de la fiche.
