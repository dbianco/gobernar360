"""The files of an installation say the same as the code they run."""

import re

from gobernar360.core.config import PLACEHOLDER, Settings
from gobernar360.platform.geo import backgrounds
from gobernar360.platform.imports.reader import MAX_BYTES
from gobernar360.platform.transparency.router import MAX_DOCUMENT_BYTES
from tests.factories import REPOSITORY

CADDYFILE = (REPOSITORY / "deploy/web/Caddyfile").read_text()
COMPOSE = (REPOSITORY / "docker-compose.prod.yml").read_text()
EXAMPLE = (REPOSITORY / "deploy/.env.example").read_text()


def _map_hosts() -> set[str]:
    offered = backgrounds.offered("any-layer")
    return {
        re.match(r"https://[^/]+", background.url)[0].replace("{s}", "*") for background in offered
    }


def test_the_browser_may_fetch_the_maps_and_nothing_else_from_outside():
    policy = re.search(r'Content-Security-Policy "([^"]+)"', CADDYFILE)[1]
    rules = dict(rule.strip().split(" ", 1) for rule in policy.split(";"))

    # Both: the capture of a map asks for its images again.
    for rule in ("img-src", "connect-src"):
        assert {
            source for source in rules[rule].split() if source.startswith("https://")
        } == _map_hosts()
    assert rules["script-src"] == "'self'"
    assert not any(
        "https:" in rules[rule] for rule in rules if rule not in ("img-src", "connect-src")
    )


def test_the_proxy_lets_the_largest_file_by():
    limit = int(re.search(r"max_size (\d+)MB", CADDYFILE)[1]) * 1000 * 1000

    assert limit > max(MAX_DOCUMENT_BYTES, MAX_BYTES)
    oversized = re.search(r"Content-Length (\S+)", CADDYFILE)[1]
    assert re.search(oversized, str(limit))
    assert re.search(oversized, "1" + "0" * 9)
    assert not re.search(oversized, str(max(MAX_DOCUMENT_BYTES, MAX_BYTES)))


def test_every_setting_the_stack_gives_exists():
    given = set(re.findall(r"^\s+(GOBERNAR360_\w+):", COMPOSE, re.MULTILINE))
    known = {f"GOBERNAR360_{name.upper()}" for name in Settings.model_fields}

    assert len(given) > 25
    assert given <= known


def test_what_the_example_asks_for_is_what_the_stack_uses():
    asked = set(re.findall(r"^([A-Z0-9_]+)=", EXAMPLE, re.MULTILINE))
    used = set(re.findall(r"\$\{([A-Z0-9_]+)", COMPOSE))

    assert asked == used


def test_nothing_of_the_example_is_a_password():
    secrets = re.findall(
        r"^(DB_\w+_PASSWORD|GOBERNAR360_(?:SECRETS|BACKUP)_KEY)=(.*)$", EXAMPLE, re.M
    )

    assert len(secrets) == 5
    assert {value for _, value in secrets} == {PLACEHOLDER}


def test_the_api_is_never_given_the_owner_of_the_database():
    services = re.split(r"^  (?=\w+:$)", COMPOSE.split("\nservices:\n")[1], flags=re.MULTILINE)
    with_owner = {service.split(":")[0] for service in services if "*owner" in service}

    assert with_owner == {"check", "migrate", "backup"}
