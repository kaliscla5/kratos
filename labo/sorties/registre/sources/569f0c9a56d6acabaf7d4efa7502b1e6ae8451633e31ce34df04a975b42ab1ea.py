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
    # Autour du quasi-miss V4 (amp 1.8 → DD 9,3 %) + crans fins 1.85/1.95/2.1
    # pour chasser DD <= 9 % près de la ligne 3/1.6/5. Points déjà jugés sautés.
    # Live off — pas d'assouplir la barre.
    grille = {
        "pause": [3, 4, 5],
        "amplitude": [1.6, 1.7, 1.8, 1.85, 1.9, 1.95, 2.0, 2.1, 2.2],
        "tenue": [4, 5, 6],
    }

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "1j":
            raise ValueError(f"pausegain ne lit que le journalier, reçu : {unite}")
        self.id = "pausegain-1j"
