"""Response and request shapes shared by the platform routers."""

import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from gobernar360.core.security import normalize_email

MIN_PASSWORD_LENGTH = 10


def valid_email(raw: str) -> str:
    email = normalize_email(raw)
    local, _, domain = email.partition("@")
    if not local or "." not in domain or " " in email or "@" in domain:
        raise ValueError("must be a valid email address")
    return email


Email = Annotated[str, Field(max_length=320), AfterValidator(valid_email)]
Password = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=200)]
FullName = Annotated[str, Field(min_length=1, max_length=200)]
# Digits and the usual separators, e.g. "+54 9 3472 15-123456"; empty when not given.
Phone = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=50, pattern=r"^[0-9+()\-. ]*$")
]
GrantLevel = Literal["viewer", "editor", "admin"]


class OrmModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserOut(OrmModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str
    is_platform_operator: bool


class MunicipalityOut(OrmModel):
    id: uuid.UUID
    name: str
    slug: str
    kind: str


class MembershipOut(OrmModel):
    municipality: MunicipalityOut
    is_admin: bool
    manages_open_data: bool


class DashboardAccessOut(BaseModel):
    key: str
    level: str


class Me(BaseModel):
    user: UserOut
    # False for an account that only signs in through single sign-on or was never activated.
    has_password: bool
    # Municipalities the user can work in now; suspended ones are listed apart.
    memberships: list[MembershipOut]
    active_municipality_id: uuid.UUID | None
    dashboards: list[DashboardAccessOut]
    suspended_municipalities: list[MunicipalityOut]
    # The look the active municipality chose; the default one when there is no active one.
    theme: str
