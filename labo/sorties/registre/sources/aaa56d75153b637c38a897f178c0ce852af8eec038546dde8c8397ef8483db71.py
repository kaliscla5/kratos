"""Variante contrôlée auto : un levier (swing=6.5).

Source : labo/sorties/proposition.json — Variante de tjr : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre. — levier swing
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.tjr import Tjr


class Tjrswing6p5(Tjr):
    description = (
        "Variante Tjr générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un swing un peu plus court ou plus long peut changer la sensibilité du balayage sans toucher à l'objectif."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [1.0], "heure_sortie": [22], "mss_barres": [5], "objectif_r": [2.5], "swing": [6.5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"tjrswing6p5 ne lit que '15min', reçu : {unite}")
        self.id = "tjrswing6p5-15min"
