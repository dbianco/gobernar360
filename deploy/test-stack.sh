#!/usr/bin/env bash
# Builds the images, starts an installation on this machine and tries it: that it refuses the
# passwords of the example, its screens through HTTPS, a backup restored after losing the database,
# and an upgrade. It needs Docker, Node and the ports 80 and 443. It ends with 0 only if all is well.
#
# It never touches a real installation: it has a project name, and so volumes, of its own, and
# deletes them at the end. KEEP=1 leaves it running to look at it.
set -euo pipefail

cd "$(dirname "$0")/.."
WORK=$(mktemp -d)
ENV_FILE=$WORK/env
compose() { docker compose -p gobernar360-test --env-file "$ENV_FILE" -f docker-compose.prod.yml "$@"; }
say() { printf '\n== %s\n' "$*"; }
fail() { printf '\nFAILED: %s\n' "$*" >&2; exit 1; }

finish() {
    local status=$?
    if [ $status -ne 0 ]; then compose ps -a || true; compose logs --tail=60 || true; fi
    if [ "${KEEP:-}" != 1 ]; then compose down -v --remove-orphans >/dev/null 2>&1 || true; fi
    rm -rf "$WORK"
    exit $status
}
trap finish EXIT

sql() { compose exec -T db psql -U gobernar360 -At "$@"; }
# People, what the triggers wrote, the rules of isolation and the log.
counts() {
    sql gobernar360 -c "SELECT (SELECT count(*) FROM people), (SELECT count(*) FROM record_zones),
        (SELECT count(*) FROM pg_policies), (SELECT count(*) FROM audit_log)"
}
wait_ready() {
    for _ in $(seq 60); do
        if curl -fsSk https://localhost/api/health/ready >/dev/null 2>&1; then return; fi
        sleep 2
    done
    fail "the installation is not ready after two minutes"
}
browser() {
    (cd frontend && STACK_URL=https://localhost npx playwright test -c playwright.stack.config.ts "$@")
}

say "The example is refused as it is"
cp deploy/.env.example "$ENV_FILE"
compose build
if compose up -d 2>"$WORK/refused"; then fail "it started with the passwords of the example"; fi
compose logs check | grep -q GOBERNAR360_ADMIN_DATABASE_URL || fail "it does not say what is wrong"
[ -z "$(compose ps -q db)" ] || [ "$(docker inspect -f '{{.State.Running}}' "$(compose ps -aq db)")" = false ] \
    || fail "the database was created with the password of the example"
compose down -v --remove-orphans

say "With its own passwords, it starts"
key() { openssl rand -base64 32 | tr '+/' '-_'; }
for name in DB_OWNER_PASSWORD DB_APP_PASSWORD DB_PUBLIC_PASSWORD; do
    sed -i.bak "s|^$name=.*|$name=$(openssl rand -hex 24)|" "$ENV_FILE"
done
for name in GOBERNAR360_SECRETS_KEY GOBERNAR360_BACKUP_KEY; do
    sed -i.bak "s|^$name=.*|$name=$(key)|" "$ENV_FILE"
done
compose up -d
wait_ready

say "Nobody is root, and the API sees no municipality by itself"
for service in api work backup web; do
    [ "$(compose exec -T "$service" id -u)" != 0 ] || fail "$service runs as root"
done
# As the owner: the demo is data of several municipalities.
compose run --rm -T migrate seed-demo
compose run --rm -T migrate snapshot-indicators
[ "$(sql gobernar360 -c 'SELECT count(*) FROM people')" -gt 0 ] || fail "the demo was not loaded"
[ "$(sql gobernar360 -c 'SET ROLE gobernar360_app' -c 'SELECT count(*) FROM people' | tail -1)" = 0 ] \
    || fail "the API role reads people without a municipality"

say "Its screens, through HTTPS"
browser

say "A backup, the loss of the database and its restore"
compose exec -T backup gobernar360 backup
before=$(counts)
compose stop api work backup web
compose rm -fsv db
docker volume rm gobernar360-test_db-data
compose up -d --wait db
compose run --rm -T backup restore latest --yes
compose up -d
wait_ready
after=$(counts)
[ "$before" = "$after" ] || fail "before there was $before and now there is $after"
browser -g session

say "An upgrade from the previous migration"
compose stop api work backup
compose run --rm -T --entrypoint alembic migrate downgrade -1
compose up -d --force-recreate migrate api work backup
wait_ready
[ "$after" = "$(counts)" ] || fail "the upgrade lost something"
browser -g session

say "All is well"
