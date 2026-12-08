"""Demo road incidents and fines: two years of a small town, made up from a fixed seed."""

import random
import uuid
from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from gobernar360.dashboards.traffic.models import FineCount, Incident, Infraction
from gobernar360.platform.clock import LOCAL_TIMEZONE

SEED = 25
DAYS = 700
INCIDENTS = 74
# Corner, where it is, and how much of what happens, happens there. The last is not on the map yet.
CORNERS = (
    ("Acceso norte y Ruta 3", (-62.3111, -32.3561), 7),
    ("San Martín y Belgrano", (-62.3118, -32.3656), 5),
    ("Bv. Centenario y Rivadavia", (-62.3098, -32.3668), 4),
    ("Mitre y 25 de Mayo", (-62.3142, -32.3662), 2),
    ("Sarmiento y Colón", (-62.3079, -32.3648), 2),
    ("Camino rural al este, km 4", (-62.2701, -32.3702), 2),
    ("", None, 1),
)
# Kind, vehicles, how often, and what was written about it.
EVENTS = (
    ("collision", ["car", "motorcycle"], 8, "La moto circulaba por la derecha. Calzada seca."),
    ("collision", ["car"], 4, "No se respetó la prioridad de paso en la esquina."),
    ("collision", ["car", "pickup"], 3, "Daños materiales solamente."),
    ("collision", ["car", "truck"], 2, "El camión salía de la zona de silos."),
    ("collision", ["motorcycle", "bicycle"], 2, "Poca luz en la cuadra."),
    ("run_over", ["car"], 2, "Cruce fuera de la senda peatonal."),
    ("fall", ["motorcycle"], 4, "Pérdida de control sobre ripio suelto."),
    ("fall", ["bicycle"], 2, ""),
    ("other", ["farm"], 1, "Maquinaria agrícola sin señalización."),
)
HOURS = (2, 7, 7, 8, 12, 12, 13, 16, 17, 18, 18, 19, 20, 21, 23)
# Name, fines a month, and how much they change in a month.
INFRACTIONS = (
    ("Exceso de velocidad", 22, 0.98),
    ("Falta de casco", 31, 0.95),
    ("Estacionamiento indebido", 17, 1.01),
    ("Falta de cinturón de seguridad", 12, 1.0),
    ("Alcoholemia positiva", 4, 0.99),
    ("Falta de documentación", 9, 1.0),
)
FINE_MONTHS = 24


def _loaded(day: date) -> dict[str, datetime]:
    """As if loaded the same day: figures of past days only count what there was."""
    return {"created_at": datetime.combine(day, time(10), LOCAL_TIMEZONE)}


def seed_traffic(db: Session, municipality_id: uuid.UUID, today: date) -> None:
    rng = random.Random(SEED)
    mine = {"municipality_id": municipality_id}
    # Two of them this month or the last one, whatever the day.
    days = [6, 19, *(round(DAYS * rng.random()) for _ in range(INCIDENTS - 2))]
    for ago in sorted(days):
        address, place, _ = rng.choices(CORNERS, [corner[2] for corner in CORNERS])[0]
        kind, vehicles, _, told = rng.choices(EVENTS, [event[2] for event in EVENTS])[0]
        harmful = kind in ("run_over", "fall") or "motorcycle" in vehicles
        injured = rng.choices((0, 1, 2), (2, 6, 1) if harmful else (7, 2, 1))[0]
        day = today - timedelta(days=ago)
        near = place and [round(axis + rng.uniform(-0.0002, 0.0002), 6) for axis in place]
        db.add(
            Incident(
                **mine,
                **_loaded(day),
                date=day,
                time=f"{rng.choice(HOURS):02d}:{rng.randrange(0, 60, 5):02d}",
                kind=kind,
                injured=injured,
                killed=0,
                vehicles=vehicles,
                address=address,
                circumstances=told,
                location=near and {"type": "Point", "coordinates": near},
            )
        )
    # More than a year ago, so that this year's figure is better than the last one's.
    day = today - timedelta(days=520)
    db.add(
        Incident(
            **mine,
            **_loaded(day),
            date=day,
            time=None,
            kind="collision",
            injured=2,
            killed=1,
            vehicles=["pickup", "truck"],
            address=CORNERS[0][0],
            circumstances="Choque frontal con niebla.",
            location={"type": "Point", "coordinates": list(CORNERS[0][1])},
        )
    )
    this_month = today.year * 12 + today.month - 1
    for name, typical, change in INFRACTIONS:
        infraction = Infraction(**mine, id=uuid.uuid4(), name=name)
        db.add(infraction)
        db.flush()
        for number in range(FINE_MONTHS):
            index = this_month - FINE_MONTHS + number
            count = round(typical * change**number * rng.uniform(0.75, 1.25))
            db.add(
                FineCount(
                    **mine,
                    infraction_id=infraction.id,
                    year=index // 12,
                    month=index % 12 + 1,
                    count=count,
                )
            )
    db.flush()
