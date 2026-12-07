"""Résumeur : lecture + contrat → idées sans chiffre, refuse live/ordre."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from labo.agents.resumeur import (
    ResumeRefuse,
    lire_resume,
    resumer,
    synthetiser,
    valider_resume,
)

MAINTENANT = datetime(2026, 12, 7, 20, 0, tzinfo=UTC)

CONTRAT = """# Contrat

## Règles

- Pas de look-ahead sur les bougies futures
- Grille honnête avant le juge
- amplitude 1,5 est un chiffre à ignorer
"""

LECTURE = {
    "role": "lecteur",
    "source": "note.md",
    "idees": [
        "Après une pause étroite, le sens se poursuit souvent",
        "Filtrer les séances calmes évite les petites pertes",
    ],
    "motif": "extrait",
    "horodatage": "2026-12-07T12:00:00+00:00",
    "ordre": False,
    "live": False,
}


def _ecrire(chemin: Path, texte: str) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(texte, encoding="utf-8")


def test_synthetise_lecture_puis_contrat():
    idees = synthetiser(LECTURE["idees"], CONTRAT, limite=5)
    assert idees[0] == "Après une pause étroite, le sens se poursuit souvent"
    assert "Filtrer les séances calmes évite les petites pertes" in idees
    assert any("look-ahead" in i or "bougies" in i for i in idees)
    assert all(not any(ch.isdigit() for ch in i) for i in idees)


def test_resumer_ecrit_resume_json(tmp_path):
    sorties = tmp_path / "labo" / "sorties"
    sorties.mkdir(parents=True)
    (sorties / "lecture.json").write_text(
        json.dumps(LECTURE, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    _ecrire(tmp_path / "labo" / "strategies" / "CONTRAT.md", CONTRAT)
    resume = resumer(racine_depot=tmp_path, maintenant=MAINTENANT)
    assert resume["role"] == "resumeur"
    assert resume["ordre"] is False and resume["live"] is False
    assert len(resume["idees"]) >= 2
    assert all(not any(ch.isdigit() for ch in idee) for idee in resume["idees"])
    for interdit in ("resultat_usd", "prix", "pnl", "trades"):
        assert interdit not in resume
    ecrit = json.loads((sorties / "resume.json").read_text(encoding="utf-8"))
    assert ecrit == resume
    assert lire_resume(tmp_path) == resume


def test_refuse_sans_lecture(tmp_path):
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    _ecrire(tmp_path / "labo" / "strategies" / "CONTRAT.md", CONTRAT)
    with pytest.raises(ResumeRefuse, match="lecture"):
        resumer(racine_depot=tmp_path, maintenant=MAINTENANT)


def test_refuse_live_ordre_et_chiffres():
    with pytest.raises(ResumeRefuse, match="live"):
        valider_resume({"idees": ["ok"], "live": True, "ordre": False})
    with pytest.raises(ResumeRefuse, match="ordre"):
        valider_resume({"idees": ["ok"], "live": False, "ordre": True})
    with pytest.raises(ResumeRefuse, match="chiffre"):
        valider_resume({"idees": ["perte max 10 %"], "live": False, "ordre": False})


def test_depot_avec_lecture_existante():
    racine = Path(__file__).resolve().parents[2]
    lecture = racine / "labo" / "sorties" / "lecture.json"
    contrat = racine / "labo" / "strategies" / "CONTRAT.md"
    if not lecture.is_file():
        pytest.skip("lecture.json absente sur ce checkout")
    assert contrat.is_file()
    resume = resumer(racine_depot=racine, maintenant=MAINTENANT, ecrire=False)
    assert resume["role"] == "resumeur"
    assert len(resume["idees"]) >= 3
    assert all(not any(ch.isdigit() for ch in idee) for idee in resume["idees"])
