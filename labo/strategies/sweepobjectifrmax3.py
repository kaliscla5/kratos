"""Variante contrôlée auto : un levier (objectif_r_max=3.0).

Source : labo/sorties/proposition.json — Abandonner ou reconcevoir sweep : trop loin de la barre. — levier objectif_r_max=3.0 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.sweep import Sweep


class Sweepobjectifrmax3(Sweep):
    description = (
        "Variante Sweep générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un plafond d'objectif un peu différent peut borner les sorties sans modifier le setup d'entrée."
    )
    unites = ("1h",)
    grille = {"breakeven_r": [0.5], "corps_ref": [20], "haut_ref": [10], "impulsion": [2.0], "objectif_r_max": [3.0]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1h":
            raise ValueError(f"sweepobjectifrmax3 ne lit que '1h', reçu : {unite}")
        self.id = "sweepobjectifrmax3-1h"
