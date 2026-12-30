from copy import deepcopy
from pathlib import Path

import pytest

import main as app
import storage
from orders import build_order_report, load_orders, save_orders


@pytest.fixture
def isolated_orders(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIRECTORY", tmp_path)

    order = {
        "id": "ORD-0001",
        "customer_id": "CUS-001",
        "created_at": "2026-01-01T12:00:00",
        "status": "NEW",
        "payment_method": "CARD",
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

    second_order = deepcopy(order)
    second_order["id"] = "ORD-0002"
    second_order["status"] = "SHIPPED"

    records = [order, second_order]
    save_orders(records)

    return records, tmp_path / "orders.json"


def prepare_input(monkeypatch, *answers):
    values = iter(answers)
    monkeypatch.setattr(
        "builtins.input",
        lambda prompt="": next(values),
    )


def test_confirmed_cancellation_saved(
    isolated_orders, monkeypatch, capsys
):
    records, path = isolated_orders
    report_before = build_order_report(records)

    prepare_input(monkeypatch, "6", "ORD-0001", "T", "0")
    app.main()

    expected = deepcopy(records)
    expected[0]["status"] = "CANCELLED"

    saved = load_orders()
    assert saved == expected
    assert path.is_file()
    assert "CANCELLED" in capsys.readouterr().out

    report_after = build_order_report(saved)

    assert report_after["order_count"] == report_before["order_count"]
    assert report_after["total_value"] == report_before["total_value"]
    assert report_after["status_counts"]["CANCELLED"] == 1
    assert report_after["status_values"]["CANCELLED"] == 100.0


@pytest.mark.parametrize(
    "answers,message",
    [
        (("ORD-0001", "N"), "Przerwano anulowanie"),
        (("ORD-9999",), "Nie znaleziono zamówienia"),
        (("BAD-ID",), "ID zamówienia powinno mieć format"),
        (("ORD-0002",), "Anulowanie niemożliwe"),
    ],
)
def test_rejected_operation_does_not_save(
    isolated_orders, monkeypatch, capsys, answers, message
):
    records, path = isolated_orders
    original_bytes = path.read_bytes()

    def unexpected_save(orders):
        pytest.fail("Operacja nie powinna zapisywać danych.")

    monkeypatch.setattr(app, "save_orders", unexpected_save)
    prepare_input(monkeypatch, *answers)

    app.handle_order_cancellation()

    assert path.read_bytes() == original_bytes
    assert load_orders() == records
    assert message in capsys.readouterr().out


def test_save_failure_does_not_report_success(
    isolated_orders, monkeypatch, capsys
):
    records, path = isolated_orders
    original_bytes = path.read_bytes()

    def fail_replace(self, target):
        raise OSError("Symulowany blad zapisu")

    monkeypatch.setattr(Path, "replace", fail_replace)

    prepare_input(monkeypatch, "6", "ORD-0001", "T", "0")
    app.main()

    output = capsys.readouterr().out

    assert "Błąd danych" in output
    assert "zostało anulowane" not in output
    assert path.read_bytes() == original_bytes
    assert load_orders() == records