"""Variante contrôlée auto : un levier (cap_atr=1.75).

Source : labo/sorties/proposition.json — Variante de pullbackswing8objectifr1p75objectifr2p5objectifr3objectifr2p75atr21objectifr2p625objectifr2p5625 : stop plus près ou moins de trades pour tenir la p
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pullback import Pullback


class Pullbackswing8objectifr1p75objectifr2p5objectifr3objectifr2p75atr21objectifr2p625objectifr2p5625capatr1p75(Pullback):
    description = (
        "Variante Pullback générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Une variante contrôlée d'un seul levier peut clarifier si la perte max tient sans changer le reste de la grille."
    )
    unites = ("15min",)
    grille = {"atr": [21], "buffer_atr": [1.0], "cap_atr": [1.75], "ema_lente": [200], "ema_pullback": [21], "ema_rapide": [50], "objectif_r": [2.5625], "swing": [8]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"pullbackswing8objectifr1p75objectifr2p5objectifr3objectifr2p75atr21objectifr2p625objectifr2p5625capatr1p75 ne lit que '15min', reçu : {unite}")
        self.id = "pullbackswing8objectifr1p75objectifr2p5objectifr3objectifr2p75atr21objectifr2p625objectifr2p5625capatr1p75-15min"
