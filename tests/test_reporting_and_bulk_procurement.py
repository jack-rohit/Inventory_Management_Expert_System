import io
import sys
from pathlib import Path
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from inventory_expert_system import database as db
from inventory_expert_system.reporting import dataframe_to_excel, dataframe_to_pdf, repair_invoice_to_pdf


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "inventory_test.db")
    db.initialize_database(seed_demo=True)
    return db


def test_bulk_selected_low_stock_rows_create_supplier_grouped_orders(isolated_db):
    inv = isolated_db.get_inventory()
    rows = inv[inv["supplier_id"].notna()].groupby(["customer_id", "supplier_id"]).head(2)
    assert len(rows) >= 2
    selected = []
    for r in rows.head(2).itertuples():
        selected.append({"customer_id": r.customer_id, "product_id": r.product_id,
                         "supplier_id": r.supplier_id, "quantity": 4})
    ok, messages = isolated_db.create_orders_from_selected_products(
        selected, expected_delivery_date="2026-12-01", created_by="manager")
    assert ok, messages
    assert len(messages) >= 1
    orders = isolated_db.get_orders()
    created = orders[orders["created_by"].eq("manager")]
    assert not created.empty
    assert created["status"].eq("Draft").all()
    assert created["total_units"].sum() == 8
    # Products with the same body shop and supplier must be combined into one multi-line PO.
    same_group = rows.head(2)
    if same_group["customer_id"].nunique() == 1 and same_group["supplier_id"].nunique() == 1:
        created_order_ids = created["order_id"].tolist()
        with isolated_db.get_connection() as con:
            line_counts = [con.execute("SELECT COUNT(*) FROM order_lines WHERE order_id=?", (oid,)).fetchone()[0]
                           for oid in created_order_ids]
        assert max(line_counts) >= 2


def test_bulk_procurement_validates_all_rows_before_creating_any_order(isolated_db):
    row = isolated_db.get_inventory().iloc[0]
    selected = [
        {"customer_id": row.customer_id, "product_id": row.product_id,
         "supplier_id": "MISSING-SUPPLIER", "quantity": 2}
    ]
    before = len(isolated_db.get_orders())
    ok, messages = isolated_db.create_orders_from_selected_products(selected, created_by="manager")
    assert not ok
    assert len(isolated_db.get_orders()) == before
    assert "No purchase orders were created" in messages[0]


def test_repair_invoice_report_includes_customer_and_default_supplier(isolated_db):
    row = isolated_db.get_inventory().iloc[0]
    ok, msg = isolated_db.create_repair_invoice({
        "customer_id": row.customer_id, "invoice_number": "INV-REPORT-001",
        "repair_order": "RO-REPORT-001", "invoice_date": "2026-11-23", "created_by": "manager"
    }, [{"product_id": row.product_id, "quantity": 1}])
    assert ok, msg
    invoice = isolated_db.get_repair_invoices(row.customer_id).iloc[0]
    header, lines = isolated_db.get_repair_invoice_report(invoice.invoice_id)
    assert header["invoice_number"] == "INV-REPORT-001"
    assert header["customer_name"]
    assert "supplier_name" in lines.columns
    assert len(lines) == 1
    pdf = repair_invoice_to_pdf(header, lines)
    assert pdf.startswith(b"%PDF")


def test_generic_reports_export_to_pdf_and_excel():
    df = pd.DataFrame([{"Product": "Bumper", "On Hand": 5}, {"Product": "Mirror", "On Hand": 2}])
    pdf = dataframe_to_pdf(df, "Inventory Test", "Sample report")
    xlsx = dataframe_to_excel(df, "Inventory")
    assert pdf.startswith(b"%PDF")
    assert xlsx[:2] == b"PK"
