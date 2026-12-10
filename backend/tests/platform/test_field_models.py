"""Tables of field visits, inspections and photos."""

import datetime as dt
import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from gobernar360.platform.field_models import FieldInspection, FieldPhoto, FieldVisit
from tests.factories import admin_session, make_municipality, make_user

SUBJECT = {"subject_dashboard": "projects", "subject_kind": "project", "subject_ref": "x"}


def test_a_visit_has_a_known_state():
    municipality = make_municipality()
    user = make_user("ana@noetinger.test")
    with pytest.raises(IntegrityError):
        with admin_session() as session, session.begin():
            session.add(
                FieldVisit(
                    municipality_id=municipality.id,
                    assignee_id=user.id,
                    position=0,
                    state="bogus",
                    **SUBJECT,
                )
            )


def test_an_inspection_and_its_photo_keep_the_ids_they_are_given():
    municipality = make_municipality()
    user = make_user("ana@noetinger.test")
    inspection_id, photo_id = uuid.uuid4(), uuid.uuid4()
    now = dt.datetime.now(dt.UTC)
    with admin_session() as session, session.begin():
        session.add(
            FieldInspection(
                id=inspection_id,
                municipality_id=municipality.id,
                inspector_id=user.id,
                recorded_at=now,
                received_at=now,
                **SUBJECT,
            )
        )
        session.flush()
        session.add(
            FieldPhoto(
                id=photo_id,
                municipality_id=municipality.id,
                inspection_id=inspection_id,
                position=0,
                body=b"x",
            )
        )
    with admin_session() as session:
        assert session.get(FieldInspection, inspection_id).note == ""
        assert session.get(FieldPhoto, photo_id).position == 0
