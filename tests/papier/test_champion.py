"""Gate swap champion papier sous V4 — une seule championne."""

from __future__ import annotations

import json
from pathlib import Path

import labo.papier.champion as champion_mod
from labo.decisions.appliquer import appliquer
from labo.papier.champion import (
    CHAMPION_DEFAUT_ID,
    CHAMPION_DEFAUT_PARAMS,
    MOTIF_GEL,
    champion_actuel,
    ecrire,
    evaluer_candidat,
    evaluer_swap,
    forcer_stdout_utf8,
    meme_grille,
    scanner,
)

BARRE_V4 = {
    "version": 4,
    "perte_max_pct": 9,
    "trades_min": 40,
    "hasard_max": 0.15,
    "resultat_min_usd": 100,
    "perte_max_pct_coffre": 9,
}


def _v(
    sid,
    params,
    *,
    verdict="confirmee",
    score=500.0,
    version=4,
    hasard="5/100",
    motif="coffre en gain",
):
    return {
        "identite": f"{sid}-{score}-{verdict}-{version}",
        "strategie_id": sid,
        "params": params,
        "barre_version": version,
        "verdict": verdict,
        "score": score,
        "part_de_hasard": hasard,
        "motif": motif,
    }


def test_meme_grille_ignore_int_vs_float():
    assert meme_grille("x-1j", {"pause": 3}, "x-1j", {"pause": 3.0})
    assert not meme_grille("x-1j", {"pause": 3}, "x-1j", {"pause": 5})


def test_champion_actuel_lit_le_journal():
    journal = {
        "etat": "ouvert",
        "strategie_id": "autre-1j",
        "params": {"pause": 1},
    }
    assert champion_actuel(journal) == ("autre-1j", {"pause": 1})
    assert champion_actuel(None)[0] == CHAMPION_DEFAUT_ID
    assert champion_actuel({"etat": "fermé"})[0] == CHAMPION_DEFAUT_ID


def test_refuse_si_pas_confirmee():
    champ = _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, verdict="jetee", score=None)
    cand = _v("rivale-1j", {"pause": 2}, verdict="retenue", score=900)
    out = evaluer_candidat(
        cand, champ, BARRE_V4,
        champion_id=CHAMPION_DEFAUT_ID, champion_params=CHAMPION_DEFAUT_PARAMS,
    )
    assert out["autorise"] is False
    assert "pas confirmée" in out["motif"]


def test_refuse_si_mauvaise_barre():
    cand = _v("rivale-1j", {"pause": 2}, version=3, score=900)
    out = evaluer_candidat(
        cand, None, BARRE_V4,
        champion_id=CHAMPION_DEFAUT_ID, champion_params=CHAMPION_DEFAUT_PARAMS,
    )
    assert out["autorise"] is False
    assert "barre" in out["motif"]


def test_refuse_confirmee_si_championne_sans_score_v4():
    # Championne jetée / sans score → aucune confirmée ne la bat (comparaison absente).
    champ = _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, verdict="jetee", score=None)
    cand = _v("rivale-1j", {"pause": 2, "amplitude": 1.0, "tenue": 4}, score=120.0)
    out = evaluer_candidat(
        cand, champ, BARRE_V4,
        champion_id=CHAMPION_DEFAUT_ID, champion_params=CHAMPION_DEFAUT_PARAMS,
    )
    assert out["autorise"] is False
    assert "sans score v4 comparable" in out["motif"]
    assert out["score_championne"] is None


def test_refuse_si_championne_sans_verdict_v4():
    cand = _v("rivale-1j", {"pause": 2}, score=900.0)
    out = evaluer_candidat(
        cand, None, BARRE_V4,
        champion_id=CHAMPION_DEFAUT_ID, champion_params=CHAMPION_DEFAUT_PARAMS,
    )
    assert out["autorise"] is False
    assert "sans score v4 comparable" in out["motif"]


def test_autorise_confirmee_meilleur_score_comparable():
    champ = _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, score=100.0)
    cand = _v("rivale-1j", {"pause": 2, "amplitude": 1.0, "tenue": 4}, score=120.0)
    out = evaluer_candidat(
        cand, champ, BARRE_V4,
        champion_id=CHAMPION_DEFAUT_ID, champion_params=CHAMPION_DEFAUT_PARAMS,
    )
    assert out["autorise"] is True
    assert out["score"] == 120.0
    assert out["score_championne"] == 100.0


def test_refuse_si_score_pas_meilleur():
    champ = _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, score=400.0)
    cand = _v("rivale-1j", {"pause": 2}, score=400.0)
    out = evaluer_candidat(
        cand, champ, BARRE_V4,
        champion_id=CHAMPION_DEFAUT_ID, champion_params=CHAMPION_DEFAUT_PARAMS,
    )
    assert out["autorise"] is False
    assert "<=" in out["motif"]
    assert "≤" not in out["motif"]


def test_scanner_une_seule_proposee(monkeypatch):
    monkeypatch.setattr(champion_mod, "GEL_BASCULE", False)
    verdicts = [
        _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, score=50.0),
        _v("faible-1j", {"a": 1}, score=100.0),
        _v("forte-1j", {"a": 2}, score=800.0),
        _v("forte-1j", {"a": 2}, score=750.0),  # même grille, score plus bas → ignoré
    ]
    scan = scanner(verdicts, BARRE_V4, journal=None)
    assert scan["live"] is False and scan["ordre_reel"] is False
    assert scan["swap_autorise"] is True
    assert scan["qui_battent"] == 2
    assert scan["proposee"]["strategie_id"] == "forte-1j"
    assert scan["proposee"]["score"] == 800.0


def test_scanner_rien_si_championne_sans_score_v4():
    verdicts = [
        _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, verdict="jetee", score=None),
        _v("forte-1j", {"a": 2}, score=800.0),
    ]
    scan = scanner(verdicts, BARRE_V4, journal=None)
    assert scan["swap_autorise"] is False
    assert scan["qui_battent"] == 0
    assert scan["proposee"] is None
    assert scan["chemin_comparable"]["score_championne_ok"] is False
    assert scan["chemin_comparable"]["confirmees_meme_barre"] == 1
    assert "≤" not in json.dumps(scan, ensure_ascii=False)


def test_print_champion_ascii_safe_sous_cp1252(tmp_path, monkeypatch, capsys):
    """Régression juge #43 : print JSON ne doit pas exiger des glyphes hors cp1252."""
    _depot(
        tmp_path,
        verdicts=[
            _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, verdict="jetee", score=None),
            _v("rivale-1j", {"pause": 2}, score=250.0),
        ],
    )
    monkeypatch.setattr(champion_mod, "RACINE", tmp_path)
    forcer_stdout_utf8()
    resume = ecrire(tmp_path)
    brut = json.dumps(resume, ensure_ascii=True, indent=2)
    # Encodable en cp1252 (console Windows Actions).
    brut.encode("cp1252")
    assert "chemin_comparable" in resume
    assert resume["live"] is False
    assert "≤" not in brut and "≥" not in brut
    # Smoke : capsys n'est pas cp1252, on vérifie juste que main-like print ne casse pas.
    print(brut)
    captured = capsys.readouterr()
    assert "championne" in captured.out


def test_scanner_gel_bloque_swap_meme_si_proposee():
    """Gel : proposee visible (ex. 2,2/5/5) mais swap_autorise false."""
    assert champion_mod.GEL_BASCULE is True
    params_2255 = {"amplitude": 2.2, "pause": 5, "tenue": 5}
    # Championne avec score comparable (durcir) + 2,2/5/5 meilleure → proposee, gel bloque.
    verdicts = [
        _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, score=100.0),
        _v(CHAMPION_DEFAUT_ID, params_2255, score=1059.0),
    ]
    scan = scanner(verdicts, BARRE_V4, journal=None)
    assert scan["gel_bascule"] is True
    assert scan["proposee"] is not None
    assert scan["proposee"]["params"]["amplitude"] == 2.2
    assert scan["proposee"]["params"]["pause"] == 5
    assert scan["proposee"]["params"]["tenue"] == 5
    assert scan["swap_autorise"] is False
    assert "preuve stats" in scan["motif"]


def test_scanner_preuve_stats_leve_le_gel(monkeypatch):
    monkeypatch.setattr(champion_mod, "GEL_BASCULE", True)
    verdicts = [
        _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, score=50.0),
        _v("forte-1j", {"a": 2}, score=800.0),
    ]
    scan = scanner(verdicts, BARRE_V4, journal=None, preuve_stats=True)
    assert scan["swap_autorise"] is True
    assert scan["preuve_stats"] is True


def test_scanner_rien_si_aucune_confirmee():
    verdicts = [
        _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, verdict="jetee", score=None),
        _v("proche-1j", {"a": 1}, verdict="retenue", score=999.0),
    ]
    scan = scanner(verdicts, BARRE_V4)
    assert scan["swap_autorise"] is False
    assert scan["proposee"] is None


def test_evaluer_swap_garde_la_championne():
    out = evaluer_swap(
        CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, [], BARRE_V4, journal=None
    )
    assert out["autorise"] is True
    assert out["action"] == "garder"


def test_evaluer_swap_gel_refuse_sans_preuve_stats():
    out = evaluer_swap(
        "rivale-1j",
        {"pause": 2},
        [_v("rivale-1j", {"pause": 2}, score=250.0)],
        BARRE_V4,
        journal=None,
    )
    assert out["autorise"] is False
    assert out["action"] == "refuser"
    assert out["gel_bascule"] is True
    assert out["motif"] == MOTIF_GEL


def _depot(tmp: Path, *, decision_sid="rivale-1j", decision_params=None, verdicts=None):
    decision_params = decision_params or {"pause": 2}
    (tmp / "labo" / "decisions").mkdir(parents=True)
    (tmp / "labo" / "papier").mkdir(parents=True)
    (tmp / "labo" / "juge" / "barres").mkdir(parents=True)
    (tmp / "labo" / "sorties" / "registre").mkdir(parents=True)
    barre = {
        **BARRE_V4,
        "ecrite_le": "2026-12-09",
        "motif": "test",
        "source_recherche_validation": "tradelocker",
        "source_coffre": "tradelocker",
        "zones": {
            "recherche": ["2023-03-02", "2025-01-19"],
            "validation": ["2025-01-19", "2025-12-29"],
            "coffre": ["2025-12-29", "2026-12-09"],
        },
        "compte": 10000,
        "risque": 0.01,
        "series_controle": 100,
    }
    (tmp / "labo" / "juge" / "barre.json").write_text(
        json.dumps(barre), encoding="utf-8"
    )
    (tmp / "labo" / "juge" / "barres" / "v4.json").write_text(
        json.dumps(barre), encoding="utf-8"
    )
    (tmp / "labo" / "decisions" / "suivi-papier.json").write_text(
        json.dumps({
            "id": "suivi-papier",
            "question": "Suivre ?",
            "statut": "prise",
            "reponse": "oui",
            "strategie_id": decision_sid,
            "params": decision_params,
            "date": "2026-12-12",
        }),
        encoding="utf-8",
    )
    (tmp / "labo" / "papier" / "journal.json").write_text(
        json.dumps({
            "etat": "ouvert",
            "strategie_id": CHAMPION_DEFAUT_ID,
            "params": CHAMPION_DEFAUT_PARAMS,
            "lignes": [{"evenement": "entree"}],
            "live": False,
            "ordre_reel": False,
            "compte_usd": 10000,
            "risque_par_trade": 0.01,
            "ouvert_le": "2026-12-02",
        }),
        encoding="utf-8",
    )
    if verdicts is not None:
        (tmp / "labo" / "sorties" / "registre" / "verdicts.json").write_text(
            json.dumps(verdicts), encoding="utf-8"
        )


def test_appliquer_refuse_swap_sans_confirmee(tmp_path):
    _depot(tmp_path, verdicts=[
        _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, verdict="jetee", score=None),
        _v("rivale-1j", {"pause": 2}, verdict="jetee", score=None),
    ])
    resume = appliquer(tmp_path)
    assert resume["etat"] == "refuse"
    journal = json.loads((tmp_path / "labo" / "papier" / "journal.json").read_text())
    assert journal["strategie_id"] == CHAMPION_DEFAUT_ID
    assert len(journal["lignes"]) == 1


def test_appliquer_refuse_swap_si_championne_sans_score_v4(tmp_path, monkeypatch):
    # Gel OFF pour isoler la règle durcir (score comparable).
    monkeypatch.setattr(champion_mod, "GEL_BASCULE", False)
    _depot(tmp_path, verdicts=[
        _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, verdict="jetee", score=None),
        _v("rivale-1j", {"pause": 2}, score=250.0),
    ])
    resume = appliquer(tmp_path)
    assert resume["etat"] == "refuse"
    assert "sans score v4 comparable" in resume["motif"]
    journal = json.loads((tmp_path / "labo" / "papier" / "journal.json").read_text())
    assert journal["strategie_id"] == CHAMPION_DEFAUT_ID
    assert len(journal["lignes"]) == 1


def test_appliquer_autorise_swap_confirmee_meilleure(tmp_path, monkeypatch):
    monkeypatch.setattr(champion_mod, "GEL_BASCULE", False)
    _depot(tmp_path, verdicts=[
        _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, score=100.0),
        _v("rivale-1j", {"pause": 2}, score=250.0),
    ])
    resume = appliquer(tmp_path)
    assert resume["etat"] == "ouvert"
    assert resume["gate"]["action"] == "swap"
    journal = json.loads((tmp_path / "labo" / "papier" / "journal.json").read_text())
    assert journal["strategie_id"] == "rivale-1j"
    assert journal["live"] is False and journal["ordre_reel"] is False
    assert journal["lignes"] == []
    assert journal["champion_precedent"]["strategie_id"] == CHAMPION_DEFAUT_ID
    assert journal["champion_precedent"]["lignes_archivees"] == 1


def test_appliquer_gel_refuse_swap_2_2_5_5(tmp_path):
    """Gel actif : oui vers 2,2/5/5 confirmée → refuse, journal inchangé."""
    params_2255 = {"amplitude": 2.2, "pause": 5, "tenue": 5}
    _depot(
        tmp_path,
        decision_sid=CHAMPION_DEFAUT_ID,
        decision_params=params_2255,
        verdicts=[
            _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, score=100.0),
            _v(CHAMPION_DEFAUT_ID, params_2255, score=1059.0),
        ],
    )
    resume = appliquer(tmp_path)
    assert resume["etat"] == "refuse"
    assert "preuve stats" in resume["motif"]
    journal = json.loads((tmp_path / "labo" / "papier" / "journal.json").read_text())
    assert journal["strategie_id"] == CHAMPION_DEFAUT_ID
    assert journal["params"] == CHAMPION_DEFAUT_PARAMS
    assert len(journal["lignes"]) == 1


def test_appliquer_preuve_stats_autorise_swap(tmp_path, monkeypatch):
    monkeypatch.setattr(champion_mod, "GEL_BASCULE", True)
    _depot(tmp_path, verdicts=[
        _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, score=100.0),
        _v("rivale-1j", {"pause": 2}, score=250.0),
    ])
    chemin = tmp_path / "labo" / "decisions" / "suivi-papier.json"
    data = json.loads(chemin.read_text(encoding="utf-8"))
    data["preuve_stats"] = True
    chemin.write_text(json.dumps(data), encoding="utf-8")
    resume = appliquer(tmp_path)
    assert resume["etat"] == "ouvert"
    assert resume["gate"]["action"] == "swap"
    journal = json.loads((tmp_path / "labo" / "papier" / "journal.json").read_text())
    assert journal["strategie_id"] == "rivale-1j"


def test_appliquer_garde_championne_sans_barre(tmp_path):
    """Ré-oui sur la championne : pas besoin de barre / verdicts."""
    (tmp_path / "labo" / "decisions").mkdir(parents=True)
    (tmp_path / "labo" / "papier").mkdir(parents=True)
    (tmp_path / "labo" / "decisions" / "suivi-papier.json").write_text(
        json.dumps({
            "id": "suivi-papier",
            "statut": "prise",
            "reponse": "oui",
            "strategie_id": CHAMPION_DEFAUT_ID,
            "params": CHAMPION_DEFAUT_PARAMS,
            "date": "2026-12-02",
        }),
        encoding="utf-8",
    )
    resume = appliquer(tmp_path)
    assert resume["etat"] == "ouvert"
    assert resume["gate"]["action"] == "garder"


def test_ecrire_champion_json(tmp_path):
    _depot(tmp_path, decision_sid=CHAMPION_DEFAUT_ID, decision_params=CHAMPION_DEFAUT_PARAMS,
           verdicts=[
               _v(CHAMPION_DEFAUT_ID, CHAMPION_DEFAUT_PARAMS, verdict="jetee", score=None),
           ])
    out = ecrire(tmp_path)
    chemin = Path(out["chemin"])
    assert chemin.exists()
    data = json.loads(chemin.read_text(encoding="utf-8"))
    assert data["championne"]["strategie_id"] == CHAMPION_DEFAUT_ID
    assert data["swap_autorise"] is False
    assert data["live"] is False
    assert data.get("gel_bascule") is True
