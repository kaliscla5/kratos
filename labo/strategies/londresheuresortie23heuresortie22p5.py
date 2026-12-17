"""Variante contrôlée auto : un levier (heure_sortie=22.5).

Source : labo/sorties/proposition.json — Variante de londresheuresortie23 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barr
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.londres import Londres


class Londresheuresortie23heuresortie22p5(Londres):
    description = (
        "Variante Londres générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une variante contrôlée d'un seul levier peut clarifier si la perte max tient sans changer le reste de la grille."
    )
    unites = ("15min",)
    grille = {"ema": [150], "heure_sortie": [22.5], "objectif_r": [1.5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"londresheuresortie23heuresortie22p5 ne lit que '15min', reçu : {unite}")
        self.id = "londresheuresortie23heuresortie22p5-15min"
