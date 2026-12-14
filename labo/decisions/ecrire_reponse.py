"""Enregistre oui/non pour une décision en attente (appelé par le workflow ou un agent).

Usage : python -m labo.decisions.ecrire_reponse suivi-papier oui
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

from labo.decisions.appliquer import appliquer
from labo.juge.registre import _ecrire_atomique

RACINE = Path(__file__).resolve().parents[2]


def ecrire(identifiant: str, reponse: str, racine: Path | None = None) -> dict:
    root = Path(racine) if racine else RACINE
    chemin = root / "labo" / "decisions" / f"{identifiant}.json"
    if not chemin.exists():
        raise SystemExit(f"décision inconnue : {identifiant}")
    data = json.loads(chemin.read_text(encoding="utf-8"))
    rep = reponse.strip().lower()
    if rep not in ("oui", "non"):
        raise SystemExit("réponse : oui ou non")
    if data.get("statut") == "prise" and (data.get("reponse") or "").lower() == rep:
        resume = appliquer(root)
        return {"deja": True, "decision": data, "journal": resume}
    data["statut"] = "prise"
    data["reponse"] = rep
    data["date"] = date.today().isoformat()
    if identifiant == "suivi-papier" and not data.get("strategie_id"):
        data["strategie_id"] = "pausegain-1j"
        data["params"] = {"pause": 4, "amplitude": 1.7, "tenue": 6}
    _ecrire_atomique(chemin, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    resume = appliquer(root)
    return {"deja": False, "decision": data, "journal": resume}


def main(argv: list[str] | None = None) -> None:
    args = list(argv if argv is not None else sys.argv[1:])
    if len(args) != 2:
        raise SystemExit("usage : python -m labo.decisions.ecrire_reponse <id> oui|non")
    print(json.dumps(ecrire(args[0], args[1]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
