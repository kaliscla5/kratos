"""Taux de surapprentissage — IS+ qui tombent OOS, sans chiffre inventé.

Définition (héritée de `ancien/moteur.py`, adaptée aux zones du juge) :

- **IS+** : `recherche.resultat_usd > 0` (mesures du verdict, après coûts).
- **Tombe OOS** : parmi les IS+, `validation.resultat_usd <= 0`.
- **Taux** : `tombes / is_positifs` (fraction 0..1), ou `None` s'il n'y a aucun IS+.

Le code juge à partir des verdicts déjà produits ; on n'invente pas de %.
Live / ordre : hors périmètre.
"""

from __future__ import annotations

from typing import Any


def _usd(zone: Any) -> float | None:
    if not isinstance(zone, dict):
        return None
    brut = zone.get("resultat_usd")
    if brut is None:
        return None
    try:
        return float(brut)
    except (TypeError, ValueError):
        return None


def mesurer_surapprentissage(verdicts: list[dict] | None) -> dict:
    """Compte IS+ / tombes OOS et le taux, depuis une liste de verdicts juge."""
    out = {
        "is_positifs": 0,
        "tombes": 0,
        "taux": None,
        "definition": "IS+ (recherche.resultat_usd > 0) qui tombent OOS (validation.resultat_usd ≤ 0)",
    }
    if not verdicts:
        return out

    is_positifs = 0
    tombes = 0
    for v in verdicts:
        if not isinstance(v, dict):
            continue
        is_usd = _usd(v.get("recherche"))
        oos_usd = _usd(v.get("validation"))
        if is_usd is None or oos_usd is None:
            continue
        if is_usd <= 0:
            continue
        is_positifs += 1
        if oos_usd <= 0:
            tombes += 1

    out["is_positifs"] = is_positifs
    out["tombes"] = tombes
    if is_positifs:
        out["taux"] = round(tombes / is_positifs, 4)
    return out
