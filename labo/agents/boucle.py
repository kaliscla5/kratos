"""Boucle agents : Éclaireur → Lecteur → Résumeur → Faiseur.

Cadence CI (cron / post-juge) : propose seulement. Pas de LLM, pas de merge,
pas d'ordre, pas de live. Éclaireur web = allowlist uniquement.

Usage :
  python -m labo.agents.boucle
  python -m labo.agents.boucle --sans-web
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from labo.agents.eclaireur import EclaireurRefuse, explorer
from labo.agents.faiseur import PropositionRefusee, proposer
from labo.agents.lecteur import LectureRefusee, lire
from labo.agents.resumeur import ResumeRefuse, resumer

RACINE_DEPOT = Path(__file__).resolve().parents[2]
DOSSIER_SOURCES = Path("labo") / "agents" / "sources"
SOURCES_FIABLES = (
    Path("labo") / "agents" / "sources" / "note-tenue.md",
    Path("labo") / "agents" / "sources" / "exemple-lecteur.md",
)


class BoucleRefusee(ValueError):
    """Échec dur de la boucle (contrat / dépôt illisible)."""


def _sources_candidats(racine: Path, eclaireur: dict | None) -> list[Path]:
    """Ordre : nouvelles Éclaireur, puis notes qualitatives sans chiffre."""
    vus: list[Path] = []
    for item in (eclaireur or {}).get("nouvelles") or []:
        if not isinstance(item, dict):
            continue
        chemin = item.get("chemin")
        if not isinstance(chemin, str) or not chemin.strip():
            continue
        cand = Path(chemin)
        if not cand.is_file():
            cand = racine / chemin
        if cand.is_file() and cand.suffix.lower() in {".md", ".txt"}:
            vus.append(cand)
    for relatif in SOURCES_FIABLES:
        cand = racine / relatif
        if cand.is_file() and cand not in vus:
            vus.append(cand)
    return vus


def enchainer(
    racine_depot: Path | None = None,
    *,
    web: bool = True,
    maintenant: datetime | None = None,
    ecrire: bool = True,
) -> dict:
    """Enchaîne les 4 rôles ; étapes optionnelles soft-fail (déjà vu / rien d'inédit)."""
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    maintenant = maintenant or datetime.now(UTC)
    etapes: dict = {
        "role": "boucle",
        "horodatage": maintenant.astimezone(UTC).isoformat(),
        "web": bool(web),
        "ordre": False,
        "live": False,
        "eclaireur": None,
        "lecteur": None,
        "resumeur": None,
        "faiseur": None,
        "soft": [],
    }

    try:
        ecl = explorer(
            racine_depot=racine,
            maintenant=maintenant,
            ecrire=ecrire,
            fetch_web=web,
        )
        etapes["eclaireur"] = {
            "nouvelles": len(ecl.get("nouvelles") or []),
            "sautees": len(ecl.get("sautees") or []),
        }
    except EclaireurRefuse as err:
        etapes["soft"].append(f"eclaireur: {err}")
        ecl = None

    lecture_ok = False
    derniers_refus: list[str] = []
    for source in _sources_candidats(racine, ecl if isinstance(ecl, dict) else None):
        try:
            lecture = lire(source, racine_depot=racine, maintenant=maintenant, ecrire=ecrire)
            etapes["lecteur"] = {
                "source": lecture.get("source"),
                "idees": len(lecture.get("idees") or []),
            }
            lecture_ok = True
            break
        except LectureRefusee as err:
            derniers_refus.append(f"{source.name}: {err}")
    if not lecture_ok:
        detail = " ; ".join(derniers_refus[:2]) if derniers_refus else "aucune source"
        etapes["soft"].append(f"lecteur: {detail}")

    try:
        resume = resumer(racine_depot=racine, maintenant=maintenant, ecrire=ecrire)
        etapes["resumeur"] = {"idees": len(resume.get("idees") or [])}
    except ResumeRefuse as err:
        etapes["soft"].append(f"resumeur: {err}")

    try:
        prop = proposer(racine, maintenant=maintenant, ecrire=ecrire)
        etapes["faiseur"] = {
            "strategie_id": prop.get("strategie_id"),
            "delta_grille": prop.get("delta_grille"),
            "motif": prop.get("motif"),
        }
    except PropositionRefusee as err:
        # Rien d'inédit = succès soft (pas de fake win, pas d'échec CI spam).
        etapes["soft"].append(f"faiseur: {err}")
        etapes["faiseur"] = None

    return etapes


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Boucle Éclaireur→Lecteur→Résumeur→Faiseur")
    parser.add_argument(
        "--sans-web",
        action="store_true",
        help="Éclaireur local seulement (pas de fetch allowlist)",
    )
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    rapport = enchainer(web=not args.sans_web)
    print(json.dumps(rapport, ensure_ascii=False, indent=2))
    if rapport.get("faiseur"):
        print(
            "boucle OK — proposition prête. "
            "Matérialiser en stratégie puis juge ; pas d'autopilote merge."
        )
    else:
        print(
            "boucle OK — pas de nouvelle proposition inédite "
            "(déjà jugé / file épuisée). Pas d'ordre, pas de merge."
        )


if __name__ == "__main__":
    main()
