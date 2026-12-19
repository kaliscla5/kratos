"""Fait tourner le robot en mode démo : garde-fou, stop avec l'ordre, aucun envoi réel.

`python -m labo.robot.tourner` — lit la config, vérifie l'interrupteur éteint, prépare
une demande avec stop, passe le garde-fou, refuse l'ordre réel, écrit un battement
dans labo/sorties/robot.json, et avance tous les carnets papier (official + shadows)
via `suivre_tous`. N'invente pas de trade. Aucune clé.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from labo.juge.registre import _ecrire_atomique
from labo.papier.carnets import suivre_tous as suivre_papier
from labo.robot.demo import charger_config, preparer_demande
from labo.robot.garde_fou import GardeFouRefuse, Limites, verifier
from labo.robot.ordre_reel import INTERRUPTEUR, OrdreReelEteint, tenter_ordre
from labo.robot.sante import evaluer_sante

RACINE = Path(__file__).resolve().parents[2]
CONFIG = Path(__file__).resolve().parent / "config.json"
SORTIE = RACINE / "labo" / "sorties" / "robot.json"
DONNEES = RACINE / "labo" / "sorties" / "donnees.json"
SPOT_URL = "https://api.gold-api.com/price/XAU"


def _sante_tour(rapport: dict, maintenant: datetime) -> dict:
    donnees = json.loads(DONNEES.read_text(encoding="utf-8")) if DONNEES.exists() else {}
    # Battement = cet instant : la veille et la page jugent l'âge plus tard.
    vu = dict(rapport)
    vu["horodatage"] = maintenant.astimezone(UTC).isoformat()
    return evaluer_sante(vu, donnees, maintenant, attendre_battement=True)


def _prix_labo() -> tuple[float, str] | None:
    donnees = json.loads(DONNEES.read_text(encoding="utf-8")) if DONNEES.exists() else {}
    cours = donnees.get("dernier_cours") or {}
    if cours.get("c") is None:
        return None
    return float(cours["c"]), "labo_tradelocker"


def _prix_spot_public(timeout: float = 8.0) -> tuple[float, str] | None:
    """Spot public XAU — aucun secret, CORS ouvert. Sert le battement fichier."""
    try:
        with urllib.request.urlopen(SPOT_URL, timeout=timeout) as reponse:
            payload = json.loads(reponse.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return None
    prix = payload.get("price")
    if prix is None:
        return None
    return float(prix), "spot_public"


def _prix_ref(config: dict) -> tuple[float, float, str]:
    """Prix de référence et stop (1 % en dessous pour un achat démo)."""
    del config
    spot = _prix_spot_public()
    labo = _prix_labo()
    choisi = spot or labo
    if choisi is None:
        raise SystemExit("pas de prix (spot public ni dernier cours labo) : impossible de tourner")
    prix, source = choisi
    stop = prix * 0.99
    return prix, stop, source


def _onces(config: dict, prix: float, stop: float) -> float:
    compte = float(config.get("compte_usd", 10_000))
    risque = float(config.get("risque_par_trade", 0.01))
    distance = abs(prix - stop)
    if distance <= 0:
        raise SystemExit("distance au stop nulle")
    return round((risque * compte) / distance, 4)


def tourner(maintenant: datetime | None = None) -> dict:
    if INTERRUPTEUR is not False:
        raise SystemExit("interrupteur d'ordre réel allumé : arrêt")
    config = charger_config(CONFIG)
    if config.get("ordre_reel") or config.get("live"):
        raise SystemExit("config live/ordre_reel allumée : arrêt")
    if config.get("mode") != "demo":
        raise SystemExit("mode ≠ demo : arrêt")

    now = maintenant or datetime.now(UTC)
    prix, stop, source_prix = _prix_ref(config)
    onces = _onces(config, prix, stop)
    limites = Limites(
        risque_max_par_trade=float(config.get("risque_par_trade", 0.01)),
        live_autorise=False,
    )
    demande = preparer_demande(config, prix, stop, onces)
    try:
        propre = verifier(demande, limites, compte=float(config.get("compte_usd", 10_000)))
    except GardeFouRefuse as exc:
        rapport = {
            "etat": "bloque_garde_fou",
            "motif": str(exc),
            "mode": "demo",
            "ordre_reel": False,
            "live": False,
            "strategie_id": config.get("strategie_id"),
            "params": config.get("params"),
            "source_prix": source_prix,
            "horodatage": now.astimezone(UTC).isoformat(),
        }
        rapport["sante"] = _sante_tour(rapport, now)
        _ecrire_atomique(SORTIE, json.dumps(rapport, ensure_ascii=False, indent=2) + "\n")
        return rapport

    try:
        tenter_ordre({
            "symbole": propre.symbole,
            "sens": propre.sens,
            "stop": propre.stop,
            "onces": propre.onces,
            "live": False,
        })
        motif_ordre = "envoyé"  # ne doit pas arriver
        statut_ordre = "erreur"
    except OrdreReelEteint as exc:
        motif_ordre = str(exc)
        statut_ordre = "refusé"

    # Mark spot/labo → tous les carnets papier (official + shadows).
    papier = suivre_papier(racine=RACINE, maintenant=now, prix_mark=prix)
    official = papier.get("official") or {}
    carnets_resume = [
        {
            "id": c.get("id"),
            "role": c.get("role"),
            "etat": c.get("etat"),
            "lignes_ajoutees": c.get("lignes_ajoutees", 0),
            "resultat_net_usd": (c.get("resume") or {}).get("resultat_net_usd"),
            "position": c.get("position"),
        }
        for c in (papier.get("carnets") or [])
    ]

    # La config ne change que si l'état change : le battement va dans robot.json, pas ici.
    avant = dict(config)
    config.pop("dernier_battement", None)
    config["etat"] = "en_marche"
    config["demarre_le"] = config.get("demarre_le") or datetime.now(UTC).date().isoformat()
    config["note"] = (
        "Robot démo en marche en continu. Interrupteur réel éteint. Live verrouillé. "
        "Stop avec l'ordre. Multi-paper (official + shadows). Aucune clé. Aucun envoi."
    )
    if config != avant:
        _ecrire_atomique(CONFIG, json.dumps(config, ensure_ascii=False, indent=2) + "\n")

    rapport = {
        "etat": "en_marche",
        "mode": "demo",
        "ordre_reel": False,
        "live": False,
        "interrupteur": False,
        "strategie_id": config.get("strategie_id"),
        "params": config.get("params"),
        "dernier_prix_labo": prix,
        "source_prix": source_prix,
        "stop": propre.stop,
        "onces": propre.onces,
        "ordre": {"statut": statut_ordre, "motif": motif_ordre},
        "garde_fou": "ok",
        "papier": {
            "etat": papier.get("etat") or official.get("etat"),
            "multi": True,
            "nombre_carnets": papier.get("nombre_carnets"),
            "lignes_ajoutees": official.get("lignes_ajoutees", 0),
            "position": official.get("position"),
            "resultat_net_usd": official.get("resultat_net_usd"),
            "carnets": carnets_resume,
            "comparaison": papier.get("comparaison"),
        },
        "horodatage": now.astimezone(UTC).isoformat(),
        "texte": (
            "Démo en marche : demande avec stop validée par le garde-fou, "
            "ordre réel refusé (interrupteur éteint). Aucun courtier contacté."
        ),
    }
    rapport["sante"] = _sante_tour(rapport, now)
    if rapport["sante"]["alertes"]:
        rapport["texte"] = (
            rapport["texte"] + " Alerte : "
            + " ".join(a["texte"] for a in rapport["sante"]["alertes"])
        )
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    _ecrire_atomique(SORTIE, json.dumps(rapport, ensure_ascii=False, indent=2) + "\n")
    return rapport


def main() -> None:
    print(json.dumps(tourner(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
