"""AAL constants. Missing Telegram credentials stay unconfigured."""

from __future__ import annotations

CATEGORIES: tuple[str, ...] = (
    "security",
    "trading",
    "agent",
    "risk",
    "transaction",
    "system",
)
SEVERITIES: tuple[str, ...] = ("info", "warning", "critical")
OPEN_STATUSES: tuple[str, ...] = ("pending", "delivered", "failed", "acknowledged")
ALERT_STATUSES: tuple[str, ...] = (*OPEN_STATUSES, "resolved")
REPORT_KINDS: tuple[str, ...] = ("daily_performance", "weekly_strategy")
HEARTBEAT_KEY = "mtip:aal:heartbeat"
HEALTH_KEY = "mtip:aal:health"
AAL_NOTE = (
    "Alerts are raised from persisted MCIE, MAE, RME, MLE, TAE, and signer ledgers. "
    "Telegram stays unconfigured until TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set. "
    "Sent receipts are recorded only after the provider returns a message id. "
    "Daily and weekly reports keep live, paper, shadow, and simulated books separate "
    "and never fabricate PnL."
)
WORKER_HEARTBEATS: tuple[tuple[str, str], ...] = (
    ("ingestion", "mtip:ingestion:heartbeat"),
    ("pumpfun", "mtip:pumpfun:heartbeat"),
    ("specialists", "mtip:specialists:heartbeat"),
    ("copytrade", "mtip:copytrade:heartbeat"),
    ("profit", "mtip:profit:heartbeat"),
    ("momentum", "mtip:momentum:heartbeat"),
    ("predict", "mtip:predict:heartbeat"),
    ("tournament", "mtip:tournament:heartbeat"),
    ("mcie", "mtip:mcie:heartbeat"),
    ("htis", "mtip:htis:heartbeat"),
    ("wie", "mtip:wie:heartbeat"),
    ("mse", "mtip:mse:heartbeat"),
    ("mae", "mtip:mae:heartbeat"),
    ("rme", "mtip:rme:heartbeat"),
    ("hre", "mtip:hre:heartbeat"),
    ("mle", "mtip:mle:heartbeat"),
    ("tae", "mtip:tae:heartbeat"),
    ("aal", HEARTBEAT_KEY),
    ("signer", "mtip:signer:heartbeat"),
    ("deployment", "mtip:deployment:heartbeat"),
)
