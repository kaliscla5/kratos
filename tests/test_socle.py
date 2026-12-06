def test_paquet_importable():
    import labo, labo.agents, labo.donnees, labo.moteur, labo.strategies, labo.juge, labo.sorties


def test_ancien_labo_archive():
    from pathlib import Path
    racine = Path(__file__).resolve().parents[1]
    assert (racine / "ancien" / "chercher.py").exists()
    assert not (racine / "chercher.py").exists()
    assert not (racine / ".github/workflows/collecte.yml").exists()
