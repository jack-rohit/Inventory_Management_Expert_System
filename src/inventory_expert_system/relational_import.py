"""Importer for the normalized relational inventory demonstration workbook.

The workbook is explicitly synthetic. Its dated Demand_History is monthly aggregate
consumption, not daily point-of-sale detail; it is retained as historical monthly
observations and must not be interpreted as actual customer data.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import pandas as pd

from . import database as db


REQUIRED_SHEETS = {"Customer_BodyShops", "Products", "Suppliers", "Inventory"}
OPTIONAL_SHEETS = {"Demand_History", "Purchase_Orders", "PO_Lines"}
OPTIONAL_COLUMNS = {
    "Demand_History": ["TransactionID", "TransactionDate", "CustomerID", "BodyShopID", "ProductID", "TransactionType", "Quantity", "ReferenceNumber_Anonymized", "UnitOfMeasure", "SourceSystem", "Notes"],
    "Purchase_Orders": ["PurchaseOrderID", "CustomerID", "BodyShopID", "SupplierID", "OrderDate", "ExpectedDeliveryDate", "OrderStatus", "Currency", "CreatedByRole", "ApprovedDate", "Notes"],
    "PO_Lines": ["PurchaseOrderID", "LineNumber", "ProductID", "QuantityOrdered", "QuantityReceived", "UnitCost", "ExpectedLineDeliveryDate", "Notes"],
}


def _read_relational_frames(path: str | Path) -> dict[str, pd.DataFrame]:
    xls = pd.ExcelFile(path)
    missing = REQUIRED_SHEETS - set(xls.sheet_names)
    if missing:
        raise ValueError(f"Workbook is missing required worksheets: {', '.join(sorted(missing))}")
    frames = {name: pd.read_excel(path, sheet_name=name) for name in REQUIRED_SHEETS}
    for name in OPTIONAL_SHEETS:
        frames[name] = pd.read_excel(path, sheet_name=name) if name in xls.sheet_names else pd.DataFrame(columns=OPTIONAL_COLUMNS[name])
    return frames


def _text(value, default=""):
    if pd.isna(value):
        return default
    return str(value).strip()


def _number(value, default=0.0):
    if value is None or pd.isna(value):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _date(value, default=None):
    if pd.isna(value):
        return default
    return pd.to_datetime(value).date().isoformat()



def clean_relational_frames(
    frames: dict[str, pd.DataFrame],
    *,
    numeric_strategy: str = "median",
    categorical_strategy: str = "mode",
    zero_on_hand_as_missing: bool = False,
) -> tuple[dict[str, pd.DataFrame], dict]:
    """Normalize null-like values and impute safe descriptive/numeric fields.

    Primary/foreign keys, dates, transaction references and other identifiers are
    never fabricated. A measured zero on-hand value is preserved by default because
    it can represent a genuine stockout; users may explicitly treat zero as missing.
    """
    if numeric_strategy not in {"mean", "median", "mode", "leave"}:
        raise ValueError("Numeric strategy must be mean, median, mode or leave.")
    if categorical_strategy not in {"mode", "leave"}:
        raise ValueError("Categorical strategy must be mode or leave.")

    cleaned: dict[str, pd.DataFrame] = {}
    report: dict[str, dict] = {}
    key_tokens = ("id", "date", "timestamp", "reference", "number", "email", "phone", "address")
    categorical_tokens = ("category", "brand", "unit", "currency", "status", "type", "role", "country", "city", "state")
    numeric_tokens = ("qty", "quantity", "cost", "price", "markup", "leadtime", "days",
                      "amount", "value", "percent", "rate", "stock", "onhand", "reserved",
                      "minimum", "maximum", "received", "ordered")

    for sheet, original in frames.items():
        df = original.copy()
        df.columns = [str(c).strip() for c in df.columns]
        null_counts = {}
        imputed_numeric = {}
        imputed_categorical = {}

        for col in df.columns:
            if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
                values = df[col].astype("string").str.strip()
                values = values.replace({"": pd.NA, "nan": pd.NA, "NaN": pd.NA, "None": pd.NA,
                                         "NULL": pd.NA, "null": pd.NA, "N/A": pd.NA, "NA": pd.NA})
                df[col] = values

        # Optional business fields that may be safely imputed; identifiers and dates are excluded.
        for col in df.columns:
            low = col.lower().replace("_", "")
            if any(token in low for token in key_tokens):
                continue
            series = df[col]
            looks_numeric = pd.api.types.is_numeric_dtype(series) or any(token in low for token in numeric_tokens)
            if looks_numeric:
                parsed = pd.to_numeric(series, errors="coerce")
                if sheet == "Inventory" and col == "OnHandQty" and zero_on_hand_as_missing:
                    parsed = parsed.mask(parsed.eq(0))
                missing = int(parsed.isna().sum())
                null_counts[col] = missing
                if missing and numeric_strategy != "leave":
                    valid = parsed.dropna()
                    if not valid.empty:
                        if numeric_strategy == "mean": fill = float(valid.mean())
                        elif numeric_strategy == "median": fill = float(valid.median())
                        else:
                            modes = valid.mode(dropna=True)
                            fill = float(modes.iloc[0]) if not modes.empty else None
                        if fill is not None:
                            parsed = parsed.fillna(fill)
                imputed_numeric[col] = missing - int(parsed.isna().sum())
                df[col] = parsed
            elif categorical_strategy == "mode" and any(token in low for token in categorical_tokens):
                missing = int(series.isna().sum())
                if missing:
                    modes = series.dropna().mode()
                    if not modes.empty:
                        df[col] = series.fillna(modes.iloc[0])
                imputed_categorical[col] = missing - int(df[col].isna().sum())
            else:
                missing = int(series.isna().sum())
                if missing:
                    null_counts[col] = missing

        cleaned[sheet] = df
        report[sheet] = {
            "rows": len(df), "nulls_found": null_counts,
            "numeric_imputed": imputed_numeric, "categorical_imputed": imputed_categorical,
            "unresolved_nulls": {c: int(df[c].isna().sum()) for c in df.columns if df[c].isna().any()},
        }

    return cleaned, {"numeric_strategy": numeric_strategy, "categorical_strategy": categorical_strategy,
                     "zero_on_hand_as_missing": bool(zero_on_hand_as_missing), "sheets": report}

def inspect_relational_workbook(path: str | Path) -> dict:
    raw_frames = _read_relational_frames(path)
    required_columns = {
        "Customer_BodyShops": {"CustomerID", "CustomerName", "BodyShopID", "BodyShopName"},
        "Products": {"ProductID", "SKU_PartNumber", "ProductName", "DefaultSupplierID", "UnitCost"},
        "Suppliers": {"SupplierID", "SupplierName"},
        "Inventory": {"CustomerID", "BodyShopID", "ProductID", "OnHandQty", "MinimumQty", "MaximumQty"},
        "Demand_History": {"TransactionID", "TransactionDate", "CustomerID", "BodyShopID", "ProductID", "Quantity"},
        "Purchase_Orders": {"PurchaseOrderID", "CustomerID", "BodyShopID", "SupplierID"},
        "PO_Lines": {"PurchaseOrderID", "LineNumber", "ProductID", "QuantityOrdered"},
    }
    for sheet, required in required_columns.items():
        missing_columns = required - set(raw_frames[sheet].columns)
        if missing_columns and (sheet in REQUIRED_SHEETS or not raw_frames[sheet].empty):
            raise ValueError(f"{sheet} is missing required columns: {', '.join(sorted(missing_columns))}.")
        if sheet in REQUIRED_SHEETS and raw_frames[sheet].empty:
            raise ValueError(f"{sheet} has no records.")
    frames, cleaning_report = clean_relational_frames(raw_frames)
    customers, products, suppliers, inventory = (frames[x] for x in
        ["Customer_BodyShops", "Products", "Suppliers", "Inventory"])
    if customers["CustomerID"].isna().any() or customers["BodyShopID"].isna().any():
        raise ValueError("CustomerID and BodyShopID are required.")
    if products["ProductID"].isna().any() or products["SKU_PartNumber"].isna().any():
        raise ValueError("ProductID and SKU_PartNumber are required.")
    if products["SKU_PartNumber"].astype(str).duplicated().any():
        raise ValueError("SKU_PartNumber must be unique in this application's shared product catalogue.")
    if suppliers["SupplierID"].isna().any() or suppliers["SupplierName"].isna().any():
        raise ValueError("SupplierID and SupplierName are required for every supplier.")
    if suppliers["SupplierID"].astype(str).duplicated().any():
        raise ValueError("SupplierID must be unique in Suppliers.")
    if customers[["CustomerID", "BodyShopID", "CustomerName", "BodyShopName"]].isna().any().any():
        raise ValueError("Customer and body-shop identifiers and names cannot be blank.")
    if products[["ProductID", "SKU_PartNumber", "ProductName"]].isna().any().any():
        raise ValueError("ProductID, SKU_PartNumber and ProductName cannot be blank.")
    if customers["BodyShopID"].astype(str).duplicated().any():
        raise ValueError("BodyShopID must uniquely identify each operational body-shop inventory location.")
    if inventory.duplicated(["BodyShopID", "ProductID"]).any():
        raise ValueError("Inventory must contain only one row per BodyShopID + ProductID.")
    if products["ProductID"].astype(str).duplicated().any():
        raise ValueError("ProductID must be unique in Products.")
    if frames["Demand_History"]["TransactionID"].dropna().astype(str).duplicated().any():
        raise ValueError("TransactionID must be unique in Demand_History.")
    if frames["Purchase_Orders"]["PurchaseOrderID"].dropna().astype(str).duplicated().any():
        raise ValueError("PurchaseOrderID must be unique in Purchase_Orders.")
    if not frames["PO_Lines"].empty and frames["PO_Lines"].duplicated(["PurchaseOrderID", "LineNumber"]).any():
        raise ValueError("PurchaseOrderID + LineNumber must be unique in PO_Lines.")
    for sheet, columns in {
        "Products": ["UnitCost"],
        "Inventory": ["OnHandQty", "ReservedQty", "MinimumQty", "MaximumQty"],
        "Demand_History": ["Quantity"],
        "PO_Lines": ["QuantityOrdered", "QuantityReceived", "UnitCost"],
    }.items():
        for column in columns:
            if column in frames[sheet].columns:
                values = pd.to_numeric(frames[sheet][column], errors="coerce")
                if values.dropna().lt(0).any():
                    raise ValueError(f"{sheet}.{column} cannot contain negative values.")
    customer_ids = set(customers["CustomerID"].astype(str))
    body_shop_ids = set(customers["BodyShopID"].astype(str))
    valid_customer_shop_pairs = set(zip(customers["CustomerID"].astype(str), customers["BodyShopID"].astype(str)))
    for sheet in ["Inventory", "Demand_History", "Purchase_Orders"]:
        if not frames[sheet].empty:
            pairs = set(zip(frames[sheet]["CustomerID"].astype(str), frames[sheet]["BodyShopID"].astype(str)))
            if not pairs.issubset(valid_customer_shop_pairs):
                raise ValueError(f"{sheet} contains a CustomerID + BodyShopID combination that does not exist in Customer_BodyShops.")
    product_ids = set(products["ProductID"].astype(str))
    supplier_ids = set(suppliers["SupplierID"].astype(str))
    if not set(inventory["CustomerID"].astype(str)).issubset(customer_ids):
        raise ValueError("Inventory contains CustomerID values missing from Customer_BodyShops.")
    if not set(inventory["BodyShopID"].astype(str)).issubset(body_shop_ids):
        raise ValueError("Inventory contains BodyShopID values missing from Customer_BodyShops.")
    if not set(frames["Demand_History"]["BodyShopID"].astype(str)).issubset(body_shop_ids):
        raise ValueError("Demand_History contains BodyShopID values missing from Customer_BodyShops.")
    if not set(frames["Purchase_Orders"]["BodyShopID"].astype(str)).issubset(body_shop_ids):
        raise ValueError("Purchase_Orders contains BodyShopID values missing from Customer_BodyShops.")
    if not set(frames["Purchase_Orders"]["SupplierID"].dropna().astype(str)).issubset(supplier_ids):
        raise ValueError("Purchase_Orders contains SupplierID values missing from Suppliers.")
    if not set(inventory["ProductID"].astype(str)).issubset(product_ids):
        raise ValueError("Inventory contains ProductID values missing from Products.")
    if not set(products["DefaultSupplierID"].dropna().astype(str)).issubset(supplier_ids):
        raise ValueError("Products contains DefaultSupplierID values missing from Suppliers.")
    if not set(frames["Demand_History"]["ProductID"].astype(str)).issubset(product_ids):
        raise ValueError("Demand_History contains ProductID values missing from Products.")
    if not set(frames["PO_Lines"]["PurchaseOrderID"].astype(str)).issubset(set(frames["Purchase_Orders"]["PurchaseOrderID"].astype(str))):
        raise ValueError("PO_Lines contains PurchaseOrderID values missing from Purchase_Orders.")
    if not set(frames["PO_Lines"]["ProductID"].astype(str)).issubset(product_ids):
        raise ValueError("PO_Lines contains ProductID values missing from Products.")
    return {
        "customers": len(customers), "body_shops": customers["BodyShopID"].nunique(),
        "products": len(products), "suppliers": len(suppliers), "inventory": len(inventory),
        "demand_history": len(frames["Demand_History"]), "purchase_orders": len(frames["Purchase_Orders"]),
        "po_lines": len(frames["PO_Lines"]), "demand_start": _date(frames["Demand_History"]["TransactionDate"].min()),
        "demand_end": _date(frames["Demand_History"]["TransactionDate"].max()),
        "synthetic": True, "cleaning_report": cleaning_report,
    }


def import_relational_workbook(path: str | Path, imported_by: str = "Admin", *,
                              numeric_strategy: str = "median", categorical_strategy: str = "mode",
                              zero_on_hand_as_missing: bool = False) -> dict:
    """Merge the workbook's relational entities and historical data idempotently."""
    path = Path(path)
    raw_bytes = path.read_bytes()
    fingerprint = hashlib.sha256(raw_bytes).hexdigest()
    with db.get_connection() as con:
        existing = con.execute("SELECT summary_json FROM dataset_imports WHERE source_hash=?", (fingerprint,)).fetchone()
        if existing:
            return {**json.loads(existing["summary_json"]), "already_imported": True}

    raw_frames = _read_relational_frames(path)
    x, cleaning_report = clean_relational_frames(
        raw_frames, numeric_strategy=numeric_strategy, categorical_strategy=categorical_strategy,
        zero_on_hand_as_missing=zero_on_hand_as_missing)
    c, p, s, inv = (x[name].copy() for name in ["Customer_BodyShops","Products","Suppliers","Inventory"])
    supplier_map = s.set_index("SupplierID").to_dict("index")

    customer_rows = []
    for r in c.to_dict("records"):
        customer_rows.append({
            # Operational customer key represents a body shop, allowing one parent customer to own many shops.
            "customer_id": _text(r["BodyShopID"]),
            "parent_customer_id": _text(r["CustomerID"]),
            "body_shop_id": _text(r["BodyShopID"]),
            "customer_name": _text(r["BodyShopName"]) or _text(r["CustomerName"]),
            "brand": _text(r["CustomerName"]),
            "address": _text(r.get("AddressLine1")),
            "city": _text(r.get("City")), "state": _text(r.get("State")),
            "postal_code": _text(r.get("PostalCode")), "country": _text(r.get("Country"),"India"),
            "markup_percent": 0, "source_type": "Synthetic relational workbook",
        })
    supplier_rows = []
    for r in s.to_dict("records"):
        supplier_rows.append({
            "supplier_id": _text(r["SupplierID"]), "supplier_name": _text(r["SupplierName"]),
            "contact_name": _text(r.get("ContactPerson_Anonymized")),
            "email": _text(r.get("Email_Anonymized")), "phone": _text(r.get("Phone_Anonymized")),
            "lead_time_days": int(_number(r.get("DefaultLeadTimeDays"),7)),
            "city": _text(r.get("City")), "state": _text(r.get("State")), "gstin": _text(r.get("GSTIN")),
            "source_type": "Synthetic relational workbook",
        })
    product_rows = []
    for r in p.to_dict("records"):
        product_rows.append({
            "product_id": _text(r["ProductID"]), "sku": _text(r["SKU_PartNumber"]),
            "product_name": _text(r["ProductName"]), "description": _text(r.get("Description")),
            "oem_number": _text(r.get("OEMNumber")), "category": _text(r.get("Category"),"Unclassified"),
            "supplier_id": _text(r.get("DefaultSupplierID")) or None,
            "unit_cost": _number(r.get("UnitCost")), "default_markup": _number(r.get("MarkupPercent")),
            "unit": _text(r.get("UnitOfMeasure"),"each"), "data_source": "Synthetic relational workbook",
            # Optional v2.9 columns (used only when present in the workbook)
            "pack_size": r.get("PackSize"), "min_order_qty": r.get("MinimumOrderQty"),
            "tax_rate": r.get("GSTRatePercent"), "hsn_code": _text(r.get("HSNCode")),
        })
    inventory_rows = []
    for r in inv.to_dict("records"):
        supplier_id = p.loc[p["ProductID"].astype(str).eq(str(r["ProductID"])), "DefaultSupplierID"].iloc[0]
        lead = int(_number(supplier_map.get(supplier_id, {}).get("DefaultLeadTimeDays"),7))
        inventory_rows.append({
            "customer_id": _text(r["BodyShopID"]), "product_id": _text(r["ProductID"]),
            "on_hand": max(0,_number(r.get("OnHandQty"))), "reserved": max(0,_number(r.get("ReservedQty"))),
            "minimum_qty": max(0,_number(r.get("MinimumQty"))), "maximum_qty": max(0,_number(r.get("MaximumQty"))),
            "reorder_point": _number(r.get("ManualReorderPoint")) or None,
            "lead_time_days": lead, "markup_percent": None, "target_qty": _number(r.get("MaximumQty")) or None,
            "source_rows": 1, "data_quality_note": "Synthetic current-stock snapshot; available = on-hand - reserved.",
        })

    # Existing importer writes the master data and opening stock snapshot.
    summary = db.import_normalized_dataset({
        "customers": pd.DataFrame(customer_rows), "suppliers": pd.DataFrame(supplier_rows),
        "products": pd.DataFrame(product_rows), "inventory": pd.DataFrame(inventory_rows),
        "source_name": path.name, "raw_rows": len(inv), "cleaned_rows": len(inv),
    }, imported_by=imported_by)

    # Import historical demand as usage records for reports and forecasting history.
    # It does NOT alter current on-hand stock; the Inventory sheet is the current snapshot.
    product_lookup = p.set_index("ProductID").to_dict("index")
    demand_records = []
    for r in x["Demand_History"].to_dict("records"):
        product = product_lookup[str(r["ProductID"])]
        cost = _number(product.get("UnitCost"))
        price = cost * (1 + _number(product.get("MarkupPercent"))/100)
        demand_records.append((
            _text(r["BodyShopID"]), _text(r["ProductID"]), "", _text(r.get("ReferenceNumber_Anonymized")),
            "Historical synthetic dataset", max(0,_number(r.get("Quantity"))), _date(r["TransactionDate"]),
            cost, price, price*max(0,_number(r.get("Quantity"))), "", "Not Required",
            "Imported synthetic monthly consumption history; not a live invoice.", _text(r["TransactionID"])
        ))

    po_header_map = {str(r["PurchaseOrderID"]): r for r in x["Purchase_Orders"].to_dict("records")}
    status_map = {"Open":"Ordered","Partially Received":"Partially Received","Received":"Received","Cancelled":"Cancelled"}
    po_imported = 0
    with db.get_connection() as con:
        for po_id, r in po_header_map.items():
            status = status_map.get(_text(r.get("OrderStatus")), "Draft")
            supplier_id = _text(r.get("SupplierID")) or None
            order_id = "REL-" + po_id
            order_number = po_id
            con.execute("""INSERT OR IGNORE INTO orders(order_id,order_number,customer_id,supplier_id,order_date,
                           expected_delivery_date,status,notes,created_by)
                           VALUES(?,?,?,?,?,?,?,?,?)""",
                        (order_id,order_number,_text(r["BodyShopID"]),supplier_id,_date(r.get("OrderDate")),
                         _date(r.get("ExpectedDeliveryDate")),status,
                         "Imported historical synthetic purchase order. Existing received quantities are historical and do not change current stock.",
                         _text(r.get("CreatedByRole"),"Imported")))
            if con.execute("SELECT changes()").fetchone()[0]:
                po_imported += 1
        # The application stores one line per product per PO. Combine repeated source lines.
        po_line_groups = x["PO_Lines"].groupby(["PurchaseOrderID","ProductID"],as_index=False).agg(
            QuantityOrdered=("QuantityOrdered","sum"),
            QuantityReceived=("QuantityReceived","sum"),
            UnitCost=("UnitCost","mean"))
        for r in po_line_groups.to_dict("records"):
            po_id = _text(r["PurchaseOrderID"])
            con.execute("""INSERT OR IGNORE INTO order_lines(order_id,product_id,quantity_ordered,quantity_received,unit_cost)
                           VALUES(?,?,?,?,?)""",
                        ("REL-"+po_id,_text(r["ProductID"]),_number(r.get("QuantityOrdered")),
                         _number(r.get("QuantityReceived")), _number(r.get("UnitCost"))))
        before_demand = con.execute("SELECT COUNT(*) FROM usage_transactions WHERE source_transaction_id IS NOT NULL").fetchone()[0]
        con.executemany("""INSERT OR IGNORE INTO usage_transactions(customer_id,product_id,vehicle_ref,repair_order,
                           technician,quantity_used,usage_date,unit_cost,selling_price,total_value,insurance_claim_ref,
                           claim_status,notes,source_transaction_id)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", demand_records)
        after_demand = con.execute("SELECT COUNT(*) FROM usage_transactions WHERE source_transaction_id IS NOT NULL").fetchone()[0]
        demand_imported = after_demand - before_demand
        final = {
            **summary, "historical_demand_rows": len(demand_records), "purchase_orders_imported": po_imported,
            "purchase_order_lines": len(po_line_groups), "synthetic": True,
            "cleaning_report": cleaning_report,
            "demand_frequency_note": "The workbook documents monthly aggregate consumption observations, not daily invoice-level usage.",
        }
        con.execute("INSERT INTO dataset_imports(source_name,source_hash,imported_by,summary_json) VALUES(?,?,?,?)",
                    (path.name,fingerprint,imported_by,json.dumps(final)))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("RELATIONAL_IMPORT","DATASET",fingerprint[:16],
                     f"Imported synthetic relational workbook: {len(customer_rows)} body shops, {len(product_rows)} products, {len(demand_records)} demand rows and {len(po_header_map)} purchase orders."))
    return {**final, "demand_rows_inserted": demand_imported, "already_imported": False}
