from labo.juge.iteration import est_rejet_iterable, prochaines, resume_utile
from labo.juge.proximite import proximite

BARRE = {"trades_min": 30, "perte_max_pct": 10, "resultat_min_usd": 0}


def _essai(recherche, validation, garde=False, motif="x"):
    return {
        "garde": garde,
        "motif": motif,
        "recherche": recherche,
        "validation": validation,
    }


def _mesures(trades, gain, dd):
    return {"trades": trades, "resultat_usd": gain, "perte_max_pct": dd}


def test_garde_a_le_rang_garde():
    p = proximite(_essai(_mesures(40, 100, 5), _mesures(40, 80, 4), garde=True, motif="gardé"), BARRE)
    assert p["rang"] == "garde"
    assert p["note"] == 1.0


def test_proche_quand_presque_la_barre():
    # Recherche légère perte, validation OK — cas type « tjr près ».
    p = proximite(
        _essai(_mesures(40, -50, 6), _mesures(40, 200, 5), motif="recherche en perte"),
        BARRE,
    )
    assert p["rang"] in ("proche", "loin")
    assert p["note"] > 0.35
    assert p["recherche"]["ok_gain"] is False
    assert p["validation"]["ok_gain"] is True


def test_mort_sans_trades():
    p = proximite(
        _essai(_mesures(0, 0, 0), _mesures(0, 0, 0), motif="moins de 30 trades en recherche"),
        BARRE,
    )
    assert p["rang"] == "mort"


def test_prochaines_priorise_les_proches():
    verdicts = [
        {
            "identite": "a", "strategie_id": "tjr-15min", "params": {},
            "verdict": "jetee", "motif": "recherche en perte",
            "recherche": _mesures(40, -10, 5), "validation": _mesures(40, 100, 4),
        },
        {
            "identite": "b", "strategie_id": "orc-15min", "params": {},
            "verdict": "jetee", "motif": "moins de 30 trades en recherche",
            "recherche": _mesures(2, 0, 0), "validation": _mesures(2, 0, 0),
        },
    ]
    prox = {v["identite"]: proximite(v, BARRE) for v in verdicts}
    suite = prochaines(verdicts, prox)
    assert suite[0]["identite"] == "a"
    assert "Variante" in suite[0]["suggestion"]
    labo = resume_utile(verdicts, prox, suite)
    assert labo["essais"] == 2
    assert "prochaine_hypothese" in labo
    assert labo["par_rang"]["mort"] >= 1


def test_prochaines_diversifie_par_racine():
    """pause* ultra-proches : jusqu'à 4 ; le reste reste plafonné à 2 + multi-famille."""
    verdicts = []
    for i in range(6):
        verdicts.append({
            "identite": f"p{i}", "strategie_id": "pausegain-1j",
            "params": {"amplitude": 1.8, "pause": 3, "tenue": 5 + i},
            "verdict": "jetee", "motif": "perte max 9,3 % > 9 % en recherche",
            "recherche": _mesures(40, 100, 9.2), "validation": _mesures(40, 80, 5),
        })
    verdicts.append({
        "identite": "l1", "strategie_id": "londres-15min",
        "params": {"ema": 200, "objectif_r": 1.5, "heure_sortie": 22},
        "verdict": "jetee", "motif": "recherche en perte",
        "recherche": _mesures(40, -10, 5), "validation": _mesures(40, 100, 4),
    })
    verdicts.append({
        "identite": "b1", "strategie_id": "barre-1j",
        "params": {"fenetre": 20, "tenue": 8},
        "verdict": "jetee", "motif": "perte max 12 % > 10 % en recherche",
        "recherche": _mesures(40, 50, 8), "validation": _mesures(40, 40, 6),
    })
    prox = {v["identite"]: proximite(v, BARRE) for v in verdicts}
    suite = prochaines(verdicts, prox)
    racines = [s["strategie_id"].rsplit("-", 1)[0] for s in suite]
    n_pause = sum(1 for r in racines if r.startswith("pause"))
    assert 2 <= n_pause <= 4  # boost ultra-proches, pas monopole total
    assert any(r.startswith("londres") for r in racines)
    assert any(r.startswith("barre") for r in racines)
    assert len(suite) <= 16


def test_est_rejet_iterable_dd_hasard_trades():
    assert est_rejet_iterable({
        "verdict": "jetee", "motif": "perte max 10,2 % > 9 % en recherche",
    })
    assert est_rejet_iterable({
        "verdict": "jetee", "motif": "moins de 40 trades en recherche",
    })
    assert est_rejet_iterable({
        "verdict": "gardee", "motif": "part de hasard 40/100 > 0,15",
    })
    assert est_rejet_iterable({
        "verdict": "retenue", "motif": "perte max 9,5 % > 9 % au coffre",
    })
    assert not est_rejet_iterable({
        "verdict": "gardee", "motif": "gardé",
    })
    assert not est_rejet_iterable({
        "verdict": "confirmee", "motif": "coffre en gain",
    })


def test_prochaines_inclut_hasard_et_retenue():
    """Hasard-gardee et retenue coffre alimentent Faiseur (pas seulement jetee)."""
    verdicts = [
        {
            "identite": "h1", "strategie_id": "londres-15min",
            "params": {"ema": 200, "objectif_r": 1.5, "heure_sortie": 22},
            "verdict": "gardee", "motif": "part de hasard 40/100 > 0,15",
            "recherche": _mesures(50, 200, 5), "validation": _mesures(45, 180, 4),
        },
        {
            "identite": "r1", "strategie_id": "pausegain-1j",
            "params": {"amplitude": 1.8, "pause": 3, "tenue": 5},
            "verdict": "retenue", "motif": "perte max 9,5 % > 9 % au coffre",
            "recherche": _mesures(50, 200, 5), "validation": _mesures(45, 180, 4),
        },
        {
            "identite": "ok", "strategie_id": "tjr-15min",
            "params": {"swing": 5, "objectif_r": 2.0},
            "verdict": "confirmee", "motif": "coffre en gain",
            "recherche": _mesures(50, 200, 5), "validation": _mesures(45, 180, 4),
        },
    ]
    prox = {
        v["identite"]: proximite(
            {
                "garde": v["verdict"] != "jetee",
                "motif": v["motif"],
                "recherche": v["recherche"],
                "validation": v["validation"],
            },
            BARRE,
        )
        for v in verdicts
    }
    suite = prochaines(verdicts, prox)
    ids = {c["identite"] for c in suite}
    assert "h1" in ids and "r1" in ids
    assert "ok" not in ids
    hasard = next(c for c in suite if c["identite"] == "h1")
    assert "hasard" in hasard["suggestion"].lower()
    assert hasard["rang"] == "proche"  # pas bloqué en rang garde
