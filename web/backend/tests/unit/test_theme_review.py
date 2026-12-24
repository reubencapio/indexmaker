"""
Tests for the AI check of themed indices, and for what the build task stores.
"""

import json

import pytest
from indexforge import SnapshotConnector, build
from indexforge.core.constituent import Constituent
from indexforge.core.types import Currency
from indexforge.data.connectors.base import DataConnector

from app.services import theme_review
from app.services.spec_service import BuildError, _kept_review, spec_from_config
from app.services.theme_review import review_theme

CONFIG = {
    "name": "EU Quantum",
    "identifier": "EUQ",
    "currency": "EUR",
    "countries": ["DE"],
    "min_market_cap": 1e8,
    "max_components": 2,
    "theme_keywords": ["quantum computing"],
    "weighting_method": "market_cap",
    "max_weight": 0.15,
}


class Market(DataConnector):
    COMPANIES = {"PURE": 3e9, "LOOSE": 2e9, "NEXT": 1e9, "LAST": 5e8}

    def get_prices(self, tickers, start_date, end_date):  # pragma: no cover - unused
        raise NotImplementedError

    def get_market_cap(self, tickers, as_of_date=None):  # pragma: no cover - unused
        return {}

    def get_fx_rate(self, base, quote, as_of_date=None):
        return 1.0

    def screen(self, countries, sectors=None, min_market_cap=None, currency="USD"):
        return list(self.COMPANIES)

    def get_name(self):
        return "Test market"

    def get_constituent_data(self, tickers, as_of_date=None):
        return [
            Constituent(
                ticker=t,
                name=f"{t} AG",
                market_cap=self.COMPANIES[t],
                currency=Currency.EUR,
                country="Germany",
                price=10.0,
                business_description="We do quantum computing.",
            )
            for t in tickers
        ]


@pytest.fixture
def built():
    spec = spec_from_config(CONFIG)
    return spec, build(spec, connector=Market())


def answer_with(monkeypatch, unfit):
    """An AI that objects to the given tickers whenever it is shown them."""
    seen = []

    async def ask(prompt, system):
        listed = json.loads(prompt.split("Companies:\n", 1)[1])
        seen.append([c["ticker"] for c in listed])
        remove = [
            {"ticker": c["ticker"], "reason": "Off theme."} for c in listed if c["ticker"] in unfit
        ]
        # A ticker it was never shown must be ignored.
        return json.dumps({"remove": [*remove, {"ticker": "MADEUP", "reason": "?"}]})

    monkeypatch.setattr(theme_review, "ask_ai", ask)
    return seen


@pytest.mark.asyncio
async def test_unfit_company_is_replaced_and_the_replacement_is_checked(monkeypatch, built):
    seen = answer_with(monkeypatch, {"LOOSE", "NEXT"})
    spec, result, note = await review_theme("quantum pure plays", *built)

    assert [c.ticker for c in result.constituents] == ["PURE", "LAST"]
    assert seen == [["PURE", "LOOSE"], ["NEXT"], ["LAST"]]
    assert spec["universe"]["exclude_tickers"] == ["LOOSE", "NEXT"]
    assert note["removed"]["LOOSE"] == {"name": "LOOSE AG", "reason": "Off theme."}
    assert result.data_source == "Test market"

    # The stored spec and data give the same index with no AI.
    again = build(spec, as_of=result.as_of, connector=SnapshotConnector(result.snapshot))
    assert {c.ticker: c.weight for c in again.constituents} == {
        c.ticker: c.weight for c in result.constituents
    }


@pytest.mark.asyncio
async def test_weights_are_even_when_the_maximum_is_impossible(built):
    _, result = built
    assert [c.weight for c in result.constituents] == pytest.approx([0.5, 0.5])
    assert result.relaxed_max_weight == pytest.approx(0.5)


@pytest.mark.asyncio
async def test_an_unreachable_ai_keeps_the_index_and_says_so(monkeypatch, built):
    async def refuse(prompt, system):
        raise RuntimeError("down")

    monkeypatch.setattr(theme_review, "ask_ai", refuse)
    spec, result, note = await review_theme("quantum", *built)
    assert [c.ticker for c in result.constituents] == ["PURE", "LOOSE"]
    assert spec == built[0]
    assert note["failed"] is True


@pytest.mark.asyncio
async def test_nothing_left_is_an_error_with_advice(monkeypatch, built):
    answer_with(monkeypatch, set(Market.COMPANIES))
    with pytest.raises(BuildError, match="broader theme"):
        await review_theme("quantum", *built)


@pytest.mark.asyncio
async def test_an_index_without_a_theme_is_not_checked(monkeypatch):
    seen = answer_with(monkeypatch, {"PURE"})
    spec = spec_from_config({**CONFIG, "theme_keywords": []})
    result = build(spec, connector=Market())
    assert await review_theme("large caps", spec, result) == (spec, result, None)
    assert seen == []


def test_reasons_survive_a_rebuild_until_the_company_is_let_back_in():
    info = {"theme_review": {"checked": 3, "removed": {"A": {"reason": "x"}, "B": {"reason": "y"}}}}
    assert _kept_review(info, ["A"])["removed"] == {"A": {"reason": "x"}}
    assert _kept_review(info, []) is None
    assert _kept_review(None, ["A"]) is None
