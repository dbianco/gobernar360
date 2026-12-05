"""Loading a budget and its monthly execution from the municipality's own files.

The sample files are in tests/imports/files, with what each must give in its .expected.json.
"""

import io
import json
from datetime import date

import pytest
from openpyxl import load_workbook

from gobernar360.dashboards.budget.models import Amount, Category, Classification, Line
from tests.budget.factories import (
    BASE,
    areas_of,
    budget_member,
    execute,
    make_budget,
    make_category,
    make_classification,
    make_line,
    make_modification,
    signed_in,
)
from tests.factories import admin_session, login
from tests.imports.helpers import (
    API,
    apply,
    choose,
    load,
    post_file,
    problems,
    rows,
    sample,
    upload,
)


def _expected(name: str) -> dict:
    return json.loads(sample(f"{name}.expected.json"))


def _model(client) -> None:
    assert client.post(f"{BASE}/classifications/model").status_code == 201


def _summary(client, **params) -> dict:
    return client.get(f"{BASE}/summary", params={"year": 2026} | params).json()


def _lines(client, year=2026) -> dict[str, dict]:
    [budget] = [row for row in client.get(f"{BASE}/budgets").json() if row["year"] == year]
    url = f"{BASE}/budgets/{budget['id']}/lines"
    return {line["code"]: line for line in client.get(url, params={"limit": 200}).json()["items"]}


# The sample files, from end to end


def test_a_budget_and_its_execution_match_their_files(client):
    signed_in(client, "admin")
    _model(client)
    expected = _expected("budget_lines")

    draft = upload(client, "lines", sample("budget_lines.csv"), name="budget_lines.csv")

    # Windows' encoding, semicolons, a title above the header and the headers of their system.
    assert draft["settings"]["header_row"] == 3
    assert draft["missing"] == []
    assert len(draft["settings"]["columns"]) == 10
    assert draft["preview"]["counts"] == expected["counts"]
    assert [(total["label"], total["amount"]) for total in draft["preview"]["totals"]] == [
        ("Gastos aprobados", expected["expenses"]),
        ("Recursos estimados", expected["resources"]),
    ]
    assert draft["preview"]["notes"] == [
        "Se crea el presupuesto 2026.",
        "Área: se agregan 3 (Obras y Servicios, Salud y Acción Social, Administración).",
    ]
    assert client.get(f"{BASE}/budgets").json() == []
    apply(client, draft)

    expected = _expected("budget_execution")
    draft = upload(client, "execution", sample("budget_execution.csv"))
    assert draft["preview"]["counts"] == expected["counts"]
    totals = {total["label"]: total["amount"] for total in draft["preview"]["totals"]}
    assert totals["Total recaudado"] == expected["collected"]
    apply(client, draft)

    summary = _summary(client)
    assert summary["month"] == expected["through"]
    assert summary["resources"]["executed"] == expected["collected"]
    assert {
        area["name"]: {
            "approved": area["figures"]["approved"],
            "committed": area["figures"]["executed"],
            "paid": area["figures"]["paid"],
            "committed_ratio": area["figures"]["executed_ratio"],
            "paid_ratio": area["figures"]["paid_ratio"],
        }
        for area in summary["by_area"]
    } == expected["areas"]


def test_the_file_with_errors_says_which_rows_and_why(client):
    signed_in(client, "admin")
    _model(client)
    expected = _expected("budget_lines_with_errors")

    draft = upload(client, "lines", sample("budget_lines_with_errors.csv"))

    assert draft["preview"]["counts"] == expected["counts"]
    found = problems(client, draft)
    assert sorted(found) == expected["rejected_lines"]
    assert found == {
        5: [("Aprobado", "«64.300.000,505» tiene más de dos decimales.")],
        6: [("Código de partida", "Falta el dato.")],
        7: [("Gasto o recurso", "«Otro» no es gasto ni recurso.")],
        8: [("Código de partida", "Ya está en la fila 4 del archivo.")],
        9: [("Aprobado", "«ochenta» no es un importe.")],
        12: [("Área: código", "Área no se usa para recursos.")],
    }
    # The sums tell how much is being left out, of the rows that say an amount.
    totals = {total["label"]: total["amount"] for total in draft["preview"]["totals"]}
    assert totals["Gastos de las filas rechazadas"] == "133750000.25"
    apply(client, draft)
    assert sorted(_lines(client)) == ["71.02", "72.01", "91.20.01", "93.10.02", "93.10.03"]


def test_the_same_files_again_change_nothing(client):
    signed_in(client, "admin")
    _model(client)
    for kind, name in (("lines", "budget_lines"), ("execution", "budget_execution")):
        load(client, kind, sample(f"{name}.csv"))

    for kind, name in (("lines", "budget_lines"), ("execution", "budget_execution")):
        counts = upload(client, kind, sample(f"{name}.csv"))["preview"]["counts"]
        count = _expected(name)["counts"]["created"]
        assert counts == {"created": 0, "updated": 0, "skipped": count, "rejected": 0}


def test_undoing_both_files_leaves_nothing(client):
    signed_in(client, "admin")
    _model(client)
    lines = load(client, "lines", sample("budget_lines.csv"))
    execution = load(client, "execution", sample("budget_execution.csv"))

    # The lines are in use by what was loaded afterwards.
    early = client.post(f"{API}/{lines['id']}/undo")
    assert (early.status_code, early.json()["error"]["code"]) == (409, "import_changed")
    assert client.post(f"{API}/{execution['id']}/undo").status_code == 200
    assert client.post(f"{API}/{lines['id']}/undo").status_code == 200

    assert client.get(f"{BASE}/budgets").json() == []
    with admin_session() as session:
        assert session.query(Line).count() == session.query(Amount).count() == 0
        # The classifier stays, without the areas the file brought.
        areas = session.query(Category).join(Classification).filter_by(name="Área").count()
    assert areas == 0


# A file given in the wrong place


@pytest.mark.parametrize(
    ("given", "file", "better", "created"),
    [("execution", "budget_lines", "lines", 11), ("lines", "budget_execution", "execution", 33)],
)
def test_a_file_given_as_the_other_kind_is_recognised_and_read_as_what_it_is(
    client, given, file, better, created
):
    signed_in(client, "admin")
    _model(client)
    load(client, "lines", sample("budget_lines.csv"))
    # The lines are already in this year's budget: the others are for last year's.
    options = {"year": 2025} if better == "lines" else {}

    wrong = upload(client, given, sample(f"{file}.csv"))
    assert wrong["better_kind"]["kind"] == better
    response = client.put(f"{API}/{wrong['id']}/kind", json={"kind": better})

    assert response.status_code == 200, response.text
    right = response.json()
    assert (right["kind"], right["better_kind"], right["missing"]) == (better, None, [])
    assert right["kind_name"] == wrong["better_kind"]["name"]
    right = choose(client, right, options=options)
    assert right["preview"]["counts"]["created"] == created
    apply(client, right)


def test_a_file_in_its_place_is_not_doubted(client):
    signed_in(client, "admin")
    _model(client)
    lines = upload(client, "lines", sample("budget_lines.csv"))
    assert lines["better_kind"] is None
    apply(client, lines)
    assert upload(client, "execution", sample("budget_execution.csv"))["better_kind"] is None
    # Unknown headers say nothing of what it is.
    assert upload(client, "lines", "a;b;c\n1;2;3\n")["better_kind"] is None


def test_a_file_can_only_be_read_as_something_the_dashboard_loads(client):
    signed_in(client)
    draft = upload(client, "lines", "Partida;Detalle;Importe\n1;a;1\n")
    url = f"{API}/{draft['id']}/kind"

    assert client.put(url, json={"kind": "people"}).status_code == 404
    apply(client, draft)
    done = client.put(url, json={"kind": "execution"})
    assert (done.status_code, done.json()["error"]["code"]) == (409, "import_finished")


# The columns are the municipality's


def test_the_columns_offered_are_those_of_the_municipality_s_classifications(client):
    municipality = signed_in(client)
    make_classification(municipality, "Unidad ejecutora", "administrative")
    make_classification(municipality, "Barrio", "other", position=1)

    [lines, execution] = client.get(f"{API}/dashboards/budget/kinds").json()

    assert [(field["label"], field["required"]) for field in lines["fields"]] == [
        ("Código de partida", True),
        ("Nombre de la partida", True),
        ("Aprobado", True),
        ("Gasto o recurso", False),
        ("Unidad ejecutora: código", False),
        ("Unidad ejecutora: nombre", False),
        ("Barrio: código", False),
        ("Barrio: nombre", False),
    ]
    assert [field["label"] for field in execution["fields"]] == [
        "Código de partida",
        "Mes",
        "Comprometido",
        "Pagado",
        "Estimado",
        "Recaudado",
        "Gasto o recurso",
    ]
    assert [kind["name"] for kind in (lines, execution)] == [
        "Partidas del presupuesto",
        "Ejecución mensual",
    ]


def test_each_kind_of_file_has_a_template_that_can_be_loaded_as_it_is(client):
    signed_in(client, "admin")
    _model(client)

    for kind, created in (("lines", 2), ("execution", 2)):
        template = client.get(f"{API}/dashboards/budget/kinds/{kind}/template.xlsx")
        assert template.status_code == 200
        sheet = load_workbook(io.BytesIO(template.content)).active
        headers = [cell.value for cell in sheet[1]]
        assert headers[0] == "Código de partida"
        draft = upload(client, kind, template.content, name=f"{kind}.xlsx")
        assert draft["preview"]["counts"]["created"] == created, problems(client, draft)
        apply(client, draft)

    assert _lines(client)["1.01.01"]["figures"]["approved"] == "1500000.50"
    assert _lines(client)["1.01.01"]["figures"]["paid"] == "98500.75"


def test_a_budget_without_any_classifier_is_loaded_too(client):
    signed_in(client)

    load(client, "lines", "Partida;Detalle;Importe\n1;Sueldos;1.000,50\n")

    assert _lines(client)["1"]["categories"] == []
    assert _summary(client)["expenses"]["approved"] == "1000.50"


# Lines


def test_entries_are_found_by_code_and_by_name_without_accents_or_case(client):
    municipality = signed_in(client)
    works, _ = areas_of(municipality, "Obras Públicas", "Salud")
    content = (
        "Partida;Detalle;Importe;Cód. área;Área\n"
        "1;a;1; 01 ;Otro nombre\n2;b;1;;OBRAS PUBLICAS\n3;c;1;02;\n4;d;1;;\n"
    )

    load(client, "lines", content)

    areas = {code: [entry["name"] for entry in line["categories"]] for code, line in
             _lines(client).items()}  # fmt: skip
    assert areas == {"1": ["Obras Públicas"], "2": ["Obras Públicas"], "3": ["Salud"], "4": []}
    # The file does not rename what the municipality has.
    names = [row["name"] for row in client.get(f"{BASE}/categories").json()]
    assert names == [works.name, "Salud"]


def test_a_name_two_entries_share_needs_its_code(client):
    municipality = signed_in(client)
    areas = make_classification(municipality)
    make_category(areas, "Obras", "01")
    make_category(areas, "Obras", "02")

    draft = upload(client, "lines", "Partida;Detalle;Importe;Área\n1;a;1;obras\n")

    assert problems(client, draft) == {
        2: [("Área: nombre", "Hay más de una entrada llamada «obras»: usá el código.")]
    }


NEW_AREA = "Partida;Detalle;Importe;Cód. área;Área\n1;a;1;07;Cultura\n2;b;1;07;Cultura\n"


def test_only_an_administrator_adds_entries_with_a_file(client):
    make_classification(signed_in(client, "editor"))

    draft = upload(client, "lines", NEW_AREA)

    reason = "«07» no está en Área. Solo un administrador del tablero puede agregarlo."
    assert problems(client, draft) == {line: [("Área: código", reason)] for line in (2, 3)}
    assert "create_entries" not in draft["settings"]["options"]
    # Not even by asking for it.
    asked = choose(client, draft, options={"create_entries": True})
    assert asked["preview"]["counts"]["rejected"] == 2


def test_an_administrator_may_prefer_not_to_add_them(client):
    make_classification(signed_in(client, "admin"))
    draft = upload(client, "lines", NEW_AREA)
    assert draft["preview"]["notes"][1] == "Área: se agregan 1 (Cultura)."

    strict = choose(client, draft, options={"create_entries": False})

    assert strict["preview"]["counts"]["rejected"] == 2
    apply(client, choose(client, draft, options={"create_entries": True}))
    [area] = client.get(f"{BASE}/categories").json()
    assert (area["code"], area["name"]) == ("07", "Cultura")


def test_a_rejected_row_brings_no_entries(client):
    make_classification(signed_in(client, "admin"))

    draft = upload(client, "lines", "Partida;Detalle;Importe;Cód. área\n1;a;x;07\n2;b;1;08\n")

    assert draft["preview"]["notes"][1] == "Área: se agregan 1 (08)."


def test_many_new_entries_are_counted_and_not_all_named(client):
    make_classification(signed_in(client, "admin"))
    content = "Partida;Detalle;Importe;Área\n" + "".join(f"{n};x;1;A{n}\n" for n in range(9))

    note = upload(client, "lines", content)["preview"]["notes"][1]

    assert note == "Área: se agregan 9 (A0, A1, A2, A3, A4, A5, A6, A7 y 1 más)."


def test_an_entry_that_cannot_be_added_rejects_its_row(client):
    make_classification(signed_in(client, "admin"))

    draft = upload(client, "lines", f"Partida;Detalle;Importe;Cód. área\n1;a;1;{'9' * 51}\n")

    assert problems(client, draft) == {
        2: [("Área: código", "Es demasiado largo: admite hasta 50 caracteres.")]
    }


def test_loading_again_corrects_what_changed_and_deletes_nothing(client):
    municipality = signed_in(client)
    works, health = areas_of(municipality, "Obras", "Salud")
    budget = make_budget(municipality)
    make_line(budget, "1", "Uno", "10.00", categories=[works])
    make_line(budget, "2", "Dos", "20.00", categories=[works])
    make_line(budget, "3", "Tres", "30.00")
    make_line(budget, "9", "Nueve", "90.00", categories=[works])
    content = (
        "Partida;Detalle;Importe;Cód. área\n"
        "1;Uno;10,00;01\n"  # The same.
        "2;Dos corregido;25;02\n"
        "3;Tres;30;02\n"  # Only its area, which it had not.
    )

    draft = upload(client, "lines", content)

    assert draft["preview"]["counts"] == {
        "created": 0,
        "updated": 2,
        "skipped": 1,
        "rejected": 0,
    }
    assert draft["preview"]["notes"] == [
        "1 partidas del presupuesto 2026 no están en el archivo: quedan como están.",
        "Partidas que ya existen con otro nombre, y lo cambian: 1 (2: «Dos» → «Dos corregido»). "
        "Si no son las mismas partidas, no cargues el archivo.",
    ]
    done = apply(client, draft)
    lines = _lines(client)
    assert (lines["2"]["name"], lines["2"]["figures"]["approved"]) == ("Dos corregido", "25.00")
    assert [entry["name"] for entry in lines["2"]["categories"]] == [health.name]
    assert [entry["name"] for entry in lines["3"]["categories"]] == [health.name]
    assert sorted(lines) == ["1", "2", "3", "9"]
    # And undone, everything is as it was.
    assert client.post(f"{API}/{done['id']}/undo").status_code == 200
    lines = _lines(client)
    assert (lines["2"]["name"], lines["2"]["figures"]["approved"]) == ("Dos", "20.00")
    assert [entry["name"] for entry in lines["2"]["categories"]] == [works.name]
    assert lines["3"]["categories"] == []


def test_an_empty_cell_keeps_the_line_s_entry(client):
    municipality = signed_in(client)
    [works] = areas_of(municipality, "Obras")
    make_line(make_budget(municipality), "1", "Uno", "10.00", categories=[works])

    load(client, "lines", "Partida;Detalle;Importe;Cód. área\n1;Uno;11;\n")

    [entry] = _lines(client)["1"]["categories"]
    assert entry["name"] == "Obras"


def test_a_file_of_resources_without_a_column_that_says_so(client):
    signed_in(client)

    load(client, "lines", "Partida;Detalle;Importe\n11;Tasas;5\n", line_kind="resource")

    assert _lines(client)["11"]["kind"] == "resource"


def test_the_rules_of_a_typed_line_hold_for_a_row(client):
    signed_in(client)
    content = (
        "Partida;Detalle;Importe\n"
        f"{'1' * 51};a;1\n2;{'n' * 201};1\n3;;1\n4;d;-1\n5;e;\n6;f;99999999999999999\n;;\n"
    )

    draft = upload(client, "lines", content)

    too_long = "Es demasiado largo: admite hasta {} caracteres."
    assert problems(client, draft) == {
        2: [("Código de partida", too_long.format(50))],
        3: [("Nombre de la partida", too_long.format(200))],
        4: [("Nombre de la partida", "Falta el dato.")],
        5: [("Aprobado", "No puede ser negativo.")],
        6: [("Aprobado", "Falta el dato.")],
        7: [("Aprobado", "Es demasiado grande.")],
    }


@pytest.mark.parametrize("year", [1899, 2201])
def test_the_year_of_a_new_budget_must_be_one(client, year):
    signed_in(client)
    draft = upload(client, "lines", "Partida;Detalle;Importe\n1;a;1\n")

    body = draft["settings"] | {"options": {"year": year}}
    response = client.put(f"{API}/{draft['id']}", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["message"] == "year is not valid."


def test_another_year_s_budget_is_another_one(client):
    municipality = signed_in(client)
    make_line(make_budget(municipality, 2025), "1", "Uno", "10.00")

    draft = upload(client, "lines", "Partida;Detalle;Importe\n1;Uno;10\n")
    assert draft["preview"]["notes"] == ["Se crea el presupuesto 2026."]
    same = choose(client, draft, options={"year": 2025})

    assert same["preview"]["counts"]["skipped"] == 1


# Monthly execution


UNKNOWN = (
    "Partidas del archivo que no están en el presupuesto 2026: {}. Si faltan, cargá primero un "
    "archivo de partidas que las tenga; si no, revisá que el archivo sea de este municipio y de "
    "este año."
)


def test_execution_loaded_before_some_of_its_lines_says_which_and_completes_afterwards(client):
    """What happens when a file of execution has lines the budget does not have yet."""
    budget = make_budget(signed_in(client))
    line = make_line(budget, "1", "Uno", "100.00")
    execute(line, 1, committed="5.00")
    content = "Partida;Mes;Comprometido\n1;1;7\n2;1;8\n2;2;9\n3;1;1\n"

    first = upload(client, "execution", content)

    counts = first["preview"]["counts"]
    assert (counts["updated"], counts["created"], counts["rejected"]) == (1, 0, 3)
    # Each missing line once, and that what was there is about to go.
    assert first["preview"]["notes"] == [
        UNKNOWN.format("2 (2, 3)"),
        "Filas que reemplazan importes ya cargados: 1.",
    ]
    apply(client, first)
    load(client, "lines", "Partida;Detalle;Importe\n2;Dos;50\n3;Tres;50\n")
    again = upload(client, "execution", content)
    assert again["preview"]["counts"] == {"created": 3, "updated": 0, "skipped": 1, "rejected": 0}
    assert again["preview"]["notes"] == []


def test_a_file_of_another_budget_names_only_some_of_the_lines_it_does_not_find(client):
    make_budget(signed_in(client))
    content = "Partida;Mes;Pagado\n" + "".join(f"{n};1;1\n" for n in range(1, 10))

    [note] = upload(client, "execution", content)["preview"]["notes"]

    assert note == UNKNOWN.format("9 (1, 2, 3, 4, 5, 6, 7, 8…)")


def _budget(municipality):
    budget = make_budget(municipality)
    return (
        budget,
        make_line(budget, "1", "Uno", "1000.00"),
        make_line(budget, "11", "Tasas", "1000.00", kind="resource"),
    )


def _months(client, line) -> dict[int, dict]:
    detail = client.get(f"{BASE}/lines/{line.id}").json()
    return {
        month["month"]: {
            phase: amount
            for phase, amount in month.items()
            if phase != "month" and amount is not None
        }
        for month in detail["months"]
        if any(value is not None for key, value in month.items() if key != "month")
    }


def test_a_file_of_one_month(client):
    _, expense, resource = _budget(signed_in(client))

    draft = upload(client, "execution", "Partida;Compromiso;Pagos\n1;(10,50);20\n")
    assert problems(client, draft) == {2: [("Mes", "Falta el dato.")]}
    chosen = choose(client, draft, options={"month": "9"})

    assert [row["label"] for row in rows(client, chosen)] == ["1 · Uno, septiembre"]
    assert [(total["label"], total["amount"]) for total in chosen["preview"]["totals"]] == [
        ("Total comprometido", "-10.50"),
        ("Total pagado", "20.00"),
    ]
    apply(client, chosen)
    assert _months(client, expense) == {9: {"committed": "-10.50", "paid": "20.00"}}
    load(client, "execution", "Partida;Recaudado\n11;5\n", month="9", line_kind="resource")
    assert _months(client, resource) == {9: {"collected": "5.00"}}


def test_a_file_of_one_month_does_not_hide_a_row_of_another(client):
    _budget(signed_in(client))
    draft = upload(client, "execution", "Partida;Mes;Pagado\n1;Agosto;1\n1;Septiembre;1\n")

    chosen = choose(client, draft, options={"month": "9"})

    assert problems(client, chosen) == {
        2: [("Mes", "Dice agosto y el archivo se carga como septiembre.")]
    }


def test_amounts_to_date_become_the_month_s(client):
    _, expense, _ = _budget(signed_in(client))
    execute(expense, 1, committed="100.00", paid="40.00")
    # Out of order, as some exports are.
    content = "Partida;Mes;Comprometido;Pagado\n1;3;450;90\n1;2;250;90\n"

    load(client, "execution", content, amounts="to_date")

    assert _months(client, expense) == {
        1: {"committed": "100.00", "paid": "40.00"},
        2: {"committed": "150.00", "paid": "50.00"},
        3: {"committed": "200.00", "paid": "0.00"},
    }
    # The same file again has nothing new.
    again = choose(client, upload(client, "execution", content), options={"amounts": "to_date"})
    assert again["preview"]["counts"]["skipped"] == 2


def test_amounts_to_date_without_the_months_before_say_where_they_end_up(client):
    _, expense, _ = _budget(signed_in(client))
    content = "Partida;Mes;Comprometido\n1;3;450\n"

    draft = upload(client, "execution", content)
    assert draft["preview"]["notes"] == []
    to_date = choose(client, draft, options={"amounts": "to_date"})

    assert to_date["preview"]["notes"] == [
        "1 filas no tienen meses anteriores cargados: todo lo acumulado queda en el mes de la "
        "fila. Para ver cada mes, cargá antes los anteriores."
    ]
    apply(client, to_date)
    assert _months(client, expense) == {3: {"committed": "450.00"}}


def test_codes_are_told_apart_as_they_are_written(client):
    budget = make_budget(signed_in(client))
    make_line(budget, "1a", "Minúscula", "1.00")

    draft = upload(client, "lines", "Partida;Detalle;Importe\n1A;Mayúscula;2\n01;Con cero;3\n")

    assert draft["preview"]["counts"]["created"] == 2


def test_amounts_to_date_do_not_move_the_months_after_them(client):
    _, expense, _ = _budget(signed_in(client))
    for month in (1, 2, 3):
        execute(expense, month, committed="100.00")
    options = {"amounts": "to_date"}

    alone = choose(
        client,
        upload(client, "execution", "Partida;Mes;Comprometido\n1;2;250\n"),
        options=options,
    )

    assert problems(client, alone) == {
        2: [
            (
                "Comprometido",
                "Ya está cargado marzo: con importes acumulados, corregí desde este mes hasta "
                "ese en el mismo archivo.",
            )
        ]
    }
    load(client, "execution", "Partida;Mes;Comprometido\n1;2;250\n1;3;300\n", **options)
    assert [month["committed"] for month in _months(client, expense).values()] == [
        "100.00",
        "150.00",
        "50.00",
    ]


def test_what_a_row_of_execution_cannot_be(client):
    municipality = signed_in(client)
    _budget(municipality)
    make_line(make_budget(municipality, 2025), "5")
    content = (
        "Partida;Mes;Comprometido;Recaudado;Tipo\n"
        "5;1;1;;\n"  # Of another year.
        ";1;1;;\n"
        "1;13;1;;\n"
        "1;Noviembre;1;;\n"  # It is October 20th.
        "1;10/2025;1;;\n"
        "1;1;;7;\n"
        "11;1;7;;recurso\n"
        "1;1;1,001;;\n"
        "1;2;1;;\n"
        "1;2;2;;\n"
        "11;1;1;;ahorro\n"
    )

    draft = upload(client, "execution", content)

    assert problems(client, draft) == {
        2: [("Código de partida", "No hay una partida «5» de gastos en el presupuesto 2026.")],
        3: [("Código de partida", "Falta el dato.")],
        4: [("Mes", "«13» no es un mes.")],
        5: [("Comprometido", "El mes de noviembre todavía no empezó.")],
        6: [("Mes", "«10/2025» no es de 2026.")],
        7: [("Recaudado", "No corresponde a gastos.")],
        8: [("Comprometido", "No corresponde a recursos.")],
        9: [("Comprometido", "«1,001» tiene más de dos decimales.")],
        11: [("Código de partida", "Ya está en la fila 10 del archivo.")],
        12: [("Gasto o recurso", "«ahorro» no es gasto ni recurso.")],
    }


def test_zeros_in_the_phases_of_the_other_kind_do_no_harm(client):
    _, expense, _ = _budget(signed_in(client))

    load(client, "execution", "Partida;Mes;Pagado;Estimado;Recaudado\n1;1;5;0;0,00\n")

    assert _months(client, expense) == {1: {"paid": "5.00"}}


def test_what_is_expected_of_a_month_to_come_can_be_loaded(client):
    _, _, resource = _budget(signed_in(client))

    load(client, "execution", "Partida;Mes;Estimado\n11;12;5\n", line_kind="resource")

    assert _months(client, resource) == {12: {"estimated": "5.00"}}


def test_an_empty_amount_leaves_what_there_is(client):
    _, expense, _ = _budget(signed_in(client))
    execute(expense, 1, committed="10.00", paid="5.00")

    draft = upload(client, "execution", "Partida;Mes;Comprometido;Pagado\n1;1;12;\n1;2;;\n")

    assert [row["action"] for row in rows(client, draft)] == ["updated", "skipped"]
    done = apply(client, draft)
    assert _months(client, expense) == {1: {"committed": "12.00", "paid": "5.00"}}
    client.post(f"{API}/{done['id']}/undo")
    assert _months(client, expense) == {1: {"committed": "10.00", "paid": "5.00"}}


def test_a_month_corrected_by_hand_keeps_the_file_from_being_undone(client):
    _, expense, _ = _budget(signed_in(client))
    done = load(client, "execution", "Partida;Mes;Pagado\n1;1;5\n1;2;5\n")
    client.put(f"{BASE}/lines/{expense.id}/amounts", json={"months": {"2": {"paid": "6"}}})

    refused = client.post(f"{API}/{done['id']}/undo")

    assert refused.json()["error"]["code"] == "import_changed"
    assert _months(client, expense) == {1: {"paid": "5.00"}, 2: {"paid": "6.00"}}


def test_without_a_budget_a_file_of_execution_says_what_to_load_first(client):
    signed_in(client, "admin")
    _model(client)

    draft = upload(client, "execution", "Partida;Mes;Pagado\n1;1;1\n")

    assert problems(client, draft) == {2: [(None, "No hay un presupuesto cargado.")]}
    assert draft["preview"]["notes"] == [
        "Todavía no hay ningún presupuesto. Cargá primero el archivo de partidas."
    ]
    assert draft["settings"]["options"]["year"] == ""
    refused = client.post(f"{API}/{draft['id']}/apply")
    assert refused.json()["error"]["code"] == "import_not_ready"
    # The first file of all, given in the wrong place, is recognised too.
    lines = upload(client, "execution", sample("budget_lines.csv"))
    assert lines["better_kind"]["kind"] == "lines"


def test_the_budget_offered_is_this_year_s_or_the_latest(client):
    municipality = signed_in(client)
    content = "Partida;Mes;Pagado\n1;1;1\n"
    make_budget(municipality, 2024)
    make_budget(municipality, 2025)

    older = upload(client, "execution", content)
    make_budget(municipality, 2026)
    make_budget(municipality, 2027)
    this_year = upload(client, "execution", content)

    assert older["settings"]["options"]["year"] == "2025"
    assert this_year["settings"]["options"]["year"] == "2026"
    [year] = [option for option in this_year["options"] if option["key"] == "year"]
    assert [choice["value"] for choice in year["choices"]] == ["2027", "2026", "2025", "2024"]


# Who, and whose


def test_a_file_only_reaches_its_municipality(client):
    other = budget_member("admin", "otro@otra.test", municipality_name="Otra")
    areas_of(other, "Obras")
    line = make_line(make_budget(other), "1", "Ajena", "5.00")
    make_modification(line, date(2026, 1, 1), "1.00")
    municipality = signed_in(client)
    make_classification(municipality)

    unknown = upload(client, "lines", "Partida;Detalle;Importe;Área\n1;a;1;Obras\n")
    assert len(problems(client, unknown)) == 1
    load(client, "lines", "Partida;Detalle;Importe\n1;Propia;7\n")
    load(client, "execution", "Partida;Mes;Pagado\n1;1;1\n")

    assert _lines(client)["1"]["name"] == "Propia"
    login(client, "otro@otra.test")
    assert _lines(client)["1"]["figures"] | {"paid": "0.00"} == _lines(client)["1"]["figures"]
    assert _lines(client)["1"]["name"] == "Ajena"


def test_a_viewer_loads_nothing(client):
    signed_in(client, "viewer")

    assert client.get(f"{API}/dashboards/budget/kinds").json() == []
    assert post_file(client, "lines", "Partida;Detalle;Importe\n1;a;1\n").status_code == 403


def test_what_is_published_follows_a_file_and_its_undoing(client):
    from fastapi.testclient import TestClient

    from tests.budget.test_public import admin, contents, shown
    from tests.budget.test_public import choose as publish

    municipality = admin(client)
    [works] = areas_of(municipality, "Obras")
    make_line(make_budget(municipality), "1", "Uno", "10.00", categories=[works])
    publish(client, "2026", "Obras", "view:approved")
    anonymous = TestClient(client.app)

    done = load(client, "lines", "Partida;Detalle;Importe\n1;Uno;12\n")
    assert shown(anonymous)["approved"]["total"] == "12.00"
    client.post(f"{API}/{done['id']}/undo")

    assert shown(anonymous)["approved"]["total"] == "10.00"
    assert set(contents(anonymous)) == {"budget"}
