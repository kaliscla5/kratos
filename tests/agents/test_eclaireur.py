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
    rapport = explorer(racine_depot=tmp_path, maintenant=MAINTENANT)
    assert rapport["role"] == "eclaireur"
    assert rapport["ordre"] is False and rapport["live"] is False
    assert len(rapport["nouvelles"]) == 1
    assert rapport["nouvelles"][0]["chemin"].endswith("alpha.md")
    assert all(not any(ch.isdigit() for ch in n["titre"]) for n in rapport["nouvelles"])
    ecrit = json.loads((tmp_path / "labo" / "sorties" / "eclaireur.json").read_text(encoding="utf-8"))
    assert ecrit == rapport
    assert lire_eclaireur(tmp_path) == rapport
    vues = json.loads((tmp_path / CHEMIN_VUES).read_text(encoding="utf-8"))
    assert len(vues) == 1


def test_saute_deja_vu(tmp_path):
    src = tmp_path / "labo" / "agents" / "sources"
    _ecrire(src / "alpha.md", "# Idee calme\n\n- Une pause etroite precede souvent la suite\n")
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    premier = explorer(racine_depot=tmp_path, maintenant=MAINTENANT)
    assert premier["nouvelles"]
    second = explorer(racine_depot=tmp_path, maintenant=MAINTENANT)
    assert second["nouvelles"] == []
    assert any(s.endswith("alpha.md") for s in second["sautees"])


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


def test_fichier_numerote_n_empeche_pas_les_autres(tmp_path):
    """Un « 1-truc.md » ne doit pas empêcher de lire les autres sources."""
    src = tmp_path / "labo" / "agents" / "sources"
    # Stem avec chiffre, pas de titre/puce sans chiffre → fallback assaini
    _ecrire(src / "1-truc.md", "Texte sans puce qualitative.\n")
    _ecrire(
        src / "bonne.md",
        "# Idee nette\n\n- Une pause etroite precede souvent la suite\n",
    )
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    rapport = explorer(racine_depot=tmp_path, maintenant=MAINTENANT)
    chemins = [n["chemin"] for n in rapport["nouvelles"]]
    assert any(c.endswith("bonne.md") for c in chemins)
    # Le numéroté est soit proposé (titre sans chiffre), soit ignoré — jamais un raise global
    assert any(c.endswith("1-truc.md") for c in chemins) or any(
        i["chemin"].endswith("1-truc.md") for i in rapport.get("ignorees") or []
    )
    assert all(not any(ch.isdigit() for ch in n["titre"]) for n in rapport["nouvelles"])
