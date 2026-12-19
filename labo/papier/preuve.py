"""Preuve stats papier Artémis : critères écrits, mesure sur official + shadows.

Ne lève jamais `GEL_BASCULE`. `preuve_atteinte` = seuils atteints, pas un swap
et pas un `preuve_stats: true`. Décision de gel uniquement avec le GO de Kalis.
Live OFF. Aucun ordre.

CLI : `python -m labo.papier.preuve` → `labo/sorties/preuve.json`.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from labo.donnees.calendrier import charger_calendrier, minutes_ouvertes
from labo.donnees.unites import _debut_fin_seance
from labo.juge.registre import _ecrire_atomique
from labo.papier.carnets import (
    carnet_official,
    carnets_liste,
    carnets_shadow,
    charger_papers,
    chemin_journal,
)
from labo.papier.champion import GEL_BASCULE

RACINE = Path(__file__).resolve().parents[2]
SORTIE = RACINE / "labo" / "sorties" / "preuve.json"

# Seuils écrits d'avance. Plus tard on peut les durcir ; on ne les assouplit
# pas pour « faire passer » une shadow. 40 trades = barre juge (backtest) ;
# le papier 1j n'atteint pas 40 trades en quelques semaines.
SEANCES_MIN = 20
TRADES_MIN_PAR_CARNET = 8
DELTA_PNL_MIN_USD = 50.0
DD_MAX_PCT = 9.0
DD_ECART_MAX_PT = 1.5
COMPTE_DEFAUT = 10_000.0

CRITERES = [
    {
        "id": "live_off",
        "libelle": "Live / ordre réel OFF sur les 3 carnets",
    },
    {
        "id": "trois_carnets",
        "libelle": "Official + 2 shadows ouverts, journaux présents",
    },
    {
        "id": "alignement",
        "libelle": "Même ouvert_le et même dernière bougie 1j fermée",
    },
    {
        "id": "seances",
        "libelle": f"≥ {SEANCES_MIN} séances 1j closes depuis ouvert_le",
    },
    {
        "id": "trades",
        "libelle": f"≥ {TRADES_MIN_PAR_CARNET} trades fermés par carnet",
    },
    {
        "id": "pnl",
        "libelle": f"Shadow bat official d'au moins {DELTA_PNL_MIN_USD:.0f} USD (PnL fermé)",
    },
    {
        "id": "dd_plafond",
        "libelle": f"DD shadow ≤ {DD_MAX_PCT:.0f} % (même plafond que la barre v5)",
    },
    {
        "id": "dd_vs_official",
        "libelle": f"DD shadow ≤ DD official + {DD_ECART_MAX_PT:.1f} pt",
    },
    {
        "id": "pas_de_swap_auto",
        "libelle": "Aucun swap auto ; gel inchangé ; GO Kalis obligatoire",
    },
]


def _lire(chemin: Path) -> dict | None:
    if not chemin.exists():
        return None
    data = json.loads(chemin.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def _parse_ts(valeur: str | None) -> datetime | None:
    if not valeur:
        return None
    texte = str(valeur).replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(texte)
    except ValueError:
        try:
            dt = datetime.strptime(texte[:10], "%Y-%m-%d")
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def compter_seances_closes(ouvert_le: str | None, derniere_fermee: str | None) -> int:
    """Séances 1j dont le début est ≥ ouvert_le (minuit UTC) et déjà closes."""
    debut = _parse_ts(ouvert_le)
    fin_bougie = _parse_ts(derniere_fermee)
    if debut is None or fin_bougie is None:
        return 0
    # Début papier = minuit UTC du jour d'ouverture, comme suivre.py.
    debut_papier = datetime(debut.year, debut.month, debut.day, tzinfo=UTC)
    cal = charger_calendrier()
    # Fenêtre large : de la veille de l'ouverture jusqu'après la dernière close.
    fenetre_debut = (pd.Timestamp(debut_papier) - pd.Timedelta(days=2)).to_pydatetime()
    fenetre_fin = (pd.Timestamp(fin_bougie) + pd.Timedelta(days=2)).to_pydatetime()
    minutes = minutes_ouvertes(fenetre_debut, fenetre_fin, cal)
    if len(minutes) == 0:
        return 0
    starts, fins = _debut_fin_seance(pd.Series(minutes), cal)
    vus: set[str] = set()
    n = 0
    for start, fin in zip(starts, fins, strict=False):
        cle = str(start)
        if cle in vus:
            continue
        vus.add(cle)
        start_utc = pd.Timestamp(start).tz_convert("UTC")
        fin_utc = pd.Timestamp(fin).tz_convert("UTC")
        if start_utc < pd.Timestamp(debut_papier):
            continue
        # Close si la fin de séance est ≤ dernière bougie fermée + durée séance,
        # ou si le début de séance est ≤ dernière bougie (t = début de séance).
        if start_utc <= pd.Timestamp(fin_bougie) and fin_utc <= pd.Timestamp(fin_bougie) + pd.Timedelta(hours=24):
            n += 1
    return n


def _sorties(journal: dict | None) -> list[dict]:
    if not journal:
        return []
    return [
        ligne
        for ligne in journal.get("lignes") or []
        if isinstance(ligne, dict)
        and ligne.get("evenement") == "sortie"
        and ligne.get("resultat_usd") is not None
    ]


def _pnl_net(journal: dict | None) -> float:
    return round(sum(float(l["resultat_usd"]) for l in _sorties(journal)), 2)


def _equity_dd(journal: dict | None) -> dict[str, float]:
    """Drawdown pic-à-creux sur l'equity des trades fermés (latent exclu)."""
    compte = COMPTE_DEFAUT
    if journal:
        try:
            compte = float(journal.get("compte_usd") or COMPTE_DEFAUT)
        except (TypeError, ValueError):
            compte = COMPTE_DEFAUT
        if compte <= 0:
            compte = COMPTE_DEFAUT
    equity = compte
    peak = compte
    max_dd_usd = 0.0
    max_dd_pct = 0.0
    for ligne in _sorties(journal):
        equity += float(ligne["resultat_usd"])
        if equity > peak:
            peak = equity
        dd_usd = peak - equity
        dd_pct = (dd_usd / peak * 100.0) if peak > 0 else 0.0
        if dd_usd > max_dd_usd:
            max_dd_usd = dd_usd
        if dd_pct > max_dd_pct:
            max_dd_pct = dd_pct
    return {
        "compte_usd": round(compte, 2),
        "equity_fermee_usd": round(equity, 2),
        "perte_max_usd": round(max_dd_usd, 2),
        "perte_max_pct": round(max_dd_pct, 4),
    }


def stats_carnet(racine: Path, carnet: dict) -> dict[str, Any]:
    journal = _lire(chemin_journal(racine, carnet))
    dd = _equity_dd(journal)
    n = len(_sorties(journal))
    ouvert_le = None if journal is None else journal.get("ouvert_le")
    derniere = None if journal is None else journal.get("derniere_bougie_fermee")
    return {
        "id": carnet.get("id"),
        "role": carnet.get("role"),
        "strategie_id": (journal or {}).get("strategie_id") or carnet.get("strategie_id"),
        "params": (journal or {}).get("params") or carnet.get("params"),
        "journal": carnet.get("journal"),
        "etat": None if journal is None else journal.get("etat"),
        "ouvert_le": ouvert_le,
        "derniere_bougie_fermee": derniere,
        "score_juge": carnet.get("score_juge"),
        "nombre_trades_fermes": n,
        "resultat_net_usd": _pnl_net(journal),
        "position_ouverte": bool((journal or {}).get("position")),
        "live": False if journal is None else bool(journal.get("live")),
        "ordre_reel": False if journal is None else bool(journal.get("ordre_reel")),
        "seances_closes": compter_seances_closes(ouvert_le, derniere),
        **dd,
    }


def _critere(cid: str, ok: bool, mesure: Any, seuil: Any, motif: str) -> dict:
    libelle = next((c["libelle"] for c in CRITERES if c["id"] == cid), cid)
    return {
        "id": cid,
        "libelle": libelle,
        "ok": bool(ok),
        "mesure": mesure,
        "seuil": seuil,
        "motif": motif,
    }


def _eval_shadow(official: dict, shadow: dict, globaux: dict[str, dict]) -> dict:
    delta = round(float(shadow["resultat_net_usd"]) - float(official["resultat_net_usd"]), 2)
    dd_s = float(shadow["perte_max_pct"])
    dd_o = float(official["perte_max_pct"])
    criteres = [
        globaux["live_off"],
        globaux["trois_carnets"],
        globaux["alignement"],
        globaux["seances"],
        _critere(
            "trades",
            official["nombre_trades_fermes"] >= TRADES_MIN_PAR_CARNET
            and shadow["nombre_trades_fermes"] >= TRADES_MIN_PAR_CARNET,
            {
                "official": official["nombre_trades_fermes"],
                "shadow": shadow["nombre_trades_fermes"],
            },
            TRADES_MIN_PAR_CARNET,
            (
                f"official {official['nombre_trades_fermes']} / shadow "
                f"{shadow['nombre_trades_fermes']} (min {TRADES_MIN_PAR_CARNET})"
            ),
        ),
        _critere(
            "pnl",
            delta >= DELTA_PNL_MIN_USD,
            delta,
            DELTA_PNL_MIN_USD,
            f"delta {delta:+.2f} USD (seuil ≥ {DELTA_PNL_MIN_USD:.0f})",
        ),
        _critere(
            "dd_plafond",
            dd_s <= DD_MAX_PCT,
            dd_s,
            DD_MAX_PCT,
            f"DD shadow {dd_s:.2f} % (plafond {DD_MAX_PCT:.0f} %)",
        ),
        _critere(
            "dd_vs_official",
            dd_s <= dd_o + DD_ECART_MAX_PT,
            {"shadow": dd_s, "official": dd_o, "ecart_pt": round(dd_s - dd_o, 4)},
            DD_ECART_MAX_PT,
            f"DD shadow {dd_s:.2f} % vs official {dd_o:.2f} % (écart max {DD_ECART_MAX_PT:.1f} pt)",
        ),
        globaux["pas_de_swap_auto"],
    ]
    manquants = [c["id"] for c in criteres if not c["ok"]]
    atteinte = not manquants
    return {
        "id": shadow["id"],
        "params": shadow.get("params"),
        "score_juge": shadow.get("score_juge"),
        "resultat_net_usd": shadow["resultat_net_usd"],
        "delta_vs_official_usd": delta,
        "perte_max_pct": shadow["perte_max_pct"],
        "nombre_trades_fermes": shadow["nombre_trades_fermes"],
        "criteres": criteres,
        "manquants": manquants,
        "criteres_ok": atteinte,
        "preuve_atteinte": atteinte,
        "motif": (
            "seuils atteints — GO Kalis encore requis, gel inchangé, pas de swap auto"
            if atteinte
            else "preuve non atteinte : " + ", ".join(
                {
                    "seances": "séances",
                    "trades": "trades",
                    "pnl": "PnL",
                    "dd_plafond": "DD plafond",
                    "dd_vs_official": "DD vs official",
                    "live_off": "live",
                    "trois_carnets": "carnets",
                    "alignement": "alignement",
                    "pas_de_swap_auto": "gel",
                }.get(i, i)
                for i in manquants
            )
        ),
    }


def mesurer(racine: Path | None = None, maintenant: datetime | None = None) -> dict:
    """Mesure la preuve stats sur les 3 carnets. N'écrit rien, ne swap rien."""
    root = Path(racine) if racine else RACINE
    now = (maintenant or datetime.now(UTC)).astimezone(UTC)
    papers = charger_papers(root)
    official_cfg = carnet_official(papers)
    shadows_cfg = carnets_shadow(papers)
    carnets_cfg = carnets_liste(papers)

    official = stats_carnet(root, official_cfg) if official_cfg else None
    shadows = [stats_carnet(root, c) for c in shadows_cfg]
    tous = ([official] if official else []) + shadows

    live_flag = bool(papers.get("live") or papers.get("ordre_reel"))
    journaux_live = any(c.get("live") or c.get("ordre_reel") for c in tous)
    live_ok = (not live_flag) and (not journaux_live)

    ids = [c.get("id") for c in carnets_cfg]
    trois_ok = (
        official is not None
        and official.get("etat") == "ouvert"
        and len(shadows) >= 2
        and all(s.get("etat") == "ouvert" for s in shadows)
        and len(carnets_cfg) >= 3
    )

    ouverts = {c.get("ouvert_le") for c in tous if c}
    dernieres = {c.get("derniere_bougie_fermee") for c in tous if c}
    align_ok = (
        trois_ok
        and len(ouverts) == 1
        and None not in ouverts
        and len(dernieres) == 1
        and None not in dernieres
    )

    seances_vals = [int(c.get("seances_closes") or 0) for c in tous if c]
    seances = min(seances_vals) if seances_vals else 0
    seances_ok = seances >= SEANCES_MIN and (len(set(seances_vals)) <= 1 if seances_vals else False)

    gel_ok = GEL_BASCULE is True

    globaux = {
        "live_off": _critere(
            "live_off",
            live_ok,
            {"papers_live": papers.get("live"), "ordre_reel": papers.get("ordre_reel")},
            False,
            "live OFF" if live_ok else "live ou ordre_reel allumé — arrêt preuve",
        ),
        "trois_carnets": _critere(
            "trois_carnets",
            trois_ok,
            {"ids": ids, "n": len(carnets_cfg)},
            3,
            f"{len(carnets_cfg)} carnet(s) : {', '.join(str(i) for i in ids)}",
        ),
        "alignement": _critere(
            "alignement",
            align_ok,
            {"ouvert_le": sorted(str(x) for x in ouverts), "dernieres": sorted(str(x) for x in dernieres)},
            "même fenêtre",
            "fenêtres alignées" if align_ok else "ouvert_le ou dernière bougie divergents / manquants",
        ),
        "seances": _critere(
            "seances",
            seances_ok,
            seances,
            SEANCES_MIN,
            f"{seances} séance(s) close(s) (min {SEANCES_MIN})",
        ),
        "pas_de_swap_auto": _critere(
            "pas_de_swap_auto",
            gel_ok,
            {"gel_bascule": GEL_BASCULE, "preuve_stats_auto": False, "swap_autorise": False},
            True,
            "GEL_BASCULE reste True ; aucun swap auto ; GO Kalis requis pour lever le gel",
        ),
    }

    evals = []
    if official:
        for shadow in shadows:
            evals.append(_eval_shadow(official, shadow, globaux))

    candidates_ok = [e["id"] for e in evals if e["preuve_atteinte"]]
    atteinte = bool(candidates_ok) and live_ok and gel_ok
    manquants_globaux = [c["id"] for c in globaux.values() if not c["ok"]]

    if not live_ok:
        motif = "preuve invalide : live / ordre réel allumé"
    elif atteinte:
        motif = (
            "seuils papier atteints pour "
            + ", ".join(candidates_ok)
            + " — gel inchangé, swap interdit, GO Kalis requis"
        )
    else:
        noms = {
            "live_off": "live",
            "trois_carnets": "carnets",
            "alignement": "alignement",
            "seances": "séances",
            "trades": "trades",
            "pnl": "PnL",
            "dd_plafond": "DD plafond",
            "dd_vs_official": "DD vs official",
            "pas_de_swap_auto": "gel",
        }
        bits = [noms.get(i, i) for i in manquants_globaux]
        for e in evals:
            if e["manquants"]:
                bits.append(
                    f"{e['id']}: " + ", ".join(noms.get(i, i) for i in e["manquants"])
                )
        motif = "preuve non atteinte — " + " · ".join(bits) if bits else "preuve non atteinte"

    return {
        "horodatage": now.isoformat(),
        "etape": 2,
        "produit": "Artémis",
        "live": False,
        "ordre_reel": False,
        "gel_bascule": True,
        "swap_autorise": False,
        "preuve_stats": False,
        "preuve_stats_auto": False,
        "go_requis": True,
        "preuve_atteinte": atteinte,
        "candidates_ok": candidates_ok,
        "motif": motif,
        "criteres": CRITERES,
        "seuils": {
            "seances_min": SEANCES_MIN,
            "trades_min_par_carnet": TRADES_MIN_PAR_CARNET,
            "delta_pnl_min_usd": DELTA_PNL_MIN_USD,
            "dd_max_pct": DD_MAX_PCT,
            "dd_ecart_max_pt": DD_ECART_MAX_PT,
        },
        "globaux": list(globaux.values()),
        "official": official,
        "shadows": shadows,
        "evaluations": evals,
        "note": (
            "Mesure papier hors juge. Score juge ≠ preuve. "
            "Même si preuve_atteinte, GEL_BASCULE reste True jusqu'au GO Kalis. "
            "Live OFF. Aucun swap auto."
        ),
    }


def ecrire(racine: Path | None = None, maintenant: datetime | None = None) -> dict:
    """Écrit `labo/sorties/preuve.json`. Aucun swap, gel inchangé."""
    root = Path(racine) if racine else RACINE
    resume = mesurer(root, maintenant=maintenant)
    chemin = root / "labo" / "sorties" / "preuve.json"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    _ecrire_atomique(chemin, json.dumps(resume, ensure_ascii=False, indent=2) + "\n")
    resume["chemin"] = str(chemin)
    return resume


def resume_pour_page(mesure: dict) -> dict:
    """Sous-ensemble compact pour papier.json / dashboard."""
    return {
        "preuve_atteinte": bool(mesure.get("preuve_atteinte")),
        "preuve_stats": False,
        "preuve_stats_auto": False,
        "gel_bascule": True,
        "swap_autorise": False,
        "go_requis": True,
        "live": False,
        "ordre_reel": False,
        "motif": mesure.get("motif"),
        "seuils": mesure.get("seuils"),
        "globaux": mesure.get("globaux"),
        "evaluations": [
            {
                "id": e.get("id"),
                "delta_vs_official_usd": e.get("delta_vs_official_usd"),
                "perte_max_pct": e.get("perte_max_pct"),
                "nombre_trades_fermes": e.get("nombre_trades_fermes"),
                "preuve_atteinte": e.get("preuve_atteinte"),
                "manquants": e.get("manquants"),
                "motif": e.get("motif"),
                "criteres": e.get("criteres"),
            }
            for e in (mesure.get("evaluations") or [])
        ],
        "official": None
        if not mesure.get("official")
        else {
            "id": mesure["official"].get("id"),
            "resultat_net_usd": mesure["official"].get("resultat_net_usd"),
            "perte_max_pct": mesure["official"].get("perte_max_pct"),
            "nombre_trades_fermes": mesure["official"].get("nombre_trades_fermes"),
            "seances_closes": mesure["official"].get("seances_closes"),
        },
        "shadows": [
            {
                "id": s.get("id"),
                "resultat_net_usd": s.get("resultat_net_usd"),
                "perte_max_pct": s.get("perte_max_pct"),
                "nombre_trades_fermes": s.get("nombre_trades_fermes"),
                "seances_closes": s.get("seances_closes"),
            }
            for s in (mesure.get("shadows") or [])
        ],
        "note": mesure.get("note"),
    }


def main() -> None:
    print(json.dumps(ecrire(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
