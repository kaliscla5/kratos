from labo.juge.iteration import prochaines, resume_utile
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
    """pause* ne monopolise plus la file : max 2 par racine, limite 12."""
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
    assert sum(1 for r in racines if r.startswith("pause")) <= 2
    assert any(r.startswith("londres") for r in racines)
    assert any(r.startswith("barre") for r in racines)
    assert len(suite) <= 12
