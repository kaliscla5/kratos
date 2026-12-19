import json
from datetime import UTC, datetime

from labo.sorties.ecrire import _familles, _strategies, ecrire_tout

MAINTENANT = datetime(2026, 12, 3, 8, 0, tzinfo=UTC)
FICHIERS = [
    "apercu", "recherche", "cartes", "strategies", "banque", "couts", "machines",
    "papier", "agents", "decisions", "preuve",
]


def _ecrire(chemin, contenu):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")


def _lire(racine, nom):
    return json.loads((racine / "labo" / "sorties" / f"{nom}.json").read_text(encoding="utf-8"))


def _verdict(sid, verdict, score, motif="m"):
    return {
        "identite": sid + str(score), "strategie_id": sid, "params": {"pause": 3},
        "barre_version": 1, "verdict": verdict, "motif": motif,
        "recherche": {"resultat_usd": score}, "validation": {"resultat_usd": score},
        "score": score, "part_de_hasard": None, "coffre": None, "juge_le": "2026-12-02T10:00:00+00:00",
    }


def _depot_complet(racine):
    sorties = racine / "labo" / "sorties"
    _ecrire(sorties / "sonde.json", {
        "mesure_le": "2026-12-01T06:00:00+00:00", "bid_ask": True,
        "plus_ancienne": {"1m": "2024-01-01T00:00:00+00:00"},
        "spread_median_par_heure_utc": {"00": 0.4, "01": 0.6},
        "verdict_historique_long": "inutile",
    })
    _ecrire(sorties / "donnees.json", {
        "horodatage": "2026-12-02T22:30:00+00:00",
        "sources": {"tradelocker": {"premier": "2026-11-01", "dernier": "2026-12-01", "jours": 30,
                                    "bougies": 100, "trous": [], "ecartees": 0}},
        "dernier_cours": {"t": "2026-12-01T21:59:00+00:00", "c": 2650.5},
        "texte": "30 jours",
    })
    _ecrire(sorties / "dernier_passage.json", {
        "horodatage": "2026-12-02T23:00:00+00:00", "barre_version": 1,
        "verdicts": [
            _verdict("pause-1j", "gardee", 10), _verdict("pause-1j", "confirmee", 50),
            _verdict("barre-1h", "jetee", -5, "perte trop forte"),
            _verdict("barre-1h", "retenue", 7),
        ],
    })
    _ecrire(racine / "labo" / "juge" / "barre.json", {"version": 1, "zones": {"recherche": ["a", "b"]}})
    _ecrire(racine / "labo" / "moteur" / "couts.json", {
        "spread_par_heure": {}, "glissement": 0.1, "swap_long": -0.5, "swap_court": 0.2, "source": "Kalis",
        "frais_ouverture_par_once": 0.04,
    })


def test_toutes_les_sorties_ecrites_avec_horodatage(tmp_path):
    _depot_complet(tmp_path)
    chemins = ecrire_tout(tmp_path, MAINTENANT)
    assert sorted(c.stem for c in chemins) == sorted(FICHIERS)
    for nom in FICHIERS:
        sortie = _lire(tmp_path, nom)
        assert sortie["horodatage"] == "2026-12-03T08:00:00+00:00"
        assert "etape" in sortie
    assert _lire(tmp_path, "papier")["etape"] == 2 and _lire(tmp_path, "agents")["etape"] == 4
    papier = _lire(tmp_path, "papier")
    assert papier["etat"] == "en attente de décision"
    assert papier["confirmees"][0]["strategie_id"] == "pause-1j"
    assert papier["live"]["etat"] == "verrouillé"
    agents = _lire(tmp_path, "agents")
    assert agents["etat"] == "faiseur_pret"
    assert agents["proposition"] is None
    assert agents["lecture"] is None
    assert agents["contrat"] == "labo/strategies/CONTRAT.md"
    assert [r["id"] for r in agents["roles"]] == [
        "eclaireur", "lecteur", "resumeur", "faiseur", "moteur", "filtre",
    ]
    assert [e["id"] for e in agents["etapes"]] == [1, 2, 3, 4]
    assert agents["etapes"][0]["nom"] == "labo_utile"
    # Sans robot/ ni journal/ dans le dépôt test : robot suivant, journal attend la décision.
    assert agents["etapes"][1]["etat"] == "suivant"
    assert agents["etapes"][2]["etat"] == "attend_decision"
    assert agents["etapes"][-1]["nom"] == "agents_recherche"
    assert agents["etapes"][-1]["etat"] == "faiseur_pret"

    apercu = _lire(tmp_path, "apercu")
    assert apercu["interrupteur"] == "éteint"
    assert apercu["verdicts"] == {"jetee": 1, "gardee": 1, "retenue": 1, "confirmee": 1}
    assert apercu["source_horodatage"] == "2026-12-02T22:30:00+00:00"
    # Surapprentissage : 3 IS+ (10, 50, 7) dont 0 tombe OOS (jetée à -5 n'est pas IS+).
    sur = apercu["surapprentissage"]
    assert sur["is_positifs"] == 3 and sur["tombes"] == 0 and sur["taux"] == 0.0
    # Nombre de familles = catalogue vivant (variantes materialiser sans patch test).
    assert apercu["strategies"] == len(_familles())

    cartes = _lire(tmp_path, "cartes")["cartes"]
    ids_cartes = {c["id"] for c in cartes}
    coeur = {
        "pause", "pausegain", "pausegaincran", "pausestop", "pauseproche",
        "pausecran", "pauseserre", "pausetenue", "barre", "londres",
        "newyork", "sweep", "tjr", "orc", "pullback",
    }
    assert coeur <= ids_cartes and all(c["idee"] for c in cartes)
    assert ids_cartes == set(_familles())
    assert all(c.get("mecanisme") and c.get("racine") for c in cartes)
    assert next(c for c in cartes if c["id"] == "pausegain")["racine"] == "pause"

    strat = {s["id"]: s for s in _lire(tmp_path, "strategies")["strategies"]}
    meilleur = strat["pause"]["unites"]["1j"]
    assert meilleur["verdict"] == "confirmee" and meilleur["score"] == 50
    assert strat["pause"]["unites"]["1h"] is None
    assert strat["pause"]["grille"] and strat["pause"]["description"]
    assert strat["pause"]["idee"] and strat["pause"]["mecanisme"] and strat["pause"]["racine"] == "pause"

    banque = _lire(tmp_path, "banque")
    assert [e["strategie_id"] for e in banque["confirmees"]] == ["pause-1j"]
    assert banque["jetees"][0]["motif"] == "perte trop forte"
    assert len(banque["retenues"]) == len(banque["gardees"]) == 1

    couts = _lire(tmp_path, "couts")
    assert couts["etat"] == "complet"
    assert couts["spread_par_heure"]["origine"] == "sonde"
    assert couts["glissement"]["origine"] == "couts.json"

    machines = _lire(tmp_path, "machines")
    assert machines["workflows"]["donnees"]["dernier_succes"] == "2026-12-02T22:30:00+00:00"
    assert machines["workflows"]["juge"]["dernier_succes"] == "2026-12-02T23:00:00+00:00"
    assert machines["workflows"]["sonde"]["dernier_succes"] == "2026-12-01T06:00:00+00:00"
    assert machines["courtier"] == "TradeLocker démo, lecture seule"
    assert machines["robot"] == "pas encore branché, étape 2"
    assert machines["interrupteur_ordre_reel"] is False
    assert machines["sante"]["live"] is False
    assert machines["sante"]["ordre_reel"] is False
    assert machines["sante"]["runner"] == "ubuntu-latest"
    assert isinstance(machines["alertes"], list)


def test_papier_ouvert_apres_oui_et_robot(tmp_path):
    _depot_complet(tmp_path)
    decision = {
        "id": "suivi-papier",
        "question": "Suivre ?",
        "statut": "prise",
        "reponse": "oui",
        "strategie_id": "pausegain-1j",
        "params": {"pause": 3, "amplitude": 1.6, "tenue": 5},
        "date": "2026-12-02",
    }
    _ecrire(tmp_path / "labo" / "decisions" / "suivi-papier.json", decision)
    _ecrire(tmp_path / "labo" / "papier" / "journal.json", {
        "etat": "ouvert",
        "strategie_id": "pausegain-1j",
        "params": {"pause": 3, "amplitude": 1.6, "tenue": 5},
        "live": False,
        "ordre_reel": False,
        "lignes": [],
        "note": "ouvert",
    })
    _ecrire(tmp_path / "labo" / "robot" / "config.json", {
        "mode": "demo", "live": False, "ordre_reel": False, "strategie_id": "pausegain-1j",
    })
    ecrire_tout(tmp_path, MAINTENANT)
    papier = _lire(tmp_path, "papier")
    assert papier["etat"] == "ouvert"
    assert papier["suivi"]["strategie_id"] == "pausegain-1j"
    assert papier["live"]["etat"] == "verrouillé"
    assert papier["position_ouverte"] is None
    agents = _lire(tmp_path, "agents")
    assert agents["etapes"][1]["etat"] == "fait"
    assert agents["etapes"][2]["etat"] == "fait"
    assert "démo préparée" in _lire(tmp_path, "machines")["robot"]

    recherche = _lire(tmp_path, "recherche")
    assert recherche["sources"]["tradelocker"]["etat"]
    assert recherche["comparaison"]


def test_papier_montre_pnl_usd_et_position_ouverte(tmp_path):
    _depot_complet(tmp_path)
    _ecrire(tmp_path / "labo" / "decisions" / "suivi-papier.json", {
        "id": "suivi-papier", "question": "Suivre ?", "statut": "prise", "reponse": "oui",
        "strategie_id": "pausegain-1j", "params": {"pause": 3}, "date": "2026-12-02",
    })
    entree = {
        "evenement": "entree", "garde_fou": "ok", "sens": -1, "unite": "1j",
        "prix_ref": 100.0, "prix_entree": 100.0, "stop": 102.0, "onces": 40.0,
        "bougie_t": "2026-12-03T23:00:00+00:00", "entree_t": "2026-12-03T23:00:00+00:00",
        "mode": "papier", "live": False,
    }
    sortie = {
        "evenement": "sortie", "sens": -1, "unite": "1j", "prix_ref": 98.0, "prix_entree": 100.0,
        "stop": 102.0, "onces": 40.0, "couts_usd": 9.6, "resultat_usd": 70.4, "motif_sortie": "strategie",
        "bougie_t": "2026-12-05T23:00:00+00:00", "entree_t": "2026-12-03T23:00:00+00:00",
        "etat": "ferme", "mode": "papier", "live": False,
    }
    journal = {
        "etat": "ouvert",
        "strategie_id": "pausegain-1j",
        "params": {"pause": 3, "amplitude": 1.6, "tenue": 5},
        "live": False,
        "ordre_reel": False,
        "unite_papier": "1j",
        "lignes": [entree, sortie],
        "position": {"sens": 1, "prix_entree": 110.0, "stop": 108.0, "onces": 30.0,
                     "bougie_entree": "2026-12-06T23:00:00+00:00", "unite": "1j"},
        "archive_1h": {"motif": "stop non lu", "lignes": [{"evenement": "entree"}], "position": None},
        "note": "ouvert",
    }
    _ecrire(tmp_path / "labo" / "papier" / "journal.json", journal)
    ecrire_tout(tmp_path, MAINTENANT)
    papier = _lire(tmp_path, "papier")
    assert papier["etat"] == "ouvert"
    assert len(papier["journal"]) == 1
    trade = papier["journal"][0]
    assert trade["etat"] == "ferme"
    assert trade["resultat_usd"] == 70.4  # résultat net du moteur, repris tel quel
    assert trade["net_de_couts"] is True
    assert trade["titre"] == "Gain"
    assert trade["montant_usd"] == "+70,4 USD"
    assert "coûts 9,6 USD" in trade["texte"]
    assert papier["position_ouverte"]["etat"] == "ouverte"
    assert papier["position_ouverte"]["onces"] == 30.0
    assert "pas un résultat fermé" in papier["position_ouverte"]["texte"]
    meta = papier["journal_meta"]
    assert meta["nombre_trades_fermes"] == 1
    assert meta["resultat_net_usd"] == 70.4
    assert meta["position_ouverte"] is True
    assert meta["archive_1h"]["lignes"] == 1
    # rien n'est réécrit dans le journal
    assert json.loads((tmp_path / "labo" / "papier" / "journal.json").read_text(encoding="utf-8")) == journal


def test_verdict_jete_sans_score_ne_casse_pas_le_meilleur():
    jete = _verdict("pause-1j", "jetee", 0, "sous la barre")
    jete["score"] = None
    note = _verdict("pause-1j", "gardee", 4)
    for verdicts in ((jete, note), (note, jete)):
        strategies = _strategies(_familles(), {"verdicts": list(verdicts), "horodatage": "t"})
        pause = next(s for s in strategies["strategies"] if s["id"] == "pause")
        assert pause["unites"]["1j"]["verdict"] == "gardee"
        assert pause["unites"]["1j"]["score"] == 4


def test_source_manquante_donne_pas_encore_produit(tmp_path):
    ecrire_tout(tmp_path, MAINTENANT)
    for nom in ("recherche", "banque", "couts"):
        assert _lire(tmp_path, nom)["etat"] == "pas encore produit"
    assert _lire(tmp_path, "apercu")["verdicts"] is None
    assert _lire(tmp_path, "apercu")["donnees"]["etat"] == "pas encore produit"
    assert _lire(tmp_path, "machines")["workflows"]["juge"]["dernier_succes"] is None
    strat = _lire(tmp_path, "strategies")["strategies"]
    assert all(u is None for s in strat for u in s["unites"].values())


def test_couts_incomplets_montrent_les_valeurs_brutes(tmp_path):
    _depot_complet(tmp_path)
    _ecrire(tmp_path / "labo" / "moteur" / "couts.json", {
        "spread_par_heure": {}, "glissement": None, "swap_long": None, "swap_court": None, "source": "x",
    })
    _ecrire(tmp_path / "labo" / "sorties" / "sonde.json", {"mesure_le": "2026-12-01T06:00:00+00:00"})
    ecrire_tout(tmp_path, MAINTENANT)
    couts = _lire(tmp_path, "couts")
    assert couts["etat"] == "incomplet" and "coût inconnu" in couts["erreur"]
    assert couts["valeurs"]["glissement"] is None


def test_decisions_en_attente_et_prises(tmp_path):
    dossier = tmp_path / "labo" / "decisions"
    _ecrire(dossier / "a.json", {"id": "a", "question": "Q ?", "statut": "en_attente", "reponse": None, "date": "2026-12-02"})
    _ecrire(dossier / "b.json", {"id": "b", "question": "R ?", "statut": "prise", "reponse": "oui", "date": "2026-12-01"})
    ecrire_tout(tmp_path, MAINTENANT)
    d = _lire(tmp_path, "decisions")
    assert [x["id"] for x in d["en_attente"]] == ["a"]
    assert [x["id"] for x in d["prises"]] == ["b"] and d["prises"][0]["reponse"] == "oui"
    assert d["etape"] == 1


def test_decision_mal_formee_signalee_sans_arreter(tmp_path):
    _depot_complet(tmp_path)
    dossier = tmp_path / "labo" / "decisions"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "cassee.json").write_text("{pas du json", encoding="utf-8")
    (dossier / "sans-statut.json").write_text(json.dumps({"id": "x"}), encoding="utf-8")
    ecrire_tout(tmp_path, MAINTENANT)
    decisions = _lire(tmp_path, "decisions")
    assert {d["fichier"] for d in decisions["mal_formees"]} == {"cassee.json", "sans-statut.json"}


def test_agents_proposition_prete_sans_autopilote(tmp_path):
    _depot_complet(tmp_path)
    _ecrire(tmp_path / "labo" / "sorties" / "proposition.json", {
        "strategie_id": "pause-1j",
        "famille": "pause",
        "params": {"amplitude": 1.5, "pause": 3, "tenue": 3},
        "delta_grille": {"amplitude": 1.0},
        "motif": "stop plus près pour la perte max",
        "motif_source": "perte max 10,6 %",
        "source_horodatage_passage": "2026-12-02T23:00:00+00:00",
        "horodatage": "2026-12-03T08:00:00+00:00",
        "role": "faiseur",
        "ordre": False,
        "live": False,
    })
    ecrire_tout(tmp_path, MAINTENANT)
    agents = _lire(tmp_path, "agents")
    assert agents["etat"] == "proposition_prete"
    assert agents["etapes"][-1]["etat"] == "proposition_prete"
    assert "juge.yml" in agents["etapes"][-1]["fait"] or "matérial" in agents["etapes"][-1]["fait"].lower()
    assert "live off" in agents["etapes"][-1]["fait"].lower() or "ordre" in agents["etapes"][-1]["fait"]
    assert agents["proposition"]["strategie_id"] == "pause-1j"
    assert agents["proposition"]["delta_grille"] == {"amplitude": 1.0}
    assert agents["proposition"]["ordre"] is False
    assert agents["proposition"]["live"] is False


def test_agents_ignore_proposition_live(tmp_path):
    _depot_complet(tmp_path)
    _ecrire(tmp_path / "labo" / "sorties" / "proposition.json", {
        "strategie_id": "pause-1j",
        "famille": "pause",
        "params": {},
        "delta_grille": {},
        "motif": "x",
        "ordre": False,
        "live": True,
    })
    ecrire_tout(tmp_path, MAINTENANT)
    agents = _lire(tmp_path, "agents")
    assert agents["etat"] == "faiseur_pret"
    assert agents["proposition"] is None


def test_agents_lecture_prete_sans_chiffre(tmp_path):
    _depot_complet(tmp_path)
    _ecrire(tmp_path / "labo" / "sorties" / "lecture.json", {
        "role": "lecteur",
        "source": "labo/agents/sources/note-tenue.md",
        "idees": ["Après une pause étroite, le sens se poursuit souvent"],
        "motif": "extrait",
        "horodatage": "2026-12-03T08:00:00+00:00",
        "ordre": False,
        "live": False,
    })
    ecrire_tout(tmp_path, MAINTENANT)
    agents = _lire(tmp_path, "agents")
    assert agents["etat"] == "lecture_prete"
    assert agents["etapes"][-1]["etat"] == "lecture_prete"
    assert agents["lecture"]["idees"]
    assert agents["lecture"]["ordre"] is False
    assert agents["lecture"]["live"] is False
    assert agents["proposition"] is None
    assert agents["resume"] is None


def test_agents_resume_pret_sans_chiffre(tmp_path):
    _depot_complet(tmp_path)
    _ecrire(tmp_path / "labo" / "sorties" / "lecture.json", {
        "role": "lecteur",
        "source": "note.md",
        "idees": ["Après une pause étroite, le sens se poursuit souvent"],
        "motif": "extrait",
        "horodatage": "2026-12-03T08:00:00+00:00",
        "ordre": False,
        "live": False,
    })
    _ecrire(tmp_path / "labo" / "sorties" / "resume.json", {
        "role": "resumeur",
        "sources": ["note.md", "labo/sorties/lecture.json", "labo/strategies/CONTRAT.md"],
        "idees": [
            "Après une pause étroite, le sens se poursuit souvent",
            "Une seule hypothèse à la fois : un levier ou une famille, grille écrite avant le juge",
        ],
        "motif": "synthèse",
        "horodatage": "2026-12-07T20:00:00+00:00",
        "ordre": False,
        "live": False,
    })
    ecrire_tout(tmp_path, MAINTENANT)
    agents = _lire(tmp_path, "agents")
    assert agents["etat"] == "resume_pret"
    assert agents["etapes"][-1]["etat"] == "resume_pret"
    assert agents["resume"]["idees"]
    assert agents["resume"]["ordre"] is False
    assert agents["resume"]["live"] is False
    assert agents["proposition"] is None


def test_agents_eclaireur_pret(tmp_path):
    _depot_complet(tmp_path)
    _ecrire(tmp_path / "labo" / "sorties" / "eclaireur.json", {
        "role": "eclaireur",
        "dossier": "labo/agents/sources",
        "nouvelles": [{
            "chemin": "labo/agents/sources/note-tenue.md",
            "titre": "Note qualitative sur la tenue",
            "empreinte": "b" * 64,
        }],
        "sautees": [],
        "motif": "sources locales",
        "horodatage": "2026-12-08T10:00:00+00:00",
        "ordre": False,
        "live": False,
        "llm": {
            "etat": "skip",
            "resume": None,
            "motif": "clé absente (XAI_API_KEY) — allowlist seule",
        },
    })
    ecrire_tout(tmp_path, MAINTENANT)
    agents = _lire(tmp_path, "agents")
    assert agents["etat"] == "eclaireur_pret"
    assert agents["etapes"][-1]["etat"] == "eclaireur_pret"
    assert agents["eclaireur"]["nouvelles"]
    assert agents["eclaireur"]["ordre"] is False
    assert agents["eclaireur"]["live"] is False
    assert agents["eclaireur"]["llm"]["etat"] == "skip"
    assert agents["eclaireur"]["llm"]["resume"] is None
    assert agents["proposition"] is None


def test_papier_expose_multi_paper_carnets(tmp_path):
    """papier.json expose multi_paper (official + shadows) pour le dashboard."""
    _depot_complet(tmp_path)
    papier_dir = tmp_path / "labo" / "papier"
    papier_dir.mkdir(parents=True, exist_ok=True)
    _ecrire(papier_dir / "papers.json", {
        "live": False,
        "ordre_reel": False,
        "official_id": "official",
        "carnets": [
            {
                "id": "official",
                "role": "official",
                "strategie_id": "pausegain-1j",
                "params": {"pause": 4, "amplitude": 1.7, "tenue": 6},
                "journal": "journal.json",
                "gel_bascule": True,
            },
            {
                "id": "shadow-2255",
                "role": "shadow",
                "strategie_id": "pausegain-1j",
                "params": {"amplitude": 2.2, "pause": 5, "tenue": 5},
                "journal": "carnets/shadow-2255.json",
                "score_juge": 1059.0,
            },
        ],
    })
    _ecrire(papier_dir / "journal.json", {
        "etat": "ouvert",
        "strategie_id": "pausegain-1j",
        "params": {"pause": 4, "amplitude": 1.7, "tenue": 6},
        "ouvert_le": "2026-12-02",
        "live": False,
        "ordre_reel": False,
        "lignes": [
            {
                "evenement": "sortie",
                "sens": -1,
                "unite": "1j",
                "prix_ref": 100.0,
                "prix_entree": 100.0,
                "prix_sortie": 98.0,
                "stop": 102.0,
                "onces": 40.0,
                "couts_usd": 9.6,
                "resultat_usd": 70.4,
                "motif_sortie": "strategie",
                "bougie_t": "2026-12-05T23:00:00+00:00",
                "entree_t": "2026-12-03T23:00:00+00:00",
                "etat": "ferme",
                "mode": "papier",
                "live": False,
            }
        ],
        "position": None,
        "note": "official",
    })
    _ecrire(tmp_path / "labo" / "decisions" / "suivi-papier.json", {
        "id": "suivi-papier", "question": "Suivre ?", "statut": "prise", "reponse": "oui",
        "strategie_id": "pausegain-1j", "params": {"pause": 4, "amplitude": 1.7, "tenue": 6},
        "date": "2026-12-02",
    })
    ecrire_tout(tmp_path, MAINTENANT)
    papier = _lire(tmp_path, "papier")
    multi = papier["multi_paper"]
    assert multi["multi"] is True
    assert multi["nombre_carnets"] == 2
    ids = [c["id"] for c in multi["carnets"]]
    assert ids == ["official", "shadow-2255"]
    assert multi["carnets"][0]["role"] == "official"
    assert multi["carnets"][0]["gel_bascule"] is True
    assert multi["carnets"][0]["resultat_net_usd"] == 70.4
    assert multi["carnets"][1]["role"] == "shadow"
    assert multi["comparaison"] is not None
    shadows = multi["comparaison"]["shadows"]
    assert len(shadows) == 1
    assert "delta_vs_official_usd" in shadows[0]
    preuve = multi.get("preuve_stats") or {}
    assert preuve.get("preuve_stats") is False
    assert preuve.get("gel_bascule") is True
    assert preuve.get("swap_autorise") is False
    assert preuve.get("go_requis") is True
    fichier = _lire(tmp_path, "preuve")
    assert fichier["live"] is False
    assert fichier["gel_bascule"] is True
    assert fichier["preuve_stats"] is False

