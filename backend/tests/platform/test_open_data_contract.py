"""What a dataset may declare: there is no way of declaring free text or a row per person."""

import pytest

from gobernar360.dashboards import registry
from gobernar360.main import register_dashboards
from gobernar360.platform.open_data import catalogue
from gobernar360.platform.open_data.contract import (
    COLUMN_TYPES,
    DATE,
    INTEGER,
    NUMBER,
    STRING,
    DatasetColumn,
    DatasetContent,
    DatasetDefinition,
)
from gobernar360.platform.open_data.history import column_name, indicator_column


def column(**changes):
    return DatasetColumn(
        **{"name": "gasto", "type": NUMBER, "description": "Gasto.", "count": False} | changes
    )


def definition(**changes):
    fields = {
        "key": "gasto-por-area",
        "title": "Gasto por área",
        "description": "Gasto de cada área.",
        "themes": ("ECON",),
        "periodicity": "R/P1Y",
        "columns": (column(),),
        "query": lambda ctx, today: DatasetContent(rows=[]),
    }
    return DatasetDefinition(**fields | changes)


TEXT = {"type": STRING, "count": None}


def test_a_free_text_column_cannot_be_declared():
    message = "of a closed list or an official source"
    with pytest.raises(ValueError, match=message):
        column(**TEXT)
    # Nor passed off as something else.
    with pytest.raises(ValueError, match=message):
        column(official=True)
    with pytest.raises(ValueError, match=r"'text' is not one of"):
        column(type="text")
    assert COLUMN_TYPES == ("date", "integer", "number", "string")


def test_only_a_file_somebody_uploaded_has_texts_of_its_own():
    uploaded = column(**TEXT, uploaded=True)
    with pytest.raises(ValueError, match="only a file has columns that were uploaded"):
        definition(columns=(uploaded,))


@pytest.mark.parametrize("kind", ["kept", "official_name"])
def test_texts_kept_to_be_published_need_the_screen_where_that_is_known(kind):
    kept = column(**TEXT, **{kind: True})
    with pytest.raises(ValueError, match="need where they are kept"):
        definition(columns=(kept,))
    assert definition(columns=(kept,), kept_in="transparency").columns == (kept,)


def test_a_dataset_is_always_a_csv_and_never_what_nobody_makes():
    assert definition(formats=("csv", "xlsx")).formats == ("csv", "xlsx")
    for formats in (("json",), ("csv", "ods")):
        with pytest.raises(ValueError, match="formats are CSV and some of csv, xlsx, json"):
            definition(formats=formats)


def test_an_official_text_needs_the_source_it_comes_from():
    official = column(**TEXT, official=True)
    with pytest.raises(ValueError, match="need the source"):
        definition(columns=(official,))
    assert definition(columns=(official,), source="IDECOR").columns == (official,)


@pytest.mark.parametrize("kind", [INTEGER, NUMBER])
def test_a_number_must_say_whether_it_counts_records(kind):
    with pytest.raises(ValueError, match="say whether they count"):
        column(type=kind, count=None)
    assert column(type=kind, count=True).count is True


def test_only_numbers_count():
    with pytest.raises(ValueError, match="say whether they count"):
        column(type=DATE, count=False)


@pytest.mark.parametrize("name", ["Gasto", "año", "gasto total", "gasto-total", "", "g" * 61])
def test_column_names_follow_the_profile(name):
    with pytest.raises(ValueError, match="only a-z, 0-9 and _"):
        column(name=name)


def test_the_longest_column_name_is_taken():
    assert column(name="g" * 60).name == "g" * 60


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"key": "Gasto"}, "lower-case words"),
        ({"key": "gasto.csv"}, "lower-case words"),
        ({"key": "g" * 101}, "lower-case words"),
        ({"title": ""}, "the title takes"),
        ({"title": "g" * 101}, "the title takes"),
        ({"description": ""}, "the description takes"),
        ({"description": "g" * 1501}, "the description takes"),
        ({"themes": ()}, "themes are some of AGRI, ECON"),
        ({"themes": ("ECON", "MUNI")}, "themes are some of"),
        ({"periodicity": "mensual"}, "'mensual' is not in the profile"),
        ({"keywords": ("gasto", "¿cuánto?")}, "keywords take"),
        ({"columns": (column(), column())}, "two columns have the same name"),
    ],
)
def test_what_a_dataset_says_of_itself_follows_the_profile(changes, message):
    with pytest.raises(ValueError, match=message):
        definition(**changes)


def test_the_longest_texts_are_taken():
    dataset = definition(key="g" * 100, title="g" * 100, description="g" * 1500)
    assert (len(dataset.key), len(dataset.title), len(dataset.description)) == (100, 100, 1500)


def test_a_time_series_is_a_date_and_then_only_numbers():
    index = DatasetColumn("indice_tiempo", DATE, "Mes.")
    for columns in ((column(),), (index, column(**TEXT, values=lambda ctx: ("a",)))):
        with pytest.raises(ValueError, match="a date first, and then only numbers"):
            definition(columns=columns, time_series=True)
    assert definition(columns=(index, column()), time_series=True).time_series


# What the platform and its dashboards offer. The constructors above already refuse a free
# text; this looks at what is really there.


@pytest.fixture
def installed():
    register_dashboards()
    return registry.all_modules()


def test_no_dataset_on_offer_has_free_text_and_their_addresses_are_unique(installed):
    datasets = [
        *catalogue.PLATFORM_DATASETS,
        *(dataset for module in installed for dataset in module.datasets),
    ]

    assert len(datasets) >= 3
    assert len({dataset.key for dataset in datasets}) == len(datasets)
    for dataset in datasets:
        for entry in dataset.columns:
            if entry.type == STRING:
                sourced = entry.values is not None or (entry.official and dataset.source)
                assert sourced or (entry.kept and dataset.kept_in == "transparency"), entry


def test_every_indicator_can_be_a_column_of_the_history(installed):
    """Their names come from those people read, so two alike would be one column."""
    columns = [
        indicator_column(module, indicator)
        for module in installed
        for indicator in module.indicators
    ]

    assert len(columns) > 30
    for value in ("name", "description", "series"):
        found = [getattr(entry, value) for entry in columns]
        assert len(set(found)) == len(found), value


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Trámites 100 % digitales", "tramites_100_digitales"),
        ("Prestaciones del año", "prestaciones_del_anio"),
        ("Mediana de resolución (días hábiles)", "mediana_de_resolucion_dias_habiles"),
        ("demo.day", "demo_day"),
    ],
)
def test_column_names_are_read_from_the_indicator(text, name):
    assert column_name(text) == name
