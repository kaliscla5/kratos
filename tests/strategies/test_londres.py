import math

import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.moteur.couts import Couts
from labo.moteur.execution import simuler
from labo.strategies.base import SORTIE, Entree
from labo.strategies.londres import BOUGIES_ASIE, Londres, _accumuler

JOUR = pd.Timestamp("2024-06-04", tz="UTC")
PARAMS = {"ema": 200, "objectif_r": 1.5, "heure_sortie": 22}


def _serie(fin: str, prix: float = 2000.0) -> pd.DataFrame:
    debut = JOUR - pd.Timedelta(days=12)
    idx = pd.date_range(debut, pd.Timestamp(f"2024-06-04 {fin}", tz="UTC"), freq="15min", tz="UTC")
    df = pd.DataFrame({"t": idx, "o": prix, "h": prix, "l": prix, "c": prix})
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def _range(df: pd.DataFrame, haut: float, bas: float, cloture: float) -> None:
    masque = (df["t"] >= JOUR) & (df["t"] < JOUR + pd.Timedelta(hours=7))
    df.loc[masque, ["o", "c"]] = cloture
    df.loc[masque, "h"] = haut
    df.loc[masque, "l"] = bas
    assert int(masque.sum()) == BOUGIES_ASIE


def _bougie(df: pd.DataFrame, heure: str, o: float, h: float, l: float, c: float) -> None:
    masque = df["t"] == pd.Timestamp(f"2024-06-04 {heure}", tz="UTC")
    assert int(masque.sum()) == 1
    df.loc[masque, ["o", "h", "l", "c"]] = [o, h, l, c]


def _jusqua(df: pd.DataFrame, heure: str) -> pd.DataFrame:
    return df[df["t"] <= pd.Timestamp(f"2024-06-04 {heure}", tz="UTC")].reset_index(drop=True)


def test_grille_figee_et_unite_quinze_minutes():
    s = Londres("15min")
    assert s.id == "londres-15min"
    assert s.unites == ("15min",)
    assert s.grille == {
        "ema": [100, 150, 200],
        "objectif_r": [1.0, 1.5, 2.0, 2.5],
        "heure_sortie": [22],
    }
    assert s.idee and not any(ch.isdigit() for ch in s.idee)
    with pytest.raises(ValueError, match="15 minutes"):
        Londres("1h")


def test_achat_au_dessus_du_range_et_de_la_moyenne():
    df = _serie("07:00")
    _range(df, 2010, 1990, 2000)
    _bougie(df, "07:00", 2008, 2012, 2007, 2012)
    assert Londres("15min").decider(df, PARAMS, 0) == Entree(1, 2000.0, 2030.0)


def test_vente_sous_le_range_et_sous_la_moyenne():
    df = _serie("07:00")
    _range(df, 2010, 1990, 2000)
    _bougie(df, "07:00", 1992, 1993, 1988, 1988)
    assert Londres("15min").decider(df, PARAMS, 0) == Entree(-1, 2000.0, 1970.0)


def test_cassure_contre_la_moyenne_puis_l_autre_sens_ne_reprend_pas():
    df = _serie("07:15", prix=3000)
    _range(df, 2010, 1990, 2000)
    _bougie(df, "07:00", 2008, 2012, 2007, 2012)
    _bougie(df, "07:15", 1995, 1996, 1980, 1980)
    s = Londres("15min")
    assert s.decider(_jusqua(df, "07:00"), PARAMS, 0) is None
    assert s.decider(df, PARAMS, 0) is None


def test_cloture_egale_au_bord_ne_consomme_pas_la_journee():
    df = _serie("07:15")
    _range(df, 2010, 1990, 2000)
    _bougie(df, "07:00", 2005, 2010, 2004, 2010)
    _bougie(df, "07:15", 2010, 2014, 2009, 2014)
    s = Londres("15min")
    assert s.decider(_jusqua(df, "07:00"), PARAMS, 0) is None
    assert s.decider(df, PARAMS, 0) == Entree(1, 2000.0, 2014 + 1.5 * (2014 - 2000))


def test_range_incomplet_ne_prend_pas():
    df = _serie("07:00")
    _range(df, 2010, 1990, 2000)
    df = df[df["t"] != JOUR + pd.Timedelta(hours=3)].reset_index(drop=True)
    _bougie(df, "07:00", 2008, 2012, 2007, 2012)
    assert Londres("15min").decider(df, PARAMS, 0) is None


def test_pas_d_entree_a_dix_heures_pile_mais_oui_a_neuf_quarante_cinq():
    tard = _serie("10:00")
    _range(tard, 2010, 1990, 2000)
    _bougie(tard, "10:00", 2008, 2012, 2007, 2012)
    assert Londres("15min").decider(tard, PARAMS, 0) is None

    tot = _serie("09:45")
    _range(tot, 2010, 1990, 2000)
    _bougie(tot, "09:45", 2008, 2012, 2007, 2012)
    assert Londres("15min").decider(tot, PARAMS, 0) == Entree(1, 2000.0, 2030.0)


def test_la_veille_de_la_cassure_ne_decide_pas():
    df = _serie("07:00")
    _range(df, 2010, 1990, 2000)
    _bougie(df, "07:00", 2008, 2012, 2007, 2012)
    avant = df[df["t"] < JOUR + pd.Timedelta(hours=7)].reset_index(drop=True)
    assert Londres("15min").decider(avant, PARAMS, 0) is None


def test_sortie_a_vingt_deux_heures_utc():
    df = _serie("22:00")
    _range(df, 2010, 1990, 2000)
    masque = (df["t"] >= JOUR + pd.Timedelta(hours=7)) & (df["t"] <= JOUR + pd.Timedelta(hours=22))
    df.loc[masque, ["o", "h", "c"]] = 2012
    df.loc[masque, "l"] = 2011
    trades = simuler(df, Londres("15min"), PARAMS, Couts({h: 0.4 for h in range(24)}, 0.1, 0.0, 0.0))
    assert len(trades) == 1
    assert trades[0].sens == 1
    assert trades[0].entree_t == JOUR + pd.Timedelta(hours=7, minutes=15)
    assert trades[0].sortie_t == JOUR + pd.Timedelta(hours=22)


def test_parametre_absent_ou_invalide_arrete():
    df = _serie("07:00")
    s = Londres("15min")
    with pytest.raises(ValueError, match="paramètre manquant"):
        s.decider(df, {"ema": 200, "heure_sortie": 22}, 0)
    with pytest.raises(ValueError, match="objectif_r"):
        s.decider(df, {**PARAMS, "objectif_r": 0}, 0)
    with pytest.raises(ValueError, match="heure_sortie"):
        s.decider(df, {**PARAMS, "heure_sortie": 24}, 0)
    with pytest.raises(ValueError, match="ema"):
        s.decider(df, {**PARAMS, "ema": True}, 0)


def test_sortie_demandee_des_que_la_cloture_atteint_vingt_deux_heures():
    df = _serie("22:00")
    _range(df, 2010, 1990, 2000)
    _bougie(df, "07:00", 2008, 2012, 2007, 2012)
    s = Londres("15min")
    assert isinstance(s.decider(_jusqua(df, "07:00"), PARAMS, 0), Entree)
    assert s.decider(_jusqua(df, "21:30"), PARAMS, 1) is None
    assert s.decider(_jusqua(df, "21:45"), PARAMS, 1) == SORTIE


def test_moyenne_identique_a_pandas():
    cours = [10.0, 12.0, 11.0, 15.0, 14.0, 13.0, 18.0]
    ema = None
    for x in cours:
        ema = _accumuler(ema, x, 4)
    attendu = pd.Series(cours).ewm(span=4, adjust=False).mean().iloc[-1]
    assert math.isclose(ema, float(attendu))
