import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.strategies.base import Entree
from labo.strategies.tjr import Tjr

PARAMS = {
    "swing": 3,
    "mss_barres": 6,
    "objectif_r": 2.0,
    "breakeven_r": 1.0,
    "heure_sortie": 22,
}


def _df(rows, debut="2025-01-06 00:00"):
    t = pd.date_range(debut, periods=len(rows), freq="15min", tz="UTC")
    df = pd.DataFrame(rows, columns=["o", "h", "l", "c"], dtype=float)
    df.insert(0, "t", t)
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def test_id_et_grille():
    assert Tjr("15min").id == "tjr-15min"
    assert Tjr.unites == ("15min",)
    g = Tjr("15min").grille
    assert g["swing"] == [3, 5, 8]
    assert g["mss_barres"] == [5, 8]
    assert g["objectif_r"] == [1.5, 2.0, 2.5]
    assert g["breakeven_r"] == [1.0]
    with pytest.raises(ValueError, match="15 minutes"):
        Tjr("1h")


def test_entree_haussiere_apres_sweep_mss_fvg():
    # 2025-01-06 hiver : KZ NY 07–11 = 12:00–16:00 UTC.
    rows = [(2000, 2001, 1999, 2000)] * 28  # asie 00:00–07:00, range 1999–2001
    rows += [(2000, 2001, 1999, 2000)] * 17  # 07:00 → 11:15
    rows += [
        (2000, 2002, 1999, 2001),
        (2001, 2003, 2000, 2002),
        (2002, 2004, 2001, 2003),  # 11:45 ; swing high avant sweep = 2004
    ]
    # 12:00 UTC : sweep sous 1999
    rows += [(2000, 2001, 1995, 1999.5)]
    # MSS + FVG : close > 2004, et high[i-2] < low[i]
    rows += [
        (1999.5, 2005, 1999, 2004.5),  # 12:15
        (2004.5, 2010, 2004, 2009),    # 12:30
        (2009, 2015, 2008, 2014),      # 12:45 MSS ; FVG 2005–2008
    ]
    # Retour FVG
    rows += [(2010, 2011, 2006, 2007)]  # 13:00

    df = _df(rows)
    # Vérifier horodatage du sweep
    assert df["t"].iloc[28 + 17 + 3].hour == 12 and df["t"].iloc[28 + 17 + 3].minute == 0

    s = Tjr("15min")
    decision = None
    for i in range(len(df)):
        d = s.decider(df.iloc[: i + 1], PARAMS, 0)
        if isinstance(d, Entree):
            decision = d
            break
    assert isinstance(decision, Entree)
    assert decision.sens == 1
    assert decision.stop == 1995.0
    assert decision.breakeven_a_r == 1.0
    assert decision.objectif is not None and decision.objectif > 2007


def test_parametre_manquant():
    with pytest.raises(ValueError, match="paramètre manquant"):
        Tjr("15min").decider(_df([(2000, 2001, 1999, 2000)] * 5), {"swing": 3}, 0)
