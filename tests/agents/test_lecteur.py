"""Lecteur : source fournie, idées sans chiffre, refuse live/ordre."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from labo.agents.lecteur import (
    LectureRefusee,
    extraire_idees,
    lire,
    lire_lecture,
    valider_lecture,
)

MAINTENANT = datetime(2026, 12, 6, 19, 0, tzinfo=UTC)

SOURCE = """# Note

- Après une pause étroite, le sens se poursuit souvent
- Filtrer les séances calmes évite les petites pertes

Chiffres à ignorer :
- amplitude 1,5
"""


def _ecrire(chemin: Path, texte: str) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(texte, encoding="utf-8")


def test_extrait_puces_sans_chiffre():
    idees = extraire_idees(SOURCE)
    assert idees == [
        "Après une pause étroite, le sens se poursuit souvent",
        "Filtrer les séances calmes évite les petites pertes",
    ]


def test_lire_ecrit_lecture_json(tmp_path):
    source = tmp_path / "note.md"
    _ecrire(source, SOURCE)
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    lecture = lire(source, racine_depot=tmp_path, maintenant=MAINTENANT)
    assert lecture["role"] == "lecteur"
    assert lecture["ordre"] is False and lecture["live"] is False
    assert len(lecture["idees"]) == 2
    assert all(not any(ch.isdigit() for ch in idee) for idee in lecture["idees"])
    for interdit in ("resultat_usd", "prix", "pnl"):
        assert interdit not in lecture
    ecrit = json.loads((tmp_path / "labo" / "sorties" / "lecture.json").read_text(encoding="utf-8"))
    assert ecrit == lecture
    assert lire_lecture(tmp_path) == lecture


def test_refuse_live_ordre_et_chiffres():
    with pytest.raises(LectureRefusee, match="live"):
        valider_lecture({"idees": ["ok"], "live": True, "ordre": False})
    with pytest.raises(LectureRefusee, match="ordre"):
        valider_lecture({"idees": ["ok"], "live": False, "ordre": True})
    with pytest.raises(LectureRefusee, match="chiffre"):
        valider_lecture({"idees": ["perte max 10 %"], "live": False, "ordre": False})


def test_source_sans_idee_qualitative(tmp_path):
    source = tmp_path / "que-des-chiffres.md"
    _ecrire(source, "- amplitude 1,5\n- 30 trades\n")
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    with pytest.raises(LectureRefusee, match="aucune idée"):
        lire(source, racine_depot=tmp_path, maintenant=MAINTENANT)


def test_source_exemple_depot():
    racine = Path(__file__).resolve().parents[2]
    source = racine / "labo" / "agents" / "sources" / "exemple-lecteur.md"
    assert source.is_file()
    lecture = lire(source, racine_depot=racine, maintenant=MAINTENANT, ecrire=False)
    assert len(lecture["idees"]) >= 3
    assert all(not any(ch.isdigit() for ch in idee) for idee in lecture["idees"])
