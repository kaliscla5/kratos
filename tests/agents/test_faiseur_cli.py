"""Faiseur CLI (`python -m labo.agents`) : soft-skip file épuisée, échecs durs sinon."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from labo.agents.faiseur import PropositionRefusee, proposer

RACINE_DEPOT = Path(__file__).resolve().parents[2]
ANCIENNE_PROPOSITION = {
    "strategie_id": "pause-1j",
    "famille": "pause",
    "params": {"amplitude": 1.5, "pause": 3, "tenue": 3},
    "delta_grille": {"tenue": 4},
    "motif": "proposition déjà publiée",
    "motif_source": "perte max",
    "source_horodatage_passage": "2026-12-06T13:39:56+00:00",
    "horodatage": "2026-12-06T16:00:00+00:00",
    "identite_source": "abc",
    "role": "faiseur",
    "ordre": False,
    "live": False,
}


def _ecrire(chemin: Path, contenu) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")


def _proche(**kwargs):
    base = {
        "strategie_id": "pause-1j",
        "identite": "abc",
        "params": {"amplitude": 1.5, "pause": 3, "tenue": 3},
        "motif": "perte max 10,6 % > 10 % en recherche",
        "rang": "proche",
        "note": 0.9941,
        "suggestion": (
            "Variante de pause : stop plus près ou moins de trades "
            "pour tenir la perte max en recherche."
        ),
    }
    base.update(kwargs)
    return base


def _depot(tmp_path: Path, *, prochaines: list | None = None, contrat: bool = True) -> Path:
    (tmp_path / "labo" / "strategies").mkdir(parents=True)
    if contrat:
        (tmp_path / "labo" / "strategies" / "CONTRAT.md").write_text(
            "# contrat\n", encoding="utf-8"
        )
    passage = {
        "horodatage": "2026-12-06T13:39:56+00:00",
        "prochaines": prochaines if prochaines is not None else [_proche()],
        "verdicts": [],
        "labo_utile": {"prochaine_hypothese": "Variante de pause…"},
    }
    _ecrire(tmp_path / "labo" / "sorties" / "dernier_passage.json", passage)
    return tmp_path


def _file_epuisee(tmp_path: Path) -> Path:
    """Tous les crans catalogue de pause-1j déjà jugés : aucun levier inédit."""
    racine = _depot(tmp_path)
    params = {"amplitude": 1.5, "pause": 3, "tenue": 3}
    juges = [
        {"strategie_id": "pause-1j", "params": {**params, "tenue": t}, "verdict": "jetee"}
        for t in (4, 5, 6, 7, 8, 13)
    ] + [
        {"strategie_id": "pause-1j", "params": {**params, "pause": p}, "verdict": "jetee"}
        for p in (4, 5, 10, 20)
    ] + [
        {"strategie_id": "pause-1j", "params": {**params, "amplitude": a}, "verdict": "jetee"}
        for a in (1.6, 1.7, 1.8, 1.85, 1.9, 1.95, 2.0, 2.1, 2.2)
    ]
    passage = json.loads(
        (racine / "labo" / "sorties" / "dernier_passage.json").read_text(encoding="utf-8")
    )
    passage["verdicts"] = juges
    _ecrire(racine / "labo" / "sorties" / "dernier_passage.json", passage)
    return racine


def _lancer_cli(racine: Path) -> subprocess.CompletedProcess[str]:
    """Même entrée que le post-juge : `python -m labo.agents`, racine de test."""
    code = (
        "from pathlib import Path\n"
        "import runpy\n"
        "import labo.agents.faiseur as faiseur\n"
        f"faiseur.RACINE_DEPOT = Path({str(racine.resolve())!r})\n"
        "runpy.run_module('labo.agents', run_name='__main__')\n"
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=RACINE_DEPOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_file_epuisee_sort_zero_sans_fausse_proposition(tmp_path):
    racine = _file_epuisee(tmp_path)
    prop_path = racine / "labo" / "sorties" / "proposition.json"
    _ecrire(prop_path, ANCIENNE_PROPOSITION)
    avant = prop_path.read_text(encoding="utf-8")

    with pytest.raises(PropositionRefusee, match="aucun levier inédit|aucune hypothèse inédite"):
        proposer(racine)

    resultat = _lancer_cli(racine)
    assert resultat.returncode == 0, resultat.stderr
    journal = f"{resultat.stdout}\n{resultat.stderr}"
    assert "aucun levier inédit" in journal or "aucune hypothèse inédite" in journal
    assert prop_path.read_text(encoding="utf-8") == avant
    publiee = json.loads(avant)
    assert publiee["live"] is False and publiee["ordre"] is False


def test_cli_file_epuisee_sans_proposition_n_en_invente_pas(tmp_path):
    racine = _file_epuisee(tmp_path)
    prop_path = racine / "labo" / "sorties" / "proposition.json"
    assert not prop_path.exists()

    resultat = _lancer_cli(racine)
    assert resultat.returncode == 0, resultat.stderr
    assert not prop_path.exists()


def test_cli_contrat_manquant_reste_echec_dur(tmp_path):
    racine = _depot(tmp_path, contrat=False)
    resultat = _lancer_cli(racine)
    assert resultat.returncode != 0
    journal = f"{resultat.stdout}\n{resultat.stderr}"
    assert "contrat manquant" in journal
    assert not (racine / "labo" / "sorties" / "proposition.json").exists()


def test_cli_live_reste_echec_dur(tmp_path, monkeypatch):
    racine = _depot(tmp_path)

    def _refuse_live(*_args, **_kwargs):
        raise PropositionRefusee("live doit rester false")

    monkeypatch.setattr("labo.agents.faiseur.RACINE_DEPOT", racine)
    monkeypatch.setattr("labo.agents.faiseur.proposer", _refuse_live)
    from labo.agents.faiseur import main

    with pytest.raises(PropositionRefusee, match="live"):
        main()
    assert not (racine / "labo" / "sorties" / "proposition.json").exists()


def test_cli_ordre_reste_echec_dur(tmp_path, monkeypatch):
    racine = _depot(tmp_path)

    def _refuse_ordre(*_args, **_kwargs):
        raise PropositionRefusee("ordre doit rester false")

    monkeypatch.setattr("labo.agents.faiseur.RACINE_DEPOT", racine)
    monkeypatch.setattr("labo.agents.faiseur.proposer", _refuse_ordre)
    from labo.agents.faiseur import main

    with pytest.raises(PropositionRefusee, match="ordre"):
        main()
    assert not (racine / "labo" / "sorties" / "proposition.json").exists()


def test_cli_levier_inedit_ecrit_proposition(tmp_path):
    racine = _depot(tmp_path)
    resultat = _lancer_cli(racine)
    assert resultat.returncode == 0, resultat.stderr
    prop = json.loads(
        (racine / "labo" / "sorties" / "proposition.json").read_text(encoding="utf-8")
    )
    assert prop["strategie_id"] == "pause-1j"
    assert prop["delta_grille"] == {"tenue": 4}
    assert prop["live"] is False and prop["ordre"] is False
