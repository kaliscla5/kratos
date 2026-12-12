"""Variante contrôlée auto : un levier (objectif_r=2.25).

Source : labo/sorties/proposition.json — Documenter pourquoi orc est jetée avant une nouvelle grille. — levier objectif_r=2.25 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.orc import Orc


class Orcobjectifr2p25(Orc):
    description = (
        "Variante Orc générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain tient sans changer le filtre d'entrée."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [0.5], "ema": [100], "heure_sortie": [22], "objectif_r": [2.25]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"orcobjectifr2p25 ne lit que '15min', reçu : {unite}")
        self.id = "orcobjectifr2p25-15min"
