# Agents chercheurs (étape 4)

L'IA propose, le code juge. Branchés : **Éclaireur** + **Lecteur** + **Résumeur** + **Faiseur**. Pas de LLM.

## Éclaireur

Parcourt `labo/agents/sources/` (fichiers locaux), propose les **inédits**, saute le déjà vu
(`labo/sorties/registre/sources_vues.json`). Écrit `labo/sorties/eclaireur.json`.
Pas de réseau.

```bash
python -m labo.agents.eclaireur
```

## Lecteur

Lit une **source fournie** (fichier local), écrit `labo/sorties/lecture.json` :
idées qualitatives **sans aucun chiffre**. Pas de réseau, pas d'invention.

```bash
python -m labo.agents.lecteur labo/agents/sources/exemple-lecteur.md
```

## Résumeur

Lit `lecture.json` + `CONTRAT.md`, écrit `labo/sorties/resume.json` :
synthèse qualitative **sans chiffre de marché**. Alimente le Faiseur plus tard.

```bash
python -m labo.agents.resumeur
```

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

## Après coup

```bash
python -m labo.sorties.ecrire
```

`agents.json` : `proposition_prete` / `resume_pret` / `lecture_prete` / `eclaireur_pret`. **Pas** d'autopilote merge.

## Workflow GitHub

`agents.yml` — **à la main** (`workflow_dispatch`) : `eclaireur` | `lecteur` | `resumeur` | `faiseur`.
Groupe concurrency `kratos`. Publie seulement `labo/sorties`.

## Hors scope (plus tard)

- Éclaireur web (HTTP)
- secret LLM
- ouverture auto d'un PR stratégie / merge automatique
- toucher `INTERRUPTEUR`, barre, coûts
