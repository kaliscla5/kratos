"""Publication agents : ne pas réécrire les JSON du battement robot."""

import os
import subprocess
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
PUBLIER = RACINE / ".github" / "scripts" / "publier.sh"
AGENTS_YML = RACINE / ".github" / "workflows" / "agents.yml"

JSON_BATTEMENT = (
    "apercu",
    "recherche",
    "cartes",
    "strategies",
    "banque",
    "couts",
    "machines",
    "papier",
    "agents",
    "decisions",
    "preuve",
    "robot",
)
JSON_AGENTS_BOUCLE = (
    "labo/sorties/eclaireur.json",
    "labo/sorties/lecture.json",
    "labo/sorties/resume.json",
    "labo/sorties/proposition.json",
    "labo/sorties/materialisation.json",
)


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _identite(depot: Path) -> None:
    _git(depot, "config", "user.email", "test@kratos.local")
    _git(depot, "config", "user.name", "kratos-test")


def _ecrire(chemin: Path, texte: str) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(texte, encoding="utf-8")


def _depot_course(tmp_path: Path) -> tuple[Path, Path, Path]:
    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(seed)], check=True)
    _identite(seed)
    _git(seed, "checkout", "-q", "-b", "main")
    for nom in JSON_BATTEMENT:
        _ecrire(seed / "labo" / "sorties" / f"{nom}.json", '{"horodatage":"1","v":"seed"}\n')
    for relatif in JSON_AGENTS_BOUCLE:
        _ecrire(seed / relatif, '{"horodatage":"1","v":"seed"}\n')
    _ecrire(seed / "labo" / "agents" / "sources" / "note.md", "note\n")
    _git(seed, "add", "-A")
    _git(seed, "commit", "-q", "-m", "seed")
    _git(seed, "push", "-q", "origin", "HEAD:main")
    agents = tmp_path / "agents"
    robot = tmp_path / "robot"
    subprocess.run(["git", "clone", "-q", "-b", "main", str(remote), str(agents)], check=True)
    subprocess.run(["git", "clone", "-q", "-b", "main", str(remote), str(robot)], check=True)
    _identite(agents)
    _identite(robot)
    return remote, agents, robot


def _publier(depot: Path, message: str, regen: str, *chemins: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GITHUB_REF_NAME"] = "main"
    # Les 5 essais dorment 5+10+15+20+25 s : inutile dans le test de conflit.
    faux = depot / ".faux-bin"
    faux.mkdir(exist_ok=True)
    sleep = faux / "sleep"
    sleep.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    sleep.chmod(0o755)
    env["PATH"] = f"{faux}{os.pathsep}{env.get('PATH', '')}"
    return subprocess.run(
        ["bash", str(PUBLIER), message, regen, *chemins],
        cwd=depot,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_agents_yml_ne_publie_plus_tout_labo_sorties():
    texte = AGENTS_YML.read_text(encoding="utf-8")
    publier = texte.split("- name: Publier", 1)[1]
    for ligne in publier.splitlines():
        args = ligne.strip()
        if "publier.sh" not in args:
            continue
        assert not args.endswith(" labo/sorties")
        assert " labo/sorties " not in f" {args} "
    for relatif in JSON_AGENTS_BOUCLE:
        assert relatif in publier
    assert "labo/agents/sources" in publier
    for nom in JSON_BATTEMENT:
        assert nom in publier


def test_publication_json_agents_passe_si_battement_a_pousse(tmp_path):
    _remote, agents, robot = _depot_course(tmp_path)
    _ecrire(robot / "labo" / "sorties" / "papier.json", '{"horodatage":"2","v":"battement"}\n')
    _ecrire(robot / "labo" / "sorties" / "robot.json", '{"horodatage":"2","v":"battement"}\n')
    _git(robot, "add", "labo/sorties/papier.json", "labo/sorties/robot.json")
    _git(robot, "commit", "-q", "-m", "Battement robot démo (aucun ordre réel).")
    _git(robot, "push", "-q", "origin", "HEAD:main")

    # ecrire local réécrit les JSON dashboard, comme le job agents.
    _ecrire(agents / "labo" / "sorties" / "papier.json", '{"horodatage":"agents","v":"local"}\n')
    _ecrire(agents / "labo" / "sorties" / "eclaireur.json", '{"horodatage":"agents","v":"neuf"}\n')
    for nom in JSON_BATTEMENT:
        _git(agents, "checkout", "-q", "HEAD", "--", f"labo/sorties/{nom}.json")

    resultat = _publier(
        agents,
        "Boucle agents cron (test).",
        "",
        *JSON_AGENTS_BOUCLE,
        "labo/agents/sources",
    )
    assert resultat.returncode == 0, resultat.stdout + resultat.stderr
    assert "publié" in resultat.stdout

    _git(agents, "fetch", "-q", "origin", "main")
    eclaireur = _git(agents, "show", "origin/main:labo/sorties/eclaireur.json").stdout
    papier = _git(agents, "show", "origin/main:labo/sorties/papier.json").stdout
    robot_json = _git(agents, "show", "origin/main:labo/sorties/robot.json").stdout
    assert '"v":"neuf"' in eclaireur
    assert '"v":"battement"' in papier
    assert '"v":"battement"' in robot_json


def test_publication_dossier_sorties_entier_conflit_avec_battement(tmp_path):
    _remote, agents, robot = _depot_course(tmp_path)
    _ecrire(robot / "labo" / "sorties" / "papier.json", '{"horodatage":"2","v":"battement"}\n')
    _git(robot, "add", "labo/sorties/papier.json")
    _git(robot, "commit", "-q", "-m", "Battement robot démo (aucun ordre réel).")
    _git(robot, "push", "-q", "origin", "HEAD:main")

    _ecrire(agents / "labo" / "sorties" / "papier.json", '{"horodatage":"agents","v":"local"}\n')
    _ecrire(agents / "labo" / "sorties" / "eclaireur.json", '{"horodatage":"agents","v":"neuf"}\n')
    resultat = _publier(agents, "Boucle agents cron (test).", "", "labo/sorties")
    assert resultat.returncode != 0
    assert "publication impossible après 5 essais" in resultat.stdout
