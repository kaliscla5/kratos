"""Proximité d'un essai jeté à la barre : pour apprendre, pas pour contourner le juge.

Un essai gardé / retenu / confirmé a `score` déjà défini. Pour un jeté, on mesure l'écart
aux seuils (trades, gain, perte max) sur recherche et validation, et on range
`proche` / `loin` / `mort` pour la boucle d'itération.
"""

from __future__ import annotations


def _zone_ecarts(mesures: dict | None, barre: dict, zone: str) -> dict:
    plancher = float(barre.get("resultat_min_usd") or 0)
    if not mesures:
        return {
            "zone": zone,
            "trades_manquants": int(barre["trades_min"]),
            "gain_usd": None,
            "dd_exces_pct": None,
            "plancher_manquant_usd": plancher if plancher > 0 else 0.0,
            "ok_trades": False,
            "ok_gain": False,
            "ok_plancher": plancher <= 0,
            "ok_dd": False,
        }
    trades = int(mesures.get("trades") or 0)
    gain = mesures.get("resultat_usd")
    dd = mesures.get("perte_max_pct")
    gain_f = None if gain is None else float(gain)
    dd_f = None if dd is None else float(dd)
    ok_gain = bool(gain_f is not None and gain_f > 0)
    ok_plancher = bool(plancher <= 0 or (gain_f is not None and gain_f >= plancher))
    return {
        "zone": zone,
        "trades_manquants": max(0, int(barre["trades_min"]) - trades),
        "gain_usd": gain_f,
        "dd_exces_pct": None if dd_f is None else max(0.0, dd_f - float(barre["perte_max_pct"])),
        "plancher_manquant_usd": (
            0.0 if gain_f is None or plancher <= 0 else max(0.0, plancher - gain_f)
        ),
        "ok_trades": bool(trades >= barre["trades_min"]),
        "ok_gain": ok_gain,
        "ok_plancher": ok_plancher,
        "ok_dd": bool(dd_f is not None and dd_f <= float(barre["perte_max_pct"])),
    }


def _note(ecarts: dict) -> float:
    """0 = mort, 1 = presque gardé. Pondération simple et stable."""
    note = 0.0
    note += 0.25 if ecarts["ok_trades"] else max(0.0, 0.25 - 0.01 * ecarts["trades_manquants"])
    # Sans assez de trades, gain et DD ne disent rien d'utile → on s'arrête là (mort / loin).
    if not ecarts["ok_trades"]:
        return round(min(1.0, max(0.0, note)), 4)
    if ecarts["gain_usd"] is None:
        pass
    elif ecarts["ok_gain"] and ecarts["ok_plancher"]:
        note += 0.45
    elif ecarts["ok_gain"]:
        # Vert mais sous le plancher : proche du seuil, pas encore gardé.
        manque = float(ecarts.get("plancher_manquant_usd") or 0.0)
        note += max(0.0, 0.35 - min(0.15, manque / 1000.0))
    else:
        # Perte ou nul : plus on est proche de 0 en négatif, plus c'est encourageant.
        note += max(0.0, 0.20 + min(0.0, float(ecarts["gain_usd"])) / 20000.0)
    if ecarts["dd_exces_pct"] is None:
        pass
    elif ecarts["ok_dd"]:
        note += 0.30
    else:
        note += max(0.0, 0.30 - 0.02 * float(ecarts["dd_exces_pct"]))
    return round(min(1.0, max(0.0, note)), 4)


def proximite(essai: dict, barre: dict) -> dict:
    """Attache à un essai jugé (gardé ou non) un résumé d'écart et un rang."""
    recherche = _zone_ecarts(essai.get("recherche"), barre, "recherche")
    validation = _zone_ecarts(essai.get("validation"), barre, "validation")
    note = round(0.5 * (_note(recherche) + _note(validation)), 4)
    if essai.get("garde"):
        rang = "garde"
    elif note >= 0.7:
        rang = "proche"
    elif note >= 0.35:
        rang = "loin"
    else:
        rang = "mort"
    return {
        "note": note,
        "rang": rang,
        "recherche": recherche,
        "validation": validation,
        "motif": essai.get("motif") or "",
    }
