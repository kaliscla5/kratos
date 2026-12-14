"""Variante contrôlée auto : un levier (ema=75.0).

Source : labo/sorties/proposition.json — Variante de orc : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre. — levier ema=7
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.orc import Orc


class Orcema75(Orc):
    description = (
        "Variante Orc générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une moyenne un peu plus rapide ou plus lente peut filtrer autrement le sens sans changer le range."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [0.5], "ema": [75], "heure_sortie": [22], "objectif_r": [3.0]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"orcema75 ne lit que '15min', reçu : {unite}")
        self.id = "orcema75-15min"
