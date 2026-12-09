"""Éclaireur : sources locales, saute le déjà vu, refuse live/ordre."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from labo.agents.eclaireur import (
    CHEMIN_VUES,
    EclaireurRefuse,
    explorer,
    lire_eclaireur,
    valider_eclaireur,
)

MAINTENANT = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)


def _ecrire(chemin: Path, texte: str) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(texte, encoding="utf-8")


def test_propose_source_inedite(tmp_path):
    src = tmp_path / "labo" / "agents" / "sources"
    _ecrire(src / "alpha.md", "# Idee calme\n\n- Une pause etroite precede souvent la suite\n")
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    rapport = explorer(racine_depot=tmp_path, maintenant=MAINTENANT, environ_llm={})
    assert rapport["role"] == "eclaireur"
    assert rapport["ordre"] is False and rapport["live"] is False
    assert len(rapport["nouvelles"]) == 1
    assert rapport["nouvelles"][0]["chemin"].endswith("alpha.md")
    assert all(not any(ch.isdigit() for ch in n["titre"]) for n in rapport["nouvelles"])
    assert rapport["llm"]["etat"] == "skip"
    assert rapport["llm"]["resume"] is None
    ecrit = json.loads((tmp_path / "labo" / "sorties" / "eclaireur.json").read_text(encoding="utf-8"))
    assert ecrit == rapport
    assert lire_eclaireur(tmp_path) == rapport
    vues = json.loads((tmp_path / CHEMIN_VUES).read_text(encoding="utf-8"))
    assert len(vues) == 1


def test_saute_deja_vu(tmp_path):
    src = tmp_path / "labo" / "agents" / "sources"
    _ecrire(src / "alpha.md", "# Idee calme\n\n- Une pause etroite precede souvent la suite\n")
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    premier = explorer(racine_depot=tmp_path, maintenant=MAINTENANT, environ_llm={})
    assert premier["nouvelles"]
    second = explorer(racine_depot=tmp_path, maintenant=MAINTENANT, environ_llm={})
    assert second["nouvelles"] == []
    assert any(s.endswith("alpha.md") for s in second["sautees"])
    # Pas de fausse synthèse quand il n'y a rien de neuf.
    assert second["llm"]["etat"] == "skip"
    assert second["llm"]["resume"] is None


def test_refuse_live_ordre():
    with pytest.raises(EclaireurRefuse, match="live"):
        valider_eclaireur({"nouvelles": [], "sautees": [], "live": True, "ordre": False})
    with pytest.raises(EclaireurRefuse, match="ordre"):
        valider_eclaireur({"nouvelles": [], "sautees": [], "live": False, "ordre": True})


def test_refuse_titre_chiffre():
    with pytest.raises(EclaireurRefuse, match="chiffre"):
        valider_eclaireur({
            "nouvelles": [{
                "chemin": "x.md",
                "titre": "amplitude 1,5",
                "empreinte": "a" * 32,
            }],
            "sautees": [],
            "live": False,
            "ordre": False,
        })


def test_dossier_sources_depot():
    racine = Path(__file__).resolve().parents[2]
    dossier = racine / "labo" / "agents" / "sources"
    assert dossier.is_dir()
    assert any(dossier.glob("*.md"))


def test_fichier_numerote_ne_casse_pas_le_scan(tmp_path):
    """Un stem avec chiffre (note-2) ne doit pas faire échouer explorer()."""
    src = tmp_path / "labo" / "agents" / "sources"
    # Pas de titre / puce sans chiffre → fallback stem « note 2 »
    _ecrire(src / "note-2.md", "Texte sans puce qualitative.\n")
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    rapport = explorer(racine_depot=tmp_path, maintenant=MAINTENANT, environ_llm={})
    assert len(rapport["nouvelles"]) == 1
    assert rapport["nouvelles"][0]["chemin"].endswith("note-2.md")
    assert not any(ch.isdigit() for ch in rapport["nouvelles"][0]["titre"])
