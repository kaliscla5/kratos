# Robot démo + garde-fou

Étape 2, après le oui papier sur `pausegain-1j`. Dépôt lab : **Kratos (lab Artémis)** — produit Artémis, papier only.

- `config.json` : stratégie suivie, `etat: en_marche`. **Pas de clé.**
- `garde_fou.py` : le **stop part avec l'ordre** ; taille et risque plafonnés ; live refusé.
- `ordre_reel.py` : interrupteur **éteint** ; toute tentative lève `OrdreReelEteint`.
- `demo.py` / `tourner.py` : cycle démo (garde-fou puis refus d'envoi). Battement fichier dans `labo/sorties/robot.json` (prix spot public si dispo, sinon close labo). `robot.json.sante` note battement et fraîcheur des bougies.
- `sante.py` : `python -m labo.robot.sante` — alerte si battement > 20 min, ou séance or ouverte et dernière bougie > 3 h. Week-end / pause NY : pas d'alerte données.
- `labo/papier/suivre.py` : rejoue `pausegain-1j` avec le moteur du juge sur les bougies **1j fermées** (stop et coûts compris) → lignes papier.
- Workflow `robot-demo.yml` : push main + auto-relance ; tient **~50 min**, tourne **~chaque minute**, repart chaque fois de la branche distante. `cancel-in-progress: false` : le cron horaire et la relance **attendent**, ils n'annulent plus la boucle. Relance seulement s'il n'y a pas déjà un run en file. Runner **cloud** `ubuntu-latest` (la veille PC-KALIS ne fige pas le papier). Il ne **collecte plus** (seul `donnees.yml` écrit les bougies) et publie dès que journal / sorties bougent (filet 5 min).
- Workflow `veille-robot.yml` : toutes les 15 min, échoue (alerte Actions) si battement ou données stale.
- **Page** : spot live ~**2 s** dans la page (sans commit). Aucun courtier, aucune clé.

**Tailles (ne pas confondre) :** le battement robot calcule ~2,63 oz (spot public × stop à 1 %) pour la demande démo ; le journal papier utilise la taille juge (~risque 1 % du compte, ~1,12 oz sur l'entrée ouverte). Lire `robot.json.onces` n'est pas lire le lot papier — voir `labo/ops/README.md`.

Live réel verrouillé. Aucun ordre réel. La barre du juge n'est pas touchée.
