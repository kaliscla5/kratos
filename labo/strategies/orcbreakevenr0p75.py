"""Variante contrôlée auto : un levier (breakeven_r=0.75).

Source : labo/sorties/proposition.json — Documenter pourquoi orc est jetée avant une nouvelle grille. — levier breakeven_r=0.75 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.orc import Orc


class Orcbreakevenr0p75(Orc):
    description = (
        "Variante Orc générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un seuil de breakeven un peu différent peut protéger plus tôt ou laisser plus de place au trade."
    )
    unites = ("15min",)
    grille = {"breakeven_r": [0.75], "ema": [100], "heure_sortie": [22], "objectif_r": [2.0]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"orcbreakevenr0p75 ne lit que '15min', reçu : {unite}")
        self.id = "orcbreakevenr0p75-15min"
