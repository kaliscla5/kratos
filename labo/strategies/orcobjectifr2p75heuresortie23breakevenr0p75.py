"""Variante contrôlée auto : un levier (breakeven_r=0.75).

Source : labo/sorties/proposition.json — Variante de orcobjectifr2p75heuresortie23 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher 
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.orc import Orc


class Orcobjectifr2p75heuresortie23breakevenr0p75(Orc):
    description = (
        "Variante Orc générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un seuil de breakeven un peu différent peut protéger plus tôt ou laisser plus de place au trade."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [0.75], "ema": [100], "heure_sortie": [23], "objectif_r": [2.75]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"orcobjectifr2p75heuresortie23breakevenr0p75 ne lit que '15min', reçu : {unite}")
        self.id = "orcobjectifr2p75heuresortie23breakevenr0p75-15min"
