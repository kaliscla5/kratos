"""Variante contrôlée auto : un levier (ema=75.0).

Source : labo/sorties/proposition.json — Documenter pourquoi newyork est jetée avant une nouvelle grille. — levier ema=75.0 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.newyork import Newyork


class Newyorkema75(Newyork):
    description = (
        "Variante Newyork générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une moyenne un peu plus rapide ou plus lente peut filtrer autrement le sens sans changer le range."
    )
    unites = ("15min",)
    grille = {"ema": [75], "heure_sortie": [22], "objectif_r": [1.5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"newyorkema75 ne lit que '15min', reçu : {unite}")
        self.id = "newyorkema75-15min"
