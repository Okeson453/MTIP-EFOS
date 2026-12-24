# Contributing to MTIP

Thank you for contributing. This repository is a modular monolith: FastAPI backend, Next.js terminal, and Docker Compose services. Keep changes fail-closed. Do not fabricate market data, fills, PnL, security verdicts, or live execution.

## Code of conduct

Participation is governed by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Development setup

1. Copy `.env.example` to `.env` and replace every `CHANGE_ME` value.
2. Start the stack with `make docker-up` or follow [README.md](README.md).
3. Install local toolchains with `make backend-install` and `make frontend-install` when working outside Docker.

## Branch and release conventions

- `main` is the integration branch.
- Use short-lived branches named `feat/<topic>`, `fix/<topic>`, `docs/<topic>`, or `chore/<topic>`.
- Do not rewrite published history on `main`.
- Releases are tagged `vMAJOR.MINOR.PATCH`. The current platform version is `1.0.0`.

## Conventional Commits

Commit messages must follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(optional-scope): <imperative summary>
```

Allowed types: `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `perf`, `ci`, `build`.

Examples:

```
feat(hre): persist leftover paper inventory from the filled ledger
fix(tae): keep remaining buy fees after a partial sell
docs(repo): add chain adapter maturity notes
chore(repo): standardize repository structure, documentation and engineering hygiene
```

## Pull requests

- Keep the change focused.
- Update documentation when behavior, endpoints, or environment variables change.
- Run `make lint`, `make typecheck`, and `make test` before requesting review.
- Describe honest maturity. Do not mark blocked, partial, reachability-only, or unconfigured capabilities as production ready.
- Fill in `.github/PULL_REQUEST_TEMPLATE.md`.

## Testing

See [docs/testing/TESTING_GUIDE.md](docs/testing/TESTING_GUIDE.md). Tests must not require live signing keys or funded wallets. Live provider tests run only when `MTIP_LIVE_PROVIDER_TESTS=1`.

## Security

Report vulnerabilities through [SECURITY.md](SECURITY.md), not public issues.
