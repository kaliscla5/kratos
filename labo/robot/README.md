# Robot démo + garde-fou

Étape 2, après le oui papier sur `pausegain-1j`. Dépôt lab : **Kratos (lab Artémis)** — produit Artémis, papier only.

- `config.json` : stratégie suivie, `etat: en_marche`. **Pas de clé.**
- `garde_fou.py` : le **stop part avec l'ordre** ; taille et risque plafonnés ; live refusé.
- `ordre_reel.py` : interrupteur **éteint** ; toute tentative lève `OrdreReelEteint`.
- `demo.py` / `tourner.py` : cycle démo (garde-fou puis refus d'envoi). Battement fichier dans `labo/sorties/robot.json` (prix spot public si dispo, sinon close labo).
- `labo/papier/suivre.py` : rejoue `pausegain-1j` avec le moteur du juge sur les bougies **1j fermées** (stop et coûts compris) → lignes papier.
- Workflow `robot-demo.yml` : push main + auto-relance ; tient **~50 min**, tourne **~chaque minute**, repart chaque fois de la branche distante. Il ne **collecte plus** (seul `donnees.yml` écrit les bougies) et ne **committe** que si le journal papier ou la config change, ou une fois par heure pour le battement.
- **Page** : spot live ~**2 s** dans la page (sans commit). Aucun courtier, aucune clé.

**Tailles (ne pas confondre) :** le battement robot calcule ~2,63 oz (spot public × stop à 1 %) pour la demande démo ; le journal papier utilise la taille juge (~risque 1 % du compte, ~1,12 oz sur l'entrée ouverte). Lire `robot.json.onces` n'est pas lire le lot papier — voir `labo/ops/README.md`.

Live réel verrouillé. Aucun ordre réel. La barre du juge n'est pas touchée.
