"""Variante contrôlée auto : un levier (objectif_r=2.25).

Source : labo/sorties/proposition.json — Variante de newyorkobjectifr2p5 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.newyork import Newyork


class Newyorkobjectifr2p5objectifr2p25(Newyork):
    description = (
        "Variante Newyork générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain tient sans changer le filtre d'entrée."
    )
    unites = ("15min",)
    grille = {"ema": [100], "heure_sortie": [22], "objectif_r": [2.25]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"newyorkobjectifr2p5objectifr2p25 ne lit que '15min', reçu : {unite}")
        self.id = "newyorkobjectifr2p5objectifr2p25-15min"
