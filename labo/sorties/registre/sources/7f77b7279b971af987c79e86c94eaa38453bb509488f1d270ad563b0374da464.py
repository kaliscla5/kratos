"""Variante contrôlée auto : un levier (objectif_r=1.25).

Source : labo/sorties/proposition.json — Documenter pourquoi newyork est jetée avant une nouvelle grille. — levier objectif_r=1.25 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.newyork import Newyork


class Newyorkobjectifr1p25(Newyork):
    description = (
        "Variante Newyork générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain tient sans changer le filtre d'entrée."
    )
    unites = ("15min",)
    grille = {"ema": [100], "heure_sortie": [22], "objectif_r": [1.25]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"newyorkobjectifr1p25 ne lit que '15min', reçu : {unite}")
        self.id = "newyorkobjectifr1p25-15min"
