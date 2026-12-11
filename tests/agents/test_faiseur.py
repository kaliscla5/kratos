"""Faiseur minimal : une proposition, refuse live/ordre, lit prochaines, saute le déjà jugé."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from labo.agents.faiseur import (
    PropositionRefusee,
    construire_depuis_proche,
    generer_propositions,
    proposer,
    valider_proposition,
)

MAINTENANT = datetime(2026, 12, 6, 16, 0, tzinfo=UTC)


def _ecrire(chemin: Path, contenu) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")


def _proche(**kwargs):
    base = {
        "strategie_id": "pause-1j",
        "identite": "abc",
        "params": {"amplitude": 1.5, "pause": 3, "tenue": 3},
        "motif": "perte max 10,6 % > 10 % en recherche",
        "rang": "proche",
        "note": 0.9941,
        "suggestion": (
            "Variante de pause : stop plus près ou moins de trades "
            "pour tenir la perte max en recherche."
        ),
    }
    base.update(kwargs)
    return base


def _depot(tmp_path: Path, *, prochaines: list | None = None, verdicts: list | None = None) -> Path:
    (tmp_path / "labo" / "strategies").mkdir(parents=True)
    (tmp_path / "labo" / "strategies" / "CONTRAT.md").write_text("# contrat\n", encoding="utf-8")
    passage = {
        "horodatage": "2026-12-06T13:39:56+00:00",
        "prochaines": prochaines if prochaines is not None else [_proche()],
        "verdicts": verdicts or [],
        "labo_utile": {"prochaine_hypothese": "Variante de pause…"},
    }
    _ecrire(tmp_path / "labo" / "sorties" / "dernier_passage.json", passage)
    return tmp_path


def test_proposition_unique_depuis_prochaines(tmp_path):
    racine = _depot(tmp_path)
    prop = proposer(racine, maintenant=MAINTENANT)
    assert prop["strategie_id"] == "pause-1j"
    assert prop["famille"] == "pause"
    assert prop["params"] == {"amplitude": 1.5, "pause": 3, "tenue": 3}
    # Tenue avant amplitude : cran 5 (pausegain) entre 3 et 8 catalogue.
    assert prop["delta_grille"] == {"tenue": 5}
    assert prop["ordre"] is False and prop["live"] is False
    assert prop["role"] == "faiseur"
    assert "perte max" in prop["motif_source"]
    assert prop["source_horodatage_passage"] == "2026-12-06T13:39:56+00:00"
    assert prop["horodatage"] == "2026-12-06T16:00:00+00:00"
    for interdit in ("resultat_usd", "score", "recherche", "pnl", "sharpe"):
        assert interdit not in prop
    ecrit = json.loads((racine / "labo" / "sorties" / "proposition.json").read_text(encoding="utf-8"))
    assert ecrit == prop


def test_saute_amplitude_deja_jugee(tmp_path):
    """Ne repropose pas un mort ; saute aussi les cousins pause* (ex. pausestop)."""
    base = {"pause": 3, "tenue": 3}
    juges = [
        {"strategie_id": "pause-1j", "params": {**base, "amplitude": amp}, "verdict": "jetee"}
        for amp in (1.4, 1.3, 1.2, 1.1, 1.25, 1.0)
    ]
    juges.append({
        "strategie_id": "pausestop-1j",
        "params": {**base, "amplitude": 1.25},
        "verdict": "jetee",
    })
    racine = _depot(tmp_path, verdicts=juges)
    prop = proposer(racine, maintenant=MAINTENANT)
    # Leviers tenue/pause avant amp : cran tenue 5 inédit même si amp morts.
    assert prop["delta_grille"] == {"tenue": 5}
    proposes = {**prop["params"], **prop["delta_grille"]}
    assert proposes["amplitude"] == 1.5
    assert proposes["tenue"] == 5


def test_saute_cousin_pausestop_meme_params(tmp_path):
    """pausestop a déjà jugé amp 1.25 — ne pas le rejouer sous pause-1j."""
    racine = _depot(tmp_path)
    _ecrire(tmp_path / "labo" / "sorties" / "registre" / "verdicts.json", [
        {
            "strategie_id": "pausestop-1j",
            "params": {"amplitude": 1.25, "pause": 3, "tenue": 3},
            "verdict": "jetee",
            "motif": "recherche en perte",
        },
    ])
    prop = proposer(racine, maintenant=MAINTENANT)
    assert prop["delta_grille"] == {"tenue": 5}


def test_priorite_tenue_avant_amplitude(tmp_path):
    """Ne pas rejouer amp tant qu'un cran tenue/pause inédit existe."""
    racine = _depot(tmp_path)
    prop = proposer(racine, maintenant=MAINTENANT)
    assert "amplitude" not in prop["delta_grille"]
    assert prop["delta_grille"] == {"tenue": 5}


def test_refuse_live_et_ordre():
    base = {
        "strategie_id": "pause-1j",
        "famille": "pause",
        "params": {"pause": 3},
        "delta_grille": {},
        "motif": "x",
        "ordre": False,
        "live": False,
    }
    with pytest.raises(PropositionRefusee, match="live"):
        valider_proposition({**base, "live": True})
    with pytest.raises(PropositionRefusee, match="ordre"):
        valider_proposition({**base, "ordre": True})


def test_refuse_champs_pnl_inventes():
    with pytest.raises(PropositionRefusee, match="interdits"):
        valider_proposition({
            "strategie_id": "pause-1j",
            "params": {},
            "resultat_usd": 12.3,
            "ordre": False,
            "live": False,
        })
    with pytest.raises(PropositionRefusee, match="un seul levier"):
        valider_proposition({
            "strategie_id": "pause-1j",
            "params": {"a": 1},
            "delta_grille": {"amplitude": 1.0, "tenue": 3},
            "ordre": False,
            "live": False,
        })


def test_lit_prochaines_pas_labo_utile_seul(tmp_path):
    racine = _depot(tmp_path, prochaines=[])
    with pytest.raises(PropositionRefusee, match="prochaines"):
        proposer(racine, maintenant=MAINTENANT)


def test_construire_ne_copie_pas_les_notes_marche():
    proche = {
        "strategie_id": "tjr-15min",
        "params": {"swing": 5, "objectif_r": 2.0},
        "motif": "recherche en perte",
        "suggestion": "Variante de tjr : resserrer les entrées",
        "note": 0.8,
        "resultat_usd": 999,
    }
    prop = construire_depuis_proche(
        proche, horodatage_passage="t", maintenant=MAINTENANT
    )
    assert "resultat_usd" not in prop
    assert prop["strategie_id"] == "tjr-15min"
    assert prop["famille"] == "tjr"
    assert len(prop["delta_grille"]) <= 1


def test_delta_hors_pause_objectif_r():
    """Familles session : paliers objectif_r / ema disponibles."""
    proche = {
        "strategie_id": "londres-15min",
        "params": {"ema": 200, "objectif_r": 1.5, "heure_sortie": 22},
        "motif": "perte max 11 % > 9 % en recherche",
        "suggestion": (
            "Variante de londres : stop plus près ou moins de trades "
            "pour tenir la perte max en recherche."
        ),
    }
    prop = construire_depuis_proche(
        proche, horodatage_passage="t", maintenant=MAINTENANT
    )
    assert prop["strategie_id"] == "londres-15min"
    assert len(prop["delta_grille"]) == 1
    cle = next(iter(prop["delta_grille"]))
    assert cle in {"objectif_r", "ema", "heure_sortie"}


def test_passe_a_la_prochaine_si_tous_crans_epuises(tmp_path):
    params = {"amplitude": 1.5, "pause": 3, "tenue": 3}
    juges = [
        {"strategie_id": "pause-1j", "params": {**params, "amplitude": amp}, "verdict": "jetee"}
        for amp in (1.4, 1.3, 1.2, 1.1, 1.25, 1.0, 0.5)
    ]
    # Candidats restants typiques : pause plus longue / tenue plus haute (dont cran 5).
    juges += [
        {"strategie_id": "pause-1j", "params": {**params, "pause": 5}, "verdict": "jetee"},
        {"strategie_id": "pause-1j", "params": {**params, "pause": 10}, "verdict": "jetee"},
        {"strategie_id": "pause-1j", "params": {**params, "pause": 20}, "verdict": "jetee"},
        {"strategie_id": "pause-1j", "params": {**params, "tenue": 5}, "verdict": "jetee"},
        {"strategie_id": "pause-1j", "params": {**params, "tenue": 8}, "verdict": "jetee"},
        {"strategie_id": "pause-1j", "params": {**params, "tenue": 13}, "verdict": "jetee"},
        {"strategie_id": "pause-1j", "params": {**params, "amplitude": 1.5}, "verdict": "jetee"},
    ]
    racine = _depot(
        tmp_path,
        prochaines=[
            _proche(),
            _proche(
                strategie_id="pause-1h",
                identite="def",
                params={"amplitude": 1.5, "pause": 10, "tenue": 8},
                motif="perte max 22 %",
            ),
        ],
        verdicts=juges,
    )
    prop = proposer(racine, maintenant=MAINTENANT)
    assert prop["strategie_id"] == "pause-1h"
    assert len(prop["delta_grille"]) == 1


def test_amp_morte_1j_passe_a_prochaine_tenue(tmp_path):
    """pause*-1j : ne pas rejouer amp ; passer à un cousin avec tenue inédite."""
    params = {"amplitude": 1.5, "pause": 3, "tenue": 3}
    juges = [
        {"strategie_id": "pause-1j", "params": {**params, "tenue": t}, "verdict": "jetee"}
        for t in (5, 8, 13)
    ] + [
        {"strategie_id": "pause-1j", "params": {**params, "pause": p}, "verdict": "jetee"}
        for p in (5, 10, 20)
    ] + [
        # Amp déjà serrée / morte — ne doit pas sortir amplitude=1.1.
        {"strategie_id": "pausestop-1j", "params": {**params, "amplitude": 1.4}, "verdict": "jetee"},
    ]
    racine = _depot(
        tmp_path,
        prochaines=[
            _proche(),
            _proche(
                strategie_id="pauseproche-1j",
                identite="xyz",
                params={"amplitude": 1.4, "pause": 3, "tenue": 3},
                motif="perte max 10 %",
            ),
        ],
        verdicts=juges,
    )
    prop = proposer(racine, maintenant=MAINTENANT)
    assert prop["strategie_id"] == "pauseproche-1j"
    assert prop["delta_grille"] == {"tenue": 5}
    assert "amplitude" not in prop["delta_grille"]


def test_tous_crans_tenue_superieurs(tmp_path):
    """Après tenue=5 jugée, proposer tenue=8 (pas seulement le cran suivant une fois)."""
    params = {"amplitude": 1.5, "pause": 3, "tenue": 3}
    racine = _depot(
        tmp_path,
        verdicts=[
            {"strategie_id": "pausetenue-1j", "params": {**params, "tenue": 5}, "verdict": "confirmee"},
        ],
    )
    prop = proposer(racine, maintenant=MAINTENANT)
    assert prop["delta_grille"] == {"tenue": 8}


def test_delta_cible_hasard_priorise_objectif():
    """Rejet hasard V4 → levier filtre/objectif, pas seulement stop."""
    proche = {
        "strategie_id": "londres-15min",
        "identite": "h",
        "params": {"ema": 200, "objectif_r": 1.5, "heure_sortie": 22},
        "motif": "part de hasard 40/100 > 0,15",
        "suggestion": (
            "Variante de londres : changer un filtre d'entrée ou l'objectif "
            "(un seul levier) pour sortir du profil trop proche du hasard, "
            "sans toucher à la barre."
        ),
    }
    prop = construire_depuis_proche(
        proche, horodatage_passage="t", maintenant=MAINTENANT
    )
    assert prop["live"] is False and prop["ordre"] is False
    assert len(prop["delta_grille"]) == 1
    cle = next(iter(prop["delta_grille"]))
    assert cle in {"objectif_r", "ema", "heure_sortie"}


def test_delta_cible_trades_assouplit():
    proche = {
        "strategie_id": "pause-1j",
        "params": {"amplitude": 1.5, "pause": 3, "tenue": 3},
        "motif": "moins de 40 trades en recherche",
        "suggestion": (
            "Variante de pause : assouplir légèrement le filtre "
            "d'entrée pour atteindre le minimum de trades de la barre (la barre ne change pas)."
        ),
    }
    prop = construire_depuis_proche(
        proche, horodatage_passage="t", maintenant=MAINTENANT
    )
    assert prop["delta_grille"] == {"pause": 5}


def test_generer_propositions_evite_cousins_et_limite():
    prochaines = [
        {
            "strategie_id": "pausegain-1j",
            "identite": "a",
            "params": {"amplitude": 1.8, "pause": 3, "tenue": 5},
            "motif": "perte max 10,2 % > 9 % en recherche",
            "suggestion": (
                "Variante de pausegain : stop plus près ou moins de trades "
                "pour tenir la perte max en recherche."
            ),
        },
        {
            "strategie_id": "londres-15min",
            "identite": "b",
            "params": {"ema": 200, "objectif_r": 1.5, "heure_sortie": 22},
            "motif": "part de hasard 22/100 > 0,15",
            "suggestion": (
                "Variante de londres : changer un filtre d'entrée ou l'objectif "
                "pour sortir du profil trop proche du hasard."
            ),
        },
        {
            "strategie_id": "tjr-15min",
            "identite": "c",
            "params": {"swing": 8, "objectif_r": 2.0, "breakeven_r": 1.0},
            "motif": "moins de 40 trades en recherche",
            "suggestion": (
                "Variante de tjr : assouplir légèrement le filtre "
                "d'entrée pour atteindre le minimum de trades de la barre."
            ),
        },
    ]
    # Cousin pause* déjà jugé pour le premier cran tenue typique.
    deja = {
        ("pausegain-1j", (("amplitude", 1.8), ("pause", 3.0), ("tenue", 3.0))),
        ("pausegaintenue3-1j", (("amplitude", 1.8), ("pause", 3.0), ("tenue", 3.0))),
    }
    lot = generer_propositions(
        prochaines,
        horodatage_passage="t",
        maintenant=MAINTENANT,
        deja_juges=deja,
        limite=2,
    )
    assert len(lot) == 2
    assert all(p["live"] is False and p["ordre"] is False for p in lot)
    sids = {p["strategie_id"] for p in lot}
    assert len(sids) == 2  # diversité : deux rejets distincts
    # Aucun point du lot ne rejoue le cousin tenue=3 déjà vu.
    for p in lot:
        finals = {**p["params"], **p["delta_grille"]}
        if p["strategie_id"].startswith("pause"):
            assert not (
                finals.get("amplitude") == 1.8
                and finals.get("pause") == 3
                and finals.get("tenue") == 3
            )
