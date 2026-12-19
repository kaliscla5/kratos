"""Écrit un fichier JSON par section de la page, dans labo/sorties/ (spec § 5.6).

`python -m labo.sorties.ecrire` lit les sorties déjà produites (sonde, données, dernier passage),
la barre, les coûts, le catalogue et les décisions, puis écrit : apercu, recherche, cartes,
strategies, banque, couts, machines, papier, agents, decisions.

Un fichier source manquant donne une section « pas encore produit », jamais une erreur.
`preuve.json` : mesure de la preuve stats papier (official + shadows), sans lever le gel.
Chaque sortie porte « horodatage » (cette écriture), « etape » et, quand elle découle d'un
fichier, « source_horodatage » (l'horodatage de ce fichier) pour que la page montre l'âge des données.
"""

import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from labo.juge.registre import _ecrire_atomique
from labo.juge.surapprentissage import mesurer_surapprentissage
from labo.moteur.couts import Couts
from labo.robot.sante import evaluer_sante
from labo.strategies.catalogue import catalogue

RACINE_DEPOT = Path(__file__).resolve().parents[2]
ABSENT = {"etat": "pas encore produit"}
VERDICTS = ("jetee", "gardee", "retenue", "confirmee")
PLURIELS = {"confirmee": "confirmees", "retenue": "retenues", "gardee": "gardees", "jetee": "jetees"}


def _lire(chemin: Path) -> dict | list | None:
    chemin = Path(chemin)
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None


def _famille(strategie) -> str:
    return type(strategie).__name__.lower()


def _racine_carte(nom: str) -> str:
    """Racine logique pour le dashboard (pause* → pause, etc.)."""
    try:
        from labo.agents.faiseur import racine_logique
    except ImportError:
        return nom
    return racine_logique(f"{nom}-x")


def _familles() -> dict[str, list]:
    """Famille -> instances du catalogue (une par unité)."""
    familles = defaultdict(list)
    for s in catalogue():
        familles[_famille(s)].append(s)
    return dict(familles)


def _apercu(donnees, passage, nb_strategies: int) -> dict:
    if donnees is None:
        resume = dict(ABSENT)
    else:
        sources = donnees.get("sources") or {}
        source = sources.get("tradelocker") or next(iter(sources.values()), {})
        resume = {
            "derniere_mise_a_jour": donnees.get("horodatage"),
            "dernier_cours": donnees.get("dernier_cours"),
            "periode": {"premier": source.get("premier"), "dernier": source.get("dernier")},
            "jours": source.get("jours"),
            "bougies": source.get("bougies"),
        }
    verdicts = None
    surapp = mesurer_surapprentissage(None)
    if passage is not None:
        liste = passage.get("verdicts") or []
        verdicts = {k: sum(v["verdict"] == k for v in liste) for k in VERDICTS}
        # Reprise du bloc passage si déjà calculé par le juge ; sinon mesure locale.
        brut = passage.get("surapprentissage")
        surapp = brut if isinstance(brut, dict) and "taux" in brut else mesurer_surapprentissage(liste)
    return {
        "donnees": resume,
        "source_horodatage": (donnees or {}).get("horodatage"),
        "strategies": nb_strategies,
        "verdicts": verdicts,
        "surapprentissage": surapp,
        "passage_horodatage": (passage or {}).get("horodatage"),
        "interrupteur": "éteint",
    }


def _recherche(sonde, donnees) -> dict:
    if sonde is None and donnees is None:
        return dict(ABSENT)
    sources = (donnees or {}).get("sources") or {}
    tl = sources.get("tradelocker")
    if tl is None:
        etat_tl = "pas encore produit"
    else:
        etat_tl = f"{tl.get('jours', 0)} jours stockés, {len(tl.get('trous', []))} trous signalés"
    if sonde is None:
        comparaison = dict(ABSENT)
        historique = dict(ABSENT)
    else:
        comparaison = {
            "bid_ask": sonde.get("bid_ask"),
            "plus_ancienne": sonde.get("plus_ancienne"),
            "spread_median_par_heure_utc": sonde.get("spread_median_par_heure_utc"),
            "heures_sans_bougie": sonde.get("heures_sans_bougie"),
            "erreurs_debit": sonde.get("erreurs_debit"),
        }
        long = sonde.get("verdict_historique_long")
        historique = {"etat": "utile" if long == "necessaire" else "inutile" if long == "inutile" else "inconnu"}
    return {
        "sources": {"tradelocker": {"etat": etat_tl}, "historique": historique},
        "comparaison": comparaison,
        "source_horodatage": (sonde or donnees).get("mesure_le" if sonde else "horodatage"),
    }


def _cartes(familles) -> dict:
    """Cartes = idée + mécanisme lisible (comment ça marche), sans chiffre inventé."""
    cartes = []
    for nom, instances in familles.items():
        classe = type(instances[0])
        cartes.append({
            "id": nom,
            "idee": classe.idee,
            "description": classe.description,
            "racine": _racine_carte(nom),
            "mecanisme": classe.description,
        })
    return {"cartes": cartes}


def _strategies(familles, passage) -> dict:
    meilleurs: dict[str, dict] = {}
    for v in (passage or {}).get("verdicts", []):
        courant = meilleurs.get(v["strategie_id"])
        score = v.get("score")
        if courant is None:
            meilleurs[v["strategie_id"]] = v
        elif score is not None and (courant.get("score") is None or score > courant["score"]):
            meilleurs[v["strategie_id"]] = v
    sortie = []
    for nom, instances in familles.items():
        classe = type(instances[0])
        unites = {}
        for s in instances:
            v = meilleurs.get(s.id)
            unites[s.unite] = None if v is None else {
                k: v[k] for k in ("params", "verdict", "score", "recherche", "validation", "motif")
            }
        sortie.append({
            "id": nom,
            "description": classe.description,
            "idee": classe.idee,
            "racine": _racine_carte(nom),
            "mecanisme": classe.description,
            "unites": unites,
            "grille": classe.grille,
        })
    return {"strategies": sortie, "source_horodatage": (passage or {}).get("horodatage")}


def _banque(passage) -> dict:
    if passage is None:
        return dict(ABSENT)
    sortie = {PLURIELS[k]: [] for k in VERDICTS}
    for v in passage["verdicts"]:
        sortie[PLURIELS[v["verdict"]]].append({
            "strategie_id": v["strategie_id"], "params": v["params"], "motif": v["motif"],
            "score": v["score"], "part_de_hasard": v.get("part_de_hasard"),
        })
    sortie["source_horodatage"] = passage.get("horodatage")
    return sortie


def _couts(racine: Path, sonde) -> dict:
    chemin = racine / "labo" / "moteur" / "couts.json"
    fichier = _lire(chemin)
    if fichier is None:
        return dict(ABSENT)
    sonde = sonde or {}
    spreads = _lire(racine / "labo" / "sorties" / "spreads.json") or {}
    origine_spread = "sonde" if (sonde.get("spread_median_par_heure") or sonde.get("spread_median_par_heure_utc")) else "couts.json"
    horodatage = sonde.get("mesure_le") or (spreads.get("dernier_echantillon") or {}).get("t")
    try:
        couts = Couts.depuis_sonde(sonde, chemin)
    except ValueError as erreur:
        return {
            "etat": "incomplet", "erreur": str(erreur),
            "valeurs": {k: fichier.get(k) for k in ("spread_par_heure", "glissement", "swap_long", "swap_court")},
            "mesure_live": {
                "heures_couvertes": spreads.get("heures_couvertes"),
                "spread_median_par_heure_utc": spreads.get("spread_median_par_heure_utc"),
            },
            "source_horodatage": horodatage,
        }

    def origine_swap(champ):
        return "sonde" if sonde.get(champ) is not None else "couts.json"

    return {
        "etat": "complet",
        "spread_par_heure": {"valeurs": {f"{h:02d}": v for h, v in sorted(couts.spread_par_heure.items())},
                             "origine": origine_spread},
        "glissement": {"valeur": couts.glissement,
                       "origine": "couts.json" if fichier.get("glissement") is not None else "calculé : moitié du spread médian"},
        "swap_long": {"valeur": couts.swap_long, "origine": origine_swap("swap_long")},
        "swap_court": {"valeur": couts.swap_court, "origine": origine_swap("swap_court")},
        "mesure_live": {
            "heures_couvertes": spreads.get("heures_couvertes"),
            "echantillons": len(spreads.get("echantillons") or []),
            "spread_median_par_heure_utc": spreads.get("spread_median_par_heure_utc"),
            "dernier_echantillon": spreads.get("dernier_echantillon"),
        },
        "source_horodatage": horodatage,
        "source": fichier.get("source"),
    }


def _robot_etat(racine: Path) -> str:
    config = racine / "labo" / "robot" / "config.json"
    if not config.exists():
        return "pas encore branché, étape 2"
    data = _lire(config) or {}
    if data.get("ordre_reel") or data.get("live"):
        return "erreur : live/ordre_reel ne doivent pas être allumés"
    battement = _lire(racine / "labo" / "sorties" / "robot.json") or {}
    if data.get("etat") == "en_marche" or battement.get("etat") == "en_marche":
        return (
            "démo en marche (garde-fou + stop avec l'ordre), interrupteur éteint — étape 2"
        )
    return (
        "démo préparée (garde-fou + stop avec l'ordre), interrupteur éteint — étape 2"
    )


def _machines(sonde, donnees, passage, racine: Path, maintenant: datetime | None = None) -> dict:
    def succes(h):
        return {"dernier_succes": h}

    robot_json = _lire(racine / "labo" / "sorties" / "robot.json") or {}
    config = _lire(racine / "labo" / "robot" / "config.json") or {}
    attendre = config.get("etat") == "en_marche" or robot_json.get("etat") == "en_marche"
    sante = evaluer_sante(
        robot_json,
        donnees or {},
        maintenant,
        attendre_battement=attendre,
    )
    return {
        "workflows": {
            "donnees": succes((donnees or {}).get("horodatage")),
            "juge": succes((passage or {}).get("horodatage")),
            "sonde": succes((sonde or {}).get("mesure_le")),
            "robot_demo": succes(robot_json.get("horodatage")),
        },
        "courtier": "TradeLocker démo, lecture seule",
        "robot": _robot_etat(racine),
        "interrupteur_ordre_reel": False,
        "robot_detail": {
            "etat": robot_json.get("etat") or config.get("etat"),
            "strategie_id": robot_json.get("strategie_id"),
            "ordre": robot_json.get("ordre"),
            "texte": robot_json.get("texte"),
        },
        "sante": sante,
        "alertes": sante.get("alertes") or [],
    }


def _decisions(racine: Path) -> dict:
    """Décisions en attente et prises ; un fichier mal formé est signalé sans arrêter l'écriture."""
    toutes, mal_formees = [], []
    for chemin in sorted((racine / "labo" / "decisions").glob("*.json")):
        try:
            d = json.loads(chemin.read_text(encoding="utf-8"))
        except json.JSONDecodeError as erreur:
            mal_formees.append({"fichier": chemin.name, "motif": f"JSON illisible : {erreur.msg}"})
            continue
        if not isinstance(d, dict) or d.get("statut") not in ("en_attente", "prise"):
            mal_formees.append({"fichier": chemin.name, "motif": "statut absent ou inconnu"})
            continue
        toutes.append(d)
    return {
        "en_attente": [d for d in toutes if d["statut"] == "en_attente"],
        "prises": [d for d in toutes if d["statut"] == "prise"],
        "mal_formees": mal_formees,
    }


# Méthode Jesse : l'IA propose, le code juge. Ordre figé — agents chercheurs en dernier.
ROLES_JESSE = [
    {"id": "eclaireur", "role": "Éclaireur", "fait": "Cherche des sources ; saute le déjà vu.", "mode": "propose"},
    {"id": "lecteur", "role": "Lecteur", "fait": "Lit une source fournie, sans inventer de chiffre.", "mode": "propose"},
    {"id": "resumeur", "role": "Résumeur", "fait": "Réduit en idées sans résultat de marché.", "mode": "propose"},
    {"id": "faiseur", "role": "Faiseur", "fait": "Écrit une grille / spec avant le juge.", "mode": "propose"},
    {"id": "moteur", "role": "Moteur", "fait": "Rejoue bougie par bougie, coûts inclus.", "mode": "juge"},
    {"id": "filtre", "role": "Filtre", "fait": "Applique la barre écrite ; note chaque mort.", "mode": "juge"},
]


def _suivi_papier(racine: Path) -> dict | None:
    return _lire(racine / "labo" / "decisions" / "suivi-papier.json")


def _journal(racine: Path) -> dict | None:
    return _lire(racine / "labo" / "papier" / "journal.json")


def _preuve_stats_papier(racine: Path) -> dict | None:
    """Mesure preuve stats (seuils écrits). Ne lève pas le gel, n'autorise aucun swap."""
    try:
        from labo.papier.preuve import mesurer, resume_pour_page
    except ImportError:
        return None
    try:
        return resume_pour_page(mesurer(racine))
    except Exception:
        return None


def _carnets_papier(racine: Path) -> dict:
    """Résumés multi-paper (official + shadows) pour la page — sans toucher l'officiel."""
    try:
        from labo.papier.carnets import (
            carnets_liste,
            charger_papers,
            comparer_shadows,
            resume_carnet,
        )
    except ImportError:
        return {"multi": False, "carnets": [], "comparaison": None, "preuve_stats": None}
    papers = charger_papers(racine)
    resumes = [resume_carnet(racine, c) for c in carnets_liste(papers)]
    return {
        "multi": len(resumes) > 1,
        "nombre_carnets": len(resumes),
        "carnets": resumes,
        "comparaison": comparer_shadows(racine) if resumes else None,
        "preuve_stats": _preuve_stats_papier(racine),
        "note": papers.get("note"),
    }


def _proposition_valide(racine: Path) -> dict | None:
    """Proposition Faiseur si présente et valide (sinon None — pas d'autopilote)."""
    try:
        from labo.agents.faiseur import lire_proposition
    except ImportError:
        return None
    return lire_proposition(racine)


def _lecture_valide(racine: Path) -> dict | None:
    """Lecture Lecteur si présente et valide (idées sans chiffre)."""
    try:
        from labo.agents.lecteur import lire_lecture
    except ImportError:
        return None
    return lire_lecture(racine)


def _resume_valide(racine: Path) -> dict | None:
    """Résumé Résumeur si présent et valide (idées sans chiffre marché)."""
    try:
        from labo.agents.resumeur import lire_resume
    except ImportError:
        return None
    return lire_resume(racine)


def _eclaireur_valide(racine: Path) -> dict | None:
    """Rapport Éclaireur si présent et valide (sources locales)."""
    try:
        from labo.agents.eclaireur import lire_eclaireur
    except ImportError:
        return None
    return lire_eclaireur(racine)


def _etapes_agents(
    labo_utile,
    confirmees: list,
    journal: dict | None,
    robot_prep: bool,
    robot_marche: bool,
    proposition: dict | None = None,
    lecture: dict | None = None,
    resume: dict | None = None,
    eclaireur: dict | None = None,
) -> list[dict]:
    journal_ouvert = bool(journal and journal.get("etat") == "ouvert")
    if robot_marche:
        robot_etat, robot_fait = "fait", (
            "Robot démo en marche : stop avec l'ordre, garde-fou, interrupteur réel éteint, live verrouillé."
        )
    elif robot_prep:
        robot_etat, robot_fait = "fait", (
            "Robot démo et garde-fous prêts : stop avec l'ordre, interrupteur éteint, live verrouillé."
        )
    elif confirmees:
        robot_etat, robot_fait = "suivant", (
            "Robot démo et garde-fous — à brancher maintenant qu'une stratégie "
            "est confirmée (encore éteint)."
        )
    else:
        robot_etat, robot_fait = "pas encore branché", "Robot démo et garde-fous — pas encore branché."

    if journal_ouvert:
        journal_etat, journal_fait = "fait", (
            "Journal papier ouvert pour la stratégie choisie. Lignes à remplir séance après séance."
        )
    elif confirmees:
        journal_etat, journal_fait = "attend_decision", (
            "Journal papier des trades suivis — attend le oui de Kalis "
            "dans Décisions (étape 3)."
        )
    else:
        journal_etat, journal_fait = "pas encore branché", (
            "Journal papier des trades suivis — pas encore branché."
        )

    if proposition:
        agents_etat, agents_fait = "proposition_prete", (
            "Faiseur : une proposition prête (labo/sorties/proposition.json). "
            "Matérialisation auto → catalogue → juge.yml (live off) — pas d'ordre réel."
        )
    elif resume:
        agents_etat, agents_fait = "resume_pret", (
            "Résumeur : idées synthétisées (labo/sorties/resume.json). "
            "À nourrir le Faiseur — pas d'autopilote merge."
        )
    elif lecture:
        agents_etat, agents_fait = "lecture_prete", (
            "Lecteur : idées qualitatives prêtes (labo/sorties/lecture.json). "
            "À nourrir le Résumeur / Faiseur — pas d'autopilote merge."
        )
    elif eclaireur:
        agents_etat, agents_fait = "eclaireur_pret", (
            "Éclaireur : sources locales proposées (labo/sorties/eclaireur.json). "
            "À passer au Lecteur — pas d'autopilote merge."
        )
    else:
        agents_etat, agents_fait = "faiseur_pret", (
            "Faiseur + Lecteur + Résumeur + Éclaireur branchés. "
            "`python -m labo.agents` / `.lecteur` / `.resumeur` / `.eclaireur` "
            "— pas d'autopilote merge."
        )

    return [
        {
            "id": 1,
            "nom": "labo_utile",
            "etat": "fait" if labo_utile else "en cours",
            "fait": (
                "Mémoire du juge : motifs, proximité, itération, critère "
                "idées / proches / mortes / prochaine hypothèse."
            ),
        },
        {"id": 2, "nom": "robot_demo", "etat": robot_etat, "fait": robot_fait},
        {"id": 3, "nom": "journal_papier", "etat": journal_etat, "fait": journal_fait},
        {
            "id": 4,
            "nom": "agents_recherche",
            "etat": agents_etat,
            "fait": agents_fait,
        },
    ]


def _agents(passage, racine: Path) -> dict:
    """Section agents : rôles Jesse + proposeurs (ne jugent pas)."""
    labo = (passage or {}).get("labo_utile")
    prochaines = (passage or {}).get("prochaines") or []
    confirmees = [v for v in (passage or {}).get("verdicts", []) if v.get("verdict") == "confirmee"]
    journal = _journal(racine)
    config = _lire(racine / "labo" / "robot" / "config.json") or {}
    robot_prep = bool(config)
    robot_marche = config.get("etat") == "en_marche" or (
        (_lire(racine / "labo" / "sorties" / "robot.json") or {}).get("etat") == "en_marche"
    )
    proposition = _proposition_valide(racine)
    lecture = _lecture_valide(racine)
    resume = _resume_valide(racine)
    eclaireur = _eclaireur_valide(racine)
    if proposition:
        etat = "proposition_prete"
    elif resume:
        etat = "resume_pret"
    elif lecture:
        etat = "lecture_prete"
    elif eclaireur:
        etat = "eclaireur_pret"
    else:
        etat = "faiseur_pret"
    return {
        "etat": etat,
        "devise": "L'IA propose, le code juge. Grille auto depuis proposition ; live / ordre éteints.",
        "prerequis": (
            "labo utile (mémoire + itération) → robot démo → journal papier → agents"
        ),
        "contrat": "labo/strategies/CONTRAT.md",
        "roles": ROLES_JESSE,
        "etapes": _etapes_agents(
            labo, confirmees, journal, robot_prep, robot_marche,
            proposition, lecture, resume, eclaireur,
        ),
        "labo_utile": labo,
        "prochaines": prochaines,
        "proposition": (
            {
                "strategie_id": proposition.get("strategie_id"),
                "famille": proposition.get("famille"),
                "delta_grille": proposition.get("delta_grille"),
                "motif": proposition.get("motif"),
                "horodatage": proposition.get("horodatage"),
                "ordre": False,
                "live": False,
            }
            if proposition
            else None
        ),
        "lecture": (
            {
                "source": lecture.get("source"),
                "idees": lecture.get("idees"),
                "horodatage": lecture.get("horodatage"),
                "ordre": False,
                "live": False,
            }
            if lecture
            else None
        ),
        "resume": (
            {
                "sources": resume.get("sources"),
                "idees": resume.get("idees"),
                "horodatage": resume.get("horodatage"),
                "ordre": False,
                "live": False,
            }
            if resume
            else None
        ),
        "eclaireur": (
            {
                "nouvelles": eclaireur.get("nouvelles"),
                "sautees": eclaireur.get("sautees"),
                "horodatage": eclaireur.get("horodatage"),
                "llm": eclaireur.get("llm"),
                "ordre": False,
                "live": False,
            }
            if eclaireur
            else None
        ),
        "source_horodatage": (passage or {}).get("horodatage"),
    }


def _fmt_usd(valeur: float | int | None, *, signe: bool = False) -> str:
    if valeur is None:
        return "—"
    n = float(valeur)
    texte = f"{abs(n):.2f}".rstrip("0").rstrip(".")
    texte = texte.replace(".", ",")
    if not signe:
        return f"-{texte}" if n < 0 else texte
    if n > 0:
        return f"+{texte}"
    if n < 0:
        return f"−{texte}"
    return "0"


def _prix_mark_labo(racine: Path) -> float | None:
    """Dernier prix labo connu (robot démo ou close TradeLocker) pour P&L latent."""
    robot = _lire(Path(racine) / "labo" / "sorties" / "robot.json") or {}
    if robot.get("dernier_prix_labo") is not None:
        return float(robot["dernier_prix_labo"])
    donnees = _lire(Path(racine) / "labo" / "sorties" / "donnees.json") or {}
    cours = donnees.get("dernier_cours") or {}
    if cours.get("c") is not None:
        return float(cours["c"])
    return None


def _brut_usd(sens: int, prix_entree: float, prix_sortie: float, onces: float) -> float:
    """Écart de prix × onces, sans aucun coût (pour un latent seulement)."""
    return round(float(sens) * (float(prix_sortie) - float(prix_entree)) * float(onces), 2)


def _trades_papier(journal: dict, racine: Path | None = None) -> tuple[list[dict], dict | None]:
    """Paires entrée/sortie du journal → trades fermés (résultat net du moteur) + position ouverte.

    Les lignes sont lues telles quelles : rien n'est recalculé ni réécrit ici.
    """
    lignes = journal.get("lignes") or []
    entrees = {(ligne.get("entree_t") or ligne.get("bougie_t")): ligne
               for ligne in lignes if ligne.get("evenement") == "entree"}
    trades: list[dict] = []
    for ligne in lignes:
        if ligne.get("evenement") != "sortie":
            continue
        ouverte = entrees.get(ligne.get("entree_t")) or {}
        sens = int(ligne.get("sens") if ligne.get("sens") is not None else ouverte.get("sens") or 0)
        prix_entree = float(ligne.get("prix_entree", ouverte.get("prix_ref")))
        prix_sortie = float(ligne["prix_ref"])
        onces = float(ligne.get("onces") if ligne.get("onces") is not None else ouverte.get("onces") or 0)
        resultat = ligne.get("resultat_usd")
        net = resultat is not None
        if resultat is None:
            resultat = _brut_usd(sens, prix_entree, prix_sortie, onces)
        sens_txt = "achat" if sens == 1 else "vente"
        titre = "Gain" if resultat > 0 else "Perte" if resultat < 0 else "Résultat"
        montant = _fmt_usd(resultat, signe=True)
        couts = ligne.get("couts_usd")
        detail_couts = f" · coûts {_fmt_usd(couts)} USD" if couts is not None else ""
        motif = {"stop": " · stop touché", "objectif": " · objectif"}.get(ligne.get("motif_sortie"), "")
        trades.append({
            "id": f"{ligne.get('entree_t', '?')}→{ligne.get('bougie_t', '?')}",
            "titre": titre,
            "etat": "ferme",
            "evenement": "sortie",
            "sens": sens,
            "unite": ligne.get("unite") or ouverte.get("unite"),
            "entree_t": ligne.get("entree_t"),
            "sortie_t": ligne.get("bougie_t"),
            "prix_entree": prix_entree,
            "prix_sortie": prix_sortie,
            "onces": onces,
            "lot": onces,
            "resultat_usd": resultat,
            "net_de_couts": net,
            "couts_usd": couts,
            "motif_sortie": ligne.get("motif_sortie"),
            "montant_usd": f"{montant} USD",
            "texte": (
                f"{titre} {montant} USD{' net' if net else ' brut'} · {sens_txt} "
                f"({_fmt_usd(prix_entree)} → {_fmt_usd(prix_sortie)}) · "
                f"{_fmt_usd(onces)} onces{detail_couts}{motif}"
            ),
            "mode": "papier",
            "live": False,
        })

    position = journal.get("position")
    position_ouverte = None
    if position:
        sens = int(position.get("sens") or 0)
        sens_txt = "achat" if sens == 1 else "vente"
        prix = position.get("prix_entree")
        stop = position.get("stop")
        onces = float(position.get("onces") or 0)
        # Prefer journal mark (robot spot, mis à jour souvent) puis last labo.
        prix_mark = position.get("prix_mark")
        if prix_mark is None and racine is not None:
            prix_mark = _prix_mark_labo(racine)
        latent = position.get("resultat_latent_usd")
        if latent is None and prix is not None and prix_mark is not None and onces:
            latent = _brut_usd(sens, float(prix), float(prix_mark), onces)
        if latent is None:
            montant_txt = None
            texte = (
                f"Ouverte · {sens_txt} @ {_fmt_usd(prix)} · {_fmt_usd(onces)} onces · "
                f"stop {_fmt_usd(stop)} — pas un résultat fermé"
            )
        else:
            montant = _fmt_usd(latent, signe=True)
            montant_txt = f"{montant} USD"
            texte = (
                f"Latent {montant} USD brut · {sens_txt} @ {_fmt_usd(prix)} → mark {_fmt_usd(prix_mark)} · "
                f"{_fmt_usd(onces)} onces · stop {_fmt_usd(stop)} — pas un résultat fermé, avant coûts de sortie"
            )
        position_ouverte = {
            "etat": "ouverte",
            "titre": "Ouverte",
            "sens": sens,
            "prix_entree": prix,
            "stop": stop,
            "onces": onces,
            "lot": onces,
            "bougie_entree": position.get("bougie_entree"),
            "unite": position.get("unite"),
            "prix_mark": prix_mark,
            "resultat_latent_usd": latent,
            "montant_usd": montant_txt,
            "texte": texte,
            "mode": "papier",
            "live": False,
        }
    return trades, position_ouverte


def _papier(passage, racine: Path) -> dict:
    """Journal papier + live verrouillé. Ouvert seulement après un oui dans Décisions."""
    confirmees = []
    retenues = []
    for v in (passage or {}).get("verdicts", []):
        if v.get("verdict") == "confirmee":
            confirmees.append({
                "strategie_id": v["strategie_id"],
                "params": v.get("params"),
                "score": v.get("score"),
                "part_de_hasard": v.get("part_de_hasard"),
                "motif": v.get("motif"),
                "coffre": (v.get("coffre") or {}).get("mesures"),
            })
        elif v.get("verdict") == "retenue":
            retenues.append({
                "strategie_id": v["strategie_id"],
                "params": v.get("params"),
                "score": v.get("score"),
                "motif": v.get("motif"),
            })
    journal = _journal(racine) or {}
    decision = _suivi_papier(racine) or {}
    lignes_brutes = journal.get("lignes") or []
    trades, position_ouverte = _trades_papier(journal, racine) if journal else ([], None)
    if journal.get("etat") == "ouvert":
        etat = "ouvert"
        texte = (
            f"Journal ouvert pour {journal.get('strategie_id')} "
            f"({_params_texte(journal.get('params'))}). "
            "Mode papier. Live verrouillé. Aucun ordre réel."
        )
    elif journal.get("etat") == "fermé" or (
        decision.get("statut") == "prise" and (decision.get("reponse") or "").lower() == "non"
    ):
        etat = "fermé"
        texte = "Kalis a dit non. Le journal reste fermé. Live verrouillé. Aucun ordre."
    elif confirmees:
        etat = "en attente de décision"
        texte = (
            "Une stratégie a passé le coffre. Kalis choisit dans Décisions "
            "si on ouvre un journal papier. Aucun ordre."
        )
    else:
        etat = "pas encore branché"
        texte = "Pas de stratégie confirmée. Le live reste verrouillé."
    cible_mois = _cible_mensuelle_papier(journal, trades)
    multi = _carnets_papier(racine)
    return {
        "etat": etat,
        "texte": texte,
        "confirmees": confirmees,
        "retenues": retenues,
        "suivi": {
            "strategie_id": journal.get("strategie_id") or decision.get("strategie_id"),
            "params": journal.get("params") or decision.get("params"),
            "decision_id": decision.get("id") or journal.get("decision_id"),
            "reponse": decision.get("reponse"),
            "role": "official",
        },
        "journal": trades,
        "position_ouverte": position_ouverte,
        "journal_meta": {
            "etat": journal.get("etat"),
            "ouvert_le": journal.get("ouvert_le"),
            "note": journal.get("note"),
            "nombre_lignes": len(lignes_brutes),
            "nombre_trades_fermes": len(trades),
            "resultat_net_usd": round(sum(t["resultat_usd"] for t in trades if t["net_de_couts"]), 2),
            "position_ouverte": bool(position_ouverte),
            "en_attente": journal.get("en_attente"),
            "unite": journal.get("unite_papier"),
            "archive_1h": (
                {"lignes": len(journal["archive_1h"].get("lignes") or []), "motif": journal["archive_1h"].get("motif")}
                if journal.get("archive_1h") else None
            ),
            **cible_mois,
        },
        "multi_paper": multi,
        "live": {
            "etat": "verrouillé",
            "texte": "pas branché — aucun courtier, aucune clé, aucun ordre",
        },
        "source_horodatage": (passage or {}).get("horodatage"),
    }


def _cible_mensuelle_papier(journal: dict, trades: list[dict]) -> dict:
    """Métriques paper pour la cible ≥1 % / mois (mesurées, pas inventées).

    `mensuel_estime_pct` = rendement net depuis l'ouverture, annualisé sur 30 j
    calendaires si assez d'historique (≥7 j). Sinon null + motif.
    """
    out = {
        "cible_mensuelle_pct": 1.0,
        "mensuel_estime_pct": None,
        "jours_ouverts": None,
        "compte_ref_usd": None,
        "motif_mensuel": "pas de journal papier",
    }
    if not journal or journal.get("etat") not in {"ouvert", "fermé"}:
        return out
    ouvert = journal.get("ouvert_le")
    if not ouvert:
        out["motif_mensuel"] = "ouvert_le manquant"
        return out
    try:
        debut = datetime.fromisoformat(str(ouvert).replace("Z", "+00:00"))
        if debut.tzinfo is None:
            debut = debut.replace(tzinfo=UTC)
    except ValueError:
        try:
            debut = datetime.strptime(str(ouvert)[:10], "%Y-%m-%d").replace(tzinfo=UTC)
        except ValueError:
            out["motif_mensuel"] = "ouvert_le illisible"
            return out
    maintenant = datetime.now(UTC)
    jours = max(0, (maintenant.date() - debut.astimezone(UTC).date()).days)
    out["jours_ouverts"] = jours
    compte = None
    for ligne in journal.get("lignes") or []:
        if isinstance(ligne, dict) and ligne.get("compte_avant") is not None:
            try:
                compte = float(ligne["compte_avant"])
                break
            except (TypeError, ValueError):
                continue
    if compte is None or compte <= 0:
        compte = 10_000.0
    out["compte_ref_usd"] = round(compte, 2)
    net = round(sum(t["resultat_usd"] for t in trades if t.get("net_de_couts")), 2)
    if jours < 7:
        out["motif_mensuel"] = f"historique court ({jours} j) — besoin ≥7 j pour estimer"
        return out
    brut = (net / compte) * (30.0 / jours) * 100.0
    out["mensuel_estime_pct"] = round(brut, 2)
    out["motif_mensuel"] = (
        "estimé depuis résultat net paper / compte_ref × 30 j "
        "(cible informative ; la barre V4 reste DD / hasard / trades)"
    )
    return out


def _params_texte(params: dict | None) -> str:
    if not params:
        return "—"
    return ", ".join(f"{k} {str(v).replace('.', ',')}" for k, v in params.items())


def ecrire_tout(racine_depot: Path = RACINE_DEPOT, maintenant: datetime | None = None) -> list[Path]:
    racine = Path(racine_depot)
    maintenant_dt = (maintenant or datetime.now(UTC)).astimezone(UTC)
    horodatage = maintenant_dt.isoformat()
    sorties = racine / "labo" / "sorties"
    sonde = _lire(sorties / "sonde.json")
    donnees = _lire(sorties / "donnees.json")
    passage = _lire(sorties / "dernier_passage.json")
    familles = _familles()

    sections = {
        "apercu": (1, _apercu(donnees, passage, len(familles))),
        "recherche": (1, _recherche(sonde, donnees)),
        "cartes": (1, _cartes(familles)),
        "strategies": (1, _strategies(familles, passage)),
        "banque": (1, _banque(passage)),
        "couts": (1, _couts(racine, sonde)),
        "machines": (1, _machines(sonde, donnees, passage, racine, maintenant_dt)),
        "papier": (2, _papier(passage, racine)),
        "agents": (4, _agents(passage, racine)),
        "decisions": (1, _decisions(racine)),
    }
    chemins = []
    for nom, (etape, contenu) in sections.items():
        contenu = {"horodatage": horodatage, "etape": etape, **contenu}
        chemin = sorties / f"{nom}.json"
        _ecrire_atomique(chemin, json.dumps(contenu, ensure_ascii=False, indent=2) + "\n")
        chemins.append(chemin)
    try:
        from labo.papier.preuve import mesurer as mesurer_preuve
    except ImportError:
        mesurer_preuve = None
    if mesurer_preuve is not None:
        try:
            instant = datetime.fromisoformat(horodatage)
        except ValueError:
            instant = maintenant
        preuve = mesurer_preuve(racine, maintenant=instant)
        preuve = {"horodatage": horodatage, "etape": 2, **{k: v for k, v in preuve.items() if k not in {"horodatage", "etape"}}}
        chemin_preuve = sorties / "preuve.json"
        _ecrire_atomique(chemin_preuve, json.dumps(preuve, ensure_ascii=False, indent=2) + "\n")
        chemins.append(chemin_preuve)
    return chemins


if __name__ == "__main__":
    for c in ecrire_tout():
        print(f"écrit : {c}")
