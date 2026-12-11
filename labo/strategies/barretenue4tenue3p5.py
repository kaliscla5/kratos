"""Variante contrôlée auto : un levier (tenue=3.5).

Source : labo/sorties/proposition.json — Itérer barretenue4 : un seul levier à la fois (fenêtre, objectif_r, ou filtre de tendance). — levier tenue=3.5 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.barre import Barre


class Barretenue4tenue3p5(Barre):
    description = (
        "Variante Barre générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une tenue un peu plus courte ou plus longue peut aider à tenir la perte max sans retoucher le stop."
    )
    unites = ("1j",)
    grille = {"fenetre": [40], "tenue": [3.5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"barretenue4tenue3p5 ne lit que '1j', reçu : {unite}")
        self.id = "barretenue4tenue3p5-1j"
