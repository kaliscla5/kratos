"""Variante contrôlée auto : un levier (pause=5).

Source : labo/sorties/proposition.json — Variante de pausegain : stop plus près ou moins de trades pour tenir la perte max en recherche. — levier pause=5 (saute le déjà jugé).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pausegainpause5(Pause):
    description = (
        "Variante Pause générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une fenêtre de pause un peu différente peut limiter les entrées trop fréquentes tout en gardant le sens."
    )
    unites = ("1j",)
    grille = {"amplitude": [1.8], "pause": [5], "tenue": [5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pausegainpause5 ne lit que '1j', reçu : {unite}")
        self.id = "pausegainpause5-1j"
