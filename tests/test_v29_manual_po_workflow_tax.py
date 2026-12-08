"""v2.9: manual multi-line POs, draft editing, bulk approval workflow, pack size / MOQ rounding and GST."""
import sys
from io import BytesIO
from pathlib import Path
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from inventory_expert_system import database as db
from inventory_expert_system.tax_rules import (round_to_order_rules, gst_mode, split_tax, line_tax,
                                               amount_in_words_inr, rate_summary)
from inventory_expert_system.reporting import purchase_order_to_pdf, repair_invoice_to_pdf


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "inventory_v29.db")
    db.initialize_database(seed_demo=True)
    return db


def _stock(isolated_db, n=4):
    inv = isolated_db.get_inventory()
    inv = inv[inv["supplier_id"].notna()]
    cid = inv["customer_id"].value_counts().index[0]
    rows = inv[inv.customer_id.eq(cid)].head(n)
    return cid, rows


def _text(pdf: bytes) -> str:
    from pypdf import PdfReader
    return "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)


# ---- pure rules -------------------------------------------------------------
def test_pack_and_moq_rounding():
    assert round_to_order_rules(7, 5, 0)[0] == 10
    assert round_to_order_rules(3, None, 10)[0] == 10
    assert round_to_order_rules(12, 6, 10) == (12, "")
    assert round_to_order_rules(11, 6, 10)[0] == 12
    assert round_to_order_rules(0.5, None, 0) == (0.5, "")      # no pack rule keeps fractions (e.g. litres)
    assert round_to_order_rules(0, 5, 10) == (0.0, "")


def test_gst_split_and_words():
    assert gst_mode("Karnataka", " karnataka") == "INTRA"
    assert gst_mode("Maharashtra", "Karnataka") == "INTER"
    assert gst_mode("", "Karnataka") == "GST"
    s = split_tax(18.01, "INTRA")
    assert s["cgst"] + s["sgst"] == pytest.approx(18.01)
    assert line_tax(3, 100, 18) == (300.0, 54.0, 354.0)
    assert amount_in_words_inr(1234567.5).startswith("Rupees Twelve Lakh Thirty Four Thousand")
    rows = rate_summary([{"tax_rate": 18, "taxable": 100, "tax": 18}, {"tax_rate": 28, "taxable": 50, "tax": 14},
                         {"tax_rate": 18, "taxable": 10, "tax": 1.8}], "INTER")
    assert [r["rate"] for r in rows] == [18, 28] and rows[0]["igst"] == pytest.approx(19.8)


# ---- manual multi-line PO ---------------------------------------------------
def test_manual_po_has_many_lines_and_sums_duplicates(isolated_db):
    cid, rows = _stock(isolated_db, 4)
    sid = rows["supplier_id"].iloc[0]
    lines = [{"product_id": r.product_id, "quantity": 2} for r in rows.itertuples()]
    lines.append({"product_id": rows.product_id.iloc[0], "quantity": 3})
    r = isolated_db.create_manual_purchase_order(cid, sid, lines, require_supplier=True, created_by="manager")
    assert r["ok"], r
    header, po_lines = isolated_db.get_purchase_order_report(r["order_id"])
    assert len(po_lines) == 4
    assert po_lines.set_index("product_id").loc[rows.product_id.iloc[0], "quantity_ordered"] == 5


def test_manual_po_requires_supplier_when_asked(isolated_db):
    cid, rows = _stock(isolated_db, 1)
    r = isolated_db.create_manual_purchase_order(cid, None, [{"product_id": rows.product_id.iloc[0], "quantity": 1}],
                                                 require_supplier=True)
    assert not r["ok"] and "supplier" in r["message"].lower()


def test_pack_size_and_moq_applied_on_po_creation(isolated_db):
    cid, rows = _stock(isolated_db, 2)
    p1, p2 = rows.product_id.tolist()
    isolated_db.update_product_rules([p1], pack_size=10)
    isolated_db.update_product_rules([p2], min_order_qty=25)
    r = isolated_db.create_manual_purchase_order(cid, rows.supplier_id.iloc[0],
                                                 [{"product_id": p1, "quantity": 7}, {"product_id": p2, "quantity": 4}])
    assert r["ok"] and len(r["adjustments"]) == 2
    _, lines = isolated_db.get_purchase_order_report(r["order_id"])
    q = lines.set_index("product_id")
    assert q.loc[p1, "quantity_ordered"] == 10 and q.loc[p1, "requested_qty"] == 7
    assert q.loc[p2, "quantity_ordered"] == 25
    # Rounding can be switched off
    r2 = isolated_db.create_manual_purchase_order(cid, rows.supplier_id.iloc[0], [{"product_id": p1, "quantity": 7}],
                                                  apply_pack_rounding=False)
    _, lines2 = isolated_db.get_purchase_order_report(r2["order_id"])
    assert lines2["quantity_ordered"].iloc[0] == 7


def test_grouped_creation_and_preview_use_pack_rounding(isolated_db):
    cid, rows = _stock(isolated_db, 1)
    pid, sid = rows.product_id.iloc[0], rows.supplier_id.iloc[0]
    isolated_db.update_product_rules([pid], pack_size=6)
    sel = [{"customer_id": cid, "product_id": pid, "supplier_id": sid, "quantity": 5}]
    lines, _ = isolated_db.preview_po_lines(sel)
    assert lines["Final Qty"].iloc[0] == 6 and lines["Adjustment"].iloc[0]
    res = isolated_db.create_grouped_purchase_orders(sel, created_by="manager")
    assert res["ok"] and res["adjustments"] == 1


# ---- draft editing ------------------------------------------------------------
def test_draft_po_lines_can_be_added_changed_and_removed(isolated_db):
    cid, rows = _stock(isolated_db, 4)
    ids = rows.product_id.tolist()
    r = isolated_db.create_manual_purchase_order(cid, rows.supplier_id.iloc[0],
                                                 [{"product_id": ids[0], "quantity": 1}, {"product_id": ids[1], "quantity": 1}])
    ok, msg = isolated_db.save_draft_order_lines(r["order_id"], [
        {"product_id": ids[0], "quantity": 4},          # changed
        {"product_id": ids[1], "quantity": 0},          # removed
        {"product_id": ids[2], "quantity": 2},          # added
        {"product_id": ids[3], "quantity": 3}], changed_by="manager", notes="edited")
    assert ok, msg
    _, lines = isolated_db.get_purchase_order_report(r["order_id"])
    assert set(lines.product_id) == {ids[0], ids[2], ids[3]}
    ok, msg = isolated_db.save_draft_order_lines(r["order_id"], [{"product_id": ids[0], "quantity": 0}])
    assert not ok and "at least one" in msg


def test_only_draft_orders_are_editable(isolated_db):
    cid, rows = _stock(isolated_db, 1)
    r = isolated_db.create_manual_purchase_order(cid, rows.supplier_id.iloc[0],
                                                 [{"product_id": rows.product_id.iloc[0], "quantity": 1}], created_by="manager")
    isolated_db.bulk_update_order_status([r["order_id"]], "Submit for approval", "manager", "Manager")
    ok, msg = isolated_db.save_draft_order_lines(r["order_id"], [{"product_id": rows.product_id.iloc[0], "quantity": 2}])
    assert not ok and "Draft" in msg


# ---- bulk workflow ------------------------------------------------------------
def test_bulk_submit_and_approval_rules(isolated_db):
    cid, rows = _stock(isolated_db, 3)
    sid = rows.supplier_id.iloc[0]
    ids = []
    for pid in rows.product_id:
        ids.append(isolated_db.create_manual_purchase_order(cid, sid, [{"product_id": pid, "quantity": 1}], created_by="manager")["order_id"])
    no_sup = isolated_db.create_manual_purchase_order(cid, None, [{"product_id": rows.product_id.iloc[0], "quantity": 1}],
                                                      created_by="manager", require_supplier=True)
    assert not no_sup["ok"] and "supplier" in no_sup["message"].lower()
    res = isolated_db.bulk_update_order_status(ids, "Submit for approval", "manager", "Manager")
    assert len(res["updated"]) == 3 and not res["skipped"]
    # A manager cannot approve their own submissions; an admin can.
    res = isolated_db.bulk_update_order_status(ids, "Approve and mark Ordered", "manager", "Manager")
    assert not res["updated"] and len(res["skipped"]) == 3
    res = isolated_db.bulk_update_order_status(ids[:2], "Approve and mark Ordered", "admin", "Admin")
    assert len(res["updated"]) == 2
    res = isolated_db.bulk_update_order_status([ids[2]], "Return to Draft", "admin", "Admin")
    assert res["updated"]
    orders = isolated_db.get_orders(cid).set_index("order_id")
    assert orders.loc[ids[0], "status"] == "Ordered" and orders.loc[ids[0], "approved_by"] == "admin"
    assert orders.loc[ids[2], "status"] == "Draft"
    # Already-ordered POs are skipped for Submit, and can't be cancelled through the bulk action
    res = isolated_db.bulk_update_order_status(ids[:1], "Cancel", "admin", "Admin")
    assert not res["updated"]


# ---- GST on documents -----------------------------------------------------------
def test_po_gst_snapshot_totals_and_pdf(isolated_db):
    cid, rows = _stock(isolated_db, 2)
    p1, p2 = rows.product_id.tolist()
    sid = rows.supplier_id.iloc[0]
    isolated_db.update_product_rules([p1], tax_rate=18, hsn_code="8708")
    isolated_db.update_product_rules([p2], tax_rate=28, hsn_code="3208")
    cust = isolated_db.get_customers().set_index("customer_id").loc[cid]
    isolated_db.update_supplier(sid, {"state": cust["state"] or "Karnataka", "gstin": "29abcde1234f1z5"})
    r = isolated_db.create_manual_purchase_order(cid, sid, [{"product_id": p1, "quantity": 2}, {"product_id": p2, "quantity": 1}])
    header, lines = isolated_db.get_purchase_order_report(r["order_id"])
    assert set(lines["tax_rate"]) == {18.0, 28.0}
    assert header["supplier_gstin"] == "29ABCDE1234F1Z5"
    order = isolated_db.get_orders(cid).set_index("order_id").loc[r["order_id"]]
    assert order["grand_total"] == pytest.approx(order["total_amount"] + order["total_tax"])
    # Later rate change must not alter the existing PO (snapshot)
    isolated_db.update_product_rules([p1], tax_rate=5)
    _, lines_after = isolated_db.get_purchase_order_report(r["order_id"])
    assert set(lines_after["tax_rate"]) == {18.0, 28.0}
    text = _text(purchase_order_to_pdf(header, lines))
    assert "GST summary by rate" in text and "Amount in words" in text and "HSN 8708" in text


def test_repair_invoice_gst_and_tax_invoice_title(isolated_db):
    cid, rows = _stock(isolated_db, 1)
    pid = rows.product_id.iloc[0]
    isolated_db.update_product_rules([pid], tax_rate=18)
    cust = isolated_db.get_customers().set_index("customer_id").loc[cid].to_dict()
    ok, msg = isolated_db.create_repair_invoice({"customer_id": cid, "invoice_number": "INV-GST-1", "repair_order": "RO-1",
                                                 "place_of_supply": cust.get("state") or "Karnataka", "created_by": "manager"},
                                                [{"product_id": pid, "quantity": 1}], allow_negative=True)
    assert ok, msg
    inv = isolated_db.get_repair_invoices(cid).iloc[0]
    assert inv["grand_total"] == pytest.approx(inv["taxable_value"] + inv["tax_total"]) and inv["tax_total"] > 0
    header, lines = isolated_db.get_repair_invoice_report(inv["invoice_id"])
    assert "REPAIR INVOICE" in _text(repair_invoice_to_pdf(header, lines))      # no GSTIN yet
    isolated_db.update_customer(cid, {**cust, "gstin": "29aaaaa0000a1z5"})
    header, lines = isolated_db.get_repair_invoice_report(inv["invoice_id"])
    assert "TAX INVOICE" in _text(repair_invoice_to_pdf(header, lines))
    # GST can be switched off per invoice
    ok, _ = isolated_db.create_repair_invoice({"customer_id": cid, "invoice_number": "INV-NOGST", "repair_order": "RO-2",
                                               "apply_tax": False}, [{"product_id": pid, "quantity": 1}], allow_negative=True)
    no_tax = isolated_db.get_repair_invoices(cid).set_index("invoice_number").loc["INV-NOGST"]
    assert no_tax["tax_total"] == 0


def test_existing_database_is_migrated(tmp_path, monkeypatch):
    import sqlite3
    path = tmp_path / "legacy.db"
    con = sqlite3.connect(path)
    con.executescript(db.SCHEMA)       # v2.8 schema without v2.9 columns
    con.commit(); con.close()
    monkeypatch.setattr(db, "DB_PATH", path)
    db.initialize_database(seed_demo=True)
    with db.get_connection() as c:
        cols = {r["name"] for r in c.execute("PRAGMA table_info(products)")}
        assert {"pack_size", "min_order_qty", "tax_rate", "hsn_code"} <= cols


def test_very_wide_report_is_split_into_column_sections():
    from inventory_expert_system.reporting import dataframe_to_pdf
    df = pd.DataFrame({f"Column number {i} with a long header": ["value " * 6] * 40 for i in range(57)})
    pdf = dataframe_to_pdf(df, "Wide report")          # raised LayoutError before v2.9
    assert "Column section 1 of" in _text(pdf)
