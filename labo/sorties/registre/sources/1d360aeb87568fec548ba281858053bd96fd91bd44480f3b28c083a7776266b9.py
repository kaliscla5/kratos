"""Variante contrôlée auto : un levier (breakeven_r=0.8125).

Source : labo/sorties/proposition.json — Variante de tjrbreakevenr0p875objectifr2p25 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans touche
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.tjr import Tjr


class Tjrbreakevenr0p875objectifr2p25breakevenr0p8125(Tjr):
    description = (
        "Variante Tjr générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un seuil de breakeven un peu différent peut protéger plus tôt ou laisser plus de place au trade."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [0.8125], "heure_sortie": [22], "mss_barres": [8], "objectif_r": [2.25], "swing": [8]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"tjrbreakevenr0p875objectifr2p25breakevenr0p8125 ne lit que '15min', reçu : {unite}")
        self.id = "tjrbreakevenr0p875objectifr2p25breakevenr0p8125-15min"
