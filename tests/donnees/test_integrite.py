from datetime import datetime, timezone

import pandas as pd

from labo.donnees.calendrier import charger_calendrier, minutes_ouvertes
from labo.donnees.integrite import controler
from labo.donnees.stockage import COLONNES

CAL = charger_calendrier()


def bougies(instants, **remplacements):
    lignes = []
    for t in instants:
        ligne = {"t": t, "o": 2000.0, "h": 2001.0, "l": 1999.0, "c": 2000.5, "bid_c": 2000.4, "ask_c": 2000.6}
        ligne.update(remplacements)
        lignes.append(ligne)
    return pd.DataFrame(lignes, columns=COLONNES)


def minutes(debut, fin):
    return list(pd.date_range(debut, fin, freq="min", inclusive="left", tz="UTC"))


def test_bougie_en_cours_exclue():
    t = minutes("2025-03-04 15:00", "2025-03-04 15:03")
    maintenant = datetime(2025, 3, 4, 15, 2, 30, tzinfo=timezone.utc)
    sortie, rapport = controler(bougies(t), maintenant, CAL)
    assert list(sortie["t"]) == t[:2]
    assert rapport["ouverte_exclue"] is True
    # exactement à la fin de la minute : elle est finie
    sortie, rapport = controler(bougies(t), datetime(2025, 3, 4, 15, 3, tzinfo=timezone.utc), CAL)
    assert len(sortie) == 3
    assert rapport["ouverte_exclue"] is False


def test_bougie_incoherente_ecartee_avec_motif():
    t = minutes("2025-03-04 15:00", "2025-03-04 15:06")
    df = bougies(t)
    df.loc[0, ["h", "l"]] = [1990.0, 1999.0]  # h < l
    df.loc[1, "h"] = 2000.2  # h < c
    df.loc[2, "l"] = 2000.2  # l > o
    df.loc[3, "o"] = 0.0  # prix <= 0
    df.loc[5, "t"] = t[4]  # doublon de t
    sortie, rapport = controler(df, datetime(2025, 3, 4, 16, tzinfo=timezone.utc), CAL)
    motifs = {e["t"]: e["motif"] for e in rapport["ecartees"]}
    assert len(rapport["ecartees"]) == 5
    assert motifs[t[0].isoformat()] == "h < l"
    assert motifs[t[1].isoformat()] == "h < max(o, c)"
    assert motifs[t[2].isoformat()] == "l > min(o, c)"
    assert "prix" in motifs[t[3].isoformat()]
    assert motifs[t[4].isoformat()] == "doublon de t"
    assert list(sortie["t"]) == [t[4]]


def test_trou_signale_pas_bouche():
    # mardi 10:00 à New York (hiver) = 15:00 UTC
    t = minutes("2025-01-14 15:00", "2025-01-14 15:10")
    manquantes = t[4:7]
    df = bougies([x for x in t if x not in manquantes])
    sortie, rapport = controler(df, datetime(2025, 1, 14, 15, 10, tzinfo=timezone.utc), CAL)
    assert len(sortie) == len(df) == 7
    assert rapport["trous"] == [
        {"debut": t[4].isoformat(), "fin": t[7].isoformat(), "minutes": 3}
    ]


def _pause(jour):
    debut = pd.Timestamp(f"{jour} 00:00", tz="America/New_York")
    ouvertes = minutes_ouvertes(debut, debut + pd.Timedelta(days=1), CAL)
    tout = pd.date_range(debut, debut + pd.Timedelta(days=1), freq="min", inclusive="left")
    return tout.difference(ouvertes).tz_convert("UTC")


def test_pause_quotidienne_pas_un_trou_en_hiver():
    exclues = _pause("2025-01-15")  # mercredi
    assert len(exclues) == 60
    assert exclues[0] == pd.Timestamp("2025-01-15 22:00", tz="UTC")
    t = minutes("2025-01-15 21:30", "2025-01-15 23:00")
    df = bougies([x for x in t if x not in set(exclues)])
    _, rapport = controler(df, datetime(2025, 1, 15, 23, tzinfo=timezone.utc), CAL)
    assert rapport["trous"] == []


def test_pause_quotidienne_pas_un_trou_en_ete():
    exclues = _pause("2025-07-16")  # mercredi
    assert len(exclues) == 60
    assert exclues[0] == pd.Timestamp("2025-07-16 21:00", tz="UTC")
    assert exclues[0] != pd.Timestamp("2025-07-16 22:00", tz="UTC")
    t = minutes("2025-07-16 20:30", "2025-07-16 22:30")
    df = bougies([x for x in t if x not in set(exclues)])
    _, rapport = controler(df, datetime(2025, 7, 16, 22, 30, tzinfo=timezone.utc), CAL)
    assert rapport["trous"] == []


def test_pause_decalee_d_une_heure_entre_hiver_et_ete():
    hiver, ete = _pause("2025-01-15"), _pause("2025-07-16")
    assert hiver[0].hour - ete[0].hour == 1


def test_trou_apres_derniere_bougie_signale():
    t = minutes("2025-01-14 15:00", "2025-01-14 15:03")
    _, rapport = controler(bougies(t), datetime(2025, 1, 14, 15, 5, tzinfo=timezone.utc), CAL)
    assert rapport["trous"] == [{"debut": "2025-01-14T15:03:00+00:00", "fin": "2025-01-14T15:05:00+00:00", "minutes": 2}]


def test_week_end_pas_un_trou():
    # vendredi 16:58 NY (21:58 UTC) -> dimanche 18:01 NY (23:01 UTC), hiver
    t = minutes("2025-01-17 21:58", "2025-01-17 22:00") + minutes("2025-01-19 23:00", "2025-01-19 23:02")
    _, rapport = controler(bougies(t), datetime(2025, 1, 19, 23, 2, tzinfo=timezone.utc), CAL)
    assert rapport["trous"] == []
    ouvertes = minutes_ouvertes(datetime(2025, 1, 17, 21, 58, tzinfo=timezone.utc),
                                datetime(2025, 1, 19, 23, 2, tzinfo=timezone.utc), CAL)
    assert list(ouvertes) == t


def test_debut_de_periode_manquant_signale():
    # mardi 2025-01-14 : les bougies commencent à 00:30 alors que la période débute à 00:00 UTC
    t = minutes("2025-01-14 00:30", "2025-01-14 01:00")
    debut = datetime(2025, 1, 14, tzinfo=timezone.utc)
    _, rapport = controler(bougies(t), datetime(2025, 1, 14, 1, tzinfo=timezone.utc), CAL, debut=debut)
    assert rapport["trous"] == [
        {"debut": "2025-01-14T00:00:00+00:00", "fin": "2025-01-14T00:30:00+00:00", "minutes": 30}
    ]


def test_jour_vide_signale_en_entier():
    debut = datetime(2025, 1, 14, tzinfo=timezone.utc)
    fin = datetime(2025, 1, 15, tzinfo=timezone.utc)
    vide = pd.DataFrame(columns=COLONNES)
    sortie, rapport = controler(vide, fin, CAL, debut=debut)
    assert len(sortie) == 0
    ouvertes = minutes_ouvertes(debut, fin, CAL)
    # la pause quotidienne n'interrompt pas le trou : il couvre toutes les minutes ouvertes
    assert len(rapport["trous"]) == 1
    assert rapport["trous"][0]["minutes"] == len(ouvertes) == 1380
    assert rapport["trous"][0]["debut"] == "2025-01-14T00:00:00+00:00"


def test_index_non_unique_ne_melange_pas_les_lignes():
    from datetime import datetime, timezone

    import pandas as pd

    from labo.donnees.calendrier import charger_calendrier
    from labo.donnees.integrite import controler

    t = pd.date_range("2025-01-07 10:00", periods=3, freq="1min", tz="UTC")
    bougies = pd.DataFrame({"t": t, "o": [1.0, 2.0, 3.0], "h": [1.5, 2.5, 3.5], "l": [0.5, 1.5, 2.5],
                            "c": [1.2, 2.2, 3.2], "bid_c": [float("nan")] * 3, "ask_c": [float("nan")] * 3},
                           index=[0, 0, 1])
    retenues, _ = controler(bougies, datetime(2025, 1, 7, 11, 0, tzinfo=timezone.utc), charger_calendrier())
    assert list(retenues["o"]) == [1.0, 2.0, 3.0]
