# Risk governance

RME is deterministic and independent of agents.

## Default limits

| Limit | Default |
|---|---|
| Max position | 10% |
| Initial stop | -8% |
| Trailing activation | +15% |
| Trailing stop | 8% |
| Max daily loss | 5% |
| Max drawdown | 15% |
| Max slippage | 150 bps |
| Max concurrent positions | 5 |
| Min liquidity | 40000 USD |
| Max chain exposure | 40% |
| Max cluster exposure | 20% |
| Max strategy exposure | 30% |
| Authorization TTL | 300 seconds |

## Decisions

RME returns `approve`, `reject`, or `suspend` for pre-trade, during-trade, and post-trade phases. Agents can recommend risk. They cannot override RME.

## Modes

`paper`, `live`, `emergency_suspension`. Live mode requires owner activation. Emergency suspension blocks new entries and broadcasts. Reset returns to paper unless live readiness still passes.

## APIs

`/api/v1/rme/status`, `/config`, `/exposure`, `/assessments`, `/stops`, `/trailing`, `/mode`, `/emergency`, `/signer`, `/authorizations`.

Unauthenticated authorization reads return 401. Execute without a live gate returns 409 and creates no live order.
