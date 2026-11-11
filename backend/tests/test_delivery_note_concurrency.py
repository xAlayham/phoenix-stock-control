"""Confirming delivery notes under real parallel load.

Separate sessions in separate threads, really committing, all starting at the
same moment. These prove the guarantees the rest of the app relies on: stock
never oversold, numbers never skipped or repeated, a note never confirmed
twice, and no deadlocks when notes list the same items in a different order.
"""

from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.models import Customer, DeliveryNote, Item, ItemBalance, StockLedgerEntry, Unit
from app.services import delivery_notes
from app.services.delivery_notes import CustomerRef, LineInput
from app.services.stock import record_receipt
from tests.concurrency import outcome_of, run_in_parallel


@pytest.fixture
def setup(new_session):
    """Returns helpers to create stocked items and draft notes, really committed."""

    def make_items(*stock: str) -> list[int]:
        with new_session() as session:
            kg = session.scalars(select(Unit).where(Unit.code == "KG")).one()
            ids = []
            for code, quantity in enumerate(stock, start=1):
                item = Item(code=code, name_ar="صنف", name_en=f"Item {code}", unit_id=kg.id)
                session.add(item)
                session.flush()
                record_receipt(session, item.id, Decimal(quantity), Decimal("5"))
                ids.append(item.id)
            session.add(Customer(name="Al Noor Trading"))
            session.commit()
            return ids

    def make_draft(*lines: tuple[int, str]) -> int:
        with new_session() as session:
            note = delivery_notes.create_draft(
                session,
                CustomerRef(name="Al Noor Trading"),
                po_number="PO-1",
                lines=[LineInput(item_id, Decimal(qty), Decimal("7")) for item_id, qty in lines],
            )
            session.commit()
            return note.id

    return make_items, make_draft


def confirm_all(new_session, note_ids: list[int]) -> list[str]:
    """Confirm each note in its own thread and transaction, all at once."""
    outcomes: list[str] = []

    def confirm(worker: int) -> None:
        with new_session() as session:
            try:
                delivery_notes.confirm(session, note_ids[worker])
                session.commit()
                outcomes.append("confirmed")
            except Exception as exc:  # noqa: BLE001 - recording which error each worker got
                session.rollback()
                outcomes.append(outcome_of(exc))

    run_in_parallel(len(note_ids), confirm)
    return outcomes


def confirmed_numbers(new_session) -> list[int]:
    with new_session() as session:
        return sorted(
            session.scalars(select(DeliveryNote.number).where(DeliveryNote.number.is_not(None)))
        )


def test_parallel_confirmations_never_oversell(new_session, setup):
    """100 kg in stock, 20 notes of 10 kg confirmed at the same moment."""
    make_items, make_draft = setup
    [item] = make_items("100")
    notes = [make_draft((item, "10")) for _ in range(20)]

    outcomes = confirm_all(new_session, notes)

    assert sorted(outcomes) == ["confirmed"] * 10 + ["insufficient_stock"] * 10
    with new_session() as session:
        balance = session.get(ItemBalance, item)
        assert (balance.quantity, balance.total_value) == (0, 0)


def test_numbers_have_no_gaps_even_when_confirmations_fail(new_session, setup):
    """The 10 failures above must not use up numbers: the 10 successes get 1..10."""
    make_items, make_draft = setup
    [item] = make_items("100")
    notes = [make_draft((item, "10")) for _ in range(20)]

    confirm_all(new_session, notes)

    assert confirmed_numbers(new_session) == list(range(1, 11))


def test_the_same_note_confirmed_by_several_people_at_once(new_session, setup):
    make_items, make_draft = setup
    [item] = make_items("100")
    note = make_draft((item, "10"))

    outcomes = confirm_all(new_session, [note] * 8)

    assert sorted(outcomes) == ["confirmed"] + ["delivery_note_not_draft"] * 7
    with new_session() as session:
        assert session.get(ItemBalance, item).quantity == 90
        deliveries = select(func.count()).where(StockLedgerEntry.entry_type == "delivery")
        assert session.scalar(deliveries) == 1
    assert confirmed_numbers(new_session) == [1]


def test_no_deadlock_when_notes_list_items_in_different_orders(new_session, setup):
    """Half the notes list A then B, half B then A. Locking in line order would
    let one confirmation hold A and wait for B while another holds B and waits
    for A. Locking by item id makes them queue instead."""
    make_items, make_draft = setup
    a, b = make_items("1000", "1000")
    notes = [
        make_draft((a, "1"), (b, "1")) if i % 2 == 0 else make_draft((b, "1"), (a, "1"))
        for i in range(20)
    ]

    outcomes = confirm_all(new_session, notes)

    assert outcomes == ["confirmed"] * 20
    assert confirmed_numbers(new_session) == list(range(1, 21))
    with new_session() as session:
        assert session.get(ItemBalance, a).quantity == 980
        assert session.get(ItemBalance, b).quantity == 980


def test_numbers_are_unique_when_notes_share_no_items(new_session, setup):
    """20 notes for 20 different items share no stock lock, so nothing makes them
    queue except the number counter's own lock. Without it, two confirmations
    could read the same next number."""
    make_items, make_draft = setup
    items = make_items(*["10"] * 20)
    notes = [make_draft((item, "1")) for item in items]

    outcomes = confirm_all(new_session, notes)

    assert outcomes == ["confirmed"] * 20
    assert confirmed_numbers(new_session) == list(range(1, 21))


def run_all(new_session, actions: list) -> list[str]:
    """Run each (callable taking a session) in its own thread and transaction, at once."""
    outcomes: list[str] = []

    def run(worker: int) -> None:
        with new_session() as session:
            try:
                actions[worker](session)
                session.commit()
                outcomes.append("ok")
            except Exception as exc:  # noqa: BLE001 - recording which error each worker got
                session.rollback()
                outcomes.append(outcome_of(exc))

    run_in_parallel(len(actions), run)
    return outcomes


def confirm_now(new_session, note_id: int) -> None:
    with new_session() as session:
        delivery_notes.confirm(session, note_id)
        session.commit()


def test_the_same_note_cancelled_by_several_people_at_once(new_session, setup):
    make_items, make_draft = setup
    [item] = make_items("100")
    note = make_draft((item, "30"))
    confirm_now(new_session, note)

    outcomes = run_all(new_session, [lambda s: delivery_notes.cancel(s, note, "refused")] * 8)

    assert sorted(outcomes) == ["delivery_note_not_confirmed"] * 7 + ["ok"]
    with new_session() as session:
        assert session.get(ItemBalance, item).quantity == 100
        reversals = select(func.count()).where(StockLedgerEntry.entry_type == "delivery_reversal")
        assert session.scalar(reversals) == 1


def test_cancels_and_confirms_together_never_deadlock(new_session, setup):
    """10 cancellations and 10 confirmations at once, all touching items A and B
    in both orders. Cancelling locks in the same order as confirming, so they
    queue instead of deadlocking, and the books still balance afterwards."""
    make_items, make_draft = setup
    a, b = make_items("1000", "1000")

    def mixed(i: int) -> int:
        return make_draft((a, "1"), (b, "2")) if i % 2 == 0 else make_draft((b, "2"), (a, "1"))

    to_cancel = [mixed(i) for i in range(10)]
    for note in to_cancel:
        confirm_now(new_session, note)
    to_confirm = [mixed(i) for i in range(10)]

    outcomes = run_all(
        new_session,
        [lambda s, n=n: delivery_notes.cancel(s, n, "refused") for n in to_cancel]
        + [lambda s, n=n: delivery_notes.confirm(s, n) for n in to_confirm],
    )

    assert outcomes == ["ok"] * 20
    with new_session() as session:
        # 10 confirmed, 10 cancelled: net 10 deliveries of 1 x A and 2 x B
        assert session.get(ItemBalance, a).quantity == 990
        assert session.get(ItemBalance, b).quantity == 980
        for item in (a, b):
            balance = session.get(ItemBalance, item)
            quantity, value = session.execute(
                select(func.sum(StockLedgerEntry.quantity), func.sum(StockLedgerEntry.value)).where(
                    StockLedgerEntry.item_id == item
                )
            ).one()
            assert (balance.quantity, balance.total_value) == (quantity, value)
    assert confirmed_numbers(new_session) == list(range(1, 21))  # cancelled keep their numbers
