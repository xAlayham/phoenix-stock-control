from datetime import timedelta

import pytest
from sqlalchemy import func, select, text

from app import seed as seed_module
from app.models import Customer, Item, ItemBalance, StockLedgerEntry, User
from app.security import verify_password
from app.seed import DEV_PASSWORD, DEV_USERNAME, ITEMS, SeedError, check_can_seed, seed
from app.services.stock import business_today


def test_seed_creates_the_sample_items_and_customers(session):
    seed(session)

    codes = session.scalars(select(Item.code).order_by(Item.code)).all()
    assert codes == list(range(1, len(ITEMS) + 1))
    assert session.scalar(select(func.count()).select_from(Customer)) == 6
    assert session.scalar(select(func.count()).where(Customer.is_active.is_(False))) == 1


def test_seed_creates_a_dev_admin_once(session):
    seed(session)
    session.execute(text("TRUNCATE stock_ledger_entries, item_balances, items, customers CASCADE"))
    seed(session)  # into a database whose items were wiped by hand: no second admin

    admin = session.scalars(select(User).where(User.username == DEV_USERNAME)).one()
    assert admin.role.name == "admin"
    assert verify_password(admin.password_hash, DEV_PASSWORD)


def test_seeded_balances_match_the_ledger(session):
    seed(session)

    for balance in session.scalars(select(ItemBalance)):
        quantity, value = session.execute(
            select(func.sum(StockLedgerEntry.quantity), func.sum(StockLedgerEntry.value)).where(
                StockLedgerEntry.item_id == balance.item_id
            )
        ).one()
        assert (balance.quantity, balance.total_value) == (quantity, value)


def test_some_seeded_items_are_low_on_stock_and_some_are_not(session):
    """So the low-stock highlight has something to show while developing."""
    seed(session)

    rows = session.execute(
        select(Item.code, ItemBalance.quantity < Item.min_stock_level).join(
            ItemBalance, ItemBalance.item_id == Item.id
        )
    ).all()
    low = {code for code, is_low in rows if is_low}
    assert low == {3, 6}  # anise starts low; green coriander drops low after spoiling


def test_seeded_movements_are_dated_in_the_past(session):
    seed(session)

    dates = session.scalars(select(StockLedgerEntry.occurred_on)).all()
    assert min(dates) == business_today() - timedelta(days=60)
    assert max(dates) < business_today()


def test_seed_refuses_a_database_that_already_has_items(session, create_item):
    create_item()

    with pytest.raises(SeedError, match="already has items"):
        check_can_seed(session, reset=False)

    check_can_seed(session, reset=True)  # allowed when wiping first


def test_seed_refuses_production(session, monkeypatch):
    monkeypatch.setattr(seed_module.settings, "environment", "production")

    with pytest.raises(SeedError, match="production"):
        check_can_seed(session, reset=True)
