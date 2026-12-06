import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from labo.papier.suivre import LOT_PAPIER_ONCES, UNITE_PAPIER, _resultat_usd, enrichir_resultats, suivre
from labo.strategies.base import SORTIE, Entree


def _journal_ouvert(tmp_path: Path) -> Path:
    chemin = tmp_path / "labo" / "papier" / "journal.json"
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps({
        "etat": "ouvert",
        "strategie_id": "pausegain-1j",
        "params": {"pause": 3, "amplitude": 1.6, "tenue": 5},
        "mode": "papier",
        "live": False,
        "ordre_reel": False,
        "lignes": [],
    }), encoding="utf-8")
    return chemin


def _bougies_h(n: int = 30, start: str = "2026-11-01"):
    t0 = pd.Timestamp(start, tz="UTC")
    return pd.DataFrame({
        "t": [t0 + pd.Timedelta(hours=i) for i in range(n)],
        "o": [100.0] * n,
        "h": [101.0] * n,
        "l": [99.0] * n,
        "c": [100.5] * n,
        "bid_c": [100.4] * n,
        "ask_c": [100.6] * n,
    })


def test_suivre_ignore_si_journal_ferme(tmp_path):
    chemin = tmp_path / "labo" / "papier" / "journal.json"
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps({"etat": "fermé", "lignes": []}), encoding="utf-8")
    out = suivre(racine=tmp_path, journal_chemin=chemin)
    assert out["etat"] == "ignore"


def test_suivre_migre_depuis_1j_sans_backfill(tmp_path, monkeypatch):
    chemin = _journal_ouvert(tmp_path)
    journal = json.loads(chemin.read_text(encoding="utf-8"))
    journal["derniere_bougie_traitee"] = "2026-12-02T23:00:00+00:00"
    journal["unite_papier"] = "1j"
    chemin.write_text(json.dumps(journal), encoding="utf-8")
    bougies = _bougies_h(10, "2026-12-03")
    monkeypatch.setattr("labo.papier.suivre._bougies_fermees", lambda racine, maintenant, unite=UNITE_PAPIER: bougies)

    out = suivre(racine=tmp_path, maintenant=datetime(2026, 12, 4, tzinfo=UTC), journal_chemin=chemin)
    assert out["etat"] == "ancre"
    assert out["lignes_ajoutees"] == 0
    assert out["unite"] == "1h"
    journal = json.loads(chemin.read_text(encoding="utf-8"))
    assert journal["unite_papier"] == "1h"
    assert journal["lignes"] == []
    assert journal["derniere_bougie_traitee"].startswith("2026-12-03")


def test_suivre_ancre_sans_backfill(tmp_path, monkeypatch):
    chemin = _journal_ouvert(tmp_path)
    bougies = _bougies_h(5)
    monkeypatch.setattr("labo.papier.suivre._bougies_fermees", lambda racine, maintenant, unite=UNITE_PAPIER: bougies)
    out = suivre(racine=tmp_path, maintenant=datetime(2026, 12, 2, tzinfo=UTC), journal_chemin=chemin)
    assert out["etat"] == "ancre"
    assert out["lignes_ajoutees"] == 0
    journal = json.loads(chemin.read_text(encoding="utf-8"))
    assert journal["lignes"] == []
    assert journal["unite_papier"] == "1h"


def test_suivre_a_jour_explique_quand_pas_de_nouvelle_heure(tmp_path, monkeypatch):
    chemin = _journal_ouvert(tmp_path)
    bougies = _bougies_h(5, "2026-12-03")
    journal = json.loads(chemin.read_text(encoding="utf-8"))
    journal["unite_papier"] = "1h"
    journal["derniere_bougie_traitee"] = "2026-12-03T04:00:00+00:00"
    chemin.write_text(json.dumps(journal), encoding="utf-8")
    monkeypatch.setattr("labo.papier.suivre._bougies_fermees", lambda racine, maintenant, unite=UNITE_PAPIER: bougies)
    out = suivre(racine=tmp_path, maintenant=datetime(2026, 12, 4, tzinfo=UTC), journal_chemin=chemin)
    assert out["etat"] == "a_jour"
    assert out["lignes_ajoutees"] == 0
    assert "pas de nouvelle heure fermée" in out["motif"]


def test_suivre_ecrit_entree_papier_sans_ordre(tmp_path, monkeypatch):
    chemin = _journal_ouvert(tmp_path)
    journal = json.loads(chemin.read_text(encoding="utf-8"))
    journal["derniere_bougie_traitee"] = "2026-11-01T05:00:00+00:00"
    journal["unite_papier"] = "1h"
    chemin.write_text(json.dumps(journal), encoding="utf-8")

    bougies = _bougies_h(40)

    monkeypatch.setattr("labo.papier.suivre._bougies_fermees", lambda racine, maintenant, unite=UNITE_PAPIER: bougies)
    monkeypatch.setattr(
        "labo.strategies.pause.Pause.decider",
        lambda self, bougies, params, en_position: Entree(1, 90.0) if en_position == 0 else None,
    )

    out = suivre(
        racine=tmp_path,
        maintenant=datetime(2026, 12, 2, tzinfo=UTC),
        journal_chemin=chemin,
    )
    assert out["lignes_ajoutees"] >= 1
    journal = json.loads(chemin.read_text(encoding="utf-8"))
    assert journal["lignes"]
    premiere = journal["lignes"][0]
    assert premiere["evenement"] == "entree"
    assert premiere["unite"] == "1h"
    assert premiere["onces"] is not None and premiere["onces"] > 0
    assert premiere["ordre_reel"]["statut"] == "refusé"
    assert "interrupteur" in premiere["ordre_reel"]["motif"]
    assert journal["live"] is False
    assert journal["ordre_reel"] is False
    assert journal["position"]["onces"] == premiere["onces"]


def test_suivre_ecrit_resultat_usd_sur_sortie(tmp_path, monkeypatch):
    chemin = _journal_ouvert(tmp_path)
    journal = json.loads(chemin.read_text(encoding="utf-8"))
    journal["derniere_bougie_traitee"] = "2026-11-01T05:00:00+00:00"
    journal["unite_papier"] = "1h"
    chemin.write_text(json.dumps(journal), encoding="utf-8")
    bougies = _bougies_h(40)
    etats = {"n": 0}

    def decider(self, bougies, params, en_position):
        etats["n"] += 1
        if en_position == 0:
            return Entree(1, 90.0)
        if etats["n"] >= 3:
            return SORTIE
        return None

    monkeypatch.setattr("labo.papier.suivre._bougies_fermees", lambda racine, maintenant, unite=UNITE_PAPIER: bougies)
    monkeypatch.setattr("labo.strategies.pause.Pause.decider", decider)

    out = suivre(
        racine=tmp_path,
        maintenant=datetime(2026, 12, 2, tzinfo=UTC),
        journal_chemin=chemin,
    )
    assert out["lignes_ajoutees"] >= 2
    journal = json.loads(chemin.read_text(encoding="utf-8"))
    sorties = [l for l in journal["lignes"] if l["evenement"] == "sortie"]
    assert sorties
    s = sorties[0]
    assert s["etat"] == "ferme"
    assert s["resultat_usd"] == _resultat_usd(s["sens"], s["prix_entree"], s["prix_ref"], s["onces"])
    assert journal["ordre_reel"] is False


def test_enrichir_resultats_complete_les_anciennes_lignes():
    journal = {
        "compte_usd": 10_000,
        "risque_par_trade": 0.01,
        "lignes": [
            {
                "evenement": "entree", "garde_fou": "ok", "sens": -1,
                "prix_ref": 100.0, "stop": 102.0, "bougie_t": "a",
                "onces": 38.0,  # ancien lot gonflé
            },
            {
                "evenement": "sortie", "sens": -1, "prix_ref": 98.0,
                "stop": 102.0, "bougie_t": "b", "onces": 38.0, "resultat_usd": 76.0,
            },
        ],
        "position": None,
    }
    assert enrichir_resultats(journal) is True
    entree, sortie = journal["lignes"]
    assert entree["onces"] == LOT_PAPIER_ONCES
    assert sortie["onces"] == LOT_PAPIER_ONCES
    assert sortie["prix_entree"] == 100.0
    assert sortie["resultat_usd"] == _resultat_usd(-1, 100.0, 98.0, LOT_PAPIER_ONCES)
    assert sortie["etat"] == "ferme"
    assert journal["lot_onces"] == LOT_PAPIER_ONCES
    assert enrichir_resultats(journal) is False


def test_pnl_lot_fixe_correspond_aux_trades_reels():
    """Les 3 trades Dec 4 : ~+253, −12, −18 avec lot 2,63 oz."""
    journal = {
        "lot_onces": 2.63,
        "lignes": [
            {"evenement": "entree", "garde_fou": "ok", "sens": -1, "prix_ref": 3741.74, "stop": 3744.37},
            {"evenement": "sortie", "sens": -1, "prix_ref": 3645.76, "stop": 3744.37},
            {"evenement": "entree", "garde_fou": "ok", "sens": -1, "prix_ref": 3641.61, "stop": 3653.48},
            {"evenement": "sortie", "sens": -1, "prix_ref": 3646.02, "stop": 3653.48},
            {"evenement": "entree", "garde_fou": "ok", "sens": 1, "prix_ref": 3655.74, "stop": 3633.94},
            {"evenement": "sortie", "sens": 1, "prix_ref": 3648.96, "stop": 3633.94},
        ],
    }
    enrichir_resultats(journal)
    sorties = [l for l in journal["lignes"] if l["evenement"] == "sortie"]
    assert sorties[0]["resultat_usd"] == 252.43  # ~+253
    assert sorties[1]["resultat_usd"] == -11.60  # ~−12
    assert sorties[2]["resultat_usd"] == -17.83  # ~−18
    assert round(sum(s["resultat_usd"] for s in sorties), 2) == 223.0
