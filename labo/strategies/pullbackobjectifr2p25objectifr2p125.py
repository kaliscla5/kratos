"""Variante contrôlée auto : un levier (objectif_r=2.125).

Source : labo/sorties/proposition.json — Variante de pullbackobjectifr2p25 : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la bar
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pullback import Pullback


class Pullbackobjectifr2p25objectifr2p125(Pullback):
    description = (
        "Variante Pullback générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un objectif un peu plus près ou plus loin peut clarifier si le gain tient sans changer le filtre d'entrée."
    )
    unites = ("15min",)
    grille = {"atr": [14], "buffer_atr": [0.8], "cap_atr": [2.0], "ema_lente": [200], "ema_pullback": [21], "ema_rapide": [50], "objectif_r": [2.125], "swing": [5]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"pullbackobjectifr2p25objectifr2p125 ne lit que '15min', reçu : {unite}")
        self.id = "pullbackobjectifr2p25objectifr2p125-15min"
