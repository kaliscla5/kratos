# Agents chercheurs (étape 4)

L'IA propose, le code juge. Branchés : **Éclaireur** + **Lecteur** + **Résumeur** + **Faiseur**. Pas de LLM.

## Éclaireur

Parcourt `labo/agents/sources/` (fichiers locaux), propose les **inédits**, saute le déjà vu
(`labo/sorties/registre/sources_vues.json`). Écrit `labo/sorties/eclaireur.json`.

Avec `--web` : fetch HTTPS **allowlist** (`labo/agents/eclaireur_allowlist.json`) → HTML→texte →
fichier sous `sources/` → même scan. Timeout + taille max. Dédup URL **ou** empreinte.
Domaines hors liste refusés. Pas de secret LLM.

```bash
python -m labo.agents.eclaireur
python -m labo.agents.eclaireur --web
```

Allowlist prod (motifs aussi dans le JSON `pourquoi`) — **pas** `example.com` :

| Domaine | Motif |
| --- | --- |
| `andramarkets.com` | **Andra Markets** (URL publique exacte ; pas « Andra Market ») — notes de clôture / dashboards. |
| `gold.org` | World Gold Council Goldhub — recherche or publique. |
| `kitco.com` | KITCO News — news / analyses métaux précieux. |

Matching : hôte **exact** ou **suffixe de domaine** (ex. `www.gold.org` si `gold.org` listé) — pas de substring naïve.  
`investing.com` retiré des seeds (HTTP 403 systématique au fetch).  
`example.com` reste **uniquement** dans les fixtures de test (`tests/agents/test_eclaireur_web.py`), pas en prod.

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
- priorise **tenue** puis **pause** avant **amplitude** (serrage amp 1j déjà skip / morts)
- sur `pause*-1j` : **amplitude morte** — ne pas rejouer amp ; passer à la prochaine si tenue/pause épuisés
- palier `tenue` : 3, **5** (cran pausegain), 8, 13 (tous les crans supérieurs, pas seulement le suivant)


```bash
python -m labo.agents
# équivalent :
python -m labo.agents.faiseur
```

## Boucle (cadence)

Enchaîne **Éclaireur → Lecteur → Résumeur → Faiseur** en un run.
Soft-fail si déjà vu / rien d'inédit (pas de fake win, pas d'échec CI spam).

```bash
python -m labo.agents.boucle          # Éclaireur --web allowlist
python -m labo.agents.boucle --sans-web
```

## Après coup

```bash
python -m labo.sorties.ecrire
```

`agents.json` : `proposition_prete` / `resume_pret` / `lecture_prete` / `eclaireur_pret`. **Pas** d'autopilote merge.

## Workflow GitHub

`agents.yml` — concurrency `kratos` (`cancel-in-progress: false`). Publie `labo/sorties`
(+ `labo/agents/sources` pour Éclaireur / boucle). Aucun secret LLM. Pas de merge auto.

| Déclencheur | Rôle | Cadence |
| --- | --- | --- |
| `schedule` cron `17 7,15,23 * * *` UTC | `boucle` | 3×/jour (≈ 08:17 / 16:17 / 00:17 Europe/Paris hiver) |
| `workflow_run` après **Passage du juge** réussi | `faiseur` | chaînage post-juge (pas de fetch web) |
| `workflow_dispatch` | `eclaireur` \| `lecteur` \| `resumeur` \| `faiseur` \| `boucle` | manuel |

Éclaireur / boucle : fetch allowlist seulement. Amp `pause*-1j` = morte (Faiseur saute, passe à tenue/pause ou prochaine).

## Hors scope (plus tard)

- secret LLM / triage qualitatif LLM
- ouverture auto d'un PR stratégie / merge automatique
- toucher `INTERRUPTEUR`, barre, coûts
