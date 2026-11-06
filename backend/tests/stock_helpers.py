"""Shortcuts for stock API calls, shared by the stock test files."""

from decimal import Decimal

from sqlalchemy import func, select

from app.models import StockLedgerEntry


def opening(client, item_id, quantity, unit_cost, **extra):
    return client.post(
        f"/items/{item_id}/opening-stock",
        json={"quantity": quantity, "unit_cost": unit_cost} | extra,
    )


def receive(client, item_id, quantity, unit_cost, **extra):
    return client.post(
        f"/items/{item_id}/receipts", json={"quantity": quantity, "unit_cost": unit_cost} | extra
    )


def adjust(client, item_id, quantity, note="Stock count", **extra):
    return client.post(
        f"/items/{item_id}/adjustments", json={"quantity": quantity, "note": note} | extra
    )


def ledger_totals(session, item_id):
    """(quantity, value) summed straight from the ledger, for checking the cached balance."""
    return session.execute(
        select(func.sum(StockLedgerEntry.quantity), func.sum(StockLedgerEntry.value)).where(
            StockLedgerEntry.item_id == item_id
        )
    ).one()


def stock_of(client, item_id):
    response = client.get(f"/items/{item_id}/stock")
    assert response.status_code == 200, response.text
    body = response.json()
    return {
        "quantity": Decimal(body["quantity"]),
        "total_value": Decimal(body["total_value"]),
        "average_cost": None if body["average_cost"] is None else Decimal(body["average_cost"]),
    }
