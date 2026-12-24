from __future__ import annotations

from decimal import Decimal

from mtip.mcie.discovery import (
    early_activity,
    liquidity_change,
    migration_status,
    tag_narratives,
    unusual_flow,
    volume_acceleration,
)
from mtip.mcie.engine import McieEngine, jupiter_row_for_mint, pairs_for_mint
from mtip.mcie.inspect import (
    concentration_from_holders,
    developer_history_from_providers,
    inspect_mint_account,
    inspect_sellability,
    inspect_volume,
)
from mtip.mcie.screening import ScreeningThresholds, screen_token
from mtip.mcie.types import UNVERIFIED, VERIFIED, check, unverified
from mtip.mcie.venues import known_dex_venues, known_launchpads, register_launchpad


def _thresholds() -> ScreeningThresholds:
    return ScreeningThresholds(
        top10_holder_max_pct=Decimal("0.25"),
        min_volume_60m_usd=Decimal("40000"),
    )


def _verified(passed: bool = True, **evidence: object) -> dict[str, object]:
    return check(status=VERIFIED, passed=passed, source="test", evidence=dict(evidence))


def _passing_assessment() -> dict[str, object]:
    return {
        "checks": {
            "mint_authority": _verified(),
            "freeze_authority": _verified(),
            "lp_lock_or_burn": _verified(),
            "developer_history": _verified(),
            "bundled_launch": _verified(),
            "sellability": _verified(),
            "suspicious_permissions": _verified(),
            "sniper_wallets": _verified(),
            "wash_trading": _verified(),
            "insider_allocation": _verified(),
            "holder_concentration": _verified(top10_pct_ex_infra="0.10"),
            "volume_60m": _verified(volume_60m_usd="50000"),
        }
    }


def test_unverified_required_check_cannot_pass() -> None:
    assessment = _passing_assessment()
    checks = assessment["checks"]
    assert isinstance(checks, dict)
    checks["mint_authority"] = unverified("solana-rpc", "mint unread")
    result = screen_token(assessment, _thresholds())
    assert result["verdict"] == "quarantine"
    assert result["strict_pass"] is False
    assert "mint_authority" in result["unverified"]


def test_unknown_status_cannot_pass() -> None:
    assessment = _passing_assessment()
    checks = assessment["checks"]
    assert isinstance(checks, dict)
    checks["lp_lock_or_burn"] = check(
        status="unknown",
        passed=None,
        source="solana-rpc",
        reason="lock state unknown",
    )
    result = screen_token(assessment, _thresholds())
    assert result["verdict"] == "quarantine"
    assert "lp_lock_or_burn" in result["unverified"]


def test_verified_failure_rejects() -> None:
    assessment = _passing_assessment()
    checks = assessment["checks"]
    assert isinstance(checks, dict)
    checks["holder_concentration"] = _verified(top10_pct_ex_infra="0.40")
    result = screen_token(assessment, _thresholds())
    assert result["verdict"] == "reject"
    assert "holder_concentration" in result["failed"]


def test_volume_below_threshold_rejects() -> None:
    assessment = _passing_assessment()
    checks = assessment["checks"]
    assert isinstance(checks, dict)
    checks["volume_60m"] = inspect_volume("1200", source="dexscreener")
    result = screen_token(assessment, _thresholds())
    assert result["verdict"] == "reject"
    assert "volume_60m" in result["failed"]


def test_fully_verified_assessment_can_pass() -> None:
    result = screen_token(_passing_assessment(), _thresholds())
    assert result["verdict"] == "pass"
    assert result["strict_pass"] is True


def test_not_applicable_lp_does_not_block_bonding_curve() -> None:
    assessment = _passing_assessment()
    checks = assessment["checks"]
    assert isinstance(checks, dict)
    checks["lp_lock_or_burn"] = check(
        status="not_applicable",
        passed=True,
        source="solana-rpc+pumpfun",
        reason="bonding curve",
    )
    result = screen_token(assessment, _thresholds())
    assert result["verdict"] == "pass"


def test_missing_mint_metadata_is_unverified() -> None:
    checks = inspect_mint_account(None)
    assert checks["mint_authority"]["status"] == UNVERIFIED
    assert checks["freeze_authority"]["status"] == UNVERIFIED


def test_holder_concentration_excludes_infrastructure() -> None:
    result = concentration_from_holders(
        [
            {"owner": "infra", "amount": "800"},
            {"owner": "alice", "amount": "100"},
            {"owner": "bob", "amount": "100"},
        ],
        supply=Decimal("1000"),
        infra_owners={"infra"},
        source="solana-rpc",
    )
    assert result["status"] == VERIFIED
    assert result["evidence"]["top10_pct_ex_infra"] == "0.2"


def test_only_infrastructure_holders_are_unverified() -> None:
    result = concentration_from_holders(
        [{"owner": "infra", "amount": "1000"}],
        supply=Decimal("1000"),
        infra_owners={"infra"},
        source="solana-rpc",
    )
    assert result["status"] == UNVERIFIED


def test_unresolved_holder_owner_is_unverified() -> None:
    result = concentration_from_holders(
        [{"owner": None, "amount": "100"}],
        supply=Decimal("1000"),
        infra_owners=set(),
        source="solana-rpc",
    )
    assert result["status"] == UNVERIFIED


def test_developer_history_requires_rugcheck() -> None:
    result = developer_history_from_providers(
        creator="Dev111",
        signature_sample=4,
        prior_launches=1,
        rug=None,
        goplus={"mintable": {"status": "0"}},
        jupiter_row=None,
    )
    assert result["status"] == UNVERIFIED


def test_developer_rugged_history_fails() -> None:
    result = developer_history_from_providers(
        creator="Dev111",
        signature_sample=4,
        prior_launches=1,
        rug={
            "rugged": False,
            "risks": [{"name": "Creator history of rugged tokens", "level": "danger"}],
        },
        goplus=None,
        jupiter_row=None,
    )
    assert result["status"] == VERIFIED
    assert result["passed"] is False


def test_sellability_without_route_fails_closed() -> None:
    missing = inspect_sellability(None)
    assert missing["status"] == UNVERIFIED
    failed = inspect_sellability({"outAmount": "0", "routePlan": []})
    assert failed["status"] == VERIFIED
    assert failed["passed"] is False
    no_route = inspect_sellability({"error": "No routes found", "errorCode": "NO_ROUTES_FOUND"})
    assert no_route["status"] == VERIFIED
    assert no_route["passed"] is False


def test_discovery_rules() -> None:
    assert "christmas" in tag_narratives("SANTA", "santaiscomming")
    assert volume_acceleration("200", "50") is not None
    assert volume_acceleration("60", "50") is None
    assert unusual_flow(30, 5) == {"side": "buy", "buys": 30, "sells": 5, "trades": 35}
    change = liquidity_change("50", "100")
    assert change is not None
    assert change["direction"] == "removal"
    migrated = migration_status(
        launchpad="pump.fun",
        pump_complete=True,
        venues=["raydium"],
    )
    assert migrated["migrated"] is True
    assert early_activity(None) is None


def test_venue_hooks_are_modular() -> None:
    register_launchpad("custom.fun", lambda payload: payload)
    assert "pump.fun" in known_launchpads()
    assert "custom.fun" in known_launchpads()
    assert "raydium" in known_dex_venues()
    assert "jupiter" in known_dex_venues()


def test_market_snapshot_fills_pump_liquidity_when_dex_volume_exists() -> None:
    engine = McieEngine.__new__(McieEngine)
    volume, source, market = engine._market_snapshot(
        [
            {
                "volume": {"h1": 2968.5},
                "marketCap": 1732.51,
                "fdv": 1732.51,
                "liquidity": {},
            }
        ],
        {
            "volume_1h_usd": 3010.23,
            "usd_market_cap": 1751.86,
            "canonical_pool_liquidity_usd": 22.70,
        },
        None,
    )
    assert source == "dexscreener"
    assert volume == 2968.5
    assert market["liquidity_usd"] == 22.70
    assert market["market_cap_usd"] == 1732.51


def test_market_sources_require_exact_mint() -> None:
    mint = "Mint111111111111111111111111111111111111111"
    pairs = pairs_for_mint(
        [
            {"baseToken": {"address": "OtherMint"}, "volume": {"h1": 9}},
            {"baseToken": {"address": mint}, "volume": {"h1": 3}},
        ],
        mint,
    )
    assert len(pairs) == 1
    assert pairs[0]["volume"]["h1"] == 3
    assert jupiter_row_for_mint([{"id": "OtherMint", "mcap": 1}], mint) is None
    matched = jupiter_row_for_mint([{"id": mint, "mcap": 12}], mint)
    assert matched is not None
    assert matched["mcap"] == 12
