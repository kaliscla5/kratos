from datetime import date, datetime, timezone

import pandas as pd
import pytest

from labo.donnees import stockage
from labo.donnees.stockage import COLONNES, ecrire_jour, jours_stockes, lire


def _bougies(jour: date, minutes: list[int], base: float = 2000.0) -> pd.DataFrame:
    t = [
        pd.Timestamp(datetime(jour.year, jour.month, jour.day, m // 60, m % 60, tzinfo=timezone.utc))
        for m in minutes
    ]
    n = len(t)
    return pd.DataFrame(
        {
            "t": pd.Series(t, dtype="datetime64[ns, UTC]"),
            "o": [base + i for i in range(n)],
            "h": [base + i + 1 for i in range(n)],
            "l": [base + i - 1 for i in range(n)],
            "c": [base + i + 0.5 for i in range(n)],
            "bid_c": [float("nan")] * n,
            "ask_c": [float("nan")] * n,
        }
    )[COLONNES]


def test_ecrire_puis_lire_rend_les_memes_bougies(tmp_path):
    jour = date(2026, 3, 2)
    bougies = _bougies(jour, [0, 1, 2])
    assert ecrire_jour(tmp_path, "tl", jour, bougies) is True
    assert (tmp_path / "xauusd" / "tl" / "2026" / "2026-03-02.parquet").exists()
    lu = lire(tmp_path, "tl", datetime(2026, 3, 2, tzinfo=timezone.utc), datetime(2026, 3, 3, tzinfo=timezone.utc))
    pd.testing.assert_frame_equal(lu, bougies)
    assert jours_stockes(tmp_path, "tl") == [jour]


def test_ecrire_jour_existant_retourne_false_et_ne_touche_pas_le_fichier(tmp_path):
    jour = date(2026, 3, 2)
    ecrire_jour(tmp_path, "tl", jour, _bougies(jour, [0, 1]))
    fichier = tmp_path / "xauusd" / "tl" / "2026" / "2026-03-02.parquet"
    avant = fichier.read_bytes()
    assert ecrire_jour(tmp_path, "tl", jour, _bougies(jour, [5, 6, 7], base=3000.0)) is False
    assert fichier.read_bytes() == avant


def test_ecrire_jour_remplacer_autorise_pour_completer_un_jour(tmp_path):
    jour = date(2026, 3, 2)
    ecrire_jour(tmp_path, "tl", jour, _bougies(jour, [0, 1]))
    fichier = tmp_path / "xauusd" / "tl" / "2026" / "2026-03-02.parquet"
    avant = fichier.read_bytes()
    assert ecrire_jour(tmp_path, "tl", jour, _bougies(jour, [0, 1, 2], base=3000.0), remplacer=True) is True
    assert fichier.read_bytes() != avant
    lu = lire(tmp_path, "tl", datetime(2026, 3, 2, tzinfo=timezone.utc), datetime(2026, 3, 3, tzinfo=timezone.utc))
    assert len(lu) == 3
    assert float(lu.iloc[0]["o"]) == 3000.0


def test_bougie_hors_du_jour_refusee(tmp_path):
    jour = date(2026, 3, 2)
    bougies = _bougies(jour, [0, 1])
    bougies.loc[1, "t"] = pd.Timestamp(datetime(2026, 3, 3, 0, 0, tzinfo=timezone.utc))
    with pytest.raises(ValueError):
        ecrire_jour(tmp_path, "tl", jour, bougies)
    assert jours_stockes(tmp_path, "tl") == []


def test_colonnes_inattendues_refusees(tmp_path):
    jour = date(2026, 3, 2)
    with pytest.raises(ValueError):
        ecrire_jour(tmp_path, "tl", jour, _bougies(jour, [0]).drop(columns=["bid_c"]))


def test_lire_sur_plusieurs_jours_trie_et_borne(tmp_path):
    j1, j2 = date(2026, 3, 2), date(2026, 3, 3)
    # écrit dans le désordre : le jour 2 d'abord
    ecrire_jour(tmp_path, "tl", j2, _bougies(j2, [0, 1, 2]))
    ecrire_jour(tmp_path, "tl", j1, _bougies(j1, [1438, 1439]))
    assert jours_stockes(tmp_path, "tl") == [j1, j2]
    debut = datetime(2026, 3, 2, 23, 59, tzinfo=timezone.utc)
    fin = datetime(2026, 3, 3, 0, 2, tzinfo=timezone.utc)
    lu = lire(tmp_path, "tl", debut, fin)
    assert list(lu["t"]) == [
        pd.Timestamp("2026-03-02 23:59", tz="UTC"),
        pd.Timestamp("2026-03-03 00:00", tz="UTC"),
        pd.Timestamp("2026-03-03 00:01", tz="UTC"),
    ]


def test_lire_source_vide_rend_un_tableau_vide(tmp_path):
    lu = lire(tmp_path, "tl", datetime(2026, 3, 2, tzinfo=timezone.utc), datetime(2026, 3, 3, tzinfo=timezone.utc))
    assert list(lu.columns) == COLONNES
    assert len(lu) == 0


def test_ecriture_interrompue_ne_laisse_aucun_fichier_et_permet_de_reessayer(tmp_path, monkeypatch):
    jour = date(2026, 3, 2)
    bougies = _bougies(jour, [0, 1])
    vrai_to_parquet = pd.DataFrame.to_parquet

    def casse(self, chemin, *args, **kwargs):
        with open(chemin, "wb") as f:
            f.write(b"PAR1 tronque")
        raise OSError("disque plein")

    monkeypatch.setattr(pd.DataFrame, "to_parquet", casse)
    with pytest.raises(OSError):
        ecrire_jour(tmp_path, "tl", jour, bougies)
    assert list(tmp_path.rglob("*.parquet")) == []
    assert jours_stockes(tmp_path, "tl") == []

    monkeypatch.setattr(pd.DataFrame, "to_parquet", vrai_to_parquet)
    assert ecrire_jour(tmp_path, "tl", jour, bougies) is True
    assert jours_stockes(tmp_path, "tl") == [jour]
