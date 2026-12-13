"""Taux de surapprentissage : IS+ qui tombent OOS, sans invention."""

from labo.juge.surapprentissage import mesurer_surapprentissage


def _v(is_usd, oos_usd, verdict="jetee"):
    return {
        "verdict": verdict,
        "recherche": {"resultat_usd": is_usd, "trades": 40},
        "validation": {"resultat_usd": oos_usd, "trades": 40},
    }


def test_sans_verdicts_taux_null():
    assert mesurer_surapprentissage(None)["taux"] is None
    assert mesurer_surapprentissage([])["taux"] is None
    assert mesurer_surapprentissage([])["is_positifs"] == 0


def test_taux_is_plus_qui_tombent_oos():
    """3 IS+ dont 2 tombent OOS → taux 2/3."""
    out = mesurer_surapprentissage([
        _v(100, -10),
        _v(50, 0),
        _v(80, 40),
        _v(-5, 20),  # pas IS+
        {"recherche": {"resultat_usd": 10}, "validation": {}},  # OOS absent → ignoré
    ])
    assert out["is_positifs"] == 3
    assert out["tombes"] == 2
    assert out["taux"] == round(2 / 3, 4)


def test_aucun_is_positif():
    out = mesurer_surapprentissage([_v(-1, -2), _v(0, 5)])
    assert out["is_positifs"] == 0
    assert out["tombes"] == 0
    assert out["taux"] is None


def test_definition_stable():
    out = mesurer_surapprentissage([_v(1, 1)])
    assert "IS+" in out["definition"]
    assert "OOS" in out["definition"]
