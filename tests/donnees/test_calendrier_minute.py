"""minute_ouverte : week-end / pause NY exclus, jours fériés aussi."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from labo.donnees.calendrier import charger_calendrier, minute_ouverte, minutes_ouvertes

NY = ZoneInfo("America/New_York")


def test_minute_ouverte_semaine_et_pause():
    cal = charger_calendrier()
    # Dimanche 2026-12-06 avant 18:00 NY → fermé ; après → ouvert.
    assert not minute_ouverte(datetime(2026, 12, 6, 16, 33, tzinfo=timezone.utc), cal)
    assert not minute_ouverte(datetime(2026, 12, 6, 22, 52, tzinfo=timezone.utc), cal)
    assert minute_ouverte(datetime(2026, 12, 6, 23, 50, tzinfo=timezone.utc), cal)
    # Pause quotidienne 17:00–18:00 America/New_York.
    assert not minute_ouverte(datetime(2026, 12, 8, 22, 30, tzinfo=timezone.utc), cal)
    assert minute_ouverte(datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc), cal)
    # Samedi → fermé.
    assert not minute_ouverte(datetime(2026, 12, 12, 17, 59, tzinfo=timezone.utc), cal)


def test_noel_2026_ferme_et_reouverture_dimanche():
    cal = charger_calendrier()
    # Semaine ordinaire inchangée : mercredi 23 déc. 2026 15:00 NY.
    assert minute_ouverte(datetime(2026, 12, 23, 15, 0, tzinfo=NY), cal)
    # 24 déc. : dernière minute cotée 13:45 NY, puis clôture anticipée, pas de reprise 18:00.
    assert minute_ouverte(datetime(2026, 12, 24, 13, 45, tzinfo=NY), cal)
    assert not minute_ouverte(datetime(2026, 12, 24, 13, 46, tzinfo=NY), cal)
    assert not minute_ouverte(datetime(2026, 12, 24, 18, 0, tzinfo=NY), cal)
    # 25 déc. 15:00 NY : férié, séance fermée.
    assert not minute_ouverte(datetime(2026, 12, 25, 15, 0, tzinfo=NY), cal)
    # Réouverture dimanche 27 déc. 18:00 NY.
    assert not minute_ouverte(datetime(2026, 12, 27, 17, 59, tzinfo=NY), cal)
    assert minute_ouverte(datetime(2026, 12, 27, 18, 0, tzinfo=NY), cal)


def test_jour_de_l_an_2027_ferme():
    cal = charger_calendrier()
    # 31 déc. 2026 15:00 NY : séance encore ouverte.
    assert minute_ouverte(datetime(2026, 12, 31, 15, 0, tzinfo=NY), cal)
    # Pas de reprise le 31 à 18:00 : la séance du 1er janvier est close.
    assert not minute_ouverte(datetime(2026, 12, 31, 18, 0, tzinfo=NY), cal)
    assert not minute_ouverte(datetime(2027, 1, 1, 15, 0, tzinfo=NY), cal)
    assert minute_ouverte(datetime(2027, 1, 3, 18, 0, tzinfo=NY), cal)


def test_minutes_ouvertes_exclut_le_ferie():
    cal = charger_calendrier()
    debut = datetime(2026, 12, 25, 15, 0, tzinfo=NY)
    fin = datetime(2026, 12, 25, 15, 5, tzinfo=NY)
    assert len(minutes_ouvertes(debut, fin, cal)) == 0
    semaine = minutes_ouvertes(
        datetime(2026, 12, 23, 15, 0, tzinfo=NY),
        datetime(2026, 12, 23, 15, 5, tzinfo=NY),
        cal,
    )
    assert len(semaine) == 5
