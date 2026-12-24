from __future__ import annotations

from typing import Any

from mtip.events.envelope import EventEnvelope
from mtip.wie.cluster import connected_components
from mtip.wie.funding import common_funding_edges, funding_hops, multi_hop_paths
from mtip.wie.graph import build_graph
from mtip.wie.parse import parse_transaction_evidence
from mtip.wie.reputation import score_reputation
from mtip.wie.types import claim_identity, meets_min_strength

WALLET_A = "WalletA111111111111111111111111111111111"
WALLET_B = "WalletB111111111111111111111111111111111"
WALLET_C = "WalletC111111111111111111111111111111111"
WALLET_D = "WalletD111111111111111111111111111111111"
MINT_X = "MintXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"
MINT_Y = "MintYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYY"
MINT_Z = "MintZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZZ"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


def _keys(*addresses: str) -> list[dict[str, Any]]:
    return [
        {"pubkey": address, "signer": index == 0, "writable": True, "source": "transaction"}
        for index, address in enumerate(addresses)
    ]


def native_tx(
    source: str,
    destination: str,
    *,
    tx_hash: str,
    slot: int = 10,
    block_time: int = 1_700_000_000,
    lamports: int = 1_000_000,
) -> dict[str, Any]:
    return {
        "slot": slot,
        "blockTime": block_time,
        "transaction": {
            "message": {
                "accountKeys": _keys(source, destination),
                "instructions": [
                    {
                        "program": "system",
                        "parsed": {
                            "type": "transfer",
                            "info": {
                                "source": source,
                                "destination": destination,
                                "lamports": lamports,
                            },
                        },
                    }
                ],
            }
        },
        "meta": {
            "err": None,
            "preTokenBalances": [],
            "postTokenBalances": [],
            "innerInstructions": [],
        },
    }


def acquire_tx(
    wallet: str,
    mint: str,
    *,
    tx_hash: str,
    slot: int,
    block_time: int,
    amount: int = 100,
) -> dict[str, Any]:
    token_account = f"{wallet[:8]}TokenAccount111111111111111111"
    return {
        "slot": slot,
        "blockTime": block_time,
        "transaction": {
            "message": {
                "accountKeys": _keys(wallet, token_account),
                "instructions": [],
            }
        },
        "meta": {
            "err": None,
            "preTokenBalances": [],
            "postTokenBalances": [
                {
                    "accountIndex": 1,
                    "mint": mint,
                    "owner": wallet,
                    "uiTokenAmount": {"amount": str(amount), "decimals": 0},
                }
            ],
            "innerInstructions": [],
        },
    }


def test_truncated_payloads_are_unused() -> None:
    parsed = parse_transaction_evidence({"truncated": True, "keys": ["meta"]})
    assert parsed["parsed"] is False
    assert parsed["transfers"] == []
    graph = build_graph(parsed_transactions=[parsed])
    assert graph["edges"] == []
    assert graph["nodes"] == []


def test_direct_native_funding_is_verified() -> None:
    raw = native_tx(WALLET_A, WALLET_B, tx_hash="sig-fund-ab")
    parsed = parse_transaction_evidence(raw, tx_hash="sig-fund-ab", status="confirmed")
    assert parsed["parsed"] is True
    assert parsed["transfers"][0]["source"] == WALLET_A
    hops = funding_hops([parsed])
    assert len(hops) == 1
    graph = build_graph(parsed_transactions=[parsed])
    funded = [edge for edge in graph["edges"] if edge["relationship_type"] == "funded_by"]
    assert len(funded) == 1
    assert funded[0]["strength"] == "verified"
    assert funded[0]["evidence"]["identity_attribution"] is False
    assert funded[0]["evidence"]["tx_hashes"] == ["sig-fund-ab"]


def test_large_common_funder_does_not_mesh_every_recipient() -> None:
    parsed = []
    recipients = [f"Recv{index:02d}1111111111111111111111111111111"[:44] for index in range(14)]
    for index, recipient in enumerate(recipients):
        parsed.append(
            parse_transaction_evidence(
                native_tx(WALLET_A, recipient, tx_hash=f"sig-bulk-{index}", slot=60 + index),
                tx_hash=f"sig-bulk-{index}",
                status="confirmed",
            )
        )
    graph = build_graph(parsed_transactions=parsed)
    common = [
        edge for edge in graph["edges"] if edge["relationship_type"] == "common_funding_source"
    ]
    funded = [edge for edge in graph["edges"] if edge["relationship_type"] == "funded_by"]
    cohorts = [item for item in graph["clusters"] if item["cluster_type"] == "funding_cohort"]
    assert common == []
    assert len(funded) == 14
    assert cohorts and cohorts[0]["evidence"]["member_count"] == 14


def test_common_funding_source_is_probable() -> None:
    parsed = [
        parse_transaction_evidence(
            native_tx(WALLET_A, WALLET_B, tx_hash="sig-ab"),
            tx_hash="sig-ab",
            status="confirmed",
        ),
        parse_transaction_evidence(
            native_tx(WALLET_A, WALLET_C, tx_hash="sig-ac", slot=11),
            tx_hash="sig-ac",
            status="confirmed",
        ),
    ]
    hops = funding_hops(parsed)
    edges = common_funding_edges(hops)
    assert len(edges) == 1
    assert edges[0]["relationship_type"] == "common_funding_source"
    assert edges[0]["strength"] == "probable"
    assert edges[0]["evidence"]["funder"] == WALLET_A
    graph = build_graph(parsed_transactions=parsed)
    cohorts = [item for item in graph["clusters"] if item["cluster_type"] == "funding_cohort"]
    assert cohorts
    assert set(cohorts[0]["members"]) == {WALLET_B, WALLET_C}


def test_multi_hop_funding_path_is_probable() -> None:
    parsed = [
        parse_transaction_evidence(
            native_tx(WALLET_A, WALLET_B, tx_hash="sig-ab"),
            tx_hash="sig-ab",
            status="confirmed",
        ),
        parse_transaction_evidence(
            native_tx(WALLET_B, WALLET_C, tx_hash="sig-bc", slot=12),
            tx_hash="sig-bc",
            status="confirmed",
        ),
    ]
    paths = multi_hop_paths(funding_hops(parsed))
    hop2 = [path for path in paths if path["source"] == WALLET_A and path["target"] == WALLET_C]
    assert hop2
    assert hop2[0]["hop_count"] == 2
    assert hop2[0]["strength"] == "probable"
    graph = build_graph(parsed_transactions=parsed)
    hop_edges = [edge for edge in graph["edges"] if edge["relationship_type"] == "funded_by_hop"]
    assert hop_edges
    assert hop_edges[0]["strength"] == "probable"


def test_single_co_trade_is_weak_and_repeated_is_probable() -> None:
    first = [
        parse_transaction_evidence(
            acquire_tx(WALLET_B, MINT_X, tx_hash="sig-bx", slot=20, block_time=1_700_000_100),
            tx_hash="sig-bx",
            status="confirmed",
            block_time="1700000100",
        ),
        parse_transaction_evidence(
            acquire_tx(WALLET_C, MINT_X, tx_hash="sig-cx", slot=21, block_time=1_700_000_130),
            tx_hash="sig-cx",
            status="confirmed",
            block_time="1700000130",
        ),
    ]
    graph = build_graph(parsed_transactions=first)
    co_traded = [edge for edge in graph["edges"] if edge["relationship_type"] == "co_traded"]
    assert co_traded
    assert co_traded[0]["strength"] == "weak"

    repeated = [
        *first,
        parse_transaction_evidence(
            acquire_tx(WALLET_B, MINT_Y, tx_hash="sig-by", slot=22, block_time=1_700_000_200),
            tx_hash="sig-by",
            status="confirmed",
            block_time="1700000200",
        ),
        parse_transaction_evidence(
            acquire_tx(WALLET_C, MINT_Y, tx_hash="sig-cy", slot=23, block_time=1_700_000_210),
            tx_hash="sig-cy",
            status="confirmed",
            block_time="1700000210",
        ),
        parse_transaction_evidence(
            acquire_tx(WALLET_B, MINT_Z, tx_hash="sig-bz", slot=24, block_time=1_700_000_300),
            tx_hash="sig-bz",
            status="confirmed",
            block_time="1700000300",
        ),
        parse_transaction_evidence(
            acquire_tx(WALLET_C, MINT_Z, tx_hash="sig-cz", slot=25, block_time=1_700_000_320),
            tx_hash="sig-cz",
            status="confirmed",
            block_time="1700000320",
        ),
    ]
    graph = build_graph(parsed_transactions=repeated)
    co_traded = [edge for edge in graph["edges"] if edge["relationship_type"] == "co_traded"]
    coordinated = [
        edge for edge in graph["edges"] if edge["relationship_type"] == "coordinated_trading"
    ]
    assert co_traded[0]["strength"] == "probable"
    assert coordinated
    assert coordinated[0]["strength"] == "probable"


def test_early_buyer_cluster_and_developer_insider() -> None:
    parsed = [
        parse_transaction_evidence(
            native_tx(WALLET_A, WALLET_B, tx_hash="sig-dev-fund", block_time=1_700_000_000),
            tx_hash="sig-dev-fund",
            status="confirmed",
            block_time="1700000000",
        ),
        parse_transaction_evidence(
            acquire_tx(WALLET_B, MINT_X, tx_hash="sig-early-b", slot=30, block_time=1_700_000_060),
            tx_hash="sig-early-b",
            status="confirmed",
            block_time="1700000060",
        ),
        parse_transaction_evidence(
            acquire_tx(WALLET_C, MINT_X, tx_hash="sig-early-c", slot=31, block_time=1_700_000_090),
            tx_hash="sig-early-c",
            status="confirmed",
            block_time="1700000090",
        ),
    ]
    graph = build_graph(
        parsed_transactions=parsed,
        launches=[
            {
                "mint": MINT_X,
                "deployer": WALLET_A,
                "launched_at": "1700000000",
            }
        ],
    )
    early = [item for item in graph["clusters"] if item["cluster_type"] == "early_buyer"]
    assert early
    assert set(early[0]["members"]) == {WALLET_B, WALLET_C}
    insider = [edge for edge in graph["edges"] if edge["relationship_type"] == "developer_insider"]
    funded = [edge for edge in insider if edge["target"] == WALLET_B or edge["source"] == WALLET_B]
    assert any(edge["strength"] == "verified" for edge in funded)
    roles = {(link["wallet"], link["role"]) for link in graph["token_links"]}
    assert (WALLET_A, "deployer") in roles
    assert (WALLET_B, "early_buyer") in roles


def test_repeated_launch_participation_is_probable() -> None:
    parsed = [
        parse_transaction_evidence(
            acquire_tx(WALLET_B, MINT_X, tx_hash="b1", slot=40, block_time=1_700_000_010),
            tx_hash="b1",
            status="confirmed",
            block_time="1700000010",
        ),
        parse_transaction_evidence(
            acquire_tx(WALLET_C, MINT_X, tx_hash="c1", slot=41, block_time=1_700_000_020),
            tx_hash="c1",
            status="confirmed",
            block_time="1700000020",
        ),
        parse_transaction_evidence(
            acquire_tx(WALLET_B, MINT_Y, tx_hash="b2", slot=42, block_time=1_700_100_010),
            tx_hash="b2",
            status="confirmed",
            block_time="1700100010",
        ),
        parse_transaction_evidence(
            acquire_tx(WALLET_C, MINT_Y, tx_hash="c2", slot=43, block_time=1_700_100_020),
            tx_hash="c2",
            status="confirmed",
            block_time="1700100020",
        ),
    ]
    graph = build_graph(
        parsed_transactions=parsed,
        launches=[
            {"mint": MINT_X, "deployer": WALLET_A, "launched_at": "1700000000"},
            {"mint": MINT_Y, "deployer": WALLET_D, "launched_at": "1700100000"},
        ],
    )
    repeated = [edge for edge in graph["edges"] if edge["relationship_type"] == "repeated_launch"]
    assert repeated
    assert repeated[0]["strength"] == "probable"


def test_confidence_filter_separates_tiers() -> None:
    assert meets_min_strength("verified", "verified") is True
    assert meets_min_strength("probable", "verified") is False
    assert meets_min_strength("weak", "probable") is False
    edges = [
        {"source": WALLET_A, "target": WALLET_B, "strength": "verified"},
        {"source": WALLET_B, "target": WALLET_C, "strength": "weak"},
    ]
    clusters = connected_components(edges, min_strength="probable")
    members = {member for cluster in clusters for member in cluster["members"]}
    assert WALLET_C not in members
    assert WALLET_A in members and WALLET_B in members


def test_identity_attribution_is_never_claimed() -> None:
    identity = claim_identity(WALLET_A)
    assert identity["attributed"] is False
    assert identity["identity_attribution"] is False
    reputation = score_reputation(
        classifications=["smart_money"],
        data_complete=True,
        profitable=True,
        includes_unrealized_only=True,
        realized_pnl_usd="100",
        trade_count=4,
        win_rate="0.8",
    )
    assert reputation["realized_profit_used"] is False
    assert reputation["identity"]["attributed"] is False
    parsed = parse_transaction_evidence(
        native_tx(WALLET_A, WALLET_B, tx_hash="sig-id"),
        tx_hash="sig-id",
        status="confirmed",
    )
    graph = build_graph(parsed_transactions=[parsed])
    assert graph["identity_attribution"] is False
    for edge in graph["edges"]:
        assert edge["evidence"]["identity_claimed"] is False
        assert edge["evidence"]["identity_attribution"] is False
    for cluster in graph["clusters"]:
        assert cluster["evidence"]["identity_attribution"] is False


def test_wie_events_use_mtip_wie_topic() -> None:
    envelope = EventEnvelope(
        event_type="wie.graph.updated",
        idempotency_key="wie-graph-1",
        producer="wie",
        payload={"identity_attribution": False},
    )
    assert envelope.topic("mtip") == "mtip.wie"
    cluster = EventEnvelope(
        event_type="wie.cluster.detected",
        idempotency_key="wie-cluster-1",
        producer="wie",
    )
    assert cluster.topic("mtip") == "mtip.wie"
    relationship = EventEnvelope(
        event_type="wie.relationship.recorded",
        idempotency_key="wie-rel-1",
        producer="wie",
    )
    assert relationship.topic("mtip") == "mtip.wie"


def test_stablecoin_transfer_counts_as_funding() -> None:
    raw = {
        "slot": 50,
        "blockTime": 1_700_000_500,
        "transaction": {
            "message": {
                "accountKeys": _keys(
                    WALLET_A,
                    "SrcToken111111111111111111111111111",
                    WALLET_B,
                    "DstToken111111111111111111111111111",
                ),
                "instructions": [
                    {
                        "program": "spl-token",
                        "parsed": {
                            "type": "transferChecked",
                            "info": {
                                "source": "SrcToken111111111111111111111111111",
                                "destination": "DstToken111111111111111111111111111",
                                "mint": USDC,
                                "authority": WALLET_A,
                                "tokenAmount": {"amount": "2500000", "decimals": 6},
                            },
                        },
                    }
                ],
            }
        },
        "meta": {
            "err": None,
            "preTokenBalances": [
                {
                    "accountIndex": 1,
                    "mint": USDC,
                    "owner": WALLET_A,
                    "uiTokenAmount": {"amount": "2500000", "decimals": 6},
                }
            ],
            "postTokenBalances": [
                {
                    "accountIndex": 3,
                    "mint": USDC,
                    "owner": WALLET_B,
                    "uiTokenAmount": {"amount": "2500000", "decimals": 6},
                }
            ],
            "innerInstructions": [],
        },
    }
    parsed = parse_transaction_evidence(raw, tx_hash="sig-usdc", status="confirmed")
    hops = funding_hops([parsed])
    assert hops
    assert hops[0]["asset"] == USDC
    graph = build_graph(parsed_transactions=[parsed])
    funded = [edge for edge in graph["edges"] if edge["relationship_type"] == "funded_by"]
    assert funded and funded[0]["strength"] == "verified"
