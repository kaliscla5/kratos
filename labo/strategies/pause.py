"""Famille « pause » : après une fenêtre calme, on suit son sens, stop au côté opposé.

État : la stratégie retient, sur l'instance, l'entrée de la position en cours (prix d'entrée et
nombre de bougies tenues). Il est créé au premier appel où `en_position != 0` (l'entrée s'est faite
à l'ouverture de la dernière bougie) et effacé dès que `en_position == 0`.
"""

import pandas as pd

from labo.strategies.base import SORTIE, Entree, Strategie

PLAGE_REFERENCE = 20  # bougies servant à mesurer la plage moyenne, avant la fenêtre de pause


class Pause(Strategie):
    description = "Entrer dans le sens d'une pause étroite ; stop au côté opposé de la pause."
    idee = "Après une pause étroite, le prix poursuit souvent dans le sens qui la précède."
    unites = ("1j", "1h", "15min")
    # Tenue 5 = cran Faiseur / pausegain (jamais jugé sur pause-* catalogue).
    grille = {"pause": [3, 5, 10, 20], "amplitude": [0.5, 1, 1.5], "tenue": [3, 5, 8, 13]}

    def __init__(self, unite: str):
        super().__init__(unite)
        self.id = f"pause-{unite}"
        self._suivi: dict | None = None

    def decider(self, bougies: pd.DataFrame, params: dict, en_position: int):
        if en_position != 0:
            return self._sortie(bougies, params, en_position)
        self._suivi = None
        pause = params["pause"]
        if len(bougies) < pause + PLAGE_REFERENCE:
            return None
        fenetre = bougies.iloc[-pause:]
        avant = bougies.iloc[-pause - PLAGE_REFERENCE : -pause]
        plage_moyenne = (avant["h"] - avant["l"]).mean()
        haut, bas = fenetre["h"].max(), fenetre["l"].min()
        if pd.isna(plage_moyenne) or pd.isna(haut) or pd.isna(bas):
            return None
        if haut - bas > params["amplitude"] * plage_moyenne:
            return None
        mouvement = fenetre["c"].iloc[-1] - fenetre["o"].iloc[0]
        if pd.isna(mouvement) or mouvement == 0:
            return None
        sens = 1 if mouvement > 0 else -1
        stop = bas if sens == 1 else haut
        if sens * (fenetre["c"].iloc[-1] - stop) <= 0:
            return None
        return Entree(sens, stop)

    def _sortie(self, bougies: pd.DataFrame, params: dict, sens: int):
        derniere = bougies.iloc[-1]
        if self._suivi is None:
            self._suivi = {"entree": derniere["o"], "tenues": 0}
        self._suivi["tenues"] += 1
        repasse = sens * (derniere["c"] - self._suivi["entree"]) < 0
        if repasse or self._suivi["tenues"] >= params["tenue"]:
            return SORTIE
        return None
