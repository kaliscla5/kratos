import json
from datetime import date, datetime, timezone

import pytest

from labo.donnees.calendrier import charger_calendrier
from labo.donnees.collecter import choisir_depuis, collecter, rafraichir_jour_ouvert, resumer
import pandas as pd

from labo.donnees.stockage import ecrire_jour, jours_stockes, lire
from labo.donnees.tradelocker_source import SourceTradeLocker
from tests.donnees.faux_client import FauxClient

UTC = timezone.utc
CAL = charger_calendrier()


def _fichiers(racine):
    return sorted((str(f.relative_to(racine)), f.read_bytes()) for f in racine.rglob("*") if f.is_file())


def test_jour_non_clos_pas_ecrit(tmp_path):
    source = SourceTradeLocker(FauxClient())
    # Mercredi 8 janvier 2025 à midi : le 8 n'est pas clos, le 7 l'est.
    rapport = collecter(source, tmp_path, "tl", datetime(2025, 1, 8, 12, 0, tzinfo=UTC), CAL, date(2025, 1, 7))
    assert jours_stockes(tmp_path, "tl") == [date(2025, 1, 7)]
    assert [j["jour"] for j in rapport["jours"]] == ["2025-01-07"]
    assert rapport["jours"][0]["bougies"] > 1000


def test_dernier_jour_incomplet_est_complete(tmp_path):
    source = SourceTradeLocker(FauxClient())
    collecter(source, tmp_path, "tl", datetime(2025, 1, 8, 12, 0, tzinfo=UTC), CAL, date(2025, 1, 7))
    jour = date(2025, 1, 7)
    complet = lire(tmp_path, "tl", pd.Timestamp(jour, tz="UTC"), pd.Timestamp(jour, tz="UTC") + pd.Timedelta(days=1))
    # Fichier écrit avant la fin du jour (ancien rafraîchissement intraday).
    assert ecrire_jour(tmp_path, "tl", jour, complet.iloc[:600], remplacer=True)

    rapport = collecter(source, tmp_path, "tl", datetime(2025, 1, 9, 1, 0, tzinfo=UTC), CAL, date(2025, 1, 8))
    assert [j["jour"] for j in rapport["jours"]] == ["2025-01-07", "2025-01-08"]
    assert rapport["jours"][0]["ecrit"] is True
    relu = lire(tmp_path, "tl", pd.Timestamp(jour, tz="UTC"), pd.Timestamp(jour, tz="UTC") + pd.Timedelta(days=1))
    assert len(relu) == len(complet)

    # Le jour complet n'est plus repris.
    rapport = collecter(source, tmp_path, "tl", datetime(2025, 1, 9, 2, 0, tzinfo=UTC), CAL, date(2025, 1, 9))
    assert rapport["jours"] == []


def test_relance_ne_duplique_rien(tmp_path):
    source = SourceTradeLocker(FauxClient())
    maintenant = datetime(2025, 1, 9, 1, 0, tzinfo=UTC)
    premier = collecter(source, tmp_path, "tl", maintenant, CAL, date(2025, 1, 6))
    avant = _fichiers(tmp_path)
    second = collecter(source, tmp_path, "tl", maintenant, CAL, date(2025, 1, 6))
    assert _fichiers(tmp_path) == avant
    assert len(premier["jours"]) == 3 and second["jours"] == []
    total = len(lire(tmp_path, "tl", datetime(2025, 1, 6, tzinfo=UTC), maintenant))
    assert total == sum(j["bougies"] for j in premier["jours"])


def test_echec_source_ne_modifie_rien(tmp_path):
    client = FauxClient()
    source = SourceTradeLocker(client)
    appels = []
    vrai = client.get_price_history

    def capricieux(*a, **k):
        appels.append(1)
        if len(appels) > 3:  # le premier jour passe, le second échoue
            raise RuntimeError("réseau coupé")
        return vrai(*a, **k)

    client.get_price_history = capricieux
    with pytest.raises(RuntimeError):
        collecter(source, tmp_path, "tl", datetime(2025, 1, 9, 1, 0, tzinfo=UTC), CAL, date(2025, 1, 6))
    assert jours_stockes(tmp_path, "tl") == [date(2025, 1, 6)]


def test_depuis_remonte_au_plancher_de_la_sonde():
    maintenant = datetime(2026, 12, 2, 12, tzinfo=UTC)
    stockes = [date(2026, 11, 2), date(2026, 12, 1)]
    assert choisir_depuis(stockes, maintenant, date(2023, 3, 2)) == date(2023, 3, 2)
    assert choisir_depuis(stockes, maintenant, None) == date(2026, 12, 2)
    assert choisir_depuis([], maintenant, None) == date(2026, 11, 2)


def test_samedi_ignore_et_jour_vide_signale_sans_ecrire(tmp_path):
    source = SourceTradeLocker(FauxClient(premiere_bougie="2025-01-07"))
    # Vendredi 3 au lundi 6 : le vendredi est vide à la source, le samedi est fermé.
    rapport = collecter(source, tmp_path, "tl", datetime(2025, 1, 5, 12, 0, tzinfo=UTC), CAL, date(2025, 1, 3))
    assert jours_stockes(tmp_path, "tl") == []
    assert [(j["jour"], j["bougies"], j["ecrit"]) for j in rapport["jours"]] == [("2025-01-03", 0, False)]
    assert rapport["jours"][0]["trous"][0]["minutes"] > 0


def test_resume_cumule(tmp_path):
    source = SourceTradeLocker(FauxClient())
    maintenant = datetime(2025, 1, 8, 1, 0, tzinfo=UTC)
    rapport = collecter(source, tmp_path, "tl", maintenant, CAL, date(2025, 1, 6))
    precedent = {"sources": {"tl": {"trous": [{"debut": "x", "fin": "y", "minutes": 2}], "ecartees": 4}}}
    res = resumer(tmp_path, "tl", rapport, precedent, maintenant)
    s = res["sources"]["tl"]
    assert (s["premier"], s["dernier"], s["jours"]) == ("2025-01-06", "2025-01-07", 2)
    assert s["bougies"] == len(lire(tmp_path, "tl", datetime(2025, 1, 6, tzinfo=UTC), maintenant))
    assert s["trous"][0] == {"debut": "x", "fin": "y", "minutes": 2} and s["ecartees"] == 4
    assert res["dernier_cours"]["t"].startswith("2025-01-07T23:59")
    assert isinstance(res["texte"], str) and res["horodatage"]
    json.dumps(res)


def test_jour_complet_sans_trou_meme_si_collecte_plus_tard(tmp_path):
    source = SourceTradeLocker(FauxClient())
    rapport = collecter(source, tmp_path, "tl", datetime(2025, 1, 9, 1, 0, tzinfo=UTC), CAL, date(2025, 1, 6))
    assert [j["trous"] for j in rapport["jours"]] == [[], [], []]


def test_heure_manquante_dans_un_jour_est_signalee(tmp_path):
    source = SourceTradeLocker(FauxClient(trou_heure_ny=10))
    rapport = collecter(source, tmp_path, "tl", datetime(2025, 1, 9, 1, 0, tzinfo=UTC), CAL, date(2025, 1, 7))
    trous = [t for j in rapport["jours"] for t in j["trous"]]
    assert [t["minutes"] for t in trous] == [60, 60]


def test_rafraichir_jour_ouvert_ecrit_la_seance(tmp_path):
    """Jour UTC non clos : minutes écrites pour le papier (remplace si plus de data)."""
    source = SourceTradeLocker(FauxClient())
    maintenant = datetime(2025, 1, 8, 15, 0, tzinfo=UTC)
    premier = rafraichir_jour_ouvert(source, tmp_path, "tl", maintenant, CAL)
    assert premier is not None
    assert premier["ouvert"] is True
    assert premier["ecrit"] is True
    assert premier["bougies"] > 0
    assert jours_stockes(tmp_path, "tl") == [date(2025, 1, 8)]
    # Même horodatage → pas de réécriture inutile.
    second = rafraichir_jour_ouvert(source, tmp_path, "tl", maintenant, CAL)
    assert second["ecrit"] is False
    # Plus tard dans la séance → plus de minutes → réécrit.
    plus_tard = rafraichir_jour_ouvert(
        source, tmp_path, "tl", datetime(2025, 1, 8, 18, 0, tzinfo=UTC), CAL
    )
    assert plus_tard["ecrit"] is True
    assert plus_tard["bougies"] > premier["bougies"]
