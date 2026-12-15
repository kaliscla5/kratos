"""Variante contrôlée auto : un levier (ema=125.0).

Source : labo/sorties/proposition.json — Variante de londresheuresortie23 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barr
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.londres import Londres


class Londresheuresortie23ema125(Londres):
    description = (
        "Variante Londres générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une moyenne un peu plus rapide ou plus lente peut filtrer autrement le sens sans changer le range."
    )
    unites = ("15min",)
    grille = {"ema": [125], "heure_sortie": [23], "objectif_r": [1.5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"londresheuresortie23ema125 ne lit que '15min', reçu : {unite}")
        self.id = "londresheuresortie23ema125-15min"
