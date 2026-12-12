"""Variante contrôlée auto : un levier (heure_sortie=21.5).

Source : labo/sorties/proposition.json — Variante de londresema175objectifr1p5 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.londres import Londres


class Londresema175objectifr1p5heuresortie21p5(Londres):
    description = (
        "Variante Londres générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une variante contrôlée d'un seul levier peut clarifier si la perte max tient sans changer le reste de la grille."
    )
    unites = ("15min",)
    grille = {"ema": [175], "heure_sortie": [21.5], "objectif_r": [1.5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"londresema175objectifr1p5heuresortie21p5 ne lit que '15min', reçu : {unite}")
        self.id = "londresema175objectifr1p5heuresortie21p5-15min"
