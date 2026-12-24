# API authentication

## Login

```bash
curl -sS -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"owner@localhost","password":"YOUR_OWNER_PASSWORD"}'
```

A successful response contains `access_token`, `token_type=bearer`, and `roles`. Invalid credentials return 401.

## Authenticated requests

```bash
curl -sS http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer $TOKEN"
```

Missing or invalid tokens return 401. Insufficient permission returns 403.

## Roles

See [`docs/architecture/SECURITY_ARCHITECTURE.md`](../architecture/SECURITY_ARCHITECTURE.md). Owner is the only role with `risk:override`. Agents cannot sign or broadcast.

## MFA

Live activation and some security operations require a current TOTP code after enrollment through `/api/v1/security/mfa/enroll` and `/api/v1/security/mfa/confirm`. Replayed MFA codes return 409.

## Local bootstrap

Compose creates `MTIP_BOOTSTRAP_OWNER_EMAIL` / `MTIP_BOOTSTRAP_OWNER_PASSWORD` on startup. Replace the example password before shared use. Tests use `dev-only-owner-password`.
