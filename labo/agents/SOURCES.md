# Sources Éclaireur (marché or)

Allowlist : `labo/agents/eclaireur_allowlist.json`. Fetch HTTPS seul, soft-fail, **live off**, pas de secret.

## Domaines seed

| Domaine | Rôle or | Fetch typique | Limite |
| --- | --- | --- | --- |
| `andramarkets.com` | Notes / dashboards | OK | — |
| `gold.org` | WGC Goldhub | OK | — |
| `kitco.com` | News métaux | OK | — |
| `cmegroup.com` | Futures or | OK | — |
| `reuters.com` | Commodities | OK | — |
| `tradingview.com` | Idées XAUUSD | OK (pages app) | Pas de scrape massif |
| `investing.com` | Gold / commodities news | Souvent **403** | Soft-fail ; **pas** de spoof UA |
| `polymarket.com` | Prédiction finance / search gold | OK (robots Allow) | Pages lourdes ; `taille_max` 768 KiB |
| `x.com` / `twitter.com` | Sentiment or / XAU | **Aucun seed HTML** | `robots` `User-agent:* Disallow:/` |

## X

Domaine listé pour mémoire / futur fetcher API. **Aucun** URL HTML dans `urls` : robots.txt interdit le crawl générique. Pas d’API X (secret) dans le dépôt. Respect ToS.

## Investing.com

Seeds gold / commodities news présentes. Historique : 403 systématique avec UA Éclaireur → entrée en `refusees`, la boucle continue. Pas de contournement UA.

## Polymarket

- `llms.txt` + docs `.md` (texte agent-friendly)
- `/finance`, `/economy`, `/search?q=gold`
- Prix = probabilités implicites ; l’Éclaireur / Lecteur restent **sans chiffre inventé** côté proposition Faiseur

## Garde-fous

- HTTPS only, allowlist hôte exact / suffixe
- Timeout 15 s, taille max 768 KiB, `MAX_NOUVELLES=8`
- Dédup URL + empreinte ; soft-skip déjà vu
- LLM résumé optionnel = **Grok** (`XAI_API_KEY` / `XAI_MODEL`)
