# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 1.0.x (Phase 15) | Yes |

## Reporting a vulnerability

Do not open a public GitHub issue for security reports.

Use GitHub private vulnerability reporting on [Okeson453/mtip-trading-intelligence-platform](https://github.com/Okeson453/mtip-trading-intelligence-platform) when it is enabled. If that channel is unavailable, contact the repository owner through GitHub and include:

- Affected component and version
- Reproduction steps that do not require publishing secrets
- Impact assessment
- Any suggested mitigation

You should receive an acknowledgement after the report is reviewed. Please give maintainers a reasonable window to investigate before any public disclosure.

## Security boundaries in this repository

- Paper mode is the safe default. Live broadcast stays fail-closed until owner MFA, readiness, `MTIP_LIVE_TRADING_ENABLED=true`, and a ready isolated signer are all present.
- Private keys and seed phrases must live only in the isolated signer process. They must never be placed in API, agent, Grok, dashboard, or committed environment files.
- Agents cannot sign transactions, cannot read raw private keys, and cannot withdraw treasury funds.
- Missing prices, fills, security checks, scores, PnL, signatures, and Telegram receipts stay unavailable. They are never fabricated.
- `.env.example` and `.env.production.example` contain placeholders only.

## Dependency advisories

Dependency scans run in CI. Findings with a non-breaking fix fail the scan. Unfixed upstream advisories are reported honestly and are not described as resolved. Runtime JSON encoding uses `meteorjson`, the maintained compatible replacement for unpatched `orjson` 3.13.0. Next.js 15 keeps a patched `postcss` through an npm override rather than a Next.js major upgrade.

## Out of scope for public reports

Requests for exploit proof-of-concept against third-party chains, wallets, or production systems you do not own are out of scope.
