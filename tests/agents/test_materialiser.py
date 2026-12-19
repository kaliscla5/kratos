"""Matérialiser : proposition → Pause un point, soft-skip, live off, batch."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from labo.agents.faiseur import valider_proposition
from labo.agents.materialiser import (
    ENV_PAUSE_MATERIALISER,
    _nom_variante,
    materialiser,
    materialiser_batch,
    materialiser_en_pause,
    preparer,
)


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
        delta_grille={"tenue": 20},
    )
    racine = _depot(tmp_path, prop)
    rapport = materialiser(
        racine, ecrire=True, proposition=prop, maintenant=datetime(2026, 12, 10, tzinfo=UTC)
    )
    assert rapport["etat"] == "ecrit"
    assert rapport["strategie_id"] == "pausegaintenue20-1j"
    assert rapport["grille"] == {"amplitude": [1.8], "pause": [3], "tenue": [20]}
    assert rapport["live"] is False and rapport["ordre"] is False
    chemin = racine / rapport["chemin"]
    assert chemin.is_file()
    texte = chemin.read_text(encoding="utf-8")
    assert "tenue\": [20]" in texte
    assert "class Pausegaintenue20(Pause)" in texte
    assert "idee =" in texte


def test_soft_skip_si_fichier_present(tmp_path):
    # Combo inédite vs catalogue (évite skip params déjà là / tenue déjà materialisée).
    prop = _proche_prop(
        params={"amplitude": 1.8, "pause": 3, "tenue": 5},
        delta_grille={"tenue": 20},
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
        "delta_grille": {"objectif_r": 2.75},
        "motif": "test levier objectif",
        "ordre": False,
        "live": False,
    }
    prop = valider_proposition(brut)
    racine = _depot(tmp_path, prop)
    rapport = materialiser(racine, ecrire=True, proposition=prop)
    assert rapport["etat"] == "ecrit", rapport.get("motif")
    assert rapport["strategie_id"] == "londresobjectifr2p75-15min"
    assert rapport["parent"] == "Londres"
    assert rapport["live"] is False
    texte = (racine / rapport["chemin"]).read_text(encoding="utf-8")
    assert "from labo.strategies.londres import Londres" in texte
    assert "class Londresobjectifr2p75(Londres)" in texte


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


def _passage_prochaines(tmp_path: Path, prochaines: list[dict]) -> Path:
    racine = _depot(tmp_path)
    passage = {
        "horodatage": "2026-12-11T10:00:00+00:00",
        "prochaines": prochaines,
        "verdicts": [],
    }
    chemin = racine / "labo" / "sorties" / "dernier_passage.json"
    chemin.write_text(json.dumps(passage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (racine / "labo" / "sorties" / "registre" / "verdicts.json").write_text(
        "[]\n", encoding="utf-8"
    )
    return racine


def test_batch_multi_famille_ecrit_plusieurs(tmp_path):
    """N prochaines → jusqu'à N fichiers, racines distinctes, live off."""
    prochaines = [
        {
            "strategie_id": "pausegain-1j",
            "identite": "a",
            "params": {"amplitude": 1.8, "pause": 3, "tenue": 5},
            "motif": "perte max 12 % > 9 % en recherche",
            "suggestion": (
                "Variante de pausegain : stop plus près ou moins de trades "
                "pour tenir la perte max en recherche."
            ),
        },
        {
            "strategie_id": "barre-1j",
            "identite": "b",
            "params": {"fenetre": 20, "tenue": 5},
            "motif": "recherche en perte",
            "suggestion": "Variante de barre : resserrer les entrées ou le risque",
        },
        {
            "strategie_id": "pullback-15min",
            "identite": "c",
            "params": {
                "ema_lente": 200,
                "ema_rapide": 50,
                "ema_pullback": 21,
                "atr": 14,
                "swing": 5,
                "buffer_atr": 0.5,
                "cap_atr": 2.0,
                "objectif_r": 2.0,
            },
            "motif": "perte max 11 % > 9 % en recherche",
            "suggestion": (
                "Variante de pullback : stop plus près ou moins de trades "
                "pour tenir la perte max en recherche."
            ),
        },
    ]
    racine = _passage_prochaines(tmp_path, prochaines)
    rapport = materialiser_batch(
        racine,
        limite=3,
        ecrire=True,
        maintenant=datetime(2026, 12, 11, 12, 0, tzinfo=UTC),
    )
    assert rapport["batch"] is True
    assert rapport["live"] is False and rapport["ordre"] is False
    assert rapport["etat"] == "ecrit"
    assert rapport["ecrits"] == 3
    assert len(rapport["chemins"]) == 3
    racines = {item["racine"] for item in rapport["items"]}
    assert "pause" in racines
    assert "barre" in racines
    assert "pullback" in racines
    assert "londres" not in racines
    assert "tjr" not in racines
    for chemin in rapport["chemins"]:
        assert (racine / chemin).is_file()


def test_batch_anti_doublon_ne_reecrit_pas(tmp_path):
    prochaines = [
        {
            "strategie_id": "barre-1j",
            "identite": "b",
            "params": {"fenetre": 20, "tenue": 5},
            "motif": "recherche en perte",
            "suggestion": "Variante de barre : resserrer les entrées ou le risque",
        },
    ]
    racine = _passage_prochaines(tmp_path, prochaines)
    premier = materialiser_batch(racine, limite=1, ecrire=True)
    assert premier["ecrits"] == 1
    second = materialiser_batch(racine, limite=1, ecrire=True)
    # Même cran déjà fichier / deja → soft-skip ou autre cran ; pas de doublon chemin.
    chemins_1 = set(premier["chemins"])
    chemins_2 = set(second.get("chemins") or [])
    assert chemins_1.isdisjoint(chemins_2)


def test_batch_limite_respectee(tmp_path):
    prochaines = [
        {
            "strategie_id": "barre-1j",
            "identite": f"id{i}",
            "params": {"fenetre": 20, "tenue": 3 + i},
            "motif": "recherche en perte",
            "suggestion": "Variante de barre : resserrer les entrées ou le risque",
        }
        for i in range(6)
    ]
    racine = _passage_prochaines(tmp_path, prochaines)
    rapport = materialiser_batch(racine, limite=2, ecrire=True)
    assert rapport["ecrits"] <= 2
    assert rapport["limite"] == 2


def test_materialiser_en_pause_flag():
    assert materialiser_en_pause({}) is False
    assert materialiser_en_pause({ENV_PAUSE_MATERIALISER: "0"}) is False
    assert materialiser_en_pause({ENV_PAUSE_MATERIALISER: "1"}) is True
    assert materialiser_en_pause({ENV_PAUSE_MATERIALISER: "oui"}) is True
    assert materialiser_en_pause({ENV_PAUSE_MATERIALISER: "TRUE"}) is True


def test_pause_une_n_ecrit_rien(tmp_path):
    prop = _proche_prop(
        params={"amplitude": 1.8, "pause": 3, "tenue": 5},
        delta_grille={"tenue": 20},
    )
    racine = _depot(tmp_path, prop)
    rapport = materialiser(
        racine,
        ecrire=True,
        proposition=prop,
        environ={ENV_PAUSE_MATERIALISER: "1"},
        maintenant=datetime(2026, 12, 13, tzinfo=UTC),
    )
    assert rapport["etat"] == "pause"
    assert rapport["ecrit"] is False
    assert rapport["live"] is False and rapport["ordre"] is False
    assert list((racine / "labo" / "strategies").glob("*.py")) == []
    ecrit = json.loads((racine / "labo" / "sorties" / "materialisation.json").read_text(encoding="utf-8"))
    assert ecrit["etat"] == "pause"


def test_pause_batch_coupe_spam_juge(tmp_path):
    prochaines = [
        {
            "strategie_id": "pausegain-1j",
            "identite": "a",
            "params": {"amplitude": 1.8, "pause": 3, "tenue": 5},
            "motif": "perte max 12 % > 9 % en recherche",
            "suggestion": (
                "Variante de pausegain : stop plus près ou moins de trades "
                "pour tenir la perte max en recherche."
            ),
        },
    ]
    racine = _passage_prochaines(tmp_path, prochaines)
    rapport = materialiser_batch(
        racine,
        limite=8,
        ecrire=True,
        environ={ENV_PAUSE_MATERIALISER: "1"},
        maintenant=datetime(2026, 12, 13, 1, 0, tzinfo=UTC),
    )
    assert rapport["etat"] == "pause"
    assert rapport["ecrits"] == 0
    assert rapport["chemins"] == []
    assert rapport["batch"] is True
    assert "spam juge" in rapport["motif"]
    assert list((racine / "labo" / "strategies").glob("*.py")) == []


def test_preparer_refuse_param_non_entier():
    brut = {
        "strategie_id": "tjr-15min",
        "famille": "tjr",
        "params": {
            "swing": 8,
            "mss_barres": 8,
            "objectif_r": 2.0,
            "breakeven_r": 1.0,
            "heure_sortie": 22,
        },
        "delta_grille": {"swing": 6.5},
        "motif": "test mi-palier",
        "ordre": False,
        "live": False,
    }
    rapport = preparer(proposition=valider_proposition(brut))
    assert rapport["etat"] == "skip"
    assert "non entier" in rapport["motif"]
    assert rapport["live"] is False


def test_batch_saute_londres_et_sweep(tmp_path):
    prochaines = [
        {
            "strategie_id": "londres-15min",
            "identite": "l",
            "params": {"ema": 200, "objectif_r": 1.5, "heure_sortie": 22},
            "motif": "recherche en perte",
            "suggestion": "Variante de londres : resserrer les entrées",
        },
        {
            "strategie_id": "sweep-1h",
            "identite": "s",
            "params": {
                "impulsion": 2.0,
                "corps_ref": 20,
                "haut_ref": 20,
                "objectif_r_max": 3.0,
                "breakeven_r": 1.0,
            },
            "motif": "recherche en perte",
            "suggestion": "Variante de sweep : resserrer les entrées",
        },
        {
            "strategie_id": "barre-1j",
            "identite": "b",
            "params": {"fenetre": 20, "tenue": 5},
            "motif": "recherche en perte",
            "suggestion": "Variante de barre : resserrer les entrées ou le risque",
        },
    ]
    racine = _passage_prochaines(tmp_path, prochaines)
    rapport = materialiser_batch(racine, limite=4, ecrire=True)
    racines = {item.get("racine") for item in rapport.get("items") or []}
    assert "londres" not in racines
    assert "sweep" not in racines
    assert rapport["live"] is False
