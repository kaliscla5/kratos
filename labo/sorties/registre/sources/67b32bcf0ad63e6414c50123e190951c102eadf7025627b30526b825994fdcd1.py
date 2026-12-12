"""Variante contrôlée auto : un levier (tenue=4.5).

Source : labo/sorties/proposition.json — Variante de pausegain : stop plus près ou moins de trades pour tenir la perte max en recherche. — levier tenue=4.5 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pausegaintenue4p5(Pause):
    description = (
        "Variante Pause générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une tenue un peu plus courte ou plus longue peut aider à tenir la perte max sans retoucher le stop."
    )
    unites = ("1j",)
    grille = {"amplitude": [1.8], "pause": [3], "tenue": [4.5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pausegaintenue4p5 ne lit que '1j', reçu : {unite}")
        self.id = "pausegaintenue4p5-1j"
