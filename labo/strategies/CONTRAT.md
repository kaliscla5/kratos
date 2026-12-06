# Contrat stratégies (labo papier XAUUSD)

Source de vérité pour écrire une nouvelle stratégie. Les agents (étape 4, plus tard) et
les humains s’y conforment. Le juge et la barre ne se négocient pas ici.

## Interface minimale

Chaque famille sous `labo/strategies/` est une sous-classe de `Strategie`
(`labo/strategies/base.py`) :

```python
class MaFamille(Strategie):
    description = "…"          # ce que fait la famille
    idee = "…"                 # une phrase sans chiffre (cartes)
    unites = ("15min",)        # unités du catalogue
    grille = {"param": [val]}  # produit cartésien = essais

    def __init__(self, unite: str):
        super().__init__(unite)
        self.id = f"mafamille-{unite}"

    def decider(self, bougies, params, en_position) -> Entree | str | None:
        # None = rien ; Entree(sens, stop, objectif=…) = ouvrir ;
        # SORTIE = fermer à la prochaine ouverture
        …
```

- `decider` ne reçoit que les bougies jusqu’à t inclus (pas de look-ahead).
- Tout `Entree` a un `stop` du bon côté ; `objectif` en prix absolu si besoin.
- Pas d’appel réseau. Pas d’ordre live — papier uniquement.
- Découverte : `labo/strategies/catalogue.py` importe tout module du dossier
  (sauf `base` / `catalogue`).

## Règles dures

1. **Pas de contournement de la barre.** Trades min, gain > 0, perte max, hasard :
   `labo/juge/barre.py` / `barre.json`. Une stratégie n’assouplit rien.
2. **Grille honnête**, écrite avant le juge. Une stratégie « un point »
   (ex. pullback ami) = une seule combinaison dans `grille`.
3. **Tests.** Chaque famille a un test unitaire (setup typique + hors setup).
4. **Catalogue.** Après ajout : présent dans `catalogue()`, compteurs des tests
   `test_catalogue` / `test_ecrire` à jour.

## Utilité du labo (points 1–5)

Après un passage juge, sans rouvrir les CSV, on doit pouvoir lire dans
`labo/sorties/dernier_passage.json` :

1. **Feedback riche** — motif + métriques + `proximite` (note / rang proche|loin|mort)
2. **Itération** — `prochaines` : hypothèses contrôlées par famille
3. **Ce contrat** — format figé ; les agents ne réinventent pas le moteur
4. **Pas d’agents trop tôt** — ordre : labo utile → robot démo → journal papier → agents
5. **Critère utile** — `labo_utile` : idées testées, proches, mortes, prochaine hypothèse

Voir `labo/juge/proximite.py`, `labo/juge/iteration.py`, `labo/agents/` (Faiseur →
`proposition.json`), et la section `agents` écrite par `labo/sorties/ecrire.py`.

## Exemple

`pullback` — tendance 1h (EMA50/200), pullback 15m vers EMA21, stop ATR, objectif 2R.
Grille : un point. Fichier `labo/strategies/pullback.py`.
