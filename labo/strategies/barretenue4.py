"""Variante contrôlée auto : un levier (tenue=4.0).

Source : labo/sorties/proposition.json — Documenter pourquoi barre est jetée avant une nouvelle grille. — levier tenue=4.0 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.barre import Barre


class Barretenue4(Barre):
    description = (
        "Variante Barre générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une tenue un peu plus courte ou plus longue peut aider à tenir la perte max sans retoucher le stop."
    )
    unites = ("1j",)
    grille = {"fenetre": [40], "tenue": [4]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"barretenue4 ne lit que '1j', reçu : {unite}")
        self.id = "barretenue4-1j"
