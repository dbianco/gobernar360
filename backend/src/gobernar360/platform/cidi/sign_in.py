"""Whether people can sign in with a CiDi account, and who somebody who did is to us.

Of the CUIL only a fingerprint is kept: the same for the same person, and of no use to know who they
are without the installation's key (`core.secrets.fingerprint`). Members have one for the whole
platform, since an account is; a resident has a different one in each municipality.
"""

import uuid

from sqlalchemy.orm import Session

from gobernar360.core import secrets
from gobernar360.core.errors import cidi_not_ready, cidi_sign_in_unavailable
from gobernar360.platform import cidi
from gobernar360.platform.cidi import connection
from gobernar360.platform.resident_notice_models import APPROVED


def is_available() -> bool:
    """Whether this installation can: it reaches CiDi, and has a key to tell people apart."""
    return cidi.identity_port() is not None and secrets.is_available()


def check_ready(db: Session) -> None:
    """Refuse to turn it on where it would not work: each municipality adheres by itself."""
    if not is_available():
        raise cidi_sign_in_unavailable()
    adhesion = connection.find(db)
    if adhesion is None or adhesion.adhesion_state != APPROVED:
        raise cidi_not_ready([connection.ADHESION])


def of_member(cuil: str) -> str:
    return secrets.fingerprint(cuil, "member")


def of_resident(cuil: str, municipality_id: uuid.UUID) -> str:
    return secrets.fingerprint(cuil, f"resident {municipality_id}")
