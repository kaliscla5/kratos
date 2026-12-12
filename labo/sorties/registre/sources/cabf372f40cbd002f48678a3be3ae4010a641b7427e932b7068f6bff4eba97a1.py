"""Variante contrôlée auto : un levier (objectif_r=3.0).

Source : labo/sorties/proposition.json — Variante de newyork : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre. — levier o
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.newyork import Newyork


class Newyorkobjectifr3(Newyork):
    description = (
        "Variante Newyork générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain tient sans changer le filtre d'entrée."
    )
    unites = ("15min",)
    grille = {"ema": [100], "heure_sortie": [22], "objectif_r": [3.0]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"newyorkobjectifr3 ne lit que '15min', reçu : {unite}")
        self.id = "newyorkobjectifr3-15min"
