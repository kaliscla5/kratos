# Relecture de la branche depuis f1e30b5

Date : 2 décembre 2026. Branche : `claude/epic-feynman-w44q0s`.

Cherché : backtest plus optimiste que la réalité, contournement du juge (registre, coffre, verdicts, barre), donnée inventée.

## Corrigé, c'était grave

- Sortie à la clôture datée de l'ouverture de la bougie : une bascule de 17:00 New York dans cette bougie n'était pas payée. Commit de l'étape 3.
- Un spread négatif ou infini était accepté. Un spread négatif améliore les prix d'exécution. `Couts.depuis_sonde` refuse maintenant ces valeurs.

## Noté, pas corrigé

Ces points étaient déjà dans la passation. Aucun ne fabrique un gain ni n'ouvre le coffre une deuxième fois.

- `lire()` choisit les fichiers du jour avec le fuseau du paramètre, puis filtre les lignes. Les lignes hors intervalle ne restent pas.
- Une cotation de spread nulle ou inversée est ignorée ; le modèle horaire, le plus large si l'heure manque, s'applique. Un spread infini de cotation est ignoré de la même façon que zéro (`ecart > 0` est faux pour l'infini en pratique numérique seulement s'il n'est pas fini : `inf > 0` est vrai, le demi-spread devient infini et la taille tombe vers zéro). Ce n'est pas un gain.
- Le côté de l'objectif n'est pas vérifié. Un objectif du mauvais côté se traduit par une sortie en perte, pas par un gain facile. Le stop reste prioritaire si les deux sont touchés.
- `mesurer` divise par le compte initial. La barre fixe 10 000 USD. Un compte nul planterait, il n'invente pas un pourcentage.
- Le test du hasard rejoue le registre de la version. Les tests ne prouvent pas la borne sur un registre déjà plein. Le code, lui, charge tout le registre.
- `verdicts.json`, `coffre.json` et `ancres.json` ne sont pas comparés au dernier commit avant d'écrire. Un passage qui échoue n'écrit pas les verdicts (ils sont écrits seulement à la fin). Le coffre reste une fois par identité.
- `juge.yml` fait `git add labo/sorties`, plus large que le seul fichier du passage.
- `apercu.strategies` compte les familles. Une décision mal formée arrête l'écriture.
- La page ne trace pas l'erreur d'une section dans la console. Le vérificateur couvre l'état « pas encore produit ».
- La collecte peut laisser un trou de jour vide dans `donnees.json` même s'il est comblé plus tard.
- La sonde part de 2001 et échoue si le serveur répond par une erreur plutôt que par zéro bougie.
- Pas de fsync avant le renommage des Parquet. Un index non unique est mal signalé.

# Revue complète du 6 décembre 2026

Branche : `claude/gifted-edison-kmlggj`. Revue de tout le système, puis corrections. Chaque point dit ce qui a été changé.

## Corrigé

- **Journal papier faux.** Il lisait des bougies 1h, ne lisait jamais le stop, entrait au prix de clôture et ne comptait aucun coût. Le trade du 4 décembre (vente à 3741,74, stop 3744,37, haut suivant 3754,12) s'affichait à +252,43 USD au lieu d'une perte. Le journal rejoue maintenant `pausegain-1j`, la stratégie décidée, avec le moteur du juge (`simuler_detail`) sur les bougies 1j fermées : mêmes règles, mêmes coûts, taille au risque. Les lignes écrites ne sont plus réécrites (le lot fixe de 2,63 onces les réécrivait). Les 7 lignes 1h sont gardées à part (`archive_1h`), hors résultat.
- **Frais d'ouverture** (0,04 USD par once) notés mais pas prélevés : prélevés, et un coût absent arrête le calcul.
- **Objectif du mauvais côté** : refusé comme un stop du mauvais côté.
- **Test du hasard** limité au catalogue courant (47 essais 1j sur 279 au registre) : il rejoue tout le registre de la version, orphelins compris, sur les unités des gardés.
- **Coffre rouvrable par retouche** d'un fichier (nouvelle identité) : il ne s'ouvre plus qu'une fois par (stratégie, paramètres, source).
- **Barre du coffre** trop basse (gain > 0 seulement) : barre v3, la perte max de 10 % s'applique aussi au coffre. Un résultat de coffre repris est rejugé avec la barre en vigueur. La v3 rejuge tout avec les frais.
- **decisions.yml** plantait (pandas absent) et collait les entrées dans le shell : dépendances installées, entrées par l'environnement, identifiant contrôlé.
- **Écritures concurrentes** : `.github/scripts/publier.sh` (régénère et réessaie sur conflit), utilisé par les cinq workflows.
- **Un commit par minute** (3 525 « Battement ») et Parquet du jour réécrit toutes les 5 minutes : le robot ne collecte plus, repart de la branche distante à chaque tour et committe si le papier change ou une fois par heure.
- **Jour ouvert** : plus de rafraîchissement intraday. Un dernier jour stocké incomplet est complété. Collecte à 00:35 UTC.
- Points de la relecture du 2 décembre : fsync avant renommage (Parquet et JSON), index non unique, sonde qui échouait sur une erreur à une date ancienne, compte initial nul, erreur de section non tracée, décision mal formée qui arrêtait l'écriture.

## Noté, pas corrigé

- **Spread** : une seule lecture (0,11 USD, le 2 décembre à 13:29 heure de Paris), recopiée sur 24 heures. L'historique n'a ni bid ni ask. Le spread réel par heure ne peut venir que d'une mesure (sonde ou relevé du compte démo). Ne pas l'inventer.
- **`pausegain`** a été conçu après avoir vu `pause-1j` échouer de justesse, et son commentaire montre des réglages essayés hors registre. Le test du hasard sur tout le registre l'atténue sans l'annuler. Le score du coffre v2 (+195 USD, +1,96 %, 41 trades) reste faible, et son voisin (amplitude 1,8) perd 898 USD.
- **Jours de la v1** (2026-11-02 au 2026-12-01) dans le coffre v2 et v3. Aucun essai n'avait été gardé en v1. Laissé pour ne pas rouvrir le coffre.
- **Dépôt public** : données, journal et état du robot sont visibles de tous. Choix de Kalis.
- **Garde-fou et taille** : le moteur dimensionne à la clôture de décision ; un écart à l'ouverture peut porter le risque un peu au-dessus de 1 %. Le papier compte le trade comme le juge et note que le garde-fou l'aurait refusé.
- **Vérificateur de page** : dans un conteneur derrière un proxy, le `fetch` de Node vers le serveur local échoue ; ailleurs il tourne.
