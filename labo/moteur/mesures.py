"""Mesures d'un essai : résultat, perte maximale depuis un sommet, part de trades gagnants."""

from labo.moteur.execution import Trade


def mesurer(trades: list[Trade], compte_initial: float) -> dict:
    if not compte_initial > 0:
        raise ValueError(f"compte initial non valable : {compte_initial}")
    sommet = compte_initial
    perte_max = 0.0
    resultat = 0.0
    for trade in trades:
        compte = trade.compte_avant + trade.resultat_usd
        resultat += trade.resultat_usd
        sommet = max(sommet, compte)
        perte_max = max(perte_max, (sommet - compte) / sommet * 100)
    gagnants = sum(1 for t in trades if t.resultat_usd > 0)
    return {
        "trades": len(trades),
        "resultat_usd": resultat,
        "resultat_pct": resultat / compte_initial * 100,
        "perte_max_pct": perte_max,
        "gagnants_pct": gagnants / len(trades) * 100 if trades else 0.0,
    }
