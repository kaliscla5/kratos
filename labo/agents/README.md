# Agents chercheurs (étape 4)

L'IA propose, le code juge. Branchés : **Éclaireur** + **Lecteur** + **Résumeur** + **Faiseur**.
LLM Éclaireur **optionnel** (voir secret ci-dessous) ; Lecteur / Résumeur / Faiseur restent déterministes.

## Éclaireur

Parcourt `labo/agents/sources/` (fichiers locaux), propose les **inédits**, saute le déjà vu
(`labo/sorties/registre/sources_vues.json`). Écrit `labo/sorties/eclaireur.json`.

Avec `--web` : fetch HTTPS **allowlist** (`labo/agents/eclaireur_allowlist.json`) → HTML→texte →
fichier sous `sources/` → même scan. Timeout + taille max. Dédup URL **ou** empreinte.
Domaines hors liste refusés.

**Firecrawl (optionnel)** : si `FIRECRAWL_API_KEY` est définie, secours scrape
([API `/v2/scrape`](https://docs.firecrawl.dev/)) quand le fetch naïf échoue ou renvoie un texte
trop court. Allowlist toujours respectée. Sans clé / `FIRECRAWL=0` : comportement actuel
(fetch naïf seul). Bloc `web.firecrawl` dans `eclaireur.json` (etat / motif / utilises, jamais la clé).

**Résumé + faits sourcés (LLM optionnel)** : si l'env `XAI_API_KEY` (ou routeur Apinex) est
définie **et** qu'il y a des `nouvelles`, un résumé qualitatif sans chiffre **et** des
`llm.faits[]` (prise + `source_url` / `ancre` / `page` si dispo) sont ajoutés dans
`eclaireur.json`. Un `extrait-eclaireur.md` (puces) est écrit sous `sources/` pour
alimenter Lecteur → Faiseur — pas d'UI. Soft-skip si clé absente ou aucune nouvelle ;
extraction vide = soft (`extraction=vide`), pas de faux faits. `ECLAIREUR_FAITS=0` =
résumé seul. Erreur API = soft-fail, le scan continue. Voir [`SOURCES.md`](SOURCES.md).

```bash
python -m labo.agents.eclaireur
python -m labo.agents.eclaireur --web
# optionnel local : export XAI_API_KEY=…  (jamais committer)
# optionnel secours scrape : export FIRECRAWL_API_KEY=…  (jamais committer)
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
| `lbma.org.uk` | LBMA prix / données or publiques. |

Jusqu’à **12** nouvelles sources par scan (`MAX_NOUVELLES`). Taille max **768 KiB**.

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
- **pas de mi-palier non entier** (`swing` / `atr` / `ema` / `heure_sortie` / `mss_barres` / `fenetre`)
- **stop densifier** londres / newyork / orc / sweep / tjr (recherche en perte depuis le 16/12)
- pullback : seulement leviers de risque (`buffer_atr`, `cap_atr`, `atr`)
- pause : seulement un cran vraiment inédit (famille saturée)


```bash
python -m labo.agents
# équivalent :
python -m labo.agents.faiseur
```

Post-juge (`python -m labo.agents`) : si aucun levier inédit, même soft-skip que la boucle — sortie 0, refus journalisé, `proposition.json` inchangée. Contrat manquant, live ou ordre restent un échec dur.

## Boucle (cadence)

Enchaîne **Éclaireur → Lecteur → Résumeur → Faiseur** en un run.
Soft-fail si déjà vu / rien d'inédit (pas de fake win, pas d'échec CI spam).

```bash
python -m labo.agents.boucle          # Éclaireur --web allowlist
python -m labo.agents.boucle --sans-web
```

## Matérialiser (post-proposition, batch)

Après Faiseur / boucle : `python -m labo.agents.materialiser --ecrire --limite 12`

- lit `proposition.json` **et** `prochaines` (auto : pause inédite, barre, pullback risque — plus de densifier londres / newyork / orc / sweep / tjr)
- écrit jusqu’à **N** familles **un point** sous `labo/strategies/<slug>.py` (défaut N=12, fourchette utile 5–15)
- soft-skip si déjà catalogue / déjà jugé / fichier présent / famille inconnue / live-ordre (anti-doublon in-batch)
- **pause anti-spam juge** : env / var repo `KRATOS_PAUSE_MATERIALISER` ∈ `{1,true,oui,on}` → `etat=pause`, **0** fichier (pas de path trigger). Actions : défaut `0` (écrit les grilles) si var absente. Re-pause : var = `1`. Faiseur peut encore écrire `proposition.json`.
- `agents.yml` publie `labo/strategies/**` avec `GITHUB_TOKEN` (github-actions[bot]) : GitHub ne déclenche **aucun** workflow sur un tel push, donc le path trigger de `juge.yml` ne part pas. Relais : `declencher-juge.yml` (`workflow_run` après agents réussi) lance `juge.yml` par `workflow_dispatch` si des grilles/la barre sont plus récentes que le dernier juge réussi ; filet : cron `juge.yml` 08:47 / 20:47 UTC. Pas de PAT.
- Ce juge dispatché par le bot ne déclenche pas non plus le `workflow_run` Faiseur de `agents.yml`. Après succès, `declencher-juge.yml` attend ce run puis lance `agents.yml` `role=faiseur`, sauf si un run agents est déjà en file. Le juge `schedule` garde le chaînage `workflow_run`.
- live / ordre / `INTERRUPTEUR` **inchangés** (éteints)
- LLM agents = Éclaireur seulement ; Lecteur / Résumeur / Faiseur restent déterministes
- Actions (`agents.yml`) : `LLM_ROUTER=1` + secret `APINEX_API_KEY` → volume free Apinex ; fallback secret `XAI_API_KEY`. Live OFF.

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
| `workflow_run` après **Passage du juge** réussi | `faiseur` | chaînage post-juge planifié (pas de fetch web) + materialiser |
| `declencher-juge.yml` après juge bot réussi | `faiseur` | le dispatch bot ne produit pas de `workflow_run` ; le relais attend le juge puis dispatch |
| `workflow_dispatch` | `eclaireur` \| `lecteur` \| `resumeur` \| `faiseur` \| `boucle` | manuel |

Éclaireur / boucle : fetch allowlist + résumé LLM si secret présent.
Amp `pause*-1j` = morte (Faiseur saute, passe à tenue/pause ou prochaine).

### Secrets LLM + Firecrawl (Actions)

Workflow `agents.yml` injecte `LLM_ROUTER=1` + secrets (jamais committer une valeur).

| Secret Actions | Rôle |
| --- | --- |
| **`APINEX_API_KEY`** | Volume Éclaireur via routeur (Apinex `free/gpt-6-luna`) — **à coller** |
| `XAI_API_KEY` | Fallback si pas d’Apinex, et repli si l’appel Apinex échoue (ex. HTTP 402) |
| `FIRECRAWL_API_KEY` | Secours scrape allowlist (Firecrawl). Absent = fetch naïf seul |

**Où coller `sk-apx…` (Kalis) :**

1. Repo [kaliscla5/kratos](https://github.com/kaliscla5/kratos) → **Settings** → **Secrets and variables** → **Actions**.
2. **New repository secret** → Name exact : `APINEX_API_KEY` → Value : la clé Apinex (préfixe `sk-apx`).
3. Ou CLI : `gh secret set APINEX_API_KEY -R kaliscla5/kratos` (colle la valeur dans le prompt local, pas dans le chat).
4. Relancer **Agents** (rôle `eclaireur` ou `boucle`). Vérifier `labo/sorties/eclaireur.json` → `llm.etat=ok`, `live`/`ordre` false.

Ne jamais coller la clé dans un issue, PR, chat agent, ni fichier versionné.

### Flags routeur (référence)

| Env | Rôle |
| --- | --- |
| `LLM_ROUTER=1` | Active `llm_routeur` : volume Éclaireur → free (Apinex→Groq→OpenRouter) si clé, sinon xAI. Si l’appel free échoue et que `XAI_API_KEY` est présente, un seul repli xAI |
| `LLM_PROVIDER=apinex` | Force Éclaireur → APInex (sans routeur) |
| `APINEX_API_KEY` | Clé `sk-apx…` ([apinex.bond](https://apinex.bond)) |
| `GROQ_API_KEY` / `OPENROUTER_API_KEY` | Free tiers alternatifs (routeur) |
| `APINEX_MODEL` | Défaut `free/gpt-6-luna` |
| `APINEX_BASE_URL` | Défaut `https://api.apinex.bond/v1` |
| `KRATOS_PAUSE_MATERIALISER` | `1`/`true`/`oui`/`on` = pause Faiseur→materialiser (anti-spam juge). Actions : var repo, défaut `0` (écrit). Re-pause : `1` |
| `FIRECRAWL_API_KEY` | Clé Firecrawl (`fc-…`) — secours allowlist Éclaireur |
| `FIRECRAWL` | `0`/`false`/`off` = désactive Firecrawl même avec clé ; absent + clé = ON |
| `FIRECRAWL_BASE_URL` | Optionnel (défaut `https://api.firecrawl.dev/v2/scrape`) |

Sans `LLM_ROUTER` / `LLM_PROVIDER`, défaut code = **xAI** (même si clé Apinex présente). Soft-skip si clé absente.
Juge / lab / materialiser : **jamais** de LLM. Faiseur / Lecteur / Résumeur : déterministes.
Noms env (placeholders vides) : [`.env.example`](../../.env.example).

## Hors scope (plus tard)

- toucher `INTERRUPTEUR`, barre, coûts
- LLM sur Lecteur / Résumeur / Faiseur (si branché : **Grok / `XAI_*`**, même secret Éclaireur)
- ordre réel / live
- swap défaut LLM vers APInex / free-tier aggregator
