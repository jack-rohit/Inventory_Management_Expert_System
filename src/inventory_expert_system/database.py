"""SQLite persistence layer for the inventory-management prototype."""
from __future__ import annotations
import sqlite3
import uuid
import hashlib
import hmac
import secrets
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable
import pandas as pd
from .config import DB_PATH, DEMO_DATA_DIR, DEFAULT_LEAD_TIME_DAYS
from .tax_rules import (round_to_order_rules, gst_mode, line_tax, DEFAULT_GST_RATE)

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY, customer_name TEXT NOT NULL, brand TEXT NOT NULL,
    parent_customer_id TEXT DEFAULT '', body_shop_id TEXT DEFAULT '',
    address TEXT DEFAULT '', city TEXT DEFAULT '', state TEXT DEFAULT '', postal_code TEXT DEFAULT '', country TEXT DEFAULT 'India',
    email TEXT DEFAULT '', phone TEXT DEFAULT '', markup_percent REAL DEFAULT 0,
    status TEXT DEFAULT 'Active', source_type TEXT DEFAULT 'Demo', created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id TEXT PRIMARY KEY, supplier_name TEXT NOT NULL, contact_name TEXT DEFAULT '',
    email TEXT DEFAULT '', phone TEXT DEFAULT '', lead_time_days INTEGER DEFAULT 7,
    city TEXT DEFAULT '', status TEXT DEFAULT 'Active', source_type TEXT DEFAULT 'Demo'
);
CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY, sku TEXT NOT NULL UNIQUE, product_name TEXT NOT NULL,
    description TEXT DEFAULT '', oem_number TEXT DEFAULT '', category TEXT DEFAULT 'Unclassified',
    supplier_id TEXT, unit_cost REAL DEFAULT 0, default_markup REAL DEFAULT 0,
    unit TEXT DEFAULT 'each', status TEXT DEFAULT 'Active', data_source TEXT DEFAULT 'Synthetic demo data',
    FOREIGN KEY(supplier_id) REFERENCES suppliers(supplier_id)
);
CREATE TABLE IF NOT EXISTS inventory (
    inventory_id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT NOT NULL, product_id TEXT NOT NULL,
    on_hand REAL NOT NULL DEFAULT 0, reserved REAL NOT NULL DEFAULT 0,
    minimum_qty REAL DEFAULT 0, maximum_qty REAL DEFAULT 0, reorder_point REAL,
    lead_time_days INTEGER DEFAULT 7, markup_percent REAL, target_qty REAL,
    source_rows INTEGER DEFAULT 1, data_quality_note TEXT DEFAULT '', updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(customer_id, product_id),
    FOREIGN KEY(customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY(product_id) REFERENCES products(product_id)
);
CREATE TABLE IF NOT EXISTS inventory_transactions (
    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT NOT NULL, product_id TEXT NOT NULL,
    transaction_date TEXT NOT NULL, transaction_type TEXT NOT NULL, quantity_change REAL NOT NULL,
    qty_before REAL NOT NULL, qty_after REAL NOT NULL, reference TEXT DEFAULT '', notes TEXT DEFAULT '',
    created_by TEXT DEFAULT 'Demo User', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(customer_id) REFERENCES customers(customer_id), FOREIGN KEY(product_id) REFERENCES products(product_id)
);
CREATE TABLE IF NOT EXISTS usage_transactions (
    usage_id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT NOT NULL, product_id TEXT NOT NULL,
    vehicle_ref TEXT DEFAULT '', repair_order TEXT DEFAULT '', technician TEXT DEFAULT '', quantity_used REAL NOT NULL,
    usage_date TEXT NOT NULL, unit_cost REAL DEFAULT 0, selling_price REAL DEFAULT 0, total_value REAL DEFAULT 0,
    insurance_claim_ref TEXT DEFAULT '', claim_status TEXT DEFAULT 'Not Required', notes TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(customer_id) REFERENCES customers(customer_id), FOREIGN KEY(product_id) REFERENCES products(product_id)
);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY, order_number TEXT NOT NULL UNIQUE, customer_id TEXT NOT NULL,
    supplier_id TEXT, order_date TEXT NOT NULL, expected_delivery_date TEXT,
    status TEXT NOT NULL DEFAULT 'Draft', notes TEXT DEFAULT '', created_by TEXT DEFAULT 'Demo User',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(customer_id) REFERENCES customers(customer_id), FOREIGN KEY(supplier_id) REFERENCES suppliers(supplier_id)
);
CREATE TABLE IF NOT EXISTS order_lines (
    line_id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL, product_id TEXT NOT NULL,
    quantity_ordered REAL NOT NULL, quantity_received REAL NOT NULL DEFAULT 0, unit_cost REAL DEFAULT 0,
    UNIQUE(order_id, product_id), FOREIGN KEY(order_id) REFERENCES orders(order_id), FOREIGN KEY(product_id) REFERENCES products(product_id)
);
CREATE TABLE IF NOT EXISTS audit_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT, event_type TEXT NOT NULL, entity_type TEXT NOT NULL,
    entity_id TEXT DEFAULT '', message TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('Admin','Manager','Technician')),
    customer_id TEXT, is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(customer_id) REFERENCES customers(customer_id)
);
CREATE INDEX IF NOT EXISTS idx_inventory_customer ON inventory(customer_id);
CREATE INDEX IF NOT EXISTS idx_transaction_date ON inventory_transactions(transaction_date);
CREATE INDEX IF NOT EXISTS idx_usage_date ON usage_transactions(usage_date);
CREATE TABLE IF NOT EXISTS repair_invoices (
    invoice_id TEXT PRIMARY KEY, invoice_number TEXT NOT NULL UNIQUE, customer_id TEXT NOT NULL,
    repair_order TEXT NOT NULL, vehicle_ref TEXT DEFAULT '', invoice_date TEXT NOT NULL,
    technician TEXT DEFAULT '', insurance_claim_ref TEXT DEFAULT '', claim_status TEXT DEFAULT 'Not Required',
    total_value REAL NOT NULL DEFAULT 0, notes TEXT DEFAULT '', created_by TEXT DEFAULT 'Demo User',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(customer_id) REFERENCES customers(customer_id)
);
CREATE TABLE IF NOT EXISTS repair_invoice_lines (
    invoice_line_id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id TEXT NOT NULL, product_id TEXT NOT NULL,
    quantity_used REAL NOT NULL, unit_cost REAL DEFAULT 0, selling_price REAL DEFAULT 0, total_value REAL DEFAULT 0,
    FOREIGN KEY(invoice_id) REFERENCES repair_invoices(invoice_id),
    FOREIGN KEY(product_id) REFERENCES products(product_id)
);
CREATE TABLE IF NOT EXISTS dataset_imports (
    import_id INTEGER PRIMARY KEY AUTOINCREMENT, source_name TEXT NOT NULL, source_hash TEXT NOT NULL UNIQUE,
    imported_at TEXT DEFAULT CURRENT_TIMESTAMP, imported_by TEXT DEFAULT 'Admin', summary_json TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
"""


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


def _as_value(value):
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    return value


def initialize_database(db_path: str | Path | None = None, seed_demo: bool = True) -> Path:
    path = Path(db_path) if db_path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with get_connection(path) as con:
        con.executescript(SCHEMA)
        customer_columns = {r["name"] for r in con.execute("PRAGMA table_info(customers)").fetchall()}
        if "parent_customer_id" not in customer_columns:
            con.execute("ALTER TABLE customers ADD COLUMN parent_customer_id TEXT DEFAULT ''")
        if "body_shop_id" not in customer_columns:
            con.execute("ALTER TABLE customers ADD COLUMN body_shop_id TEXT DEFAULT ''")
        usage_columns = {r["name"] for r in con.execute("PRAGMA table_info(usage_transactions)").fetchall()}
        if "source_transaction_id" not in usage_columns:
            con.execute("ALTER TABLE usage_transactions ADD COLUMN source_transaction_id TEXT")
        _migrate_v29(con)
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_usage_source_transaction ON usage_transactions(source_transaction_id) WHERE source_transaction_id IS NOT NULL")
        count = con.execute("SELECT COUNT(*) AS n FROM customers").fetchone()["n"]
        if count == 0 and seed_demo:
            _seed_demo(con)
        _ensure_demo_users(con)
        con.commit()
    return path


V29_COLUMNS = {
    "products": {"pack_size": "REAL", "min_order_qty": "REAL DEFAULT 0", "tax_rate": f"REAL DEFAULT {DEFAULT_GST_RATE}",
                 "hsn_code": "TEXT DEFAULT ''"},
    "suppliers": {"gstin": "TEXT DEFAULT ''", "address": "TEXT DEFAULT ''", "state": "TEXT DEFAULT ''",
                  "postal_code": "TEXT DEFAULT ''"},
    "customers": {"gstin": "TEXT DEFAULT ''"},
    "orders": {"submitted_by": "TEXT", "submitted_at": "TEXT", "approved_by": "TEXT", "approved_at": "TEXT"},
    "order_lines": {"tax_rate": "REAL DEFAULT 0", "requested_qty": "REAL", "supplier_id": "TEXT"},
    "repair_invoices": {"taxable_value": "REAL", "tax_total": "REAL DEFAULT 0", "grand_total": "REAL",
                        "tax_mode": "TEXT DEFAULT ''", "place_of_supply": "TEXT DEFAULT ''",
                        "bill_to_name": "TEXT DEFAULT ''", "bill_to_gstin": "TEXT DEFAULT ''"},
    "repair_invoice_lines": {"tax_rate": "REAL DEFAULT 0", "tax_amount": "REAL DEFAULT 0"},
}


def _migrate_v29(con: sqlite3.Connection) -> None:
    """Add v2.9 columns to existing databases without touching existing data.

    Existing order lines keep tax_rate 0 (they were created without GST); new lines snapshot the product rate.
    """
    for table, cols in V29_COLUMNS.items():
        existing = {r["name"] for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
        for col, ddl in cols.items():
            if col not in existing:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
    # Older lines inherit the PO's supplier; otherwise preserve the product's default vendor.
    con.execute("""UPDATE order_lines SET supplier_id=COALESCE(
                    (SELECT o.supplier_id FROM orders o WHERE o.order_id=order_lines.order_id),
                    (SELECT p.supplier_id FROM products p WHERE p.product_id=order_lines.product_id))
                 WHERE supplier_id IS NULL""")


def _seed_demo(con: sqlite3.Connection) -> None:
    required = ["customers.csv", "suppliers.csv", "products.csv", "inventory.csv"]
    missing = [f for f in required if not (DEMO_DATA_DIR / f).exists()]
    if missing:
        from .demo_data import generate_demo_files
        generate_demo_files(DEMO_DATA_DIR)
    customers = pd.read_csv(DEMO_DATA_DIR / "customers.csv").fillna("")
    suppliers = pd.read_csv(DEMO_DATA_DIR / "suppliers.csv").fillna("")
    products = pd.read_csv(DEMO_DATA_DIR / "products.csv").fillna("")
    inventory = pd.read_csv(DEMO_DATA_DIR / "inventory.csv").fillna("")

    con.executemany(
        """INSERT INTO customers (customer_id,customer_name,brand,address,city,state,postal_code,country,email,phone,markup_percent,status,source_type)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        [tuple(_as_value(r[k]) for k in ["customer_id","customer_name","brand","address","city","state","postal_code","country","email","phone","markup_percent","status","source_type"])
         for r in customers.to_dict("records")]
    )
    con.executemany(
        """INSERT INTO suppliers (supplier_id,supplier_name,contact_name,email,phone,lead_time_days,city,status,source_type)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        [tuple(_as_value(r[k]) for k in ["supplier_id","supplier_name","contact_name","email","phone","lead_time_days","city","status","source_type"])
         for r in suppliers.to_dict("records")]
    )
    con.executemany(
        """INSERT INTO products (product_id,sku,product_name,description,oem_number,category,supplier_id,unit_cost,default_markup,unit,status,data_source)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        [tuple(_as_value(r[k]) for k in ["product_id","sku","product_name","description","oem_number","category","supplier_id","unit_cost","default_markup","unit","status","data_source"])
         for r in products.to_dict("records")]
    )
    now = date.today().isoformat()
    inv_columns = ["customer_id","product_id","on_hand","reserved","minimum_qty","maximum_qty","reorder_point","lead_time_days","markup_percent","target_qty","source_rows","data_quality_note"]
    inv_records = [tuple(_as_value(r[k]) for k in inv_columns) for r in inventory.to_dict("records")]
    con.executemany(
        """INSERT INTO inventory (customer_id,product_id,on_hand,reserved,minimum_qty,maximum_qty,reorder_point,lead_time_days,markup_percent,target_qty,source_rows,data_quality_note)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", inv_records
    )
    tx = []
    for r in inventory.to_dict("records"):
        q = float(r["on_hand"])
        tx.append((r["customer_id"], r["product_id"], now, "OPENING_BALANCE", q, 0.0, q,
                   "DEMO-INITIAL", "Synthetic demo opening stock snapshot", "System"))
    con.executemany(
        """INSERT INTO inventory_transactions (customer_id,product_id,transaction_date,transaction_type,quantity_change,qty_before,qty_after,reference,notes,created_by)
           VALUES (?,?,?,?,?,?,?,?,?,?)""", tx
    )
    # Keep the compact synthetic daily demand history available to the forecasting demo.
    history_path = DEMO_DATA_DIR / "sales_history.csv"
    if history_path.exists():
        history = pd.read_csv(history_path).fillna(0)
        product_lookup = products.set_index("sku")[ ["product_id", "unit_cost"] ].to_dict("index")
        history_rows = []
        for r in history.to_dict("records"):
            product = product_lookup.get(str(r.get("product_sku", "")))
            if not product:
                continue
            qty = float(r.get("sales_qty", 0) or 0)
            cost = float(product.get("unit_cost", 0) or 0)
            history_rows.append((str(r["customer_id"]), str(product["product_id"]), "", "DEMO-HISTORICAL",
                                 "Synthetic demo", qty, str(r["date"]), cost, cost, round(qty * cost, 2), "",
                                 "Not Required", "Synthetic daily demand observation; not a posted repair invoice",
                                 f"SYNTH-{r['customer_id']}-{r['product_sku']}-{r['date']}"))
        con.executemany("""INSERT OR IGNORE INTO usage_transactions(customer_id,product_id,vehicle_ref,repair_order,technician,
                           quantity_used,usage_date,unit_cost,selling_price,total_value,insurance_claim_ref,claim_status,notes,source_transaction_id)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", history_rows)
    con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                ("INITIALIZE", "DATABASE", str(len(inventory)), "Seeded synthetic demonstration inventory data."))


def _password_hash(password: str, salt: bytes | None = None) -> str:
    if not isinstance(password, str) or len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")
    salt = salt or secrets.token_bytes(16)
    rounds = 310_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return f"pbkdf2_sha256${rounds}${salt.hex()}${digest.hex()}"


def _verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt_hex, digest_hex = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(rounds))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _ensure_demo_users(con: sqlite3.Connection) -> None:
    """Create local-only demonstration logins once; replace these before real use."""
    if con.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]:
        return
    first_customer = con.execute("SELECT customer_id FROM customers ORDER BY customer_name LIMIT 1").fetchone()
    technician_customer = first_customer["customer_id"] if first_customer else None
    demo_users = [
        ("USR-ADMIN", "admin", "Demo Administrator", _password_hash("Admin@12345"), "Admin", None),
        ("USR-MANAGER", "manager", "Demo Inventory Manager", _password_hash("Manager@12345"), "Manager", None),
        ("USR-TECH", "technician", "Demo Technician", _password_hash("Tech@12345"), "Technician", technician_customer),
    ]
    con.executemany("INSERT INTO users(user_id,username,full_name,password_hash,role,customer_id) VALUES(?,?,?,?,?,?)", demo_users)


def authenticate_user(username: str, password: str) -> dict | None:
    with get_connection() as con:
        row = con.execute("SELECT user_id,username,full_name,password_hash,role,customer_id,is_active FROM users WHERE lower(username)=lower(?)", (username.strip(),)).fetchone()
    if not row or not row["is_active"] or not _verify_password(password, row["password_hash"]):
        return None
    return {k: row[k] for k in ["user_id", "username", "full_name", "role", "customer_id"]}


def get_users() -> pd.DataFrame:
    with get_connection() as con:
        return pd.read_sql_query("SELECT user_id,username,full_name,role,customer_id,is_active,created_at FROM users ORDER BY role,username", con)


def create_user(username: str, full_name: str, password: str, role: str, customer_id: str | None = None) -> str:
    role = str(role).title()
    if role not in {"Admin", "Manager", "Technician"}:
        raise ValueError("Role must be Admin, Manager or Technician.")
    if not username.strip() or not full_name.strip():
        raise ValueError("Username and full name are required.")
    if role == "Technician" and not customer_id:
        raise ValueError("A technician must be assigned to a customer/body shop.")
    user_id = f"USR-{uuid.uuid4().hex[:10].upper()}"
    with get_connection() as con:
        con.execute("INSERT INTO users(user_id,username,full_name,password_hash,role,customer_id) VALUES(?,?,?,?,?,?)",
                    (user_id, username.strip(), full_name.strip(), _password_hash(password), role, customer_id if role == "Technician" else None))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("CREATE", "USER", user_id, f"Created {role} login '{username.strip()}'."))
    return user_id


def set_user_active(user_id: str, active: bool) -> None:
    with get_connection() as con:
        con.execute("UPDATE users SET is_active=? WHERE user_id=?", (1 if active else 0, user_id))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("USER_STATUS", "USER", user_id, f"User active set to {bool(active)}."))

def get_customers(include_inactive: bool = False) -> pd.DataFrame:
    with get_connection() as con:
        q = "SELECT * FROM customers" + ("" if include_inactive else " WHERE status='Active'") + " ORDER BY customer_name"
        return pd.read_sql_query(q, con)


def get_suppliers(include_inactive: bool = False) -> pd.DataFrame:
    with get_connection() as con:
        q = "SELECT * FROM suppliers" + ("" if include_inactive else " WHERE status='Active'") + " ORDER BY supplier_name"
        return pd.read_sql_query(q, con)


def get_products(search: str = "") -> pd.DataFrame:
    with get_connection() as con:
        q = """SELECT p.*, s.supplier_name, s.lead_time_days AS supplier_default_lead_time
               FROM products p LEFT JOIN suppliers s ON s.supplier_id=p.supplier_id WHERE p.status='Active'"""
        params: list[object] = []
        if search:
            q += " AND (p.sku LIKE ? OR p.product_name LIKE ? OR p.oem_number LIKE ? OR p.description LIKE ?)"
            pat = f"%{search}%"
            params.extend([pat, pat, pat, pat])
        q += " ORDER BY p.product_name"
        return pd.read_sql_query(q, con, params=params)


def get_inventory(customer_id: str | None = None, search: str = "") -> pd.DataFrame:
    q = """SELECT i.*, c.customer_name, c.brand, c.markup_percent AS customer_markup,
                    p.sku, p.product_name, p.description, p.oem_number, p.category, p.supplier_id,
                    p.unit_cost, p.default_markup, p.unit, p.data_source, s.supplier_name,
                    p.pack_size, p.min_order_qty, p.tax_rate, p.hsn_code,
                    COALESCE(i.markup_percent,c.markup_percent,p.default_markup,0) AS effective_markup,
                    p.unit_cost * (1 + COALESCE(i.markup_percent,c.markup_percent,p.default_markup,0)/100.0) AS selling_price
             FROM inventory i JOIN customers c ON c.customer_id=i.customer_id
             JOIN products p ON p.product_id=i.product_id LEFT JOIN suppliers s ON s.supplier_id=p.supplier_id
             WHERE c.status='Active' AND p.status='Active'"""
    params: list[object] = []
    if customer_id:
        q += " AND i.customer_id=?"; params.append(customer_id)
    if search:
        q += " AND (p.sku LIKE ? OR p.product_name LIKE ? OR p.oem_number LIKE ? OR p.description LIKE ? OR c.customer_name LIKE ?)"
        pat = f"%{search}%"; params.extend([pat, pat, pat, pat, pat])
    q += " ORDER BY c.customer_name,p.product_name"
    with get_connection() as con:
        return pd.read_sql_query(q, con, params=params)


def get_orders(customer_id: str | None = None, status: str | None = None) -> pd.DataFrame:
    q = """SELECT o.*, c.customer_name,
             CASE WHEN COUNT(DISTINCT COALESCE(ol.supplier_id,o.supplier_id)) > 1 THEN 'Multiple suppliers'
                  ELSE MAX(COALESCE(sl.supplier_name,s.supplier_name)) END AS supplier_name,
             COUNT(ol.line_id) AS line_count,
             COALESCE(SUM(ol.quantity_ordered*ol.unit_cost),0) AS total_amount,
             COALESCE(SUM(ROUND(ol.quantity_ordered*ol.unit_cost*COALESCE(ol.tax_rate,0)/100.0,2)),0) AS total_tax,
             COALESCE(SUM(ol.quantity_ordered*ol.unit_cost),0)
               + COALESCE(SUM(ROUND(ol.quantity_ordered*ol.unit_cost*COALESCE(ol.tax_rate,0)/100.0,2)),0) AS grand_total,
             COALESCE(SUM(ol.quantity_ordered),0) AS total_units,
             COALESCE(SUM(ol.quantity_ordered-ol.quantity_received),0) AS pending_units
             FROM orders o JOIN customers c ON c.customer_id=o.customer_id
             LEFT JOIN suppliers s ON s.supplier_id=o.supplier_id
             LEFT JOIN order_lines ol ON ol.order_id=o.order_id
             LEFT JOIN suppliers sl ON sl.supplier_id=COALESCE(ol.supplier_id,o.supplier_id) WHERE 1=1"""
    params: list[object] = []
    if customer_id:
        q += " AND o.customer_id=?"; params.append(customer_id)
    if status and status != "All":
        q += " AND o.status=?"; params.append(status)
    q += " GROUP BY o.order_id ORDER BY o.created_at DESC"
    with get_connection() as con:
        return pd.read_sql_query(q, con, params=params)


def get_order_lines(order_id: str) -> pd.DataFrame:
    with get_connection() as con:
        return pd.read_sql_query(
            """SELECT ol.*,p.sku,p.product_name,p.oem_number,p.pack_size,p.min_order_qty,p.hsn_code,
                      COALESCE(ol.supplier_id,o.supplier_id,p.supplier_id) AS effective_supplier_id,
                      s.supplier_name
               FROM order_lines ol JOIN products p ON p.product_id=ol.product_id
               JOIN orders o ON o.order_id=ol.order_id
               LEFT JOIN suppliers s ON s.supplier_id=COALESCE(ol.supplier_id,o.supplier_id,p.supplier_id)
               WHERE ol.order_id=? ORDER BY ol.line_id""",
            con, params=[order_id]
        )


def get_usage_transactions(customer_id: str | None = None, start_date: str | None = None, end_date: str | None = None) -> pd.DataFrame:
    q = """SELECT u.*,c.customer_name,p.sku,p.product_name,p.oem_number FROM usage_transactions u
           JOIN customers c ON c.customer_id=u.customer_id JOIN products p ON p.product_id=u.product_id WHERE 1=1"""
    params: list[object] = []
    if customer_id:
        q += " AND u.customer_id=?"; params.append(customer_id)
    if start_date:
        q += " AND u.usage_date>=?"; params.append(start_date)
    if end_date:
        q += " AND u.usage_date<=?"; params.append(end_date)
    q += " ORDER BY u.usage_date DESC,u.usage_id DESC"
    with get_connection() as con:
        return pd.read_sql_query(q, con, params=params)


def get_transactions(customer_id: str | None = None, product_id: str | None = None, start_date: str | None = None, end_date: str | None = None) -> pd.DataFrame:
    q = """SELECT t.*,c.customer_name,p.sku,p.product_name FROM inventory_transactions t
           JOIN customers c ON c.customer_id=t.customer_id JOIN products p ON p.product_id=t.product_id WHERE 1=1"""
    params: list[object] = []
    if customer_id:
        q += " AND t.customer_id=?"; params.append(customer_id)
    if product_id:
        q += " AND t.product_id=?"; params.append(product_id)
    if start_date:
        q += " AND t.transaction_date>=?"; params.append(start_date)
    if end_date:
        q += " AND t.transaction_date<=?"; params.append(end_date)
    q += " ORDER BY t.transaction_date DESC,t.transaction_id DESC"
    with get_connection() as con:
        return pd.read_sql_query(q, con, params=params)


def get_audit_log(limit: int = 100) -> pd.DataFrame:
    with get_connection() as con:
        return pd.read_sql_query("SELECT * FROM audit_log ORDER BY created_at DESC,log_id DESC LIMIT ?", con, params=[limit])


def add_customer(payload: dict) -> str:
    customer_id = payload.get("customer_id") or f"CUST-{uuid.uuid4().hex[:8].upper()}"
    vals = [customer_id, payload["customer_name"], payload.get("brand") or payload["customer_name"], payload.get("address", ""),
            payload.get("city", ""), payload.get("state", ""), payload.get("postal_code", ""), payload.get("country", "India"),
            payload.get("email", ""), payload.get("phone", ""), float(payload.get("markup_percent", 0) or 0),
            payload.get("status", "Active"), payload.get("source_type", "User added"), str(payload.get("gstin", "") or "").strip().upper()]
    with get_connection() as con:
        con.execute("""INSERT INTO customers(customer_id,customer_name,brand,address,city,state,postal_code,country,email,phone,markup_percent,status,source_type,gstin)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", vals)
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("CREATE", "CUSTOMER", customer_id, f"Customer '{payload['customer_name']}' created."))
    return customer_id


def update_customer(customer_id: str, payload: dict) -> None:
    fields = ["customer_name", "brand", "address", "city", "state", "postal_code", "country", "email", "phone", "markup_percent", "status"]
    if "gstin" in payload:
        fields.append("gstin")
        payload = {**payload, "gstin": str(payload.get("gstin") or "").strip().upper()}
    assignments = ",".join(f"{field}=?" for field in fields)
    values = [payload.get(field, "") for field in fields] + [customer_id]
    with get_connection() as con:
        con.execute(f"UPDATE customers SET {assignments} WHERE customer_id=?", values)
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("UPDATE", "CUSTOMER", customer_id, "Customer details updated."))


def add_supplier(payload: dict) -> str:
    supplier_id = payload.get("supplier_id") or f"SUP-{uuid.uuid4().hex[:8].upper()}"
    with get_connection() as con:
        con.execute("""INSERT INTO suppliers(supplier_id,supplier_name,contact_name,email,phone,lead_time_days,city,status,source_type,
                                             gstin,address,state,postal_code)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", (supplier_id, payload["supplier_name"], payload.get("contact_name", ""),
                      payload.get("email", ""), payload.get("phone", ""), int(payload.get("lead_time_days", 7)),
                      payload.get("city", ""), payload.get("status", "Active"), "User added",
                      str(payload.get("gstin", "") or "").strip().upper(), payload.get("address", ""), payload.get("state", ""),
                      payload.get("postal_code", "")))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("CREATE", "SUPPLIER", supplier_id, f"Supplier '{payload['supplier_name']}' created."))
    return supplier_id


def update_supplier(supplier_id: str, payload: dict) -> None:
    fields = [f for f in ["supplier_name", "contact_name", "email", "phone", "lead_time_days", "city", "status",
                          "gstin", "address", "state", "postal_code"] if f in payload]
    if not fields:
        return
    if "gstin" in payload:
        payload = {**payload, "gstin": str(payload.get("gstin") or "").strip().upper()}
    with get_connection() as con:
        con.execute(f"UPDATE suppliers SET {','.join(f + '=?' for f in fields)} WHERE supplier_id=?",
                    [payload[f] for f in fields] + [supplier_id])
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("UPDATE", "SUPPLIER", supplier_id, "Supplier details updated."))


def update_product_rules(product_ids: list[str], pack_size=None, min_order_qty=None, tax_rate=None,
                         hsn_code=None, changed_by: str = "Manager") -> tuple[bool, str]:
    """Set ordering rules (pack size, MOQ) and GST data (rate, HSN) for one or many products.

    Only the arguments that are not None are changed. pack_size 0 clears the pack rule.
    """
    ids = [str(x) for x in dict.fromkeys(product_ids or [])]
    if not ids:
        return False, "Select at least one product."
    sets, vals = [], []
    if pack_size is not None:
        if float(pack_size) < 0:
            return False, "Pack size cannot be negative."
        sets.append("pack_size=?"); vals.append(float(pack_size) if float(pack_size) > 0 else None)
    if min_order_qty is not None:
        if float(min_order_qty) < 0:
            return False, "Minimum order quantity cannot be negative."
        sets.append("min_order_qty=?"); vals.append(float(min_order_qty))
    if tax_rate is not None:
        if not 0 <= float(tax_rate) <= 100:
            return False, "GST rate must be between 0 and 100%."
        sets.append("tax_rate=?"); vals.append(float(tax_rate))
    if hsn_code is not None:
        sets.append("hsn_code=?"); vals.append(str(hsn_code).strip())
    if not sets:
        return False, "Nothing to update."
    with get_connection() as con:
        for start in range(0, len(ids), 500):
            chunk = ids[start:start + 500]
            con.execute(f"UPDATE products SET {','.join(sets)} WHERE product_id IN ({','.join('?' * len(chunk))})", vals + chunk)
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("UPDATE", "PRODUCT", ids[0] if len(ids) == 1 else f"{len(ids)} products",
                     f"{changed_by} updated ordering/tax rules ({', '.join(x.split('=')[0] for x in sets)}) for {len(ids)} product(s)."))
    return True, f"Ordering and tax rules updated for {len(ids):,} product(s)."


def add_product(payload: dict, customer_id: str | None = None, initial_stock: float = 0,
                minimum_qty: float = 0, maximum_qty: float = 0, lead_time_days: int = DEFAULT_LEAD_TIME_DAYS) -> str:
    product_id = payload.get("product_id") or f"PROD-{uuid.uuid4().hex[:10].upper()}"
    with get_connection() as con:
        con.execute("""INSERT INTO products(product_id,sku,product_name,description,oem_number,category,supplier_id,unit_cost,default_markup,unit,status,data_source,
                                            pack_size,min_order_qty,tax_rate,hsn_code)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            product_id, payload["sku"], payload["product_name"], payload.get("description", ""), payload.get("oem_number", ""),
            payload.get("category", "Unclassified"), payload.get("supplier_id") or None, float(payload.get("unit_cost", 0) or 0),
            float(payload.get("default_markup", 0) or 0), payload.get("unit", "each"), payload.get("status", "Active"), "User added",
            (float(payload["pack_size"]) if payload.get("pack_size") else None), float(payload.get("min_order_qty", 0) or 0),
            float(payload.get("tax_rate", DEFAULT_GST_RATE) if payload.get("tax_rate") is not None else DEFAULT_GST_RATE),
            str(payload.get("hsn_code", "") or "")))
        if customer_id:
            con.execute("""INSERT INTO inventory(customer_id,product_id,on_hand,reserved,minimum_qty,maximum_qty,reorder_point,lead_time_days,markup_percent,target_qty,source_rows,data_quality_note)
                          VALUES(?,?,?,?,?,?,?,?,?,?,1,'')""", (customer_id, product_id, initial_stock, 0, minimum_qty, maximum_qty,
                          minimum_qty or None, lead_time_days, None, maximum_qty or None))
            con.execute("""INSERT INTO inventory_transactions(customer_id,product_id,transaction_date,transaction_type,quantity_change,qty_before,qty_after,reference,notes)
                          VALUES(?,?,?,?,?,?,?,?,?)""", (customer_id, product_id, date.today().isoformat(), "INITIAL_STOCK", initial_stock, 0, initial_stock,
                          "PRODUCT-CREATE", "Initial quantity for newly created customer-product record."))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("CREATE", "PRODUCT", product_id, f"Product '{payload['sku']}' created."))
    return product_id


def record_usage(payload: dict, allow_negative: bool = False) -> tuple[bool, str]:
    """Record repair consumption and atomically deduct on-hand stock."""
    quantity = float(payload["quantity_used"])
    if quantity <= 0:
        return False, "Usage quantity must be greater than zero."
    actor = str(payload.get("created_by") or payload.get("technician") or "Demo User")
    with get_connection() as con:
        row = con.execute("""SELECT i.*,p.unit_cost,c.markup_percent AS customer_markup,p.default_markup
                            FROM inventory i JOIN products p ON p.product_id=i.product_id
                            JOIN customers c ON c.customer_id=i.customer_id WHERE i.customer_id=? AND i.product_id=?""",
                          (payload["customer_id"], payload["product_id"])).fetchone()
        if not row:
            return False, "No inventory record exists for this customer and product."
        available = max(0.0, float(row["on_hand"]) - float(row["reserved"] or 0))
        if quantity > available and not allow_negative:
            return False, f"Insufficient available stock ({available:g} units). Usage was not recorded."
        before = float(row["on_hand"])
        after = before - quantity
        markup = row["markup_percent"] if row["markup_percent"] is not None else (row["customer_markup"] if row["customer_markup"] is not None else row["default_markup"] or 0)
        cost = float(row["unit_cost"] or 0)
        price = cost * (1 + float(markup or 0) / 100.0)
        usage_date = str(payload.get("usage_date") or date.today().isoformat())
        cur = con.execute("""INSERT INTO usage_transactions(customer_id,product_id,vehicle_ref,repair_order,technician,quantity_used,usage_date,unit_cost,selling_price,total_value,insurance_claim_ref,claim_status,notes)
                             VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            payload["customer_id"], payload["product_id"], payload.get("vehicle_ref", ""), payload.get("repair_order", ""),
            payload.get("technician", actor), quantity, usage_date, cost, price, price*quantity,
            payload.get("insurance_claim_ref", ""), payload.get("claim_status", "Not Required"), payload.get("notes", "")))
        con.execute("UPDATE inventory SET on_hand=?,updated_at=CURRENT_TIMESTAMP WHERE customer_id=? AND product_id=?",
                    (after, payload["customer_id"], payload["product_id"]))
        con.execute("""INSERT INTO inventory_transactions(customer_id,product_id,transaction_date,transaction_type,quantity_change,qty_before,qty_after,reference,notes,created_by)
                        VALUES(?,?,?,?,?,?,?,?,?,?)""", (
            payload["customer_id"], payload["product_id"], usage_date, "USAGE", -quantity, before, after,
            payload.get("repair_order", f"USAGE-{cur.lastrowid}"), "Product consumed during vehicle repair.", actor))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("USAGE", "INVENTORY", f"{payload['customer_id']}:{payload['product_id']}",
                     f"{actor} recorded usage of {quantity:g} units; on-hand changed from {before:g} to {after:g}."))
    return True, f"Usage recorded. On-hand stock decreased from {before:g} to {after:g}."




def get_demand_history(customer_id: str | None = None) -> pd.DataFrame:
    """Return dated consumption history in the shape expected by rules/forecasting."""
    q = """SELECT u.customer_id,p.sku AS product_sku,u.usage_date AS date,
                  SUM(u.quantity_used) AS sales_qty, MAX(u.notes) AS data_source
           FROM usage_transactions u JOIN products p ON p.product_id=u.product_id
           WHERE 1=1"""
    params = []
    if customer_id:
        q += " AND u.customer_id=?"; params.append(customer_id)
    q += " GROUP BY u.customer_id,p.sku,u.usage_date ORDER BY u.usage_date"
    with get_connection() as con:
        return pd.read_sql_query(q, con, params=params)


def create_repair_invoice(payload: dict, lines: list[dict], allow_negative: bool = False) -> tuple[bool, str]:
    """Create a repair invoice and deduct every used product atomically."""
    cleaned = []
    for line in lines:
        qty = float(line.get("quantity", 0) or 0)
        if qty > 0:
            cleaned.append({"product_id": str(line["product_id"]), "quantity": qty})
    if not cleaned:
        return False, "Select at least one product and enter a positive quantity."
    invoice_number = str(payload.get("invoice_number", "")).strip()
    repair_order = str(payload.get("repair_order", "")).strip()
    if not invoice_number or not repair_order:
        return False, "Invoice number and repair order/job card are required."
    customer_id = str(payload["customer_id"])
    invoice_id = f"INV-{uuid.uuid4().hex[:12].upper()}"
    invoice_date = str(payload.get("invoice_date") or date.today().isoformat())
    actor = str(payload.get("created_by") or "Demo User")
    apply_tax = bool(payload.get("apply_tax", True))
    total_invoice_value = 0.0
    total_tax = 0.0
    with get_connection() as con:
        shop = con.execute("SELECT state FROM customers WHERE customer_id=?", (customer_id,)).fetchone()
        shop_state = (shop["state"] if shop else "") or ""
        place_of_supply = str(payload.get("place_of_supply") or shop_state or "").strip()
        tax_mode = gst_mode(shop_state, place_of_supply) if apply_tax else "NONE"
        if con.execute("SELECT 1 FROM repair_invoices WHERE invoice_number=?", (invoice_number,)).fetchone():
            return False, f"Invoice number {invoice_number} already exists."
        computed = []
        for line in cleaned:
            row = con.execute("""SELECT i.on_hand,i.reserved,p.unit_cost,COALESCE(p.tax_rate,?) AS tax_rate,
                                  COALESCE(i.markup_percent,c.markup_percent,p.default_markup,0) AS markup
                               FROM inventory i JOIN products p ON p.product_id=i.product_id
                               JOIN customers c ON c.customer_id=i.customer_id
                               WHERE i.customer_id=? AND i.product_id=?""",
                              (DEFAULT_GST_RATE, customer_id, line["product_id"])).fetchone()
            if not row:
                return False, f"Product {line['product_id']} is not stocked for this body shop."
            available = max(0.0, float(row["on_hand"]) - float(row["reserved"] or 0))
            if line["quantity"] > available and not allow_negative:
                return False, f"Insufficient available stock for {line['product_id']} ({available:g} available). Invoice was not created."
            cost = float(row["unit_cost"] or 0)
            price = cost * (1 + float(row["markup"] or 0) / 100.0)
            rate = float(row["tax_rate"] or 0) if apply_tax else 0.0
            value, tax, _ = line_tax(line["quantity"], price, rate)
            total_invoice_value += value
            total_tax += tax
            computed.append({**line, "before": float(row["on_hand"]), "after": float(row["on_hand"])-line["quantity"],
                             "unit_cost": cost, "selling_price": price, "total_value": value, "tax_rate": rate, "tax_amount": tax})
        total_invoice_value = round(total_invoice_value, 2); total_tax = round(total_tax, 2)
        con.execute("""INSERT INTO repair_invoices(invoice_id,invoice_number,customer_id,repair_order,vehicle_ref,
                       invoice_date,technician,insurance_claim_ref,claim_status,total_value,notes,created_by,
                       taxable_value,tax_total,grand_total,tax_mode,place_of_supply,bill_to_name,bill_to_gstin)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (invoice_id, invoice_number, customer_id, repair_order, payload.get("vehicle_ref",""),
                     invoice_date, payload.get("technician",""), payload.get("insurance_claim_ref",""),
                     payload.get("claim_status","Not Required"), total_invoice_value, payload.get("notes",""), actor,
                     total_invoice_value, total_tax, round(total_invoice_value + total_tax, 2), tax_mode, place_of_supply,
                     str(payload.get("bill_to_name","") or ""), str(payload.get("bill_to_gstin","") or "").strip().upper()))
        for line in computed:
            con.execute("""INSERT INTO repair_invoice_lines(invoice_id,product_id,quantity_used,unit_cost,selling_price,total_value,tax_rate,tax_amount)
                           VALUES(?,?,?,?,?,?,?,?)""",
                        (invoice_id,line["product_id"],line["quantity"],line["unit_cost"],line["selling_price"],line["total_value"],
                         line["tax_rate"],line["tax_amount"]))
            con.execute("UPDATE inventory SET on_hand=?,updated_at=CURRENT_TIMESTAMP WHERE customer_id=? AND product_id=?",
                        (line["after"],customer_id,line["product_id"]))
            con.execute("""INSERT INTO usage_transactions(customer_id,product_id,vehicle_ref,repair_order,technician,
                           quantity_used,usage_date,unit_cost,selling_price,total_value,insurance_claim_ref,claim_status,notes)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (customer_id,line["product_id"],payload.get("vehicle_ref",""),repair_order,payload.get("technician",""),
                         line["quantity"],invoice_date,line["unit_cost"],line["selling_price"],line["total_value"],
                         payload.get("insurance_claim_ref",""),payload.get("claim_status","Not Required"),
                         f"Consumed on repair invoice {invoice_number}. {payload.get('notes','')}"))
            con.execute("""INSERT INTO inventory_transactions(customer_id,product_id,transaction_date,transaction_type,
                           quantity_change,qty_before,qty_after,reference,notes,created_by)
                           VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        (customer_id,line["product_id"],invoice_date,"USAGE",-line["quantity"],line["before"],line["after"],
                         invoice_number,f"Product consumed for repair order {repair_order}.",actor))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("INVOICE","REPAIR_INVOICE",invoice_id,
                     f"{actor} created repair invoice {invoice_number}; {len(computed)} product line(s), total {total_invoice_value:.2f}."))
    return True, (f"Repair invoice {invoice_number} created. {len(computed)} product line(s) deducted from inventory; "
                  f"taxable value {total_invoice_value:.2f}, GST {total_tax:.2f}, invoice total {total_invoice_value + total_tax:.2f}.")


def get_repair_invoices(customer_id: str | None = None) -> pd.DataFrame:
    q = """SELECT i.*,c.customer_name FROM repair_invoices i JOIN customers c ON c.customer_id=i.customer_id WHERE 1=1"""
    params = []
    if customer_id:
        q += " AND i.customer_id=?"; params.append(customer_id)
    q += " ORDER BY i.invoice_date DESC,i.created_at DESC"
    with get_connection() as con:
        return pd.read_sql_query(q, con, params=params)


def get_repair_invoice_lines(invoice_id: str) -> pd.DataFrame:
    with get_connection() as con:
        return pd.read_sql_query("""SELECT l.*,p.sku,p.product_name,p.oem_number
                                  FROM repair_invoice_lines l JOIN products p ON p.product_id=l.product_id
                                  WHERE l.invoice_id=? ORDER BY l.invoice_line_id""", con, params=[invoice_id])


def get_repair_invoice_report(invoice_id: str) -> tuple[dict | None, pd.DataFrame]:
    """Return printable repair invoice header and line details including each product's default supplier."""
    with get_connection() as con:
        header = con.execute("""SELECT i.*,c.customer_name,c.brand,c.address,c.city,c.state,c.postal_code,c.country,
                                      c.email AS customer_email,c.phone AS customer_phone,c.gstin AS customer_gstin
                               FROM repair_invoices i JOIN customers c ON c.customer_id=i.customer_id
                               WHERE i.invoice_id=?""", (invoice_id,)).fetchone()
        if not header:
            return None, pd.DataFrame()
        lines = pd.read_sql_query("""SELECT l.*,p.sku,p.product_name,p.oem_number,p.description,p.hsn_code,
                                          s.supplier_name,s.contact_name AS supplier_contact,
                                          s.email AS supplier_email,s.phone AS supplier_phone
                                   FROM repair_invoice_lines l JOIN products p ON p.product_id=l.product_id
                                   LEFT JOIN suppliers s ON s.supplier_id=p.supplier_id
                                   WHERE l.invoice_id=? ORDER BY l.invoice_line_id""", con, params=[invoice_id])
        return dict(header), lines


def adjust_stock(customer_id: str, product_id: str, delta: float, reason: str, reference: str = "", created_by: str = "Demo User") -> tuple[bool, str]:
    if abs(float(delta)) < 1e-12:
        return False, "Adjustment quantity cannot be zero."
    with get_connection() as con:
        row = con.execute("SELECT on_hand,reserved FROM inventory WHERE customer_id=? AND product_id=?", (customer_id, product_id)).fetchone()
        if not row:
            return False, "Inventory record not found."
        before = float(row["on_hand"]); after = before + float(delta)
        if after < 0:
            return False, "Adjustment would result in negative on-hand stock. Review the quantity or use a documented exceptional usage transaction."
        con.execute("UPDATE inventory SET on_hand=?,updated_at=CURRENT_TIMESTAMP WHERE customer_id=? AND product_id=?", (after, customer_id, product_id))
        con.execute("""INSERT INTO inventory_transactions(customer_id,product_id,transaction_date,transaction_type,quantity_change,qty_before,qty_after,reference,notes,created_by)
                      VALUES(?,?,?,?,?,?,?,?,?,?)""", (customer_id, product_id, date.today().isoformat(), "ADJUSTMENT", float(delta), before, after, reference, reason, created_by))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)", ("ADJUST", "INVENTORY", f"{customer_id}:{product_id}", f"Stock adjusted by {delta:g}. Reason: {reason}"))
    return True, f"Stock adjusted. New on-hand quantity: {after:g}."


# ---------------------------------------------------------------------------
# v2.9 purchase-order engine: multi-line POs, pack-size/MOQ rounding, GST snapshot,
# draft editing and an approval workflow.
# ---------------------------------------------------------------------------
PO_STATUSES = ["Draft", "Pending Approval", "Ordered", "Partially Received", "Received", "Cancelled"]


def _is_blank(value) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        pass
    return str(value).strip() in {"", "nan", "None", "NaN", "<NA>"}


def _product_rules(con, product_id: str):
    return con.execute("""SELECT product_id,sku,product_name,unit_cost,pack_size,min_order_qty,
                                 COALESCE(tax_rate, ?) AS tax_rate, hsn_code, supplier_id
                          FROM products WHERE product_id=?""", (DEFAULT_GST_RATE, product_id)).fetchone()


def _final_qty(con, product_id: str, qty: float, apply_rules: bool) -> tuple[float, str]:
    if not apply_rules:
        return float(qty), ""
    p = _product_rules(con, product_id)
    if not p:
        return float(qty), ""
    return round_to_order_rules(qty, p["pack_size"], p["min_order_qty"])


def _insert_order_line(con, order_id: str, product_id: str, qty: float, requested: float | None = None,
                       supplier_id: str | None = None) -> None:
    p = _product_rules(con, product_id)
    line_supplier = supplier_id or (p["supplier_id"] if p else None)
    con.execute("""INSERT INTO order_lines(order_id,product_id,quantity_ordered,quantity_received,unit_cost,tax_rate,requested_qty,supplier_id)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (order_id, product_id, float(qty), 0.0, float((p["unit_cost"] if p else 0) or 0),
                 float((p["tax_rate"] if p else DEFAULT_GST_RATE) or 0), float(requested if requested is not None else qty), line_supplier))


def _new_order_ids() -> tuple[str, str]:
    return f"ORD-{uuid.uuid4().hex[:10].upper()}", f"PO-{date.today():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"


def _merge_duplicate_lines(lines: list[dict]) -> tuple[dict[str, float], list[str]]:
    merged: dict[str, float] = {}
    errors = []
    for line in lines or []:
        try:
            qty = float(line.get("quantity", 0) or 0)
        except (TypeError, ValueError):
            errors.append(f"Product {line.get('product_id')} has an invalid quantity."); continue
        if qty < 0:
            errors.append(f"Product {line.get('product_id')} has a negative quantity."); continue
        pid = str(line["product_id"])
        merged[pid] = merged.get(pid, 0.0) + qty
    return merged, errors


def create_manual_purchase_order(customer_id: str, supplier_id: str | None, lines: list[dict],
                                 expected_delivery_date: str | None = None, notes: str = "", status: str = "Draft",
                                 created_by: str = "Demo User", apply_pack_rounding: bool = True,
                                 require_supplier: bool = False) -> dict:
    """Create ONE purchase order containing any number of product lines.

    Duplicate products are summed; quantities can be rounded up to pack size / MOQ; unit cost and GST rate
    are snapshotted on each line. Returns {"ok", "message", "order_id", "order_number", "adjustments"}.
    """
    merged, errors = _merge_duplicate_lines(lines)
    merged = {k: v for k, v in merged.items() if v > 0}
    if errors:
        return {"ok": False, "message": errors[0], "order_id": None, "order_number": None, "adjustments": []}
    if not merged:
        return {"ok": False, "message": "Add at least one order line with a positive quantity.", "order_id": None,
                "order_number": None, "adjustments": []}
    if require_supplier and _is_blank(supplier_id):
        return {"ok": False, "message": "Select a supplier for this purchase order.", "order_id": None,
                "order_number": None, "adjustments": []}
    if status not in {"Draft", "Pending Approval", "Ordered"}:
        return {"ok": False, "message": "A new order can start as Draft, Pending Approval or Ordered.", "order_id": None,
                "order_number": None, "adjustments": []}
    order_id, order_number = _new_order_ids()
    adjustments = []
    with get_connection() as con:
        if not _is_blank(supplier_id) and not con.execute("SELECT 1 FROM suppliers WHERE supplier_id=? AND status='Active'", (supplier_id,)).fetchone():
            return {"ok": False, "message": f"Supplier {supplier_id} is not active or does not exist.", "order_id": None,
                    "order_number": None, "adjustments": []}
        for pid in merged:
            if not con.execute("SELECT 1 FROM inventory WHERE customer_id=? AND product_id=?", (customer_id, pid)).fetchone():
                return {"ok": False, "message": f"Product {pid} is not stocked for the selected customer.", "order_id": None,
                        "order_number": None, "adjustments": []}
        now = datetime.now().isoformat(timespec="seconds")
        con.execute("""INSERT INTO orders(order_id,order_number,customer_id,supplier_id,order_date,expected_delivery_date,status,notes,created_by,
                                          submitted_by,submitted_at)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (order_id, order_number, customer_id, None if _is_blank(supplier_id) else supplier_id, date.today().isoformat(),
                     expected_delivery_date, status, notes, created_by,
                     created_by if status != "Draft" else None, now if status != "Draft" else None))
        for pid, requested in merged.items():
            final, reason = _final_qty(con, pid, requested, apply_pack_rounding)
            if reason:
                adjustments.append({"product_id": pid, "requested": requested, "final": final, "reason": reason})
            _insert_order_line(con, order_id, pid, final, requested, supplier_id)
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("CREATE", "ORDER", order_id, f"{created_by} created order {order_number} with {len(merged)} line(s); "
                                                  f"{len(adjustments)} quantity adjustment(s) for pack size/MOQ."))
    msg = f"Purchase order {order_number} created with {len(merged)} product line(s), status {status}."
    if adjustments:
        msg += f" {len(adjustments)} quantity(ies) rounded up to pack size / MOQ."
    return {"ok": True, "message": msg, "order_id": order_id, "order_number": order_number, "adjustments": adjustments}


def create_order(customer_id: str, supplier_id: str | None, lines: list[dict], expected_delivery_date: str | None = None,
                 notes: str = "", status: str = "Draft", created_by: str = "Demo User",
                 apply_pack_rounding: bool = True) -> tuple[bool, str]:
    """Backward-compatible wrapper: one PO, any number of lines."""
    r = create_manual_purchase_order(customer_id, supplier_id, lines, expected_delivery_date, notes, status, created_by,
                                     apply_pack_rounding)
    return r["ok"], (r["message"].replace("Purchase order", "Replenishment order") if r["ok"] else r["message"])


def _clean_po_selection(selected_lines: list[dict], fallback_supplier_id: str | None = None) -> tuple[list[dict], list[str]]:
    """Normalise checked rows: drop zero quantities, resolve supplier, report rows that cannot be ordered."""
    cleaned, errors = [], []
    fallback = None if _is_blank(fallback_supplier_id) else str(fallback_supplier_id)
    for item in selected_lines or []:
        try:
            qty = float(item.get("quantity", 0) or 0)
        except (TypeError, ValueError):
            errors.append(f"Product {item.get('product_id')} has an invalid order quantity.")
            continue
        if qty <= 0:
            continue
        supplier_id = None if _is_blank(item.get("supplier_id")) else str(item.get("supplier_id"))
        supplier_id = supplier_id or fallback
        if not supplier_id:
            errors.append(f"Product {item.get('product_id')} has no default supplier. Select a fallback supplier.")
            continue
        cleaned.append({"customer_id": str(item["customer_id"]), "product_id": str(item["product_id"]),
                        "supplier_id": supplier_id, "quantity": qty})
    return cleaned, errors


def group_po_lines(cleaned: list[dict]) -> dict[str, dict[str, dict[str, dict]]]:
    """Group selected lines into one PO per body shop and supplier."""
    grouped: dict[str, dict[str, dict[str, dict]]] = {}
    for item in cleaned:
        cid, sid, pid = item["customer_id"], item["supplier_id"], item["product_id"]
        supplier_group = grouped.setdefault(cid, {}).setdefault(sid, {})
        if pid not in supplier_group:
            supplier_group[pid] = {"quantity": 0.0, "supplier_id": sid}
        supplier_group[pid]["quantity"] += float(item["quantity"])
    return grouped


def preview_po_lines(selected_lines: list[dict], fallback_supplier_id: str | None = None,
                     apply_pack_rounding: bool = True) -> tuple[pd.DataFrame, list[str]]:
    """Line-level preview with supplier-separated PO groups and GST estimates."""
    cleaned, errors = _clean_po_selection(selected_lines, fallback_supplier_id)
    grouped = group_po_lines(cleaned)
    rows = []
    if grouped:
        with get_connection() as con:
            for customer_id, supplier_groups in grouped.items():
                c = con.execute("SELECT customer_name FROM customers WHERE customer_id=?", (customer_id,)).fetchone()
                for supplier_id, products in supplier_groups.items():
                    s = con.execute("SELECT supplier_name FROM suppliers WHERE supplier_id=?", (supplier_id,)).fetchone()
                    for pid, line in products.items():
                        requested = line["quantity"]
                        p = _product_rules(con, pid)
                        final, reason = _final_qty(con, pid, requested, apply_pack_rounding)
                        cost = float((p["unit_cost"] if p else 0) or 0)
                        rate = float((p["tax_rate"] if p else 0) or 0)
                        taxable, tax, total = line_tax(final, cost, rate)
                        rows.append({"customer_id": customer_id, "supplier_id": supplier_id, "product_id": pid,
                                     "Customer / Body Shop": c["customer_name"] if c else customer_id,
                                     "Supplier": s["supplier_name"] if s else supplier_id,
                                     "Part Number": p["sku"] if p else pid, "Product": p["product_name"] if p else "",
                                     "Requested Qty": requested, "Pack Size": p["pack_size"] if p and p["pack_size"] else None,
                                     "MOQ": p["min_order_qty"] if p and p["min_order_qty"] else None,
                                     "Final Qty": final, "Adjustment": reason, "Unit Cost": cost, "GST %": rate,
                                     "Taxable Value": taxable, "GST": tax, "Line Total": total})
    return pd.DataFrame(rows), errors


def preview_po_grouping(selected_lines: list[dict], fallback_supplier_id: str | None = None,
                        apply_pack_rounding: bool = True) -> tuple[pd.DataFrame, list[str]]:
    """Return one preview row per body-shop/supplier PO."""
    lines, errors = preview_po_lines(selected_lines, fallback_supplier_id, apply_pack_rounding)
    if lines.empty:
        return pd.DataFrame(), errors
    rows = []
    with get_connection() as con:
        for (cid, sid), g in lines.groupby(["customer_id", "supplier_id"], sort=False):
            draft = con.execute("""SELECT order_number FROM orders WHERE customer_id=? AND supplier_id=? AND status='Draft'
                                   ORDER BY created_at DESC LIMIT 1""", (cid, sid)).fetchone()
            rows.append({"Customer / Body Shop": g["Customer / Body Shop"].iloc[0],
                         "Supplier": g["Supplier"].iloc[0], "Product lines": len(g),
                         "Total units": float(g["Final Qty"].sum()),
                         "Lines adjusted": int(g["Adjustment"].astype(bool).sum()),
                         "Estimated value": round(float(g["Taxable Value"].sum()), 2),
                         "Estimated GST": round(float(g["GST"].sum()), 2),
                         "Estimated total": round(float(g["Line Total"].sum()), 2),
                         "Existing open draft": draft["order_number"] if draft else "",
                         "customer_id": cid, "supplier_id": sid})
    return pd.DataFrame(rows).sort_values(["Customer / Body Shop", "Supplier"]).reset_index(drop=True), errors


def create_grouped_purchase_orders(selected_lines: list[dict], expected_delivery_date: str | None = None,
                                   notes: str = "", created_by: str = "Manager",
                                   fallback_supplier_id: str | None = None, source: str = "Products Below Minimum",
                                   merge_into_open_draft: bool = False, apply_pack_rounding: bool = True) -> dict:
    """Create one multi-line draft PO per body shop and supplier."""
    cleaned, errors = _clean_po_selection(selected_lines, fallback_supplier_id)
    if errors:
        return {"ok": False, "messages": [f"No purchase orders were created. {errors[0]}"] + errors[1:], "order_ids": [], "adjustments": 0}
    if not cleaned:
        return {"ok": False, "messages": ["Select at least one product and enter a positive order quantity."], "order_ids": [], "adjustments": 0}
    grouped = group_po_lines(cleaned)
    messages, order_ids, adjusted = [], [], 0
    notes = notes or f"Created from {source}"
    try:
        with get_connection() as con:
            for customer_id, supplier_groups in grouped.items():
                if not con.execute("SELECT 1 FROM customers WHERE customer_id=? AND status='Active'", (customer_id,)).fetchone():
                    raise ValueError(f"Customer/body shop {customer_id} is not active or does not exist.")
                for supplier_id, products in supplier_groups.items():
                    if not con.execute("SELECT 1 FROM suppliers WHERE supplier_id=? AND status='Active'", (supplier_id,)).fetchone():
                        raise ValueError(f"Supplier {supplier_id} is not active or does not exist.")
                    for product_id in products:
                        if not con.execute("SELECT 1 FROM inventory WHERE customer_id=? AND product_id=?", (customer_id, product_id)).fetchone():
                            raise ValueError(f"Product {product_id} is not stocked for customer/body shop {customer_id}.")
            for customer_id, supplier_groups in sorted(grouped.items()):
                for supplier_id, products in sorted(supplier_groups.items()):
                    existing = None
                    if merge_into_open_draft:
                        existing = con.execute("""SELECT order_id,order_number FROM orders WHERE customer_id=? AND supplier_id=?
                                                  AND status='Draft' ORDER BY created_at DESC LIMIT 1""",
                                               (customer_id, supplier_id)).fetchone()
                    if existing:
                        order_id, order_number = existing["order_id"], existing["order_number"]
                        added = updated = 0
                        for product_id, item in products.items():
                            qty = item["quantity"]
                            line = con.execute("SELECT quantity_ordered,requested_qty FROM order_lines WHERE order_id=? AND product_id=?",
                                               (order_id, product_id)).fetchone()
                            if line:
                                requested_total = float(line["requested_qty"] or line["quantity_ordered"]) + qty
                                final, reason = _final_qty(con, product_id, requested_total, apply_pack_rounding)
                                con.execute("UPDATE order_lines SET quantity_ordered=?,requested_qty=?,supplier_id=? WHERE order_id=? AND product_id=?",
                                            (final, requested_total, supplier_id, order_id, product_id)); updated += 1
                            else:
                                final, reason = _final_qty(con, product_id, qty, apply_pack_rounding)
                                _insert_order_line(con, order_id, product_id, final, qty, supplier_id); added += 1
                            adjusted += 1 if reason else 0
                        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                                    ("UPDATE", "ORDER", order_id, f"{created_by} merged {len(products)} line(s) from {source} into draft {order_number}."))
                        messages.append(f"Updated draft PO {order_number}: {added} new line(s), {updated} quantity increase(s).")
                    else:
                        order_id, order_number = _new_order_ids()
                        con.execute("""INSERT INTO orders(order_id,order_number,customer_id,supplier_id,order_date,expected_delivery_date,status,notes,created_by)
                                      VALUES(?,?,?,?,?,?,?,?,?)""",
                                    (order_id, order_number, customer_id, supplier_id, date.today().isoformat(),
                                     expected_delivery_date, "Draft", notes, created_by))
                        for product_id, item in products.items():
                            final, reason = _final_qty(con, product_id, item["quantity"], apply_pack_rounding)
                            adjusted += 1 if reason else 0
                            _insert_order_line(con, order_id, product_id, final, item["quantity"], supplier_id)
                        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                                    ("CREATE", "ORDER", order_id,
                                     f"{created_by} created draft PO {order_number} for supplier {supplier_id} with {len(products)} product line(s) from {source}."))
                        messages.append(f"Created draft PO {order_number} for {supplier_id} with {len(products)} product line(s).")
                    order_ids.append(order_id)
        return {"ok": True, "messages": messages, "order_ids": order_ids, "adjustments": adjusted}
    except Exception as exc:
        return {"ok": False, "messages": [f"No purchase orders were created. {exc}"], "order_ids": [], "adjustments": 0}


def create_orders_from_selected_products(selected_lines: list[dict], expected_delivery_date: str | None = None,
                                         notes: str = "Created from Products Below Minimum",
                                         created_by: str = "Manager", fallback_supplier_id: str | None = None,
                                         source: str = "Products Below Minimum",
                                         merge_into_open_draft: bool = False,
                                         apply_pack_rounding: bool = True) -> tuple[bool, list[str]]:
    """Backward-compatible wrapper (v2.6/v2.7 signature) around create_grouped_purchase_orders."""
    result = create_grouped_purchase_orders(selected_lines, expected_delivery_date, notes, created_by,
                                            fallback_supplier_id, source, merge_into_open_draft, apply_pack_rounding)
    return result["ok"], result["messages"]


def save_draft_order_lines(order_id: str, lines: list[dict], changed_by: str = "Manager",
                           apply_pack_rounding: bool = True, supplier_id: str | None = None,
                           expected_delivery_date: str | None = None, notes: str | None = None) -> tuple[bool, str]:
    """Replace the product lines of a DRAFT PO (add, change quantity, remove = quantity 0) and optionally its header.

    `lines` is the complete desired line set. The PO must keep at least one line.
    """
    merged, errors = _merge_duplicate_lines(lines)
    if errors:
        return False, errors[0]
    desired = {k: v for k, v in merged.items() if v > 0}
    if not desired:
        return False, "A purchase order must keep at least one product line. Cancel the order instead of removing every line."
    with get_connection() as con:
        order = con.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)).fetchone()
        if not order:
            return False, "Order not found."
        if order["status"] != "Draft":
            return False, f"Only Draft orders can be edited (this order is {order['status']}). Return it to Draft first."
        for pid in desired:
            if not con.execute("SELECT 1 FROM inventory WHERE customer_id=? AND product_id=?", (order["customer_id"], pid)).fetchone():
                return False, f"Product {pid} is not stocked for this body shop."
        if supplier_id is not None and not _is_blank(supplier_id) and not con.execute(
                "SELECT 1 FROM suppliers WHERE supplier_id=? AND status='Active'", (supplier_id,)).fetchone():
            return False, f"Supplier {supplier_id} is not active or does not exist."
        existing = {r["product_id"]: r for r in con.execute("SELECT * FROM order_lines WHERE order_id=?", (order_id,)).fetchall()}
        added = changed = removed = adjusted = 0
        for pid, requested in desired.items():
            final, reason = _final_qty(con, pid, requested, apply_pack_rounding)
            adjusted += 1 if reason else 0
            if pid in existing:
                if abs(float(existing[pid]["quantity_ordered"]) - final) > 1e-9:
                    con.execute("UPDATE order_lines SET quantity_ordered=?,requested_qty=? WHERE order_id=? AND product_id=?",
                                (final, requested, order_id, pid)); changed += 1
            else:
                _insert_order_line(con, order_id, pid, final, requested, supplier_id if supplier_id is not None else order["supplier_id"]); added += 1
        for pid in set(existing) - set(desired):
            con.execute("DELETE FROM order_lines WHERE order_id=? AND product_id=?", (order_id, pid)); removed += 1
        if supplier_id is not None:
            resolved_supplier = None if _is_blank(supplier_id) else supplier_id
            con.execute("UPDATE orders SET supplier_id=? WHERE order_id=?", (resolved_supplier, order_id))
            if resolved_supplier:
                con.execute("UPDATE order_lines SET supplier_id=? WHERE order_id=?", (resolved_supplier, order_id))
        if expected_delivery_date is not None:
            con.execute("UPDATE orders SET expected_delivery_date=? WHERE order_id=?", (expected_delivery_date, order_id))
        if notes is not None:
            con.execute("UPDATE orders SET notes=? WHERE order_id=?", (notes, order_id))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("UPDATE", "ORDER", order_id, f"{changed_by} edited draft {order['order_number']}: {added} added, "
                                                  f"{changed} changed, {removed} removed."))
    msg = f"Draft {order['order_number']} saved: {added} line(s) added, {changed} changed, {removed} removed."
    if adjusted:
        msg += f" {adjusted} quantity(ies) follow pack size / MOQ."
    return True, msg


WORKFLOW_ACTIONS = {
    "Submit for approval": ("Draft", "Pending Approval"),
    "Approve and mark Ordered": ("Pending Approval", "Ordered"),
    "Return to Draft": ("Pending Approval", "Draft"),
    "Cancel": (None, "Cancelled"),
}


def bulk_update_order_status(order_ids: list[str], action: str, changed_by: str = "Manager",
                             role: str = "Manager") -> dict:
    """Apply one workflow action to many POs. Eligible orders are updated; others are skipped with a reason.

    Rules: Submit = Draft -> Pending Approval (needs supplier and >=1 line). Approve = Pending Approval -> Ordered
    (Admin, or a Manager who neither created nor submitted the PO). Return to Draft = Pending Approval -> Draft.
    Cancel = Draft or Pending Approval -> Cancelled.
    """
    if action not in WORKFLOW_ACTIONS:
        return {"updated": [], "skipped": [("", f"Unsupported action {action}.")]}
    required_from, target = WORKFLOW_ACTIONS[action]
    updated, skipped = [], []
    now = datetime.now().isoformat(timespec="seconds")
    with get_connection() as con:
        for oid in dict.fromkeys(order_ids or []):
            o = con.execute("""SELECT o.*, (SELECT COUNT(*) FROM order_lines l WHERE l.order_id=o.order_id) AS n_lines,
                                      (SELECT COUNT(*) FROM order_lines l WHERE l.order_id=o.order_id AND l.quantity_ordered<=0) AS bad
                               FROM orders o WHERE o.order_id=?""", (oid,)).fetchone()
            if not o:
                skipped.append((oid, "not found")); continue
            num, status = o["order_number"], o["status"]
            if action == "Cancel":
                if status not in {"Draft", "Pending Approval"}:
                    skipped.append((num, f"cannot cancel a {status} order")); continue
            elif status != required_from:
                skipped.append((num, f"is {status}; action needs {required_from}")); continue
            if target == "Pending Approval":
                missing_vendor = con.execute("""SELECT 1 FROM order_lines l
                    LEFT JOIN suppliers s ON s.supplier_id=COALESCE(l.supplier_id,?)
                    WHERE l.order_id=? AND (s.supplier_id IS NULL OR s.status!='Active') LIMIT 1""",
                    (o["supplier_id"], oid)).fetchone()
                if missing_vendor:
                    skipped.append((num, "one or more item lines have no active supplier assigned")); continue
                if o["n_lines"] == 0 or o["bad"]:
                    skipped.append((num, "has no valid product lines")); continue
            if target == "Ordered" and role != "Admin":
                if changed_by in {o["created_by"], o["submitted_by"]}:
                    skipped.append((num, "a Manager cannot approve a PO they created or submitted (needs another approver)")); continue
            if target == "Pending Approval":
                con.execute("UPDATE orders SET status=?,submitted_by=?,submitted_at=? WHERE order_id=?", (target, changed_by, now, oid))
            elif target == "Ordered":
                con.execute("UPDATE orders SET status=?,approved_by=?,approved_at=? WHERE order_id=?", (target, changed_by, now, oid))
            elif target == "Draft":
                con.execute("UPDATE orders SET status=?,submitted_by=NULL,submitted_at=NULL WHERE order_id=?", (target, oid))
            else:
                con.execute("UPDATE orders SET status=? WHERE order_id=?", (target, oid))
            con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                        ("STATUS", "ORDER", oid, f"{changed_by} ({role}) - {action}: {num} {status} -> {target}."))
            updated.append(num)
    return {"updated": updated, "skipped": skipped}


def get_purchase_order_report(order_id: str) -> tuple[dict | None, pd.DataFrame]:
    """Printable PO header (customer + supplier details incl. GSTIN/state) and its product lines with GST."""
    with get_connection() as con:
        header = con.execute("""SELECT o.*,c.customer_name,c.brand,c.address,c.city,c.state,c.postal_code,c.country,
                                       c.email AS customer_email,c.phone AS customer_phone,c.gstin AS customer_gstin,
                                       s.supplier_name,s.contact_name AS supplier_contact,s.email AS supplier_email,
                                       s.phone AS supplier_phone,s.city AS supplier_city,s.lead_time_days AS supplier_lead_time,
                                       s.address AS supplier_address,s.state AS supplier_state,s.postal_code AS supplier_postal_code,
                                       s.gstin AS supplier_gstin
                                FROM orders o JOIN customers c ON c.customer_id=o.customer_id
                                LEFT JOIN suppliers s ON s.supplier_id=o.supplier_id WHERE o.order_id=?""", (order_id,)).fetchone()
        if not header:
            return None, pd.DataFrame()
        lines = pd.read_sql_query("""SELECT ol.*,p.sku,p.product_name,p.oem_number,p.description,p.unit,p.category,p.hsn_code,
                                            p.pack_size,p.min_order_qty,s.supplier_name,s.state AS supplier_state,
                                            COALESCE(ol.supplier_id,o.supplier_id,p.supplier_id) AS effective_supplier_id,
                                            ROUND(ol.quantity_ordered*ol.unit_cost,2) AS taxable_value,
                                            ROUND(ol.quantity_ordered*ol.unit_cost*COALESCE(ol.tax_rate,0)/100.0,2) AS tax_amount,
                                            ROUND(ol.quantity_ordered*ol.unit_cost,2)
                                              + ROUND(ol.quantity_ordered*ol.unit_cost*COALESCE(ol.tax_rate,0)/100.0,2) AS line_total
                                     FROM order_lines ol JOIN products p ON p.product_id=ol.product_id
                                     JOIN orders o ON o.order_id=ol.order_id
                                     LEFT JOIN suppliers s ON s.supplier_id=COALESCE(ol.supplier_id,o.supplier_id,p.supplier_id)
                                     WHERE ol.order_id=? ORDER BY ol.line_id""", con, params=[order_id])
    header = dict(header)
    suppliers = sorted(lines["effective_supplier_id"].dropna().astype(str).unique().tolist()) if "effective_supplier_id" in lines else []
    header["multiple_suppliers"] = len(suppliers) > 1
    if len(suppliers) > 1:
        header["supplier_name"] = "Multiple suppliers — see supplier on each item"
        header["supplier_state"] = ""
        header["supplier_gstin"] = ""
        header["supplier_email"] = ""
        header["supplier_phone"] = ""
        header["supplier_contact"] = ""
        header["tax_mode"] = "MIXED"
    else:
        header["tax_mode"] = gst_mode(header.get("supplier_state"), header.get("state"))
    return header, lines


def update_order_status(order_id: str, status: str, changed_by: str = "Demo User") -> tuple[bool, str]:
    allowed = {"Draft", "Pending Approval", "Ordered", "Partially Received", "Received", "Cancelled"}
    if status not in allowed:
        return False, "Unsupported order status."
    if status == "Received":
        return False, "Use the receipt workflow to record quantities received so inventory and transaction history are updated."
    with get_connection() as con:
        row = con.execute("SELECT order_number,status FROM orders WHERE order_id=?", (order_id,)).fetchone()
        if not row:
            return False, "Order not found."
        if row["status"] in {"Received", "Cancelled"}:
            return False, "A received or cancelled order cannot be changed in this prototype."
        if status in {"Pending Approval", "Ordered"} and not con.execute("SELECT 1 FROM order_lines WHERE order_id=? AND quantity_ordered>0", (order_id,)).fetchone():
            return False, "This order has no product lines. Add lines before submitting or ordering."
        con.execute("UPDATE orders SET status=? WHERE order_id=?", (status, order_id))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)", ("STATUS", "ORDER", order_id, f"{changed_by} changed order {row['order_number']} status to {status}."))
    return True, f"Order status updated to {status}."


def receive_order_line(order_id: str, product_id: str, quantity_received: float, received_date: str | None = None, created_by: str = "Demo User") -> tuple[bool, str]:
    qty = float(quantity_received)
    if qty <= 0:
        return False, "Receipt quantity must be greater than zero."
    received_date = received_date or date.today().isoformat()
    with get_connection() as con:
        order = con.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)).fetchone()
        line = con.execute("SELECT * FROM order_lines WHERE order_id=? AND product_id=?", (order_id, product_id)).fetchone()
        if not order or not line:
            return False, "Order or order line was not found."
        if order["status"] == "Cancelled":
            return False, "Cannot receive a cancelled order."
        outstanding = float(line["quantity_ordered"]) - float(line["quantity_received"])
        if qty > outstanding:
            return False, f"Receipt quantity exceeds outstanding quantity ({max(0.0, outstanding):g})."
        if order["status"] not in {"Ordered", "Partially Received"}:
            return False, "Mark the order as Ordered before recording a receipt."
        inv = con.execute("SELECT on_hand FROM inventory WHERE customer_id=? AND product_id=?", (order["customer_id"], product_id)).fetchone()
        if not inv:
            return False, "No matching customer inventory record exists."
        before = float(inv["on_hand"]); after = before + qty
        con.execute("UPDATE inventory SET on_hand=?,updated_at=CURRENT_TIMESTAMP WHERE customer_id=? AND product_id=?", (after, order["customer_id"], product_id))
        con.execute("UPDATE order_lines SET quantity_received=quantity_received+? WHERE order_id=? AND product_id=?", (qty, order_id, product_id))
        con.execute("""INSERT INTO inventory_transactions(customer_id,product_id,transaction_date,transaction_type,quantity_change,qty_before,qty_after,reference,notes,created_by)
                      VALUES(?,?,?,?,?,?,?,?,?,?)""", (order["customer_id"], product_id, received_date, "RECEIPT", qty, before, after, order["order_number"], "Stock received against replenishment order.", created_by))
        pending = con.execute("SELECT COUNT(*) AS n FROM order_lines WHERE order_id=? AND quantity_received < quantity_ordered", (order_id,)).fetchone()["n"]
        any_received = con.execute("SELECT SUM(quantity_received) AS q FROM order_lines WHERE order_id=?", (order_id,)).fetchone()["q"] or 0
        new_status = "Received" if pending == 0 else ("Partially Received" if any_received > 0 else order["status"])
        con.execute("UPDATE orders SET status=? WHERE order_id=?", (new_status, order_id))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)", ("RECEIPT", "ORDER", order_id, f"{created_by} received {qty:g} units against {order['order_number']}; stock is now {after:g}."))
    return True, f"Received {qty:g} units. On-hand stock is now {after:g}; order status: {new_status}."


def _opt_text(value) -> str:
    return "" if _is_blank(value) else str(value).strip()


def _opt_num(value):
    if _is_blank(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def import_normalized_dataset(data: dict, imported_by: str = "Demo User") -> dict:
    """Atomically import multiple customers, shared products and customer stock rows."""
    if "customers" in data and isinstance(data["customers"], pd.DataFrame):
        customer_rows = data["customers"].to_dict("records")
    elif "customer" in data:
        customer_rows = [data["customer"]]
    else:
        raise ValueError("Import data does not contain a customer list.")
    supplier_rows = data["suppliers"].to_dict("records")
    product_rows = data["products"].to_dict("records")
    inventory_rows = data["inventory"].to_dict("records")
    inserted_inventory = 0
    updated_inventory = 0
    with get_connection() as con:
        for customer in customer_rows:
            con.execute("""INSERT INTO customers(customer_id,customer_name,brand,parent_customer_id,body_shop_id,address,city,state,postal_code,country,email,phone,markup_percent,status,source_type)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(customer_id) DO UPDATE SET customer_name=excluded.customer_name,
                          brand=excluded.brand,parent_customer_id=excluded.parent_customer_id,body_shop_id=excluded.body_shop_id,
                          address=excluded.address,city=excluded.city,state=excluded.state,postal_code=excluded.postal_code,
                          country=excluded.country,email=excluded.email,phone=excluded.phone,markup_percent=excluded.markup_percent,status=excluded.status,source_type=excluded.source_type""",
                        (customer["customer_id"], customer["customer_name"], customer.get("brand", customer["customer_name"]),
                         customer.get("parent_customer_id", ""), customer.get("body_shop_id", ""),
                         customer.get("address", ""), customer.get("city", ""), customer.get("state", ""),
                         customer.get("postal_code", ""), customer.get("country", "India"),
                         customer.get("email", ""), customer.get("phone", ""), customer.get("markup_percent", 0),
                         "Active", customer.get("source_type", "Imported Excel")))
        for supplier in supplier_rows:
            con.execute("""INSERT INTO suppliers(supplier_id,supplier_name,contact_name,email,phone,lead_time_days,city,status,source_type,state,gstin)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(supplier_id) DO UPDATE SET supplier_name=excluded.supplier_name,
                          lead_time_days=excluded.lead_time_days,status=excluded.status,
                          state=CASE WHEN excluded.state<>'' THEN excluded.state ELSE suppliers.state END,
                          gstin=CASE WHEN excluded.gstin<>'' THEN excluded.gstin ELSE suppliers.gstin END""",
                        (supplier["supplier_id"], supplier["supplier_name"], supplier.get("contact_name", ""), supplier.get("email", ""), supplier.get("phone", ""),
                         supplier.get("lead_time_days", DEFAULT_LEAD_TIME_DAYS), supplier.get("city", ""), "Active", "Imported Excel",
                         _opt_text(supplier.get("state")), _opt_text(supplier.get("gstin")).upper()))
        for product in product_rows:
            con.execute("""INSERT INTO products(product_id,sku,product_name,description,oem_number,category,supplier_id,unit_cost,default_markup,unit,status,data_source)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(product_id) DO UPDATE SET product_name=excluded.product_name,
                          description=excluded.description,oem_number=excluded.oem_number,category=excluded.category,supplier_id=excluded.supplier_id,
                          unit_cost=excluded.unit_cost,default_markup=excluded.default_markup,data_source=excluded.data_source""",
                        (product["product_id"], product["sku"], product["product_name"], product.get("description", ""), product.get("oem_number", ""),
                         product.get("category", "Imported"), product.get("supplier_id"), product.get("unit_cost", 0), product.get("default_markup", 0),
                         product.get("unit", "each"), "Active", "Imported Excel"))
            # Optional v2.9 ordering/tax columns: only applied when the source provides a value.
            rules = {k: _opt_num(product.get(k)) for k in ("pack_size", "min_order_qty", "tax_rate")}
            hsn = _opt_text(product.get("hsn_code"))
            sets = [f"{k}=?" for k, v in rules.items() if v is not None] + (["hsn_code=?"] if hsn else [])
            if sets:
                con.execute(f"UPDATE products SET {','.join(sets)} WHERE product_id=?",
                            [v for v in rules.values() if v is not None] + ([hsn] if hsn else []) + [product["product_id"]])
        for item in inventory_rows:
            existing = con.execute("SELECT on_hand FROM inventory WHERE customer_id=? AND product_id=?", (item["customer_id"], item["product_id"])).fetchone()
            con.execute("""INSERT INTO inventory(customer_id,product_id,on_hand,reserved,minimum_qty,maximum_qty,reorder_point,lead_time_days,markup_percent,target_qty,source_rows,data_quality_note)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(customer_id,product_id) DO UPDATE SET
                          on_hand=excluded.on_hand,minimum_qty=excluded.minimum_qty,maximum_qty=excluded.maximum_qty,
                          reorder_point=excluded.reorder_point,lead_time_days=excluded.lead_time_days,markup_percent=excluded.markup_percent,
                          target_qty=excluded.target_qty,source_rows=excluded.source_rows,data_quality_note=excluded.data_quality_note,updated_at=CURRENT_TIMESTAMP""",
                        (item["customer_id"], item["product_id"], item["on_hand"], item.get("reserved", 0), item.get("minimum_qty", 0), item.get("maximum_qty", 0),
                         item.get("reorder_point"), item.get("lead_time_days", DEFAULT_LEAD_TIME_DAYS), item.get("markup_percent"), item.get("target_qty"),
                         item.get("source_rows", 1), item.get("data_quality_note", "")))
            before = float(existing["on_hand"]) if existing else 0.0
            after = float(item["on_hand"])
            delta = after - before
            if existing: updated_inventory += 1
            else: inserted_inventory += 1
            if not existing or abs(delta) > 1e-9:
                con.execute("""INSERT INTO inventory_transactions(customer_id,product_id,transaction_date,transaction_type,quantity_change,qty_before,qty_after,reference,notes,created_by)
                              VALUES(?,?,?,?,?,?,?,?,?,?)""", (item["customer_id"], item["product_id"], date.today().isoformat(),
                              "IMPORT_SNAPSHOT" if not existing else "IMPORT_ADJUSTMENT", after if not existing else delta, before, after,
                              data.get("source_name", "Excel import"), item.get("data_quality_note", "Imported inventory snapshot."), imported_by))
        con.execute("INSERT INTO audit_log(event_type,entity_type,entity_id,message) VALUES(?,?,?,?)",
                    ("IMPORT", "DATASET", data.get("source_name", "Excel import"),
                     f"{imported_by} imported {len(customer_rows):,} customers, {len(product_rows):,} products and {len(inventory_rows):,} customer-product stock records."))
    return {
        "customer_count": len(customer_rows), "customer_names": [c["customer_name"] for c in customer_rows],
        "distinct_customers": len(customer_rows), "distinct_products": len(product_rows),
        "distinct_inventory_records": len(inventory_rows), "raw_rows": data.get("raw_rows", 0),
        "cleaned_rows": data.get("cleaned_rows", data.get("raw_rows", 0)),
        "duplicate_rows_reconciled": data.get("duplicate_rows_reconciled", 0),
        "negative_quantity_rows": data.get("negative_quantity_rows", 0),
        "missing_on_hand_rows": data.get("missing_on_hand_rows", 0),
        "threshold_gaps": data.get("threshold_gaps", 0),
        "inserted_inventory": inserted_inventory, "updated_inventory": updated_inventory,
        "source_name": data.get("source_name", "Excel import"),
    }


def historical_inventory_as_of(customer_id: str, as_of_date: str) -> pd.DataFrame:
    """Reconstruct quantities from transactions; tracking begins at initialization/import snapshot."""
    with get_connection() as con:
        base = pd.read_sql_query("""SELECT i.customer_id,i.product_id,p.sku,p.product_name,p.category,p.unit_cost,i.minimum_qty,i.maximum_qty
                                  FROM inventory i JOIN products p ON p.product_id=i.product_id WHERE i.customer_id=?""", con, params=[customer_id])
        movements = pd.read_sql_query("""SELECT product_id,SUM(quantity_change) AS quantity_as_of,COUNT(*) AS transaction_count
                                      FROM inventory_transactions WHERE customer_id=? AND transaction_date<=? GROUP BY product_id""", con,
                                      params=[customer_id, as_of_date])
    result = base.merge(movements, how="left", on="product_id")
    result["quantity_as_of"] = result["quantity_as_of"].fillna(0)
    result["transaction_count"] = result["transaction_count"].fillna(0).astype(int)
    result["inventory_value"] = result["quantity_as_of"] * result["unit_cost"].fillna(0)
    return result


def get_open_order_quantities(customer_id: str | None = None) -> pd.DataFrame:
    q = """SELECT o.customer_id,ol.product_id,SUM(ol.quantity_ordered-ol.quantity_received) AS on_order
           FROM orders o JOIN order_lines ol ON ol.order_id=o.order_id
           WHERE o.status IN ('Ordered','Partially Received') AND ol.quantity_ordered>ol.quantity_received"""
    params: list[object] = []
    if customer_id:
        q += " AND o.customer_id=?"; params.append(customer_id)
    q += " GROUP BY o.customer_id,ol.product_id"
    with get_connection() as con:
        return pd.read_sql_query(q, con, params=params)
