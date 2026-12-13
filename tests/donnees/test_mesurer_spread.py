"""Mesure spread live : journal, médiane par heure, exclusions, appliquer."""

import json
import statistics
from datetime import datetime, timezone

import pytest

from labo.donnees.calendrier import charger_calendrier, minute_ouverte
from labo.donnees.mesurer_spread import (
    MIN_HEURES_DEFAUT,
    MIN_JOURS_AVANT_APPLIQUER,
    MOTIF_MARCHE_FERME,
    MOTIF_PRIX_FIGE,
    ajouter_echantillon,
    annoter_exclusions,
    appliquer_a_couts,
    charger,
    echantillonner,
    echantillons_utiles,
    ecrire_journal,
    motif_exclusion,
    profil_median,
)
from labo.donnees.tradelocker_source import SourceTradeLocker
from tests.donnees.faux_client import FauxClient

# Lundi 2026-12-08 : séance ouverte sur les heures UTC 0–21 (pause NY 17–18 = 22–23 UTC).
JOUR_OUVERT = "2026-12-08"


def _echantillon(heure: int, spread: float, jour: str = JOUR_OUVERT, bid: float = 2000.0) -> dict:
    ask = bid + spread
    return {
        "t": f"{jour}T{heure:02d}:15:00+00:00",
        "heure_utc": heure,
        "bid": bid,
        "ask": ask,
        "spread": spread,
    }


def _couts_photo(chemin) -> None:
    chemin.write_text(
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
        _echantillon(10, 0.30, bid=2001.0),
        _echantillon(14, 0.20, bid=2002.0),
    ]
    profil = profil_median(echantillons)
    assert profil == {"10": 0.2, "14": 0.2}
    assert "11" not in profil  # heure non mesurée : absente, pas inventée


def test_profil_exclut_marche_ferme_et_prix_fige():
    """Dimanche avant ouverture NY + cotation morte ne polluent pas la médiane."""
    cal = charger_calendrier()
    assert not minute_ouverte(datetime(2026, 12, 6, 16, 33, tzinfo=timezone.utc), cal)
    echantillons = [
        # Week-end avant ouverture : marché fermé, bid/ask figés ~2,05 (cas réel 2026-12-06).
        {
            "t": "2026-12-06T16:33:05+00:00",
            "heure_utc": 16,
            "bid": 3793.55,
            "ask": 3795.6,
            "spread": 2.05,
        },
        {
            "t": "2026-12-06T17:03:37+00:00",
            "heure_utc": 17,
            "bid": 3793.55,
            "ask": 3795.6,
            "spread": 2.05,
        },
        # Séance ouverte, prix qui bougent.
        _echantillon(16, 0.16, jour=JOUR_OUVERT, bid=3800.0),
        _echantillon(17, 0.18, jour=JOUR_OUVERT, bid=3801.0),
    ]
    annotes = annoter_exclusions(echantillons, cal)
    assert annotes[0]["exclu"] == MOTIF_MARCHE_FERME
    assert annotes[1]["exclu"] == MOTIF_MARCHE_FERME
    assert "exclu" not in annotes[2] and "exclu" not in annotes[3]
    profil = profil_median(echantillons, cal)
    assert profil == {"16": 0.16, "17": 0.18}
    assert profil["16"] != pytest.approx(1.105)  # n'est plus contaminé par 2,05


def test_prix_fige_meme_si_marche_ouvert():
    a = _echantillon(10, 0.2, bid=2000.0)
    b = _echantillon(11, 0.2, bid=2000.0)  # même bid/ask → figé
    assert motif_exclusion(b, a) == MOTIF_PRIX_FIGE
    assert len(echantillons_utiles([a, b])) == 1


def test_ajouter_refuse_marche_ferme():
    with pytest.raises(ValueError, match="marché fermé"):
        ajouter_echantillon(
            {"echantillons": []},
            {
                "t": "2026-12-06T16:33:05+00:00",
                "heure_utc": 16,
                "bid": 3793.55,
                "ask": 3795.6,
                "spread": 2.05,
            },
        )


def test_ajouter_refuse_prix_fige():
    journal = ajouter_echantillon({"echantillons": []}, _echantillon(10, 0.2, bid=2000.0))
    with pytest.raises(ValueError, match="prix figé"):
        ajouter_echantillon(journal, _echantillon(11, 0.2, bid=2000.0))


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
    _couts_photo(couts)
    with pytest.raises(SystemExit, match="profil incomplet"):
        appliquer_a_couts(journal, chemin_couts=couts, min_heures=3, min_jours=0)


def test_appliquer_refuse_si_fenetre_trop_courte(tmp_path):
    echantillons = [
        _echantillon(h, 0.1 + (h % 3) * 0.05, bid=2000.0 + h)
        for h in range(MIN_HEURES_DEFAUT)
    ]
    journal = {"echantillons": echantillons}
    couts = tmp_path / "couts.json"
    _couts_photo(couts)
    with pytest.raises(SystemExit, match="fenêtre trop courte"):
        appliquer_a_couts(
            journal,
            chemin_couts=couts,
            min_heures=MIN_HEURES_DEFAUT,
            min_jours=MIN_JOURS_AVANT_APPLIQUER,
        )


def test_appliquer_ecrit_seulement_les_heures_mesurees(tmp_path):
    # 12 heures UTC distinctes, jours de séance (pas week-end), span ≥ 14 j.
    jours_ouverts = [
        "2026-11-24",  # mar
        "2026-11-25",
        "2026-11-26",
        "2026-11-27",  # ven
        "2026-12-01",  # lun
        "2026-12-02",
        "2026-12-03",
        "2026-12-04",  # ven
        "2026-12-07",  # lun (pas samedi 5)
        "2026-12-08",
        "2026-12-09",
        "2026-12-10",  # 24 nov → 10 déc = 16 j
    ]
    echantillons = [
        _echantillon(h, 0.1 + (h % 3) * 0.05, jour=jour, bid=2000.0 + h)
        for h, jour in enumerate(jours_ouverts)
    ]
    journal = {"echantillons": echantillons}
    couts = tmp_path / "couts.json"
    _couts_photo(couts)
    fichier = appliquer_a_couts(
        journal,
        chemin_couts=couts,
        min_heures=MIN_HEURES_DEFAUT,
        min_jours=MIN_JOURS_AVANT_APPLIQUER,
    )
    assert set(fichier["spread_par_heure"]) == {str(h) for h in range(MIN_HEURES_DEFAUT)}
    assert "23" not in fichier["spread_par_heure"]  # non mesurée : pas inventée
    assert "mesuré" in fichier["source"].lower()
    assert "utile" in fichier["source"].lower()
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
    assert relu["echantillons_utiles"] == 1
    assert relu["echantillons_exclus"] == 0
