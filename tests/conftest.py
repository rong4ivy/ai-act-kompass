from pathlib import Path

import pytest

from kompass.parse import parse_act

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
RAW = ROOT / "data" / "raw"


@pytest.fixture(scope="session")
def units_en():
    return parse_act((FIX / "en_excerpt.xhtml").read_bytes(), "en")


@pytest.fixture(scope="session")
def units_de():
    return parse_act((FIX / "de_excerpt.xhtml").read_bytes(), "de")


@pytest.fixture(scope="session")
def fixture_corpus(units_en, units_de):
    from kompass.corpus import Corpus

    return Corpus.from_units({"en": units_en, "de": units_de})


@pytest.fixture(autouse=True)
def _no_real_key(monkeypatch):
    """Tests never see the developer's real key: no .env loading, no key in the environment."""
    import kompass.envfile

    monkeypatch.setattr(kompass.envfile, "load_env", lambda path=None: None)
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
