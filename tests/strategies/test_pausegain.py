import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.strategies.base import Entree
from labo.strategies.pausegain import Pausegain


def _df(n=40, debut="2024-01-02"):
    t = pd.date_range(debut, periods=n, freq="1D", tz="UTC")
    # Phase calme puis petite hausse : pause étroite haussière.
    rows = []
    prix = 2000.0
    for i in range(n):
        if i < 25:
            o = prix
            c = prix + 0.2
            rows.append((o, o + 0.5, o - 0.5, c))
            prix = c
        else:
            o = prix
            c = prix + 2.0
            rows.append((o, c + 0.3, o - 0.2, c))
            prix = c
    df = pd.DataFrame(rows, columns=["o", "h", "l", "c"], dtype=float)
    df.insert(0, "t", t)
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def test_id_et_grille():
    s = Pausegain("1j")
    assert s.id == "pausegain-1j"
    assert s.grille["pause"] == [3, 4, 5]
    assert s.grille["tenue"] == [4, 5, 6]
    assert set(s.grille["amplitude"]) == {
        1.6, 1.7, 1.8, 1.85, 1.9, 1.95, 2.0, 2.1, 2.2,
    }
    with pytest.raises(ValueError, match="journalier"):
        Pausegain("1h")


def test_entre_sur_pause_etroite():
    s = Pausegain("1j")
    params = {"pause": 3, "amplitude": 1.8, "tenue": 5}
    df = _df()
    decision = None
    for i in range(len(df)):
        d = s.decider(df.iloc[: i + 1], params, 0)
        if isinstance(d, Entree):
            decision = d
            break
    assert isinstance(decision, Entree)
    assert decision.sens in (-1, 1)
