"""Demo purchases: this year's and the end of last year's, in every state a process can be in.

Suppliers are made up, like everything else: some are of the economic dashboard's demo and the
rest are added to it here. Dates are counted back from today, so there is always a call about
to close, one being evaluated and a delivery that is late.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from gobernar360.dashboards.economic.models import Actor, Sector
from gobernar360.dashboards.procurement.models import (
    ACTIVE,
    AWARD,
    BUDGET_LINE,
    CANCELLED,
    COMPLETE,
    CONTRACT,
    CREATED,
    DIRECT,
    MILESTONE,
    MOVED,
    OFFER,
    PAYMENT,
    PENDING,
    PLANNED,
    PLANNING,
    PROJECT,
    TENDER,
    TERMINATED,
    UNSUCCESSFUL,
    VALID,
    Award,
    Contract,
    ContractMilestone,
    Event,
    Link,
    Offer,
    Payment,
    Settings,
    Tender,
)
from gobernar360.dashboards.projects.models import Project
from gobernar360.platform.clock import LOCAL_TIMEZONE
from gobernar360.platform.subjects import Subject

# Name, sector, CUIT, address, where.
NEW_SUPPLIERS = (
    (
        "Constructora Tres Ríos SRL",
        "Construcción",
        "30700000016",
        "Parque industrial",
        (-62.2962, -32.3601),
    ),
    (
        "Hormigones del Sudeste SA",
        "Construcción",
        "30700000024",
        "Parque industrial",
        (-62.2921, -32.3722),
    ),
    ("Iluminación Pampa SRL", None, "30700000032", "San Martín 512", (-62.3066, -32.3636)),
    ("Ambiental del Centro SA", None, "33788888886", "Av. Centenario 1200", (-62.3061, -32.3688)),
)
BUILDER, CONCRETE, LIGHTS, WASTE = (row[0] for row in NEW_SUPPLIERS)
YARD = "Corralón Sarmiento"
METAL = "Metalúrgica Noetinger SRL"
COOPERATIVE = "Cooperativa de Trabajo El Molino"
BAKERY = "Panadería La Espiga"
FARM = "Agroservicios del Centro"
# Its CUIT is a person's: nothing that leaves the municipality names it.
LATHE = "Tornería Giménez"
PAVED_PROJECT = "Pavimentación de la calle San Martín"
AUTHOR = "Carla Carga"


@dataclass(frozen=True)
class _Deal:
    """An award with its contract. Days are counted back from today, as everywhere here."""

    supplier: str
    value: int
    awarded: int
    status: str = ACTIVE
    description: str = ""
    reference: str = ""
    signed: int | None = None
    ends: int | None = None
    ended: int | None = None
    # (days ago, amount, payment order)
    payments: tuple[tuple[int, int, str], ...] = ()
    # (title, due, met or None)
    milestones: tuple[tuple[str, int, int | None], ...] = ()


@dataclass(frozen=True)
class _Process:
    title: str
    method: str
    category: str
    value: int | None
    # (state, days ago), from the beginning.
    states: tuple[tuple[str, int], ...]
    opens: int | None = None
    closes: int | None = None
    closes_at: time | None = None
    reference: str = ""
    method_details: str = ""
    method_rationale: str = ""
    description: str = ""
    rationale: str = ""
    internal_notes: str = ""
    # (tenderer, amount, days ago, state, note)
    offers: tuple[tuple[str, int, int, str, str], ...] = ()
    deals: tuple[_Deal, ...] = ()
    links: tuple[str, ...] = ()


# The first is the standard's name in Spanish too: nothing to add.
PUBLIC, PRICES = "", "Concurso de precios"
SMALL = "El importe está por debajo del límite de la ordenanza de contrataciones."
TEN = time(10, 0)
# The oldest first: it is how they are numbered.
PROCESSES = (
    _Process(
        "Ampliación del salón de usos múltiples",
        "open",
        "works",
        62_000_000,
        ((PLANNING, 460), (ACTIVE, 430), (COMPLETE, 395)),
        opens=430,
        closes=405,
        closes_at=TEN,
        reference="Licitación Pública 2",
        method_details=PUBLIC,
        rationale="El salón no alcanza para los actos de las escuelas.",
        offers=(
            (BUILDER, 60_400_000, 406, VALID, ""),
            (CONCRETE, 64_900_000, 405, VALID, ""),
        ),
        deals=(
            _Deal(
                BUILDER,
                60_400_000,
                395,
                reference="Contrato 4",
                signed=388,
                ends=200,
                ended=190,
                payments=(
                    (350, 18_000_000, "OP 2210"),
                    (280, 22_000_000, "OP 2874"),
                    (185, 20_400_000, "OP 3402"),
                ),
                milestones=(("Estructura terminada", 290, 284), ("Recepción de obra", 200, 192)),
            ),
        ),
    ),
    _Process(
        "Uniformes para el personal de obras",
        "limited",
        "goods",
        9_500_000,
        ((PLANNING, 410), (ACTIVE, 402), (COMPLETE, 385)),
        opens=402,
        closes=392,
        reference="Expediente 871",
        method_details=PRICES,
        offers=((COOPERATIVE, 9_100_000, 393, VALID, ""),),
        deals=(
            _Deal(
                COOPERATIVE,
                9_100_000,
                385,
                reference="Orden de compra 311",
                signed=384,
                ended=350,
                payments=((349, 9_100_000, "OP 2231"),),
                milestones=(("Entrega completa", 355, 352),),
            ),
        ),
    ),
    _Process(
        "Estudio de suelos del loteo municipal",
        "open",
        "services",
        7_000_000,
        ((PLANNING, 400), (ACTIVE, 390), (CANCELLED, 372)),
        opens=390,
        closes=370,
        method_details=PUBLIC,
        internal_notes="Se canceló porque la Provincia hace el estudio.",
    ),
    _Process(
        "Pavimento de la calle San Martín: diez cuadras",
        "open",
        "works",
        88_000_000,
        ((PLANNING, 260), (PLANNED, 240), (ACTIVE, 225), (COMPLETE, 170)),
        opens=225,
        closes=190,
        closes_at=TEN,
        reference="Licitación Pública 1",
        method_details=PUBLIC,
        description="Pavimento de hormigón con cordón cuneta en diez cuadras.",
        rationale="Es el acceso al centro de salud y se corta cada vez que llueve.",
        internal_notes="Pedir la garantía de cumplimiento antes de firmar.",
        offers=(
            (BUILDER, 84_700_000, 191, VALID, ""),
            (CONCRETE, 91_300_000, 190, VALID, ""),
            (YARD, 79_000_000, 190, "disqualified", "No presentó la garantía de oferta."),
        ),
        deals=(
            _Deal(
                BUILDER,
                84_700_000,
                172,
                reference="Contrato 7",
                signed=160,
                ends=-60,
                payments=(
                    (130, 20_000_000, "OP 188"),
                    (80, 18_500_000, "OP 402"),
                    (25, 16_000_000, "OP 731"),
                ),
                milestones=(
                    ("Movimiento de suelos", 120, 118),
                    ("Cinco cuadras terminadas", 45, 38),
                    ("Ocho cuadras terminadas", 9, None),
                    ("Recepción de obra", -60, None),
                ),
            ),
        ),
        links=(BUDGET_LINE, PROJECT),
    ),
    _Process(
        "Sistema de expedientes electrónicos",
        "open",
        "services",
        14_000_000,
        ((PLANNING, 190), (ACTIVE, 175), (UNSUCCESSFUL, 150)),
        opens=175,
        closes=152,
        method_details=PUBLIC,
        internal_notes="No hubo ofertas. Conviene volver a llamar con menos requisitos.",
    ),
    _Process(
        "Cubiertas para camiones y motoniveladora",
        "limited",
        "goods",
        12_800_000,
        ((PLANNING, 128), (ACTIVE, 120), (COMPLETE, 101)),
        opens=120,
        closes=108,
        method_details=PRICES,
        offers=(
            (FARM, 12_350_000, 109, VALID, ""),
            (METAL, 12_900_000, 108, VALID, ""),
        ),
        deals=(
            _Deal(
                FARM,
                12_350_000,
                101,
                reference="Orden de compra 74",
                signed=100,
                ended=70,
                payments=((68, 12_350_000, "OP 455"),),
                milestones=(("Entrega completa", 75, 77),),
            ),
        ),
    ),
    _Process(
        "Arena y cemento para veredas",
        DIRECT,
        "goods",
        2_150_000,
        ((COMPLETE, 84),),
        method_rationale=SMALL,
        deals=(
            _Deal(
                YARD,
                2_150_000,
                84,
                reference="Orden de compra 81",
                signed=84,
                ended=76,
                payments=((75, 2_150_000, "OP 470"),),
            ),
        ),
    ),
    _Process(
        "Reparación del portón del corralón",
        DIRECT,
        "services",
        480_000,
        ((COMPLETE, 52),),
        method_rationale=SMALL,
        deals=(_Deal(LATHE, 480_000, 52),),
    ),
    _Process(
        "Refrigerios para las colonias de vacaciones",
        DIRECT,
        "goods",
        1_320_000,
        ((COMPLETE, 31),),
        method_rationale=SMALL,
        deals=(_Deal(BAKERY, 1_320_000, 31),),
    ),
    _Process(
        "Camioneta para la guardia urbana",
        "limited",
        "goods",
        46_000_000,
        ((PLANNING, 60), (ACTIVE, 40)),
        opens=40,
        closes=8,
        reference="Licitación Privada 3",
        method_details="Licitación privada",
        rationale="La actual tiene quince años y pasa más tiempo en el taller que en la calle.",
        internal_notes="La comisión propone a la de mejor garantía.",
        offers=(
            (FARM, 45_200_000, 9, VALID, "Garantía de tres años."),
            (METAL, 44_800_000, 8, VALID, "Garantía de un año."),
        ),
        deals=(_Deal(FARM, 45_200_000, 3, status=PENDING),),
    ),
    _Process(
        "Luminarias LED para el barrio Norte",
        "open",
        "goods",
        38_500_000,
        ((PLANNING, 45), (PLANNED, 35), (ACTIVE, 24)),
        opens=24,
        closes=-2,
        closes_at=TEN,
        reference="Licitación Pública 4",
        method_details=PUBLIC,
        description="Ciento veinte luminarias de 100 W con su brazo.",
        rationale="Gastan la mitad que las de sodio y se ve mejor.",
        offers=((LIGHTS, 37_900_000, 1, VALID, ""),),
    ),
    _Process(
        "Recolección y disposición de residuos",
        "selective",
        "services",
        390_000_000,
        ((PLANNING, 30), (ACTIVE, 12)),
        opens=12,
        closes=-18,
        closes_at=time(11, 30),
        reference="Licitación Pública 5",
        method_details="Licitación pública con precalificación",
        rationale="El contrato actual vence a fin de año.",
    ),
    _Process(
        "Equipamiento para el centro de salud",
        "open",
        "goods",
        27_000_000,
        ((PLANNING, 20), (PLANNED, 6)),
        opens=-10,
        closes=-35,
        method_details=PUBLIC,
        rationale="Un ecógrafo y dos camillas para la guardia.",
    ),
    _Process(
        "Juegos para la plaza del barrio Sur",
        "limited",
        "goods",
        None,
        ((PLANNING, 4),),
        method_details=PRICES,
        internal_notes="Falta que Obras pase la lista.",
    ),
)


def _fuel(first: date, today: date) -> _Process | None:
    """The fuel of a year, called for at the end of the one before and awarded in its first days:
    every year has something bought from January on. None until then."""

    def ago(day: int) -> int:
        return (today - first).days - day

    if ago(8) < 0:
        return None
    return _Process(
        "Combustible para los vehículos municipales",
        "open",
        "goods",
        34_000_000,
        ((PLANNING, ago(-40)), (ACTIVE, ago(-25)), (COMPLETE, ago(8))),
        opens=ago(-25),
        closes=ago(2),
        closes_at=TEN,
        method_details=PUBLIC,
        rationale="La provisión de todo el año, para no comprar cada vez.",
        offers=(
            (FARM, 33_200_000, ago(2), VALID, ""),
            (YARD, 35_600_000, ago(1), VALID, ""),
        ),
        deals=(_Deal(FARM, 33_200_000, ago(8)),),
    )


class _Seeder:
    def __init__(self, db: Session, municipality_id: uuid.UUID, today: date) -> None:
        self.db, self.municipality_id, self.today = db, municipality_id, today
        self.tender: Tender | None = None

    def add(self, entity):
        entity.municipality_id = self.municipality_id
        self.db.add(entity)
        self.db.flush()
        return entity

    def day(self, ago: int | None) -> date | None:
        return None if ago is None else self.today - timedelta(days=ago)

    def moment(self, ago: int, step: int) -> datetime:
        """When it was typed: the same day, one thing after another."""
        at = datetime.combine(self.day(ago), time(9, 0), LOCAL_TIMEZONE)
        return at + timedelta(minutes=step)

    def suppliers(self, processes: list[_Process]) -> dict[str, Subject]:
        sectors = {row.name: row.id for row in self.db.scalars(select(Sector))}
        actors = {row.name: row for row in self.db.scalars(select(Actor))}
        for name, sector, cuit, address, place in NEW_SUPPLIERS:
            if name not in actors:
                actors[name] = self.add(
                    Actor(
                        name=name,
                        sector_id=sectors.get(sector),
                        cuit=cuit,
                        address=address,
                        location={"type": "Point", "coordinates": list(place)},
                    )
                )
        # An older demo database may have renamed one: another takes its place.
        spare = actors[BUILDER]
        names = {deal.supplier for process in processes for deal in process.deals}
        names |= {offer[0] for process in processes for offer in process.offers}
        return {
            name: Subject("economic", "actor", str(actors.get(name, spare).id)) for name in names
        }

    def event(self, target: str, action: str, target_id: uuid.UUID, ago: int, step: int, **fields):
        party = fields.pop("party", None)
        event = Event(
            tender_id=self.tender.id,
            happened_at=self.moment(ago, step),
            author=AUTHOR,
            target=target,
            action=action,
            target_id=target_id,
            changes=[
                {"field": name, "before": None, "after": value}
                for name, value in fields.pop("told", {}).items()
            ],
            **fields,
        )
        event.subject = party
        self.add(event)

    def process(self, number: int, row: _Process, suppliers: dict, links: dict) -> None:
        last = row.states[-1]
        self.tender = self.add(
            Tender(
                number=number,
                year=self.day(last[1]).year,
                reference=row.reference and f"{row.reference}/{self.day(last[1]).year}",
                title=row.title,
                description=row.description,
                status=last[0],
                method=row.method,
                method_details=row.method_details,
                method_rationale=row.method_rationale,
                category=row.category,
                currency="ARS",
                value=row.value,
                rationale=row.rationale,
                opens_on=self.day(row.opens),
                closes_on=self.day(row.closes),
                closes_at=row.closes_at,
                internal_notes=row.internal_notes,
            )
        )
        for role in row.links:
            if role in links:
                link = Link(tender_id=self.tender.id, role=role)
                link.subject = links[role]
                self.add(link)
        for step, (status, ago) in enumerate(row.states):
            action = MOVED if step else CREATED
            # The last thing of its day: it is closed once all is loaded.
            self.event(
                TENDER,
                action,
                self.tender.id,
                ago,
                50 if step else 0,
                status=status,
                date=self.day(ago),
            )
        for offer in row.offers:
            self.offer(*offer, suppliers)
        for deal in row.deals:
            self.deal(deal, suppliers[deal.supplier])

    def offer(self, tenderer, amount, ago, status, notes, suppliers) -> None:
        offer = Offer(
            tender_id=self.tender.id,
            received_on=self.day(ago),
            amount=Decimal(amount),
            status=status,
            notes=notes,
        )
        offer.subject = suppliers[tenderer]
        self.add(offer)
        told = {"amount": f"{offer.amount:.2f}"}
        self.event(OFFER, CREATED, offer.id, ago, 5, party=offer.subject, told=told)

    def deal(self, deal: _Deal, supplier: Subject) -> None:
        award = Award(
            tender_id=self.tender.id,
            description=deal.description,
            status=deal.status,
            date=self.day(deal.awarded),
            value=Decimal(deal.value),
            took_effect=deal.status == ACTIVE,
        )
        award.subject = supplier
        self.add(award)
        self.event(
            AWARD,
            CREATED,
            award.id,
            deal.awarded,
            10,
            party=supplier,
            status=deal.status,
            date=award.date,
            told={"value": f"{award.value:.2f}"},
        )
        if deal.signed is not None:
            self.contract(deal, award)

    def contract(self, deal: _Deal, award: Award) -> None:
        contract = self.add(
            Contract(
                award_id=award.id,
                reference=f"{deal.reference}/{self.day(deal.signed).year}",
                status=ACTIVE if deal.ended is None else TERMINATED,
                signed_on=self.day(deal.signed),
                starts_on=self.day(deal.signed),
                ends_on=self.day(deal.ends),
                ended_on=self.day(deal.ended),
                value=award.value,
            )
        )
        label = contract.reference
        told = {"value": f"{contract.value:.2f}"}
        self.event(CONTRACT, CREATED, contract.id, deal.signed, 15, label=label, told=told)
        for ago, amount, reference in deal.payments:
            payment = self.add(
                Payment(
                    contract_id=contract.id,
                    date=self.day(ago),
                    amount=Decimal(amount),
                    reference=reference,
                )
            )
            told = {"date": payment.date.isoformat(), "amount": f"{payment.amount:.2f}"}
            self.event(PAYMENT, CREATED, payment.id, ago, 20, label=reference, told=told)
        for title, due, met in deal.milestones:
            milestone = self.add(
                ContractMilestone(
                    contract_id=contract.id,
                    title=title,
                    due_on=self.day(due),
                    met_on=self.day(met),
                )
            )
            told = {"due_on": milestone.due_on.isoformat()}
            self.event(MILESTONE, CREATED, milestone.id, deal.signed, 25, label=title, told=told)
        if deal.ended is not None:
            self.event(
                CONTRACT,
                MOVED,
                contract.id,
                deal.ended,
                30,
                label=label,
                status=TERMINATED,
                date=contract.ended_on,
            )


def seed_procurement(db: Session, municipality_id: uuid.UUID, today: date) -> None:
    """The purchases, with their suppliers. One is for a project of the demo and is charged to
    the same budget line."""
    seeder = _Seeder(db, municipality_id, today)
    fuels = [_fuel(date(year, 1, 1), today) for year in (today.year - 1, today.year)]
    processes = sorted(
        [*PROCESSES, *(fuel for fuel in fuels if fuel is not None)],
        key=lambda process: -process.states[0][1],
    )
    suppliers = seeder.suppliers(processes)
    links = {}
    project = db.scalar(select(Project).where(Project.name == PAVED_PROJECT).limit(1))
    if project is not None:
        links[PROJECT] = Subject("projects", "project", str(project.id))
        if project.subject is not None:
            links[BUDGET_LINE] = project.subject
    for number, row in enumerate(processes, start=1):
        seeder.process(number, row, suppliers, links)
    seeder.add(
        Settings(
            last_number=len(processes),
            buyer_name="Municipalidad de Noetinger",
            buyer_tax_id="30999999995",
        )
    )
