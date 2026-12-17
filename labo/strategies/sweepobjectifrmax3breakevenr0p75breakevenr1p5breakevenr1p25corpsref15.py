"""Variante contrôlée auto : un levier (corps_ref=15.0).

Source : labo/sorties/proposition.json — Abandonner ou reconcevoir sweepobjectifrmax3breakevenr0p75breakevenr1p5breakevenr1p25 : trop loin de la barre. — levier corps_ref=15.0 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.sweep import Sweep


class Sweepobjectifrmax3breakevenr0p75breakevenr1p5breakevenr1p25corpsref15(Sweep):
    description = (
        "Variante Sweep générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une variante contrôlée d'un seul levier peut clarifier si la perte max tient sans changer le reste de la grille."
    )
    unites = ("1h",)
    grille = {"breakeven_r": [1.25], "corps_ref": [15], "haut_ref": [10], "impulsion": [2.0], "objectif_r_max": [3.0]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1h":
            raise ValueError(f"sweepobjectifrmax3breakevenr0p75breakevenr1p5breakevenr1p25corpsref15 ne lit que '1h', reçu : {unite}")
        self.id = "sweepobjectifrmax3breakevenr0p75breakevenr1p5breakevenr1p25corpsref15-1h"
