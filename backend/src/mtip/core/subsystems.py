"""Canonical subsystem registry for the ten MTIP engines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

PhaseStatus = Literal["foundation", "pending", "active"]


@dataclass(frozen=True, slots=True)
class Subsystem:
    code: str
    name: str
    phase: int
    status: PhaseStatus
    description: str


SUBSYSTEMS: tuple[Subsystem, ...] = (
    Subsystem(
        "MCIE",
        "Meme Coin Intelligence Engine",
        3,
        "active",
        "Token discovery, launch monitoring, and security intelligence.",
    ),
    Subsystem(
        "HTIS",
        "Human Trader Intelligence System",
        4,
        "pending",
        "Profitable-trader identification and historical wallet reconstruction.",
    ),
    Subsystem(
        "WIE",
        "Wallet Intelligence Engine",
        5,
        "pending",
        "Wallet clustering, relationship graphs, and behavioral fingerprints.",
    ),
    Subsystem(
        "MSE",
        "Market & Strategy Engine",
        6,
        "pending",
        "Smart-money, independent, and hybrid quantitative strategies.",
    ),
    Subsystem(
        "MAE",
        "Multi-Agent Autonomous Execution System",
        7,
        "pending",
        "Six-agent orchestration: Scout, Filter, Analyst, Risk, Executor, Logger.",
    ),
    Subsystem(
        "RME",
        "Risk Management Engine",
        8,
        "pending",
        "Deterministic portfolio, position, and emergency-shutdown controls.",
    ),
    Subsystem(
        "HRE",
        "Historical Replay & Backtesting Engine",
        9,
        "pending",
        "Historical replay, backtesting, walk-forward, and shadow portfolios.",
    ),
    Subsystem(
        "MLE",
        "Multi-Chain Liquidity & Execution Engine",
        10,
        "pending",
        "Chain adapters, routing, simulation, signing isolation, and confirmation.",
    ),
    Subsystem(
        "TAE",
        "Trading Analytics Engine",
        11,
        "pending",
        "Deterministic PnL, exposure, and strategy performance accounting.",
    ),
    Subsystem(
        "AAL",
        "Alerts, Audit & Logging Layer",
        12,
        "foundation",
        "Audit trail foundations are present; notification channels land in Phase 12.",
    ),
)

AGENT_HANDOFF: tuple[str, ...] = (
    "scout",
    "filter",
    "analyst",
    "risk",
    "executor",
    "logger",
)
