"""Coûts d'exécution : spread par heure UTC, glissement, frais de nuit, frais d'ouverture.

Aucun coût n'est inventé : une valeur absente arrête le calcul.
"""

import json
import statistics
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

CHEMIN_COUTS = Path(__file__).with_name("couts.json")


@dataclass
class Couts:
    spread_par_heure: dict[int, float]  # heure UTC -> spread en USD par once
    glissement: float  # USD par once, à chaque exécution, contre soi
    swap_long: float  # USD par once et par nuit (négatif = coût)
    swap_court: float
    heure_bascule_ny: str = "17:00"
    frais_ouverture: float = 0.0  # USD par once, prélevé une fois par trade (commission d'ouverture)

    def demi_spread(self, t: pd.Timestamp) -> float:
        """Demi-spread de l'heure UTC de t ; heure absente : le spread le plus large connu."""
        if not self.spread_par_heure:
            raise ValueError("spread inconnu")
        spread = self.spread_par_heure.get(t.tz_convert("UTC").hour, max(self.spread_par_heure.values()))
        return spread / 2

    @classmethod
    def depuis_sonde(cls, sonde: dict, chemin: Path | None = None) -> "Couts":
        """Spread de la sonde s'il est mesuré, sinon de couts.json ; swaps de la sonde ou de couts.json."""
        fichier = json.loads(Path(chemin or CHEMIN_COUTS).read_text(encoding="utf-8"))
        spread = (
            sonde.get("spread_median_par_heure")
            or sonde.get("spread_median_par_heure_utc")
            or fichier.get("spread_par_heure")
        )
        if not spread:
            raise ValueError("coût inconnu : spread_par_heure")
        spread_par_heure = {int(h): float(v) for h, v in spread.items()}
        for heure, valeur in spread_par_heure.items():
            _rejeter_si_negatif_ou_infini(f"spread heure {heure}", valeur)

        valeurs = {}
        for champ in ("swap_long", "swap_court"):
            valeur = sonde.get(champ)
            if valeur is None:
                valeur = fichier.get(champ)
            if valeur is None:
                raise ValueError(f"coût inconnu : {champ}")
            valeurs[champ] = float(valeur)

        glissement = fichier.get("glissement")
        if glissement is None:
            glissement = statistics.median(spread_par_heure.values()) / 2
        glissement = float(glissement)
        _rejeter_si_negatif_ou_infini("glissement", glissement)

        frais = sonde.get("frais_ouverture_par_once")
        if frais is None:
            frais = fichier.get("frais_ouverture_par_once")
        if frais is None:
            raise ValueError("coût inconnu : frais_ouverture_par_once")
        frais = float(frais)
        _rejeter_si_negatif_ou_infini("frais_ouverture_par_once", frais)
        return cls(spread_par_heure, glissement, **valeurs, frais_ouverture=frais)


def _rejeter_si_negatif_ou_infini(nom: str, valeur: float) -> None:
    if valeur != valeur or valeur < 0 or valeur == float("inf"):
        raise ValueError(f"coût non valable : {nom}")
