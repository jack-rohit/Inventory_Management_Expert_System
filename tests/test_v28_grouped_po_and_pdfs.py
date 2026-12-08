"""v2.8: grouped multi-line POs from both selection screens, preview, merge, and PDF layout."""
import sys
from io import BytesIO
from pathlib import Path
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from inventory_expert_system import database as db
from inventory_expert_system.reporting import purchase_order_to_pdf, repair_invoice_to_pdf, dataframe_to_pdf


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "inventory_v28.db")
    db.initialize_database(seed_demo=True)
    return db


def _rows_same_pair(inv, n=3):
    inv = inv[inv["supplier_id"].notna()]
    counts = inv.groupby(["customer_id", "supplier_id"]).size()
    key = counts[counts >= n].index[0]
    return inv[(inv.customer_id == key[0]) & (inv.supplier_id == key[1])].head(n)


def _lines(rows, qty=2):
    return [{"customer_id": r.customer_id, "product_id": r.product_id, "supplier_id": r.supplier_id, "quantity": qty}
            for r in rows.itertuples()]


def _pages(pdf: bytes) -> int:
    from pypdf import PdfReader
    return len(PdfReader(BytesIO(pdf)).pages)


def test_same_customer_and_supplier_become_one_multi_line_po(isolated_db):
    rows = _rows_same_pair(isolated_db.get_inventory(), 3)
    result = isolated_db.create_grouped_purchase_orders(_lines(rows), source="Inventory Intelligence recommendations",
                                                        created_by="manager")
    assert result["ok"], result
    assert len(result["order_ids"]) == 1
    header, lines = isolated_db.get_purchase_order_report(result["order_ids"][0])
    assert len(lines) == 3 and header["status"] == "Draft"
    assert lines["quantity_ordered"].sum() == 6



def test_products_below_minimum_selection_creates_one_multiline_po(isolated_db):
    import sqlite3
    inv = isolated_db.get_inventory()
    rows = _rows_same_pair(inv, 3)
    customer_id = rows.customer_id.iloc[0]
    # Make these catalog rows fall below minimum, as they would appear on the screen.
    with sqlite3.connect(str(isolated_db.DB_PATH)) as con:
        for row in rows.itertuples():
            con.execute("UPDATE inventory SET minimum_qty = ? WHERE customer_id = ? AND product_id = ?",
                        (float(row.on_hand) + 1, row.customer_id, row.product_id))
    below = isolated_db.get_inventory(customer_id)
    below = below[below.product_id.isin(rows.product_id) & (below.on_hand < below.minimum_qty)]
    assert len(below) == 3
    selected = _lines(below, qty=2)
    preview, errors = isolated_db.preview_po_grouping(selected)
    assert not errors and len(preview) == 1 and preview["Product lines"].iloc[0] == 3
    result = isolated_db.create_grouped_purchase_orders(selected, source="Products Below Minimum", created_by="manager")
    assert result["ok"] and len(result["order_ids"]) == 1
    _, po_lines = isolated_db.get_purchase_order_report(result["order_ids"][0])
    assert len(po_lines) == 3


def test_different_body_shops_are_split_but_supplier_is_not(isolated_db):
    inv = isolated_db.get_inventory()
    inv = inv[inv["supplier_id"].notna()]
    pairs = inv.drop_duplicates("customer_id").head(3)
    assert pairs.customer_id.nunique() == 3
    preview, errors = isolated_db.preview_po_grouping(_lines(pairs))
    assert not errors and len(preview) == 3
    result = isolated_db.create_grouped_purchase_orders(_lines(pairs), created_by="manager")
    assert result["ok"] and len(result["order_ids"]) == 3


def test_same_body_shop_different_suppliers_create_separate_multi_line_pos(isolated_db):
    inv = isolated_db.get_inventory()
    inv = inv[inv["supplier_id"].notna()]
    supplier_counts = inv.groupby("customer_id")["supplier_id"].nunique()
    customer_id = supplier_counts[supplier_counts >= 2].index[0]
    rows = inv[inv.customer_id.eq(customer_id)].groupby("supplier_id", group_keys=False).head(2).head(4)
    assert rows.supplier_id.nunique() >= 2
    selected = _lines(rows, qty=2)
    preview, errors = isolated_db.preview_po_grouping(selected)
    expected_suppliers = rows.supplier_id.nunique()
    assert not errors and len(preview) == expected_suppliers
    assert set(preview["supplier_id"]) == set(rows.supplier_id)
    result = isolated_db.create_grouped_purchase_orders(selected, created_by="manager")
    assert result["ok"] and len(result["order_ids"]) == expected_suppliers
    all_lines = []
    for order_id in result["order_ids"]:
        header, po_lines = isolated_db.get_purchase_order_report(order_id)
        assert header["multiple_suppliers"] is False
        assert po_lines["supplier_id"].nunique() == 1
        all_lines.extend(po_lines.to_dict("records"))
    assert len(all_lines) == len(rows)

def test_duplicate_selected_product_is_summed_into_one_line(isolated_db):
    rows = _rows_same_pair(isolated_db.get_inventory(), 1)
    lines = _lines(rows, 2) + _lines(rows, 3)
    result = isolated_db.create_grouped_purchase_orders(lines, created_by="manager")
    _, po_lines = isolated_db.get_purchase_order_report(result["order_ids"][0])
    assert len(po_lines) == 1 and po_lines["quantity_ordered"].iloc[0] == 5


def test_preview_writes_nothing(isolated_db):
    rows = _rows_same_pair(isolated_db.get_inventory(), 2)
    before = len(isolated_db.get_orders())
    preview, _ = isolated_db.preview_po_grouping(_lines(rows))
    assert len(preview) == 1 and preview["Product lines"].iloc[0] == 2
    assert len(isolated_db.get_orders()) == before


def test_merge_into_open_draft_adds_lines_instead_of_new_po(isolated_db):
    rows = _rows_same_pair(isolated_db.get_inventory(), 3)
    first = isolated_db.create_grouped_purchase_orders(_lines(rows.head(2)), created_by="manager")
    second = isolated_db.create_grouped_purchase_orders(_lines(rows.tail(2)), created_by="manager", merge_into_open_draft=True)
    assert second["ok"] and second["order_ids"] == first["order_ids"]
    _, lines = isolated_db.get_purchase_order_report(first["order_ids"][0])
    assert len(lines) == 3                       # 2 original + 1 new product
    assert lines["quantity_ordered"].sum() == 8  # overlapping product increased


def test_missing_supplier_without_fallback_creates_nothing(isolated_db):
    rows = _rows_same_pair(isolated_db.get_inventory(), 1)
    lines = _lines(rows); lines[0]["supplier_id"] = None
    before = len(isolated_db.get_orders())
    result = isolated_db.create_grouped_purchase_orders(lines, created_by="manager")
    assert not result["ok"] and len(isolated_db.get_orders()) == before
    fallback = isolated_db.get_suppliers()["supplier_id"].iloc[0]
    assert isolated_db.create_grouped_purchase_orders(lines, created_by="manager", fallback_supplier_id=fallback)["ok"]


def _long_lines(n):
    return pd.DataFrame([{"sku": f"SKU-{i:05d}-VERYLONGPARTNUMBERWITHOUTANYSPACES", "oem_number": f"OEM{i}XYZ",
                          "product_name": "Front bumper reinforcement bracket assembly with clips and hardware kit " * 2,
                          "category": "Body", "unit": "each", "quantity_ordered": i + 1, "quantity_received": 0,
                          "unit_cost": 100.0, "quantity_used": 1, "selling_price": 150.0, "total_value": 150.0,
                          "supplier_name": "Supplier with a long registered company name Pvt Ltd",
                          "supplier_email": "orders@example.com"} for i in range(60)])


def test_purchase_order_pdf_is_multi_page_with_totals():
    pdf = purchase_order_to_pdf({"order_number": "PO-TEST-1", "status": "Draft", "customer_name": "Shop",
                                 "supplier_name": "Supplier"}, _long_lines(60))
    assert pdf.startswith(b"%PDF") and _pages(pdf) > 1
    from pypdf import PdfReader
    reader = PdfReader(BytesIO(pdf))
    last = reader.pages[-1].extract_text()
    assert "Order total" in last and f"of {len(reader.pages)}" in last
    # header row repeats on continuation pages
    assert "Part No." in reader.pages[1].extract_text()


def test_repair_invoice_pdf_is_multi_page_with_repeated_headers():
    pdf = repair_invoice_to_pdf({"invoice_number": "INV-1", "customer_name": "Shop", "repair_order": "RO-1",
                                 "total_value": 9000}, _long_lines(60))
    from pypdf import PdfReader
    reader = PdfReader(BytesIO(pdf))
    assert len(reader.pages) > 1
    assert all("Product Code" in p.extract_text() for p in reader.pages[:-1])


def test_generic_report_pdf_handles_many_columns():
    df = _long_lines(30)
    pdf = dataframe_to_pdf(df, "Wide report")
    assert pdf.startswith(b"%PDF")


def test_empty_documents_still_render():
    assert purchase_order_to_pdf({}, pd.DataFrame()).startswith(b"%PDF")
    assert repair_invoice_to_pdf({}, pd.DataFrame()).startswith(b"%PDF")
