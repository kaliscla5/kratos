"""Boucle d'amélioration : à partir des verdicts, propose la prochaine hypothèse.

Ne change jamais la barre. Ne réécrit pas une stratégie. Sert aux humains et, plus
tard, aux agents chercheurs (étape 4) pour itérer au lieu de tirer au hasard.
"""

from __future__ import annotations

from labo.agents.faiseur import racine_logique


def _famille(strategie_id: str) -> str:
    return strategie_id.rsplit("-", 1)[0] if "-" in strategie_id else strategie_id


def _suggestion(v: dict, prox: dict) -> str:
    motif = (v.get("motif") or "").lower()
    r, va = prox["recherche"], prox["validation"]
    if "recherche en perte" in motif and va.get("ok_gain"):
        return (
            f"Variante de {_famille(v['strategie_id'])} : resserrer les entrées ou le risque "
            f"(filtre session / confirmation) pour limiter la perte en recherche, "
            f"sans toucher à la barre."
        )
    if "validation en perte" in motif and r.get("ok_gain"):
        return (
            f"Variante de {_famille(v['strategie_id'])} : simplifier les paramètres "
            f"(moins de degrés de liberté) — la validation a lâché."
        )
    if "perte max" in motif:
        zone = "recherche" if "recherche" in motif else "validation" if "validation" in motif else "une zone"
        return (
            f"Variante de {_famille(v['strategie_id'])} : stop plus près ou moins de trades "
            f"pour tenir la perte max en {zone}."
        )
    if "moins de" in motif and "trades" in motif:
        return (
            f"Variante de {_famille(v['strategie_id'])} : assouplir légèrement le filtre "
            f"d'entrée pour atteindre le minimum de trades de la barre (la barre ne change pas)."
        )
    if "usd" in motif and ("gain" in motif or "plancher" in motif or "<" in motif):
        return (
            f"Variante de {_famille(v['strategie_id'])} : viser un gain plus solide "
            f"sur la zone faible (plancher resultat_min_usd), sans assouplir la barre."
        )
    if prox["rang"] == "proche":
        return (
            f"Itérer {_famille(v['strategie_id'])} : un seul levier à la fois "
            f"(fenêtre, objectif_r, ou filtre de tendance)."
        )
    if prox["rang"] == "mort":
        return f"Abandonner ou reconcevoir {_famille(v['strategie_id'])} : trop loin de la barre."
    return f"Documenter pourquoi {_famille(v['strategie_id'])} est jetée avant une nouvelle grille."


def prochaines(
    verdicts: list[dict],
    proximites: dict[str, dict],
    limite: int = 12,
    max_par_racine: int = 2,
) -> list[dict]:
    """Liste ordonnée d'hypothèses suivantes (proches d'abord, multi-familles).

    `limite` haute + `max_par_racine` évitent que pause* monopolise la file :
    barre / londres / newyork / orc / … restent visibles pour le Faiseur.
    """
    candidats = []
    for v in verdicts:
        if v.get("verdict") != "jetee":
            continue
        prox = proximites.get(v["identite"])
        if not prox:
            continue
        candidats.append({
            "strategie_id": v["strategie_id"],
            "identite": v["identite"],
            "params": v.get("params"),
            "motif": v.get("motif"),
            "rang": prox["rang"],
            "note": prox["note"],
            "suggestion": _suggestion(v, prox),
        })
    ordre = {"proche": 0, "loin": 1, "mort": 2}
    candidats.sort(key=lambda c: (ordre.get(c["rang"], 9), -c["note"]))
    choisis: list[dict] = []
    par_racine: dict[str, int] = {}
    for c in candidats:
        racine = racine_logique(c["strategie_id"])
        if par_racine.get(racine, 0) >= max_par_racine:
            continue
        choisis.append(c)
        par_racine[racine] = par_racine.get(racine, 0) + 1
        if len(choisis) >= limite:
            break
    return choisis


def resume_utile(verdicts: list[dict], proximites: dict[str, dict], prochaines_liste: list[dict]) -> dict:
    """Critère « labo utile » : ce qu'on a appris sur ce passage / ce registre."""
    par_rang = {"proche": 0, "loin": 0, "mort": 0, "garde": 0}
    for v in verdicts:
        prox = proximites.get(v["identite"])
        if not prox:
            continue
        par_rang[prox["rang"]] = par_rang.get(prox["rang"], 0) + 1
    prochaine = prochaines_liste[0]["suggestion"] if prochaines_liste else (
        "Aucune hypothèse : ajouter une famille ou élargir une grille d'un seul levier."
    )
    return {
        "criteres": (
            "Le labo est utile quand on peut dire : idées testées, proches, mortes, "
            "et prochaine hypothèse — pas seulement « tout est jeté »."
        ),
        "essais": len(verdicts),
        "par_rang": par_rang,
        "proches": [
            {
                "strategie_id": v["strategie_id"],
                "note": proximites[v["identite"]]["note"],
                "motif": v.get("motif"),
            }
            for v in verdicts
            if proximites.get(v["identite"], {}).get("rang") == "proche"
        ],
        "prochaine_hypothese": prochaine,
    }
