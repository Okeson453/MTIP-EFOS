"""Pump.fun decoder, curve math, fixtures, reconnect, and execution isolation."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from mtip.pumpfun.codec import (
    decode_bonding_curve,
    decode_pumpswap_pool,
    is_solana_address,
)
from mtip.pumpfun.constants import PUMPSWAP_PROGRAM
from mtip.pumpfun.curve import curve_price_sol, curve_progress
from mtip.pumpfun.decoder import decode_transaction
from mtip.pumpfun.engine import reject_direct_execution
from mtip.pumpfun.graduation import detect_graduation
from mtip.pumpfun.listener import normalize_http_coin
from mtip.pumpfun.pumpswap import inspect_pumpswap_pool
from mtip.pumpfun.reconnect import reconnect_async

FIXTURES = Path(__file__).parent / "fixtures" / "pumpfun"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def test_create_fixture_decodes_mint_creator_and_curve() -> None:
    decoded = decode_transaction(_load("create.json"))
    assert decoded["status"] == "confirmed"
    assert decoded["creates"], decoded
    created = decoded["creates"][0]
    assert created["mint"] == "7ZR2fU4GPL8dd7CaTLANzTRCuop6fVrwNRxeNd3ipump"
    assert created["creator"] == "8P3DiQgQgJvARzrDk8jxwy8mTU4g6JxvJ94khUJoVVRg"
    assert created["bonding_curve"] == "EqE371EmpcAU7c1p7TuCTfSXENRjDkYBrcpjYjE31dXt"
    assert created["symbol"] == "133.7K"
    assert is_solana_address(created["mint"])
    assert decoded["buys"], "create transaction also contained a verified buy event"


def test_buy_fixture_decodes_direction_and_amounts() -> None:
    decoded = decode_transaction(_load("buy.json"))
    assert decoded["buys"]
    buy = decoded["buys"][0]
    assert buy["is_buy"] is True
    assert buy["sol_amount_lamports"] > 0
    assert buy["token_amount"] > 0
    assert is_solana_address(buy["wallet"])
    assert is_solana_address(buy["mint"])


def test_sell_fixture_decodes_sell_event() -> None:
    decoded = decode_transaction(_load("sell.json"))
    assert decoded["sells"]
    sell = decoded["sells"][0]
    assert sell["is_buy"] is False
    assert sell["event"] == "sell"
    assert is_solana_address(sell["mint"])


def test_failed_transaction_is_marked_failed() -> None:
    decoded = decode_transaction(
        {
            "signature": "failSig111111111111111111111111111111111111111111111111111111111",
            "slot": 1,
            "err": {"InstructionError": [0, {"Custom": 1}]},
            "log_messages": ["Program log: Instruction: Buy"],
            "account_keys": [],
        }
    )
    assert decoded["status"] == "failed"
    assert decoded["creates"] == []


def test_duplicate_keys_are_stable() -> None:
    first = decode_transaction(_load("buy.json"))
    second = decode_transaction(_load("buy.json"))
    assert first["signature"] == second["signature"]
    assert first["buys"][0]["mint"] == second["buys"][0]["mint"]


def test_curve_account_and_progress_use_verified_reserves() -> None:
    accounts = _load("accounts.json")
    raw = base64.b64decode(accounts["curve"]["data_b64"])
    state = decode_bonding_curve(raw, owner=accounts["curve"]["owner"])
    assert state is not None
    assert state["complete"] is False
    assert state["real_token_reserves"] > 0
    progress = curve_progress(state)
    price = curve_price_sol(state)
    assert progress["status"] == "observed"
    assert progress["progress"] is not None
    assert price["price_sol"] is not None


def test_complete_curve_reports_graduation_progress() -> None:
    accounts = _load("accounts.json")
    raw = base64.b64decode(accounts["complete_curve"]["data_b64"])
    state = decode_bonding_curve(raw, owner=accounts["complete_curve"]["owner"])
    assert state is not None
    assert state["complete"] is True
    assert curve_progress(state)["progress"] == "1"


def test_pumpswap_pool_owner_and_mints_are_verified() -> None:
    accounts = _load("accounts.json")
    pool = accounts["pumpswap_pool"]
    raw = base64.b64decode(pool["data_b64"])
    decoded = decode_pumpswap_pool(raw, owner=pool["owner"])
    assert decoded is not None
    inspected = inspect_pumpswap_pool(
        mint=pool["mint"],
        pool_address=pool["address"],
        account={"owner": pool["owner"], "data": [pool["data_b64"], "base64"]},
    )
    assert pool["owner"] == PUMPSWAP_PROGRAM
    graduation = detect_graduation(
        mint=pool["mint"],
        curve={"complete": True, "real_token_reserves": 0},
        pool_account={"owner": pool["owner"]},
        pool_address=pool["address"],
    )
    assert graduation["status"] == "pumpswap"
    assert graduation["pumpswap_available"] is True
    assert inspected["pool_address"] == pool["address"]
    assert inspected["verified"] is True
    assert inspected["base_mint"] == pool["mint"]


def test_incomplete_curve_is_not_graduated() -> None:
    result = detect_graduation(
        mint="7ZR2fU4GPL8dd7CaTLANzTRCuop6fVrwNRxeNd3ipump",
        curve={"complete": False, "real_token_reserves": 10},
        pool_account=None,
        pool_address=None,
    )
    assert result["status"] == "not_graduated"
    assert result["pumpswap_available"] is False


def test_http_coin_requires_valid_mint() -> None:
    assert normalize_http_coin({"mint": "not-a-mint"}) is None
    row = normalize_http_coin(
        {
            "mint": "7ZR2fU4GPL8dd7CaTLANzTRCuop6fVrwNRxeNd3ipump",
            "creator": "8P3DiQgQgJvARzrDk8jxwy8mTU4g6JxvJ94khUJoVVRg",
            "name": "133.7K In 10 Minutes",
            "symbol": "133.7K",
            "bonding_curve": "EqE371EmpcAU7c1p7TuCTfSXENRjDkYBrcpjYjE31dXt",
            "complete": False,
        }
    )
    assert row is not None
    assert row["lifecycle"] == "bonding_curve"


def test_direct_execution_is_rejected() -> None:
    verdict = reject_direct_execution()
    assert verdict["allowed"] is False
    assert verdict["risk_authorization_required"] is True


@pytest.mark.asyncio
async def test_reconnect_retries_transient_failures() -> None:
    attempts = {"count": 0}

    async def flaky() -> str:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise ConnectionError("rpc disconnected")
        return "recovered"

    result = await reconnect_async(flaky, max_retries=3, base_ms=1)
    assert result == "recovered"
    assert attempts["count"] == 3


def test_missing_curve_metrics_stay_unavailable() -> None:
    assert curve_progress(None)["progress"] is None
    assert (
        curve_price_sol({"virtual_sol_reserves": 0, "virtual_token_reserves": 1})["price_sol"]
        is None
    )
