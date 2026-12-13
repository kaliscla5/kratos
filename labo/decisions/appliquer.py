"""Applique les décisions prises : oui → journal ouvert ; non → journal fermé.

Aucun ordre. Ne touche pas à la barre. Lit `labo/decisions/*.json`.

Swap de strat papier : gate `labo.papier.champion` — une seule championne ;
changement seulement si une grille confirmée V4 bat clairement la championne.
Bascule gelée (`GEL_BASCULE`) sauf `preuve_stats: true` sur la décision.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from labo.juge.barre import charger_barre
from labo.juge.registre import _ecrire_atomique
from labo.papier.champion import (
    CHAMPION_DEFAUT_ID,
    CHAMPION_DEFAUT_PARAMS,
    charger_verdicts,
    champion_actuel,
    evaluer_swap,
    meme_grille,
)

RACINE = Path(__file__).resolve().parents[2]
DECISIONS = RACINE / "labo" / "decisions"
JOURNAL = RACINE / "labo" / "papier" / "journal.json"

SUIVI = "suivi-papier"


def _lire(chemin: Path) -> dict | None:
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None


def _decision(identifiant: str) -> dict | None:
    chemin = DECISIONS / f"{identifiant}.json"
    return _lire(chemin)


def ouvrir_journal(decision: dict, existant: dict | None = None, *, swap: bool = False) -> dict:
    deja = existant or {}
    sid = decision.get("strategie_id") or CHAMPION_DEFAUT_ID
    params = decision.get("params") or dict(CHAMPION_DEFAUT_PARAMS)
    meme = meme_grille(sid, params, deja.get("strategie_id"), deja.get("params"))
    lignes = [] if (swap or (deja.get("etat") == "ouvert" and not meme)) else (deja.get("lignes") or [])
    sortie = {
        "etat": "ouvert",
        "decision_id": decision["id"],
        "strategie_id": sid,
        "params": params,
        "ouvert_le": decision.get("date") or date.today().isoformat(),
        "mode": "papier",
        "live": False,
        "ordre_reel": False,
        "compte_usd": float(deja.get("compte_usd") or 10_000),
        "risque_par_trade": float(deja.get("risque_par_trade") or 0.01),
        "lignes": lignes,
        **({"archive_1h": deja["archive_1h"]} if deja.get("archive_1h") else {}),
        **({"unite_papier": deja["unite_papier"]} if deja.get("unite_papier") else {}),
        "note": (
            "Journal ouvert après le oui de Kalis. La stratégie est rejouée par le moteur du juge, "
            "taille au risque du compte. Aucun ordre réel."
        ),
    }
    if swap or (deja.get("etat") == "ouvert" and not meme):
        sortie["champion_precedent"] = {
            "strategie_id": deja.get("strategie_id"),
            "params": deja.get("params"),
            "ouvert_le": deja.get("ouvert_le"),
            "lignes_archivees": len(deja.get("lignes") or []),
        }
        sortie["note"] = (
            f"Champion papier basculé vers {sid} après gate V4. "
            "Ancien journal archivé dans champion_precedent (lignes non reprises). "
            "Live verrouillé. Aucun ordre réel."
        )
    return sortie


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
    existant = _lire(journal_chemin)
    if reponse == "oui":
        sid = decision.get("strategie_id") or CHAMPION_DEFAUT_ID
        params = decision.get("params") or dict(CHAMPION_DEFAUT_PARAMS)
        champ_id, champ_params = champion_actuel(existant)
        if meme_grille(sid, params, champ_id, champ_params):
            gate = {
                "autorise": True,
                "action": "garder",
                "motif": "déjà la championne papier",
                "championne": {"strategie_id": champ_id, "params": champ_params},
                "candidate": {"strategie_id": sid, "params": params},
            }
        else:
            gate = evaluer_swap(
                sid,
                params,
                charger_verdicts(root),
                charger_barre(root / "labo" / "juge" / "barre.json"),
                existant,
                preuve_stats=bool(decision.get("preuve_stats")),
            )
        if not gate["autorise"]:
            return {
                "etat": "refuse",
                "decision": SUIVI,
                "reponse": reponse,
                "motif": gate["motif"],
                "gate": gate,
                "chemin": str(journal_chemin),
            }
        swap = gate.get("action") == "swap"
        contenu = ouvrir_journal(decision, existant, swap=swap)
    elif reponse == "non":
        contenu = fermer_journal(decision)
    else:
        return {"etat": "reponse_inconnue", "reponse": decision.get("reponse")}
    _ecrire_atomique(journal_chemin, json.dumps(contenu, ensure_ascii=False, indent=2) + "\n")
    resume = {"etat": contenu["etat"], "decision": SUIVI, "reponse": reponse, "chemin": str(journal_chemin)}
    if reponse == "oui":
        resume["gate"] = gate
    return resume


if __name__ == "__main__":
    print(json.dumps(appliquer(), ensure_ascii=False, indent=2))
