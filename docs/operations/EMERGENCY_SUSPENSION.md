# Emergency suspension

## Trigger

Owner posts `POST /api/v1/rme/emergency` with a reason. If MFA is enrolled, include the current TOTP code.

## Effects

- Mode becomes `emergency_suspension`
- New paper entries return `emergency_suspension_blocks_new_entries`
- Broadcast reasons include `emergency_suspension_blocks_broadcast`
- Eligible pending orders cancel
- Open positions follow `hold` or `flatten`
- AAL raises an emergency alert
- Audit events record the transition

## Reset

After containment, owner posts `POST /api/v1/rme/emergency/reset`. The platform returns to paper unless live readiness still passes. Reset does not invent fills or restore a live book that never existed.

## Verification

Confirm mode through `GET /api/v1/rme/mode` and audit integrity through `GET /api/v1/aal/audit/verify`.
