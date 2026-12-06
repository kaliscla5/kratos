# Agents chercheurs (étape 4)

L'IA propose, le code juge. Premier branchement = **Faiseur** minimal, sans LLM.

## Faiseur

Lit `labo/strategies/CONTRAT.md` + `labo/sorties/dernier_passage.json` (`prochaines`),
écrit **une** `labo/sorties/proposition.json`.

Règles dures (en code) :

- une seule hypothèse (`strategie_id` / `famille` + au plus un levier dans `delta_grille`)
- `ordre: false`, `live: false`
- aucun champ PnL / marché inventé (le juge calcule)
- saute les `(strategie_id, params)` déjà présents dans `dernier_passage` / `registre/verdicts.json`
- saute aussi les cousins `pause*` aux **mêmes params** (même logique `Pause` — pas de clone pausestop)

```bash
python -m labo.agents
# équivalent :
python -m labo.agents.faiseur
```

Puis rafraîchir la page labo :

```bash
python -m labo.sorties.ecrire
```

`agents.json` passe à `proposition_prete` si la proposition est valide. **Pas** d'autopilote merge : un humain (ou PR suivant) matérialise la grille dans `labo/strategies/*.py`, puis `juge.yml`.

## Workflow GitHub

`agents.yml` — **à la main seulement** (`workflow_dispatch`). Groupe concurrency `kratos` (ne chevauche pas juge/collecte). Publie `proposition.json` + sorties via `publier.sh`. **Ne merge pas**, n'ouvre pas de PR stratégie, ne touche ni barre ni interrupteur.

## Hors scope (PR suivants)

- LLM / secret API
- Éclaireur web, Lecteur, Résumeur
- ouverture auto d'un PR stratégie / merge automatique
- toucher `INTERRUPTEUR`, barre, coûts
