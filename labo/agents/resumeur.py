"""Résumeur : réduit lecture + contrat en idées sans résultat de marché.

Pas de réseau. Pas de LLM. Pas d'ordre. Pas de live.
Lit `labo/sorties/lecture.json` et `labo/strategies/CONTRAT.md`,
écrit `labo/sorties/resume.json` — idées qualitatives sans chiffre.

Usage : `python -m labo.agents.resumeur`
"""

from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from labo.agents.lecteur import lire_lecture
from labo.juge.registre import _ecrire_atomique

RACINE_DEPOT = Path(__file__).resolve().parents[2]
CHEMIN_RESUME = Path("labo") / "sorties" / "resume.json"
CHEMIN_CONTRAT = Path("labo") / "strategies" / "CONTRAT.md"
MAX_IDEES = 6

_CHIFFRE = re.compile(r"\d")

CHAMPS_INTERDITS = frozenset({
    "resultat_usd", "resultat_pct", "perte_max_pct", "gagnants_pct",
    "score", "sharpe", "pnl", "prix", "spread", "bid", "ask",
    "recherche", "validation", "trades",
})

# Rappels contrat (sans chiffre) — toujours utiles au Faiseur.
_CONTRAT_RAPPELS = (
    "Une seule hypothèse à la fois : un levier ou une famille, grille écrite avant le juge",
    "Pas de look-ahead : décider seulement avec les bougies déjà closes",
    "Pas d'appel réseau ni d'ordre live — papier seulement",
    "La barre du juge ne se négocie pas depuis une stratégie",
)


class ResumeRefuse(ValueError):
    """Lecture absente, idées chiffrées, ou live/ordre."""


def _sans_chiffre(texte: str) -> bool:
    return not _CHIFFRE.search(texte or "")


def _extraire_contrat(texte: str) -> list[str]:
    """Puces / phrases du contrat sans chiffre, hors blocs de code."""
    hors_code: list[str] = []
    dans_code = False
    for brut in texte.splitlines():
        if brut.strip().startswith("```"):
            dans_code = not dans_code
            continue
        if dans_code:
            continue
        hors_code.append(brut)
    corps = "\n".join(hors_code)
    lignes: list[str] = []
    for brut in corps.splitlines():
        ligne = brut.strip()
        if not ligne or ligne.startswith("#"):
            continue
        if ligne.startswith(("- ", "* ", "• ")):
            cand = ligne[2:].strip()
        elif ligne.startswith(("– ", "— ")):
            cand = ligne[2:].strip()
        else:
            continue
        # Enlever markdown gras / backticks simples
        cand = re.sub(r"[`*_]", "", cand).strip()
        if cand and _sans_chiffre(cand):
            lignes.append(cand)
    return lignes


def synthetiser(
    idees_lecture: list[str],
    texte_contrat: str,
    *,
    limite: int = MAX_IDEES,
) -> list[str]:
    """Fusionne idées Lecteur + rappels contrat ; refuse tout chiffre."""
    vues: list[str] = []

    def _ajouter(cand: str) -> None:
        texte = (cand or "").strip()
        if not texte or not _sans_chiffre(texte):
            return
        if texte in vues:
            return
        vues.append(texte)

    for idee in idees_lecture:
        _ajouter(idee)
        if len(vues) >= limite:
            return vues[:limite]

    for rappel in _CONTRAT_RAPPELS:
        _ajouter(rappel)
        if len(vues) >= limite:
            return vues[:limite]

    for cand in _extraire_contrat(texte_contrat):
        _ajouter(cand)
        if len(vues) >= limite:
            break
    return vues[:limite]


def valider_resume(donnees: dict) -> dict:
    if not isinstance(donnees, dict):
        raise ResumeRefuse("resume : objet JSON attendu")
    interdits = sorted(CHAMPS_INTERDITS & set(donnees))
    if interdits:
        raise ResumeRefuse(f"champs marché / PnL interdits : {', '.join(interdits)}")
    if donnees.get("ordre") is True:
        raise ResumeRefuse("ordre doit rester false")
    if donnees.get("live") is True:
        raise ResumeRefuse("live doit rester false")
    idees = donnees.get("idees")
    if not isinstance(idees, list) or not idees:
        raise ResumeRefuse("au moins une idée qualitative requise")
    propres = []
    for idee in idees:
        if not isinstance(idee, str) or not idee.strip():
            raise ResumeRefuse("idée vide refusée")
        if not _sans_chiffre(idee):
            raise ResumeRefuse(f"idée avec chiffre refusée : {idee!r}")
        propres.append(idee.strip())
    return {
        "role": "resumeur",
        "sources": donnees.get("sources") or [],
        "idees": propres[:MAX_IDEES],
        "motif": donnees.get("motif") or "synthèse lecture + contrat, sans chiffre marché",
        "horodatage": donnees.get("horodatage"),
        "ordre": False,
        "live": False,
    }


def resumer(
    *,
    racine_depot: Path | None = None,
    maintenant: datetime | None = None,
    ecrire: bool = True,
) -> dict:
    """Lit lecture + contrat, écrit `labo/sorties/resume.json`."""
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    lecture = lire_lecture(racine)
    if not lecture:
        raise ResumeRefuse(
            "lecture.json absente ou invalide — lancer le Lecteur d'abord"
        )
    chemin_contrat = racine / CHEMIN_CONTRAT
    if not chemin_contrat.is_file():
        raise ResumeRefuse(f"contrat introuvable : {CHEMIN_CONTRAT}")
    texte_contrat = chemin_contrat.read_text(encoding="utf-8")
    idees = synthetiser(list(lecture.get("idees") or []), texte_contrat)
    if not idees:
        raise ResumeRefuse("aucune idée qualitative après synthèse")
    sources = [
        "labo/sorties/lecture.json",
        str(CHEMIN_CONTRAT),
    ]
    if lecture.get("source"):
        sources.insert(0, str(lecture["source"]))
    resume = valider_resume({
        "sources": sources,
        "idees": idees,
        "motif": "synthèse lecture + contrat, sans chiffre marché",
        "horodatage": (maintenant or datetime.now(UTC)).astimezone(UTC).isoformat(),
        "ordre": False,
        "live": False,
    })
    if ecrire:
        _ecrire_atomique(
            racine / CHEMIN_RESUME,
            json.dumps(resume, ensure_ascii=False, indent=2) + "\n",
        )
    return resume


def lire_resume(racine_depot: Path | None = None) -> dict | None:
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    chemin = racine / CHEMIN_RESUME
    if not chemin.is_file():
        return None
    try:
        return valider_resume(json.loads(chemin.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, ResumeRefuse):
        return None


def main(argv: list[str] | None = None) -> None:
    args = list(argv if argv is not None else sys.argv[1:])
    if args:
        raise SystemExit("usage : python -m labo.agents.resumeur")
    resume = resumer()
    from labo.console_utf8 import print_json, print_ligne

    print_json(resume)
    print_ligne(
        "ecrit : labo/sorties/resume.json - "
        "relancer `python -m labo.sorties.ecrire` pour agents.json. "
        "Pas d'autopilote merge."
    )


if __name__ == "__main__":
    main()
