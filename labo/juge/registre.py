"""Identité des essais et registre cumulatif, écrit avant de calculer (spec § 5.5).

Le registre d'une version de barre est `labo/sorties/registre/v<version>.json` : une liste JSON où
l'on ne fait qu'ajouter. Le fichier source de chaque stratégie y est copié dans
`sources/<sha256>.py` (à côté du registre) pour pouvoir rejouer un ancien essai tel qu'il était.
"""

import hashlib
import importlib.util
import inspect
import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from labo.strategies.base import Strategie

DOSSIER_REGISTRE = Path(__file__).resolve().parents[1] / "sorties" / "registre"


def _fichier_source(strategie: Strategie) -> Path:
    return Path(inspect.getsourcefile(type(strategie)))


def _sha256(contenu: bytes) -> str:
    return hashlib.sha256(contenu).hexdigest()


def _octets_source(contenu: bytes) -> bytes:
    """LF canonique : sous Windows, un hash CRLF nomme la copie puis git stocke du LF → « copie altérée »."""
    return contenu.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _copie_conforme(copie: Path) -> bool:
    """Stem = sha256(LF). Un checkout Windows peut livrer du CRLF : on compare l'empreinte LF."""
    return _sha256(_octets_source(copie.read_bytes())) == copie.stem


def _recrire_copie_lf(copie: Path) -> bool:
    """Si le stem est le hash LF mais le disque a d'autres fins de ligne, réécrit en LF. Rend True si écrit."""
    brut = copie.read_bytes()
    if _sha256(brut) == copie.stem:
        return False
    lf = _octets_source(brut)
    if _sha256(lf) != copie.stem:
        return False
    temporaire = copie.with_name(f".{copie.name}.tmp")
    temporaire.write_bytes(lf)
    os.replace(temporaire, copie)
    return True


def _identite_contenu(contenu: bytes, strategie: Strategie, params: dict, source: str) -> str:
    contenu = _octets_source(contenu)
    empreinte = {
        "fichier": _sha256(contenu),
        "classe": type(strategie).__qualname__,
        "unite": strategie.unite,
        "params": params,
        "source": source,
    }
    return _sha256(json.dumps(empreinte, sort_keys=True).encode("utf-8"))


def identite(strategie: Strategie, params: dict, source: str) -> str:
    """sha256 de : empreinte du fichier de la stratégie, classe, unité, paramètres, source des données."""
    return _identite_contenu(_fichier_source(strategie).read_bytes(), strategie, params, source)


def _identite_essai(essai: dict) -> str:
    if "identite" in essai:
        return essai["identite"]
    return identite(essai["strategie"], essai["params"], essai["source"])


def _lire(chemin: Path) -> list[dict]:
    if not chemin.exists():
        return []
    return json.loads(chemin.read_text(encoding="utf-8"))


def _ecrire_atomique(chemin: Path, texte: str) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    fd, temporaire = tempfile.mkstemp(dir=chemin.parent, prefix=f".{chemin.name}.", suffix=".tmp")
    try:
        # newline='\n' : sous Windows, "w" seul traduit \n → \r\n ; le juge
        # compare ensuite les octets au blob git (LF) → « registre non committé ».
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(texte)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporaire, chemin)
    except BaseException:
        Path(temporaire).unlink(missing_ok=True)
        raise


def _copier_source(contenu: bytes, dossier: Path) -> str:
    """Copie le fichier de la stratégie dans `sources/<sha256>.py` ; rend ce chemin relatif."""
    contenu = _octets_source(contenu)
    relatif = f"sources/{_sha256(contenu)}.py"
    copie = dossier / relatif
    if copie.exists() and _copie_conforme(copie):
        _recrire_copie_lf(copie)  # aligne le disque sur LF si checkout Windows a livré du CRLF
        return relatif
    copie.parent.mkdir(parents=True, exist_ok=True)
    temporaire = copie.with_name(f".{copie.name}.tmp")
    temporaire.write_bytes(contenu)
    os.replace(temporaire, copie)
    return relatif


def reparer_copies(chemin: Path) -> int:
    """Répare copies Windows : nom=hash(CRLF), ou nom=hash(LF) avec disque CRLF. Rend le nb de réparations."""
    chemin = Path(chemin)
    entrees = _lire(chemin)
    changements = 0
    refs_modifiees = False
    for entree in entrees:
        ms = entree.get("module_source")
        if not ms:
            continue
        copie = chemin.parent / ms
        if not copie.exists():
            continue
        brut = copie.read_bytes()
        if _sha256(brut) == copie.stem:
            continue
        lf = _octets_source(brut)
        # Cas post-#80 : stem déjà = hash(LF), checkout Windows a livré du CRLF → réécrire le disque.
        if _sha256(lf) == copie.stem:
            if _recrire_copie_lf(copie):
                changements += 1
            continue
        # Cas pré-#80 : stem = hash(CRLF), blob / disque en LF → migrer le nom vers hash(LF).
        if _sha256(lf.replace(b"\n", b"\r\n")) != copie.stem:
            continue
        bon_rel = f"sources/{_sha256(lf)}.py"
        bon = chemin.parent / bon_rel
        if not bon.exists() or not _copie_conforme(bon):
            bon.parent.mkdir(parents=True, exist_ok=True)
            temporaire = bon.with_name(f".{bon.name}.tmp")
            temporaire.write_bytes(lf)
            os.replace(temporaire, bon)
        else:
            _recrire_copie_lf(bon)
        if entree["module_source"] != bon_rel:
            entree["module_source"] = bon_rel
            refs_modifiees = True
            changements += 1
    if refs_modifiees:
        _ecrire_atomique(chemin, json.dumps(entrees, ensure_ascii=False, indent=2) + "\n")
    return changements


def enregistrer(essais: list[dict], barre: dict, chemin: Path) -> list[dict]:
    """Ajoute au registre les essais nouveaux ; rend les entrées des essais de ce passage.

    Un essai est `{"strategie": Strategie, "params": dict, "source": str}`. Rien n'est supprimé.
    """
    chemin = Path(chemin)
    if chemin.name != f"v{barre['version']}.json":
        raise ValueError(f"registre {chemin.name} pour la barre v{barre['version']}")
    reparer_copies(chemin)
    registre = _lire(chemin)
    connues = {e["identite"]: e for e in registre}
    passage: dict[str, dict] = {}
    nouvelles = 0
    for essai in essais:
        strategie = essai["strategie"]
        # lu une fois (LF) : identité et copie concordent, y compris après checkout Windows
        contenu = _octets_source(_fichier_source(strategie).read_bytes())
        ident = _identite_contenu(contenu, strategie, essai["params"], essai["source"])
        if ident in passage:
            continue
        if ident not in connues:
            entree = {
                "identite": ident,
                "strategie_id": strategie.id,
                "famille": type(strategie).__name__,
                "module_source": _copier_source(contenu, chemin.parent),
                "unite": strategie.unite,
                "params": essai["params"],
                "source": essai["source"],
                "enregistre_le": datetime.now(UTC).isoformat(timespec="seconds"),
            }
            registre.append(entree)
            connues[ident] = entree
            nouvelles += 1
        else:
            # Identité déjà connue : réparer une copie désynchronisée (EOL Windows ou nom CRLF).
            entree = connues[ident]
            copie = chemin.parent / entree["module_source"]
            if not copie.exists() or not _copie_conforme(copie):
                bon = _copier_source(contenu, chemin.parent)
                if entree["module_source"] != bon:
                    entree["module_source"] = bon
                nouvelles += 1
            else:
                _recrire_copie_lf(copie)
        passage[ident] = connues[ident]
    if nouvelles:
        _ecrire_atomique(chemin, json.dumps(registre, ensure_ascii=False, indent=2) + "\n")
    return list(passage.values())


def verifier(essais: list[dict], chemin: Path) -> None:
    """Arrête le passage si un essai n'est pas dans le registre committé."""
    connues = {e["identite"] for e in _lire(Path(chemin))}
    if any(_identite_essai(e) not in connues for e in essais):
        raise SystemExit("essais hors registre")


def charger_strategie(entree: dict, racine: Path) -> Strategie:
    """Recrée la stratégie d'une entrée à partir de sa copie ; `racine` = dossier du registre."""
    copie = Path(racine) / entree["module_source"]
    if not _copie_conforme(copie):
        raise SystemExit("copie de stratégie altérée")
    _recrire_copie_lf(copie)  # disque LF pour les lectures suivantes / git status propre
    nom = f"labo_registre_{copie.stem}"
    module = sys.modules.get(nom)
    if module is None:
        spec = importlib.util.spec_from_file_location(nom, copie)
        module = importlib.util.module_from_spec(spec)
        sys.modules[nom] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            del sys.modules[nom]
            raise
    return getattr(module, entree["famille"])(entree["unite"])
