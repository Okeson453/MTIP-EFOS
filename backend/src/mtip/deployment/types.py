"""Deployment constants. Live broadcast stays fail-closed until owner activation."""

from __future__ import annotations

ACTIVATION_CONFIRMATION = "ACTIVATE LIVE TRADING"
HEARTBEAT_KEY = "mtip:deployment:heartbeat"
DLQ_REDIS_KEY = "mtip:dlq"
DEPLOYMENT_NOTE = (
    "Paper mode is the safe default. Live broadcast stays blocked until the owner "
    "completes MFA, wallet authorization, and the readiness gate. Private keys are "
    "never returned. Withdrawals and treasury signing stay restricted."
)
