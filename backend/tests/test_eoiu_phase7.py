"""EOIU Phase 7 regime selection and spot-venue short blocking."""

from __future__ import annotations

from mtip.config import Settings
from mtip.hre.signals import evaluate_family
from mtip.mse.adaptive import evaluate_adaptive, selected_families, venue_supports_short
from mtip.mse.catalog import strategy_definitions


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
    )


def _bars(
    prices: list[str], volume: str = "20000", liquidity: str = "80000"
) -> list[dict[str, str]]:
    return [
        {"price_usd": price, "volume_60m_usd": volume, "liquidity_usd": liquidity}
        for price in prices
    ]


def test_catalog_includes_adaptive_families() -> None:
    families = {item["family"] for item in strategy_definitions(_settings())}
    assert {"chase_high", "falling_knife", "short_hype", "short_breakdown"} <= families


def test_regime_selection_does_not_run_every_strategy() -> None:
    assert "chase_high" in selected_families("bull", short_supported=False)
    assert "falling_knife" not in selected_families("bull", short_supported=False)
    assert selected_families("unknown", short_supported=False) == ()
    assert selected_families("crash_stress", short_supported=True) == ()
    assert "short_breakdown" not in selected_families("bear", short_supported=False)
    assert "short_breakdown" in selected_families("bear", short_supported=True)


def test_spot_venues_do_not_support_or_simulate_shorts() -> None:
    assert venue_supports_short("solana") is False
    result = evaluate_adaptive(
        "short_hype",
        _bars(["1", "1.1", "1.2", "1.3", "1.4", "1.5"], volume="40000"),
        regime="bull",
        mcie_verdict="pass",
        market_data_reliable=True,
        short_supported=False,
    )
    assert result["viable"] is False
    assert "venue_short_unsupported" in result["reasons"]
    assert result["direction"] != "sell"


def test_falling_knife_requires_observed_drop_and_regime_selection() -> None:
    dropped = evaluate_adaptive(
        "falling_knife",
        _bars(["1.00", "0.98", "0.95", "0.90", "0.86", "0.84"]),
        regime="sideways",
        mcie_verdict="pass",
        market_data_reliable=True,
        short_supported=False,
    )
    assert dropped["entry"] is True
    blocked = evaluate_adaptive(
        "falling_knife",
        _bars(["1.00", "0.98", "0.95", "0.90", "0.86", "0.84"]),
        regime="bull",
        mcie_verdict="pass",
        market_data_reliable=True,
        short_supported=False,
    )
    assert blocked["trade_candidate"] is False
    assert "strategy_not_selected_for_regime" in blocked["reasons"]
    replay = evaluate_family(
        "chase_high",
        bars=_bars(["1", "1.1", "1.2", "1.3", "1.4", "1.5"], volume="40000"),
        as_of=__import__("datetime").datetime(2026, 3, 1, tzinfo=__import__("datetime").UTC),
        mcie_verdict="pass",
        market_data_reliable=True,
        liquidity_usd=None,
        volume_60m_usd=None,
        regime="bear",
    )
    assert replay["trade_candidate"] is False
    assert "strategy_not_selected_for_regime" in replay["reasons"]
