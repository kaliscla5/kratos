"""Variante contrôlée auto : un levier (fenetre=60).

Source : labo/sorties/proposition.json — Itérer barretenue4tenue3p5 : un seul levier à la fois (fenêtre, objectif_r, ou filtre de tendance). — levier fenetre=60 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.barre import Barre


class Barretenue4tenue3p5fenetre60(Barre):
    description = (
        "Variante Barre générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une fenêtre un peu différente peut changer le milieu et les bords sans toucher au reste du risque."
    )
    unites = ("1j",)
    grille = {"fenetre": [60], "tenue": [3.5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"barretenue4tenue3p5fenetre60 ne lit que '1j', reçu : {unite}")
        self.id = "barretenue4tenue3p5fenetre60-1j"
