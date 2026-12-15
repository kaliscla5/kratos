"""Multi-paper Artémis : N carnets isolés (official gelé + shadows).

Chaque carnet a son journal (ledger / état / PnL). L'official reste
`labo/papier/journal.json` — seul cible de `GEL_BASCULE` / `appliquer`.
Les shadows tournent en parallèle sans toucher live ni lever le gel.

Active : `labo/papier/papers.json`. Relance : `python -m labo.papier.carnets`
(ou le robot démo qui appelle `suivre_tous`).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from labo.juge.registre import _ecrire_atomique
from labo.papier.suivre import suivre

RACINE = Path(__file__).resolve().parents[2]
PAPIER_DIR = Path(__file__).resolve().parent
PAPERS = PAPIER_DIR / "papers.json"

ROLE_OFFICIAL = "official"
ROLE_SHADOW = "shadow"


def _lire(chemin: Path) -> dict | list | None:
    if not chemin.exists():
        return None
    return json.loads(chemin.read_text(encoding="utf-8"))


def chemin_papers(racine: Path | None = None) -> Path:
    root = Path(racine) if racine else RACINE
    return root / "labo" / "papier" / "papers.json"


def charger_papers(racine: Path | None = None) -> dict:
    """Lit papers.json ; défaut minimal si absent (official seul → journal.json)."""
    chemin = chemin_papers(racine)
    data = _lire(chemin)
    if isinstance(data, dict) and isinstance(data.get("carnets"), list) and data["carnets"]:
        return data
    return {
        "live": False,
        "ordre_reel": False,
        "produit": "Artémis",
        "official_id": "official",
        "carnets": [
            {
                "id": "official",
                "role": ROLE_OFFICIAL,
                "strategie_id": "pausegain-1j",
                "params": {"pause": 4, "amplitude": 1.7, "tenue": 6},
                "journal": "journal.json",
                "gel_bascule": True,
            }
        ],
    }


def journal_relatif(carnet: dict) -> str:
    rel = carnet.get("journal") or "journal.json"
    return str(rel).replace("\\", "/")


def chemin_journal(racine: Path, carnet: dict) -> Path:
    return Path(racine) / "labo" / "papier" / journal_relatif(carnet)


def carnets_liste(papers: dict | None = None, racine: Path | None = None) -> list[dict]:
    cfg = papers if papers is not None else charger_papers(racine)
    out = []
    for c in cfg.get("carnets") or []:
        if isinstance(c, dict) and c.get("id"):
            out.append(c)
    return out


def carnet_official(papers: dict | None = None, racine: Path | None = None) -> dict | None:
    cfg = papers if papers is not None else charger_papers(racine)
    oid = cfg.get("official_id") or "official"
    for c in carnets_liste(cfg):
        if c.get("id") == oid or c.get("role") == ROLE_OFFICIAL:
            return c
    return carnets_liste(cfg)[0] if carnets_liste(cfg) else None


def carnets_shadow(papers: dict | None = None, racine: Path | None = None) -> list[dict]:
    off = carnet_official(papers, racine)
    oid = off.get("id") if off else None
    return [
        c
        for c in carnets_liste(papers, racine)
        if c.get("role") == ROLE_SHADOW or (oid and c.get("id") != oid and c.get("role") != ROLE_OFFICIAL)
    ]


def _journal_seed(carnet: dict, *, ouvert_le: str, compte_usd: float, risque: float) -> dict:
    """Nouveau carnet ouvert, live OFF, lignes vides (rattrapage au premier suivre)."""
    role = carnet.get("role") or ROLE_SHADOW
    return {
        "etat": "ouvert",
        "carnet_id": carnet["id"],
        "role": role,
        "strategie_id": carnet.get("strategie_id") or "pausegain-1j",
        "params": dict(carnet.get("params") or {}),
        "ouvert_le": ouvert_le,
        "mode": "papier",
        "live": False,
        "ordre_reel": False,
        "compte_usd": float(compte_usd),
        "risque_par_trade": float(risque),
        "lignes": [],
        "position": None,
        "unite_papier": "1j",
        "note": (
            f"Carnet {role} « {carnet['id']} » — multi-paper Artémis. "
            f"{carnet.get('note') or ''} Live OFF. Aucun ordre réel."
        ).strip(),
    }


def assurer_carnet(
    racine: Path,
    carnet: dict,
    *,
    ouvert_le: str | None = None,
    compte_usd: float = 10_000.0,
    risque_par_trade: float = 0.01,
) -> Path:
    """Crée le journal du carnet s'il manque ; ne réécrit jamais un journal ouvert existant."""
    chemin = chemin_journal(racine, carnet)
    if chemin.exists():
        return chemin
    chemin.parent.mkdir(parents=True, exist_ok=True)
    seed = _journal_seed(
        carnet,
        ouvert_le=ouvert_le or date.today().isoformat(),
        compte_usd=compte_usd,
        risque=risque_par_trade,
    )
    _ecrire_atomique(chemin, json.dumps(seed, ensure_ascii=False, indent=2) + "\n")
    return chemin


def assurer_tous(racine: Path | None = None) -> list[Path]:
    """Seed tous les carnets manquants ; aligne ouvert_le / compte sur l'official s'il existe."""
    root = Path(racine) if racine else RACINE
    papers = charger_papers(root)
    off = carnet_official(papers)
    ouvert_le = date.today().isoformat()
    compte = 10_000.0
    risque = 0.01
    if off:
        joff = _lire(chemin_journal(root, off))
        if isinstance(joff, dict):
            ouvert_le = str(joff.get("ouvert_le") or ouvert_le)
            compte = float(joff.get("compte_usd") or compte)
            risque = float(joff.get("risque_par_trade") or risque)
    chemins = []
    for carnet in carnets_liste(papers):
        chemins.append(
            assurer_carnet(
                root, carnet, ouvert_le=ouvert_le, compte_usd=compte, risque_par_trade=risque
            )
        )
    return chemins


def _pnl_net(journal: dict | None) -> float:
    if not journal:
        return 0.0
    total = 0.0
    for ligne in journal.get("lignes") or []:
        if ligne.get("evenement") == "sortie" and ligne.get("resultat_usd") is not None:
            total += float(ligne["resultat_usd"])
    return round(total, 2)


def resume_carnet(racine: Path, carnet: dict) -> dict[str, Any]:
    """Métadonnées + PnL d'un carnet (sans recalcul moteur)."""
    chemin = chemin_journal(racine, carnet)
    journal = _lire(chemin) if chemin.exists() else None
    if not isinstance(journal, dict):
        journal = None
    n_sorties = sum(
        1 for l in (journal or {}).get("lignes") or [] if l.get("evenement") == "sortie"
    )
    return {
        "id": carnet.get("id"),
        "role": carnet.get("role"),
        "strategie_id": (journal or {}).get("strategie_id") or carnet.get("strategie_id"),
        "params": (journal or {}).get("params") or carnet.get("params"),
        "journal": journal_relatif(carnet),
        "etat": None if journal is None else journal.get("etat"),
        "ouvert_le": None if journal is None else journal.get("ouvert_le"),
        "score_juge": carnet.get("score_juge"),
        "gel_bascule": bool(carnet.get("gel_bascule")) if carnet.get("role") == ROLE_OFFICIAL else False,
        "nombre_trades_fermes": n_sorties,
        "resultat_net_usd": _pnl_net(journal),
        "position_ouverte": bool((journal or {}).get("position")),
        "position": None if journal is None else journal.get("position"),
        "live": False,
        "ordre_reel": False,
        "note": carnet.get("note"),
    }


def comparer_shadows(racine: Path | None = None) -> dict:
    """Delta PnL shadow vs official — base future pour preuve_stats (n'ouvre pas le gel).

    Ne lève jamais `GEL_BASCULE`. Export audit seulement.
    """
    root = Path(racine) if racine else RACINE
    papers = charger_papers(root)
    off = carnet_official(papers)
    if off is None:
        return {
            "live": False,
            "preuve_stats_auto": False,
            "motif": "pas de carnet official",
            "official": None,
            "shadows": [],
        }
    r_off = resume_carnet(root, off)
    shadows = []
    for c in carnets_shadow(papers):
        r = resume_carnet(root, c)
        shadows.append({
            **r,
            "delta_vs_official_usd": round(
                float(r["resultat_net_usd"]) - float(r_off["resultat_net_usd"]), 2
            ),
        })
    return {
        "live": False,
        "ordre_reel": False,
        "preuve_stats_auto": False,
        "motif": (
            "Comparaison shadow vs official pour audit. "
            "Ne lève pas GEL_BASCULE ; preuve_stats reste manuelle / décision Kalis."
        ),
        "official": r_off,
        "shadows": shadows,
    }


def suivre_tous(
    racine: Path | None = None,
    maintenant: datetime | None = None,
    prix_mark: float | None = None,
) -> dict:
    """Assure les carnets, rejoue chaque journal séance après séance, renvoie un résumé."""
    root = Path(racine) if racine else RACINE
    papers = charger_papers(root)
    if papers.get("live") or papers.get("ordre_reel"):
        raise SystemExit("papers.json live/ordre_reel allumé : arrêt")
    assurer_tous(root)
    now = (maintenant or datetime.now(UTC)).astimezone(UTC)
    resultats = []
    for carnet in carnets_liste(papers):
        chemin = chemin_journal(root, carnet)
        out = suivre(
            racine=root,
            maintenant=now,
            journal_chemin=chemin,
            prix_mark=prix_mark,
        )
        resultats.append({
            "id": carnet.get("id"),
            "role": carnet.get("role"),
            "journal": journal_relatif(carnet),
            "params": carnet.get("params"),
            **out,
            "resume": resume_carnet(root, carnet),
        })
    off = next((r for r in resultats if r.get("role") == ROLE_OFFICIAL), resultats[0] if resultats else {})
    return {
        "etat": "multi",
        "live": False,
        "ordre_reel": False,
        "nombre_carnets": len(resultats),
        "official": {
            "id": off.get("id"),
            "etat": off.get("etat"),
            "lignes_ajoutees": off.get("lignes_ajoutees", 0),
            "position": off.get("position"),
            "resultat_net_usd": (off.get("resume") or {}).get("resultat_net_usd"),
        },
        "carnets": resultats,
        "comparaison": comparer_shadows(root),
        "horodatage": now.isoformat(),
    }


def main() -> None:
    print(json.dumps(suivre_tous(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
