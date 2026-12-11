"""Famille « barre » : retour vers le milieu de la fenêtre, stop juste au-delà de son bord.

État : la stratégie retient, sur l'instance, la fenêtre de l'entrée et le nombre de bougies tenues.
Il est créé au premier appel où `en_position != 0` (la fenêtre est celle qui précède la dernière
bougie, où l'entrée s'est faite) et effacé dès que `en_position == 0`.
"""

import pandas as pd

from labo.strategies.base import SORTIE, Entree, Strategie

MARGE_STOP = 0.10  # part de la hauteur de la fenêtre, au-delà du bord


class Barre(Strategie):
    description = "Entrer vers le milieu de la fenêtre récente ; stop juste au-delà de son bord."
    idee = "Quand le prix s'écarte du milieu d'une fenêtre sans en sortir, il tend à y revenir."
    unites = ("1j", "1h", "15min")
    # Fenêtre 60 + tenue 5 = paliers Faiseur ; points déjà jugés sautés au passage.
    grille = {"fenetre": [10, 20, 40, 60], "tenue": [3, 5, 8, 13]}

    def __init__(self, unite: str):
        super().__init__(unite)
        self.id = f"barre-{unite}"
        self._suivi: dict | None = None

    def decider(self, bougies: pd.DataFrame, params: dict, en_position: int):
        fenetre = params["fenetre"]
        if en_position != 0:
            return self._sortie(bougies, params, en_position)
        self._suivi = None
        if len(bougies) < fenetre:
            return None
        passe = bougies.iloc[-fenetre:]
        haut, bas, cloture = passe["h"].max(), passe["l"].min(), passe["c"].iloc[-1]
        if pd.isna(haut) or pd.isna(bas) or pd.isna(cloture):
            return None
        milieu = (haut + bas) / 2
        if not (bas < cloture < haut) or cloture == milieu:
            return None
        marge = MARGE_STOP * (haut - bas)
        if cloture < milieu:
            return Entree(1, bas - marge)
        return Entree(-1, haut + marge)

    def _sortie(self, bougies: pd.DataFrame, params: dict, sens: int):
        if self._suivi is None:
            passe = bougies.iloc[-1 - params["fenetre"] : -1]
            self._suivi = {"haut": passe["h"].max(), "bas": passe["l"].min(), "tenues": 0}
        self._suivi["tenues"] += 1
        cloture = bougies["c"].iloc[-1]
        dehors = cloture < self._suivi["bas"] or cloture > self._suivi["haut"]
        if dehors or self._suivi["tenues"] >= params["tenue"]:
            return SORTIE
        return None
