"""Boucle d'amélioration : à partir des verdicts, propose la prochaine hypothèse.

Ne change jamais la barre. Ne réécrit pas une stratégie. Sert aux humains et, plus
tard, aux agents chercheurs (étape 4) pour itérer au lieu de tirer au hasard.

Rejets V4 itérables → Faiseur : `jetee` (DD / trades / perte), `gardee` + part de
hasard (échec hazard, verdict inchangé côté passage), `retenue` coffre (DD / trades).
"""

from __future__ import annotations

from labo.agents.faiseur import racine_logique


def _famille(strategie_id: str) -> str:
    return strategie_id.rsplit("-", 1)[0] if "-" in strategie_id else strategie_id


def est_rejet_iterable(v: dict) -> bool:
    """True si ce verdict doit alimenter la file Faiseur (deltas ciblés).

    - jetee : zones (DD, trades, perte, plancher…)
    - gardee + « part de hasard » : passé les zones, rejeté au test hasard V4
      (le passage laisse le verdict à gardee — on itère quand même)
    - retenue : passé hasard, coffre raté (DD / trades / gain)
    """
    if not isinstance(v, dict):
        return False
    verdict = v.get("verdict")
    motif = (v.get("motif") or "").lower()
    if verdict == "jetee":
        return True
    if verdict == "gardee" and "part de hasard" in motif:
        return True
    if verdict == "retenue":
        return any(
            cle in motif
            for cle in ("perte max", "trades", "en perte", "usd", "plancher", "coffre")
        )
    return False


def _suggestion(v: dict, prox: dict) -> str:
    motif = (v.get("motif") or "").lower()
    r, va = prox["recherche"], prox["validation"]
    fam = _famille(v["strategie_id"])
    if "part de hasard" in motif:
        return (
            f"Variante de {fam} : changer un filtre d'entrée ou l'objectif "
            f"(un seul levier) pour sortir du profil trop proche du hasard, "
            f"sans toucher à la barre."
        )
    if "recherche en perte" in motif and va.get("ok_gain"):
        return (
            f"Variante de {fam} : resserrer les entrées ou le risque "
            f"(filtre session / confirmation) pour limiter la perte en recherche, "
            f"sans toucher à la barre."
        )
    if "validation en perte" in motif and r.get("ok_gain"):
        return (
            f"Variante de {fam} : simplifier les paramètres "
            f"(moins de degrés de liberté) — la validation a lâché."
        )
    if "perte max" in motif:
        if "coffre" in motif:
            zone = "coffre"
        elif "recherche" in motif:
            zone = "recherche"
        elif "validation" in motif:
            zone = "validation"
        else:
            zone = "une zone"
        return (
            f"Variante de {fam} : stop plus près ou moins de trades "
            f"pour tenir la perte max en {zone}."
        )
    if "moins de" in motif and "trades" in motif:
        return (
            f"Variante de {fam} : assouplir légèrement le filtre "
            f"d'entrée pour atteindre le minimum de trades de la barre (la barre ne change pas)."
        )
    if "usd" in motif and ("gain" in motif or "plancher" in motif or "<" in motif):
        return (
            f"Variante de {fam} : viser un gain plus solide "
            f"sur la zone faible (plancher resultat_min_usd), sans assouplir la barre."
        )
    if "coffre en perte" in motif:
        return (
            f"Variante de {fam} : simplifier un levier (objectif ou filtre) "
            f"pour tenir le coffre, sans assouplir la barre."
        )
    if prox["rang"] == "proche":
        return (
            f"Itérer {fam} : un seul levier à la fois "
            f"(fenêtre, objectif_r, ou filtre de tendance)."
        )
    if prox["rang"] == "mort":
        return f"Abandonner ou reconcevoir {fam} : trop loin de la barre."
    return f"Documenter pourquoi {fam} est jetée avant une nouvelle grille."


def prochaines(
    verdicts: list[dict],
    proximites: dict[str, dict],
    limite: int = 16,
    max_par_racine: int = 2,
    max_ultra_par_racine: int = 2,
    note_ultra: float = 0.9,
) -> list[dict]:
    """Liste ordonnée d'hypothèses suivantes (proches d'abord, multi-familles).

    Inclut les rejets V4 itérables (jetee, hasard-gardee, retenue coffre).
    `limite` + `max_par_racine` évitent que pause* monopolise la file :
    barre / londres / newyork / orc / … restent visibles pour le Faiseur.

    Ultra-proches (note ≥ `note_ultra`, ex. pausegain DD 9,3 %) : même plafond
    `max_ultra_par_racine` (= max_par_racine) — le champion V4 garde des crans,
    sans étouffer les autres racines dans le batch Faiseur.
    """
    candidats = []
    for v in verdicts:
        if not est_rejet_iterable(v):
            continue
        prox = proximites.get(v["identite"])
        if not prox:
            continue
        # Hasard / coffre : souvent rang « garde » côté proximité (zones OK) —
        # pour la file Faiseur on les traite comme proches (priorité haute).
        rang = prox["rang"]
        if rang == "garde":
            rang = "proche"
        candidats.append({
            "strategie_id": v["strategie_id"],
            "identite": v["identite"],
            "params": v.get("params"),
            "motif": v.get("motif"),
            "verdict": v.get("verdict"),
            "rang": rang,
            "note": prox["note"],
            "suggestion": _suggestion(v, prox),
        })
    ordre = {"proche": 0, "loin": 1, "mort": 2}
    candidats.sort(key=lambda c: (ordre.get(c["rang"], 9), -c["note"]))
    choisis: list[dict] = []
    par_racine: dict[str, int] = {}
    for c in candidats:
        racine = racine_logique(c["strategie_id"])
        try:
            note = float(c.get("note") or 0)
        except (TypeError, ValueError):
            note = 0.0
        plafond = max_ultra_par_racine if note >= note_ultra else max_par_racine
        if par_racine.get(racine, 0) >= plafond:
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
