"""Collecte : jours UTC clos seulement (une bougie ouverte n'entre pas).

Un jour déjà stocké n'est pas réécrit, sauf le dernier s'il s'arrête avant sa dernière minute
ouverte (fichier écrit avant la fin du jour par l'ancien rafraîchissement intraday) : il est
complété, et réécrit seulement si la source rend plus de bougies.
"""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from labo.donnees.calendrier import charger_calendrier, minutes_ouvertes
from labo.donnees.integrite import controler
from labo.donnees.stockage import ecrire_jour, jours_stockes, lire

RACINE_DEPOT = Path(__file__).resolve().parents[2]
SORTIE = RACINE_DEPOT / "labo" / "sorties" / "donnees.json"
NOM_SOURCE = "tradelocker"
JOURS_DEPART = 30


def _debut_jour(jour: date) -> pd.Timestamp:
    return pd.Timestamp(jour, tz="UTC")


def collecter(source, racine: Path, nom_source: str, maintenant: datetime, cal: dict, depuis: date) -> dict:
    """Collecte chaque jour UTC entièrement clos, non encore stocké, depuis `depuis`.

    Chaque jour est écrit dès qu'il est lu et contrôlé. Si la source échoue, ce jour
    n'est pas écrit ; les jours déjà écrits restent. Un jour sans bougie est signalé
    mais pas écrit, pour qu'une collecte ultérieure puisse le remplir.
    Un jour sans minute ouverte (samedi) est ignoré.
    Rapport : {"jours": [{"jour", "bougies", "trous", "ecartees", "ecrit"}]}.
    """
    maint = pd.Timestamp(maintenant)
    maint = maint.tz_localize("UTC") if maint.tzinfo is None else maint.tz_convert("UTC")
    deja = set(jours_stockes(racine, nom_source))
    a_completer = None
    if deja and _incomplet(racine, nom_source, max(deja), maint, cal):
        a_completer = max(deja)
        deja.discard(a_completer)
        depuis = min(depuis, a_completer)
    jours = []
    jour = depuis
    while _debut_jour(jour) + pd.Timedelta(days=1) <= maint:
        debut, fin = _debut_jour(jour), _debut_jour(jour) + pd.Timedelta(days=1)
        if jour not in deja and len(minutes_ouvertes(debut, fin, cal)):
            bougies = source.bougies(debut, fin)
            retenues, rapport = controler(bougies, min(maint, fin), cal, debut=debut)
            if jour == a_completer:
                deja_la = len(lire(racine, nom_source, debut, fin))
                ecrit = len(retenues) > deja_la and ecrire_jour(racine, nom_source, jour, retenues, remplacer=True)
            else:
                ecrit = bool(len(retenues)) and ecrire_jour(racine, nom_source, jour, retenues)
            jours.append(
                {
                    "jour": jour.isoformat(),
                    "bougies": int(len(retenues)),
                    "trous": rapport["trous"],
                    "ecartees": rapport["ecartees"],
                    "ecrit": ecrit,
                }
            )
        jour += timedelta(days=1)
    return {"jours": jours}


def _incomplet(racine: Path, nom_source: str, jour: date, maint: pd.Timestamp, cal: dict) -> bool:
    """Jour clos dont le fichier s'arrête avant la dernière minute ouverte du calendrier."""
    debut = _debut_jour(jour)
    fin = debut + pd.Timedelta(days=1)
    if fin > maint:
        return False
    attendues = minutes_ouvertes(debut, fin, cal)
    if not len(attendues):
        return False
    stockees = lire(racine, nom_source, debut, fin)
    return stockees.empty or stockees["t"].max() < attendues[-1]


def choisir_depuis(stockes: list[date], maintenant: datetime, plancher: date | None) -> date:
    """Premier jour à demander. Le plancher de la sonde remplit le passé manquant."""
    if plancher is not None and (not stockes or plancher < stockes[0]):
        return plancher
    if stockes:
        return stockes[-1] + timedelta(days=1)
    return (pd.Timestamp(maintenant).tz_convert("UTC") - pd.Timedelta(days=JOURS_DEPART)).date()


def resumer(racine: Path, nom_source: str, rapport: dict, precedent: dict | None, maintenant: datetime) -> dict:
    """Contenu de donnees.json : agrégat sur tous les jours stockés, trous et écartées cumulés."""
    stockes = jours_stockes(racine, nom_source)
    ancien = ((precedent or {}).get("sources") or {}).get(nom_source, {})
    trous = list(ancien.get("trous", []))
    for j in rapport["jours"]:
        trous += [t for t in j["trous"] if t not in trous]
    ecartees = int(ancien.get("ecartees", 0)) + sum(len(j["ecartees"]) for j in rapport["jours"])

    bougies = 0
    dernier = None
    if stockes:
        tout = lire(racine, nom_source, _debut_jour(stockes[0]), _debut_jour(stockes[-1]) + pd.Timedelta(days=1))
        bougies = int(len(tout))
        if bougies:
            derniere = tout.iloc[-1]
            dernier = {"t": derniere["t"].isoformat(), "c": float(derniere["c"])}
    source = {
        "premier": stockes[0].isoformat() if stockes else None,
        "dernier": stockes[-1].isoformat() if stockes else None,
        "jours": len(stockes),
        "bougies": bougies,
        "trous": trous,
        "ecartees": ecartees,
    }
    if stockes:
        texte = f"{len(stockes)} jours de bougies minute, du {source['premier']} au {source['dernier']} ; {len(trous)} trous signalés."
    else:
        texte = "Aucune bougie stockée pour l'instant."
    maint = pd.Timestamp(maintenant)
    maint = maint.tz_localize("UTC") if maint.tzinfo is None else maint.tz_convert("UTC")
    return {
        "horodatage": maint.isoformat(),
        "sources": {nom_source: source},
        "dernier_cours": dernier,
        "texte": texte,
    }


def _plancher_sonde(chemin: Path) -> date | None:
    """Jour UTC de la plus ancienne bougie minute mesurée, s'il est écrit."""
    if not chemin.exists():
        return None
    plus = (json.loads(chemin.read_text(encoding="utf-8")).get("plus_ancienne") or {}).get("1m")
    if not plus:
        return None
    return pd.Timestamp(plus).tz_convert("UTC").date()


def rafraichir_jour_ouvert(
    source, racine: Path, nom_source: str, maintenant: datetime, cal: dict
) -> dict | None:
    """Écrit / remplace le jour UTC **en cours** (minutes réelles jusqu'à maintenant).

    Sert le papier : séance courante pour fills/stops + avance bougie sans attendre
    minuit. Live off. Pas de clôture inventée — seulement les minutes présentes.
    """
    maint = pd.Timestamp(maintenant)
    maint = maint.tz_localize("UTC") if maint.tzinfo is None else maint.tz_convert("UTC")
    jour = maint.date()
    debut, fin = _debut_jour(jour), maint
    if not len(minutes_ouvertes(debut, fin, cal)):
        return None
    bougies = source.bougies(debut, fin)
    retenues, rapport = controler(bougies, maint, cal, debut=debut)
    if retenues.empty:
        return {
            "jour": jour.isoformat(),
            "bougies": 0,
            "trous": rapport.get("trous") or [],
            "ecartees": rapport.get("ecartees") or [],
            "ecrit": False,
            "ouvert": True,
        }
    deja = lire(racine, nom_source, debut, debut + pd.Timedelta(days=1))
    # Réécrit seulement s'il y a plus de minutes (avance séance).
    if not deja.empty and len(retenues) <= len(deja) and retenues["t"].max() <= deja["t"].max():
        return {
            "jour": jour.isoformat(),
            "bougies": int(len(retenues)),
            "trous": rapport.get("trous") or [],
            "ecartees": rapport.get("ecartees") or [],
            "ecrit": False,
            "ouvert": True,
        }
    ecrit = ecrire_jour(racine, nom_source, jour, retenues, remplacer=True)
    return {
        "jour": jour.isoformat(),
        "bougies": int(len(retenues)),
        "trous": rapport.get("trous") or [],
        "ecartees": rapport.get("ecartees") or [],
        "ecrit": ecrit,
        "ouvert": True,
    }


def principal() -> None:
    from labo.donnees.tradelocker_source import SourceTradeLocker, client_depuis_environnement

    racine = RACINE_DEPOT / "donnees"
    maintenant = datetime.now(timezone.utc)
    cal = charger_calendrier()
    stockes = jours_stockes(racine, NOM_SOURCE)
    depuis = choisir_depuis(stockes, maintenant, _plancher_sonde(RACINE_DEPOT / "labo" / "sorties" / "sonde.json"))
    source = SourceTradeLocker(client_depuis_environnement())
    rapport = collecter(source, racine, NOM_SOURCE, maintenant, cal, depuis)
    seance = rafraichir_jour_ouvert(source, racine, NOM_SOURCE, maintenant, cal)
    if seance is not None:
        rapport.setdefault("jours", []).append(seance)
    precedent = json.loads(SORTIE.read_text(encoding="utf-8")) if SORTIE.exists() else None
    resume = resumer(racine, NOM_SOURCE, rapport, precedent, maintenant)
    if seance and seance.get("ecrit"):
        resume["texte"] = (
            f"{resume['texte']} Séance UTC {seance['jour']} rafraîchie "
            f"({seance['bougies']} minutes) pour le papier."
        )
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(resume, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(resume["texte"])


if __name__ == "__main__":
    principal()
