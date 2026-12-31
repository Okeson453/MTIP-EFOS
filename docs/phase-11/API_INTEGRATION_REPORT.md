# API integration report

## Contracts used

- `GET /api/v1/dashboard/status` and `WS /api/v1/dashboard/ws`
- `GET /api/v1/capital/status`
- `GET /api/v1/tae/performance?book=paper`
- `GET /api/v1/rme/exposure`
- `GET /api/v1/mse/strategies`
- `GET /api/v1/mle/positions`
- `GET /api/v1/profit/status`
- `GET /api/v1/momentum/status`
- `GET /api/v1/copytrade/status`
- `POST /api/v1/copytrade/config`
- `GET /ready`
- `POST /api/v1/auth/login` through `/api/session/login`

## Observed values

On the verified paper book, overview equity was `1050`, available capital `1025`, protected reserve `25`, and reserved capital `0`. Those figures came from the capital API. Win rate and max drawdown were `insufficient_sample`. Live PnL was `insufficient_sample`.

## Authorization

Copy-mode changes require a signed-in session. The backend still enforces `config:write`. A 403 is shown as a permission state. Hiding a button is not treated as authorization.

## Real time

After the API was running current code, the dashboard socket connected with the subprotocol and the shell showed `WS CONNECTED`. A stale banner appears if no snapshot arrives for 30 seconds.
