from __future__ import annotations

from mtip.security.audit import GENESIS_HASH, compute_event_hash, sha256_hex


def test_audit_hash_chain_is_deterministic() -> None:
    payload_hash = sha256_hex('{"ok":true}')
    first = compute_event_hash(
        prev_hash=GENESIS_HASH,
        occurred_at="2026-12-24T00:00:00+00:00",
        actor="system",
        action="identity.owner_bootstrapped",
        resource_type="user",
        resource_id="abc",
        payload_hash=payload_hash,
    )
    second = compute_event_hash(
        prev_hash=first,
        occurred_at="2026-12-24T00:00:01+00:00",
        actor="owner@localhost",
        action="auth.login_succeeded",
        resource_type="user",
        resource_id="abc",
        payload_hash=payload_hash,
    )
    assert first != second
    assert len(first) == 64
    replay = compute_event_hash(
        prev_hash=GENESIS_HASH,
        occurred_at="2026-12-24T00:00:00+00:00",
        actor="system",
        action="identity.owner_bootstrapped",
        resource_type="user",
        resource_id="abc",
        payload_hash=payload_hash,
    )
    assert replay == first
