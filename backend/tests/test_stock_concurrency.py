"""Stock movements under real parallel load.

The other tests run inside one rolled-back transaction, so they can't show what
happens when several connections move the same item at the same moment. These
tests use separate sessions in separate threads, with real commits.
"""

import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.errors import AppError
from app.models import Item, ItemBalance, StockLedgerEntry, Unit
from app.services.stock import record_adjustment, record_opening_stock, record_receipt


@pytest.fixture
def new_session(engine: Engine) -> Iterator[Callable[[], Session]]:
    """Sessions that really commit. Everything they create is wiped afterwards."""
    yield sessionmaker(bind=engine)
    with engine.begin() as connection:
        connection.execute(
            text("TRUNCATE stock_ledger_entries, item_balances, items RESTART IDENTITY CASCADE")
        )


@pytest.fixture
def item_id(new_session) -> int:
    with new_session() as session:
        kg = session.scalars(select(Unit).where(Unit.code == "KG")).one()
        item = Item(code=1, name_ar="حمص", name_en="Chickpeas", unit_id=kg.id)
        session.add(item)
        session.commit()
        return item.id


def run_in_parallel(workers: int, task: Callable[[int], None]) -> None:
    """Run task(0..workers-1) in threads that all start at the same moment."""
    start = threading.Barrier(workers)

    def run(worker: int) -> None:
        start.wait()
        task(worker)

    with ThreadPoolExecutor(workers) as pool:
        # list() re-raises any exception from a worker
        list(pool.map(run, range(workers)))


def test_parallel_receipts_lose_no_updates(new_session, item_id):
    workers, receipts_each = 8, 25
    quantity = Decimal("1.5")

    def receive(worker: int) -> None:
        for _ in range(receipts_each):
            with new_session() as session:
                # Each worker pays a different price, so the value checks the cost too
                record_receipt(session, item_id, quantity, Decimal(worker + 1))
                session.commit()

    run_in_parallel(workers, receive)

    with new_session() as session:
        balance = session.get(ItemBalance, item_id)
        entries = session.scalar(select(func.count()).where(StockLedgerEntry.item_id == item_id))
    assert entries == workers * receipts_each
    assert balance.quantity == quantity * workers * receipts_each
    assert balance.total_value == sum(
        quantity * (worker + 1) * receipts_each for worker in range(workers)
    )


def test_parallel_opening_stock_is_recorded_once(new_session, item_id):
    """Two users submitting opening stock at the same moment: one wins, one is refused."""
    workers = 6
    outcomes: list[str] = []
    # Create the balance row up front. Otherwise creating it on the first movement
    # (INSERT ... ON CONFLICT) makes the workers wait for each other by accident,
    # and the test would pass even without the row lock.
    with new_session() as session:
        session.add(ItemBalance(item_id=item_id))
        session.commit()

    def submit_opening(worker: int) -> None:
        with new_session() as session:
            try:
                record_opening_stock(session, item_id, Decimal("100"), Decimal("4"))
                session.commit()
                outcomes.append("recorded")
            except Exception as exc:  # noqa: BLE001 - recording which error each worker got
                outcomes.append(exc.code if isinstance(exc, AppError) else type(exc).__name__)

    run_in_parallel(workers, submit_opening)

    assert sorted(outcomes) == ["opening_stock_not_allowed"] * (workers - 1) + ["recorded"]
    with new_session() as session:
        assert session.get(ItemBalance, item_id).quantity == 100


def test_parallel_withdrawals_never_oversell(new_session, item_id):
    """100 kg in stock, 20 people each take 10 kg at once: exactly 10 succeed."""
    workers = 20
    with new_session() as session:
        record_receipt(session, item_id, Decimal("100"), Decimal("3"))
        session.commit()
    outcomes: list[str] = []

    def withdraw(worker: int) -> None:
        with new_session() as session:
            try:
                record_adjustment(session, item_id, Decimal("-10"), note=f"worker {worker}")
                session.commit()
                outcomes.append("taken")
            except Exception as exc:  # noqa: BLE001 - recording which error each worker got
                outcomes.append(exc.code if isinstance(exc, AppError) else type(exc).__name__)

    run_in_parallel(workers, withdraw)

    assert sorted(outcomes) == ["insufficient_stock"] * 10 + ["taken"] * 10
    with new_session() as session:
        balance = session.get(ItemBalance, item_id)
        assert (balance.quantity, balance.total_value) == (0, 0)
