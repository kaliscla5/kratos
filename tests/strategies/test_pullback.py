import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.strategies.base import Entree
from labo.strategies.pullback import Pullback, _dans_fenetre, _h1

PARAMS = {
    "ema_lente": 5,
    "ema_rapide": 3,
    "ema_pullback": 3,
    "atr": 3,
    "swing": 3,
    "buffer_atr": 0.5,
    "cap_atr": 10.0,  # large pour les tests unitaires
    "objectif_r": 2.0,
}


def _df(rows, debut):
    t = pd.date_range(debut, periods=len(rows), freq="15min", tz="UTC")
    df = pd.DataFrame(rows, columns=["o", "h", "l", "c"], dtype=float)
    df.insert(0, "t", t)
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def test_id_et_unite():
    assert Pullback("15min").id == "pullback-15min"
    with pytest.raises(ValueError, match="15 minutes"):
        Pullback("1h")


def test_grille_courte_multi_points():
    s = Pullback("15min")
    assert s.grille["objectif_r"] == [1.5, 2.0, 2.5]
    assert s.grille["buffer_atr"] == [0.3, 0.5, 0.8, 1.0]
    assert s.grille["ema_pullback"] == [21]
    # EMA / ATR / swing restent figés (un levier à la fois côté Faiseur).
    assert s.grille["ema_lente"] == [200]
    assert s.grille["atr"] == [14]


def test_fenetres_utc():
    assert _dans_fenetre(pd.Timestamp("2025-01-06 07:00", tz="UTC"))
    assert _dans_fenetre(pd.Timestamp("2025-01-06 09:45", tz="UTC"))
    assert not _dans_fenetre(pd.Timestamp("2025-01-06 10:00", tz="UTC"))
    assert _dans_fenetre(pd.Timestamp("2025-01-06 12:30", tz="UTC"))
    assert _dans_fenetre(pd.Timestamp("2025-01-06 15:15", tz="UTC"))
    assert not _dans_fenetre(pd.Timestamp("2025-01-06 15:30", tz="UTC"))
    assert not _dans_fenetre(pd.Timestamp("2025-01-06 11:00", tz="UTC"))


def test_h1_n_agrege_que_les_heures_finies():
    # 4 bougies 15m = 1h pile → une heure finie à la 4ᵉ.
    rows = [(2000, 2001, 1999, 2000.5)] * 4
    df = _df(rows, debut="2025-01-06 08:00")
    assert len(_h1(df.iloc[:3])) == 0
    assert len(_h1(df)) == 1


def test_pas_de_signal_hors_fenetre():
    # Tendance haussière, uniquement hors fenêtres (10:00–12:30 UTC).
    rows = []
    prix = 2000.0
    for _ in range(40):
        c = prix + 2
        rows.append((prix, c + 0.5, prix - 5, c))  # mèches qui toucheraient l'EMA
        prix = c
    df = _df(rows, debut="2025-01-06 10:00")  # 10:00 → ~20:00, saute Londres ; NY commence 12:30
    # On ne garde que 10:00–12:15 (hors les deux fenêtres).
    df = df[df["t"] < pd.Timestamp("2025-01-06 12:30", tz="UTC")].reset_index(drop=True)
    s = Pullback("15min")
    decision = None
    for i in range(len(df)):
        d = s.decider(df.iloc[: i + 1], PARAMS, 0)
        if isinstance(d, Entree):
            decision = d
            break
    assert decision is None


def test_entree_long_sur_pullback_ema():
    """Construit une hausse 1h puis un toucher EMA21 avec clôture au-dessus, en fenêtre Londres."""
    rows = []
    # Phase de tendance : heures complètes en hausse forte dès 00:00, pour EMA50>EMA200 et prix>EMA200
    # avec spans courts (3/5).
    prix = 2000.0
    for _ in range(24):  # 6 heures
        c = prix + 3
        rows.append((prix, c + 0.5, prix - 0.1, c))
        prix = c
    # Arrivée vers 06:00 UTC. Continuer jusqu'à 07:00+ pour la fenêtre.
    for _ in range(4):  # 06:00–07:00
        c = prix + 1
        rows.append((prix, c + 0.3, prix - 0.1, c))
        prix = c
    # 07:00 UTC : pullback — mèche sous le prix (touche une EMA basse), clôture haute.
    # Avec ema_pullback=3, l'EMA suit de près : on force une mèche basse et une clôture haute.
    bas = prix - 5
    haut = prix + 2
    close = prix + 1.5
    rows.append((prix, haut, bas, close))
    df = _df(rows, debut="2025-01-06 00:00")
    s = Pullback("15min")
    decision = None
    for i in range(len(df)):
        d = s.decider(df.iloc[: i + 1], PARAMS, 0)
        if isinstance(d, Entree):
            decision = d
            break
    assert isinstance(decision, Entree)
    assert decision.sens == 1
    assert decision.objectif is not None
    assert decision.stop < close
    risque = close - decision.stop
    assert decision.objectif == pytest.approx(close + 2 * risque)


def test_une_seule_entree_par_jour():
    rows = []
    prix = 2000.0
    for _ in range(24):
        c = prix + 3
        rows.append((prix, c + 0.5, prix - 0.1, c))
        prix = c
    for _ in range(4):
        c = prix + 1
        rows.append((prix, c + 0.3, prix - 0.1, c))
        prix = c
    # Deux pullbacks dans la fenêtre le même jour.
    for _ in range(2):
        bas = prix - 5
        rows.append((prix, prix + 2, bas, prix + 1.5))
        prix = prix + 1.5
        rows.append((prix, prix + 1, prix - 0.2, prix + 0.5))
        prix = prix + 0.5
    df = _df(rows, debut="2025-01-06 00:00")
    s = Pullback("15min")
    entrees = 0
    en_pos = 0
    for i in range(len(df)):
        d = s.decider(df.iloc[: i + 1], PARAMS, en_pos)
        if isinstance(d, Entree):
            entrees += 1
            en_pos = d.sens
        elif en_pos and i % 5 == 0:
            en_pos = 0  # simule une sortie pour retenter
    assert entrees == 1
