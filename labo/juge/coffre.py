"""Coffre : la zone la plus récente, ouverte une seule fois par identité × fenêtre (spec § 5.5).

Les ouvertures sont enregistrées dans `labo/sorties/registre/coffre.json` (liste de
`{"identite", "ouvert_le", "resultat"}`, plus `strategie_id`, `params`, `source` depuis la barre v3,
et `zones_coffre` depuis la barre v5), écrites avant que le résultat ne soit rendu.

Une retouche du fichier d'une stratégie change son identité. Pour qu'elle ne rouvre pas le coffre,
le passage compare aussi la clé (stratégie, paramètres, source) : voir `cle`.

Un résultat déjà enregistré pour **la même fenêtre** `zones_coffre` est repris tel quel (mêmes
mesures), puis rejugé avec la barre en vigueur (`rejuger`) : une barre plus stricte aux mêmes dates
s'applique sans rouvrir. Une barre dont le coffre a de nouvelles dates (coffre neuf) rouvre.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from labo.juge.registre import DOSSIER_REGISTRE, _ecrire_atomique
from labo.moteur.couts import Couts
from labo.moteur.execution import simuler
from labo.moteur.mesures import mesurer
from labo.strategies.base import Strategie

CHEMIN_COFFRE = DOSSIER_REGISTRE / "coffre.json"
MOTIF_DEJA_OUVERT = "coffre déjà ouvert pour cet essai"


def ouvertures(chemin: Path = CHEMIN_COFFRE) -> list[dict]:
    chemin = Path(chemin)
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else []


def cle(strategie_id: str, params: dict, source: str) -> str:
    """Stratégie, paramètres et source, sans l'empreinte du fichier."""
    return json.dumps({"strategie_id": strategie_id, "params": params, "source": source}, sort_keys=True)


def meme_fenetre(ouverture: dict, zones_coffre: list | None) -> bool:
    """Vrai si l'ouverture porte la même fenêtre coffre (absente = None, ouvertures pré-v5)."""
    return ouverture.get("zones_coffre") == zones_coffre


def resultat_enregistre(
    ouvertures: list[dict], identite: str, zones_coffre: list | None
) -> dict | None:
    """Résultat déjà ouvert pour cette identité et cette fenêtre ; None sinon."""
    for o in ouvertures:
        if o.get("identite") == identite and meme_fenetre(o, zones_coffre):
            return o.get("resultat")
    return None


def _seuil(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(x).replace(".", ",")


def _verdict(mesures: dict, barre: dict) -> dict:
    """Conditions du coffre : trades, gain après coûts, plancher USD, perte max si la barre la fixe."""
    plafond = barre.get("perte_max_pct_coffre")
    plancher = float(barre.get("resultat_min_usd") or 0)
    if mesures["trades"] < barre["trades_min"]:
        motif = f"moins de {barre['trades_min']} trades au coffre"
    elif mesures["resultat_usd"] <= 0:
        motif = "coffre en perte"
    elif plancher > 0 and mesures["resultat_usd"] < plancher:
        gain = f"{mesures['resultat_usd']:.1f}".replace(".", ",")
        motif = f"gain {gain} USD < {_seuil(plancher)} USD au coffre"
    elif plafond is not None and mesures["perte_max_pct"] > plafond:
        perte = f"{mesures['perte_max_pct']:.1f}".replace(".", ",")
        motif = f"perte max {perte} % > {_seuil(plafond)} % au coffre"
    else:
        motif = "coffre en gain"
    return {"passe": motif == "coffre en gain", "mesures": mesures, "motif": motif}


def rejuger(resultat: dict, barre: dict) -> dict:
    """Résultat enregistré, jugé avec la barre en vigueur ; sans mesures (stratégie plantée) : inchangé."""
    if not resultat.get("mesures"):
        return resultat
    return _verdict(resultat["mesures"], barre)


def _juger(bougies: pd.DataFrame, strategie: Strategie, params: dict, couts: Couts, barre: dict) -> dict:
    try:
        trades = simuler(bougies, strategie, params, couts, barre["compte"], barre["risque"])
    except Exception as erreur:  # noqa: BLE001 — une stratégie qui plante échoue au coffre
        return {"passe": False, "mesures": None,
                "motif": f"la stratégie a planté : {str(erreur) or type(erreur).__name__}"}
    return _verdict(mesurer(trades, barre["compte"]), barre)


def ouvrir(
    identite: str,
    bougies: pd.DataFrame,
    strategie: Strategie,
    params: dict,
    couts: Couts,
    barre: dict,
    *,
    chemin: Path = CHEMIN_COFFRE,
    source: str | None = None,
    zones_coffre: list | None = None,
) -> dict | None:
    """Juge l'essai sur le coffre (bougies à l'unité de la stratégie) ; None s'il a déjà été ouvert
    pour la même fenêtre `zones_coffre`.

    Passe si trades_min, gain (et resultat_min_usd si fixé), et perte max coffre tiennent.
    """
    chemin = Path(chemin)
    deja = ouvertures(chemin)
    if any(o["identite"] == identite and meme_fenetre(o, zones_coffre) for o in deja):
        return None
    resultat = _juger(bougies, strategie, params, couts, barre)
    ouverture = {
        "identite": identite,
        "ouvert_le": datetime.now(UTC).isoformat(timespec="seconds"),
        "resultat": resultat,
        "zones_coffre": zones_coffre,
    }
    if source is not None:
        ouverture.update({"strategie_id": strategie.id, "params": params, "source": source})
    deja.append(ouverture)
    _ecrire_atomique(chemin, json.dumps(deja, ensure_ascii=False, indent=2) + "\n")
    return resultat
