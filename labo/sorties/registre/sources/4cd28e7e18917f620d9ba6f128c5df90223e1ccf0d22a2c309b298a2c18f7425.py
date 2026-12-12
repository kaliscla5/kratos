"""Variante contrôlée de pausegain-1j : un levier (tenue) entre 3 et 5.

Les points `pause=3, amplitude=1.6|1.8, tenue=5` étaient jetés (DD recherche > 9 %).
Cran inédit **tenue=4** (milieu catalogue 3↔5), grille d'un point, 1j seul — amp source 1.8.
Proposition Faiseur : labo/sorties/proposition.json (delta_grille.tenue=4).
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pausegaincran(Pause):
    description = (
        "Même idée que pausegain, en journalier seulement : tenue un cran sous "
        "le cinq déjà jugé, pour tenter de tenir la perte max en recherche."
    )
    idee = (
        "Une tenue un peu plus courte que le gain journalier peut aider à tenir "
        "la perte max sans resserrer encore le stop."
    )
    unites = ("1j",)
    grille = {"pause": [3], "amplitude": [1.8], "tenue": [4]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pausegaincran ne lit que le journalier, reçu : {unite}")
        self.id = "pausegaincran-1j"
