"""Variante contrôlée auto : un levier (ema=250).

Source : labo/sorties/proposition.json — Variante de orcobjectifr3 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre. — le
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.orc import Orc


class Orcobjectifr3ema250(Orc):
    description = (
        "Variante Orc générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une moyenne un peu plus rapide ou plus lente peut filtrer autrement le sens sans changer le range."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [0.5], "ema": [250], "heure_sortie": [22], "objectif_r": [3.0]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"orcobjectifr3ema250 ne lit que '15min', reçu : {unite}")
        self.id = "orcobjectifr3ema250-15min"
