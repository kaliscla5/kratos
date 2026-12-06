"""Applique les décisions prises : oui → journal ouvert ; non → journal fermé.

Aucun ordre. Ne touche pas à la barre. Lit `labo/decisions/*.json`.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from labo.juge.registre import _ecrire_atomique

RACINE = Path(__file__).resolve().parents[2]
DECISIONS = RACINE / "labo" / "decisions"
JOURNAL = RACINE / "labo" / "papier" / "journal.json"

SUIVI = "suivi-papier"


def _lire(chemin: Path) -> dict | None:
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None


def _decision(identifiant: str) -> dict | None:
    chemin = DECISIONS / f"{identifiant}.json"
    return _lire(chemin)


def ouvrir_journal(decision: dict, existant: dict | None = None) -> dict:
    deja = existant or {}
    return {
        "etat": "ouvert",
        "decision_id": decision["id"],
        "strategie_id": decision.get("strategie_id") or "pausegain-1j",
        "params": decision.get("params") or {"pause": 3, "amplitude": 1.6, "tenue": 5},
        "ouvert_le": decision.get("date") or date.today().isoformat(),
        "mode": "papier",
        "live": False,
        "ordre_reel": False,
        "compte_usd": float(deja.get("compte_usd") or 10_000),
        "risque_par_trade": float(deja.get("risque_par_trade") or 0.01),
        "lignes": deja.get("lignes") or [],
        **({"archive_1h": deja["archive_1h"]} if deja.get("archive_1h") else {}),
        **({"unite_papier": deja["unite_papier"]} if deja.get("unite_papier") else {}),
        "note": (
            "Journal ouvert après le oui de Kalis. La stratégie est rejouée par le moteur du juge, "
            "taille au risque du compte. Aucun ordre réel."
        ),
    }


def fermer_journal(decision: dict) -> dict:
    return {
        "etat": "fermé",
        "decision_id": decision["id"],
        "strategie_id": decision.get("strategie_id"),
        "params": decision.get("params"),
        "ferme_le": decision.get("date") or date.today().isoformat(),
        "mode": "papier",
        "live": False,
        "ordre_reel": False,
        "lignes": [],
        "note": "Journal laissé fermé après un non de Kalis. Live verrouillé. Aucun ordre.",
    }


def appliquer(racine: Path | None = None) -> dict:
    """Met à jour le journal selon suivi-papier. Renvoie un résumé."""
    root = Path(racine) if racine else RACINE
    chemin_decision = root / "labo" / "decisions" / f"{SUIVI}.json"
    journal_chemin = root / "labo" / "papier" / "journal.json"
    decision = _lire(chemin_decision)
    if decision is None:
        return {"etat": "absent", "decision": SUIVI}
    if decision.get("statut") != "prise":
        return {"etat": "en_attente", "decision": SUIVI}
    reponse = (decision.get("reponse") or "").strip().lower()
    journal_chemin.parent.mkdir(parents=True, exist_ok=True)
    if reponse == "oui":
        contenu = ouvrir_journal(decision, _lire(journal_chemin))
    elif reponse == "non":
        contenu = fermer_journal(decision)
    else:
        return {"etat": "reponse_inconnue", "reponse": decision.get("reponse")}
    _ecrire_atomique(journal_chemin, json.dumps(contenu, ensure_ascii=False, indent=2) + "\n")
    return {"etat": contenu["etat"], "decision": SUIVI, "reponse": reponse, "chemin": str(journal_chemin)}


if __name__ == "__main__":
    print(json.dumps(appliquer(), ensure_ascii=False, indent=2))
