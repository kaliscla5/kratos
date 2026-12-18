"""Variante contrôlée auto : un levier (breakeven_r=0.75).

Source : labo/sorties/proposition.json — Variante de tjrbreakevenr0p75breakevenr0p5objectifr3heuresortie21objectifr2p75 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.tjr import Tjr


class Tjrbreakevenr0p75breakevenr0p5objectifr3heuresortie21objectifr2p75breakevenr0p75(Tjr):
    description = (
        "Variante Tjr générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un seuil de breakeven un peu différent peut protéger plus tôt ou laisser plus de place au trade."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [0.75], "heure_sortie": [21], "mss_barres": [5], "objectif_r": [2.75], "swing": [8]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"tjrbreakevenr0p75breakevenr0p5objectifr3heuresortie21objectifr2p75breakevenr0p75 ne lit que '15min', reçu : {unite}")
        self.id = "tjrbreakevenr0p75breakevenr0p5objectifr3heuresortie21objectifr2p75breakevenr0p75-15min"
