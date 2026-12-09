# Task 24: Staff sign-in with CiDi - BUILT WITH A FAKE CIDI

Built on 2026-12-08 with task 22, on the same port and the same fake (`docs/tasks/22-cidi-resident-identity.md`
says what the real one needs).

## What was built

- **Linking:** a member links their CiDi account from *Mi cuenta*: they give their password, go to CiDi and come
  back. Nobody types a CUIL, neither the person nor an administrator, so an account can only be tied to a
  CiDi account its owner proved to have. The account keeps a fingerprint of the CUIL (`users.cidi_fingerprint`),
  unique, and not the CUIL. It can be unlinked, which closes what CiDi had opened.
- **Signing in:** "Ingresar con CiDi" on the sign-in page, when some municipality allows it. Nothing is created. An
  unknown CUIL and an account turned off get the same answer.
- **Where it reaches:** only municipalities that use CiDi and let their team in (*Configuración > CiDi*, off at first, with
  an approved adhesion), looked at on every request. It never operates the platform.
- **Level:** administrators need level 2. It is checked when signing in and on every request (`access.needs_level`),
  so somebody who becomes an administrator meanwhile is asked for it at once. With level 1 they still work where
  they are not administrators.
- The password keeps working.

The rest of this document is the brief as it was written.


Priority: **low**.
Read first: `docs/tasks/01-email-accounts-and-notifications.md`, the "Single sign-on" part of
`CLAUDE.md` (`platform/sso.py`, `sso_router.py`), `docs/cidi/reference.md` and
`docs/cidi/questions-for-province.md` (questions 6 to 9). **Never invent CiDi's endpoints.**

## Task description

Municipal staff sign in with a password they choose through an emailed link, or with single sign-on
by OpenID Connect where the municipality allows it (task 01). Staff of a provincial town already have
a CiDi account. This task lets them use it to sign in, so a municipality does not manage one more
password, and lets it ask for a higher level for sensitive roles.

1. **A second provider.** If CiDi speaks OpenID Connect, it is another configuration of the existing
   SSO (`GOBERNAR360_OIDC_*` per provider). If it speaks something else (for example SAML), add the
   adapter next to `platform/sso.py` with the same rules.
2. **Same rules as the existing SSO.** Only an existing, active account with a provider-verified
   identity is signed in: **nothing is created**. The match is by CUIL (the account must hold it)
   rather than by email. An unknown CUIL gets the same answer as a disabled account.
3. **Level.** A municipality administrator must come in with level 2 (identity verified by the
   province); other members with level 1 or higher. The level is checked on the server on every
   request that depends on it, not only at sign-in.
4. **Per municipality.** The municipality turns it on or off (`sso_enabled`, or a sibling setting per
   provider); off by default.

## Design notes (decisions already taken)

- **An `sso` session never passes `require_operator`** (existing rule) and reaches only the
  municipalities that allow it (`access.reachable`, checked in `get_context` on every request). The
  CiDi session records its own `auth_method` so the check can tell providers apart.
- **CUIL on the account:** `platform/people.py` already validates CUIL (11 digits with check digit,
  unique per municipality, personal data only where the DNI already is). Staff accounts need the
  field; decide whether it lives on `users` or on the person linked to the member, in a way that does
  not expose it in `/api/members`.
- **Tests use the fake provider** (`tests/fake_oidc.py` is the model); the real one waits for the
  province.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`, API and web
app running.

Automated, all must pass:

- `cd backend && uv run pytest` — includes tests for: a member whose account holds the CUIL signs in
  with the fake provider; an unknown CUIL creates nothing and gets the same response as an inactive
  account; an `sso` session cannot reach the operator routes; a municipality with the setting off
  refuses it; an administrator at level 1 is refused with a message about the level, and at level 2 is
  accepted; the CUIL never appears in a response of `/api/members` or in the audit log; a session of
  municipality A cannot reach B.
- `cd backend && uv run ruff check . && uv run lint-imports`, coverage ≥ 95 % per file.
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e` — includes the
  e2e spec that signs in through the fake provider.

By hand (needs the province's test environment): sign in with a level-1 and a level-2 account and see
the rule for administrators.

Pass: every command is green.

## Other notes

- **Blocked by:** questions 6 to 9 (protocol, what the application receives, how to ask for a minimum
  level, test accounts). Build the fake first.
- Out of scope: creating accounts from CiDi, resident sign-in (task 22), signing (task 23), removing
  password sign-in.
