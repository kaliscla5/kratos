"""Variante contrôlée auto : un levier (ema=50).

Source : labo/sorties/proposition.json — Variante de newyork : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre. — levier e
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.newyork import Newyork


class Newyorkema50(Newyork):
    description = (
        "Variante Newyork générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une moyenne un peu plus rapide ou plus lente peut filtrer autrement le sens sans changer le range."
    )
    unites = ("15min",)
    grille = {"ema": [50], "heure_sortie": [22], "objectif_r": [2.5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"newyorkema50 ne lit que '15min', reçu : {unite}")
        self.id = "newyorkema50-15min"
