"""Variante contrôlée auto : un levier (objectif_r=1.75).

Source : labo/sorties/proposition.json — Documenter pourquoi orc est jetée avant une nouvelle grille. — levier objectif_r=1.75 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.orc import Orc


class Orcobjectifr1p75(Orc):
    description = (
        "Variante Orc générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain tient sans changer le filtre d'entrée."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [0.5], "ema": [100], "heure_sortie": [22], "objectif_r": [1.75]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"orcobjectifr1p75 ne lit que '15min', reçu : {unite}")
        self.id = "orcobjectifr1p75-15min"
