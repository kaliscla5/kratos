#!/usr/bin/env python3
"""Dispatch veille-robot.yml s'il n'y a pas déjà un run en file ou en cours.

Planificateur hors GitHub (tâche Windows toutes les 15 min). Le cron GitHub
reste le filet. Auth via `gh` (keyring Windows) : aucun token dans ce fichier.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

ACTIFS = {"queued", "in_progress", "pending", "waiting", "requested"}
REPO_DEFAUT = "kaliscla5/kratos"
WORKFLOW = "veille-robot.yml"
REF = "main"


def _env_gh() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("GH_CONFIG_DIR", None)
    env["GH_PROMPT_DISABLED"] = "1"
    env["GH_NO_UPDATE_NOTIFIER"] = "1"
    return env


def _gh_bin() -> str:
    trouve = shutil.which("gh")
    if trouve:
        return trouve
    local = os.environ.get("LOCALAPPDATA") or ""
    candidats = [
        os.path.join(
            local,
            "Microsoft",
            "WinGet",
            "Packages",
            "GitHub.cli_Microsoft.Winget.Source_8wekyb3d8bbwe",
            "bin",
            "gh.exe",
        ),
        r"C:\Program Files\GitHub CLI\gh.exe",
    ]
    for chemin in candidats:
        if chemin and os.path.isfile(chemin):
            return chemin
    raise FileNotFoundError("gh introuvable dans le PATH")


def _gh(args: list[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [_gh_bin(), *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=_env_gh(),
    )


def _statut(run: dict) -> str:
    return str(run.get("status") or "").strip().lower()


def runs_actifs(runs: list) -> list:
    return [r for r in runs if _statut(r) in ACTIFS]


def doit_dispatcher(runs: list) -> bool:
    return not runs_actifs(runs)


def lister_runs(repo: str, workflow: str = WORKFLOW) -> list:
    resultat = _gh(
        [
            "run",
            "list",
            "--repo",
            repo,
            "--workflow",
            workflow,
            "--limit",
            "20",
            "--json",
            "databaseId,status,event",
        ]
    )
    if resultat.returncode != 0:
        err = (resultat.stderr or resultat.stdout or "").strip() or f"code {resultat.returncode}"
        raise RuntimeError(f"liste des runs indisponible ({err})")
    payload = json.loads(resultat.stdout or "[]")
    if not isinstance(payload, list):
        raise RuntimeError("liste des runs illisible")
    return payload


def dispatcher(repo: str, workflow: str = WORKFLOW) -> None:
    resultat = _gh(
        [
            "workflow",
            "run",
            workflow,
            "--repo",
            repo,
            "--ref",
            REF,
        ]
    )
    if resultat.returncode != 0:
        err = (resultat.stderr or resultat.stdout or "").strip() or f"code {resultat.returncode}"
        raise RuntimeError(f"dispatch refusé ({err})")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    dry_run = "--dry-run" in args
    repo = os.environ.get("GITHUB_REPOSITORY") or REPO_DEFAUT

    try:
        runs = lister_runs(repo)
    except (RuntimeError, FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError, OSError) as exc:
        print(f"liste des runs indisponible ({exc}) : pas de dispatch", file=sys.stderr)
        return 1

    if not doit_dispatcher(runs):
        ids = ", ".join(str(r.get("databaseId") or r.get("id") or "?") for r in runs_actifs(runs))
        print(f"dispatch inutile, deja en file ou en cours ({ids})")
        return 0

    if dry_run:
        print("dry-run : dispatch veille-robot.yml serait demande")
        return 0

    try:
        dispatcher(repo)
    except (RuntimeError, FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        print(f"dispatch refuse ({exc})", file=sys.stderr)
        return 1

    print("dispatch veille-robot.yml demande")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
