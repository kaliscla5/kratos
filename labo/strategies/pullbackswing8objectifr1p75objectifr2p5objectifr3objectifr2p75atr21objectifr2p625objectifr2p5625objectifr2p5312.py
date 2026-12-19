"""Variante contrôlée auto : un levier (objectif_r=2.5312).

Source : labo/sorties/proposition.json — Variante de pullbackswing8objectifr1p75objectifr2p5objectifr3objectifr2p75atr21objectifr2p625objectifr2p5625 : stop plus près ou moins de trades pour tenir la p
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pullback import Pullback


class Pullbackswing8objectifr1p75objectifr2p5objectifr3objectifr2p75atr21objectifr2p625objectifr2p5625objectifr2p5312(Pullback):
    description = (
        "Variante Pullback générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain tient sans changer le filtre d'entrée."
    )
    unites = ("15min",)
    grille = {"atr": [21], "buffer_atr": [1.0], "cap_atr": [2.0], "ema_lente": [200], "ema_pullback": [21], "ema_rapide": [50], "objectif_r": [2.5312], "swing": [8]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"pullbackswing8objectifr1p75objectifr2p5objectifr3objectifr2p75atr21objectifr2p625objectifr2p5625objectifr2p5312 ne lit que '15min', reçu : {unite}")
        self.id = "pullbackswing8objectifr1p75objectifr2p5objectifr3objectifr2p75atr21objectifr2p625objectifr2p5625objectifr2p5312-15min"
