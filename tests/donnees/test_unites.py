import pandas as pd
import pytest

from labo.donnees.calendrier import charger_calendrier
from labo.donnees.stockage import COLONNES
from labo.donnees.unites import UNITES, reechantillonner, seance_courante_1j


def _bougies(debut, n, pas=1):
    t = pd.date_range(debut, periods=n, freq=f"{pas}min", tz="UTC")
    base = pd.Series(range(n), dtype=float) + 100
    return pd.DataFrame(
        {"t": t, "o": base, "h": base + 2, "l": base - 1, "c": base + 0.5, "bid_c": base + 0.4, "ask_c": base + 0.6}
    )[COLONNES]


def test_unites_connues():
    assert UNITES == {"1min", "5min", "15min", "1h", "1j"}


def test_5min_agrege_ohlc():
    df = _bougies("2025-01-06 10:00", 11)  # 10:00..10:10 ; le bloc 10:10 est incomplet
    r = reechantillonner(df, "5min", charger_calendrier())
    assert list(r["t"]) == list(pd.to_datetime(["2025-01-06 10:00", "2025-01-06 10:05"], utc=True))
    premier = r.iloc[0]
    assert premier["o"] == 100 and premier["h"] == 106 and premier["l"] == 99
    assert premier["c"] == 104.5 and premier["bid_c"] == 104.4 and premier["ask_c"] == 104.6
    assert list(r.columns) == COLONNES


def test_trou_ne_cree_pas_de_bougie_vide():
    df = _bougies("2025-01-06 10:00", 30)
    df = df[(df["t"] < "2025-01-06 10:05") | (df["t"] >= "2025-01-06 10:15")].reset_index(drop=True)
    r = reechantillonner(df, "5min", charger_calendrier())
    t = list(r["t"])
    assert pd.Timestamp("2025-01-06 10:05", tz="UTC") not in t
    assert pd.Timestamp("2025-01-06 10:10", tz="UTC") not in t
    assert len(t) == 4  # 10:00, 10:15, 10:20, 10:25


def test_jour_suit_la_seance_new_york():
    cal = charger_calendrier()
    # Hiver : 18:00 NY = 23:00 UTC. Dimanche 5 janv. 23:00 UTC -> lundi 6 janv. 22:00 UTC (exclu).
    t = pd.date_range("2025-01-05 23:00", "2025-01-06 21:59", freq="min", tz="UTC")
    suite = pd.date_range("2025-01-06 23:00", "2025-01-07 21:59", freq="min", tz="UTC")
    toutes = t.append(suite)
    df = pd.DataFrame({"t": toutes, "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "bid_c": 1.4, "ask_c": 1.6})[COLONNES]
    r = reechantillonner(df, "1j", cal)
    assert list(r["t"]) == list(pd.to_datetime(["2025-01-05 23:00", "2025-01-06 23:00"], utc=True))

    # Été : 18:00 NY = 22:00 UTC.
    t = pd.date_range("2025-07-06 22:00", "2025-07-07 20:59", freq="min", tz="UTC")
    df = pd.DataFrame({"t": t, "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "bid_c": 1.4, "ask_c": 1.6})[COLONNES]
    r = reechantillonner(df, "1j", cal)
    assert list(r["t"]) == [pd.Timestamp("2025-07-06 22:00", tz="UTC")]


def test_derniere_periode_incomplete_exclue():
    cal = charger_calendrier()
    df = _bougies("2025-01-06 10:00", 61)  # 10:00 -> 11:00 inclus : l'heure 11 est incomplète
    r = reechantillonner(df, "1h", cal)
    assert list(r["t"]) == [pd.Timestamp("2025-01-06 10:00", tz="UTC")]
    # Journée non finie : exclue.
    t = pd.date_range("2025-01-05 23:00", periods=120, freq="min", tz="UTC")
    d = pd.DataFrame({"t": t, "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "bid_c": 1.4, "ask_c": 1.6})[COLONNES]
    assert reechantillonner(d, "1j", cal).empty


def test_1min_et_unite_inconnue():
    df = _bougies("2025-01-06 10:00", 3)
    assert reechantillonner(df, "1min", charger_calendrier()).equals(df)
    with pytest.raises(ValueError):
        reechantillonner(df, "2h", charger_calendrier())


def test_seance_courante_1j_sans_inventer_la_cloture():
    cal = charger_calendrier()
    # Séance close complète + début de la suivante (incomplète).
    close = pd.date_range("2025-01-05 23:00", "2025-01-06 21:59", freq="min", tz="UTC")
    ouverte = pd.date_range("2025-01-06 23:00", periods=60, freq="min", tz="UTC")
    df = pd.DataFrame({
        "t": close.append(ouverte),
        "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "bid_c": 1.4, "ask_c": 1.6,
    })[COLONNES]
    assert list(reechantillonner(df, "1j", cal)["t"]) == [
        pd.Timestamp("2025-01-05 23:00", tz="UTC"),
    ]
    courante = seance_courante_1j(df, cal)
    assert list(courante["t"]) == [pd.Timestamp("2025-01-06 23:00", tz="UTC")]
    assert courante.iloc[0]["o"] == 1.0
    assert seance_courante_1j(
        pd.DataFrame({"t": close, "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "bid_c": 1.4, "ask_c": 1.6})[COLONNES],
        cal,
    ).empty
