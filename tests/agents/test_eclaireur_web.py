"""Éclaireur web : allowlist stricte, dédup URL/empreinte, pas de live.

Fixtures mock : hôtes allowlist prod (kitco.com), jamais example.com.
"""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlparse

import pytest

from labo.agents.eclaireur import explorer
from labo.agents.eclaireur_web import (
    FetchRefuse,
    charger_allowlist,
    fetcher_allowlist,
    hote_autorise,
    html_vers_texte,
    telecharger,
    url_canonique,
)

MAINTENANT = datetime(2026, 12, 8, 11, 0, tzinfo=UTC)

# HTML mock sans réseau — contenu qualitatif, pas de chiffres.
HTML_MOCK = """<!doctype html><html><head><title>Kitco</title>
<style>body{color:red}</style></head>
<body><h1>Idee calme</h1><p>Une pause etroite precede souvent la suite.</p>
<script>alert(1)</script></body></html>"""

URL_SEED = "https://www.kitco.com/news"
URL_AUTRE = "https://kitco.com/"
DOMAINES_FIXTURE = ["kitco.com"]


class _FausseReponse(io.BytesIO):
    def __init__(self, corps: bytes, headers: dict | None = None):
        super().__init__(corps)
        self.headers = headers or {"Content-Type": "text/html; charset=utf-8"}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


def _ouvrir_ok(corps: bytes = HTML_MOCK.encode("utf-8")):
    def _ouvre(requete, timeout=15):  # noqa: ARG001
        return _FausseReponse(corps)

    return _ouvre


def _allowlist(tmp_path: Path, **kwargs) -> dict:
    cfg = {
        "domaines": list(DOMAINES_FIXTURE),
        "urls": [URL_SEED],
        "timeout_s": 5,
        "taille_max_octets": 10_000,
        "pourquoi": {"kitco.com": "fixture mock allowlist (KITCO)"},
    }
    cfg.update(kwargs)
    chemin = tmp_path / "labo" / "agents" / "eclaireur_allowlist.json"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(cfg), encoding="utf-8")
    return cfg


def test_hote_autorise_strict():
    # Exact + sous-domaine (suffixe `.domaine`) ; refuse les faux amis substring.
    assert hote_autorise("https://kitco.com/a", ["kitco.com"])
    assert hote_autorise("https://www.kitco.com/a", ["kitco.com"])
    assert hote_autorise("https://news.kitco.com/a", ["kitco.com"])
    assert not hote_autorise("https://notkitco.com/", ["kitco.com"])
    assert not hote_autorise("https://kitco.com.evil.test/", ["kitco.com"])
    assert not hote_autorise("https://kitco.org/", ["kitco.com"])


def test_refuse_http_et_hors_liste():
    with pytest.raises(FetchRefuse, match="schéma"):
        url_canonique("http://www.kitco.com/news")
    with pytest.raises(FetchRefuse, match="hors allowlist"):
        telecharger(
            "https://not-on-list.test/",
            domaines=DOMAINES_FIXTURE,
            ouvrir=_ouvrir_ok(),
        )


def test_html_vers_texte_ignore_script():
    texte = html_vers_texte(HTML_MOCK)
    assert "Idee calme" in texte
    assert "pause etroite" in texte
    assert "alert" not in texte
    assert "color:red" not in texte


def test_fetch_ecrit_source_locale(tmp_path):
    _allowlist(tmp_path)
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    rapport = fetcher_allowlist(
        racine_depot=tmp_path,
        ouvrir=_ouvrir_ok(),
    )
    assert len(rapport["ecrits"]) == 1
    assert rapport["ecrits"][0]["url"] == URL_SEED
    chemin = tmp_path / rapport["ecrits"][0]["chemin"]
    assert chemin.is_file()
    corps = chemin.read_text(encoding="utf-8")
    assert "Idee calme" in corps
    assert f"URL : {URL_SEED}" in corps


def test_dedup_url(tmp_path):
    _allowlist(tmp_path)
    deja = {
        "abc123def4567890": {
            "empreinte": "abc123def4567890",
            "url": URL_SEED,
            "chemin": "labo/agents/sources/ancien.md",
        }
    }
    rapport = fetcher_allowlist(
        racine_depot=tmp_path,
        enregistrements_vues=deja,
        ouvrir=_ouvrir_ok(),
    )
    assert rapport["ecrits"] == []
    assert URL_SEED in rapport["sautees"]


def test_dedup_empreinte_contenu(tmp_path):
    _allowlist(tmp_path)
    premier = fetcher_allowlist(racine_depot=tmp_path, ouvrir=_ouvrir_ok())
    assert premier["ecrits"]
    emp_texte = premier["ecrits"][0]["empreinte_texte"]
    # Même texte extrait, autre URL allowlistée → sauté via empreinte_texte.
    _allowlist(tmp_path, urls=[URL_AUTRE])
    second = fetcher_allowlist(
        racine_depot=tmp_path,
        enregistrements_vues={
            "autrefichierhash000": {
                "empreinte": "autrefichierhash000",
                "empreinte_texte": emp_texte,
                "url": "https://www.kitco.com/news/ancienne",
            }
        },
        ouvrir=_ouvrir_ok(),
    )
    assert second["ecrits"] == []
    assert URL_AUTRE in second["sautees"]


def test_taille_max_refusee(tmp_path):
    _allowlist(tmp_path, taille_max_octets=32)
    with pytest.raises(FetchRefuse, match="octets"):
        telecharger(
            URL_SEED,
            domaines=DOMAINES_FIXTURE,
            taille_max_octets=32,
            ouvrir=_ouvrir_ok(b"x" * 100),
        )


def test_explorer_web_propose_et_dedup(tmp_path):
    _allowlist(tmp_path)
    (tmp_path / "labo" / "sorties").mkdir(parents=True)
    premier = explorer(
        racine_depot=tmp_path,
        maintenant=MAINTENANT,
        fetch_web=True,
        ouvrir_http=_ouvrir_ok(),
        environ_llm={},
    )
    assert premier["ordre"] is False and premier["live"] is False
    assert premier["nouvelles"]
    assert premier["nouvelles"][0].get("url") == URL_SEED
    assert "web" in premier
    assert premier["llm"]["etat"] == "skip"
    second = explorer(
        racine_depot=tmp_path,
        maintenant=MAINTENANT,
        fetch_web=True,
        ouvrir_http=_ouvrir_ok(),
        environ_llm={},
    )
    assert second["nouvelles"] == []
    assert second["web"]["sautees"] or second["sautees"]


def test_charger_allowlist_depot():
    racine = Path(__file__).resolve().parents[2]
    cfg = charger_allowlist(racine)
    # Prod : domaines utiles qui fetchent — plus de smoke IANA.
    # CodeQL py/incomplete-url-substring-sanitization : jamais « domaine in url »
    # ni « domaine in hotes_seed » — uniquement égalité de sets / hostname parseé.
    attendus = {
        "andramarkets.com", "gold.org", "kitco.com",
        "cmegroup.com", "reuters.com", "tradingview.com",
        "investing.com", "polymarket.com", "x.com", "twitter.com",
        "lbma.org.uk",
    }
    assert set(cfg["domaines"]) == attendus
    assert all(urlparse(u).scheme == "https" for u in cfg["urls"])
    hotes_seed = {(urlparse(u).hostname or "").lower() for u in cfg["urls"]}
    # Seeds HTML (X/twitter allowlistés sans seed — robots Disallow:/).
    assert hotes_seed == {
        "andramarkets.com",
        "www.gold.org",
        "www.kitco.com",
        "www.cmegroup.com",
        "www.reuters.com",
        "www.tradingview.com",
        "www.investing.com",
        "polymarket.com",
        "docs.polymarket.com",
        "www.lbma.org.uk",
    }
    assert len(cfg["urls"]) >= 4
    # Seeds inédites pour débloquer llm.etat=ok (clé déjà OK ≠ nouvelles vides).
    seeds = set(cfg["urls"])
    assert "https://www.gold.org/goldhub/gold-focus" in seeds
    assert "https://www.kitco.com/opinion" in seeds
    assert "https://docs.polymarket.com/quickstart.md" in seeds
    assert "https://www.gold.org/goldhub/data/gold-prices" in seeds
    assert "https://www.kitco.com/news/gold" in seeds
    assert "https://www.lbma.org.uk/prices-and-data/precious-metal-prices" in seeds
    for url in cfg["urls"]:
        assert hote_autorise(url, cfg["domaines"])
    assert "example.com" not in cfg["domaines"]
    assert not any(
        hote == "example.com" or hote.endswith(".example.com")
        for hote in hotes_seed
    )
    assert isinstance(cfg.get("limites"), dict)
    assert cfg["limites"].get("x.com")
    assert cfg["taille_max_octets"] >= 512 * 1024


def test_ouvrir_reseau_erreur_propre(tmp_path):
    _allowlist(tmp_path)

    def _boom(requete, timeout=15):  # noqa: ARG001
        raise URLError("refus test")

    rapport = fetcher_allowlist(racine_depot=tmp_path, ouvrir=_boom, environ={})
    assert rapport["ecrits"] == []
    assert rapport["refusees"]
    assert rapport["firecrawl"]["etat"] == "skip"
    assert "FIRECRAWL_API_KEY" in rapport["firecrawl"]["motif"]


def _ouvrir_firecrawl_ok(markdown: str = "# Idee calme\n\nSecours Firecrawl utile."):
    def _ouvre(requete, timeout=45):  # noqa: ARG001
        corps = json.dumps(
            {"success": True, "data": {"markdown": markdown}}
        ).encode("utf-8")
        return _FausseReponse(corps, {"Content-Type": "application/json"})

    return _ouvre


def test_firecrawl_secours_apres_fetch_naif(tmp_path):
    _allowlist(tmp_path)

    def _boom(requete, timeout=15):  # noqa: ARG001
        raise URLError("refus test")

    env = {"FIRECRAWL_API_KEY": "fc-test"}
    rapport = fetcher_allowlist(
        racine_depot=tmp_path,
        ouvrir=_boom,
        environ=env,
        ouvrir_firecrawl=_ouvrir_firecrawl_ok(),
    )
    assert len(rapport["ecrits"]) == 1
    assert rapport["ecrits"][0]["source_fetch"] == "firecrawl"
    assert rapport["firecrawl"]["etat"] == "ok"
    assert rapport["firecrawl"]["utilises"] == 1
    corps = (tmp_path / rapport["ecrits"][0]["chemin"]).read_text(encoding="utf-8")
    assert "Secours Firecrawl" in corps


def test_firecrawl_secours_texte_pauvre(tmp_path):
    _allowlist(tmp_path)
    html_pauvre = b"<!doctype html><html><body><p>x</p></body></html>"
    env = {"FIRECRAWL_API_KEY": "fc-test"}
    rapport = fetcher_allowlist(
        racine_depot=tmp_path,
        ouvrir=_ouvrir_ok(html_pauvre),
        environ=env,
        ouvrir_firecrawl=_ouvrir_firecrawl_ok(
            "# Idee calme\n\n" + ("contenu utile " * 20)
        ),
    )
    assert len(rapport["ecrits"]) == 1
    assert rapport["ecrits"][0]["source_fetch"] == "firecrawl"
    assert rapport["firecrawl"]["utilises"] == 1


def test_firecrawl_flag_off_ignore_cle(tmp_path):
    _allowlist(tmp_path)

    def _boom(requete, timeout=15):  # noqa: ARG001
        raise URLError("refus test")

    env = {"FIRECRAWL_API_KEY": "fc-test", "FIRECRAWL": "0"}
    rapport = fetcher_allowlist(
        racine_depot=tmp_path,
        ouvrir=_boom,
        environ=env,
        ouvrir_firecrawl=_ouvrir_firecrawl_ok(),
    )
    assert rapport["ecrits"] == []
    assert rapport["refusees"]
    assert rapport["firecrawl"]["etat"] == "skip"
    assert rapport["firecrawl"]["actif"] is False


def test_sans_firecrawl_comportement_actuel(tmp_path):
    _allowlist(tmp_path)
    rapport = fetcher_allowlist(
        racine_depot=tmp_path,
        ouvrir=_ouvrir_ok(),
        environ={},
    )
    assert len(rapport["ecrits"]) == 1
    assert rapport["ecrits"][0]["source_fetch"] == "http"
    assert rapport["firecrawl"]["etat"] == "skip"
