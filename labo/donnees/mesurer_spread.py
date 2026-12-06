"""Mesure le spread XAUUSD live via TradeLocker `get_quotes` (bp/ap).

L'historique de bougies n'a ni bid ni ask. Une photo unique dans couts.json ne
remplace pas un profil : on accumule des échantillons horodatés, on calcule la
médiane par heure UTC **seulement pour les heures réellement mesurées**, et on
n'écrit jamais d'heure inventée.

`python -m labo.donnees.mesurer_spread` — un échantillon, journal dans
labo/sorties/spreads.json.

`python -m labo.donnees.mesurer_spread --appliquer` — copie le profil mesuré
dans labo/moteur/couts.json si assez d'heures sont couvertes (sinon refuse).
"""

from __future__ import annotations

import argparse
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

from labo.donnees.tradelocker_source import SourceTradeLocker, client_depuis_environnement
from labo.juge.registre import _ecrire_atomique

RACINE = Path(__file__).resolve().parents[2]
SORTIE = RACINE / "labo" / "sorties" / "spreads.json"
CHEMIN_COUTS = RACINE / "labo" / "moteur" / "couts.json"
MIN_HEURES_DEFAUT = 12  # heures UTC distinctes avec ≥1 échantillon valide
SOURCE_COTES = "TradeLocker get_quotes (bp/ap) — compte démo"


def _journal_vide() -> dict:
    return {
        "symbole": "XAUUSD",
        "source": SOURCE_COTES,
        "echantillons": [],
        "spread_median_par_heure_utc": None,
        "heures_couvertes": 0,
        "dernier_echantillon": None,
    }


def charger(chemin: Path | None = None) -> dict:
    path = Path(chemin or SORTIE)
    if not path.exists():
        return _journal_vide()
    return json.loads(path.read_text(encoding="utf-8"))


def profil_median(echantillons: list[dict]) -> dict[str, float]:
    """Médiane du spread (ask−bid) par heure UTC ; heures sans mesure absentes."""
    par_heure: dict[int, list[float]] = {}
    for e in echantillons:
        spread = e.get("spread")
        heure = e.get("heure_utc")
        if spread is None or heure is None:
            continue
        spread = float(spread)
        if spread != spread or spread < 0 or spread == float("inf"):
            continue
        par_heure.setdefault(int(heure), []).append(spread)
    return {f"{h:02d}": float(statistics.median(vals)) for h, vals in sorted(par_heure.items())}


def _rafraichir(journal: dict) -> dict:
    echantillons = list(journal.get("echantillons") or [])
    profil = profil_median(echantillons)
    journal["echantillons"] = echantillons
    journal["spread_median_par_heure_utc"] = profil or None
    journal["heures_couvertes"] = len(profil)
    journal["dernier_echantillon"] = echantillons[-1] if echantillons else None
    journal["symbole"] = journal.get("symbole") or "XAUUSD"
    journal["source"] = journal.get("source") or SOURCE_COTES
    return journal


def ajouter_echantillon(journal: dict, echantillon: dict) -> dict:
    """Ajoute un échantillon mesuré (bid/ask/spread) ; refuse les valeurs inventées/invalides."""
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
    journal["echantillons"] = list(journal.get("echantillons") or []) + [propre]
    return _rafraichir(journal)


def echantillonner(source: SourceTradeLocker, maintenant: datetime | None = None) -> dict:
    return source.cotation(maintenant)


def appliquer_a_couts(
    journal: dict,
    chemin_couts: Path | None = None,
    min_heures: int = MIN_HEURES_DEFAUT,
) -> dict:
    """Écrit le profil mesuré dans couts.json. Refuse si couverture insuffisante.

    N'invente aucune heure manquante : `spread_par_heure` ne contient que les
    heures mesurées (le moteur prend le max connu si une heure manque).
    """
    profil = journal.get("spread_median_par_heure_utc") or {}
    if len(profil) < int(min_heures):
        raise SystemExit(
            f"profil incomplet : {len(profil)} heure(s) mesurée(s), "
            f"minimum {min_heures} pour remplacer la photo (pas d'invention)"
        )
    path = Path(chemin_couts or CHEMIN_COUTS)
    fichier = json.loads(path.read_text(encoding="utf-8"))
    spreads = [float(v) for v in profil.values()]
    spread_par_heure = {str(int(h)): float(v) for h, v in profil.items()}
    glissement = statistics.median(spreads) / 2
    echantillons = journal.get("echantillons") or []
    premier = echantillons[0]["t"] if echantillons else "?"
    dernier = echantillons[-1]["t"] if echantillons else "?"
    fichier["spread_par_heure"] = spread_par_heure
    fichier["glissement"] = glissement
    fichier["source"] = (
        f"Profil mesuré — {SOURCE_COTES}. "
        f"{len(echantillons)} échantillon(s), {len(profil)} heure(s) UTC "
        f"({premier} → {dernier}). "
        f"Médiane ask−bid par heure mesurée ; heures absentes non inventées "
        f"(moteur : max connu). Glissement = moitié de la médiane des spreads "
        f"mesurés ({glissement}). Swaps et frais d'ouverture inchangés (fiche)."
    )
    _ecrire_atomique(path, json.dumps(fichier, ensure_ascii=False, indent=2) + "\n")
    return fichier


def ecrire_journal(journal: dict, chemin: Path | None = None) -> None:
    path = Path(chemin or SORTIE)
    path.parent.mkdir(parents=True, exist_ok=True)
    _ecrire_atomique(path, json.dumps(_rafraichir(journal), ensure_ascii=False, indent=2) + "\n")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Mesurer le spread live TradeLocker (get_quotes).")
    parser.add_argument(
        "--appliquer",
        action="store_true",
        help="écrire le profil mesuré dans couts.json si assez d'heures couvertes",
    )
    parser.add_argument(
        "--min-heures",
        type=int,
        default=MIN_HEURES_DEFAUT,
        help=f"heures UTC distinctes requises pour --appliquer (défaut {MIN_HEURES_DEFAUT})",
    )
    parser.add_argument(
        "--sans-echantillon",
        action="store_true",
        help="ne pas appeler l'API ; seulement rafraîchir / appliquer le journal existant",
    )
    args = parser.parse_args(argv)

    journal = charger()
    if not args.sans_echantillon:
        source = SourceTradeLocker(client_depuis_environnement())
        echantillon = echantillonner(source, datetime.now(timezone.utc))
        journal = ajouter_echantillon(journal, echantillon)
        ecrire_journal(journal)
        print(
            f"échantillon {echantillon['t']} spread={echantillon['spread']:.4f} "
            f"→ {SORTIE} ({journal['heures_couvertes']} h couvertes)"
        )
    else:
        ecrire_journal(journal)

    if args.appliquer:
        fichier = appliquer_a_couts(journal, min_heures=args.min_heures)
        print(
            f"couts.json mis à jour : {len(fichier['spread_par_heure'])} heure(s), "
            f"glissement={fichier['glissement']}"
        )


if __name__ == "__main__":
    main()
