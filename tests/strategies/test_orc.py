import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.strategies.base import Entree
from labo.strategies.orc import Orc

PARAMS = {"ema": 5, "objectif_r": 2.0, "breakeven_r": 1.0, "heure_sortie": 22}


def _df(rows, debut):
    t = pd.date_range(debut, periods=len(rows), freq="15min", tz="UTC")
    df = pd.DataFrame(rows, columns=["o", "h", "l", "c"], dtype=float)
    df.insert(0, "t", t)
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def test_id():
    assert Orc("15min").id == "orc-15min"
    with pytest.raises(ValueError, match="15 minutes"):
        Orc("1h")


def test_grille_multi_points():
    g = Orc("15min").grille
    assert g["ema"] == [50, 100, 150, 200]
    assert g["objectif_r"] == [1.5, 2.0, 2.5, 3.0]
    assert g["breakeven_r"] == [0.5, 0.75, 1.0]
    assert g["heure_sortie"] == [22]


def test_casse_or_haussiere():
    # Hiver : 08:00 NY = 13:00 UTC. Construire assez d'historique pour EMA.
    # Début 10:00 UTC → à 13:00 UTC on a des heures pour l'EMA.
    rows = [(2000, 2001, 1999, 2000.5)] * 12  # 10:00–13:00 UTC
    # OR 13:00 et 13:15 UTC (= 08:00 et 08:15 EST)
    rows += [
        (2000, 2002, 1999, 2001),
        (2001, 2003, 2000, 2002),
    ]
    # 13:30 UTC = 08:30 NY : cassure au-dessus OR high 2003, au-dessus EMA
    rows += [(2002, 2010, 2001, 2008)]
    df = _df(rows, debut="2025-01-06 10:00")
    s = Orc("15min")
    decision = None
    for i in range(len(df)):
        d = s.decider(df.iloc[: i + 1], PARAMS, 0)
        if isinstance(d, Entree):
            decision = d
            break
    assert isinstance(decision, Entree)
    assert decision.sens == 1
    assert decision.stop == 1999.0
    assert decision.objectif is not None
