"""Variante contrôlée auto : un levier (breakeven_r=0.625).

Source : labo/sorties/proposition.json — Abandonner ou reconcevoir sweepobjectifrmax3breakevenr0p75 : trop loin de la barre. — levier breakeven_r=0.625 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.sweep import Sweep


class Sweepobjectifrmax3breakevenr0p75breakevenr0p625(Sweep):
    description = (
        "Variante Sweep générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un seuil de breakeven un peu différent peut protéger plus tôt ou laisser plus de place au trade."
    )
    unites = ("1h",)
    grille = {"breakeven_r": [0.625], "corps_ref": [20], "haut_ref": [10], "impulsion": [2.0], "objectif_r_max": [3.0]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1h":
            raise ValueError(f"sweepobjectifrmax3breakevenr0p75breakevenr0p625 ne lit que '1h', reçu : {unite}")
        self.id = "sweepobjectifrmax3breakevenr0p75breakevenr0p625-1h"
