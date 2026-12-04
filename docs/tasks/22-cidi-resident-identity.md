# Task 22: Verified resident identity with CiDi (levels 1 and 2)

Priority: **medium** (unlocks 13 surveys, 14 service requests and 18 participatory voting).
Read first: `docs/cidi/README.md` and `docs/cidi/reference.md` (§2 levels), `docs/cidi/questions-for-province.md`
(questions 6 to 9), and the "Access", "Single sign-on" and "Notices to residents" sections of `CLAUDE.md`.
**CiDi has no public technical specification: never invent its endpoints.** Build against a fake
provider first, as task 19 does, so the real connection is only a new adapter.

## Task description

Every resident-facing feature proposed so far (an intake form, a survey, a vote) needs to know that the
person answering is one person and, sometimes, who they say they are. Asking for a DNI typed by hand
proves nothing; asking for an account per municipality is too heavy. CiDi is the province's identity
service, so a resident can sign in with it. This task adds the **resident session**: a way to sign in
with CiDi that belongs to no municipality and reaches only public resident routes.

1. **Resident sign-in.** A resident signs in with CiDi from a public page of the municipality (the
   municipality is chosen by the page's address, not by the person). The platform receives the CUIL,
   the name and the level the provider reports (1 email, 2 identity verified by the province).
2. **Resident identity is a hash.** The person is stored as a hash of the CUIL, salted per
   municipality (the same CUIL gives the same hash inside one municipality, so a duplicate vote or
   answer is refused, and a different one in another). Neither the CUIL, the secret question, any
   document nor the photo is kept; the name is kept only if a feature needs it and says so.
3. **Level is checked on the server on every request**, never trusted from the client. A route asks for
   a minimum level (`Resident(level=2)`); a level 1 session is refused with a clear message that says
   what to do.
4. **A resident session is not a member.** It carries no membership, no role and no dashboard grant: it
   can call only routes declared for residents, and never a staff route, the operator routes or
   `/api/members`. The reverse also holds: a staff session is not a resident.

## Design notes (decisions already taken)

- **Reuse the session model of task 01 (`g360_session`)**, with a new `auth_method` value for
  residents and no user row. Add a `resident_sessions` kind (or a nullable `user_id`) in the way
  that touches the least of `platform.access.get_context`; whichever is chosen, `get_context` must
  fail closed for a resident session (a test proves it on every existing router, by listing the
  routes).
- **Resident routes are declared, not implied**: a `Resident` dependency in `platform/access.py`,
  and a test that fails when a route under `/api/resident/...` does not use it.
- **Anti-abuse belongs to the features** (one answer per person is enforced where the answer is
  stored, by a unique index on `(event_key, person_hash)`, as `notices` does with `(event_key,
  person_id, channel)`); this task only provides the stable hash.
- **No account is created.** Signing in never writes a row in `users`.
- **Tenant isolation:** the hash table (if any) is a tenant table with RLS; a resident of
  municipality A is nobody in B.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`, API and web
app running; the fake provider is the one the e2e suite uses (like `tests/fake_oidc.py`).

Automated, all must pass:

- `cd backend && uv run pytest` — includes tests for: a sign-in with the fake provider creates a
  resident session that is **not** a member of any municipality; it reaches a resident test route and
  gets 403 on every staff route (a test walks the application's routes); the same CUIL gives the same
  hash in one municipality and a different one in another; the CUIL is not stored anywhere (a test
  searches the tables and the audit log for it); level 1 is refused where level 2 is required, on the
  server, even if the client claims otherwise; a staff session cannot call a resident route; a
  suspended municipality refuses resident sign-in; every error uses the standard envelope.
- `cd backend && uv run ruff check . && uv run lint-imports`, coverage ≥ 95 % per file.
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e` — includes a
  spec that signs in as a resident with the fake provider and reaches a resident-only page.

By hand: none until the province's specification arrives. Then, with a test account of each level,
sign in and check that level 1 cannot reach a level-2 route.

Pass: every command is green.

## Other notes

- **Blocked by:** questions 6 to 9 of `docs/cidi/questions-for-province.md` (protocol, what the
  application receives, how to ask for a minimum level, test environment). Build the fake first.
- Out of scope: the features that use it (13, 14, 18), signing documents (task 23), staff sign-in
  (task 24), representation of a company or a third person ("Mis Representados").
- Personal data: the CUIL is personal data; the platform's rule is to store it only where the DNI
  already is (people registry). Residents here are stored as hashes precisely to stay out of it.
