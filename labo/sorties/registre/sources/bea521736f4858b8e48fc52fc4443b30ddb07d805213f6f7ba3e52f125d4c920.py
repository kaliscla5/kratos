"""Variante contrôlée de pause-1j : un levier (amplitude) sous le quasi-miss.

Le point `pause=3, amplitude=1.5, tenue=3` était jeté pour DD 10,6 % (barre 10 %).
`amplitude=1.0` au même pause/tenue est déjà mort (< 30 trades). Ici un cran
intermédiaire inédit : 1.25 — stop un peu plus près, grille d'un point, 1j seul.
Proposition Faiseur : labo/sorties/proposition.json (delta ajusté vs 1.0 déjà vu).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pausestop(Pause):
    description = (
        "Même idée que pause, en journalier seulement : un cran d'amplitude sous le "
        "quasi-miss pour tenir la perte max sans retomber sous les trades min."
    )
    idee = (
        "Une pause journalière un peu plus serrée peut limiter la plus mauvaise "
        "descente tout en gardant assez d'entrées."
    )
    unites = ("1j",)
    grille = {"pause": [3], "amplitude": [1.25], "tenue": [3]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pausestop ne lit que le journalier, reçu : {unite}")
        self.id = "pausestop-1j"
