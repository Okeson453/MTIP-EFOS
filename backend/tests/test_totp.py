from __future__ import annotations

from mtip.security.totp import matching_counter, totp_code


def test_totp_matches_current_window() -> None:
    secret = "JBSWY3DPEHPK3PXP"
    now = 1_700_000_000
    code = totp_code(secret, for_time=now)
    assert matching_counter(secret, code, for_time=now) == now // 30
    assert matching_counter(secret, "000000", for_time=now) is None
