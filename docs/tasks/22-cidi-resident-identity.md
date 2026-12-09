# Task 22: Verified resident identity with CiDi (levels 1 and 2) - BUILT WITH A FAKE CIDI

Built on 2026-12-08 against a CiDi of our own (migration 0043). **No real CiDi account can sign in yet**: that
needs the Province's technical specification and one adapter more (below).

## What was built

- **The way to CiDi** is a port, `cidi.ports.IdentityPort`: an address to send the browser to, and who it says
  somebody is from what the browser comes back with. That is all that is assumed of CiDi's protocol.
- **The fake** (`cidi/fake_identity.py`) is a page of ours, "CiDi simulado", where whoever tries the platform
  chooses who to be and with which level. Production refuses to start with it.
- **Each municipality uses CiDi or not**, with a switch in its own tab, *Configuración > CiDi* (asked for by the
  project's owner; `cidi_enabled`, off at first). The tab has everything about CiDi: the adhesion and connection
  and how residents are told things (task 19), and who may sign in. Off, none of it works: notices go by email,
  those waiting for CiDi are emailed, and whoever signed in with it is out. What was chosen is kept.
- **Residents sign in** at `/p/<municipality>/cidi`, linked from the public page and from the complaint form, when the
  municipality also lets them (off at first; it asks for an approved adhesion).
- **Their complaints take their name** (asked for by the project's owner). With level 2 the complaint form says "Enviar
  a nombre de ...", ticked; unticked, it goes as anybody's. The name is the one CiDi gives, put by the server, and
  employees read that CiDi verified it. With level 1 it is not taken. Nobody has to sign in to complain, and the
  name is forgotten with the rest of the contact (task 14).
- **A resident is not a member** (`platform/residents.py`): another table (`resident_sessions`, with row-level
  security), another cookie, sent only to `/api/resident/<municipality>`, and two hours. A test calls every
  staff route with it.
- **A person is a fingerprint** of their CUIL (HMAC with the installation's key), different in each municipality.
  The CUIL is not kept, and a test looks for it in every table. The name is in the session while it lasts (2 hours;
  `purge-resident-sessions` deletes them every ten minutes) and only with level 2. The fingerprint is `resident.person`:
  a feature puts a unique index on it to take one answer from each person.
- **Levels** are asked for by the route (`Resident`, `VerifiedResident`) and checked on every request with what CiDi
  said, kept on the server.

## Decided on the way

- A staff route answers a resident **401 and not 403**: it does not know them, which is stronger than knowing and
  refusing them.
- A plain salted hash was not enough: there are so few CUIL that whoever reads the database could try them all. So
  it takes `GOBERNAR360_SECRETS_KEY`, and without it nobody can sign in. **With another key everybody is somebody
  else**: change it only knowing that.
- The brief left the features out. Complaints were added at once; surveys still take answers of nobody.
- A feature for residents who signed in is a `resident_router` of its dashboard, at `/api/resident/<municipality>/<key>`.

## What the real one needs

The answers to questions 6 to 9 of `docs/cidi/questions-for-province.md`. Then a class with the two methods of
`IdentityPort`, set as `cidi.live_identity` (given the municipality's connection if each has its own), and
`GOBERNAR360_CIDI_MODE=live`. Nothing else should change. If the Province says that an adhesion for notices does not
cover signing in, `cidi.sign_in.check_ready` is where that is asked.

The rest of this document is the brief as it was written.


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
