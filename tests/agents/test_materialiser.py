"""Matérialiser : proposition → Pause un point, soft-skip, live off."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from labo.agents.faiseur import valider_proposition
from labo.agents.materialiser import _nom_variante, materialiser, preparer


def _proche_prop(**over) -> dict:
    base = {
        "strategie_id": "pausegain-1j",
        "famille": "pausegain",
        "params": {"amplitude": 1.8, "pause": 3, "tenue": 5},
        "delta_grille": {"tenue": 3},
        "motif": "test levier tenue",
        "ordre": False,
        "live": False,
    }
    base.update(over)
    return valider_proposition(base)


def _depot(tmp_path: Path, prop: dict | None = None) -> Path:
    (tmp_path / "labo" / "strategies").mkdir(parents=True)
    (tmp_path / "labo" / "sorties" / "registre").mkdir(parents=True)
    # CONTRAT minimal pour faiseur si besoin
    (tmp_path / "labo" / "strategies" / "CONTRAT.md").write_text("# c\n", encoding="utf-8")
    # Stub pause.py importable via materialiser generated files — on pointe
    # le catalogue réel du dépôt pour les soft-skips params déjà là.
    if prop is not None:
        chemin = tmp_path / "labo" / "sorties" / "proposition.json"
        chemin.write_text(json.dumps(prop, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return tmp_path


def test_nom_variante_tenue():
    assert _nom_variante("pausegain-1j", {"tenue": 3}) == "pausegaintenue3"
    assert _nom_variante("pause-1j", {"amplitude": 1.25}) == "pauseamplitude1p25"


def test_materialise_ecrit_grille_un_point(tmp_path):
    # Combo inédite vs catalogue réel (évite soft-skip params déjà là).
    prop = _proche_prop(
        params={"amplitude": 1.8, "pause": 3, "tenue": 5},
        delta_grille={"tenue": 13},
    )
    racine = _depot(tmp_path, prop)
    rapport = materialiser(
        racine, ecrire=True, proposition=prop, maintenant=datetime(2026, 12, 10, tzinfo=UTC)
    )
    assert rapport["etat"] == "ecrit"
    assert rapport["strategie_id"] == "pausegaintenue13-1j"
    assert rapport["grille"] == {"amplitude": [1.8], "pause": [3], "tenue": [13]}
    assert rapport["live"] is False and rapport["ordre"] is False
    chemin = racine / rapport["chemin"]
    assert chemin.is_file()
    texte = chemin.read_text(encoding="utf-8")
    assert "tenue\": [13]" in texte
    assert "class Pausegaintenue13(Pause)" in texte
    assert "idee =" in texte


def test_soft_skip_si_fichier_present(tmp_path):
    # Combo inédite vs catalogue (évite skip params déjà là / tenue=8 déjà materialisée).
    prop = _proche_prop(
        params={"amplitude": 1.8, "pause": 3, "tenue": 5},
        delta_grille={"tenue": 13},
    )
    racine = _depot(tmp_path, prop)
    premier = materialiser(racine, ecrire=True, proposition=prop)
    assert premier["etat"] == "ecrit", premier.get("motif")
    second = materialiser(racine, ecrire=True, proposition=prop)
    assert second["etat"] == "skip"
    assert "déjà" in second["motif"]


def test_materialise_londres_multi_famille(tmp_path):
    brut = {
        "strategie_id": "londres-15min",
        "famille": "londres",
        "params": {"ema": 200, "objectif_r": 1.5, "heure_sortie": 22},
        "delta_grille": {"objectif_r": 2.5},
        "motif": "test levier objectif",
        "ordre": False,
        "live": False,
    }
    prop = valider_proposition(brut)
    racine = _depot(tmp_path, prop)
    rapport = materialiser(racine, ecrire=True, proposition=prop)
    assert rapport["etat"] == "ecrit"
    assert rapport["strategie_id"] == "londresobjectifr2p5-15min"
    assert rapport["parent"] == "Londres"
    assert rapport["live"] is False
    texte = (racine / rapport["chemin"]).read_text(encoding="utf-8")
    assert "from labo.strategies.londres import Londres" in texte
    assert "class Londresobjectifr2p5(Londres)" in texte


def test_soft_skip_famille_inconnue():
    brut = {
        "strategie_id": "inconnue-15min",
        "famille": "inconnue",
        "params": {"a": 1},
        "delta_grille": {"a": 2},
        "motif": "x",
        "ordre": False,
        "live": False,
    }
    rapport = preparer(proposition=valider_proposition(brut))
    assert rapport["etat"] == "skip"
    assert "non supportée" in rapport["motif"]


def test_soft_skip_params_catalogue():
    # pausegaincran déjà {3, 1.8, 4}
    prop = _proche_prop(
        params={"amplitude": 1.8, "pause": 3, "tenue": 5},
        delta_grille={"tenue": 4},
    )
    rapport = preparer(proposition=prop)
    assert rapport["etat"] == "skip"
    assert "catalogue" in rapport["motif"]


def test_refuse_live():
    from labo.agents.faiseur import PropositionRefusee

    with pytest.raises(PropositionRefusee, match="live"):
        valider_proposition({
            "strategie_id": "pausegain-1j",
            "params": {"amplitude": 1.8, "pause": 3, "tenue": 5},
            "delta_grille": {"tenue": 3},
            "ordre": False,
            "live": True,
        })
