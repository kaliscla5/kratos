"""Variante contrôlée auto : un levier (fenetre=30.0).

Source : labo/sorties/proposition.json — Documenter pourquoi barre est jetée avant une nouvelle grille. — levier fenetre=30.0 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.barre import Barre


class Barrefenetre30(Barre):
    description = (
        "Variante Barre générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une fenêtre un peu différente peut changer le milieu et les bords sans toucher au reste du risque."
    )
    unites = ("1j",)
    grille = {"fenetre": [30], "tenue": [3]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"barrefenetre30 ne lit que '1j', reçu : {unite}")
        self.id = "barrefenetre30-1j"
