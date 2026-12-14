"""Firecrawl client : soft-skip sans clé, mock HTTP scrape, flag off."""

from __future__ import annotations

import io
import json
from urllib.error import HTTPError, URLError

import pytest

from labo.agents import firecrawl as fc


class _FausseReponse(io.BytesIO):
    def __init__(self, corps: bytes, headers: dict | None = None):
        super().__init__(corps)
        self.headers = headers or {"Content-Type": "application/json"}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


def _ouvrir_json(payload: dict):
    brut = json.dumps(payload).encode("utf-8")

    def _ouvre(requete, timeout=45):  # noqa: ARG001
        assert requete.get_method() == "POST"
        assert "Authorization" in requete.headers
        assert requete.headers["Authorization"].startswith("Bearer ")
        return _FausseReponse(brut)

    return _ouvre


def test_actif_sans_cle():
    assert fc.lire_cle({}) == ""
    assert fc.actif({}) is False
    assert fc.motif_skip({}) == "clé absente (FIRECRAWL_API_KEY)"


def test_actif_avec_cle_et_flag_off():
    env = {"FIRECRAWL_API_KEY": "fc-test", "FIRECRAWL": "0"}
    assert fc.lire_cle(env) == "fc-test"
    assert fc.actif(env) is False
    assert "désactivé" in (fc.motif_skip(env) or "")


def test_actif_avec_cle():
    env = {"FIRECRAWL_API_KEY": "fc-test"}
    assert fc.actif(env) is True
    assert fc.motif_skip(env) is None


def test_scraper_markdown_ok():
    env = {"FIRECRAWL_API_KEY": "fc-test"}
    payload = {
        "success": True,
        "data": {"markdown": "# Idee calme\n\nUne pause etroite."},
    }
    texte = fc.scraper(
        "https://www.kitco.com/news",
        environ=env,
        ouvrir=_ouvrir_json(payload),
    )
    assert "Idee calme" in texte
    assert "pause etroite" in texte


def test_scraper_refuse_sans_cle():
    with pytest.raises(fc.FirecrawlRefuse, match="clé absente"):
        fc.scraper("https://www.kitco.com/news", environ={})


def test_scraper_http_erreur_api():
    env = {"FIRECRAWL_API_KEY": "fc-test"}

    def _boom(requete, timeout=45):  # noqa: ARG001
        raise HTTPError(
            url=fc.URL_SCRAPE_DEFAUT,
            code=401,
            msg="nope",
            hdrs=None,
            fp=None,
        )

    with pytest.raises(fc.FirecrawlRefuse, match="API HTTP 401"):
        fc.scraper("https://www.kitco.com/news", environ=env, ouvrir=_boom)


def test_scraper_reseau():
    env = {"FIRECRAWL_API_KEY": "fc-test"}

    def _boom(requete, timeout=45):  # noqa: ARG001
        raise URLError("refus test")

    with pytest.raises(fc.FirecrawlRefuse, match="réseau"):
        fc.scraper("https://www.kitco.com/news", environ=env, ouvrir=_boom)


def test_url_scrape_base_custom():
    assert fc.url_scrape({"FIRECRAWL_BASE_URL": "https://proxy.test/v2"}) == (
        "https://proxy.test/v2/scrape"
    )
    assert fc.url_scrape({}) == fc.URL_SCRAPE_DEFAUT
