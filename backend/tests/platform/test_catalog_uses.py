"""Every catalog list a parameters page edits says how many records use each item."""

from tests.complaints.factories import make_area as make_complaint_area
from tests.complaints.factories import make_type
from tests.complaints.factories import signed_in as complaints_signed_in
from tests.economic.factories import (
    EMAIL as ECONOMIC_EMAIL,
)
from tests.economic.factories import (
    economic_member,
    make_actor,
    make_sector,
    make_tool,
    make_tool_category,
    make_tool_subcategory,
)
from tests.environment.factories import environment_member, make_subcategory, make_variable
from tests.factories import login, make_municipality
from tests.procedures.factories import make_area as make_procedure_area
from tests.procedures.factories import make_procedure
from tests.procedures.factories import signed_in as procedures_signed_in
from tests.projects.factories import (
    make_axis,
    make_department,
    make_objective,
    make_program,
    make_project,
    make_term,
    projects_member,
)
from tests.social.factories import (
    EMAIL as SOCIAL_EMAIL,
)
from tests.social.factories import make_benefit, make_benefit_category, social_member
from tests.traffic.factories import make_fines, make_infraction
from tests.traffic.factories import member as traffic_member


def _by_name(response) -> dict[str, int]:
    assert response.status_code == 200
    return {item["name"]: item["uses"] for item in response.json()}


def test_economic_catalogs(client):
    municipality = economic_member("admin")
    login(client, ECONOMIC_EMAIL)
    sector = make_sector(municipality, "Agro")
    make_sector(municipality, "Textil")
    make_actor(municipality, "Chacra", sector_id=sector.id)
    category = make_tool_category(municipality, "Capacitación")
    subcategory = make_tool_subcategory(municipality, category, "Oficios")
    make_tool_subcategory(municipality, category, "Gestión")
    make_tool(municipality, category, "Taller", subcategory_id=subcategory.id)
    base = "/api/dashboards/economic"

    assert _by_name(client.get(f"{base}/sectors")) == {"Agro": 1, "Textil": 0}
    assert _by_name(client.get(f"{base}/tool-categories")) == {"Capacitación": 3}
    assert _by_name(client.get(f"{base}/tool-subcategories")) == {"Oficios": 1, "Gestión": 0}


def test_social_catalogs(client):
    municipality = social_member("admin")
    login(client, SOCIAL_EMAIL)
    category = make_benefit_category(municipality, "Alimentos")
    make_benefit_category(municipality, "Salud")
    make_benefit(municipality, category)

    assert _by_name(client.get("/api/dashboards/social/benefit-categories")) == {
        "Alimentos": 1,
        "Salud": 0,
    }


def test_complaints_catalogs(client):
    municipality = complaints_signed_in(client, "admin")
    area = make_complaint_area(municipality, "Alumbrado")
    make_complaint_area(municipality, "Barrido")
    make_type(municipality, area)

    assert _by_name(client.get("/api/dashboards/complaints/areas")) == {
        "Alumbrado": 1,
        "Barrido": 0,
    }


def test_procedures_catalogs(client):
    municipality = procedures_signed_in(client, "admin")
    area = make_procedure_area(municipality, "Rentas")
    make_procedure_area(municipality, "Obras")
    make_procedure(municipality, area)

    assert _by_name(client.get("/api/dashboards/procedures/areas")) == {"Rentas": 1, "Obras": 0}


def test_traffic_catalogs(client):
    municipality = traffic_member(client, "admin")
    infraction = make_infraction(municipality, "Falta de casco")
    make_infraction(municipality, "Exceso de velocidad")
    make_fines(municipality, infraction, 3, 5)

    assert _by_name(client.get("/api/dashboards/traffic/infractions")) == {
        "Falta de casco": 1,
        "Exceso de velocidad": 0,
    }


def test_environment_catalogs(client):
    municipality = environment_member("admin")
    login(client, "ana@noetinger.test")
    subcategory = make_subcategory(municipality, "energy", "Consumo eléctrico")
    make_subcategory(municipality, "water", "Consumo de agua")
    make_variable(municipality, subcategory)

    assert _by_name(client.get("/api/dashboards/environment/subcategories")) == {
        "Consumo eléctrico": 1,
        "Consumo de agua": 0,
    }


def test_projects_catalogs(client):
    municipality = projects_member("admin")
    login(client, "ana@noetinger.test")
    term = make_term(municipality)
    axis = make_axis(municipality, term, "Ciudad inclusiva")
    make_axis(municipality, term, "Ciudad segura")
    make_objective(municipality, axis, "Reducir el déficit")
    department = make_department(municipality, "Obras Públicas")
    make_department(municipality, "Hacienda")
    make_program(municipality, "Plan de bacheo")
    make_project(municipality, term, axis, department)
    base = "/api/dashboards/projects"

    assert _by_name(client.get(f"{base}/axes")) == {"Ciudad inclusiva": 2, "Ciudad segura": 0}
    assert _by_name(client.get(f"{base}/departments")) == {"Obras Públicas": 1, "Hacienda": 0}
    assert _by_name(client.get(f"{base}/programs")) == {"Plan de bacheo": 0}


def test_a_catalog_never_counts_the_records_of_another_municipality(client):
    mine = economic_member("admin")
    login(client, ECONOMIC_EMAIL)
    other = make_municipality("Comuna Demo")
    make_sector(mine, "Agro")
    make_actor(other, "Ajena", sector_id=make_sector(other, "Agro").id)

    assert _by_name(client.get("/api/dashboards/economic/sectors")) == {"Agro": 0}
