# Décisions de Kalis

Une décision par fichier JSON, dans ce dossier.

```json
{
  "id": "suivi-papier",
  "question": "La question posée, en une phrase.",
  "statut": "en_attente",
  "reponse": null,
  "date": "2026-12-02"
}
```

- `statut` : `en_attente` (pas encore tranchée) ou `prise`.
- `reponse` : `null` tant que la décision est en attente, puis `oui` ou `non`.
- `date` : jour de la question, puis de la réponse une fois prise.

## Depuis la page

Sur la page **Décisions**, chaque ligne en attente a un **Oui** et un **Non**.

1. Les boutons ouvrent le workflow Actions `Décision (oui / non)`.
2. Tu choisis l'identifiant et `oui` ou `non`, puis tu lances.
3. Le workflow écrit la réponse, ouvre ou ferme le journal papier, rafraîchit les sorties. Aucun ordre.

Tu peux aussi répondre ici (Cursor / commit) :

```bash
python -m labo.decisions.ecrire_reponse suivi-papier oui
python -m labo.sorties.ecrire
```

- Un **oui** sur `suivi-papier` ouvre `labo/papier/journal.json`.
- Un **non** le laisse fermé.
- **Swap de grille** : si le oui cible une autre strat que la championne papier official (`pausegain-1j` 4/1,7/6), `appliquer` refuse sauf gate (`labo/papier/champion.py`) — confirmée + score comparable + candidate meilleure **et** (tant que `GEL_BASCULE`) `preuve_stats: true`. Shadows multi-paper (`papers.json`) ne passent pas par ce swap. Pas de jump 2,2/5/5 sans preuve stats. Suivi de la preuve : `labo/sorties/preuve.json` (seuils dans `labo/papier/README.md`) — atteindre les seuils ne pose pas `preuve_stats` et ne lève pas le gel.
- Live verrouillé. Barre inchangée. Pas de clé dans le dépôt.
