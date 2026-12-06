"""Variante contrôlée de pause-1j : un levier (amplitude) juste sous le quasi-miss.

Le point `pause=3, amplitude=1.5, tenue=3` était jeté pour DD 10,6 %.
`amplitude=1.25` a déjà été jugé via pausestop-1j (recherche en perte) — même logique Pause.
Ici un cran plus fin et inédit : **1.4**, grille d'un point, 1j seul.
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pauseproche(Pause):
    description = (
        "Même idée que pause, en journalier seulement : amplitude un peu sous le "
        "quasi-miss, plus serrée que 1.5 mais moins que le 1.25 déjà jeté."
    )
    idee = (
        "Un cran d'amplitude juste sous le quasi-miss peut tenir la perte max "
        "sans trop couper les entrées."
    )
    unites = ("1j",)
    grille = {"pause": [3], "amplitude": [1.4], "tenue": [3]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pauseproche ne lit que le journalier, reçu : {unite}")
        self.id = "pauseproche-1j"
