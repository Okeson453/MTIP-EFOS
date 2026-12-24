"""Pure interpreters for on-chain and provider security evidence."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from mtip.chains.solana.adapter import TOKEN_2022_PROGRAM, TOKEN_PROGRAM
from mtip.mcie.types import NOT_APPLICABLE, VERIFIED, check, unverified

INCINERATOR = "1nc1nerator11111111111111111111111111111111"
PUMP_PROGRAM = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
SYSTEM_PROGRAM = "11111111111111111111111111111111"

INFRA_OWNERS = {
    INCINERATOR,
    PUMP_PROGRAM,
    SYSTEM_PROGRAM,
    TOKEN_PROGRAM,
    TOKEN_2022_PROGRAM,
    "5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1",  # Raydium authority
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8",  # Raydium AMM
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",  # Orca whirlpool
}

SUSPICIOUS_EXTENSIONS = {
    "permanentDelegate",
    "transferHook",
    "nonTransferable",
    "pausable",
    "confidentialTransferMint",
    "defaultAccountState",
    "transferFeeConfig",
}


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def inspect_mint_account(metadata: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not metadata:
        missing = unverified("solana-rpc", "Mint account could not be parsed from chain state.")
        return {
            "mint_authority": missing,
            "freeze_authority": missing,
            "token_extensions": missing,
        }
    mint_revoked = metadata.get("mint_authority_revoked")
    freeze_revoked = metadata.get("freeze_authority_revoked")
    mint_check = (
        check(
            status=VERIFIED,
            passed=mint_revoked is True,
            source="solana-rpc",
            evidence={
                "mint_authority": metadata.get("mint_authority"),
                "mint_authority_revoked": mint_revoked,
            },
            reason=None
            if mint_revoked is True
            else "Mint authority is still present on the mint account.",
        )
        if isinstance(mint_revoked, bool)
        else unverified("solana-rpc", "Mint authority state was not present on the mint account.")
    )
    freeze_check = (
        check(
            status=VERIFIED,
            passed=freeze_revoked is True,
            source="solana-rpc",
            evidence={
                "freeze_authority": metadata.get("freeze_authority"),
                "freeze_authority_revoked": freeze_revoked,
            },
            reason=None
            if freeze_revoked is True
            else "Freeze authority is still present on the mint account.",
        )
        if isinstance(freeze_revoked, bool)
        else unverified("solana-rpc", "Freeze authority state was not present on the mint account.")
    )
    extensions = metadata.get("extensions")
    if metadata.get("token_standard") != "spl-token-2022":
        extension_check = check(
            status=NOT_APPLICABLE,
            passed=True,
            source="solana-rpc",
            evidence={"token_standard": metadata.get("token_standard")},
            reason="Classic SPL Token has no Token-2022 extensions.",
        )
    elif not isinstance(extensions, list):
        extension_check = unverified(
            "solana-rpc",
            "Token-2022 extensions were not present in the parsed mint account.",
        )
    else:
        names = [
            item.get("extension")
            for item in extensions
            if isinstance(item, dict) and isinstance(item.get("extension"), str)
        ]
        suspicious = [name for name in names if name in SUSPICIOUS_EXTENSIONS]
        extension_check = check(
            status=VERIFIED,
            passed=not suspicious,
            source="solana-rpc",
            evidence={"extensions": names, "suspicious": suspicious},
            reason=None
            if not suspicious
            else f"Suspicious Token-2022 extensions: {', '.join(suspicious)}.",
        )
    return {
        "mint_authority": mint_check,
        "freeze_authority": freeze_check,
        "token_extensions": extension_check,
        "suspicious_permissions": extension_check,
    }


def concentration_from_holders(
    holders: list[dict[str, Any]],
    *,
    supply: Decimal,
    infra_owners: set[str],
    source: str,
) -> dict[str, Any]:
    if supply <= 0:
        return unverified(source, "Token supply is missing, so holder shares cannot be computed.")
    if not holders:
        return unverified(source, "No holder accounts were observed on-chain.")
    ranked: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for row in holders:
        owner = row.get("owner")
        amount = _decimal(row.get("amount"))
        if not isinstance(owner, str) or amount is None:
            return unverified(
                source,
                "One or more holder owners or balances could not be resolved on-chain.",
            )
        share = amount / supply
        item = {"owner": owner, "amount": str(amount), "share": str(share)}
        if owner in infra_owners or row.get("is_infrastructure") is True:
            excluded.append(item)
            continue
        ranked.append(item)
    if not ranked:
        return unverified(
            source,
            "No circulating holders were observed outside infrastructure.",
        )
    ranked.sort(key=lambda item: Decimal(item["amount"]), reverse=True)
    top10 = ranked[:10]
    top10_pct = sum((Decimal(item["share"]) for item in top10), Decimal("0"))
    return check(
        status=VERIFIED,
        passed=True,
        source=source,
        evidence={
            "holder_count_observed": len(holders),
            "excluded_infrastructure": excluded,
            "top_holders": top10,
            "top10_pct_ex_infra": str(top10_pct),
        },
        reason=None,
    )


def inspect_sellability(
    quote: dict[str, Any] | None, *, error: str | None = None
) -> dict[str, Any]:
    if error:
        return unverified("jupiter", f"Sell quote failed: {error}")
    if not quote:
        return unverified("jupiter", "Jupiter did not return a sell quote.")
    if quote.get("errorCode") == "NO_ROUTES_FOUND" or quote.get("error") == "No routes found":
        return check(
            status=VERIFIED,
            passed=False,
            source="jupiter",
            evidence={"error": quote.get("error"), "errorCode": quote.get("errorCode")},
            reason="No executable sell route was returned.",
        )
    out_amount = quote.get("outAmount")
    route = quote.get("routePlan")
    if out_amount in (None, "", "0") or not isinstance(route, list) or not route:
        return check(
            status=VERIFIED,
            passed=False,
            source="jupiter",
            evidence={"quote": {"outAmount": out_amount, "route_hops": 0}},
            reason="No executable sell route was returned.",
        )
    return check(
        status=VERIFIED,
        passed=True,
        source="jupiter",
        evidence={
            "outAmount": out_amount,
            "priceImpactPct": quote.get("priceImpactPct"),
            "route_hops": len(route),
        },
    )


def inspect_volume(volume_60m: object, *, source: str) -> dict[str, Any]:
    amount = _decimal(volume_60m)
    if amount is None:
        return unverified(source, "No verified 60-minute volume observation is available.")
    return check(
        status=VERIFIED,
        passed=True,
        source=source,
        evidence={"volume_60m_usd": str(amount)},
    )


def developer_history_from_providers(
    *,
    creator: str,
    signature_sample: int,
    prior_launches: int,
    rug: dict[str, Any] | None,
    goplus: dict[str, Any] | None,
    jupiter_row: dict[str, Any] | None,
) -> dict[str, Any]:
    """Verify developer history only when a security provider returned a report."""
    if rug is None:
        return unverified(
            "mcie",
            "Developer wallet was identified, but RugCheck historical activity was unavailable.",
            evidence={
                "creator": creator,
                "signature_sample": signature_sample,
                "goplus_present": goplus is not None,
            },
        )
    reasons: list[str] = []
    malicious = False
    if isinstance(rug, dict):
        if rug.get("rugged") is True:
            malicious = True
            reasons.append("RugCheck marked the token as rugged.")
        raw_risks = rug.get("risks")
        risks = raw_risks if isinstance(raw_risks, list) else []
        for risk in risks:
            if not isinstance(risk, dict):
                continue
            name = str(risk.get("name") or "").lower()
            level = str(risk.get("level") or "").lower()
            if level in {"danger", "critical", "warn"} and (
                "rug" in name or "creator history" in name
            ):
                malicious = True
                reasons.append(str(risk.get("name") or "creator risk"))
    return check(
        status=VERIFIED,
        passed=not malicious,
        source="solana-rpc+rugcheck" if rug is not None else "solana-rpc+goplus",
        evidence={
            "creator": creator,
            "signature_sample": signature_sample,
            "prior_launches_observed": prior_launches,
            "rugcheck_rugged": rug.get("rugged") if isinstance(rug, dict) else None,
            "rugcheck_risks": rug.get("risks") if isinstance(rug, dict) else None,
            "goplus_present": goplus is not None,
            "jupiter_dev_mints": (jupiter_row or {}).get("audit", {}).get("devMints")
            if isinstance((jupiter_row or {}).get("audit"), dict)
            else None,
        },
        reason=None if not malicious else "; ".join(reasons) or "Developer history failed.",
    )
