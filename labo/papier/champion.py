"""Champion papier : une seule grille **official** ; swap seulement si une autre la bat.

Invariants Artémis : `live` false, `ordre_reel` false, interrupteur OFF.
Aujourd'hui le journal official suit **pausegain-1j** (pause 4, amplitude 1,7, tenue 6)
— variante v5 confirmée (score comparable) ; l'ancienne 3/1,6/5 reste jetée DD.

Multi-paper (shadows) : `labo/papier/papers.json` + `labo/papier/carnets.py`.
Les shadows ont des ledgers isolés ; elles ne remplacent pas l'official et ne
lèvent pas `GEL_BASCULE`. Comparaison PnL → base future `preuve_stats` (manuelle).

Règle minimale :
1. Une seule championne papier official à la fois (le journal ouvert, sinon défaut).
2. Swap autorisé seulement si la candidate a un verdict **confirmée** sur la barre
   en vigueur (DD <= seuil, hasard, trades min, plancher USD, coffre).
3. La championne doit aussi avoir un **score comparable** (même barre) ; sans score
   (jetée / absent) → aucune confirmée ne la bat. Si scores présents, le score
   candidate doit être **strictement supérieur** à celui de la championne.
4. Parmi les confirmées qui battent, on ne propose qu'**une** grille (meilleur score).
5. **Gel bascule** : tant que `GEL_BASCULE` est True, aucun swap (même confirmée
   type 2,2/5/5) sans `preuve_stats` explicite sur la décision — audit juge.
6. Aucun ordre, aucun merge auto : la gate refuse ou autorise ; Kalis dit oui/non.

Stdout Actions Windows : motifs ASCII (`<=` / `->`) + `print_json` (run juge #43).
"""

from __future__ import annotations

import json
from pathlib import Path

from labo.console_utf8 import ascii_console, forcer_stdout_utf8, print_json
from labo.juge.barre import charger_barre
from labo.juge.registre import _ecrire_atomique

RACINE = Path(__file__).resolve().parents[2]

# Champion papier actuel (décision suivi-papier). Ne pas changer sans passer la gate.
CHAMPION_DEFAUT_ID = "pausegain-1j"
# Variante scorante v5 (confirmée, score ~695) — remplace 3/1.6/5 jetée DD 10,1 %.
# GEL_BASCULE inchangé : pas de swap auto vers 2,2/5/5.
CHAMPION_DEFAUT_PARAMS = {"pause": 4, "amplitude": 1.7, "tenue": 6}

# Audit gel-championne : gèle la bascule papier. Contexte registre — pausegain
# amplitude 2,2 / pause 5 / tenue 5 est confirmée (score ~1059) mais sans
# preuve stats papier hors juge. Lever seulement après revue stats + éventuellement
# `preuve_stats: true` sur le oui Décisions.
GEL_BASCULE = True
MOTIF_GEL = (
    "bascule gelee : pas de swap vers une autre grille "
    "(ex. pausegain 2,2/5/5) sans preuve stats papier"
)


def _motif_ascii(texte: str) -> str:
    """Motifs gate / JSON champion : ASCII-safe pour console Windows."""
    return ascii_console(texte)


def _norm(valeur):
    if isinstance(valeur, bool):
        return valeur
    if isinstance(valeur, (int, float)):
        return float(valeur)
    return valeur


def cle_grille(strategie_id: str | None, params: dict | None) -> tuple:
    """Identité logique d'une grille papier (stratégie + params)."""
    return (
        strategie_id or "",
        tuple(sorted((k, _norm(v)) for k, v in (params or {}).items())),
    )


def meme_grille(
    a_id: str | None, a_params: dict | None, b_id: str | None, b_params: dict | None
) -> bool:
    return cle_grille(a_id, a_params) == cle_grille(b_id, b_params)


def champion_actuel(journal: dict | None = None) -> tuple[str, dict]:
    """Grille suivie : journal ouvert, sinon défaut pausegain-1j."""
    if journal and journal.get("etat") == "ouvert" and journal.get("strategie_id"):
        params = journal.get("params") or dict(CHAMPION_DEFAUT_PARAMS)
        return str(journal["strategie_id"]), dict(params)
    return CHAMPION_DEFAUT_ID, dict(CHAMPION_DEFAUT_PARAMS)


def _score(verdict: dict | None) -> float:
    if not verdict:
        return float("-inf")
    score = verdict.get("score")
    if score is None:
        return float("-inf")
    return float(score)


def _verdicts_version(verdicts: list, version: int) -> list[dict]:
    return [v for v in verdicts if isinstance(v, dict) and v.get("barre_version") == version]


def meilleur_verdict(
    verdicts: list,
    strategie_id: str,
    params: dict,
    barre_version: int,
) -> dict | None:
    """Meilleur verdict de cette grille sur la barre demandée (confirmée > score)."""
    rang = {"confirmee": 3, "retenue": 2, "gardee": 1, "jetee": 0}
    candidats = [
        v
        for v in _verdicts_version(verdicts, barre_version)
        if meme_grille(v.get("strategie_id"), v.get("params"), strategie_id, params)
    ]
    if not candidats:
        return None
    return max(
        candidats,
        key=lambda v: (rang.get(v.get("verdict") or "", -1), _score(v)),
    )


def confirmees(verdicts: list, barre_version: int) -> list[dict]:
    """Confirmées de la barre, meilleur score d'abord (une entrée par grille)."""
    par_grille: dict[tuple, dict] = {}
    for v in _verdicts_version(verdicts, barre_version):
        if v.get("verdict") != "confirmee":
            continue
        cle = cle_grille(v.get("strategie_id"), v.get("params"))
        actuel = par_grille.get(cle)
        if actuel is None or _score(v) > _score(actuel):
            par_grille[cle] = v
    return sorted(par_grille.values(), key=_score, reverse=True)


def evaluer_candidat(
    candidat: dict,
    champion_verdict: dict | None,
    barre: dict,
    *,
    champion_id: str,
    champion_params: dict,
) -> dict:
    """Dit si `candidat` peut remplacer la championne sous la barre en vigueur."""
    version = barre["version"]
    sid = candidat.get("strategie_id")
    params = candidat.get("params") or {}
    base = {
        "strategie_id": sid,
        "params": params,
        "barre_version": candidat.get("barre_version"),
        "verdict": candidat.get("verdict"),
        "score": candidat.get("score"),
        "part_de_hasard": candidat.get("part_de_hasard"),
        "motif_juge": candidat.get("motif"),
    }
    if meme_grille(sid, params, champion_id, champion_params):
        return {**base, "autorise": True, "motif": "déjà la championne papier"}
    if candidat.get("barre_version") != version:
        return {
            **base,
            "autorise": False,
            "motif": f"barre v{candidat.get('barre_version')} ≠ v{version} en vigueur",
        }
    if candidat.get("verdict") != "confirmee":
        return {
            **base,
            "autorise": False,
            "motif": (
                f"pas confirmée sous v{version} (il faut DD <= "
                f"{barre.get('perte_max_pct')} %, hasard, trades >= {barre.get('trades_min')}, coffre)"
            ),
        }
    score_c = _score(candidat)
    score_ch = _score(champion_verdict)
    if score_ch == float("-inf"):
        return {
            **base,
            "autorise": False,
            "motif": (
                f"championne sans score v{version} comparable "
                f"(confirmée v{version} ne bat pas une grille sans score sur la même barre)"
            ),
            "score_championne": None,
        }
    if score_c <= score_ch:
        return {
            **base,
            "autorise": False,
            "motif": f"score {score_c:.2f} <= championne ({score_ch:.2f})",
            "score_championne": score_ch,
        }
    return {
        **base,
        "autorise": True,
        "motif": (
            f"confirmée v{version} et score {score_c:.2f} > championne ({score_ch:.2f})"
        ),
        "score_championne": score_ch,
    }


def evaluer_swap(
    strategie_id: str,
    params: dict,
    verdicts: list,
    barre: dict,
    journal: dict | None = None,
    *,
    preuve_stats: bool = False,
) -> dict:
    """Gate : autorise un changement de strat papier vers cette grille, ou non."""
    champ_id, champ_params = champion_actuel(journal)
    if meme_grille(strategie_id, params, champ_id, champ_params):
        return {
            "autorise": True,
            "action": "garder",
            "motif": "déjà la championne papier",
            "gel_bascule": GEL_BASCULE,
            "championne": {"strategie_id": champ_id, "params": champ_params},
            "candidate": {"strategie_id": strategie_id, "params": params},
        }
    if GEL_BASCULE and not preuve_stats:
        return {
            "autorise": False,
            "action": "refuser",
            "motif": MOTIF_GEL,
            "gel_bascule": True,
            "championne": {"strategie_id": champ_id, "params": champ_params},
            "candidate": {"strategie_id": strategie_id, "params": params},
        }
    version = barre["version"]
    champ_v = meilleur_verdict(verdicts, champ_id, champ_params, version)
    cand_v = meilleur_verdict(verdicts, strategie_id, params, version)
    if cand_v is None:
        return {
            "autorise": False,
            "action": "refuser",
            "motif": f"aucun verdict v{version} pour cette grille",
            "gel_bascule": GEL_BASCULE,
            "championne": {"strategie_id": champ_id, "params": champ_params},
            "candidate": {"strategie_id": strategie_id, "params": params},
        }
    detail = evaluer_candidat(
        cand_v, champ_v, barre, champion_id=champ_id, champion_params=champ_params
    )
    return {
        "autorise": bool(detail["autorise"]),
        "action": "swap" if detail["autorise"] else "refuser",
        "motif": detail["motif"],
        "gel_bascule": GEL_BASCULE,
        "preuve_stats": bool(preuve_stats),
        "championne": {
            "strategie_id": champ_id,
            "params": champ_params,
            "verdict": None if champ_v is None else champ_v.get("verdict"),
            "score": None if champ_v is None else champ_v.get("score"),
        },
        "candidate": detail,
    }


def _chemin_comparable(
    *,
    version: int,
    champ_v: dict | None,
    confirmees_v: list,
    qui_battent: int,
) -> dict:
    """Documente comment une confirmée devient comparable sous la barre (sans lever le gel)."""
    score_ok = champ_v is not None and champ_v.get("score") is not None
    etapes = [
        f"1. La championne doit avoir un score sur barre v{version} "
        "(verdict garde/retenue/confirmee — pas jetee).",
        "2. Les confirmées de la même barre peuvent alors être comparées au score "
        "(candidate strictement > championne).",
        "3. Gel bascule et swap auto restent séparés : GEL_BASCULE / preuve_stats ; "
        "live OFF ; aucun swap auto.",
        "4. Après un passage juge : `python -m labo.papier.champion` "
        "(stdout UTF-8) rafraîchit labo/sorties/champion.json.",
    ]
    if score_ok:
        motif = (
            f"championne scorable v{version} "
            f"(score={champ_v.get('score')}, verdict={champ_v.get('verdict')}) "
            f"— {qui_battent} confirmée(s) la battent sous la règle score"
        )
    else:
        motif_juge = None if champ_v is None else champ_v.get("motif")
        motif = (
            f"championne sans score v{version} comparable "
            f"(verdict={None if champ_v is None else champ_v.get('verdict')}"
            f"{'' if not motif_juge else f', {motif_juge}'}) "
            f"— {len(confirmees_v)} confirmée(s) v{version} présentes mais non comparables "
            "tant que la championne n'a pas de score (règle ENG-144, inchangée)"
        )
        etapes.insert(
            1,
            "1b. Chemin pour scorer la grille suivie : variante params qui passe DD/trades/"
            "plancher sous la barre en vigueur (ex. catalogue densifié), puis rejouer le juge ; "
            "ne pas inventer un score pour une jetee.",
        )
    return {
        "score_championne_ok": score_ok,
        "confirmees_meme_barre": len(confirmees_v),
        "qui_battent_si_score": qui_battent,
        "motif": _motif_ascii(motif),
        "etapes": etapes,
        "gel_bascule": GEL_BASCULE,
        "live": False,
        "swap_auto": False,
    }


def scanner(
    verdicts: list,
    barre: dict,
    journal: dict | None = None,
    *,
    preuve_stats: bool = False,
) -> dict:
    """Post-juge : y a-t-il une (seule) confirmée qui bat la championne sous la barre ?"""
    champ_id, champ_params = champion_actuel(journal)
    version = barre["version"]
    champ_v = meilleur_verdict(verdicts, champ_id, champ_params, version)
    liste_conf = confirmees(verdicts, version)
    batteuses = []
    for cand in liste_conf:
        if meme_grille(cand.get("strategie_id"), cand.get("params"), champ_id, champ_params):
            continue
        detail = evaluer_candidat(
            cand, champ_v, barre, champion_id=champ_id, champion_params=champ_params
        )
        if detail["autorise"]:
            batteuses.append(detail)
    # Une seule championne proposée : le meilleur score.
    proposee = batteuses[0] if batteuses else None
    gele = bool(GEL_BASCULE and not preuve_stats)
    swap_ok = proposee is not None and not gele
    if proposee is None:
        motif = f"aucune confirmée v{version} ne bat la championne"
    elif gele:
        motif = MOTIF_GEL
    else:
        motif = f"candidate {proposee['strategie_id']} — {proposee['motif']}"
    regle = (
        f"Swap papier seulement si une grille confirmée v{version} "
        f"(DD <= {barre.get('perte_max_pct')} %, hasard <= {barre.get('hasard_max')}, "
        f"trades >= {barre.get('trades_min')}) bat clairement la championne au score, "
        f"et seulement si la championne a elle-même un score v{version} comparable. "
        "Une seule championne."
    )
    if GEL_BASCULE:
        regle += " Bascule gelee sans preuve_stats (audit : pas de jump 2,2/5/5)."
    champ_motif = None if champ_v is None else champ_v.get("motif")
    return {
        "live": False,
        "ordre_reel": False,
        "barre_version": version,
        "regle": _motif_ascii(regle),
        "gel_bascule": GEL_BASCULE,
        "preuve_stats": bool(preuve_stats),
        "championne": {
            "strategie_id": champ_id,
            "params": champ_params,
            "verdict": None if champ_v is None else champ_v.get("verdict"),
            "score": None if champ_v is None else champ_v.get("score"),
            "motif": None if champ_motif is None else _motif_ascii(str(champ_motif)),
            "proximite": None if champ_v is None else champ_v.get("proximite"),
        },
        "confirmees_v": len(liste_conf),
        "qui_battent": len(batteuses),
        "proposee": proposee,
        "swap_autorise": swap_ok,
        "motif": _motif_ascii(motif),
        "chemin_comparable": _chemin_comparable(
            version=version,
            champ_v=champ_v,
            confirmees_v=liste_conf,
            qui_battent=len(batteuses),
        ),
    }


def _lire(chemin: Path) -> dict | list | None:
    if not chemin.exists():
        return None
    return json.loads(chemin.read_text(encoding="utf-8"))


def charger_verdicts(racine: Path) -> list:
    """Verdicts cumulés + dernier passage (les neufs peuvent n'être que là)."""
    vus: dict[str, dict] = {}
    for chemin in (
        racine / "labo" / "sorties" / "registre" / "verdicts.json",
        racine / "labo" / "sorties" / "dernier_passage.json",
    ):
        data = _lire(chemin)
        if data is None:
            continue
        liste = data if isinstance(data, list) else (data.get("verdicts") or [])
        for v in liste:
            if not isinstance(v, dict) or not v.get("identite"):
                continue
            vus[v["identite"]] = v
    return list(vus.values())


def _shadows_audit(racine: Path) -> dict:
    """Résumé shadows pour champion.json — n'autorise aucun swap."""
    try:
        from labo.papier.carnets import comparer_shadows
    except ImportError:
        return {"multi": False, "preuve_stats_auto": False}
    cmp = comparer_shadows(racine)
    preuve = None
    try:
        from labo.papier.preuve import mesurer as mesurer_preuve

        m = mesurer_preuve(racine)
        preuve = {
            "preuve_atteinte": bool(m.get("preuve_atteinte")),
            "preuve_stats": False,
            "go_requis": True,
            "gel_bascule": True,
            "swap_autorise": False,
            "motif": m.get("motif"),
        }
    except Exception:
        preuve = None
    return {
        "multi": bool(cmp.get("shadows")),
        "preuve_stats_auto": False,
        "motif": cmp.get("motif"),
        "preuve": preuve,
        "shadows": [
            {
                "id": s.get("id"),
                "params": s.get("params"),
                "resultat_net_usd": s.get("resultat_net_usd"),
                "delta_vs_official_usd": s.get("delta_vs_official_usd"),
                "score_juge": s.get("score_juge"),
            }
            for s in (cmp.get("shadows") or [])
        ],
        "official_resultat_net_usd": (cmp.get("official") or {}).get("resultat_net_usd"),
    }


def evaluer(racine: Path | None = None) -> dict:
    """Lit journal + barre + verdicts ; renvoie le scan champion (sans écrire)."""
    root = Path(racine) if racine else RACINE
    journal = _lire(root / "labo" / "papier" / "journal.json")
    if not isinstance(journal, dict):
        journal = None
    barre = charger_barre(root / "labo" / "juge" / "barre.json")
    resume = scanner(charger_verdicts(root), barre, journal)
    resume["multi_paper"] = _shadows_audit(root)
    return resume


def ecrire(racine: Path | None = None) -> dict:
    """Écrit `labo/sorties/champion.json` (audit post-juge / page). Aucun swap auto."""
    root = Path(racine) if racine else RACINE
    resume = evaluer(root)
    chemin = root / "labo" / "sorties" / "champion.json"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    _ecrire_atomique(chemin, json.dumps(resume, ensure_ascii=False, indent=2) + "\n")
    resume["chemin"] = str(chemin)
    return resume


def main() -> None:
    # Fichier champion.json UTF-8 ; print Actions ASCII-safe (cp1252).
    print_json(ecrire())


if __name__ == "__main__":
    main()
