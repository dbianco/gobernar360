from sqlalchemy import select

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.economic.models import Sector, ToolCategory
from gobernar360.platform import usage
from tests.economic.factories import (
    make_actor,
    make_sector,
    make_tool,
    make_tool_category,
    make_tool_subcategory,
)
from tests.factories import make_municipality


def _uses(municipality, model) -> dict[str, int]:
    with tenant_session(municipality.id) as db:
        rows = list(db.scalars(select(model)))
        usage.annotate(db, model, rows)
        return {row.name: row.uses for row in rows}


def test_counts_the_records_that_point_at_each_item_and_zero_for_the_rest():
    municipality = make_municipality()
    used = make_sector(municipality, "Agro")
    make_sector(municipality, "Textil")
    make_actor(municipality, "Chacra", sector_id=used.id)
    make_actor(municipality, "Molino", sector_id=used.id)

    assert _uses(municipality, Sector) == {"Agro": 2, "Textil": 0}


def test_counts_every_table_that_points_at_it_including_its_children():
    municipality = make_municipality()
    category = make_tool_category(municipality, "Capacitación")
    make_tool_subcategory(municipality, category, "Oficios")
    make_tool_subcategory(municipality, category, "Gestión")
    make_tool(municipality, category, "Taller de oficios")
    make_tool_category(municipality, "Empleo")

    # Two subcategories and a tool.
    assert _uses(municipality, ToolCategory) == {"Capacitación": 3, "Empleo": 0}


def test_counts_only_the_rows_of_the_municipality_asked():
    mine = make_municipality("Noetinger")
    other = make_municipality("Comuna Demo")
    make_actor(other, "Ajena", sector_id=make_sector(other, "Agro").id)
    make_sector(mine, "Agro")

    assert _uses(mine, Sector) == {"Agro": 0}


def test_does_nothing_for_no_rows():
    municipality = make_municipality()
    with tenant_session(municipality.id) as db:
        usage.annotate(db, Sector, [])
