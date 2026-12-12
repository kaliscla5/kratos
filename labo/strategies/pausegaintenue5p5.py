"""Variante contrôlée auto : un levier (tenue=5.5).

Source : labo/sorties/proposition.json — Variante de pausegain : viser un gain plus solide sur la zone faible (plancher resultat_min_usd), sans assouplir la barre. — levier tenue=5.5 (saute le déjà jug
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pausegaintenue5p5(Pause):
    description = (
        "Variante Pause générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une tenue un peu plus courte ou plus longue peut aider à tenir la perte max sans retoucher le stop."
    )
    unites = ("1j",)
    grille = {"amplitude": [1.7], "pause": [4], "tenue": [5.5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pausegaintenue5p5 ne lit que '1j', reçu : {unite}")
        self.id = "pausegaintenue5p5-1j"
