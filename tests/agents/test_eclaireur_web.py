"""Éclaireur web : allowlist stricte, dédup URL/empreinte, pas de live."""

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

HTML_EXEMPLE = """<!doctype html><html><head><title>Ex</title>
<style>body{color:red}</style></head>
<body><h1>Idee calme</h1><p>Une pause etroite precede souvent la suite.</p>
<script>alert(1)</script></body></html>"""


class _FausseReponse(io.BytesIO):
    def __init__(self, corps: bytes, headers: dict | None = None):
        super().__init__(corps)
        self.headers = headers or {"Content-Type": "text/html; charset=utf-8"}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


def _ouvrir_ok(corps: bytes = HTML_EXEMPLE.encode("utf-8")):
    def _ouvre(requete, timeout=15):  # noqa: ARG001
        return _FausseReponse(corps)

    return _ouvre


def _allowlist(tmp_path: Path, **kwargs) -> dict:
    cfg = {
        "domaines": ["example.com", "www.example.com"],
        "urls": ["https://example.com/"],
        "timeout_s": 5,
        "taille_max_octets": 10_000,
        "pourquoi": {"example.com": "test"},
    }
    cfg.update(kwargs)
    chemin = tmp_path / "labo" / "agents" / "eclaireur_allowlist.json"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(cfg), encoding="utf-8")
    return cfg


def test_hote_autorise_strict():
    # Exact + sous-domaine (suffixe `.domaine`) ; refuse les faux amis substring.
    assert hote_autorise("https://example.com/a", ["example.com"])
    assert hote_autorise("https://www.example.com/a", ["example.com"])
    assert hote_autorise("https://evil.example.com/a", ["example.com"])
    assert not hote_autorise("https://notexample.com/", ["example.com"])
    assert not hote_autorise("https://example.com.evil.test/", ["example.com"])
    assert not hote_autorise("https://example.org/", ["example.com"])


def test_refuse_http_et_hors_liste():
    with pytest.raises(FetchRefuse, match="schéma"):
        url_canonique("http://example.com/")
    with pytest.raises(FetchRefuse, match="hors allowlist"):
        telecharger(
            "https://not-on-list.test/",
            domaines=["example.com"],
            ouvrir=_ouvrir_ok(),
        )


def test_html_vers_texte_ignore_script():
    texte = html_vers_texte(HTML_EXEMPLE)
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
    assert rapport["ecrits"][0]["url"] == "https://example.com/"
    chemin = tmp_path / rapport["ecrits"][0]["chemin"]
    assert chemin.is_file()
    corps = chemin.read_text(encoding="utf-8")
    assert "Idee calme" in corps
    assert "URL : https://example.com/" in corps


def test_dedup_url(tmp_path):
    _allowlist(tmp_path)
    deja = {
        "abc123def4567890": {
            "empreinte": "abc123def4567890",
            "url": "https://example.com/",
            "chemin": "labo/agents/sources/ancien.md",
        }
    }
    rapport = fetcher_allowlist(
        racine_depot=tmp_path,
        enregistrements_vues=deja,
        ouvrir=_ouvrir_ok(),
    )
    assert rapport["ecrits"] == []
    assert "https://example.com/" in rapport["sautees"]


def test_dedup_empreinte_contenu(tmp_path):
    _allowlist(tmp_path)
    premier = fetcher_allowlist(racine_depot=tmp_path, ouvrir=_ouvrir_ok())
    assert premier["ecrits"]
    emp_texte = premier["ecrits"][0]["empreinte_texte"]
    # Même texte extrait, autre URL allowlistée → sauté via empreinte_texte.
    _allowlist(tmp_path, urls=["https://www.example.com/"])
    second = fetcher_allowlist(
        racine_depot=tmp_path,
        enregistrements_vues={
            "autrefichierhash000": {
                "empreinte": "autrefichierhash000",
                "empreinte_texte": emp_texte,
                "url": "https://example.com/page-ancienne",
            }
        },
        ouvrir=_ouvrir_ok(),
    )
    assert second["ecrits"] == []
    assert "https://www.example.com/" in second["sautees"]


def test_taille_max_refusee(tmp_path):
    _allowlist(tmp_path, taille_max_octets=32)
    with pytest.raises(FetchRefuse, match="octets"):
        telecharger(
            "https://example.com/",
            domaines=["example.com"],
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
    )
    assert premier["ordre"] is False and premier["live"] is False
    assert premier["nouvelles"]
    assert premier["nouvelles"][0].get("url") == "https://example.com/"
    assert "web" in premier
    second = explorer(
        racine_depot=tmp_path,
        maintenant=MAINTENANT,
        fetch_web=True,
        ouvrir_http=_ouvrir_ok(),
    )
    assert second["nouvelles"] == []
    assert second["web"]["sautees"] or second["sautees"]


def test_charger_allowlist_depot():
    racine = Path(__file__).resolve().parents[2]
    cfg = charger_allowlist(racine)
    # Prod : domaines utiles qui fetchent — plus de smoke IANA / investing (403).
    assert "example.com" not in cfg["domaines"]
    assert "investing.com" not in cfg["domaines"]
    assert "www.investing.com" not in cfg["domaines"]
    for domaine in ("andramarkets.com", "gold.org", "kitco.com"):
        assert domaine in cfg["domaines"]
    assert all(u.startswith("https://") for u in cfg["urls"])
    hotes_seed = {(urlparse(u).hostname or "").lower() for u in cfg["urls"]}
    assert "andramarkets.com" in hotes_seed
    assert "www.gold.org" in hotes_seed
    assert "www.kitco.com" in hotes_seed
    assert "investing.com" not in hotes_seed
    assert "www.investing.com" not in hotes_seed
    for url in cfg["urls"]:
        assert hote_autorise(url, cfg["domaines"])


def test_ouvrir_reseau_erreur_propre(tmp_path):
    _allowlist(tmp_path)

    def _boom(requete, timeout=15):  # noqa: ARG001
        raise URLError("refus test")

    rapport = fetcher_allowlist(racine_depot=tmp_path, ouvrir=_boom)
    assert rapport["ecrits"] == []
    assert rapport["refusees"]
