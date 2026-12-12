"""Variante contrôlée auto : un levier (pause=3.5).

Source : labo/sorties/proposition.json — Variante de pausegain : changer un filtre d'entrée ou l'objectif (un seul levier) pour sortir du profil trop proche du hasard, sans toucher à la barre. — levier
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pausegainpause3p5(Pause):
    description = (
        "Variante Pause générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une fenêtre de pause un peu différente peut limiter les entrées trop fréquentes tout en gardant le sens."
    )
    unites = ("1j",)
    grille = {"amplitude": [1.7], "pause": [3.5], "tenue": [5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pausegainpause3p5 ne lit que '1j', reçu : {unite}")
        self.id = "pausegainpause3p5-1j"
