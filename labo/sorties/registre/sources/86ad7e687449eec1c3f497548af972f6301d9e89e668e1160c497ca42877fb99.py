"""Variante contrôlée de pause-1j : un levier (amplitude) sous le 1.25 déjà jeté.

`amplitude=1.25` (pausestop), `1.3` (pausecran), `1.4` (pauseproche) déjà jugés.
Cran inédit **1.2**, grille d'un point, 1j seul.
Proposition Faiseur : labo/sorties/proposition.json.
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pauseserre(Pause):
    description = (
        "Même idée que pause, en journalier seulement : amplitude un cran sous "
        "le 1.25 déjà jeté, pour tenter de tenir la perte max."
    )
    idee = (
        "Une amplitude un peu plus serrée que les crans déjà morts peut encore "
        "limiter la plus mauvaise descente sans trop couper les entrées."
    )
    unites = ("1j",)
    grille = {"pause": [3], "amplitude": [1.2], "tenue": [3]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pauseserre ne lit que le journalier, reçu : {unite}")
        self.id = "pauseserre-1j"
