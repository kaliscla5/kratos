"""Variante contrôlée de pause-1j : un levier (tenue / amplitude) autour du quasi-miss.

Le point `pause=3, amplitude=1.5, tenue=3` était jeté pour DD 10,6 % (barre 10 %).
Ici on allonge un peu la tenue et on élargit légèrement l'amplitude pour tenir la
perte max tout en cherchant le meilleur gain sous la barre — grille courte, 1j seul.
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pause import Pause


class Pausegain(Pause):
    description = (
        "Même idée que pause, en journalier seulement : grille courte autour du quasi-miss "
        "pour viser un gain sous la barre sans l'assouplir."
    )
    idee = (
        "Une pause journalière un peu plus large, tenue un peu plus longue, "
        "peut garder le gain en limitant la plus mauvaise descente."
    )
    unites = ("1j",)
    # Autour du champion (amp 1.6/1.8, tenue 5) : pause 5 + tenue 4 (cousins non rejoués).
    grille = {"pause": [3, 5], "amplitude": [1.6, 1.8], "tenue": [4, 5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pausegain ne lit que le journalier, reçu : {unite}")
        self.id = "pausegain-1j"
