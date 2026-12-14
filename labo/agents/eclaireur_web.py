"""Fetch allowlist pour l'Éclaireur : HTTP → HTML→texte → fichier local.

Fetch seul (pas d'appel LLM ici). Pas d'ordre. Pas de live. Pas de secret.
Secours optionnel Firecrawl (`FIRECRAWL_API_KEY`) si le fetch naïf échoue
ou renvoie un texte trop pauvre — allowlist toujours respectée.
Le résumé LLM optionnel vit dans `eclaireur_llm.py` / `eclaireur.py`.
Lecteur reste sur des chemins fichier sous `labo/agents/sources/`.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from labo.agents import firecrawl as fc
from labo.juge.registre import _ecrire_atomique

CHEMIN_ALLOWLIST = Path("labo") / "agents" / "eclaireur_allowlist.json"
DOSSIER_SOURCES = Path("labo") / "agents" / "sources"
TIMEOUT_DEFAUT = 15.0
TAILLE_MAX_DEFAUT = 512 * 1024
# Sous ce seuil, tenter Firecrawl si clé présente (JS / page coquille).
MIN_TEXTE_UTILE = 120
USER_AGENT = "kratos-eclaireur/1.0 (+https://github.com/kaliscla5/kratos; allowlist)"

_BALISES_SAUT = frozenset({
    "script", "style", "noscript", "template", "svg", "iframe",
})
_BLOCS = frozenset({
    "p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
    "blockquote", "pre", "section", "article", "header", "footer",
})
_SLUG_OK = re.compile(r"[^a-z0-9]+")


class FetchRefuse(ValueError):
    """Domaine hors allowlist, taille, timeout, ou schéma interdit."""


class _ExtracteurTexte(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._ignorer = 0

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ARG002
        nom = tag.lower()
        if nom in _BALISES_SAUT:
            self._ignorer += 1
            return
        if self._ignorer:
            return
        if nom in _BLOCS or nom == "br":
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        nom = tag.lower()
        if nom in _BALISES_SAUT and self._ignorer:
            self._ignorer -= 1
            return
        if self._ignorer:
            return
        if nom in _BLOCS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._ignorer:
            return
        texte = data.strip()
        if texte:
            self._parts.append(texte)
            self._parts.append(" ")

    def texte(self) -> str:
        brut = "".join(self._parts)
        lignes = [" ".join(l.split()) for l in brut.splitlines()]
        return "\n".join(l for l in lignes if l).strip()


def html_vers_texte(html: str) -> str:
    parseur = _ExtracteurTexte()
    try:
        parseur.feed(html)
        parseur.close()
    except Exception as exc:  # HTML mal formé → refus propre
        raise FetchRefuse(f"HTML illisible : {exc}") from exc
    texte = parseur.texte()
    if not texte:
        raise FetchRefuse("aucun texte extractible")
    return texte


def url_canonique(url: str) -> str:
    brut = (url or "").strip()
    if not brut:
        raise FetchRefuse("URL vide")
    parse = urlparse(brut)
    if parse.scheme.lower() != "https":
        raise FetchRefuse(f"schéma interdit (https seul) : {parse.scheme!r}")
    hote = (parse.hostname or "").lower().rstrip(".")
    if not hote:
        raise FetchRefuse("hôte manquant")
    chemin = parse.path or "/"
    if chemin != "/" and chemin.endswith("/"):
        chemin = chemin.rstrip("/")
    # Pas de fragment ; query conservée telle quelle (dédup URL stricte).
    return urlunparse(("https", hote, chemin, "", parse.query, ""))


def hote_autorise(url: str, domaines: list[str] | set[str] | tuple[str, ...]) -> bool:
    """Autorise l'hôte exact ou un sous-domaine (suffixe `.domaine`), jamais une substring."""
    parse = urlparse(url_canonique(url))
    hote = (parse.hostname or "").lower()
    if not hote:
        return False
    autorises = {d.strip().lower().rstrip(".") for d in domaines if isinstance(d, str) and d.strip()}
    for domaine in autorises:
        if hote == domaine or hote.endswith("." + domaine):
            return True
    return False


def charger_allowlist(racine: Path, chemin: Path | None = None) -> dict:
    cible = racine / (chemin or CHEMIN_ALLOWLIST)
    if not cible.is_file():
        raise FetchRefuse(f"allowlist absente : {cible}")
    try:
        brut = json.loads(cible.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FetchRefuse(f"allowlist JSON invalide : {exc}") from exc
    if not isinstance(brut, dict):
        raise FetchRefuse("allowlist : objet JSON attendu")
    domaines = brut.get("domaines")
    urls = brut.get("urls")
    if not isinstance(domaines, list) or not all(isinstance(d, str) and d.strip() for d in domaines):
        raise FetchRefuse("allowlist.domaines : liste de chaînes requise")
    if not isinstance(urls, list) or not all(isinstance(u, str) and u.strip() for u in urls):
        raise FetchRefuse("allowlist.urls : liste de chaînes requise")
    timeout = brut.get("timeout_s", TIMEOUT_DEFAUT)
    taille = brut.get("taille_max_octets", TAILLE_MAX_DEFAUT)
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        raise FetchRefuse("timeout_s invalide")
    if not isinstance(taille, int) or taille <= 0:
        raise FetchRefuse("taille_max_octets invalide")
    out = {
        "domaines": [d.strip().lower().rstrip(".") for d in domaines],
        "urls": [u.strip() for u in urls],
        "timeout_s": float(timeout),
        "taille_max_octets": int(taille),
        "pourquoi": brut.get("pourquoi") if isinstance(brut.get("pourquoi"), dict) else {},
    }
    limites = brut.get("limites")
    if isinstance(limites, dict):
        out["limites"] = {
            str(k): str(v) for k, v in limites.items() if isinstance(v, (str, int, float))
        }
    return out


def telecharger(
    url: str,
    *,
    domaines: list[str],
    timeout_s: float = TIMEOUT_DEFAUT,
    taille_max_octets: int = TAILLE_MAX_DEFAUT,
    ouvrir=None,
) -> tuple[str, str]:
    """Retourne (url_canonique, texte). `ouvrir` injectable pour les tests."""
    canon = url_canonique(url)
    if not hote_autorise(canon, domaines):
        raise FetchRefuse(f"domaine hors allowlist : {urlparse(canon).hostname}")
    requete = urllib.request.Request(
        canon,
        headers={
            "User-Agent": USER_AGENT,
            # HTML + texte / markdown (llms.txt, docs *.md) — pas de spoof navigateur.
            "Accept": "text/html,application/xhtml+xml,text/plain,text/markdown;q=0.9,*/*;q=0.1",
        },
        method="GET",
    )
    lecteur = ouvrir or urllib.request.urlopen
    try:
        with lecteur(requete, timeout=timeout_s) as reponse:
            ctype = (reponse.headers.get("Content-Type") or "").lower()
            if ctype and not any(
                t in ctype
                for t in (
                    "text/html",
                    "text/plain",
                    "text/markdown",
                    "application/xhtml",
                    "application/json",
                )
            ):
                raise FetchRefuse(f"type MIME refusé : {ctype}")
            longueur = reponse.headers.get("Content-Length")
            if longueur is not None:
                try:
                    if int(longueur) > taille_max_octets:
                        raise FetchRefuse(f"Content-Length trop grand : {longueur}")
                except ValueError:
                    pass
            morceaux: list[bytes] = []
            total = 0
            while True:
                bloc = reponse.read(64 * 1024)
                if not bloc:
                    break
                total += len(bloc)
                if total > taille_max_octets:
                    raise FetchRefuse(f"réponse > {taille_max_octets} octets")
                morceaux.append(bloc)
            brut = b"".join(morceaux)
    except FetchRefuse:
        raise
    except TimeoutError as exc:
        raise FetchRefuse(f"timeout ({timeout_s}s) : {canon}") from exc
    except urllib.error.HTTPError as exc:
        raise FetchRefuse(f"HTTP {exc.code} : {canon}") from exc
    except urllib.error.URLError as exc:
        raise FetchRefuse(f"réseau : {exc.reason}") from exc

    charset = "utf-8"
    if "charset=" in ctype:
        charset = ctype.split("charset=", 1)[1].split(";")[0].strip() or "utf-8"
    html = brut.decode(charset, errors="replace")
    if "html" in ctype or "<html" in html[:200].lower() or "<!doctype" in html[:200].lower():
        texte = html_vers_texte(html)
    else:
        texte = html.strip()
        if not texte:
            raise FetchRefuse("corps vide")
    return canon, texte


def _texte_pauvre(texte: str) -> bool:
    return len((texte or "").strip()) < MIN_TEXTE_UTILE


def telecharger_avec_secours(
    url: str,
    *,
    domaines: list[str],
    timeout_s: float = TIMEOUT_DEFAUT,
    taille_max_octets: int = TAILLE_MAX_DEFAUT,
    ouvrir=None,
    environ: dict[str, str] | None = None,
    ouvrir_firecrawl=None,
) -> tuple[str, str, dict]:
    """Fetch naïf puis secours Firecrawl si clé active.

    Retourne `(canon, texte, meta)` avec `meta["source"]` ∈ {http, firecrawl}.
    """
    canon = url_canonique(url)
    if not hote_autorise(canon, domaines):
        raise FetchRefuse(f"domaine hors allowlist : {urlparse(canon).hostname}")

    meta: dict = {"source": "http", "firecrawl": "skip"}
    skip = fc.motif_skip(environ)
    if skip:
        meta["firecrawl"] = "skip"
        meta["firecrawl_motif"] = skip

    texte_http: str | None = None
    erreur_http: FetchRefuse | None = None
    try:
        canon, texte_http = telecharger(
            canon,
            domaines=domaines,
            timeout_s=timeout_s,
            taille_max_octets=taille_max_octets,
            ouvrir=ouvrir,
        )
    except FetchRefuse as exc:
        erreur_http = exc

    besoin_secours = erreur_http is not None or (
        texte_http is not None and _texte_pauvre(texte_http)
    )
    if besoin_secours and fc.actif(environ):
        try:
            texte_fc = fc.scraper(
                canon,
                environ=environ,
                timeout_s=max(float(timeout_s), fc.TIMEOUT_DEFAUT),
                taille_max_octets=taille_max_octets,
                ouvrir=ouvrir_firecrawl,
            )
            if texte_fc and (erreur_http is not None or len(texte_fc) > len(texte_http or "")):
                meta["source"] = "firecrawl"
                meta["firecrawl"] = "ok"
                if erreur_http is not None:
                    meta["firecrawl_motif"] = "secours après fetch naïf"
                else:
                    meta["firecrawl_motif"] = "secours texte pauvre"
                return canon, texte_fc, meta
            meta["firecrawl"] = "ignore"
            meta["firecrawl_motif"] = "texte Firecrawl pas meilleur"
        except fc.FirecrawlRefuse as exc:
            meta["firecrawl"] = "erreur"
            meta["firecrawl_motif"] = str(exc)

    if texte_http is not None:
        return canon, texte_http, meta
    assert erreur_http is not None
    raise erreur_http


def _slug_fichier(url: str) -> str:
    parse = urlparse(url)
    base = _SLUG_OK.sub("-", f"{parse.hostname}-{parse.path}".lower()).strip("-")
    return (base or "page")[:80]


def _urls_vues(enregistrements: dict[str, dict]) -> set[str]:
    vus: set[str] = set()
    for item in enregistrements.values():
        u = item.get("url")
        if isinstance(u, str) and u.strip():
            try:
                vus.add(url_canonique(u))
            except FetchRefuse:
                vus.add(u.strip())
    return vus


def fetcher_allowlist(
    *,
    racine_depot: Path,
    enregistrements_vues: dict[str, dict] | None = None,
    config: dict | None = None,
    ecrire: bool = True,
    ouvrir=None,
    environ: dict[str, str] | None = None,
    ouvrir_firecrawl=None,
) -> dict:
    """Télécharge les URLs allowlistées inédites → `.md` sous sources/.

    Dédup : URL canonique **ou** empreinte contenu déjà dans `sources_vues`.
    Secours Firecrawl si `FIRECRAWL_API_KEY` (sauf `FIRECRAWL=0`).
    """
    racine = Path(racine_depot)
    cfg = config if config is not None else charger_allowlist(racine)
    deja = enregistrements_vues or {}
    urls_deja = _urls_vues(deja)
    empreintes_fichier = set(deja.keys())
    empreintes_texte: set[str] = set()
    for meta in deja.values():
        et = meta.get("empreinte_texte")
        if isinstance(et, str) and len(et) >= 16:
            empreintes_texte.add(et)

    ecrits: list[dict] = []
    sautees: list[str] = []
    refusees: list[str] = []
    fc_ok = 0
    fc_err = 0
    fc_skip_motif = fc.motif_skip(environ)

    dossier = racine / DOSSIER_SOURCES
    if ecrire:
        dossier.mkdir(parents=True, exist_ok=True)

    for brut_url in cfg["urls"]:
        try:
            canon = url_canonique(brut_url)
        except FetchRefuse as exc:
            refusees.append(f"{brut_url} ({exc})")
            continue
        if not hote_autorise(canon, cfg["domaines"]):
            refusees.append(f"{canon} (domaine hors allowlist)")
            continue
        if canon in urls_deja:
            sautees.append(canon)
            continue
        try:
            canon, texte, meta_fetch = telecharger_avec_secours(
                canon,
                domaines=cfg["domaines"],
                timeout_s=cfg["timeout_s"],
                taille_max_octets=cfg["taille_max_octets"],
                ouvrir=ouvrir,
                environ=environ,
                ouvrir_firecrawl=ouvrir_firecrawl,
            )
        except FetchRefuse as exc:
            refusees.append(f"{canon} ({exc})")
            continue

        if meta_fetch.get("source") == "firecrawl":
            fc_ok += 1
        elif meta_fetch.get("firecrawl") == "erreur":
            fc_err += 1

        emp_texte = hashlib.sha256(texte.encode("utf-8")).hexdigest()
        if emp_texte in empreintes_texte:
            sautees.append(canon)
            continue

        nom = f"web-{_slug_fichier(canon)}.md"
        chemin = dossier / nom
        corps = (
            f"# Source web (Éclaireur)\n\n"
            f"URL : {canon}\n\n"
            f"{texte}\n"
        )
        emp = hashlib.sha256(corps.encode("utf-8")).hexdigest()
        if emp in empreintes_fichier:
            sautees.append(canon)
            continue
        # Évite d'écraser une source manuelle homonyme.
        if chemin.exists():
            nom = f"web-{_slug_fichier(canon)}-{emp[:8]}.md"
            chemin = dossier / nom
        if ecrire:
            _ecrire_atomique(chemin, corps)
        try:
            relatif = str(chemin.resolve().relative_to(racine.resolve()))
        except ValueError:
            relatif = str(chemin)
        item = {
            "chemin": relatif,
            "url": canon,
            "empreinte": emp,
            "empreinte_texte": emp_texte,
            "titre": "source web",
            "source_fetch": meta_fetch.get("source") or "http",
        }
        ecrits.append(item)
        urls_deja.add(canon)
        empreintes_fichier.add(emp)
        empreintes_texte.add(emp_texte)

    firecrawl_bloc: dict = {
        "actif": fc.actif(environ),
        "cle_env": fc.ENV_CLE,
        "utilises": fc_ok,
        "erreurs": fc_err,
    }
    if fc_skip_motif and not fc.actif(environ):
        firecrawl_bloc["etat"] = "skip"
        firecrawl_bloc["motif"] = fc_skip_motif
    elif fc_ok:
        firecrawl_bloc["etat"] = "ok"
    elif fc_err:
        firecrawl_bloc["etat"] = "erreur"
    else:
        firecrawl_bloc["etat"] = "inactif" if not fc.actif(environ) else "inutilise"

    return {
        "ecrits": ecrits,
        "sautees": sautees,
        "refusees": refusees,
        "domaines": list(cfg["domaines"]),
        "firecrawl": firecrawl_bloc,
    }
