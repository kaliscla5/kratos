"""Lecteur : lit une source fournie, sort des idées sans chiffre.

Pas de réseau. Pas de LLM. Pas d'ordre. Pas de live.
N'invente rien : extrait des puces / paragraphes de la source, refuse tout chiffre.

Usage : `python -m labo.agents.lecteur chemin/vers/source.md`
"""

from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from labo.juge.registre import _ecrire_atomique

RACINE_DEPOT = Path(__file__).resolve().parents[2]
CHEMIN_LECTURE = Path("labo") / "sorties" / "lecture.json"
MAX_IDEES = 5

# Chiffres interdits dans une idée (contrat cartes / Jesse : pas inventer de chiffre).
_CHIFFRE = re.compile(r"\d")

CHAMPS_INTERDITS = frozenset({
    "resultat_usd", "resultat_pct", "perte_max_pct", "gagnants_pct",
    "score", "sharpe", "pnl", "prix", "spread", "bid", "ask",
    "recherche", "validation", "trades",
})


class LectureRefusee(ValueError):
    """Source absente, idées chiffrées, ou live/ordre."""


def _sans_chiffre(texte: str) -> bool:
    return not _CHIFFRE.search(texte or "")


def _candidats(texte: str) -> list[str]:
    """Puces markdown d'abord, sinon paragraphes non vides."""
    lignes = []
    for brut in texte.splitlines():
        ligne = brut.strip()
        if not ligne or ligne.startswith("#"):
            continue
        if ligne.startswith(("- ", "* ", "• ")):
            lignes.append(ligne[2:].strip())
        elif ligne.startswith(("– ", "— ")):
            lignes.append(ligne[2:].strip())
    if lignes:
        return lignes
    blocs = []
    for bloc in re.split(r"\n\s*\n", texte):
        phrase = " ".join(bloc.split())
        if phrase and not phrase.startswith("#"):
            blocs.append(phrase)
    return blocs


def extraire_idees(texte: str, *, limite: int = MAX_IDEES) -> list[str]:
    """Idées qualitatives seulement — toute ligne avec un chiffre est écartée."""
    vues: list[str] = []
    for cand in _candidats(texte):
        if not _sans_chiffre(cand):
            continue
        if cand in vues:
            continue
        vues.append(cand)
        if len(vues) >= limite:
            break
    return vues


def valider_lecture(donnees: dict) -> dict:
    if not isinstance(donnees, dict):
        raise LectureRefusee("lecture : objet JSON attendu")
    interdits = sorted(CHAMPS_INTERDITS & set(donnees))
    if interdits:
        raise LectureRefusee(f"champs marché / PnL interdits : {', '.join(interdits)}")
    if donnees.get("ordre") is True:
        raise LectureRefusee("ordre doit rester false")
    if donnees.get("live") is True:
        raise LectureRefusee("live doit rester false")
    idees = donnees.get("idees")
    if not isinstance(idees, list) or not idees:
        raise LectureRefusee("au moins une idée qualitative requise")
    propres = []
    for idee in idees:
        if not isinstance(idee, str) or not idee.strip():
            raise LectureRefusee("idée vide refusée")
        if not _sans_chiffre(idee):
            raise LectureRefusee(f"idée avec chiffre refusée : {idee!r}")
        propres.append(idee.strip())
    return {
        "role": "lecteur",
        "source": donnees.get("source") or "",
        "idees": propres[:MAX_IDEES],
        "motif": donnees.get("motif") or "extrait de la source fournie, sans chiffre",
        "horodatage": donnees.get("horodatage"),
        "ordre": False,
        "live": False,
    }


def lire(
    source: Path | str,
    *,
    racine_depot: Path | None = None,
    maintenant: datetime | None = None,
    ecrire: bool = True,
) -> dict:
    """Lit `source`, écrit `labo/sorties/lecture.json`."""
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    chemin = Path(source)
    if not chemin.is_file():
        # chemin relatif au dépôt
        alt = racine / chemin
        if alt.is_file():
            chemin = alt
        else:
            raise LectureRefusee(f"source introuvable : {source}")
    texte = chemin.read_text(encoding="utf-8")
    idees = extraire_idees(texte)
    if not idees:
        raise LectureRefusee(
            "aucune idée qualitative (sans chiffre) dans la source — "
            "fournir des puces textuelles, sans prix ni métriques"
        )
    try:
        relatif = str(chemin.resolve().relative_to(racine.resolve()))
    except ValueError:
        relatif = str(chemin)
    lecture = valider_lecture({
        "source": relatif,
        "idees": idees,
        "motif": "extrait de la source fournie, sans chiffre",
        "horodatage": (maintenant or datetime.now(UTC)).astimezone(UTC).isoformat(),
        "ordre": False,
        "live": False,
    })
    if ecrire:
        _ecrire_atomique(
            racine / CHEMIN_LECTURE,
            json.dumps(lecture, ensure_ascii=False, indent=2) + "\n",
        )
    return lecture


def lire_lecture(racine_depot: Path | None = None) -> dict | None:
    racine = Path(racine_depot) if racine_depot else RACINE_DEPOT
    chemin = racine / CHEMIN_LECTURE
    if not chemin.is_file():
        return None
    try:
        return valider_lecture(json.loads(chemin.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, LectureRefusee):
        return None


def main(argv: list[str] | None = None) -> None:
    args = list(argv if argv is not None else sys.argv[1:])
    if len(args) != 1:
        raise SystemExit("usage : python -m labo.agents.lecteur <chemin-source>")
    lecture = lire(args[0])
    from labo.console_utf8 import print_json, print_ligne

    print_json(lecture)
    print_ligne(
        "ecrit : labo/sorties/lecture.json - "
        "relancer `python -m labo.sorties.ecrire` pour agents.json. "
        "Pas d'autopilote merge."
    )


if __name__ == "__main__":
    main()
