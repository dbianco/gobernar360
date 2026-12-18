"""Accounts. Reading needs viewer access; writing, administrator access."""

import uuid

from fastapi import APIRouter
from sqlalchemy import select

from gobernar360.dashboards.communication.access import Admin, Viewer
from gobernar360.dashboards.communication.models import Account
from gobernar360.dashboards.communication.schemas import AccountIn, AccountOut
from gobernar360.platform import usage
from gobernar360.platform.tenant_crud import create_entity, delete_entity, get_or_404, update_entity

router = APIRouter()


@router.get("/accounts")
def list_accounts(ctx: Viewer) -> list[AccountOut]:
    accounts = ctx.db.scalars(select(Account).order_by(Account.kind, Account.label, Account.id))
    return list(usage.listed(ctx.db, Account, list(accounts)))


@router.post("/accounts", status_code=201)
def create_account(payload: AccountIn, ctx: Admin) -> AccountOut:
    account = create_entity(ctx, Account(**payload.model_dump()), payload.model_dump())
    account.uses = 0
    return account


@router.put("/accounts/{account_id}")
def update_account(account_id: uuid.UUID, payload: AccountIn, ctx: Admin) -> AccountOut:
    account = get_or_404(ctx, Account, account_id)
    update_entity(ctx, account, payload.model_dump())
    usage.annotate(ctx.db, Account, [account])
    return account


@router.delete("/accounts/{account_id}", status_code=204)
def delete_account(account_id: uuid.UUID, ctx: Admin) -> None:
    """Only one nobody posted from: the others are deactivated, and still count."""
    delete_entity(ctx, get_or_404(ctx, Account, account_id))
