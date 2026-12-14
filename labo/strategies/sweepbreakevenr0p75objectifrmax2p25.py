"""Variante contrôlée auto : un levier (objectif_r_max=2.25).

Source : labo/sorties/proposition.json — Abandonner ou reconcevoir sweepbreakevenr0p75 : trop loin de la barre. — levier objectif_r_max=2.25 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.sweep import Sweep


class Sweepbreakevenr0p75objectifrmax2p25(Sweep):
    description = (
        "Variante Sweep générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un plafond d'objectif un peu différent peut borner les sorties sans modifier le setup d'entrée."
    )
    unites = ("1h",)
    grille = {"breakeven_r": [0.75], "corps_ref": [20], "haut_ref": [10], "impulsion": [2.0], "objectif_r_max": [2.25]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1h":
            raise ValueError(f"sweepbreakevenr0p75objectifrmax2p25 ne lit que '1h', reçu : {unite}")
        self.id = "sweepbreakevenr0p75objectifrmax2p25-1h"
