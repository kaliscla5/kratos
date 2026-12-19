# Sources Éclaireur (marché or)

Allowlist : `labo/agents/eclaireur_allowlist.json`. Fetch HTTPS seul, soft-fail, **live off**, pas de secret.

## Domaines seed

| Domaine | Rôle or | Fetch typique | Limite |
| --- | --- | --- | --- |
| `andramarkets.com` | Notes / dashboards | OK | — |
| `gold.org` | WGC Goldhub + gold-focus + about-gold | OK | — |
| `kitco.com` | News / opinion / precious-metals | OK | — |
| `cmegroup.com` | Futures or | Souvent **timeout** | Soft-fail |
| `reuters.com` | Commodities | Souvent **401** | Soft-fail |
| `tradingview.com` | Idées XAUUSD | OK (pages app) | Pas de scrape massif |
| `investing.com` | Gold / commodities news | Souvent **403** | Soft-fail ; **pas** de spoof UA |
| `polymarket.com` | Prédiction + docs (`llms.txt`, quickstart, changelog) | OK (robots Allow) | Pages app lourdes ; `taille_max` 768 KiB |
| `x.com` / `twitter.com` | Sentiment or / XAU | **Aucun seed HTML** | `robots` `User-agent:* Disallow:/` |
| `lbma.org.uk` | Prix / données LBMA | OK | robots Allow hors `/cache/` |

## LLM `llm.etat=ok` (Grok / xAI)

Le résumé Grok ne part **que** s’il y a des `nouvelles` (source inédite). Secret `XAI_API_KEY` déjà présent ≠ `ok` si tout est déjà dans `sources_vues`.

**Déblocage exact (live / ordre / INTERRUPTEUR inchangés) :**

1. Merger une allowlist avec seeds HTTPS inédites (ex. gold prices, kitco gold, LBMA, dashboards Andra).
2. Actions → workflow **Agents** → **Run workflow** → branche `main` → rôle `eclaireur` (ou attendre le cron `boucle`).
3. Vérifier `labo/sorties/eclaireur.json` : `llm.etat=ok`, `resume` non vide, `live`/`ordre` false.

Motifs `skip` utiles : `clé absente (XAI_API_KEY)` vs `aucune nouvelle source à résumer`.

## X

Domaine listé pour mémoire / futur fetcher API. **Aucun** URL HTML dans `urls` : robots.txt interdit le crawl générique. Pas d’API X (secret) dans le dépôt. Respect ToS.

## Investing.com

Seeds gold / commodities news présentes. Historique : 403 systématique avec UA Éclaireur → entrée en `refusees`, la boucle continue. Pas de contournement UA.

## Polymarket

- `llms.txt` + docs `.md` (texte agent-friendly)
- `/finance`, `/economy`, `/search?q=gold`
- Prix = probabilités implicites ; l’Éclaireur / Lecteur restent **sans chiffre inventé** côté proposition Faiseur

## Firecrawl (secours scrape)

Secret Actions / env : `FIRECRAWL_API_KEY` (jamais versionné). Absent → fetch naïf seul.
Présent → si le GET allowlist échoue ou le texte extrait est trop court, POST Firecrawl
`/v2/scrape` (markdown). `FIRECRAWL=0` force off. Pas d’agent « Ozia » dans ce dépôt :
cible = Éclaireur + `eclaireur_web`. Soft-fail ; live / ordre OFF.

## Garde-fous

- HTTPS only, allowlist hôte exact / suffixe
- Timeout 15 s, taille max 768 KiB, `MAX_NOUVELLES=12`
- Dédup URL + empreinte ; soft-skip déjà vu
- Notes locales multi-familles (`note-familles-or.md`, barre, pullback risque, LBMA) pour le Lecteur
- Boucle : notes familles avant `note-tenue.md` (évite de recycler seulement pause)
- LLM résumé + faits sourcés : Actions = `LLM_ROUTER=1` + secret `APINEX_API_KEY` (fallback `XAI_API_KEY`) ; `llm.faits` avec URL/ancre ; `extrait-eclaireur.md` pour Lecteur
- `ECLAIREUR_FAITS=0` désactive l'extraction structurée (résumé seul)
- Firecrawl optionnel : secret `FIRECRAWL_API_KEY` (voir `.env.example`)
- Live / ordre OFF ; soft-skip si clé absente / contenu vide
