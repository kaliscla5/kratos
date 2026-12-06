# Agents chercheurs (étape 4)

L'IA propose, le code juge. Branchés : **Faiseur** + **Lecteur**. Pas de LLM.

## Faiseur

Lit `labo/strategies/CONTRAT.md` + `labo/sorties/dernier_passage.json` (`prochaines`),
écrit **une** `labo/sorties/proposition.json`.

Règles dures (en code) :

- une seule hypothèse (`strategie_id` / `famille` + au plus un levier dans `delta_grille`)
- `ordre: false`, `live: false`
- aucun champ PnL / marché inventé (le juge calcule)
- saute les `(strategie_id, params)` déjà présents dans `dernier_passage` / `registre/verdicts.json`
- saute aussi les cousins `pause*` aux **mêmes params** (même logique `Pause`)

```bash
python -m labo.agents
# équivalent :
python -m labo.agents.faiseur
```

## Lecteur

Lit une **source fournie** (fichier local), écrit `labo/sorties/lecture.json` :
idées qualitatives **sans aucun chiffre**. Pas de réseau, pas d'invention.

```bash
python -m labo.agents.lecteur labo/agents/sources/exemple-lecteur.md
```

## Après coup

```bash
python -m labo.sorties.ecrire
```

`agents.json` : `proposition_prete` ou `lecture_prete`. **Pas** d'autopilote merge.

## Workflow GitHub

`agents.yml` — **à la main** (`workflow_dispatch`) : choisir `faiseur` ou `lecteur` (+ chemin source).
Groupe concurrency `kratos`. Publie seulement `labo/sorties`.

## Hors scope (plus tard)

- Éclaireur web, Résumeur
- secret LLM
- ouverture auto d'un PR stratégie / merge automatique
- toucher `INTERRUPTEUR`, barre, coûts
