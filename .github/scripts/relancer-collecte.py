#!/usr/bin/env python3
"""Dispatch donnees.yml pendant la seance or, s'il n'y a pas deja un run actif.

Meme mecanisme que relancer-veille.py (tache Windows, `gh`, keyring). Le cron
GitHub de donnees.yml reste le filet. Auth via `gh` : aucun token dans ce fichier.
Hors seance (week-end, pause NY, ferie) : pas de dispatch.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

WORKFLOW = "donnees.yml"
RACINE = Path(__file__).resolve().parents[2]


def _veille():
    chemin = Path(__file__).resolve().parent / "relancer-veille.py"
    spec = importlib.util.spec_from_file_location("relancer_veille", chemin)
    if spec is None or spec.loader is None:
        raise RuntimeError("relancer-veille.py introuvable")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


VEILLE = _veille()


def _assurer_labo() -> None:
    racine = str(RACINE)
    if racine not in sys.path:
        sys.path.insert(0, racine)


def seance_or_ouverte(moment: datetime | None = None) -> bool:
    """True si la minute UTC est une minute de cotation selon le calendrier or."""
    _assurer_labo()
    from labo.donnees.calendrier import minute_ouverte

    now = moment or datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    return bool(minute_ouverte(now))


def doit_dispatcher_collecte(runs: list, moment: datetime | None = None) -> bool:
    if not seance_or_ouverte(moment):
        return False
    return VEILLE.doit_dispatcher(runs)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    dry_run = "--dry-run" in args
    repo = os.environ.get("GITHUB_REPOSITORY") or VEILLE.REPO_DEFAUT

    try:
        ouverte = seance_or_ouverte()
    except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"calendrier indisponible ({exc}) : pas de dispatch", file=sys.stderr)
        return 1

    if not ouverte:
        print("dispatch inutile, seance or fermee")
        return 0

    try:
        runs = VEILLE.lister_runs(repo, WORKFLOW)
    except (RuntimeError, FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError, OSError) as exc:
        print(f"liste des runs indisponible ({exc}) : pas de dispatch", file=sys.stderr)
        return 1

    if not VEILLE.doit_dispatcher(runs):
        ids = ", ".join(
            str(r.get("databaseId") or r.get("id") or "?") for r in VEILLE.runs_actifs(runs)
        )
        print(f"dispatch inutile, deja en file ou en cours ({ids})")
        return 0

    if dry_run:
        print("dry-run : dispatch donnees.yml serait demande")
        return 0

    try:
        VEILLE.dispatcher(repo, WORKFLOW)
    except (RuntimeError, FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        print(f"dispatch refuse ({exc})", file=sys.stderr)
        return 1

    print("dispatch donnees.yml demande")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
