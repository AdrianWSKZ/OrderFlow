from copy import deepcopy
from datetime import datetime, timedelta

import pytest

from orders import (
    cancel_order,
    change_order_status,
    validate_order_cancellation,
)


NOW = datetime(2026, 1, 1, 12, 0, 0)


def make_order(status, age_seconds=0, payment_method="CARD"):
    return {
        "id": "ORD-0001",
        "customer_id": "CUS-001",
        "status": status,
        "created_at": (
            NOW - timedelta(seconds=age_seconds)
        ).isoformat(),
        "payment_method": payment_method,
        "delivery_method": "COURIER",
        "items": [
            {
                "product_id": "PRD-001",
                "quantity": 2,
                "unit_price": 50.0,
            }
        ],
        "total": 100.0,
    }


@pytest.mark.parametrize(
    "status,age_seconds",
    [
        ("NEW", 86400),
        ("PAID", 1799),
        ("PAID", 1800),
        ("PROCESSING", 899),
        ("PROCESSING", 900),
    ],
)
def test_allowed_cancellation(status, age_seconds):
    order = make_order(status, age_seconds)
    expected = deepcopy(order)
    expected["status"] = "CANCELLED"

    assert cancel_order(order, True, NOW) is True
    assert order == expected


@pytest.mark.parametrize(
    "status,age_seconds",
    [
        ("PAID", 1801),
        ("PROCESSING", 901),
        ("SHIPPED", 0),
        ("DELIVERED", 0),
        ("CANCELLED", 0),
        ("UNKNOWN", 0),
    ],
)
def test_forbidden_cancellation(status, age_seconds):
    order = make_order(status, age_seconds)
    original = deepcopy(order)

    with pytest.raises(ValueError):
        cancel_order(order, True, NOW)

    assert order == original


@pytest.mark.parametrize(
    "status", ["NEW", "PAID", "PROCESSING"]
)
def test_cancellation_declined(status):
    order = make_order(status)
    original = deepcopy(order)

    assert cancel_order(order, False, NOW) is False
    assert order == original


@pytest.mark.parametrize(
    "status", ["PAID", "PROCESSING"]
)
@pytest.mark.parametrize(
    "created_at",
    [
        None,
        "incorrect-date",
        "2026-01-01T12:00:01",
    ],
)
def test_invalid_creation_date(status, created_at):
    order = make_order(status)
    order["created_at"] = created_at
    original = deepcopy(order)

    with pytest.raises(ValueError):
        cancel_order(order, True, NOW)

    assert order == original


@pytest.mark.parametrize(
    "status", ["PAID", "PROCESSING"]
)
def test_missing_creation_date(status):
    order = make_order(status)
    del order["created_at"]

    with pytest.raises(ValueError):
        cancel_order(order, True, NOW)


@pytest.mark.parametrize(
    "payment_method",
    ["CARD", "TRANSFER", "CASH_ON_DELIVERY"],
)
def test_payment_method_does_not_block_cancellation(
    payment_method,
):
    order = make_order("PAID", 60, payment_method)

    assert cancel_order(order, True, NOW) is True


@pytest.mark.parametrize(
    "status,limit",
    [("PAID", 1800), ("PROCESSING", 900)],
)
def test_time_rechecked_after_confirmation(status, limit):
    order = make_order(status, limit)
    original = deepcopy(order)

    validate_order_cancellation(order, NOW)

    with pytest.raises(ValueError):
        cancel_order(
            order, True, NOW + timedelta(seconds=1)
        )

    assert order == original


def test_standard_status_change_cannot_cancel():
    order = make_order("NEW")

    with pytest.raises(ValueError):
        change_order_status(order, "CANCELLED")

    assert order["status"] == "NEW"


def test_cancelled_order_cannot_change_status():
    order = make_order("CANCELLED")

    with pytest.raises(ValueError):
        change_order_status(order, "NEW")

    assert order["status"] == "CANCELLED"


def test_existing_standard_transition_remains_available():
    order = make_order("DELIVERED")

    change_order_status(order, "NEW")

    assert order["status"] == "NEW"