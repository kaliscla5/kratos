"""Variante contrôlée auto : un levier (heure_sortie=21.5).

Source : labo/sorties/proposition.json — Variante de orc : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre. — levier heure
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.orc import Orc


class Orcheuresortie21p5(Orc):
    description = (
        "Variante Orc générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une variante contrôlée d'un seul levier peut clarifier si la perte max tient sans changer le reste de la grille."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [0.5], "ema": [100], "heure_sortie": [21.5], "objectif_r": [3.0]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"orcheuresortie21p5 ne lit que '15min', reçu : {unite}")
        self.id = "orcheuresortie21p5-15min"
