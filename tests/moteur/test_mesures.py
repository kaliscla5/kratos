import pandas as pd

from labo.moteur.execution import Trade
from labo.moteur.mesures import mesurer


def _trade(compte_avant, resultat):
    t = pd.Timestamp("2024-01-01", tz="UTC")
    return Trade(t, t, 1, 2000.0, 2001.0, 1.0, 0.0, resultat, compte_avant)


def test_aucun_trade_donne_zero_partout():
    assert mesurer([], 10_000) == {
        "trades": 0,
        "resultat_usd": 0.0,
        "resultat_pct": 0.0,
        "perte_max_pct": 0.0,
        "gagnants_pct": 0.0,
    }


def test_perte_max_depuis_un_sommet():
    trades = [_trade(10_000, 1_000), _trade(11_000, -1_100), _trade(9_900, 600)]
    m = mesurer(trades, 10_000)
    assert m["trades"] == 3
    assert m["resultat_usd"] == 500
    assert m["resultat_pct"] == 5.0
    assert abs(m["perte_max_pct"] - 10.0) < 1e-9
    assert abs(m["gagnants_pct"] - 200 / 3) < 1e-9


def test_compte_initial_nul_refuse():
    import pytest

    with pytest.raises(ValueError, match="compte initial"):
        mesurer([], 0)
