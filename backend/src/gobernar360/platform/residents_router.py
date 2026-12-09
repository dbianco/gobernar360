"""What a resident who signed in with CiDi reaches. Every route here asks for a `Resident`, which
`tests/platform/test_residents.py` checks."""

from datetime import datetime

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from gobernar360.platform import residents
from gobernar360.platform.public_router import limit_rate
from gobernar360.platform.residents import Resident

router = APIRouter(prefix="/resident/{slug}", tags=["resident"], dependencies=[Depends(limit_rate)])


class ResidentOut(BaseModel):
    """What is known of them: how sure CiDi is, and their name when it verified it."""

    slug: str
    name: str
    level: int
    # Empty unless their identity is verified.
    full_name: str
    expires_at: datetime


@router.get("/session")
def read_session(resident: Resident) -> ResidentOut:
    return ResidentOut(
        slug=resident.slug,
        name=resident.name,
        level=resident.level,
        full_name=resident.full_name,
        expires_at=resident.session.expires_at,
    )


@router.delete("/session", status_code=204)
def sign_out(resident: Resident, response: Response) -> None:
    residents.end_session(resident, response)
