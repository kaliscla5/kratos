"""Mesure le spread XAUUSD live via TradeLocker `get_quotes` (bp/ap).

L'historique de bougies n'a ni bid ni ask. Une photo unique dans couts.json ne
remplace pas un profil : on accumule des échantillons horodatés, on calcule la
médiane par heure UTC **seulement pour les heures réellement mesurées**, et on
n'écrit jamais d'heure inventée.

Exclusions (ne comptent pas pour la médiane ni pour --appliquer) :
- marché fermé (calendrier or : week-end, pause quotidienne NY) ;
- prix figés (même bid et ask que l'échantillon précédent — cotation morte).

`python -m labo.donnees.mesurer_spread` — un échantillon, journal dans
labo/sorties/spreads.json. Marché fermé / prix figé : n'ajoute pas.

`python -m labo.donnees.mesurer_spread --appliquer` — copie le profil mesuré
dans labo/moteur/couts.json si assez d'heures **et** assez de jours utiles
(2–4 semaines, défaut 14 j) ; sinon refuse. Ne pas réappliquer juste après
un nettoyage du filtre.
"""

from __future__ import annotations

import argparse
import json
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

from labo.donnees.calendrier import charger_calendrier, minute_ouverte
from labo.donnees.tradelocker_source import SourceTradeLocker, client_depuis_environnement
from labo.juge.registre import _ecrire_atomique

RACINE = Path(__file__).resolve().parents[2]
SORTIE = RACINE / "labo" / "sorties" / "spreads.json"
CHEMIN_COUTS = RACINE / "labo" / "moteur" / "couts.json"
MIN_HEURES_DEFAUT = 12  # heures UTC distinctes avec ≥1 échantillon utile
MIN_JOURS_AVANT_APPLIQUER = 14  # 2 semaines utiles avant de réécrire couts.json
SOURCE_COTES = "TradeLocker get_quotes (bp/ap) — compte démo"
MOTIF_MARCHE_FERME = "marche_ferme"
MOTIF_PRIX_FIGE = "prix_fige"


def _journal_vide() -> dict:
    return {
        "symbole": "XAUUSD",
        "source": SOURCE_COTES,
        "echantillons": [],
        "spread_median_par_heure_utc": None,
        "heures_couvertes": 0,
        "echantillons_utiles": 0,
        "echantillons_exclus": 0,
        "dernier_echantillon": None,
    }


def charger(chemin: Path | None = None) -> dict:
    path = Path(chemin or SORTIE)
    if not path.exists():
        return _journal_vide()
    return json.loads(path.read_text(encoding="utf-8"))


def _parse_t(valeur: str | datetime) -> datetime:
    if isinstance(valeur, datetime):
        t = valeur
    else:
        t = datetime.fromisoformat(str(valeur))
    if t.tzinfo is None:
        return t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc)


def motif_exclusion(
    echantillon: dict,
    precedent: dict | None = None,
    cal: dict | None = None,
) -> str | None:
    """Motif d'exclusion, ou None si l'échantillon est utilisable pour la médiane."""
    t = _parse_t(echantillon["t"])
    if not minute_ouverte(t, cal):
        return MOTIF_MARCHE_FERME
    if precedent is not None:
        try:
            meme_bid = float(echantillon["bid"]) == float(precedent["bid"])
            meme_ask = float(echantillon["ask"]) == float(precedent["ask"])
        except (KeyError, TypeError, ValueError):
            meme_bid = meme_ask = False
        if meme_bid and meme_ask:
            return MOTIF_PRIX_FIGE
    return None


def annoter_exclusions(echantillons: list[dict], cal: dict | None = None) -> list[dict]:
    """Recalcule `exclu` sur chaque échantillon (ordre chronologique)."""
    regles = cal if cal is not None else charger_calendrier()
    ordonnes = sorted(echantillons, key=lambda e: _parse_t(e["t"]))
    annotes: list[dict] = []
    precedent: dict | None = None
    for brut in ordonnes:
        e = {
            "t": str(brut["t"]),
            "heure_utc": int(brut["heure_utc"]),
            "bid": float(brut["bid"]),
            "ask": float(brut["ask"]),
            "spread": float(brut["spread"]),
        }
        motif = motif_exclusion(e, precedent, regles)
        if motif:
            e["exclu"] = motif
        annotes.append(e)
        precedent = e
    return annotes


def echantillons_utiles(echantillons: list[dict], cal: dict | None = None) -> list[dict]:
    """Échantillons sans exclusion (marché ouvert, prix non figés)."""
    return [e for e in annoter_exclusions(echantillons, cal) if "exclu" not in e]


def profil_median(echantillons: list[dict], cal: dict | None = None) -> dict[str, float]:
    """Médiane du spread (ask−bid) par heure UTC ; heures sans mesure utile absentes."""
    par_heure: dict[int, list[float]] = {}
    for e in echantillons_utiles(echantillons, cal):
        spread = float(e["spread"])
        if spread != spread or spread < 0 or spread == float("inf"):
            continue
        par_heure.setdefault(int(e["heure_utc"]), []).append(spread)
    return {f"{h:02d}": float(statistics.median(vals)) for h, vals in sorted(par_heure.items())}


def _rafraichir(journal: dict, cal: dict | None = None) -> dict:
    echantillons = annoter_exclusions(list(journal.get("echantillons") or []), cal)
    utiles = [e for e in echantillons if "exclu" not in e]
    profil = profil_median(echantillons, cal)
    journal["echantillons"] = echantillons
    journal["spread_median_par_heure_utc"] = profil or None
    journal["heures_couvertes"] = len(profil)
    journal["echantillons_utiles"] = len(utiles)
    journal["echantillons_exclus"] = len(echantillons) - len(utiles)
    journal["dernier_echantillon"] = echantillons[-1] if echantillons else None
    journal["symbole"] = journal.get("symbole") or "XAUUSD"
    journal["source"] = journal.get("source") or SOURCE_COTES
    return journal


def ajouter_echantillon(journal: dict, echantillon: dict, cal: dict | None = None) -> dict:
    """Ajoute un échantillon mesuré (bid/ask/spread) ; refuse les valeurs inventées/invalides.

    Marché fermé ou prix figé vs le précédent : lève ValueError (ne pas polluer le journal).
    """
    for cle in ("t", "heure_utc", "bid", "ask", "spread"):
        if cle not in echantillon:
            raise ValueError(f"échantillon incomplet : {cle}")
    bid, ask, spread = float(echantillon["bid"]), float(echantillon["ask"]), float(echantillon["spread"])
    if bid != bid or ask != ask or spread != spread:
        raise ValueError("échantillon non fini")
    if ask < bid or spread < 0 or abs((ask - bid) - spread) > 1e-9:
        raise ValueError("échantillon bid/ask/spread incohérent")
    propre = {
        "t": str(echantillon["t"]),
        "heure_utc": int(echantillon["heure_utc"]),
        "bid": bid,
        "ask": ask,
        "spread": spread,
    }
    if not (0 <= propre["heure_utc"] <= 23):
        raise ValueError("heure_utc hors 0–23")
    journal = dict(journal)
    existants = list(journal.get("echantillons") or [])
    precedent = existants[-1] if existants else None
    motif = motif_exclusion(propre, precedent, cal)
    if motif == MOTIF_MARCHE_FERME:
        raise ValueError("échantillon marché fermé")
    if motif == MOTIF_PRIX_FIGE:
        raise ValueError("échantillon prix figé")
    journal["echantillons"] = existants + [propre]
    return _rafraichir(journal, cal)


def echantillonner(source: SourceTradeLocker, maintenant: datetime | None = None) -> dict:
    return source.cotation(maintenant)


def _span_jours_utiles(utiles: list[dict]) -> float:
    if len(utiles) < 2:
        return 0.0
    premier = _parse_t(utiles[0]["t"])
    dernier = _parse_t(utiles[-1]["t"])
    return max(0.0, (dernier - premier) / timedelta(days=1))


def appliquer_a_couts(
    journal: dict,
    chemin_couts: Path | None = None,
    min_heures: int = MIN_HEURES_DEFAUT,
    min_jours: int = MIN_JOURS_AVANT_APPLIQUER,
    cal: dict | None = None,
) -> dict:
    """Écrit le profil mesuré dans couts.json. Refuse si couverture / durée insuffisante.

    N'invente aucune heure manquante : `spread_par_heure` ne contient que les
    heures mesurées utiles (le moteur prend le max connu si une heure manque).
    Exige une fenêtre d'échantillons utiles ≥ `min_jours` (défaut 14) avant
    de réécrire les coûts — mesure propre d'abord, réapplication ensuite.
    """
    journal = _rafraichir(dict(journal), cal)
    profil = journal.get("spread_median_par_heure_utc") or {}
    if len(profil) < int(min_heures):
        raise SystemExit(
            f"profil incomplet : {len(profil)} heure(s) mesurée(s) utile(s), "
            f"minimum {min_heures} pour remplacer la photo (pas d'invention)"
        )
    utiles = [e for e in journal["echantillons"] if "exclu" not in e]
    span = _span_jours_utiles(utiles)
    if span < float(min_jours):
        raise SystemExit(
            f"fenêtre trop courte : {span:.1f} jour(s) utile(s), "
            f"minimum {min_jours} avant de réappliquer (accumuler 2–4 semaines)"
        )
    path = Path(chemin_couts or CHEMIN_COUTS)
    fichier = json.loads(path.read_text(encoding="utf-8"))
    spreads = [float(v) for v in profil.values()]
    spread_par_heure = {str(int(h)): float(v) for h, v in profil.items()}
    glissement = statistics.median(spreads) / 2
    premier = utiles[0]["t"] if utiles else "?"
    dernier = utiles[-1]["t"] if utiles else "?"
    exclus = int(journal.get("echantillons_exclus") or 0)
    fichier["spread_par_heure"] = spread_par_heure
    fichier["glissement"] = glissement
    fichier["source"] = (
        f"Profil mesuré — {SOURCE_COTES}. "
        f"{len(utiles)} échantillon(s) utile(s) ({exclus} exclu(s) marché fermé / prix figé), "
        f"{len(profil)} heure(s) UTC ({premier} → {dernier}, {span:.1f} j). "
        f"Médiane ask−bid par heure mesurée ; heures absentes non inventées "
        f"(moteur : max connu). Glissement = moitié de la médiane des spreads "
        f"mesurés ({glissement}). Swaps et frais d'ouverture inchangés (fiche)."
    )
    _ecrire_atomique(path, json.dumps(fichier, ensure_ascii=False, indent=2) + "\n")
    return fichier


def ecrire_journal(journal: dict, chemin: Path | None = None, cal: dict | None = None) -> None:
    path = Path(chemin or SORTIE)
    path.parent.mkdir(parents=True, exist_ok=True)
    _ecrire_atomique(path, json.dumps(_rafraichir(journal, cal), ensure_ascii=False, indent=2) + "\n")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Mesurer le spread live TradeLocker (get_quotes).")
    parser.add_argument(
        "--appliquer",
        action="store_true",
        help="écrire le profil mesuré dans couts.json si assez d'heures et de jours utiles",
    )
    parser.add_argument(
        "--min-heures",
        type=int,
        default=MIN_HEURES_DEFAUT,
        help=f"heures UTC distinctes utiles requises pour --appliquer (défaut {MIN_HEURES_DEFAUT})",
    )
    parser.add_argument(
        "--min-jours",
        type=int,
        default=MIN_JOURS_AVANT_APPLIQUER,
        help=(
            f"jours utiles (premier→dernier échantillon utile) requis pour --appliquer "
            f"(défaut {MIN_JOURS_AVANT_APPLIQUER} = 2 semaines)"
        ),
    )
    parser.add_argument(
        "--sans-echantillon",
        action="store_true",
        help="ne pas appeler l'API ; seulement rafraîchir / appliquer le journal existant",
    )
    args = parser.parse_args(argv)

    cal = charger_calendrier()
    journal = charger()
    if not args.sans_echantillon:
        source = SourceTradeLocker(client_depuis_environnement())
        echantillon = echantillonner(source, datetime.now(timezone.utc))
        existants = list(journal.get("echantillons") or [])
        precedent = existants[-1] if existants else None
        motif = motif_exclusion(echantillon, precedent, cal)
        if motif:
            ecrire_journal(journal, cal=cal)  # ré-annote l'existant sans ajouter
            print(
                f"échantillon exclu ({motif}) {echantillon['t']} "
                f"spread={echantillon['spread']:.4f} — non ajouté "
                f"({journal.get('heures_couvertes', 0)} h utiles)"
            )
        else:
            journal = ajouter_echantillon(journal, echantillon, cal=cal)
            ecrire_journal(journal, cal=cal)
            print(
                f"échantillon {echantillon['t']} spread={echantillon['spread']:.4f} "
                f"→ {SORTIE} ({journal['heures_couvertes']} h utiles, "
                f"{journal['echantillons_exclus']} exclu(s))"
            )
    else:
        ecrire_journal(journal, cal=cal)
        journal = charger()

    if args.appliquer:
        fichier = appliquer_a_couts(
            journal,
            min_heures=args.min_heures,
            min_jours=args.min_jours,
            cal=cal,
        )
        print(
            f"couts.json mis à jour : {len(fichier['spread_par_heure'])} heure(s), "
            f"glissement={fichier['glissement']}"
        )


if __name__ == "__main__":
    main()
