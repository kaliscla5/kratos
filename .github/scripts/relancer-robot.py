#!/usr/bin/env python3
"""Relance robot-demo.yml seulement s'il n'y a pas déjà un run en file ou en cours.

Le cron horaire reste le filet. Un run encore marqué in_progress (celui qui
termine) est ignoré via GITHUB_RUN_ID. Aucun secret hors GITHUB_TOKEN.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

ACTIFS = {"queued", "in_progress", "pending", "waiting", "requested"}
API = "https://api.github.com"


def _get(url: str, token: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as reponse:
        return json.loads(reponse.read().decode("utf-8"))


def _autres_actifs(runs: list, moi: str) -> list:
    return [
        r for r in runs
        if str(r.get("id")) != str(moi) and r.get("status") in ACTIFS
    ]


def doit_relancer(runs: list, moi: str) -> bool:
    return not _autres_actifs(runs, moi)


def _dispatcher(repo: str, token: str) -> None:
    corps = json.dumps({"ref": "main"}).encode("utf-8")
    req = urllib.request.Request(
        f"{API}/repos/{repo}/actions/workflows/robot-demo.yml/dispatches",
        data=corps,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as reponse:
        reponse.read()


def main() -> None:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    repo = os.environ.get("GITHUB_REPOSITORY") or ""
    moi = os.environ.get("GITHUB_RUN_ID") or ""
    if not token or not repo:
        raise SystemExit("GH_TOKEN et GITHUB_REPOSITORY requis")

    try:
        payload = _get(
            f"{API}/repos/{repo}/actions/workflows/robot-demo.yml/runs?per_page=15",
            token,
        )
        runs = payload.get("workflow_runs") or []
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        print(f"liste des runs indisponible ({exc}) : relance quand même")
        runs = []

    if runs and not doit_relancer(runs, moi):
        autres = _autres_actifs(runs, moi)
        ids = ", ".join(str(r.get("id")) for r in autres)
        print(f"relance inutile, déjà en file ou en cours ({ids})")
        return

    _dispatcher(repo, token)
    print("relance demandée")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as exc:
        print(f"relance refusée : HTTP {exc.code}", file=sys.stderr)
        raise SystemExit(1) from exc
