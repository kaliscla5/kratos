"""minute_ouverte : week-end / pause NY exclus."""

from datetime import datetime, timezone

from labo.donnees.calendrier import charger_calendrier, minute_ouverte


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
