from typing import ClassVar

import numpy as np
import pandas as pd
import pytest

from labo.donnees.stockage import COLONNES
from labo.juge.zones import juger_essai
from labo.moteur.couts import Couts
from labo.strategies.base import SORTIE, Entree, Strategie

BARRE = {
    "version": 1,
    "compte": 10_000,
    "risque": 0.01,
    "perte_max_pct": 10,
    "trades_min": 30,
    "resultat_min_usd": 0,
    "source_recherche_validation": "tradelocker",
}
COUTS = Couts({h: 0.0 for h in range(24)}, 0.0, 0.0, 0.0)


class AllerRetour(Strategie):
    """Entre à l'achat dès qu'elle est à plat, ressort à la clôture suivante. Stop à 2 USD."""

    id = "aller-retour"
    description = "Stratégie de test."
    grille: ClassVar[dict] = {}

    def decider(self, bougies, params, en_position):
        if en_position:
            return SORTIE
        return Entree(+1, stop=bougies["c"].iloc[-1] - 2)


class Plante(AllerRetour):
    def decider(self, bougies, params, en_position):
        raise ValueError("boum")


def _zone(variations, debut="2025-01-07 10:00"):
    """Une bougie de décision (plate) puis une bougie de trade de la variation donnée, par trade."""
    deltas = [d for v in variations for d in (0.0, v)] + [0.0]
    lignes, prix = [], 2000.0
    for d in deltas:
        o, c = prix, prix + d
        lignes.append((o, max(o, c), min(o, c), c))
        prix = c
    df = pd.DataFrame(lignes, columns=["o", "h", "l", "c"], dtype=float)
    df.insert(0, "t", pd.date_range(debut, periods=len(lignes), freq="1h", tz="UTC"))
    df["bid_c"] = np.nan
    df["ask_c"] = np.nan
    return df[COLONNES]


def _juger(recherche, validation, strategie=None):
    zones = {"recherche": _zone(recherche), "validation": _zone(validation, "2025-03-03 10:00")}
    return juger_essai(zones, strategie or AllerRetour("1h"), {"a": 1}, COUTS, BARRE)


def test_garde_exige_les_deux_zones_en_gain():
    garde = _juger([1.0] * 40, [1.0] * 35)
    assert garde["garde"] is True
    assert garde["recherche"]["trades"] >= 30 and garde["validation"]["trades"] >= 30
    assert garde["score"] == min(garde["recherche"]["resultat_usd"], garde["validation"]["resultat_usd"])
    assert garde["strategie"] == "aller-retour"
    assert garde["params"] == {"a": 1}
    assert len(garde["identite"]) == 64

    jete = _juger([1.0] * 40, [-1.0] * 35)
    assert jete["garde"] is False
    assert jete["score"] is None
    assert jete["motif"] == "validation en perte"


def test_moins_de_30_trades_jete_avec_motif():
    essai = _juger([1.0] * 20, [1.0] * 40)
    assert essai["garde"] is False
    assert essai["motif"] == "moins de 30 trades en recherche"


def test_perte_max_depassee_jete():
    essai = _juger([1.0] * 40, [-1.0] * 25 + [1.0] * 60)
    assert essai["validation"]["resultat_usd"] > 0
    assert essai["validation"]["perte_max_pct"] > 10
    assert essai["garde"] is False
    pm = f"{essai['validation']['perte_max_pct']:.1f}".replace(".", ",")
    assert essai["motif"] == f"perte max {pm} % > 10 % en validation"


def test_gain_sous_plancher_jete():
    """Vert mince refusé quand la barre fixe resultat_min_usd."""
    barre = {**BARRE, "resultat_min_usd": 50_000}
    zones = {"recherche": _zone([1.0] * 40), "validation": _zone([1.0] * 40, "2025-03-03 10:00")}
    essai = juger_essai(zones, AllerRetour("1h"), {"a": 1}, COUTS, barre)
    assert essai["garde"] is False
    assert essai["recherche"]["resultat_usd"] > 0
    assert essai["recherche"]["resultat_usd"] < 50_000
    assert "USD en recherche" in essai["motif"]
    assert "50000" in essai["motif"].replace(" ", "")


def test_zone_sans_trade_jete_sans_planter():
    zones = {"recherche": _zone([1.0] * 40), "validation": _zone([])[:1]}
    essai = juger_essai(zones, AllerRetour("1h"), {}, COUTS, BARRE)
    assert essai["validation"]["trades"] == 0
    assert essai["garde"] is False
    assert essai["motif"] == "moins de 30 trades en validation"

    vide = {"recherche": _zone([1.0] * 40), "validation": _zone([])[:0]}
    essai = juger_essai(vide, AllerRetour("1h"), {}, COUTS, BARRE)
    assert essai["garde"] is False
    assert essai["motif"] == "moins de 30 trades en validation"


def test_strategie_qui_plante_jetee_avec_motif():
    essai = _juger([1.0] * 40, [1.0] * 40, Plante("1h"))
    assert essai["garde"] is False
    assert essai["score"] is None
    assert essai["motif"] == "la stratégie a planté : boum"


def test_strategie_sans_stop_jetee_avec_motif():
    class SansStop(AllerRetour):
        def decider(self, bougies, params, en_position):
            return Entree(+1, stop=bougies["c"].iloc[-1] + 1)

    essai = _juger([1.0] * 40, [1.0] * 40, SansStop("1h"))
    assert essai["garde"] is False
    assert essai["motif"].startswith("la stratégie a planté : stop ")


def test_zone_absente_arrete_le_passage():
    with pytest.raises(KeyError):
        juger_essai({"recherche": _zone([1.0] * 40)}, AllerRetour("1h"), {}, COUTS, BARRE)
    with pytest.raises(KeyError):
        juger_essai(
            {"recherche": _zone([1.0] * 40), "validation": _zone([1.0] * 40)},
            AllerRetour("1h"), {}, COUTS, {k: v for k, v in BARRE.items() if k != "risque"},
        )
