"""What the tests of the open-data catalogue share: a dashboard that offers a dataset, known
only to them, and the steps an administrator takes to publish."""

from contextlib import contextmanager
from datetime import UTC, date, datetime

from fastapi import APIRouter

from gobernar360.dashboards import registry
from gobernar360.dashboards.registry import DashboardModule, IndicatorDefinition
from gobernar360.platform.geo.models import ReferenceFeature
from gobernar360.platform.models import IndicatorSnapshot
from gobernar360.platform.open_data.contract import (
    DATE,
    INTEGER,
    NUMBER,
    STRING,
    DatasetColumn,
    DatasetContent,
    DatasetDefinition,
)
from tests.conftest import demo_summary
from tests.factories import admin_session, login, make_membership, make_municipality, make_user

TODAY = date(2026, 11, 20)
IMPORTED = datetime(2026, 11, 1, 13, 0, tzinfo=UTC)
PUBLICATION = "/api/publication"
OPEN_DATA = f"{PUBLICATION}/open-data"
PUBLIC = "/api/public"
HISTORY = "indicadores-mensuales"
SCHOOLS = "establecimientos-educativos"
HEALTH = "establecimientos-de-salud"
CATALOG = {
    "title": "Datos abiertos de Noetinger",
    "description": "Lo que publica el municipio.",
    "publisher_name": "Municipalidad de Noetinger",
    "publisher_email": "transparencia@noetinger.gob.ar",
    "license": "CC-BY-4.0",
}
AREAS = ("Obras", "Salud")
BUDGET = [(date(2026, 3, 31), "Obras", 12, 1500.5), (date(2026, 3, 31), "Salud", 3, 0.00001)]


class DemoDataset:
    """A dataset of a dashboard whose rows each test sets."""

    key = "presupuesto-por-area"

    def __init__(self):
        self.rows = list(BUDGET)
        self.modified = datetime(2026, 4, 2, 13, 30, tzinfo=UTC)

    def query(self, ctx, today):
        return DatasetContent(
            rows=self.rows,
            modified=self.modified,
            temporal=(date(2026, 1, 1), date(2026, 3, 31)),
        )

    @property
    def definition(self):
        return DatasetDefinition(
            key=self.key,
            title="Presupuesto por área",
            description="Gasto de cada área.",
            themes=("ECON", "GOVE"),
            periodicity="R/P3M",
            keywords=("presupuesto",),
            columns=(
                DatasetColumn("corte", DATE, "Último día del trimestre."),
                DatasetColumn("area", STRING, "Área del municipio.", values=lambda ctx: AREAS),
                DatasetColumn("contratos", INTEGER, "Contratos firmados.", count=True),
                DatasetColumn("gasto", NUMBER, "Gasto.", units="Pesos", count=False),
            ),
            query=self.query,
        )


@contextmanager
def budget_dashboard():
    """Installs a made-up dashboard `budget` for as long as a test lasts, over the real one."""
    dataset = DemoDataset()
    installed = registry.get_module("budget")
    registry.unregister("budget")  # the made-up one goes last, as the tests expect
    registry.register(
        DashboardModule(
            key="budget",
            name="Presupuesto",
            router=APIRouter(),
            get_summary=demo_summary,
            indicators=(IndicatorDefinition("budget.day", aggregate=True, name="Día"),),
            datasets=(dataset.definition,),
        )
    )
    try:
        yield dataset
    finally:
        # The real Budget dashboard is installed in the app: put it back.
        registry.unregister("budget")
        if installed is not None:
            registry.register(installed)


def add(*rows):
    with admin_session() as session, session.begin():
        session.add_all(rows)


def admin(client, name="Noetinger", email="ana@noetinger.test", enable=("demo",)):
    municipality = make_municipality(name)
    make_membership(make_user(email), municipality, admin=True, enable=list(enable))
    login(client, email)
    return municipality


def turn_on(client, slug="noetinger", threshold=5, enabled=True):
    body = {"enabled": enabled, "slug": slug, "small_count_threshold": threshold}
    return client.put(f"{PUBLICATION}/settings", json=body)


def publish(client, key, published=True):
    return client.put(f"{OPEN_DATA}/datasets/{key}", json={"published": published})


def publish_indicator(client, key="demo.day", published=True):
    client.put(f"{PUBLICATION}/dashboards/{key.split('.')[0]}", json={"published": True})
    return client.put(f"{PUBLICATION}/indicators/{key}", json={"published": published})


def open_catalog(client, threshold=5, **kwargs):
    """A municipality with its page on and its catalogue presented, still without datasets."""
    municipality = admin(client, **kwargs)
    turn_on(client, slug=municipality.slug, threshold=threshold)
    assert client.put(f"{OPEN_DATA}/catalog", json=CATALOG).status_code == 200
    return municipality


def snapshot(municipality, year, month, value, key="demo.day", taken_at=None):
    """What the snapshot command would have recorded at the close of a month."""
    dates = {} if taken_at is None else {"taken_at": taken_at}
    add(
        IndicatorSnapshot(
            municipality_id=municipality.id,
            dashboard_key=key.split(".")[0],
            indicator_key=key,
            year=year,
            month=month,
            value=value,
            **dates,
        )
    )


def facility(municipality, layer="schools", source_id="1", name="ESCUELA ALEM", **properties):
    """A public facility as `import-idecor` leaves it."""
    return ReferenceFeature(
        municipality_id=municipality.id,
        layer=layer,
        source_id=source_id,
        name=name,
        properties={"address": "SARMIENTO 152", "sector": "Estatal"} | properties,
        location={"type": "Point", "coordinates": [-62.3055, -32.3661]},
        source_url="https://idecor.test",
        imported_at=IMPORTED,
    )
