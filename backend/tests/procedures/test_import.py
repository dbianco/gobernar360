"""The file of procedures and what each one asks for."""

import json
from decimal import Decimal

from sqlalchemy import select

from gobernar360.dashboards.procedures.models import (
    Area,
    Procedure,
    ProcedureRequirement,
    Requirement,
)
from tests.factories import admin_session
from tests.imports.helpers import API, apply, problems, rows, sample, upload
from tests.procedures.factories import (
    link_requirement,
    make_area,
    make_procedure,
    make_requirement,
    signed_in,
)


def _upload(client, content, **more):
    return upload(client, "procedures", content, dashboard="procedures", **more)


def _procedures() -> dict[str, Procedure]:
    with admin_session() as session:
        return {item.name: item for item in session.scalars(select(Procedure))}


def _asked() -> list[tuple]:
    with admin_session() as session:
        return sorted(
            (
                session.get(Procedure, link.procedure_id).name,
                link.requirement.name,
                link.mandatory,
                link.format,
                link.note,
            )
            for link in session.scalars(select(ProcedureRequirement))
        )


def test_the_sample_file_gives_what_it_says(client):
    municipality = signed_in(client)
    make_area(municipality, "Obras Privadas")
    make_area(municipality, "Rentas")
    expected = json.loads(sample("procedures.expected.json"))

    draft = _upload(client, sample("procedures.csv"))

    assert draft["preview"]["counts"] == expected["counts"]
    found = problems(client, draft)
    assert sorted(found) == expected["rejected_lines"]
    assert found[6] == [("Requisito", "Ya está en la fila 5 del archivo.")]
    assert found[7][0][0] == "Área responsable"
    assert found[8] == [("Nivel de CiDi", "Un trámite presencial no tiene nivel de CiDi.")]
    assert found[9] == [("Página web", "«javascript:alert(1)» no es válido.")]
    assert draft["preview"]["notes"] == ["Requisitos: se agregan 2 (DNI, Foto del árbol)."]
    apply(client, draft)

    procedures = _procedures()
    pruning, debt = procedures["Permiso de poda"], procedures["Libre deuda en línea"]
    assert (pruning.is_free, pruning.cost, pruning.channel) == (False, Decimal("2500"), "in_person")
    assert (pruning.audience, pruning.duration_days, pruning.annual_volume) == ("people", 10, 80)
    # No cost is free.
    assert (debt.is_free, debt.cost, debt.cidi_level) == (True, None, 2)
    assert (debt.annual_volume, debt.url) == (1200, "https://noetinger.test/deuda")
    assert _asked() == [
        ("Permiso de evento", "DNI", True, "paper", ""),
        ("Permiso de poda", "DNI", True, "paper", ""),
        ("Permiso de poda", "Foto del árbol", False, "digital", "De frente"),
    ]


def test_loading_it_again_corrects_what_changed_and_can_be_undone(client):
    municipality = signed_in(client)
    procedure = make_procedure(
        municipality, channel="online", cidi_level=2, is_free=False, cost=Decimal("10")
    )
    link_requirement(procedure, make_requirement(municipality), note="Original")
    header = "Trámite;Área;Cómo se hace;Costo;Vigente;Requisito;Formato\n"
    same = header + "habilitacion comercial;;;10;sí;libre deuda MUNICIPAL;papel\n"
    assert _upload(client, same)["preview"]["counts"]["skipped"] == 1

    draft = _upload(
        client, header + "Habilitación comercial;;presencial;0;no;Libre deuda municipal;digital\n"
    )
    assert [row["action"] for row in rows(client, draft)] == ["updated"]
    apply(client, draft)

    stored = _procedures()["Habilitación comercial"]
    # Nobody signs in to what is done in person.
    assert (stored.channel, stored.cidi_level) == ("in_person", None)
    assert (stored.is_free, stored.cost, stored.is_active) == (True, None, False)
    assert _asked()[0][3:] == ("digital", "Original")
    assert client.post(f"{API}/{draft['id']}/undo").status_code == 200
    stored = _procedures()["Habilitación comercial"]
    assert (stored.channel, stored.cidi_level, stored.cost) == ("online", 2, Decimal("10"))


def test_only_an_administrator_adds_areas(client):
    signed_in(client, "admin")

    draft = _upload(client, "Trámite;Área;Requisito\nUno;Rentas;DNI\nDos;RENTAS;dni\n")
    assert draft["preview"]["notes"] == [
        "Áreas: se agregan 1 (Rentas).",
        "Requisitos: se agregan 1 (DNI).",
    ]
    apply(client, draft)

    with admin_session() as session:
        assert session.scalars(select(Area.name)).all() == ["Rentas"]
        assert session.scalars(select(Requirement.name)).all() == ["DNI"]


def test_the_rest_of_the_reasons(client):
    municipality = signed_in(client)
    area = make_area(municipality)
    for _ in range(2):
        make_procedure(municipality, area, name="Repetido")
        make_requirement(municipality, "Doble")
    file = (
        "Trámite;Área;Cómo se hace;Requisito;Obligatorio;Costo\n"
        "Repetido;Rentas;;;;\n"
        ";Rentas;;;;\n"
        "A;Rentas;por carta;;;\n"
        "B;Rentas;;;quizás;\n"
        "C;Rentas;;;sí;\n"
        "D;Rentas;;Doble;;\n"
        "E;;;;;\n"
        "E;;;Algo;;\n"
        "F;Rentas;;;;-5\n"
        "G;Rentas;;;;\n"
        "G;;;;;\n"
        f"H;Rentas;;{'x' * 201};;\n"
    )

    found = problems(client, _upload(client, file))

    assert found[2] == [("Trámite", "Hay más de una entrada llamada «Repetido» en los trámites.")]
    assert found[3] == [("Trámite", "Falta el dato.")]
    assert found[4] == [
        (
            "Cómo se hace",
            "«por carta» no es una de las opciones: presencial, en linea, ambos.",
        )
    ]
    assert found[5] == [("Obligatorio", "«quizás» no es sí ni no.")]
    assert found[6] == [("Requisito", "Falta el dato.")]
    assert found[7] == [("Requisito", "Hay más de una entrada llamada «Doble» en Requisitos.")]
    assert found[8] == [("Área responsable", "Falta el dato.")]
    assert found[9] == [("Trámite", "El trámite no se puede cargar: mirá la fila 8.")]
    assert found[10] == [("Costo", "No puede ser negativo.")]
    assert found[12] == [("Trámite", "Ya está en la fila 11 del archivo.")]
    assert found[13] == [("Requisito", "Es demasiado largo: admite hasta 200 caracteres.")]


def test_the_template_can_be_loaded_as_it_is(client):
    signed_in(client, "admin")
    template = client.get(f"{API}/dashboards/procedures/kinds/procedures/template.xlsx").content

    draft = _upload(client, template, name="ejemplo.xlsx")

    assert draft["preview"]["counts"]["created"] == 2
