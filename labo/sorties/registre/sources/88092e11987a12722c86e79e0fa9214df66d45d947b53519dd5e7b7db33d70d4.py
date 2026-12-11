"""Variante contrôlée auto : un levier (objectif_r=2.25).

Source : labo/sorties/proposition.json — Variante de tjr : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre. — levier objec
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.tjr import Tjr


class Tjrobjectifr2p25(Tjr):
    description = (
        "Variante Tjr générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain tient sans changer le filtre d'entrée."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [1.0], "heure_sortie": [22], "mss_barres": [8], "objectif_r": [2.25], "swing": [8]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"tjrobjectifr2p25 ne lit que '15min', reçu : {unite}")
        self.id = "tjrobjectifr2p25-15min"
