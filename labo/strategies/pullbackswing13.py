"""Variante contrôlée auto : un levier (swing=13).

Source : labo/sorties/proposition.json — Variante de pullback : resserrer les entrées ou le risque (filtre session / confirmation) pour limiter la perte en recherche, sans toucher à la barre. — levier 
# déclenche le juge (concurrency cancel-in-progress)
"""

from labo.strategies.pullback import Pullback


class Pullbackswing13(Pullback):
    description = (
        "Variante Pullback générée depuis une proposition Faiseur : "
        "grille d'un point, un seul levier, live éteint."
    )
    idee = (
        "Un swing un peu plus court ou plus long peut changer la sensibilité du balayage sans toucher à l'objectif."
    )
    unites = ("15min",)
    grille = {"atr": [14], "buffer_atr": [1.0], "cap_atr": [2.0], "ema_lente": [200], "ema_pullback": [21], "ema_rapide": [50], "objectif_r": [2.0], "swing": [13]}

    def __init__(self, unite: str):
        super().__init__(unite)
        if unite != "15min":
            raise ValueError(f"pullbackswing13 ne lit que '15min', reçu : {unite}")
        self.id = "pullbackswing13-15min"
