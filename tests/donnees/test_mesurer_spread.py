"""Mesure spread live : journal, médiane par heure, appliquer sans inventer."""

import json
import statistics
from datetime import datetime, timezone

import pytest

from labo.donnees.mesurer_spread import (
    MIN_HEURES_DEFAUT,
    ajouter_echantillon,
    appliquer_a_couts,
    charger,
    echantillonner,
    ecrire_journal,
    profil_median,
)
from labo.donnees.tradelocker_source import SourceTradeLocker
from tests.donnees.faux_client import FauxClient


def _echantillon(heure: int, spread: float, jour: str = "2026-12-06") -> dict:
    bid = 2000.0
    ask = bid + spread
    return {
        "t": f"{jour}T{heure:02d}:15:00+00:00",
        "heure_utc": heure,
        "bid": bid,
        "ask": ask,
        "spread": spread,
    }


def test_cotation_lit_bp_ap():
    client = FauxClient()
    client.quotes = {"bp": 3637.56, "ap": 3637.67, "bs": 1.0, "as": 1.0}
    source = SourceTradeLocker(client)
    c = source.cotation(datetime(2026, 12, 6, 12, 30, tzinfo=timezone.utc))
    assert c["bid"] == pytest.approx(3637.56)
    assert c["ask"] == pytest.approx(3637.67)
    assert c["spread"] == pytest.approx(0.11)
    assert c["heure_utc"] == 12


def test_cotation_refuse_ask_inferieur_au_bid():
    client = FauxClient()
    client.quotes = {"bp": 10.0, "ap": 9.0}
    with pytest.raises(ValueError, match="ask < bid"):
        SourceTradeLocker(client).cotation()


def test_cotation_refuse_sans_bp_ap():
    client = FauxClient()
    client.quotes = {"bs": 1.0}
    with pytest.raises(ValueError, match="sans bid ou ask"):
        SourceTradeLocker(client).cotation()


@pytest.mark.parametrize(
    "bp, ap",
    [
        (float("-inf"), float("-inf")),
        (float("-inf"), 2000.0),
        (2000.0, float("-inf")),
        (float("inf"), float("inf")),
        (float("nan"), 2000.0),
        (2000.0, float("nan")),
    ],
)
def test_cotation_refuse_non_finis(bp, ap):
    client = FauxClient()
    client.quotes = {"bp": bp, "ap": ap}
    with pytest.raises(ValueError, match="non valable"):
        SourceTradeLocker(client).cotation()


def test_profil_median_par_heure_sans_inventer():
    echantillons = [
        _echantillon(10, 0.10),
        _echantillon(10, 0.30),
        _echantillon(14, 0.20),
    ]
    profil = profil_median(echantillons)
    assert profil == {"10": 0.2, "14": 0.2}
    assert "11" not in profil  # heure non mesurée : absente, pas inventée


def test_ajouter_refuse_incoherent():
    with pytest.raises(ValueError, match="incohérent"):
        ajouter_echantillon({}, {**_echantillon(1, 0.1), "spread": 0.5})


def test_echantillonner_via_source():
    e = echantillonner(SourceTradeLocker(FauxClient()), datetime(2026, 12, 6, 8, 0, tzinfo=timezone.utc))
    assert e["heure_utc"] == 8
    assert e["spread"] == pytest.approx(0.11)


def test_appliquer_refuse_si_pas_assez_d_heures(tmp_path):
    journal = {"echantillons": [], "spread_median_par_heure_utc": {"01": 0.1}}
    couts = tmp_path / "couts.json"
    couts.write_text(
        json.dumps(
            {
                "spread_par_heure": {str(h): 0.11 for h in range(24)},
                "glissement": 0.055,
                "swap_long": -0.6,
                "swap_court": 0.2,
                "frais_ouverture_par_once": 0.04,
                "source": "photo",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="profil incomplet"):
        appliquer_a_couts(journal, chemin_couts=couts, min_heures=3)


def test_appliquer_ecrit_seulement_les_heures_mesurees(tmp_path):
    echantillons = [_echantillon(h, 0.1 + (h % 3) * 0.05) for h in range(MIN_HEURES_DEFAUT)]
    journal = ajouter_echantillon({"echantillons": []}, echantillons[0])
    for e in echantillons[1:]:
        journal = ajouter_echantillon(journal, e)
    couts = tmp_path / "couts.json"
    couts.write_text(
        json.dumps(
            {
                "spread_par_heure": {str(h): 0.11 for h in range(24)},
                "glissement": 0.055,
                "swap_long": -0.6369,
                "swap_court": 0.2561,
                "frais_ouverture_par_once": 0.04,
                "source": "photo",
            }
        ),
        encoding="utf-8",
    )
    fichier = appliquer_a_couts(journal, chemin_couts=couts, min_heures=MIN_HEURES_DEFAUT)
    assert set(fichier["spread_par_heure"]) == {str(h) for h in range(MIN_HEURES_DEFAUT)}
    assert "23" not in fichier["spread_par_heure"]  # non mesurée : pas inventée
    assert "mesuré" in fichier["source"].lower()
    assert fichier["swap_long"] == -0.6369
    assert fichier["glissement"] == pytest.approx(
        statistics.median(float(v) for v in fichier["spread_par_heure"].values()) / 2
    )


def test_ecrire_et_charger_journal(tmp_path):
    chemin = tmp_path / "spreads.json"
    journal = ajouter_echantillon(charger(chemin), _echantillon(5, 0.12))
    ecrire_journal(journal, chemin)
    relu = charger(chemin)
    assert relu["heures_couvertes"] == 1
    assert relu["spread_median_par_heure_utc"] == {"05": 0.12}
