import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.strategies.base import Entree
from labo.strategies.pauseproche import Pauseproche


def _cadre(n=30):
    """Avant large, puis pause étroite — passe à amplitude 1.4."""
    t = pd.date_range("2024-01-02", periods=n, freq="1D", tz="UTC")
    rows = []
    prix = 2000.0
    for i in range(n):
        if i < 23:
            o = prix
            c = prix + 0.3
            rows.append((o, o + 2.0, o - 2.0, c))
            prix = c
        else:
            o = prix
            c = prix + 1.0
            rows.append((o, o + 0.4, o - 0.4, c))
            prix = c
    df = pd.DataFrame(rows, columns=["o", "h", "l", "c"], dtype=float)
    df.insert(0, "t", t)
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def test_id_et_grille_un_point():
    s = Pauseproche("1j")
    assert s.id == "pauseproche-1j"
    assert s.grille == {"pause": [3], "amplitude": [1.4], "tenue": [3]}
    with pytest.raises(ValueError, match="journalier"):
        Pauseproche("1h")


def test_entre_sur_pause_etroite():
    s = Pauseproche("1j")
    params = {"pause": 3, "amplitude": 1.4, "tenue": 3}
    df = _cadre()
    decision = None
    for i in range(len(df)):
        d = s.decider(df.iloc[: i + 1], params, 0)
        if isinstance(d, Entree):
            decision = d
            break
    assert isinstance(decision, Entree)
    assert decision.sens == 1


def test_hors_setup_si_fenetre_trop_large():
    s = Pauseproche("1j")
    params = {"pause": 3, "amplitude": 1.4, "tenue": 3}
    t = pd.date_range("2024-01-02", periods=30, freq="1D", tz="UTC")
    rows = []
    prix = 2000.0
    for i in range(30):
        if i < 23:
            o = prix
            c = prix + 0.2
            rows.append((o, o + 0.5, o - 0.5, c))
            prix = c
        else:
            o = prix
            c = prix + 1.0
            rows.append((o, o + 5.0, o - 5.0, c))
            prix = c
    df = pd.DataFrame(rows, columns=["o", "h", "l", "c"], dtype=float)
    df.insert(0, "t", t)
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    df = df[COLONNES]
    assert s.decider(df, params, 0) is None
