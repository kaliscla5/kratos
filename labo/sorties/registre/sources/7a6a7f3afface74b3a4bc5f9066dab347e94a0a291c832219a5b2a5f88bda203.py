"""Variante contrôlée de pause-1j : un levier (tenue) sous le catalogue 8.

Le point `pause=3, amplitude=1.5, tenue=3` était jeté pour DD 10,6 % (barre 10 %).
Serrage amplitude 1j (1.4…1.0) déjà jugé / skip — ne pas rejouer amp.
Cran inédit **tenue=5** (même tenue que pausegain confirmée), grille d'un point, 1j seul.
Proposition Faiseur : labo/sorties/proposition.json.
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pausetenue(Pause):
    description = (
        "Même idée que pause, en journalier seulement : tenue un cran au-dessus "
        "du quasi-miss, sans retoucher l'amplitude déjà explorée."
    )
    idee = (
        "Une tenue un peu plus longue que le quasi-miss peut aider à tenir la "
        "perte max sans resserrer encore le stop."
    )
    unites = ("1j",)
    grille = {"pause": [3], "amplitude": [1.5], "tenue": [5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pausetenue ne lit que le journalier, reçu : {unite}")
        self.id = "pausetenue-1j"
