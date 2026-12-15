"""Multi-paper : official gelé + shadows isolées."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from labo.papier import carnets as carnets_mod
from labo.papier.carnets import (
    assurer_tous,
    charger_papers,
    comparer_shadows,
    suivre_tous,
)
from labo.papier.champion import GEL_BASCULE, evaluer_swap


def _papers(tmp_path: Path) -> Path:
    papier = tmp_path / "labo" / "papier"
    papier.mkdir(parents=True)
    cfg = {
        "live": False,
        "ordre_reel": False,
        "official_id": "official",
        "carnets": [
            {
                "id": "official",
                "role": "official",
                "strategie_id": "pausegain-1j",
                "params": {"pause": 4, "amplitude": 1.7, "tenue": 6},
                "journal": "journal.json",
                "gel_bascule": True,
            },
            {
                "id": "shadow-2255",
                "role": "shadow",
                "strategie_id": "pausegain-1j",
                "params": {"amplitude": 2.2, "pause": 5, "tenue": 5},
                "journal": "carnets/shadow-2255.json",
                "score_juge": 1059.0,
            },
        ],
    }
    (papier / "papers.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (papier / "journal.json").write_text(
        json.dumps(
            {
                "etat": "ouvert",
                "strategie_id": "pausegain-1j",
                "params": {"pause": 4, "amplitude": 1.7, "tenue": 6},
                "ouvert_le": "2026-12-02",
                "mode": "papier",
                "live": False,
                "ordre_reel": False,
                "compte_usd": 10_000,
                "risque_par_trade": 0.01,
                "lignes": [
                    {
                        "evenement": "sortie",
                        "resultat_usd": 100.0,
                        "unite": "1j",
                    }
                ],
                "position": None,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return papier


def test_charger_papers_et_assurer_seed(tmp_path):
    _papers(tmp_path)
    chemins = assurer_tous(tmp_path)
    assert len(chemins) == 2
    shadow = tmp_path / "labo" / "papier" / "carnets" / "shadow-2255.json"
    assert shadow.is_file()
    data = json.loads(shadow.read_text(encoding="utf-8"))
    assert data["etat"] == "ouvert"
    assert data["role"] == "shadow"
    assert data["live"] is False
    assert data["ordre_reel"] is False
    assert data["params"]["amplitude"] == 2.2
    assert data["ouvert_le"] == "2026-12-02"
    assert data["lignes"] == []


def test_assurer_ne_reecrit_pas_shadow_existant(tmp_path):
    _papers(tmp_path)
    assurer_tous(tmp_path)
    shadow = tmp_path / "labo" / "papier" / "carnets" / "shadow-2255.json"
    avant = json.loads(shadow.read_text(encoding="utf-8"))
    avant["lignes"] = [{"evenement": "sortie", "resultat_usd": 42.0}]
    shadow.write_text(json.dumps(avant), encoding="utf-8")
    assurer_tous(tmp_path)
    apres = json.loads(shadow.read_text(encoding="utf-8"))
    assert apres["lignes"][0]["resultat_usd"] == 42.0


def test_comparer_shadows_delta_vs_official(tmp_path):
    _papers(tmp_path)
    assurer_tous(tmp_path)
    shadow = tmp_path / "labo" / "papier" / "carnets" / "shadow-2255.json"
    data = json.loads(shadow.read_text(encoding="utf-8"))
    data["lignes"] = [{"evenement": "sortie", "resultat_usd": 250.0}]
    shadow.write_text(json.dumps(data), encoding="utf-8")
    cmp = comparer_shadows(tmp_path)
    assert cmp["preuve_stats_auto"] is False
    assert cmp["official"]["resultat_net_usd"] == 100.0
    assert cmp["shadows"][0]["resultat_net_usd"] == 250.0
    assert cmp["shadows"][0]["delta_vs_official_usd"] == 150.0


def test_suivre_tous_isole_les_journaux(tmp_path, monkeypatch):
    _papers(tmp_path)
    appels = []

    def faux_suivre(*, racine=None, maintenant=None, journal_chemin=None, prix_mark=None):
        appels.append(Path(journal_chemin).name)
        return {
            "etat": "a_jour",
            "lignes_ajoutees": 0,
            "unite": "1j",
            "position": None,
            "motif": "mock",
        }

    monkeypatch.setattr(carnets_mod, "suivre", faux_suivre)
    out = suivre_tous(racine=tmp_path, maintenant=datetime(2026, 12, 15, tzinfo=UTC))
    assert out["etat"] == "multi"
    assert out["live"] is False
    assert out["nombre_carnets"] == 2
    assert appels == ["journal.json", "shadow-2255.json"]
    assert out["official"]["id"] == "official"


def test_gel_toujours_bloque_swap_vers_shadow_params():
    """GEL_BASCULE reste True : swap official → 2.2/5/5 toujours refusé sans preuve_stats."""
    assert GEL_BASCULE is True
    out = evaluer_swap(
        "pausegain-1j",
        {"amplitude": 2.2, "pause": 5, "tenue": 5},
        [],
        {"version": 5, "perte_max_pct": 9, "hasard_max": 0.15, "trades_min": 40},
        journal={
            "etat": "ouvert",
            "strategie_id": "pausegain-1j",
            "params": {"pause": 4, "amplitude": 1.7, "tenue": 6},
        },
    )
    assert out["autorise"] is False
    assert out["gel_bascule"] is True


def test_papers_repo_seed_officiel_et_shadows():
    """Seed dépôt : official 4/1.7/6 + au moins shadow 2.2/5/5."""
    racine = Path(__file__).resolve().parents[2]
    papers = charger_papers(racine)
    assert papers.get("live") is False
    ids = {c["id"] for c in papers["carnets"]}
    assert "official" in ids
    assert "shadow-2255" in ids
    off = next(c for c in papers["carnets"] if c["id"] == "official")
    assert off["params"] == {"pause": 4, "amplitude": 1.7, "tenue": 6}
    sh = next(c for c in papers["carnets"] if c["id"] == "shadow-2255")
    assert sh["params"]["amplitude"] == 2.2
    assert sh["params"]["pause"] == 5
    assert sh["params"]["tenue"] == 5
    shadow_path = racine / "labo" / "papier" / "carnets" / "shadow-2255.json"
    assert shadow_path.is_file()
    data = json.loads(shadow_path.read_text(encoding="utf-8"))
    assert data["live"] is False and data["ordre_reel"] is False
