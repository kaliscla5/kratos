"""Variante contrôlée auto : un levier (objectif_r=2.125).

Source : labo/sorties/proposition.json — Variante de tjrobjectifr2p25 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre. —
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.tjr import Tjr


class Tjrobjectifr2p25objectifr2p125(Tjr):
    description = (
        "Variante Tjr générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain tient sans changer le filtre d'entrée."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [1.0], "heure_sortie": [22], "mss_barres": [8], "objectif_r": [2.125], "swing": [8]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"tjrobjectifr2p25objectifr2p125 ne lit que '15min', reçu : {unite}")
        self.id = "tjrobjectifr2p25objectifr2p125-15min"
