"""Preuve stats papier : seuils écrits, mesure 3 carnets, gel inchangé."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from labo.papier.champion import GEL_BASCULE, evaluer_swap
from labo.papier.preuve import (
    DELTA_PNL_MIN_USD,
    SEANCES_MIN,
    TRADES_MIN_PAR_CARNET,
    compter_seances_closes,
    ecrire,
    mesurer,
)


def _sortie(resultat: float, jour: str) -> dict:
    return {
        "evenement": "sortie",
        "resultat_usd": resultat,
        "unite": "1j",
        "bougie_t": f"{jour}T23:00:00+00:00",
        "etat": "ferme",
        "mode": "papier",
        "live": False,
    }


def _journal(carnet_id: str, role: str, params: dict, lignes: list, derniere: str) -> dict:
    return {
        "etat": "ouvert",
        "carnet_id": carnet_id,
        "role": role,
        "strategie_id": "pausegain-1j",
        "params": params,
        "ouvert_le": "2026-11-01",
        "mode": "papier",
        "live": False,
        "ordre_reel": False,
        "compte_usd": 10_000,
        "risque_par_trade": 0.01,
        "lignes": lignes,
        "position": None,
        "unite_papier": "1j",
        "derniere_bougie_fermee": derniere,
    }


def _depot(tmp_path: Path, *, official_pnl: list[float], shadow_pnl: list[float], derniere: str) -> Path:
    papier = tmp_path / "labo" / "papier"
    (papier / "carnets").mkdir(parents=True)
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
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
                "score_juge": 695.12,
            },
            {
                "id": "shadow-2255",
                "role": "shadow",
                "strategie_id": "pausegain-1j",
                "params": {"amplitude": 2.2, "pause": 5, "tenue": 5},
                "journal": "carnets/shadow-2255.json",
                "score_juge": 1059.18,
            },
            {
                "id": "shadow-2155",
                "role": "shadow",
                "strategie_id": "pausegain-1j",
                "params": {"amplitude": 2.1, "pause": 5, "tenue": 5},
                "journal": "carnets/shadow-2155.json",
                "score_juge": 892.48,
            },
        ],
    }
    (papier / "papers.json").write_text(json.dumps(cfg), encoding="utf-8")
    jours = [f"2026-11-{d:02d}" for d in range(3, 3 + max(len(official_pnl), len(shadow_pnl)))]

    def lignes(pnls):
        out = []
        for i, pnl in enumerate(pnls):
            out.append(_sortie(pnl, jours[i] if i < len(jours) else "2026-12-01"))
        return out

    (papier / "journal.json").write_text(
        json.dumps(_journal("official", "official", cfg["carnets"][0]["params"], lignes(official_pnl), derniere)),
        encoding="utf-8",
    )
    (papier / "carnets" / "shadow-2255.json").write_text(
        json.dumps(_journal("shadow-2255", "shadow", cfg["carnets"][1]["params"], lignes(shadow_pnl), derniere)),
        encoding="utf-8",
    )
    (papier / "carnets" / "shadow-2155.json").write_text(
        json.dumps(_journal("shadow-2155", "shadow", cfg["carnets"][2]["params"], lignes(shadow_pnl), derniere)),
        encoding="utf-8",
    )
    return tmp_path


def test_seances_depuis_calendrier():
    n = compter_seances_closes("2026-12-02", "2026-12-17T23:00:00+00:00")
    assert n >= 10
    assert n < SEANCES_MIN


def test_preuve_non_atteinte_echantillon_court(tmp_path):
    _depot(
        tmp_path,
        official_pnl=[187.1, -27.73, -41.36],
        shadow_pnl=[153.83, -27.64, -21.07, -20.41],
        derniere="2026-12-17T23:00:00+00:00",
    )
    # ouvert_le du fixture est 2026-11-01, donc séances OK ; trades encore courts.
    m = mesurer(tmp_path, maintenant=datetime(2026, 12, 19, tzinfo=UTC))
    assert m["live"] is False
    assert m["gel_bascule"] is True
    assert m["swap_autorise"] is False
    assert m["preuve_stats"] is False
    assert m["preuve_stats_auto"] is False
    assert m["go_requis"] is True
    assert m["preuve_atteinte"] is False
    assert GEL_BASCULE is True
    ev = m["evaluations"][0]
    assert "trades" in ev["manquants"] or "pnl" in ev["manquants"]
    assert m["shadows"][0]["resultat_net_usd"] < m["official"]["resultat_net_usd"]


def test_preuve_atteinte_sans_lever_le_gel(tmp_path):
    official = [10.0] * TRADES_MIN_PAR_CARNET
    shadow = [10.0] * (TRADES_MIN_PAR_CARNET - 1) + [10.0 + DELTA_PNL_MIN_USD]
    _depot(
        tmp_path,
        official_pnl=official,
        shadow_pnl=shadow,
        derniere="2026-12-17T23:00:00+00:00",
    )
    m = mesurer(tmp_path)
    assert m["official"]["seances_closes"] >= SEANCES_MIN
    assert m["preuve_atteinte"] is True
    assert m["candidates_ok"]
    assert m["preuve_stats"] is False
    assert m["gel_bascule"] is True
    assert m["swap_autorise"] is False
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


def test_ecrire_preuve_json_ne_touche_pas_journaux(tmp_path):
    _depot(
        tmp_path,
        official_pnl=[20.0, -5.0],
        shadow_pnl=[8.0, -4.0],
        derniere="2026-12-10T23:00:00+00:00",
    )
    avant = (tmp_path / "labo" / "papier" / "journal.json").read_text(encoding="utf-8")
    resume = ecrire(tmp_path, maintenant=datetime(2026, 12, 19, tzinfo=UTC))
    chemin = tmp_path / "labo" / "sorties" / "preuve.json"
    assert chemin.is_file()
    data = json.loads(chemin.read_text(encoding="utf-8"))
    assert data["preuve_atteinte"] is False
    assert data["gel_bascule"] is True
    assert resume["chemin"] == str(chemin)
    assert (tmp_path / "labo" / "papier" / "journal.json").read_text(encoding="utf-8") == avant


def test_mesure_depot_reel_trois_carnets():
    racine = Path(__file__).resolve().parents[2]
    m = mesurer(racine)
    ids = [m["official"]["id"]] + [s["id"] for s in m["shadows"]]
    assert ids[0] == "official"
    assert "shadow-2255" in ids and "shadow-2155" in ids
    assert m["live"] is False
    assert m["gel_bascule"] is True
    assert m["preuve_stats"] is False
    # Au 19 déc. 2026 le papier est trop court : la preuve ne peut pas être atteinte.
    assert m["preuve_atteinte"] is False
    assert m["official"]["nombre_trades_fermes"] < TRADES_MIN_PAR_CARNET
