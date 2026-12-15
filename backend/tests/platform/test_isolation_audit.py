"""Every table and every list, looked at for something of another municipality (task 08)."""

import re

from sqlalchemy import select, text

from gobernar360.core.db import APP_ROLE, PUBLIC_ROLE, Base, get_admin_engine
from gobernar360.platform.lifecycle.tables import belongs_to, municipality_tables
from gobernar360.platform.models import Membership, Municipality, MunicipalityDashboard
from gobernar360.seed import DEMO_PASSWORD, seed_demo
from tests.factories import admin_session, login

TENANT = "NULLIF(current_setting('app.municipality_id'::text, true), ''::text)"
# Read before any municipality is chosen (signing in, the operator's screens), so they have no
# policy: their routes filter by the municipality. A new one has to be added here by hand,
# after asking whether it could not be a tenant table.
WITHOUT_POLICY = {
    "memberships",
    "municipality_dashboards",
    "municipality_settings",
    "email_templates",
    "ai_municipality_settings",
    # Somebody on their way to CiDi: found by the secret in their cookie, before any municipality
    # is chosen, and never listed.
    "cidi_attempts",
}


def test_every_table_with_a_municipality_in_the_database_is_isolated():
    """Read from the database, not from the models: a table nobody declared counts too."""
    with get_admin_engine().connect() as connection:
        tables = connection.execute(
            text(
                "SELECT class.relname, class.relrowsecurity AND class.relforcerowsecurity, "
                "has_table_privilege(:role, class.oid, 'SELECT,INSERT,UPDATE,DELETE') "
                "FROM pg_class AS class JOIN pg_attribute AS attribute "
                "ON attribute.attrelid = class.oid AND attribute.attname = 'municipality_id' "
                "WHERE class.relnamespace = 'public'::regnamespace AND class.relkind = 'r'"
            ),
            {"role": APP_ROLE},
        ).all()
        policies: dict[str, list] = {}
        for table, command, using, check in connection.execute(
            text("SELECT tablename, cmd, qual, with_check FROM pg_policies")
        ):
            policies.setdefault(table, []).append((command, using, check))

    assert len(tables) > 80
    assert {name for name, secured, _ in tables if not secured} == WITHOUT_POLICY
    for name, secured, granted in tables:
        assert granted, name
        if not secured:
            continue
        # Whatever lets a row be written asks for the municipality of the transaction.
        writing = [policy for policy in policies[name] if policy[0] != "SELECT"]
        assert writing, name
        for _, using, check in writing:
            assert TENANT in using and TENANT in check, name
        if any(policy[0] == "SELECT" for policy in policies[name]):
            # Readable by anybody: only the copies made to be.
            assert name.startswith("public_"), name


def test_the_public_role_reaches_nothing_but_the_published_copies():
    with get_admin_engine().connect() as connection:
        readable = set(
            connection.scalars(
                text(
                    "SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace "
                    "AND relkind = 'r' AND has_table_privilege(:role, oid, 'SELECT') "
                    "AND relname <> 'spatial_ref_sys'"
                ),
                {"role": PUBLIC_ROLE},
            )
        )

    assert readable == {
        table.name
        for table in Base.metadata.sorted_tables
        if table.name.startswith("public_") and table.name != "public_settings"
    }


def _all_dashboards(client) -> set[str]:
    paths = client.app.openapi()["paths"]
    keys = {path.split("/")[3] for path in paths if path.startswith("/api/dashboards/")}
    return keys - {"{dashboard_key}"}


def test_no_list_has_anything_of_another_municipality(client):
    """Every address without an identifier in it, as the administrator of a municipality with
    every dashboard, while the other one has everything the demo has."""
    seed_demo()
    with admin_session() as session, session.begin():
        commune, noetinger = (
            session.scalar(select(Municipality).where(Municipality.slug == slug))
            for slug in ("comuna-demo", "noetinger")
        )
        keys = _all_dashboards(client)
        for municipality in (commune, noetinger):
            enabled = set(
                session.scalars(
                    select(MunicipalityDashboard.dashboard_key).where(
                        MunicipalityDashboard.municipality_id == municipality.id
                    )
                )
            )
            session.add_all(
                MunicipalityDashboard(municipality_id=municipality.id, dashboard_key=key)
                for key in keys - enabled
            )
        assert session.scalar(
            select(Membership).where(Membership.municipality_id == commune.id)
        ).is_admin
    with get_admin_engine().connect() as connection:
        foreign = {
            str(identifier)
            for table in municipality_tables()
            if "id" in table.c
            for identifier in connection.scalars(
                select(table.c.id).where(belongs_to(table, noetinger.id))
            )
        }
    assert len(foreign) > 1000
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    read = 0
    for path, methods in client.app.openapi()["paths"].items():
        # What is public is for everybody.
        if "get" not in methods or "{" in path or path.startswith("/api/public"):
            continue
        query = {
            parameter["name"]: "2026"
            for parameter in methods["get"].get("parameters", [])
            if parameter["required"] and parameter["in"] == "query"
        }
        response = client.get(path, params=query)
        # The operator's are closed, and a few need something this municipality does not have.
        assert response.status_code in (200, 307, 403, 404, 409, 422), path
        read += response.status_code == 200
        found = set(re.findall(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", response.text))
        assert not found & foreign, path
        for word in ("Noetinger", "noetinger.test"):
            assert word not in response.text, path
    assert read > 90
