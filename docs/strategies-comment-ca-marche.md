# Comment marchent les stratégies Artémis

Live **OFF**. L’IA propose, le code juge. Chaque famille a une `description` (mécanisme) et une `idee` (carte sans chiffre).

## Pipeline (rôle de chacun)

| Étape | Fait | LLM ? |
| --- | --- | --- |
| **Éclaireur** | Sources allowlist + notes locales inédites | Free / Grok OK (volume) |
| **Lecteur** | Extrait idées qualitatives (sans chiffre) | Non |
| **Résumeur** | Fusionne idées + contrat | Non |
| **Faiseur** | Un levier / prop depuis `prochaines` | Non |
| **Materialiser** | Écrit grilles un point → déclenche juge | Non |
| **Juge** | Barre V4 déterministe | Non |

L’Éclaireur **ne crée pas** de stratégies : il alimente des idées. Les grilles naissent du Faiseur (rejets juge) + catalogue.

Faiseur / materialiser auto : pas de mi-palier non entier ; plus de densifier londres / newyork / orc / sweep / tjr tant que la recherche est en perte ; pullback seulement leviers de risque ; pause seulement cran inédit. Barre inchangée. Live OFF.

## Familles (mécanisme)

| Racine | Comment ça marche |
| --- | --- |
| **pause** | Fenêtre calme étroite → entrer dans son sens ; stop au bord opposé ; sortie tenue / retournement |
| **barre** | Prix dans une fenêtre mais hors milieu → retour vers le milieu ; stop hors bord |
| **londres** | Première cassure du range asiatique (UTC) filtrée par EMA horaire ; sortie du soir |
| **newyork** | Même range, cassure à l’ouverture US ; filtre EMA ; sortie du soir |
| **orc** | Petite range d’ouverture NY cassée dans le sens de l’EMA ; objectif en R |
| **pullback** | Tendance 1h claire → retour 15m sur EMA rapide ; stop ATR ; une entrée / jour |
| **sweep** | Order block H4 balayé puis repris ; stop mèche ; cible extrême H4 plafonnée |
| **tjr** | Balayage asiatique en killzone NY → MSS → entrée FVG ; BE + sortie soir |

Variantes `pause*` / `pausegain*` = **même decider** Pause (cousins) — d’où le biais historique.

## Où lire ça dans le dashboard

- **Cartes** : `idee` + `mecanisme` + tag `racine`
- **Stratégies** : `description` / `mecanisme` + `idee` + grille
- **Papier** : `mensuel_estime_pct` vs cible **1 % / mois** (mesuré, ≥7 j)

## Cible ≥1 % / mois (réaliste)

La barre V4 ne juge **pas** le % mensuel : elle juge DD, hasard, trades min, coffre.  
La cible 1 %/mois est une **métrique paper** (`papier.json` → `journal_meta`). Voir le plan Project `strategies-1pct-mois`.
