import json
from datetime import UTC, datetime
from pathlib import Path

from labo.robot.ordre_reel import INTERRUPTEUR
from labo.robot.tourner import tourner


def test_interrupteur_reste_eteint():
    assert INTERRUPTEUR is False


def test_tourner_ecrit_battement_sans_ordre(tmp_path, monkeypatch):
    monkeypatch.setattr("labo.robot.tourner.RACINE", tmp_path)
    monkeypatch.setattr("labo.robot.tourner.SORTIE", tmp_path / "labo" / "sorties" / "robot.json")
    monkeypatch.setattr("labo.robot.tourner.DONNEES", tmp_path / "labo" / "sorties" / "donnees.json")
    monkeypatch.setattr("labo.robot.tourner.CONFIG", tmp_path / "labo" / "robot" / "config.json")
    monkeypatch.setattr("labo.robot.tourner._prix_spot_public", lambda timeout=8.0: (3610.0, "spot_public"))
    monkeypatch.setattr(
        "labo.robot.tourner.suivre_papier",
        lambda racine=None, maintenant=None, prix_mark=None: {
            "etat": "a_jour", "lignes_ajoutees": 0, "position": None,
        },
    )

    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    (tmp_path / "labo" / "robot").mkdir(parents=True)
    (tmp_path / "labo" / "sorties" / "donnees.json").write_text(json.dumps({
        "dernier_cours": {"t": "2026-12-01T23:59:00+00:00", "c": 3600.0},
    }), encoding="utf-8")
    (tmp_path / "labo" / "robot" / "config.json").write_text(json.dumps({
        "mode": "demo",
        "symbole": "XAUUSD",
        "strategie_id": "pausegain-1j",
        "params": {"pause": 3, "amplitude": 1.6, "tenue": 5},
        "compte_usd": 10000,
        "risque_par_trade": 0.01,
        "live": False,
        "ordre_reel": False,
    }), encoding="utf-8")

    rapport = tourner(datetime(2026, 12, 2, 21, 0, tzinfo=UTC))
    assert rapport["etat"] == "en_marche"
    assert rapport["ordre_reel"] is False
    assert rapport["live"] is False
    assert rapport["ordre"]["statut"] == "refusé"
    assert rapport["source_prix"] == "spot_public"
    assert rapport["dernier_prix_labo"] == 3610.0
    assert rapport["stop"] < rapport["dernier_prix_labo"]
    assert "interrupteur éteint" in rapport["ordre"]["motif"]
    assert rapport["garde_fou"] == "ok"
    config = json.loads((tmp_path / "labo" / "robot" / "config.json").read_text(encoding="utf-8"))
    assert config["etat"] == "en_marche"
    assert Path(tmp_path / "labo" / "sorties" / "robot.json").exists()
    assert rapport["sante"]["live"] is False
    assert rapport["sante"]["ordre_reel"] is False
    assert rapport["sante"]["battement_stale"] is False
    assert "alertes" in rapport["sante"]


def test_tourner_retombe_sur_labo_si_spot_indisponible(tmp_path, monkeypatch):
    monkeypatch.setattr("labo.robot.tourner.RACINE", tmp_path)
    monkeypatch.setattr("labo.robot.tourner.SORTIE", tmp_path / "labo" / "sorties" / "robot.json")
    monkeypatch.setattr("labo.robot.tourner.DONNEES", tmp_path / "labo" / "sorties" / "donnees.json")
    monkeypatch.setattr("labo.robot.tourner.CONFIG", tmp_path / "labo" / "robot" / "config.json")
    monkeypatch.setattr("labo.robot.tourner._prix_spot_public", lambda timeout=8.0: None)
    monkeypatch.setattr(
        "labo.robot.tourner.suivre_papier",
        lambda racine=None, maintenant=None, prix_mark=None: {
            "etat": "a_jour", "lignes_ajoutees": 0, "position": None,
        },
    )

    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    (tmp_path / "labo" / "robot").mkdir(parents=True)
    (tmp_path / "labo" / "sorties" / "donnees.json").write_text(json.dumps({
        "dernier_cours": {"t": "2026-12-01T23:59:00+00:00", "c": 3600.0},
    }), encoding="utf-8")
    (tmp_path / "labo" / "robot" / "config.json").write_text(json.dumps({
        "mode": "demo",
        "symbole": "XAUUSD",
        "strategie_id": "pausegain-1j",
        "params": {"pause": 3, "amplitude": 1.6, "tenue": 5},
        "compte_usd": 10000,
        "risque_par_trade": 0.01,
        "live": False,
        "ordre_reel": False,
    }), encoding="utf-8")

    rapport = tourner(datetime(2026, 12, 2, 21, 0, tzinfo=UTC))
    assert rapport["source_prix"] == "labo_tradelocker"
    assert rapport["dernier_prix_labo"] == 3600.0
