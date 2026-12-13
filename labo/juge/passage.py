"""Passage complet du juge (spec § 5.5).

`python -m labo.juge.passage enregistrer` écrit les essais au registre (le workflow les committe) ;
`python -m labo.juge.passage juger` vérifie le registre committé et les ancres, juge chaque essai,
mesure la part de hasard des gardés, ouvre le coffre de ceux qui la passent et écrit
`labo/sorties/dernier_passage.json`.

Un verdict rendu ne change plus (spec § 5.5) : il est gardé dans `labo/sorties/registre/verdicts.json`
(une entrée par identité et version de barre, on ne fait qu'ajouter) et repris tel quel aux passages
suivants de la même version ; seuls les essais sans verdict sur cette version sont jugés. Le test
du hasard rejoue **tout le registre de la version** (copies comprises, même une stratégie retirée du
catalogue) sur les unités des gardés : retirer une stratégie ne rend pas le test plus facile.
Le coffre ne s'ouvre qu'une fois par identité, et une seule fois par (stratégie, paramètres, source) :
une retouche du fichier ne le rouvre pas. Une ouverture déjà enregistrée est reprise avec ses mesures
et rejugée avec la barre en vigueur.

Les bougies de chaque zone sont lues en minutes, puis rééchantillonnées à l'unité de chaque essai
(le test du hasard construit ses séries de contrôle sur ces mêmes minutes).
"""

import itertools
import json
import multiprocessing
import os
import subprocess
import sys
from datetime import UTC, datetime
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from labo.donnees.calendrier import charger_calendrier
from labo.donnees.stockage import lire
from labo.donnees.unites import reechantillonner
from labo.juge import ancres, coffre, registre
from labo.juge.barre import charger_barre
from labo.juge.hasard import meilleurs_par_serie
from labo.juge.iteration import prochaines, resume_utile
from labo.juge.proximite import proximite
from labo.juge.surapprentissage import mesurer_surapprentissage
from labo.juge.zones import ZONES_JUGEES, juger_essai
from labo.moteur.couts import Couts
from labo.strategies.catalogue import catalogue

RACINE_DEPOT = Path(__file__).resolve().parents[2]


class _Chemins:
    def __init__(self, racine: Path):
        self.racine = Path(racine)
        self.barre = self.racine / "labo" / "juge" / "barre.json"
        self.ancres = self.racine / "labo" / "juge" / "ancres.json"
        self.couts = self.racine / "labo" / "moteur" / "couts.json"
        self.sorties = self.racine / "labo" / "sorties"
        self.sonde = self.sorties / "sonde.json"
        self.registre = self.sorties / "registre"
        self.coffre = self.registre / "coffre.json"
        self.verdicts = self.registre / "verdicts.json"
        self.dernier_passage = self.sorties / "dernier_passage.json"
        self.donnees = self.racine / "donnees"

    def registre_version(self, barre: dict) -> Path:
        return self.registre / f"v{barre['version']}.json"


def construire_essais(barre: dict) -> list[dict]:
    """Chaque stratégie du catalogue × chaque point de sa grille (clés triées), sur la source jugée."""
    essais = []
    for strategie in catalogue():
        cles = sorted(strategie.grille)
        for valeurs in itertools.product(*(strategie.grille[k] for k in cles)):
            essais.append({
                "strategie": strategie,
                "params": dict(zip(cles, valeurs)),
                "source": barre["source_recherche_validation"],
            })
    return essais


def enregistrer_essais(racine_depot: Path = RACINE_DEPOT) -> int:
    """Écrit les essais du passage au registre de la barre en vigueur ; rend leur nombre."""
    chemins = _Chemins(racine_depot)
    barre = charger_barre(chemins.barre)
    return len(registre.enregistrer(construire_essais(barre), barre, chemins.registre_version(barre)))


def _verifier_commit(chemins: _Chemins, chemin: Path) -> None:
    relatif = chemin.relative_to(chemins.racine).as_posix()
    commit = subprocess.run(
        ["git", "-C", str(chemins.racine), "show", f"HEAD:{relatif}"], capture_output=True, check=False
    )
    if commit.returncode != 0 or not chemin.exists() or commit.stdout != chemin.read_bytes():
        raise SystemExit("registre non committé")


def _couts(chemins: _Chemins) -> Couts:
    sonde = json.loads(chemins.sonde.read_text(encoding="utf-8")) if chemins.sonde.exists() else {}
    try:
        return Couts.depuis_sonde(sonde, chemins.couts)
    except ValueError as erreur:
        raise SystemExit(str(erreur)) from erreur


def _bougies_zone(chemins: _Chemins, barre: dict, zone: str) -> pd.DataFrame:
    source = barre["source_coffre"] if zone == "coffre" else barre["source_recherche_validation"]
    debut, fin = (pd.Timestamp(d, tz="UTC") for d in barre["zones"][zone])
    bougies = lire(chemins.donnees, source, debut, fin)
    if bougies.empty:
        raise SystemExit(f"zone {zone} vide")
    return bougies


def _cles_ouvertes(
    chemins: "_Chemins", ouvertures: list[dict], zones_coffre: list | None
) -> dict[str, str]:
    """Clé (stratégie, paramètres, source) -> identité, pour la fenêtre coffre en vigueur.

    Les ouvertures d'avant la barre v3 n'ont que l'identité : on la retrouve dans les registres.
    Les ouvertures d'une autre fenêtre (coffre neuf) sont ignorées.
    """
    connues = {}
    for fichier in sorted(chemins.registre.glob("v*.json")):
        for e in json.loads(fichier.read_text(encoding="utf-8")):
            connues.setdefault(e["identite"], e)
    cles = {}
    for o in ouvertures:
        if not coffre.meme_fenetre(o, zones_coffre):
            continue
        info = o if "strategie_id" in o else connues.get(o["identite"])
        if info is not None:
            cles.setdefault(coffre.cle(info["strategie_id"], info["params"], info["source"]), o["identite"])
    return cles


_TRAVAIL: dict = {}  # données partagées avec chaque processus de calcul, posées une fois


def _initialiser(par_unite: dict, couts: Couts, barre: dict) -> None:
    _TRAVAIL.update(par_unite=par_unite, couts=couts, barre=barre)


def _juger_un(tache: tuple) -> dict:
    """Juge un essai (instance neuve) ; un arrêt du calcul est rendu au processus principal."""
    famille, unite, params = tache
    try:
        return juger_essai(_TRAVAIL["par_unite"][unite], famille(unite), params, _TRAVAIL["couts"], _TRAVAIL["barre"])
    except SystemExit as arret:
        return {"_arret": str(arret.code)}


def _juger_tous(taches: list[tuple], par_unite: dict, couts: Couts, barre: dict, processus: int | None) -> list[dict]:
    """Juge les essais, dans l'ordre, sur plusieurs processus (un seul si `processus == 1`).

    Chaque essai est indépendant : le résultat est le même qu'en série, seul le temps change.
    """
    jugees = {u: {z: par_unite[u][z] for z in ZONES_JUGEES} for u in par_unite}
    if processus == 1 or len(taches) <= 1:
        _initialiser(jugees, couts, barre)
        resultats = [_juger_un(t) for t in taches]
    else:
        with ProcessPoolExecutor(
            max_workers=processus or os.cpu_count(), mp_context=multiprocessing.get_context("spawn"),
            initializer=_initialiser, initargs=(jugees, couts, barre),
        ) as pool:
            resultats = list(pool.map(_juger_un, taches))
    for r in resultats:
        if "_arret" in r:
            raise SystemExit(r["_arret"])
    return resultats


def _lire_liste(chemin: Path) -> list[dict]:
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else []


def _seuil(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def _pluriel(n: int, mot: str) -> str:
    return f"{n} {mot}{'s' if n > 1 else ''}"


def executer(racine_depot: Path = RACINE_DEPOT, *, verifier_commit: bool = True, processus: int | None = None) -> dict:
    chemins = _Chemins(racine_depot)
    barre = charger_barre(chemins.barre)
    couts = _couts(chemins)
    essais = construire_essais(barre)

    chemin_registre = chemins.registre_version(barre)
    if verifier_commit:
        _verifier_commit(chemins, chemin_registre)
    # Avant ancres / hasard : aligner le working tree Windows (CRLF) sur les stems hash(LF).
    registre.reparer_copies(chemin_registre)
    registre.verifier(essais, chemin_registre)
    tout_le_registre = json.loads(chemin_registre.read_text(encoding="utf-8"))
    par_identite = {e["identite"]: e for e in tout_le_registre}
    entrees = [
        par_identite[registre.identite(e["strategie"], e["params"], e["source"])] for e in essais
    ]

    cal = charger_calendrier()
    minutes = {zone: _bougies_zone(chemins, barre, zone) for zone in (*ZONES_JUGEES, "coffre")}

    contenu_ancres = ancres.charger(chemins.ancres)
    if contenu_ancres["ecrites"]:
        ancres.verifier(contenu_ancres, chemins.donnees, chemins.registre, cal)
    else:
        ancres.ecrire(entrees, barre, couts, chemins.donnees, chemins.registre, cal, chemins.ancres)

    rendus = {  # un verdict ne vaut que pour la version de barre qui l'a rendu
        r["identite"]: r for r in _lire_liste(chemins.verdicts) if r["barre_version"] == barre["version"]
    }
    par_unite: dict[str, dict] = {}
    nouveaux: dict[str, tuple] = {}  # identité -> (classe de la stratégie, unité) des essais à juger
    a_juger = []  # (essai, entrée) sans verdict sur cette version, dans l'ordre des essais
    for essai, entree in zip(essais, entrees):
        if entree["identite"] in rendus:
            continue
        unite = entree["unite"]
        if unite not in par_unite:
            par_unite[unite] = {z: reechantillonner(b, unite, cal) for z, b in minutes.items()}
        nouveaux[entree["identite"]] = (type(essai["strategie"]), unite)
        a_juger.append((essai, entree))
    taches = [(type(essai["strategie"]), entree["unite"], essai["params"]) for essai, entree in a_juger]
    jugements = dict(zip((entree["identite"] for _, entree in a_juger),
                         _juger_tous(taches, par_unite, couts, barre, processus)))

    verdicts = []
    for essai, entree in zip(essais, entrees):
        if entree["identite"] in rendus:  # un verdict rendu ne change plus
            verdicts.append(rendus[entree["identite"]])
            continue
        juge = jugements[entree["identite"]]
        verdicts.append({
            "identite": entree["identite"],
            "strategie_id": entree["strategie_id"],
            "params": essai["params"],
            "barre_version": barre["version"],
            "verdict": "gardee" if juge["garde"] else "jetee",
            "motif": juge["motif"],
            "recherche": juge["recherche"],
            "validation": juge["validation"],
            "score": juge["score"],
            "part_de_hasard": None,
            "coffre": None,
            "juge_le": None,
        })

    gardes = [v for v in verdicts if v["identite"] in nouveaux and v["verdict"] == "gardee"]
    if gardes:
        # Tout le registre de la version (orphelins compris), sur les unités des gardés.
        unites_hasard = {nouveaux[v["identite"]][1] for v in gardes}
        essais_hasard = [e for e in tout_le_registre if e["unite"] in unites_hasard]
        meilleurs = meilleurs_par_serie(
            essais_hasard, {z: minutes[z] for z in ZONES_JUGEES}, couts, barre,
            racine=chemins.registre, cal=cal, processus=processus,
        )
        ouvertures = coffre.ouvertures(chemins.coffre)
        zones_coffre = list(barre["zones"]["coffre"])
        cles_ouvertes = _cles_ouvertes(chemins, ouvertures, zones_coffre)
        for v in sorted(gardes, key=lambda v: v["score"], reverse=True):
            a, b = sum(m >= v["score"] for m in meilleurs), len(meilleurs)
            v["part_de_hasard"] = f"{a}/{b}"
            if a / b > barre["hasard_max"]:
                v["motif"] = f"part de hasard {a}/{b} > {_seuil(barre['hasard_max'])}"
                continue
            v["verdict"] = "retenue"
            # Une fois par identité × fenêtre coffre : même dates → reprise + rejuger ;
            # nouvelles dates (coffre neuf) → réouverture.
            resultat = coffre.resultat_enregistre(ouvertures, v["identite"], zones_coffre)
            source = barre["source_recherche_validation"]
            deja = cles_ouvertes.get(coffre.cle(v["strategie_id"], v["params"], source))
            if resultat is None and deja is not None and deja != v["identite"]:
                v["motif"] = "coffre déjà ouvert pour cette stratégie et ces paramètres (autre version du fichier)"
                continue
            if resultat is None:
                famille, unite = nouveaux[v["identite"]]
                resultat = coffre.ouvrir(
                    v["identite"], par_unite[unite]["coffre"], famille(unite), v["params"], couts, barre,
                    chemin=chemins.coffre, source=source, zones_coffre=zones_coffre,
                )
                ouvertures = coffre.ouvertures(chemins.coffre)
                cles_ouvertes = _cles_ouvertes(chemins, ouvertures, zones_coffre)
            else:
                resultat = coffre.rejuger(resultat, barre)
            v["coffre"] = resultat
            v["motif"] = resultat["motif"]
            if resultat["passe"]:
                v["verdict"] = "confirmee"

    horodatage = datetime.now(UTC).isoformat(timespec="seconds")
    neufs = [v for v in verdicts if v["identite"] in nouveaux]
    for v in neufs:
        v["juge_le"] = horodatage
    # Proximité / itération : feedback pour apprendre, sans toucher à la barre ni aux motifs.
    proximites = {
        v["identite"]: proximite(
            {
                "garde": v["verdict"] != "jetee",
                "motif": v.get("motif") or "",
                "recherche": v.get("recherche"),
                "validation": v.get("validation"),
            },
            barre,
        )
        for v in verdicts
    }
    for v in verdicts:
        v["proximite"] = proximites[v["identite"]]
    prochaines_liste = prochaines(verdicts, proximites)
    labo = resume_utile(verdicts, proximites, prochaines_liste)
    compte = {k: sum(v["verdict"] == k for v in verdicts) for k in ("jetee", "gardee", "retenue", "confirmee")}
    rangs = labo["par_rang"]
    surapp = mesurer_surapprentissage(verdicts)
    if surapp["taux"] is None:
        surapp_txt = "surapprentissage —"
    else:
        pct = f"{100 * surapp['taux']:.0f}".replace(".", ",")
        surapp_txt = f"surapprentissage {surapp['tombes']}/{surapp['is_positifs']} ({pct} %)"
    sortie = {
        "horodatage": horodatage,
        "barre_version": barre["version"],
        "essais": len(verdicts),
        "gardes": compte["gardee"],
        "retenus": compte["retenue"],
        "confirmes": compte["confirmee"],
        "jetes": compte["jetee"],
        "verdicts": verdicts,
        "prochaines": prochaines_liste,
        "labo_utile": labo,
        "surapprentissage": surapp,
        "texte": (
            f"{_pluriel(len(verdicts), 'essai')} sur la barre v{barre['version']} : "
            f"{_pluriel(compte['confirmee'], 'confirmée')}, {_pluriel(compte['retenue'], 'retenue')}, "
            f"{_pluriel(compte['gardee'], 'gardée')}, {_pluriel(compte['jetee'], 'jetée')} "
            f"(proches {rangs.get('proche', 0)}, loin {rangs.get('loin', 0)}, "
            f"morts {rangs.get('mort', 0)} ; {surapp_txt})."
        ),
    }
    # Écrits seulement une fois tout le passage réussi : les verdicts d'abord, puis le résumé.
    if neufs:
        tous = _lire_liste(chemins.verdicts) + neufs
        registre._ecrire_atomique(chemins.verdicts, json.dumps(tous, ensure_ascii=False, indent=2) + "\n")
    registre._ecrire_atomique(
        chemins.dernier_passage, json.dumps(sortie, ensure_ascii=False, indent=2) + "\n"
    )
    return sortie


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["enregistrer"]:
        print(f"essais enregistrés : {enregistrer_essais()}")
    elif argv == ["juger"]:
        print(executer()["texte"])
    else:
        raise SystemExit("usage : python -m labo.juge.passage enregistrer|juger")


if __name__ == "__main__":
    main()
