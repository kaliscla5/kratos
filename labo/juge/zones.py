"""Calcul d'un essai sur les zones recherche et validation, et verdict « gardé » (spec § 5.5)."""

from labo.juge.registre import identite
from labo.moteur.couts import Couts
from labo.moteur.execution import simuler
from labo.moteur.mesures import mesurer
from labo.strategies.base import Strategie

ZONES_JUGEES = ("recherche", "validation")


def _seuil(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(x).replace(".", ",")


def _motif(mesures: dict, barre: dict) -> str | None:
    """Première condition non tenue, zone par zone ; None si tout passe."""
    plancher = float(barre.get("resultat_min_usd") or 0)
    for zone in ZONES_JUGEES:
        m = mesures[zone]
        if m["trades"] < barre["trades_min"]:
            return f"moins de {barre['trades_min']} trades en {zone}"
        if m["resultat_usd"] <= 0:
            return f"{zone} en perte"
        if plancher > 0 and m["resultat_usd"] < plancher:
            gain = f"{m['resultat_usd']:.1f}".replace(".", ",")
            return f"gain {gain} USD < {_seuil(plancher)} USD en {zone}"
        if m["perte_max_pct"] > barre["perte_max_pct"]:
            perte = f"{m['perte_max_pct']:.1f}".replace(".", ",")
            return f"perte max {perte} % > {_seuil(barre['perte_max_pct'])} % en {zone}"
    return None


def juger_essai(bougies_par_zone: dict, strategie: Strategie, params: dict, couts: Couts, barre: dict) -> dict:
    essai = {
        "identite": identite(strategie, params, barre["source_recherche_validation"]),
        "strategie": strategie.id,
        "params": params,
        "recherche": None,
        "validation": None,
        "garde": False,
        "score": None,
        "motif": "",
    }
    compte, risque = barre["compte"], barre["risque"]
    bougies = {zone: bougies_par_zone[zone] for zone in ZONES_JUGEES}
    trades = {}
    try:  # seul le code de la stratégie (via le moteur) peut jeter l'essai ; le reste arrête le passage
        for zone in ZONES_JUGEES:
            trades[zone] = simuler(bougies[zone], strategie, params, couts, compte, risque)
    except Exception as erreur:  # noqa: BLE001 — toute erreur de la stratégie jette l'essai
        essai["motif"] = f"la stratégie a planté : {str(erreur) or type(erreur).__name__}"
        return essai
    for zone in ZONES_JUGEES:
        essai[zone] = mesurer(trades[zone], compte)
    motif = _motif(essai, barre)
    if motif:
        essai["motif"] = motif
        return essai
    essai["garde"] = True
    essai["score"] = min(essai["recherche"]["resultat_usd"], essai["validation"]["resultat_usd"])
    essai["motif"] = "gardé"
    return essai
