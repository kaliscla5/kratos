"""Variante contrôlée auto : un levier (breakeven_r=1.5).

Source : labo/sorties/proposition.json — Variante de tjr : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre. — levier break
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.tjr import Tjr


class Tjrbreakevenr1p5(Tjr):
    description = (
        "Variante Tjr générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un seuil de breakeven un peu différent peut protéger plus tôt ou laisser plus de place au trade."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [1.5], "heure_sortie": [22], "mss_barres": [5], "objectif_r": [2.5], "swing": [8]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"tjrbreakevenr1p5 ne lit que '15min', reçu : {unite}")
        self.id = "tjrbreakevenr1p5-15min"
