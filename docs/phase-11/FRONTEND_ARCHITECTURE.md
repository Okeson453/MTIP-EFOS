# Frontend architecture

## Stack

- Next.js 15 App Router
- React 19
- Tailwind CSS with the existing dark token set in `frontend/src/app/globals.css`
- Server Components fetch backend APIs through `frontend/src/lib/server-fetch.ts`
- Client components use `frontend/src/lib/client-api.ts`

## Shell

`AppShell` owns navigation, chain filter, command palette, emergency modal, live-gate modal, and dashboard WebSocket status. Dashboard and alert sockets authenticate with the `mtip.<token>` subprotocol and reconnect after a close.

## Session

Browser login posts to `/api/session/login`. That route calls the backend login API and sets `mtip_session` on the terminal origin. Middleware requires that cookie except for `/login` and `/api/session`. Server fetches forward the cookie as a bearer token. The access token also stays in `sessionStorage` for client API calls.

## Data rule

Pages render backend fields. Missing values stay `unavailable`, `insufficient_sample`, or the backend empty reason. The frontend does not recompute portfolio accounting.
