import json
from datetime import datetime, timezone

import pandas as pd
import pytest

from labo.donnees.sonde import sonder
from labo.donnees.tradelocker_source import SourceTradeLocker
from tests.donnees.faux_client import FauxClient

MAINTENANT = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def test_sonde_trouve_la_date_la_plus_ancienne():
    rapport = sonder(SourceTradeLocker(FauxClient(premiere_bougie="2023-03-15 08:00", max_lignes=5000)), MAINTENANT)
    for resolution in ("1m", "5m", "1H", "1D"):
        assert resolution in rapport["plus_ancienne"]
    assert rapport["plus_ancienne"]["1m"] == "2023-03-15T08:00:00+00:00"
    assert rapport["plus_ancienne"]["1H"] == "2023-03-15T08:00:00+00:00"
    assert rapport["plus_ancienne"]["1D"] == "2023-03-16T00:00:00+00:00"
    assert rapport["bougies_par_requete"] == 5000
    assert rapport["colonnes_recues"] == ["t", "o", "h", "l", "c", "v"]
    assert rapport["bid_ask"] is False
    assert rapport["spread_median_par_heure_utc"] is None
    assert rapport["cotation_live"] is not None
    assert rapport["cotation_live"]["spread"] == pytest.approx(0.11)
    assert rapport["erreurs_debit"] == []
    json.dumps(rapport)


def test_sonde_verdict_historique_long():
    long = sonder(SourceTradeLocker(FauxClient(premiere_bougie="2023-01-01", max_lignes=5000)), MAINTENANT)
    court = sonder(SourceTradeLocker(FauxClient(premiere_bougie="2025-06-01", max_lignes=5000)), MAINTENANT)
    assert long["verdict_historique_long"] == "inutile"
    assert court["verdict_historique_long"] == "necessaire"


def test_sonde_releve_les_heures_sans_bougie():
    rapport = sonder(SourceTradeLocker(FauxClient(premiere_bougie="2020-01-01", max_lignes=5000, trou_heure_ny=17)), MAINTENANT)
    heures = rapport["heures_sans_bougie"]
    assert heures["fuseau"] == "America/New_York"
    assert "lundi 17:00" in heures["heures"] and "dimanche 17:00" in heures["heures"]
    assert "lundi 16:00" not in heures["heures"]
    assert len(heures["heures"]) == 7


def test_sonde_note_les_erreurs_de_debit():
    client = FauxClient(premiere_bougie="2023-01-01", max_lignes=5000)
    original = client.get_price_history
    appels = {"n": 0}

    def limite(*args, **kwargs):
        appels["n"] += 1
        if appels["n"] == 2:
            raise RuntimeError("429 Client Error: Too Many Requests")
        return original(*args, **kwargs)

    client.get_price_history = limite
    rapport = sonder(SourceTradeLocker(client), MAINTENANT, attente=lambda: None)
    assert len(rapport["erreurs_debit"]) == 1 and "429" in rapport["erreurs_debit"][0]
    assert rapport["plus_ancienne"]["1m"] == "2023-01-01T00:00:00+00:00"


def test_sonde_sans_aucune_bougie():
    rapport = sonder(SourceTradeLocker(FauxClient(premiere_bougie="2030-01-01", max_lignes=5000)), MAINTENANT)
    assert rapport["plus_ancienne"] == {"1m": None, "5m": None, "1H": None, "1D": None}
    assert rapport["verdict_historique_long"] == "necessaire"
    assert len(rapport["heures_sans_bougie"]["heures"]) == 7 * 24


class _RefuseLeTresAncien(FauxClient):
    """Répond par une erreur, et non par zéro bougie, avant la première bougie."""

    def get_price_history(self, instrument_id, resolution="15m", lookback_period="", start_timestamp=0, end_timestamp=0):
        if end_timestamp <= self.premiere_ms:
            raise ValueError("historique indisponible")
        return super().get_price_history(instrument_id, resolution, lookback_period, start_timestamp, end_timestamp)


def test_sonde_tolere_une_erreur_sur_une_date_ancienne():
    rapport = sonder(SourceTradeLocker(_RefuseLeTresAncien(premiere_bougie="2023-03-15 08:00", max_lignes=5000)),
                     MAINTENANT)
    assert rapport["plus_ancienne"]["1m"] == "2023-03-15T08:00:00+00:00"
    assert rapport["refus_dates_anciennes"]
