"""Client Firecrawl optionnel pour l'Éclaireur (scrape allowlist).

Env standard : `FIRECRAWL_API_KEY`. Absent / vide → soft-skip (fetch naïf seul).
Flag `FIRECRAWL=0|false|off` désactive même si la clé est présente.
Pas d'ordre, pas de live, jamais de secret dans les sorties.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

ENV_CLE = "FIRECRAWL_API_KEY"
ENV_FLAG = "FIRECRAWL"
ENV_BASE = "FIRECRAWL_BASE_URL"
URL_SCRAPE_DEFAUT = "https://api.firecrawl.dev/v2/scrape"
TIMEOUT_DEFAUT = 45.0
TAILLE_MAX_DEFAUT = 768 * 1024

_FLAG_OFF = frozenset({"0", "false", "no", "off", "non"})
_FLAG_ON = frozenset({"1", "true", "yes", "on", "oui"})


class FirecrawlRefuse(ValueError):
    """Réponse Firecrawl illisible, refusée, ou hors garde-fous."""


def _env(environ: dict[str, str] | None) -> dict[str, str]:
    return environ if environ is not None else os.environ


def lire_cle(environ: dict[str, str] | None = None) -> str:
    """Clé API ; chaîne vide = absente (soft-skip)."""
    env = _env(environ)
    brut = env.get(ENV_CLE, "")
    return brut.strip() if isinstance(brut, str) else ""


def url_scrape(environ: dict[str, str] | None = None) -> str:
    env = _env(environ)
    brut = env.get(ENV_BASE, "")
    if isinstance(brut, str) and brut.strip():
        base = brut.strip().rstrip("/")
        if base.endswith("/v2/scrape"):
            return base
        if base.endswith("/v2"):
            return f"{base}/scrape"
        return f"{base}/v2/scrape"
    return URL_SCRAPE_DEFAUT


def actif(environ: dict[str, str] | None = None) -> bool:
    """True si clé présente et flag non désactivé."""
    env = _env(environ)
    flag = env.get(ENV_FLAG, "")
    if isinstance(flag, str) and flag.strip().lower() in _FLAG_OFF:
        return False
    if not lire_cle(env):
        return False
    # Clé seule suffit ; FIRECRAWL=1 explicite aussi OK.
    if isinstance(flag, str) and flag.strip() and flag.strip().lower() not in _FLAG_ON:
        # Valeur inconnue non-off : on exige quand même la clé (déjà OK).
        pass
    return True


def motif_skip(environ: dict[str, str] | None = None) -> str | None:
    """Motif soft-skip si inactif ; None si prêt à appeler."""
    env = _env(environ)
    flag = env.get(ENV_FLAG, "")
    if isinstance(flag, str) and flag.strip().lower() in _FLAG_OFF:
        return f"désactivé ({ENV_FLAG}=0)"
    if not lire_cle(env):
        return f"clé absente ({ENV_CLE})"
    return None


def _extraire_texte(payload: dict[str, Any]) -> str:
    if not isinstance(payload, dict):
        raise FirecrawlRefuse("réponse Firecrawl : objet attendu")
    if payload.get("success") is False:
        err = payload.get("error") or payload.get("message") or "success=false"
        raise FirecrawlRefuse(f"Firecrawl refusé : {err}")
    data = payload.get("data")
    if not isinstance(data, dict):
        # Certaines réponses mettent markdown à la racine.
        data = payload
    for cle in ("markdown", "content", "text", "html"):
        val = data.get(cle) if isinstance(data, dict) else None
        if isinstance(val, str) and val.strip():
            return val.strip()
    raise FirecrawlRefuse("Firecrawl : aucun texte extractible")


def scraper(
    url: str,
    *,
    environ: dict[str, str] | None = None,
    timeout_s: float = TIMEOUT_DEFAUT,
    taille_max_octets: int = TAILLE_MAX_DEFAUT,
    ouvrir=None,
) -> str:
    """POST /v2/scrape → markdown/texte. Lève FirecrawlRefuse si échec."""
    env = _env(environ)
    cle = lire_cle(env)
    if not cle:
        raise FirecrawlRefuse(f"clé absente ({ENV_CLE})")
    cible = (url or "").strip()
    if not cible:
        raise FirecrawlRefuse("URL vide")

    corps = json.dumps(
        {
            "url": cible,
            "formats": ["markdown"],
            "onlyMainContent": True,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    requete = urllib.request.Request(
        url_scrape(env),
        data=corps,
        headers={
            "Authorization": f"Bearer {cle}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "kratos-eclaireur-firecrawl/1.0 (+https://github.com/kaliscla5/kratos)",
        },
        method="POST",
    )
    lecteur = ouvrir or urllib.request.urlopen
    try:
        with lecteur(requete, timeout=timeout_s) as reponse:
            morceaux: list[bytes] = []
            total = 0
            while True:
                bloc = reponse.read(64 * 1024)
                if not bloc:
                    break
                total += len(bloc)
                if total > taille_max_octets:
                    raise FirecrawlRefuse(f"réponse > {taille_max_octets} octets")
                morceaux.append(bloc)
            brut = b"".join(morceaux)
    except FirecrawlRefuse:
        raise
    except TimeoutError as exc:
        raise FirecrawlRefuse(f"timeout ({timeout_s}s)") from exc
    except urllib.error.HTTPError as exc:
        # Soft message — pas de détail scrape cible (préférence ops).
        raise FirecrawlRefuse(f"API HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise FirecrawlRefuse(f"réseau : {exc.reason}") from exc

    try:
        payload = json.loads(brut.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise FirecrawlRefuse("JSON Firecrawl invalide") from exc
    return _extraire_texte(payload)
