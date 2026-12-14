"""Variante contrôlée auto : un levier (objectif_r=1.25).

Source : labo/sorties/proposition.json — Variante de londresheuresortie23 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barr
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.londres import Londres


class Londresheuresortie23objectifr1p25(Londres):
    description = (
        "Variante Londres générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain tient sans changer le filtre d'entrée."
    )
    unites = ("15min",)
    grille = {"ema": [150], "heure_sortie": [23], "objectif_r": [1.25]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"londresheuresortie23objectifr1p25 ne lit que '15min', reçu : {unite}")
        self.id = "londresheuresortie23objectifr1p25-15min"
