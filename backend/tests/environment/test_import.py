"""The file of the values of a year."""

import json
from decimal import Decimal

from sqlalchemy import select

from gobernar360.dashboards.environment.models import Value
from tests.environment.factories import environment_member, make_value, make_variable
from tests.factories import admin_session, login
from tests.imports.helpers import API, apply, choose, problems, rows, sample, upload


def _enter(client):
    municipality = environment_member("editor")
    login(client, "ana@noetinger.test")
    return municipality


def _upload(client, content, year=2026):
    draft = upload(client, "values", content, dashboard="environment")
    return choose(client, draft, options={"year": year})


def _values() -> dict[tuple[int, int], Decimal]:
    with admin_session() as session:
        return {(value.year, value.period): value.value for value in session.scalars(select(Value))}


def test_the_sample_file_gives_what_it_says(client):
    municipality = _enter(client)
    make_variable(municipality)
    make_variable(municipality, name="Residuos recuperados")
    expected = json.loads(sample("environment_values.expected.json"))

    draft = _upload(client, sample("environment_values.csv"))

    assert draft["preview"]["counts"] == expected["counts"]
    found = problems(client, draft)
    assert sorted(found) == expected["rejected_lines"]
    assert found[3] == [("Marzo", "«abc» no es un número.")]
    assert found[4][0][0] == "Variable"
    assert draft["preview"]["notes"] == ["Valores de 2026: se agregan 3 y se corrigen 0."]
    apply(client, draft)
    assert _values() == {
        (2026, 1): Decimal("1250.5"),
        (2026, 2): Decimal("1300"),
        (2026, 3): Decimal("1180.25"),
    }


def test_a_row_per_month_corrects_what_is_loaded_and_can_be_undone(client):
    municipality = _enter(client)
    variable = make_variable(municipality, name="Agua")
    make_value(municipality, variable, 2026, 1, 10)
    make_value(municipality, variable, 2026, 2, 20)
    make_value(municipality, variable, 2025, 3, 5)

    draft = _upload(client, "Variable;Mes;Valor\nagua;Enero;10\nAGUA;2;21,1234\nAgua;03/2026;30\n")

    assert [row["action"] for row in rows(client, draft)] == ["skipped", "updated", "created"]
    apply(client, draft)
    assert _values() == {
        (2025, 3): 5,
        (2026, 1): 10,
        (2026, 2): Decimal("21.1234"),
        (2026, 3): 30,
    }
    assert client.post(f"{API}/{draft['id']}/undo").status_code == 200
    assert _values() == {(2025, 3): 5, (2026, 1): 10, (2026, 2): 20}


def test_what_is_measured_once_a_year_has_no_month(client):
    municipality = _enter(client)
    make_variable(municipality, name="Arbolado", frequency="annual")
    make_variable(municipality, name="Agua")
    file = (
        "Variable;Mes;Valor;Enero\n"
        "Arbolado;;350;\n"
        "Arbolado;Marzo;350;\n"
        "Arbolado;;;12\n"
        "Agua;;5;\n"
        "Agua;Enero;;\n"
        "Agua;;;7\n"
        "Agua;Enero;8;\n"
        ";Enero;8;\n"
        "Agua;Febrero;1,23456;\n"
    )

    draft = _upload(client, file)

    once = "«Arbolado» se mide una vez por año: va en la columna del valor, sin mes."
    assert problems(client, draft) == {
        3: [("Variable", once)],
        4: [("Variable", once)],
        5: [("Mes", "Falta el mes.")],
        6: [("Valor", "Falta el dato.")],
        8: [("Variable", "Ya está en la fila 7 del archivo.")],
        9: [("Variable", "Falta el dato.")],
        10: [("Valor", "«1,23456» tiene más de cuatro decimales.")],
    }
    apply(client, draft)
    assert _values() == {(2026, 0): 350, (2026, 1): 7}


def test_the_template_has_the_variables_of_the_municipality(client):
    municipality = _enter(client)
    address = f"{API}/dashboards/environment/kinds/values/template.xlsx"
    assert client.get(address).status_code == 200
    make_variable(municipality, name="Agua")

    draft = upload(
        client, "values", client.get(address).content, name="a.xlsx", dashboard="environment"
    )

    assert [row["label"] for row in rows(client, draft)] == ["Agua"]
    assert draft["preview"]["counts"]["created"] == 1
