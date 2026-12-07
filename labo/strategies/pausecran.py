"""Variante contrôlée de pause-1j : un levier (amplitude) entre 1.25 et 1.4.

`amplitude=1.25` (pausestop) et `1.4` (pauseproche) déjà jugés / jetés.
Cran inédit **1.3**, grille d'un point, 1j seul.
Proposition Faiseur : labo/sorties/proposition.json.
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pausecran(Pause):
    description = (
        "Même idée que pause, en journalier seulement : amplitude entre le 1.25 "
        "et le 1.4 déjà jetés, pour tenter de tenir la perte max."
    )
    idee = (
        "Un cran d'amplitude entre deux morts peut encore limiter la plus mauvaise "
        "descente sans trop couper les entrées."
    )
    unites = ("1j",)
    grille = {"pause": [3], "amplitude": [1.3], "tenue": [3]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pausecran ne lit que le journalier, reçu : {unite}")
        self.id = "pausecran-1j"
