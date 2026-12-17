"""Variante contrôlée auto : un levier (objectif_r_max=2.625).

Source : labo/sorties/proposition.json — Abandonner ou reconcevoir sweepobjectifrmax3breakevenr0p75breakevenr1p5objectifrmax2p75 : trop loin de la barre. — levier objectif_r_max=2.625 (saute le déjà ju
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.sweep import Sweep


class Sweepobjectifrmax3breakevenr0p75breakevenr1p5objectifrmax2p75objectifrmax2p625(Sweep):
    description = (
        "Variante Sweep générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un plafond d'objectif un peu différent peut borner les sorties sans modifier le setup d'entrée."
    )
    unites = ("1h",)
    grille = {"breakeven_r": [1.5], "corps_ref": [20], "haut_ref": [10], "impulsion": [2.0], "objectif_r_max": [2.625]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1h":
            raise ValueError(f"sweepobjectifrmax3breakevenr0p75breakevenr1p5objectifrmax2p75objectifrmax2p625 ne lit que '1h', reçu : {unite}")
        self.id = "sweepobjectifrmax3breakevenr0p75breakevenr1p5objectifrmax2p75objectifrmax2p625-1h"
