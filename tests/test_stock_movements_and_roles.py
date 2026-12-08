import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from inventory_expert_system import database as db


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "inventory_test.db")
    db.initialize_database(seed_demo=True)
    return db


def test_demo_users_are_authenticated_and_have_roles(isolated_db):
    admin = isolated_db.authenticate_user("admin", "Admin@12345")
    manager = isolated_db.authenticate_user("manager", "Manager@12345")
    technician = isolated_db.authenticate_user("technician", "Tech@12345")
    assert admin["role"] == "Admin"
    assert manager["role"] == "Manager" and manager["customer_id"] is None
    assert technician["role"] == "Technician" and technician["customer_id"]
    assert isolated_db.authenticate_user("manager", "wrong-password") is None


def test_technician_usage_decreases_on_hand_and_records_transaction(isolated_db):
    inv = isolated_db.get_inventory()
    row = inv.iloc[0]
    before = float(row.on_hand)
    ok, message = isolated_db.record_usage({
        "customer_id": row.customer_id, "product_id": row.product_id,
        "quantity_used": 2, "repair_order": "TEST-RO-001", "technician": "Tech One",
        "created_by": "technician"
    })
    assert ok, message
    after = float(isolated_db.get_inventory(row.customer_id).query("product_id == @row.product_id").iloc[0].on_hand)
    assert after == pytest.approx(before - 2)
    tx = isolated_db.get_transactions(row.customer_id, row.product_id)
    assert tx.iloc[0].transaction_type == "USAGE"
    assert float(tx.iloc[0].quantity_change) == -2
    assert tx.iloc[0].created_by == "technician"


def test_usage_cannot_consume_more_than_available_stock(isolated_db):
    inv = isolated_db.get_inventory()
    row = inv.iloc[0]
    available = max(0, float(row.on_hand) - float(row.reserved))
    ok, message = isolated_db.record_usage({
        "customer_id": row.customer_id, "product_id": row.product_id,
        "quantity_used": available + 1000, "repair_order": "TEST-RO-OVER",
        "created_by": "technician"
    }, allow_negative=False)
    assert not ok
    assert "Insufficient available stock" in message


def test_replenishment_receipt_increases_on_hand_and_cannot_over_receive(isolated_db):
    row = isolated_db.get_inventory().iloc[0]
    before = float(row.on_hand)
    ok, msg = isolated_db.create_order(row.customer_id, None,
        [{"product_id": row.product_id, "quantity": 5}], status="Ordered")
    assert ok, msg
    order = isolated_db.get_orders(row.customer_id).iloc[0]
    ok, msg = isolated_db.receive_order_line(order.order_id, row.product_id, 3, created_by="manager")
    assert ok, msg
    after_partial = float(isolated_db.get_inventory(row.customer_id).query("product_id == @row.product_id").iloc[0].on_hand)
    assert after_partial == pytest.approx(before + 3)
    ok, msg = isolated_db.receive_order_line(order.order_id, row.product_id, 2, created_by="manager")
    assert ok, msg
    after_full = float(isolated_db.get_inventory(row.customer_id).query("product_id == @row.product_id").iloc[0].on_hand)
    assert after_full == pytest.approx(before + 5)
    ok, msg = isolated_db.receive_order_line(order.order_id, row.product_id, 1, created_by="manager")
    assert not ok and "exceeds outstanding" in msg
    tx = isolated_db.get_transactions(row.customer_id, row.product_id)
    assert (tx.transaction_type == "RECEIPT").sum() == 2


def test_manager_and_admin_inventory_query_returns_all_customers(isolated_db):
    all_inventory = isolated_db.get_inventory(None)
    customer_ids = all_inventory.customer_id.nunique()
    assert customer_ids >= 6
    assert len(all_inventory) >= 300


def test_reimport_does_not_clear_reserved_stock(isolated_db):
    inv = isolated_db.get_inventory()
    row = inv.iloc[0]
    with isolated_db.get_connection() as con:
        con.execute(
            "UPDATE inventory SET reserved=? WHERE customer_id=? AND product_id=?",
            (3.0, row.customer_id, row.product_id),
        )
    customers = isolated_db.get_customers()
    customer = customers[customers.customer_id.eq(row.customer_id)].iloc[0].to_dict()
    product = isolated_db.get_products()
    product = product[product.product_id.eq(row.product_id)].iloc[0].to_dict()
    current = isolated_db.get_inventory(row.customer_id)
    item = current[current.product_id.eq(row.product_id)].iloc[0].to_dict()
    # An Excel snapshot has no reservation field, so the importer must not erase
    # reservations created by live operational workflows.
    isolated_db.import_normalized_dataset({
        "customers": __import__("pandas").DataFrame([customer]),
        "suppliers": isolated_db.get_suppliers().head(1),
        "products": __import__("pandas").DataFrame([product]),
        "inventory": __import__("pandas").DataFrame([{
            "customer_id": row.customer_id,
            "product_id": row.product_id,
            "on_hand": float(item["on_hand"]),
            "reserved": 0.0,
            "minimum_qty": float(item["minimum_qty"]),
            "maximum_qty": float(item["maximum_qty"]),
            "reorder_point": item.get("reorder_point"),
            "lead_time_days": int(item["lead_time_days"]),
            "markup_percent": item.get("effective_markup", 0),
            "target_qty": item.get("target_qty"),
            "source_rows": 1,
            "data_quality_note": "Re-import test",
        }]),
        "source_name": "reserved-preservation-test.xlsx",
    })
    after = isolated_db.get_inventory(row.customer_id)
    reserved = float(after[after.product_id.eq(row.product_id)].iloc[0].reserved)
    assert reserved == pytest.approx(3.0)


def test_repair_invoice_atomically_deducts_multiple_products(isolated_db):
    inv = isolated_db.get_inventory().head(2)
    cid = inv.iloc[0].customer_id
    # Ensure both products belong to the same customer and have sufficient stock.
    same = isolated_db.get_inventory(cid).head(2)
    lines = [{"product_id": r.product_id, "quantity": 1} for r in same.itertuples()]
    before = {r.product_id: float(r.on_hand) for r in same.itertuples()}
    ok, msg = isolated_db.create_repair_invoice({
        "customer_id": cid, "invoice_number": "INV-TEST-001", "repair_order": "RO-TEST-001",
        "invoice_date": "2026-11-22", "created_by": "manager"
    }, lines)
    assert ok, msg
    after = isolated_db.get_inventory(cid).set_index("product_id")
    for line in lines:
        assert float(after.loc[line["product_id"], "on_hand"]) == pytest.approx(before[line["product_id"]] - 1)
    invoices = isolated_db.get_repair_invoices(cid)
    assert invoices.iloc[0].invoice_number == "INV-TEST-001"
    assert len(isolated_db.get_repair_invoice_lines(invoices.iloc[0].invoice_id)) == 2


def test_repair_invoice_failure_does_not_partially_deduct_stock(isolated_db):
    same = isolated_db.get_inventory().head(2)
    cid = same.iloc[0].customer_id
    same = isolated_db.get_inventory(cid).head(2)
    before = same.set_index("product_id")["on_hand"].to_dict()
    lines = [
        {"product_id": same.iloc[0].product_id, "quantity": 1},
        {"product_id": same.iloc[1].product_id, "quantity": float(same.iloc[1].on_hand) + 1000},
    ]
    ok, msg = isolated_db.create_repair_invoice({
        "customer_id": cid, "invoice_number": "INV-TEST-002", "repair_order": "RO-TEST-002",
        "created_by": "manager"
    }, lines)
    assert not ok
    after = isolated_db.get_inventory(cid).set_index("product_id")["on_hand"].to_dict()
    assert {pid: after[pid] for pid in before} == before
    assert isolated_db.get_repair_invoices(cid).empty
