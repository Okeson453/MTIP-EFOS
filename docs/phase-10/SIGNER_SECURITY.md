# Signer security

The isolated signer is the only process that loads trading keys. The API, agents, and frontend never receive private keys or seed phrases.

## Isolation

- Keys are read from the signer environment by `EnvKeyStore`.
- Signer HTTP requires `X-MTIP-Signer-Token`.
- Payloads containing key-material field names are rejected.
- The signer records a signature and does not broadcast.
- Paper mode returns `paper_mode_does_not_sign_chain_transactions`.

## Authorization binding

Before signing, the signer checks:

- operational mode and purpose
- issued, unexpired, unconsumed RME authorization
- proposal, chain, wallet, key reference, side, and notional
- payload hash
- idempotency key and nonce
- active key purpose and loaded public address
- simulation success
- decoded transaction intent

Authorization tokens issued after Phase 10 are stored as HMAC digests with encrypted ciphertext. The plaintext token is revealed only to the execution path that must present it to the signer.

## Key lifecycle

Public key references live in `signing_key_refs`. Status `active` is required. Owner endpoints can revoke a reference:

- `POST /api/v1/security/signing-keys/revoke`
- `POST /api/v1/security/signing-keys/rotate`

Rotation revokes the current reference. The replacement secret is installed in the signer environment out of band. The API response sets `private_material_returned` to false.

## Audit

Every sign attempt writes a signing attempt and an audit event with proposal, authorization, key reference, payload hash, simulation result, and status. Rejected requests also raise a security alert with an event ID. Alert evidence redacts token and secret fields.

## Residual limits

The signer trusts its simulation RPC. A compromised signer host remains a critical operational risk. Production rejects weak development signer tokens.
