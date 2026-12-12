# Agents chercheurs (étape 4)

L'IA propose, le code juge. Branchés : **Éclaireur** + **Lecteur** + **Résumeur** + **Faiseur**.
LLM Éclaireur **optionnel** (voir secret ci-dessous) ; Lecteur / Résumeur / Faiseur restent déterministes.

## Éclaireur

Parcourt `labo/agents/sources/` (fichiers locaux), propose les **inédits**, saute le déjà vu
(`labo/sorties/registre/sources_vues.json`). Écrit `labo/sorties/eclaireur.json`.

Avec `--web` : fetch HTTPS **allowlist** (`labo/agents/eclaireur_allowlist.json`) → HTML→texte →
fichier sous `sources/` → même scan. Timeout + taille max. Dédup URL **ou** empreinte.
Domaines hors liste refusés.

**Résumé LLM optionnel** : si l'env `XAI_API_KEY` est définie (non vide) **et** qu'il y a des
`nouvelles` (sources inédites), un résumé qualitatif sans chiffre est ajouté dans
`eclaireur.json` → `llm` (et `agents.json`). Sans clé : soft-skip (`llm.etat=skip`, motif
« clé absente ») — allowlist seule, **aucun faux résumé**. Clé OK mais aucune source inédite :
soft-skip « aucune nouvelle source à résumer » (pas d'appel xAI). Erreur API = soft-fail
(`etat=erreur`), le scan continue. Voir [`SOURCES.md`](SOURCES.md) § LLM pour le déblocage.

```bash
python -m labo.agents.eclaireur
python -m labo.agents.eclaireur --web
# optionnel local : export XAI_API_KEY=…  (jamais committer)
```

Allowlist prod (détail + limites : [`SOURCES.md`](SOURCES.md), JSON `pourquoi` / `limites`) :

| Domaine | Motif |
| --- | --- |
| `andramarkets.com` | **Andra Markets** — notes de clôture / dashboards. |
| `gold.org` | World Gold Council Goldhub. |
| `kitco.com` | KITCO News — métaux précieux. |
| `cmegroup.com` | CME — or futures / éducation. |
| `reuters.com` | Reuters Markets Commodities. |
| `tradingview.com` | Idées XAUUSD (allowlist stricte). |
| `investing.com` | Gold / commodities — seed présent ; **403** fréquent → soft-fail (pas de spoof UA). |
| `polymarket.com` | Prédiction finance/économie / search gold ; robots Allow ; `llms.txt`. |
| `x.com` / `twitter.com` | Domaine listé ; **aucun seed HTML** (`robots` `Disallow:/` pour `*`). |

Jusqu’à **8** nouvelles sources par scan (`MAX_NOUVELLES`). Taille max **768 KiB**.

Matching : hôte **exact** ou **suffixe de domaine** (`www.gold.org` si `gold.org` listé) — pas de substring naïve.  
Pas de placeholder `example.com` en prod : les tests mockent `kitco.com`. Respect robots/ToS ; pas de secrets.

## Lecteur

Lit une **source fournie** (fichier local), écrit `labo/sorties/lecture.json` :
idées qualitatives **sans aucun chiffre**. Pas de réseau, pas d'invention.

```bash
python -m labo.agents.lecteur labo/agents/sources/note-tenue.md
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
- saute aussi les cousins **même racine** aux **mêmes params** (pause*, barre*, londres*, …)
- priorise tenue / pause / objectifs avant amplitude (serrage amp 1j déjà skip / morts)
- sur `pause*-1j` : **amplitude morte** — ne pas rejouer amp ; passer à la prochaine si tenue/pause épuisés
- paliers multi-familles : `tenue`, `fenetre`, `objectif_r`, `ema`, `breakeven_r`, `swing`, …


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

## Matérialiser (post-proposition, batch)

Après Faiseur / boucle : `python -m labo.agents.materialiser --ecrire --limite 12`

- lit `proposition.json` **et** `prochaines` (toutes racines : pause*, barre, londres, newyork, orc, pullback, sweep, tjr)
- écrit jusqu’à **N** familles **un point** sous `labo/strategies/<slug>.py` (défaut N=12, fourchette utile 5–15)
- soft-skip si déjà catalogue / déjà jugé / fichier présent / famille inconnue / live-ordre (anti-doublon in-batch)
- `agents.yml` publie `labo/strategies/**` → **path trigger** `juge.yml` (un run = jusqu’à N essais)
- live / ordre / `INTERRUPTEUR` **inchangés** (éteints)
- LLM agents = **Grok / xAI** (`XAI_API_KEY`, `XAI_MODEL`) par défaut — Éclaireur aujourd’hui ; Lecteur / Résumeur / Faiseur restent déterministes
- POC optionnel (off) : `LLM_PROVIDER=apinex` + `APINEX_API_KEY` → OpenAI-compat APInex (`free/gpt-6-luna`). **Pas** le défaut prod.

```bash
python -m labo.agents.materialiser                     # dry-run batch
python -m labo.agents.materialiser --ecrire --limite 12
python -m labo.agents.materialiser --ecrire --une      # legacy : proposition.json seule
```

Boucle rejet → props : juge (`jetee` / hasard-`gardee` / `retenue`) → `prochaines`
→ Faiseur deltas ciblés (DD / hasard / trades, saute cousins déjà jugés) →
materialiser batch (≤12) → juge.

## Après coup

```bash
python -m labo.sorties.ecrire
```

`agents.json` : `proposition_prete` / `resume_pret` / `lecture_prete` / `eclaireur_pret`. Pas d'ordre réel.

## Workflow GitHub

`agents.yml` — concurrency `kratos` (`cancel-in-progress: false`). Publie `labo/sorties`
(+ `labo/agents/sources` pour Éclaireur / boucle ; + `labo/strategies` si matérialisé).

| Déclencheur | Rôle | Cadence |
| --- | --- | --- |
| `schedule` cron `17 7,11,15,23 * * *` UTC | `boucle` | 4×/jour (≈ 08:17 / 12:17 / 16:17 / 00:17 Europe/Paris hiver) |
| `workflow_run` après **Passage du juge** réussi | `faiseur` | chaînage post-juge (pas de fetch web) + materialiser |
| `workflow_dispatch` | `eclaireur` \| `lecteur` \| `resumeur` \| `faiseur` \| `boucle` | manuel |

Éclaireur / boucle : fetch allowlist + résumé LLM si secret présent.
Amp `pause*-1j` = morte (Faiseur saute, passe à tenue/pause ou prochaine).

### Secret LLM (optionnel)

Nom GitHub Actions attendu : **`XAI_API_KEY`** (même nom que l'env runtime).

Comment Kalis l'ajoute :

1. Créer une clé sur [console.x.ai](https://console.x.ai) (API Keys).
2. Repo kratos → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**.
3. Name : `XAI_API_KEY` — Value : la clé (jamais dans un fichier versionné ni un JSON).
4. Relancer `agents.yml` (Éclaireur ou Boucle). Sans ce secret, le workflow passe une env vide → soft-skip.

Optionnel : secret / env `XAI_MODEL` (défaut `grok-4.7`) pour forcer un autre modèle chat.

### POC free / routeur (feature flags, pas défaut prod)

Local / lab seulement — **ne pas** activer en Actions sans GO explicite.

| Env | Rôle |
| --- | --- |
| `LLM_PROVIDER=apinex` | Force Éclaireur → APInex (sans routeur) |
| `LLM_ROUTER=1` | Active `llm_routeur` : volume Éclaireur → free (Apinex→Groq→OpenRouter) si clé, sinon xAI |
| `APINEX_API_KEY` | Clé `sk-apx…` ([apinex.bond](https://apinex.bond)) |
| `GROQ_API_KEY` / `OPENROUTER_API_KEY` | Free tiers alternatifs (routeur) |
| `APINEX_MODEL` | Défaut `free/gpt-6-luna` |
| `APINEX_BASE_URL` | Défaut `https://api.apinex.bond/v1` |

Sans ces flags, le comportement reste **100 % xAI**. Soft-skip si clé absente.
Juge / lab / materialiser : **jamais** de LLM. Faiseur / Lecteur / Résumeur : déterministes aujourd’hui ; si LLM un jour → Grok (haute/moyenne).

## Hors scope (plus tard)

- toucher `INTERRUPTEUR`, barre, coûts
- LLM sur Lecteur / Résumeur / Faiseur (si branché : **Grok / `XAI_*`**, même secret Éclaireur)
- ordre réel / live
- swap défaut LLM vers APInex / free-tier aggregator
