"""Faiseur minimal : une proposition, refuse live/ordre, lit prochaines."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from labo.agents.faiseur import (
    PropositionRefusee,
    construire_depuis_proche,
    proposer,
    valider_proposition,
)

MAINTENANT = datetime(2026, 12, 6, 16, 0, tzinfo=UTC)


def _ecrire(chemin: Path, contenu: dict) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")


def _depot(tmp_path: Path, *, prochaines: list | None = None) -> Path:
    (tmp_path / "labo" / "strategies").mkdir(parents=True)
    (tmp_path / "labo" / "strategies" / "CONTRAT.md").write_text("# contrat\n", encoding="utf-8")
    passage = {
        "horodatage": "2026-12-06T13:39:56+00:00",
        "prochaines": prochaines if prochaines is not None else [
            {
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
        ],
        "labo_utile": {"prochaine_hypothese": "Variante de pause…"},
    }
    _ecrire(tmp_path / "labo" / "sorties" / "dernier_passage.json", passage)
    return tmp_path


def test_proposition_unique_depuis_prochaines(tmp_path):
    racine = _depot(tmp_path)
    prop = proposer(racine, maintenant=MAINTENANT)
    assert prop["strategie_id"] == "pause-1j"
    assert prop["famille"] == "pause"
    assert prop["params"] == {"amplitude": 1.5, "pause": 3, "tenue": 3}
    assert prop["delta_grille"] == {"amplitude": 1.0}  # un seul levier
    assert prop["ordre"] is False and prop["live"] is False
    assert prop["role"] == "faiseur"
    assert "perte max" in prop["motif_source"]
    assert prop["source_horodatage_passage"] == "2026-12-06T13:39:56+00:00"
    assert prop["horodatage"] == "2026-12-06T16:00:00+00:00"
    for interdit in ("resultat_usd", "score", "recherche", "pnl", "sharpe"):
        assert interdit not in prop
    ecrit = json.loads((racine / "labo" / "sorties" / "proposition.json").read_text(encoding="utf-8"))
    assert ecrit == prop


def test_refuse_live_et_ordre():
    base = {
        "strategie_id": "pause-1j",
        "famille": "pause",
        "params": {"pause": 3},
        "delta_grille": {},
        "motif": "x",
        "ordre": False,
        "live": False,
    }
    with pytest.raises(PropositionRefusee, match="live"):
        valider_proposition({**base, "live": True})
    with pytest.raises(PropositionRefusee, match="ordre"):
        valider_proposition({**base, "ordre": True})


def test_refuse_champs_pnl_inventes():
    with pytest.raises(PropositionRefusee, match="interdits"):
        valider_proposition({
            "strategie_id": "pause-1j",
            "params": {},
            "resultat_usd": 12.3,
            "ordre": False,
            "live": False,
        })
    with pytest.raises(PropositionRefusee, match="un seul levier"):
        valider_proposition({
            "strategie_id": "pause-1j",
            "params": {"a": 1},
            "delta_grille": {"amplitude": 1.0, "tenue": 3},
            "ordre": False,
            "live": False,
        })


def test_lit_prochaines_pas_labo_utile_seul(tmp_path):
    racine = _depot(tmp_path, prochaines=[])
    with pytest.raises(PropositionRefusee, match="prochaines"):
        proposer(racine, maintenant=MAINTENANT)


def test_construire_ne_copie_pas_les_notes_marche():
    proche = {
        "strategie_id": "tjr-15min",
        "params": {"swing": 5, "objectif_r": 2.0},
        "motif": "recherche en perte",
        "suggestion": "Variante de tjr : resserrer les entrées",
        "note": 0.8,
        "resultat_usd": 999,  # présent dans le proche → ignoré
    }
    prop = construire_depuis_proche(
        proche, horodatage_passage="t", maintenant=MAINTENANT
    )
    assert "resultat_usd" not in prop
    assert prop["strategie_id"] == "tjr-15min"
    assert prop["famille"] == "tjr"
    assert len(prop["delta_grille"]) <= 1
