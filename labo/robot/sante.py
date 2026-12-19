"""Santé du robot démo : battement fichier et fraîcheur des bougies.

`python -m labo.robot.sante` lit `labo/sorties/robot.json` et `donnees.json`.
Sortie 1 si le battement est trop vieux, ou si la séance or est ouverte et
que la dernière bougie a plus de 3 h. Week-end et pause NY : pas d'alerte
données. Live / ordre réel allumés : alerte. Aucune clé, aucun ordre.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from labo.donnees.calendrier import minute_ouverte
from labo.robot.ordre_reel import INTERRUPTEUR

RACINE = Path(__file__).resolve().parents[2]
ROBOT = RACINE / "labo" / "sorties" / "robot.json"
DONNEES = RACINE / "labo" / "sorties" / "donnees.json"

# Publication robot ~1–5 min ; 20 min laisse la relance de chaîne (~1–2 min).
BATTEMENT_MAX_S = 20 * 60
# Collecte lun–ven à :20 ; 3 h = un trou de deux créneaux + marge cron GitHub.
DONNEES_MAX_S = 3 * 3600


def _lire(chemin: Path) -> dict:
    if not chemin.exists():
        return {}
    try:
        data = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _instant(valeur) -> datetime | None:
    if not valeur or not isinstance(valeur, str):
        return None
    try:
        t = datetime.fromisoformat(valeur.replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    return t.astimezone(UTC)


def _age_s(instant: datetime | None, maintenant: datetime) -> int | None:
    if instant is None:
        return None
    return max(0, int((maintenant - instant).total_seconds()))


def evaluer_sante(
    robot: dict | None,
    donnees: dict | None,
    maintenant: datetime | None = None,
    *,
    attendre_battement: bool = True,
) -> dict:
    """Retourne un diagnostic lisible par la page, machines.json et la veille."""
    now = (maintenant or datetime.now(UTC)).astimezone(UTC)
    robot = robot or {}
    donnees = donnees or {}

    battement = _instant(robot.get("horodatage"))
    age_battement = _age_s(battement, now)
    battement_stale = bool(
        attendre_battement and (age_battement is None or age_battement > BATTEMENT_MAX_S)
    )

    cours = donnees.get("dernier_cours") or {}
    cours_t = _instant(cours.get("t"))
    age_donnees = _age_s(cours_t, now)
    seance = bool(minute_ouverte(now))
    donnees_stale = bool(
        seance and (age_donnees is None or age_donnees > DONNEES_MAX_S)
    )

    live_allume = bool(
        robot.get("live")
        or robot.get("ordre_reel")
        or INTERRUPTEUR is not False
    )

    alertes: list[dict] = []
    if live_allume:
        alertes.append({
            "code": "live_allume",
            "gravite": "alerte",
            "texte": "Live ou ordre réel allumé : le robot démo doit rester éteint.",
        })
    if battement_stale:
        if age_battement is None:
            texte = "Battement robot absent : robot.json sans horodatage."
        else:
            texte = (
                f"Battement robot ancien ({age_battement // 60} min) : "
                "le papier n'avance plus tout seul."
            )
        alertes.append({
            "code": "battement_stale",
            "gravite": "alerte",
            "texte": texte,
        })
    if donnees_stale:
        if age_donnees is None:
            texte = "Données absentes pendant la séance : pas de dernier cours."
        else:
            texte = (
                f"Données anciennes ({age_donnees // 3600} h) pendant la séance : "
                "la collecte n'a pas rafraîchi les bougies."
            )
        alertes.append({
            "code": "donnees_stale",
            "gravite": "alerte",
            "texte": texte,
        })

    return {
        "ok": not alertes,
        "live": False,
        "ordre_reel": False,
        "battement_horodatage": robot.get("horodatage"),
        "battement_age_s": age_battement,
        "battement_stale": battement_stale,
        "battement_max_s": BATTEMENT_MAX_S,
        "donnees_horodatage": cours.get("t"),
        "donnees_age_s": age_donnees,
        "donnees_stale": donnees_stale,
        "donnees_max_s": DONNEES_MAX_S,
        "seance_ouverte": seance,
        "alertes": alertes,
        "runner": "ubuntu-latest",
        "note": (
            "Robot démo sur cloud ubuntu-latest : la veille PC-KALIS ne coupe pas "
            "le papier. Live OFF."
        ),
    }


def evaluer_depot(
    racine: Path | None = None,
    maintenant: datetime | None = None,
) -> dict:
    racine = Path(racine) if racine is not None else RACINE
    robot = _lire(racine / "labo" / "sorties" / "robot.json")
    donnees = _lire(racine / "labo" / "sorties" / "donnees.json")
    config = _lire(racine / "labo" / "robot" / "config.json")
    attendre = config.get("etat") == "en_marche" or robot.get("etat") == "en_marche"
    return evaluer_sante(
        robot, donnees, maintenant, attendre_battement=attendre or not config
    )


def main() -> None:
    sante = evaluer_depot()
    print(json.dumps(sante, ensure_ascii=False, indent=2))
    if not sante["ok"]:
        for a in sante["alertes"]:
            print("ALERTE " + a["code"] + " : " + a["texte"], file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
