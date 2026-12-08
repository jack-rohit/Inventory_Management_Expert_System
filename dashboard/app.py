from __future__ import annotations
import sys
from datetime import date, timedelta
from pathlib import Path
import io
import html
import hashlib
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from inventory_expert_system.config import (
    SOURCE_XLSX_PATH, DEFAULT_LEAD_TIME_DAYS, DEFAULT_REVIEW_PERIOD_DAYS,
    SERVICE_LEVEL_Z, FORECAST_HORIZON_DAYS
)
from inventory_expert_system.data_loader import (
    ensure_demo_data, load_demo_sales_history, normalize_source_excel,
    load_raw_excel, clean_excel_data,
)
from inventory_expert_system.database import (
    initialize_database, get_customers, get_suppliers, get_products, get_inventory,
    get_orders, get_order_lines, get_usage_transactions, get_transactions, get_audit_log,
    get_demand_history, create_repair_invoice, get_repair_invoices, get_repair_invoice_lines, get_repair_invoice_report,
    get_open_order_quantities, add_customer, update_customer, add_supplier, add_product,
    record_usage, adjust_stock, create_order, create_orders_from_selected_products, create_grouped_purchase_orders, preview_po_grouping,
    preview_po_lines, create_manual_purchase_order, save_draft_order_lines, bulk_update_order_status, PO_STATUSES,
    update_supplier, update_product_rules,
    get_purchase_order_report, update_order_status, receive_order_line,
    import_normalized_dataset, historical_inventory_as_of, authenticate_user,
    create_user, get_users, set_user_active
)
from inventory_expert_system.rules import build_recommendations
from inventory_expert_system.forecasting import forecast_product
from inventory_expert_system.external_database import build_database_url, run_readonly_query
from inventory_expert_system.relational_import import import_relational_workbook, inspect_relational_workbook
from inventory_expert_system.reporting import dataframe_to_excel, dataframe_to_pdf, repair_invoice_to_pdf, purchase_order_to_pdf

st.set_page_config(page_title="Inventra AI - THE INVENTORY INTELLIGENCE", page_icon="📦", layout="wide")
st.markdown("""
<style>
:root { --ink:#17263c; --muted:#68788d; --line:#e5eaf1; --blue:#586fe8; --blue-dark:#2448c8; --surface:#ffffff; --soft:#f7f8fb; }
html, body, [class*="css"] { font-family: Inter, "Segoe UI", Arial, sans-serif; }
[data-testid="stAppViewContainer"] { background: linear-gradient(125deg,#8ea8ec 0%,#b4d2f2 100%); }
[data-testid="stHeader"] { background: transparent; }
.main { background: transparent; }
.block-container { max-width: 1680px; padding: 1.25rem 1.55rem 2rem; margin: 1rem auto; background: #f8f9fb; border-radius: 22px; }
section[data-testid="stSidebar"] { background:#f7f8fc; border-right:1px solid #dce3ee; }
section[data-testid="stSidebar"] > div { padding-top:1.05rem; }
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color:#65748a; }
section[data-testid="stSidebar"] button { border:0; border-radius:10px; min-height:2.45rem; color:#27364a; }
section[data-testid="stSidebar"] button[kind="primary"] { background:#e4e9fb; color:#2448c8; font-weight:650; }
section[data-testid="stSidebar"] button[kind="secondary"] { background:transparent; }
section[data-testid="stSidebar"] button:hover { background:#e8edf7; color:#2448c8; }
[data-testid="stMetric"] { background:#fff; border:1px solid #e8ecf3; padding:14px 16px; border-radius:14px; box-shadow:0 2px 8px rgba(27,48,82,.035); }
[data-testid="stMetricLabel"] p { color:#69788b; font-size:.82rem; }
[data-testid="stMetricValue"] { color:var(--ink); font-weight:650; }
[data-testid="stVerticalBlockBorderWrapper"] { background:#fff; border-color:#e7ebf2; border-radius:15px; }
.stButton>button[kind="primary"] { background:#536be4; border-color:#536be4; border-radius:10px; font-weight:600; }
.stButton>button[kind="primary"]:hover { background:#4058cf; border-color:#4058cf; }
.stButton>button { border-radius:10px; }
[data-testid="stDataFrame"] { border:1px solid #e6ebf2; border-radius:11px; overflow:hidden; }
.inventra-brand { display:flex; align-items:center; gap:11px; padding:4px 4px 15px; }
.inventra-mark { width:38px; height:38px; border-radius:12px; background:linear-gradient(145deg,#6a80f0,#465ed4); display:flex; align-items:center; justify-content:center; color:white; font-weight:800; font-size:15px; box-shadow:0 5px 13px rgba(67,91,207,.22); }
.inventra-brand strong { display:block; color:#121c2b; font-size:17px; line-height:1.1; }
.inventra-brand small { display:block; color:#748197; letter-spacing:1px; font-size:8px; margin-top:4px; }
.profile-card { display:flex; align-items:center; gap:10px; padding:10px; background:#fff; border:1px solid #e6eaf1; border-radius:12px; margin:2px 0 10px; }
.profile-avatar { width:34px; height:34px; border-radius:50%; background:#e6eafe; color:#3652c8; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:12px; }
.profile-copy strong { display:block; color:#253247; font-size:12px; }
.profile-copy small { color:#738096; font-size:10px; }
.dashboard-title { font-size:28px; color:#101927; font-weight:700; letter-spacing:-.4px; line-height:1.12; }
.dashboard-subtitle { color:#748095; font-size:12px; margin-top:4px; }
.inventra-kpi { min-height:88px; box-sizing:border-box; background:#fff; border:1px solid #e8ecf3; border-radius:14px; padding:15px 17px; box-shadow:0 2px 8px rgba(27,48,82,.035); }
.inventra-kpi.primary { background:linear-gradient(125deg,#596fe8,#8193f4); border-color:transparent; color:#fff; }
.inventra-kpi .label { font-size:11px; color:#6a7789; margin-bottom:8px; }
.inventra-kpi.primary .label { color:#eef1ff; }
.inventra-kpi .value { font-size:25px; line-height:1.05; color:#101927; font-weight:700; }
.inventra-kpi.primary .value { color:#fff; }
.inventra-kpi .hint { font-size:10px; color:#8290a2; margin-top:7px; }
.inventra-kpi.primary .hint { color:#e6eaff; }
.insight-row { border-bottom:1px solid #edf0f5; padding:10px 0; display:flex; gap:10px; align-items:flex-start; }
.insight-badge { width:24px; min-width:24px; height:24px; border-radius:8px; background:#fff0e8; color:#c25f25; text-align:center; line-height:24px; font-weight:700; font-size:12px; }
.insight-row strong { display:block; color:#243248; font-size:12px; }
.insight-row small { display:block; color:#79869a; font-size:10px; margin-top:3px; }
.section-eyebrow { color:#7b8799; text-transform:uppercase; letter-spacing:1px; font-size:9px; font-weight:700; }
@media (max-width: 900px) { .block-container { padding:1rem .9rem 1.4rem; margin:.35rem; border-radius:14px; } .inventra-kpi .value {font-size:20px;} }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { scroll-behavior:auto !important; transition:none !important; animation:none !important; } }
</style>
""", unsafe_allow_html=True)

ensure_demo_data()
initialize_database(seed_demo=False)
RELATIONAL_SAMPLE_PATH = ROOT / "data" / "demo" / "Inventory_Management_Relational_Synthetic_Dataset.xlsx"
# A clean first launch is populated from the supplied relational sample rather than unrelated demo rows.
if get_customers(include_inactive=True).empty and RELATIONAL_SAMPLE_PATH.exists():
    import_relational_workbook(RELATIONAL_SAMPLE_PATH, imported_by="System first-run setup")
    from inventory_expert_system.database import get_connection
    with get_connection() as _con:
        first_customer = _con.execute("SELECT customer_id FROM customers ORDER BY customer_name LIMIT 1").fetchone()
        if first_customer:
            _con.execute("UPDATE users SET customer_id=? WHERE lower(username)='technician' AND customer_id IS NULL",
                         (first_customer["customer_id"],))

# ---------------------------------------------------------------------------
# Local demo authentication and role-based customer visibility
# ---------------------------------------------------------------------------
if "auth_user" not in st.session_state:
    st.session_state["auth_user"] = None

if st.session_state.get("auth_user") is None:
    st.title("Inventra AI | THE INVENTORY INTELLIGENCE")
    st.caption("INVENTORY MANAGEMENT EXPERT SYSTEM WITH AI INTEGRATION")
    st.title("Sign In")
    with st.form("login_form"):
        login_username = st.text_input("Username")
        login_password = st.text_input("Password", type="password")
        login_submit = st.form_submit_button("Sign in", type="primary")
        if login_submit:
            user = authenticate_user(login_username, login_password)
            if user:
                st.session_state["auth_user"] = user
                st.rerun()
            else:
                st.error("Invalid username or password, or the account is inactive.")
    # with st.expander("First-run demonstration logins"):
    #     st.warning("These are local academic-demo credentials. Change them before using the application with real business data.")
    #     st.code("Administrator: admin / Admin@12345\nManager: manager / Manager@12345\nTechnician: technician / Tech@12345")
    st.stop()

current_user = st.session_state["auth_user"]
current_role = str(current_user.get("role", "Technician")).title()
#current_role = str((current_user or {}).get("role", "Technician")).title()
current_username = str(current_user.get("username", "user"))
#current_username = str((current_user or {}).get("username", "user")).title()

@st.cache_data(show_spinner=False)
def get_history() -> pd.DataFrame:
    # Forecasts and recommendations use the history imported into the operational database.
    return get_demand_history()

history = get_history()
customers = get_customers(include_inactive=True)
suppliers = get_suppliers(include_inactive=True)
active_customers = customers[customers["status"].eq("Active")].copy() if not customers.empty else customers
customer_names = {r.customer_id: f"{r.customer_name}" for r in active_customers.itertuples()} if not active_customers.empty else {}

display_name = str(current_user.get("full_name", current_username))
name_parts = [part for part in display_name.split() if part]
initials = "".join(part[0] for part in name_parts[:2]).upper() or "IA"
st.sidebar.markdown("<div class='inventra-brand'><div class='inventra-mark'>IA</div><div><strong>Inventra AI</strong><small>THE INVENTORY INTELLIGENCE</small></div></div>", unsafe_allow_html=True)
st.sidebar.markdown(f"<div class='profile-card'><div class='profile-avatar'>{html.escape(initials)}</div><div class='profile-copy'><strong>{html.escape(display_name)}</strong><small>{html.escape(current_role)}</small></div></div>", unsafe_allow_html=True)
if st.sidebar.button("Sign out", use_container_width=True):
    st.session_state["auth_user"] = None
    st.rerun()

# Grouped, business-oriented navigation. Each menu item maps to the existing page logic.
allowed_pages = {
    "Dashboard", "Inventory", "Products", "Products Below Minimum",
    "Replenishment Orders", "Product Usage", "Inventory Intelligence",
    "Inventory Reports", "Notifications", "Customers", "Suppliers",
    "Data Management", "Settings", "About & Technical Guide"
}
if current_role == "Technician":
    allowed_pages = {"Dashboard", "Inventory", "Product Usage", "About & Technical Guide"}
elif current_role == "Manager":
    allowed_pages -= {"Settings"}

nav_sections = [
    ("WORKSPACE", [("Dashboard", "Dashboard")]),
    ("INVENTORY", [("Stock Overview", "Inventory"), ("Product Catalogue", "Products"),
                   ("Products Below Minimum", "Products Below Minimum")]),
    ("PROCUREMENT", [("Purchase Orders", "Replenishment Orders")]),
    ("REPAIR OPERATIONS", [("Repair Orders", "Product Usage")]),
    ("INVENTORY INTELLIGENCE", [("Recommended Actions & Demand Outlook", "Inventory Intelligence")]),
    ("REPORTS & ALERTS", [("Inventory Reports", "Inventory Reports"), ("Notifications", "Notifications")]),
    ("ADMINISTRATION", [("Customers", "Customers"), ("Suppliers", "Suppliers"),
                        ("Data Management", "Data Management"), ("Settings", "Settings")]),
    ("HELP & DOCUMENTATION", [("About & Technical Guide", "About & Technical Guide")]),
]
if st.session_state.get("active_page") not in allowed_pages:
    st.session_state["active_page"] = "Dashboard"
for section_title, section_items in nav_sections:
    visible_items = [(label, target) for label, target in section_items if target in allowed_pages]
    if not visible_items:
        continue
    st.sidebar.markdown(f"<div style='font-size:10px;font-weight:700;letter-spacing:1px;color:#64748b;margin:13px 0 5px'>{section_title}</div>", unsafe_allow_html=True)
    for label, target in visible_items:
        if st.sidebar.button(label, key=f"nav_button_{target.replace(' ', '_').replace('&','and')}",
                             use_container_width=True, type="primary" if st.session_state["active_page"] == target else "secondary"):
            st.session_state["active_page"] = target
            st.rerun()
page = st.session_state["active_page"]
st.sidebar.divider()
if current_role == "Technician":
    selected_customer_id = current_user.get("customer_id")
    st.sidebar.info(f"Assigned body shop: {customer_names.get(selected_customer_id, 'Not assigned')}")
    if not selected_customer_id:
        st.error("This technician account has no assigned customer/body shop. Ask an administrator to assign one.")
        st.stop()
else:
    customer_options = ["ALL"] + active_customers["customer_id"].astype(str).tolist()
    selected_customer_id = st.sidebar.selectbox("Body shop / customer", customer_options,
        format_func=lambda x: "All customers" if x == "ALL" else customer_names.get(x, x), key="global_customer")
st.sidebar.caption("Managers and administrators can view all customers and stock quantities. Technicians are restricted to their assigned body shop.")
if not active_customers.empty and active_customers["source_type"].astype(str).str.contains("Synthetic",case=False,na=False).any():
    st.sidebar.caption("")
    # st.sidebar.warning("Synthetic demonstration dataset loaded — not live customer records.")


def money(value):
    try:
        if pd.isna(value): return "—"
        return f"₹{float(value):,.2f}"
    except Exception:
        return "—"


def intfmt(value):
    try:
        if pd.isna(value): return "—"
        return f"{float(value):,.0f}"
    except Exception:
        return "—"


def customer_scope(require_one=False):
    if current_role == "Technician":
        return current_user.get("customer_id")
    if selected_customer_id != "ALL":
        return selected_customer_id
    if require_one and not active_customers.empty:
        st.sidebar.info("Select the customer for this transaction; All customers remains available for viewing and reporting.")
        ids = active_customers["customer_id"].astype(str).tolist()
        return st.sidebar.selectbox(
            "Customer for this operation",
            ids,
            format_func=lambda x: customer_names.get(x, x),
            key=f"operation_customer_{page}",
        )
    return None


def get_recommendation_frame(customer_id=None):
    inv = get_inventory(customer_id)
    orders_open = get_open_order_quantities(customer_id)
    return build_recommendations(inv, history, orders_open)


def visible_product_options(inv: pd.DataFrame, query: str = "", max_options: int = 500) -> pd.DataFrame:
    x = inv.copy()
    if query:
        pat = query.strip().lower()
        x = x[x["sku"].astype(str).str.lower().str.contains(pat, na=False) |
              x["product_name"].astype(str).str.lower().str.contains(pat, na=False) |
              x["oem_number"].astype(str).str.lower().str.contains(pat, na=False)]
    if len(x) > max_options:
        x = x.head(max_options)
    return x


def show_recommendation_table(df: pd.DataFrame, max_rows=100):
    if df.empty:
        st.info("No products found for this filter.")
        return
    cols = [c for c in ["customer_name", "sku", "product_name", "category", "on_hand", "available_qty", "minimum_qty", "maximum_qty",
                        "average_daily_demand", "effective_reorder_point", "recommended_order_qty", "priority", "risk_status", "recommended_action"] if c in df.columns]
    display = df[cols].head(max_rows).copy()
    display.rename(columns={"customer_name":"Customer", "sku":"Product Code", "product_name":"Product", "category":"Category",
                            "on_hand":"On Hand", "available_qty":"Available", "minimum_qty":"Minimum Qty", "maximum_qty":"Maximum Qty",
                            "average_daily_demand":"Avg Daily Demand", "effective_reorder_point":"Reorder Point",
                            "recommended_order_qty":"Suggested Order Qty", "priority":"Priority", "risk_status":"Risk Status",
                            "recommended_action":"Recommended Action"}, inplace=True)
    st.dataframe(display, use_container_width=True, hide_index=True)


def customer_inventory_table(customer_id):
    inv = get_inventory(customer_id)
    return inv


def download_csv(df: pd.DataFrame, filename: str, label="Download CSV"):
    st.download_button(label, df.to_csv(index=False).encode("utf-8-sig"), file_name=filename,
                       mime="text/csv", use_container_width=False)


def report_downloads(df: pd.DataFrame, base_name: str, title: str, key_prefix: str, subtitle: str = ""):
    """Offer the same report in Excel and print-ready PDF formats."""
    d1, d2 = st.columns(2)
    with d1:
        st.download_button("Download Excel", dataframe_to_excel(df, title[:31]),
                           file_name=f"{base_name}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           key=f"{key_prefix}_xlsx", use_container_width=True)
    with d2:
        st.download_button("Download PDF", dataframe_to_pdf(df, title, subtitle),
                           file_name=f"{base_name}.pdf", mime="application/pdf",
                           key=f"{key_prefix}_pdf", use_container_width=True)


def _editor_selected_lines(editor_df: pd.DataFrame, qty_col: str = "Order Qty") -> list[dict]:
    """Convert ticked data-editor rows into order lines (customer, product, supplier, quantity)."""
    if editor_df is None or editor_df.empty:
        return []
    chosen = editor_df[editor_df["Add to PO"].fillna(False).astype(bool) &
                       pd.to_numeric(editor_df[qty_col], errors="coerce").fillna(0).gt(0)]
    lines = []
    for _, r in chosen.iterrows():
        sid = r.get("Supplier ID")
        if sid is None or pd.isna(sid) or str(sid).strip() in {"", "nan", "None"}:
            sid = None
        lines.append({"customer_id": str(r["Customer ID"]), "product_id": str(r["Product ID"]),
                      "supplier_id": sid, "quantity": float(r[qty_col])})
    return lines


def po_pdf_download_button(order_id: str, key: str, label: str | None = None):
    header, lines = get_purchase_order_report(order_id)
    if not header:
        return
    number = header.get("order_number", "PO")
    st.download_button(label or f"PO PDF · {number}", purchase_order_to_pdf(header, lines),
                       file_name=f"Purchase_Order_{number}.pdf", mime="application/pdf",
                       key=key, use_container_width=True)


def render_grouped_po_builder(editor_df: pd.DataFrame, key_prefix: str, source: str, default_notes: str):
    """Shared PO builder for below-minimum and Inventory Intelligence selections.

    Selected products are grouped into one PO per body shop and supplier. Multiple products from the same supplier share one PO.
    """
    selected_lines = _editor_selected_lines(editor_df)
    sup_df = get_suppliers()
    supplier_lookup = dict(zip(sup_df["supplier_id"].astype(str), sup_df["supplier_name"].astype(str))) if not sup_df.empty else {}
    fallback_supplier = None
    if any(not l["supplier_id"] for l in selected_lines):
        fallback_supplier = st.selectbox(
            "Fallback supplier for selected products without a default supplier",
            [""] + list(supplier_lookup), format_func=lambda x: "Select a supplier" if not x else supplier_lookup.get(x, x),
            key=f"{key_prefix}_fallback_supplier")

    apply_round = st.checkbox("Round quantities up to supplier pack size / minimum order quantity (MOQ)", value=True,
                              key=f"{key_prefix}_round",
                              help="Uses each product's Pack size and MOQ from the Product Catalogue. Products without rules are unchanged.")
    st.markdown("##### Create one purchase order with multiple products")
    st.caption("Products are grouped by body shop and supplier: same-supplier items share one multi-line PO; different suppliers receive separate POs.")
    preview = pd.DataFrame()
    preview_errors = []
    if not selected_lines:
        st.info("Tick **Add to PO** on one or more rows (with Order Qty > 0) to preview the grouped purchase orders.")
    else:
        preview, preview_errors = preview_po_grouping(selected_lines, fallback_supplier or None, apply_round)
        for e in preview_errors:
            st.warning(e)
        if not preview.empty:
            if len(preview) == 1:
                st.success(f"These {len(selected_lines)} selected product(s) will be combined into ONE purchase order with {int(preview['Product lines'].iloc[0])} line item(s).")
            else:
                st.info(f"The selection will create {len(preview)} POs, split by body shop and supplier.")
            p1, p2, p3, p4 = st.columns(4)
            p1.metric("Selected products", f"{len(selected_lines):,}")
            p2.metric("Purchase orders", f"{len(preview):,}")
            p3.metric("Taxable value", money(preview["Estimated value"].sum()))
            p4.metric("Total incl. GST", money(preview["Estimated total"].sum()))
            st.dataframe(preview.drop(columns=["customer_id", "supplier_id"]), use_container_width=True, hide_index=True,
                         column_config={c: st.column_config.NumberColumn(format="₹%.2f") for c in ["Estimated value", "Estimated GST", "Estimated total"]})
            with st.expander(f"Review all {len(selected_lines)} selected PO item line(s), including supplier"):
                line_review, line_errors = preview_po_lines(selected_lines, fallback_supplier or None, apply_round)
                if line_errors:
                    for err in line_errors: st.warning(err)
                if not line_review.empty:
                    show_cols = [c for c in ["Customer / Body Shop", "Supplier", "Part Number", "Product", "Requested Qty", "Final Qty", "Unit Cost", "GST %", "Line Total"] if c in line_review.columns]
                    st.dataframe(line_review[show_cols], use_container_width=True, hide_index=True,
                                 column_config={"Unit Cost": st.column_config.NumberColumn(format="₹%.2f"), "Line Total": st.column_config.NumberColumn(format="₹%.2f")})
            if int(preview["Lines adjusted"].sum()) > 0:
                with st.expander(f"{int(preview['Lines adjusted'].sum())} quantity(ies) will be rounded up to pack size / MOQ — show details"):
                    line_preview, _ = preview_po_lines(selected_lines, fallback_supplier or None, apply_round)
                    adj = line_preview[line_preview["Adjustment"].astype(bool)]
                    st.dataframe(adj[["Customer / Body Shop", "Supplier", "Part Number", "Product", "Requested Qty", "Pack Size",
                                      "MOQ", "Final Qty", "Adjustment"]], use_container_width=True, hide_index=True)
            

    c1, c2 = st.columns(2)
    delivery_date = c1.date_input("Expected delivery date", value=date.today() + timedelta(days=7), key=f"{key_prefix}_delivery")
    po_notes = c2.text_input("Purchase order notes", default_notes, key=f"{key_prefix}_notes")
    merge = st.checkbox("Merge into an open Draft PO for the same body shop and supplier (instead of creating a new draft)",
                        value=False, key=f"{key_prefix}_merge",
                        help="Avoids duplicate drafts. Quantities are added to existing lines for the same product.")
    if len(preview) == 1:
        create_label = f"Create ONE purchase order with {int(preview['Product lines'].iloc[0])} items"
    elif len(preview) > 1:
        create_label = f"Create {len(preview)} purchase orders by supplier ({len(selected_lines)} items)"
    else:
        create_label = "Create purchase order from selected products"
    if st.button(create_label, type="primary", key=f"{key_prefix}_create",
                 disabled=not selected_lines or preview.empty or bool(preview_errors)):
        result = create_grouped_purchase_orders(selected_lines, delivery_date.isoformat(), po_notes,
                                                created_by=current_username, fallback_supplier_id=fallback_supplier or None,
                                                source=source, merge_into_open_draft=merge, apply_pack_rounding=apply_round)
        if result["ok"]:
            st.session_state[f"{key_prefix}_result"] = result
            st.cache_data.clear()
            st.rerun()
        else:
            for message in result["messages"]:
                st.error(message)
    result = st.session_state.get(f"{key_prefix}_result")
    if result:
        for message in result["messages"]:
            st.success(message)
        st.caption("Download each purchase order as a PDF, or review it under Purchase Orders & Goods Receipt.")
        order_ids = result["order_ids"]
        if len(order_ids) > 1:
            import zipfile
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for oid in order_ids:
                    hdr, lns = get_purchase_order_report(oid)
                    if hdr:
                        zf.writestr(f"Purchase_Order_{hdr.get('order_number', oid)}.pdf", purchase_order_to_pdf(hdr, lns))
            st.download_button(f"Download all {len(order_ids)} purchase order PDFs (ZIP)", buffer.getvalue(),
                               file_name=f"Purchase_Orders_{date.today():%Y%m%d}.zip", mime="application/zip",
                               key=f"{key_prefix}_zip", use_container_width=True)
        if len(order_ids) <= 6:
            cols = st.columns(min(3, max(1, len(order_ids))))
            for i, oid in enumerate(order_ids):
                with cols[i % len(cols)]:
                    po_pdf_download_button(oid, key=f"{key_prefix}_pdf_{oid}")
        if st.button("Clear result", key=f"{key_prefix}_clear"):
            st.session_state.pop(f"{key_prefix}_result", None)
            st.rerun()

# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
if page == "Dashboard":
    inv = get_inventory(customer_scope())
    rec = get_recommendation_frame(customer_scope())
    if inv.empty:
        st.markdown("<div class='dashboard-title'>Dashboard</div><div class='dashboard-subtitle'>A clear view of stock, risk, and replenishment.</div>", unsafe_allow_html=True)
        st.warning("No inventory records found. Add demo records or import a workbook from Data Management.")
    else:
        on_hand = pd.to_numeric(inv["on_hand"], errors="coerce").fillna(0)
        reserved = pd.to_numeric(inv["reserved"], errors="coerce").fillna(0)
        available = on_hand - reserved
        minimum = pd.to_numeric(inv["minimum_qty"], errors="coerce").fillna(0)
        maximum = pd.to_numeric(inv["maximum_qty"], errors="coerce").fillna(0)
        costs = pd.to_numeric(inv["unit_cost"], errors="coerce").fillna(0)
        inventory_value = (on_hand.clip(lower=0) * costs).sum()
        low_count = int((minimum.gt(0) & available.lt(minimum)).sum())
        open_orders = get_orders(customer_scope())
        open_statuses = ["Draft", "Pending Approval", "Ordered", "Partially Received"]
        pending_count = int(open_orders["status"].isin(open_statuses).sum()) if not open_orders.empty else 0
        at_risk = int(rec["risk_status"].isin(["High Stockout Risk", "Replenishment Required", "Low Stock / Replenishment Required", "Stock Risk: Monitor"]).sum()) if not rec.empty else 0
        replenish = int(pd.to_numeric(rec.get("recommended_order_qty", pd.Series(dtype=float)), errors="coerce").fillna(0).gt(0).sum()) if not rec.empty else 0
        excess = int(rec["risk_status"].eq("Potential Excess Inventory").sum()) if not rec.empty else 0

        head_left, head_alert, head_search = st.columns([5.1, 1.2, 2.7])
        with head_left:
            st.markdown("<div class='dashboard-title'>Dashboard</div><div class='dashboard-subtitle'>A clear view of stock, risk, and replenishment.</div>", unsafe_allow_html=True)
        with head_alert:
            st.write("")
            if st.button(f"Alerts  {at_risk:,}", key="inventra_dashboard_alerts", use_container_width=True, disabled="Notifications" not in allowed_pages):
                st.session_state["active_page"] = "Notifications"
                st.rerun()
        with head_search:
            query = st.text_input("Search inventory", placeholder="Search SKU, product, or category", label_visibility="collapsed", key="inventra_dashboard_search")

        kpis = [
            ("Inventory value", money(inventory_value), "On-hand value at recorded unit cost", True),
            ("Active products", f"{inv['product_id'].nunique():,}", "Products in this view", False),
            ("Below minimum", f"{low_count:,}", "Available quantity below policy", False),
            ("Open purchase orders", f"{pending_count:,}", "Draft through partial receipt", False),
        ]
        kcols = st.columns(4)
        for idx, (label, value, hint, primary) in enumerate(kpis):
            with kcols[idx]:
                cls = "inventra-kpi primary" if primary else "inventra-kpi"
                st.markdown(f"<div class='{cls}'><div class='label'>{html.escape(label)}</div><div class='value'>{html.escape(str(value))}</div><div class='hint'>{html.escape(hint)}</div></div>", unsafe_allow_html=True)

        st.write("")
        left, middle, right = st.columns([0.92, 1.42, 1.25], gap="medium")
        with left:
            with st.container(border=True):
                st.markdown("<div class='section-eyebrow'>Overview</div>", unsafe_allow_html=True)
                st.subheader("Stock position")
                st.metric("On hand", intfmt(on_hand.sum()))
                st.metric("Available", intfmt(available.sum()))
                st.metric("Reserved", intfmt(reserved.sum()))
                st.metric("Recommended replenishments", f"{replenish:,}")
                st.caption(f"{excess:,} possible excess items | {at_risk:,} risk signals")
        with middle:
            with st.container(border=True):
                st.markdown("<div class='section-eyebrow'>Inventory health</div>", unsafe_allow_html=True)
                st.subheader("Stock by policy status")
                low_mask = minimum.gt(0) & available.lt(minimum)
                near_mask = minimum.gt(0) & available.ge(minimum) & available.le(minimum * 1.2)
                excess_mask = maximum.gt(0) & available.gt(maximum)
                policy_gap = minimum.le(0) & maximum.le(0)
                healthy_count = max(0, len(inv) - int(low_mask.sum()) - int(near_mask.sum()) - int(excess_mask.sum()) - int(policy_gap.sum()))
                health_df = pd.DataFrame({"Status":["Low stock","Near minimum","Healthy range","Above maximum","Policy missing"],
                                          "Products":[int(low_mask.sum()),int(near_mask.sum()),healthy_count,int(excess_mask.sum()),int(policy_gap.sum())]})
                fig = px.bar(health_df, x="Status", y="Products", color="Status", text="Products",
                             color_discrete_sequence=["#586fe8","#75cce1","#3e8e75","#a975cf","#ec9a64"])
                fig.update_layout(showlegend=False, plot_bgcolor="#ffffff", paper_bgcolor="#ffffff",
                                  margin=dict(l=4,r=4,t=10,b=4), xaxis_title="", yaxis_title="Products",
                                  font=dict(color="#536174",size=10), xaxis_tickangle=-20)
                fig.update_traces(textposition="outside", cliponaxis=False)
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar":False})
                st.caption("Status compares available quantity with configured minimum and maximum levels.")
        with right:
            with st.container(border=True):
                st.markdown("<div class='section-eyebrow'>InventraAI insights</div>", unsafe_allow_html=True)
                st.subheader("What needs attention")
                focus = rec.copy()
                if query:
                    q = query.strip().lower()
                    search_cols = [c for c in ["sku","product_name","category","customer_name","supplier_name"] if c in focus.columns]
                    if search_cols:
                        mask = pd.Series(False,index=focus.index)
                        for c in search_cols:
                            mask |= focus[c].astype(str).str.lower().str.contains(q,na=False)
                        focus = focus[mask]
                if not focus.empty:
                    rank = {"High":0,"Medium":1,"Low":2}
                    focus["_rank"] = focus["priority"].map(rank).fillna(3)
                    focus = focus.sort_values(["_rank","recommended_order_qty"],ascending=[True,False]).head(3)
                    for row in focus.itertuples():
                        product = html.escape(str(getattr(row,"product_name","Product")))
                        sku = html.escape(str(getattr(row,"sku","")))
                        status = html.escape(str(getattr(row,"risk_status","Review")))
                        qty = intfmt(getattr(row,"recommended_order_qty",0))
                        st.markdown(f"<div class='insight-row'><div class='insight-badge'>!</div><div><strong>{product}</strong><small>{sku} | {status} | Suggested qty: {qty}</small></div></div>", unsafe_allow_html=True)
                else:
                    st.info("No matching risk or replenishment items for this search.")
                st.caption("Signals are generated from configured inventory rules and available demand history; they are not guarantees.")

        lower_left, lower_right = st.columns([1.35,1], gap="medium")
        with lower_left:
            with st.container(border=True):
                st.markdown("<div class='section-eyebrow'>Procurement</div>", unsafe_allow_html=True)
                st.subheader("Purchase order pipeline")
                if open_orders.empty:
                    st.info("No purchase orders in this customer view yet.")
                else:
                    order_summary = open_orders.groupby("status",as_index=False).size().rename(columns={"status":"Status","size":"Purchase orders"})
                    st.dataframe(order_summary,use_container_width=True,hide_index=True)
                quick1, quick2 = st.columns(2)
                if "Inventory Intelligence" in allowed_pages:
                    if quick1.button("Review recommendations",key="inventra_review_recommendations",use_container_width=True):
                        st.session_state["active_page"]="Inventory Intelligence"
                        st.rerun()
                if "Products Below Minimum" in allowed_pages:
                    if quick2.button("Create grouped PO",key="inventra_create_grouped_po",use_container_width=True):
                        st.session_state["active_page"]="Products Below Minimum"
                        st.rerun()
        with lower_right:
            with st.container(border=True):
                st.markdown("<div class='section-eyebrow'>Priority list</div>", unsafe_allow_html=True)
                st.subheader("Highest-priority items")
                top = rec[rec["priority"].eq("High")].copy() if not rec.empty else pd.DataFrame()
                if query and not top.empty:
                    q = query.strip().lower()
                    mask = top["sku"].astype(str).str.lower().str.contains(q,na=False) | top["product_name"].astype(str).str.lower().str.contains(q,na=False)
                    top = top[mask]
                if top.empty:
                    st.info("No high-priority items to show.")
                else:
                    cols = [c for c in ["sku","product_name","risk_status","recommended_order_qty"] if c in top.columns]
                    display = top[cols].head(6).rename(columns={"sku":"SKU","product_name":"Product","risk_status":"Signal","recommended_order_qty":"Suggested Qty"})
                    st.dataframe(display,use_container_width=True,hide_index=True,height=260)

# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------
elif page == "Customers":
    st.title("Customers / Body Shops")
    st.caption("Customer examples include Hyundai, Tata, Kia, MG, Maruti, and Suzuki. Demo customers are synthetic.")
    a, b = st.columns([1.35, 1])
    with a:
        query = st.text_input("Search customer by name, brand, city, or status", key="customer_search")
        view = customers.copy()
        if query:
            mask = view.astype(str).apply(lambda col: col.str.contains(query, case=False, na=False)).any(axis=1)
            view = view[mask]
        st.dataframe(view[[c for c in ["customer_name","brand","city","state","country","markup_percent","status","source_type"] if c in view.columns]],
                     use_container_width=True, hide_index=True, height=390)
        st.subheader("Selected customer details")
        if not view.empty:
            choice = st.selectbox("Select customer", view["customer_id"].tolist(),
                                  format_func=lambda x: customer_names.get(x, str(view.loc[view.customer_id.eq(x), "customer_name"].iloc[0]) if not view.loc[view.customer_id.eq(x)].empty else x))
            selected = view[view["customer_id"].eq(choice)].iloc[0].to_dict()
            with st.form("update_customer_form"):
                c1,c2 = st.columns(2)
                name = c1.text_input("Customer name", selected.get("customer_name", ""))
                brand = c2.text_input("Brand", selected.get("brand", ""))
                address = st.text_input("Address", selected.get("address", ""))
                c1,c2,c3 = st.columns(3)
                city = c1.text_input("City", selected.get("city", ""))
                state = c2.text_input("State", selected.get("state", ""))
                postal = c3.text_input("Postal code", selected.get("postal_code", ""))
                c1,c2 = st.columns(2)
                email = c1.text_input("Email", selected.get("email", ""))
                phone = c2.text_input("Phone", selected.get("phone", ""))
                gstin_v = selected.get("gstin", "")
                gstin = st.text_input("GSTIN (required for the repair invoice to be titled TAX INVOICE)",
                                      "" if gstin_v is None or (isinstance(gstin_v, float) and pd.isna(gstin_v)) else str(gstin_v), max_chars=15)
                markup = st.number_input("Default markup (%)", min_value=0.0, max_value=500.0, value=float(selected.get("markup_percent", 0) or 0), step=1.0)
                status = st.selectbox("Status", ["Active", "Inactive"], index=0 if selected.get("status") == "Active" else 1)
                if st.form_submit_button("Save customer details"):
                    if gstin.strip() and len(gstin.strip()) != 15:
                        st.error("GSTIN must be 15 characters."); st.stop()
                    update_customer(choice, {"gstin":gstin,"customer_name":name,"brand":brand,"address":address,"city":city,"state":state,"postal_code":postal,
                                             "country":selected.get("country","India"),"email":email,"phone":phone,"markup_percent":markup,"status":status})
                    st.success("Customer details saved."); st.rerun()
    with b:
        st.subheader("Add customer / body shop")
        with st.form("add_customer_form", clear_on_submit=True):
            cname = st.text_input("Customer / organization name*")
            brand = st.selectbox("Brand", ["Hyundai", "Tata", "Kia", "MG", "Maruti", "Suzuki", "Other"])
            c_city = st.text_input("City")
            c_state = st.text_input("State")
            c_address = st.text_input("Address")
            c_email = st.text_input("Email")
            c_phone = st.text_input("Contact number")
            c_gstin = st.text_input("GSTIN", max_chars=15)
            c_markup = st.number_input("Markup (%)", min_value=0.0, max_value=500.0, value=25.0, step=1.0)
            if st.form_submit_button("Add customer"):
                if not cname.strip(): st.error("Customer name is required.")
                else:
                    add_customer({"customer_name":cname.strip(),"brand":brand,"city":c_city,"state":c_state,"address":c_address,
                                  "email":c_email,"phone":c_phone,"markup_percent":c_markup,"status":"Active","gstin":c_gstin})
                    st.success("Customer added."); st.rerun()
    st.info("Customer-specific stock, usage records, markup, and replenishment orders are stored separately per customer.")

# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------
elif page == "Products":
    st.title("Product Catalogue")
    query = st.text_input("Search by product name, product code, OEM number, or description", key="product_query")
    products_df = get_products(query)
    st.write(f"Matching products: **{len(products_df):,}**")
    st.dataframe(products_df[[c for c in ["sku","product_name","oem_number","category","supplier_name","unit_cost","default_markup","pack_size","min_order_qty","tax_rate","hsn_code","status","data_source"] if c in products_df.columns]].head(1000),
                 use_container_width=True, hide_index=True, height=400)
    if len(products_df) > 1000:
        st.caption("Showing the first 1,000 matches. Narrow the search to inspect specific imported part codes.")
    st.download_button("Download matching products CSV", products_df.to_csv(index=False).encode("utf-8-sig"), "products_export.csv", "text/csv")
    st.divider()
    st.subheader("Product details and customer-specific stock")
    if products_df.empty:
        st.info("Search for a product to view details.")
    else:
        options = products_df.head(1000)
        selected_pid = st.selectbox("Product", options["product_id"].tolist(), format_func=lambda x: f"{options.loc[options.product_id.eq(x),'sku'].iloc[0]} — {options.loc[options.product_id.eq(x),'product_name'].iloc[0]}")
        prod = options[options["product_id"].eq(selected_pid)].iloc[0]
        details = get_inventory(customer_scope())
        details = details[details["product_id"].eq(selected_pid)] if not details.empty else details
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Product code", str(prod["sku"]))
        c2.metric("Unit cost", money(prod["unit_cost"]))
        c3.metric("Category", str(prod["category"]))
        c4.metric("Supplier", str(prod.get("supplier_name") or "—"))
        if not details.empty:
            st.dataframe(details[[c for c in ["customer_name","on_hand","reserved","minimum_qty","maximum_qty","reorder_point","lead_time_days","effective_markup","selling_price"] if c in details.columns]], use_container_width=True, hide_index=True)
        else:
            st.info("This product currently has no inventory record for the selected customer filter.")
    if current_role in {"Admin", "Manager"} and not products_df.empty:
        with st.expander("Ordering rules & GST — pack size, minimum order quantity (MOQ), GST rate, HSN code", expanded=False):
            st.caption("Pack size and MOQ are used to round purchase-order quantities up. GST rate and HSN are copied onto new PO and invoice lines (existing documents keep the rate they were created with).")
            scope = st.radio("Apply to", ["Selected product", "All products in a category", "All matching products (current search)"],
                             horizontal=True, key="rules_scope_v29")
            if scope == "Selected product":
                target_ids = [selected_pid]
                cur = prod
            elif scope == "All products in a category":
                cats = sorted(products_df["category"].dropna().astype(str).unique().tolist())
                cat = st.selectbox("Category", cats, key="rules_category_v29")
                target_ids = products_df.loc[products_df["category"].astype(str).eq(cat), "product_id"].tolist()
                cur = products_df[products_df["product_id"].isin(target_ids)].iloc[0]
            else:
                target_ids = products_df["product_id"].tolist()
                cur = products_df.iloc[0]
            st.write(f"Products affected: **{len(target_ids):,}**")
            with st.form("product_rules_form_v29"):
                r1, r2, r3, r4 = st.columns(4)
                set_pack = r1.checkbox("Set pack size", value=scope == "Selected product")
                pack_val = r1.number_input("Pack size (0 = no pack rule)", min_value=0.0, step=1.0,
                                           value=float(cur.get("pack_size") or 0) if pd.notna(cur.get("pack_size")) else 0.0)
                set_moq = r2.checkbox("Set MOQ", value=scope == "Selected product")
                moq_val = r2.number_input("Minimum order qty", min_value=0.0, step=1.0,
                                          value=float(cur.get("min_order_qty") or 0) if pd.notna(cur.get("min_order_qty")) else 0.0)
                set_tax = r3.checkbox("Set GST rate", value=scope == "Selected product")
                rates = [0.0, 0.25, 3.0, 5.0, 12.0, 18.0, 28.0]
                cur_rate = float(cur.get("tax_rate")) if pd.notna(cur.get("tax_rate")) else 18.0
                tax_val = r3.selectbox("GST rate (%)", rates, index=rates.index(cur_rate) if cur_rate in rates else rates.index(18.0))
                set_hsn = r4.checkbox("Set HSN code", value=scope == "Selected product")
                hsn_val = r4.text_input("HSN code", value=str(cur.get("hsn_code") or "") if pd.notna(cur.get("hsn_code")) else "")
                if st.form_submit_button("Save ordering & GST rules", type="primary"):
                    ok, msg = update_product_rules(target_ids, pack_val if set_pack else None, moq_val if set_moq else None,
                                                   tax_val if set_tax else None, hsn_val if set_hsn else None,
                                                   changed_by=current_username)
                    (st.success if ok else st.error)(msg)
                    if ok: st.rerun()
    with st.expander("Add a product to the selected customer"):
        customer_id = customer_scope(require_one=True)
        sup = get_suppliers()
        with st.form("add_product_form", clear_on_submit=True):
            sku = st.text_input("Product code / SKU*")
            pname = st.text_input("Product name*")
            oem = st.text_input("OEM number")
            category = st.selectbox("Category", ["Automotive Consumables", "Fasteners", "Electrical", "Safety", "Tools", "Cleaning & Maintenance", "Other"])
            supplier_id = st.selectbox("Supplier", [""] + sup["supplier_id"].tolist(), format_func=lambda x: "Select supplier" if not x else sup.loc[sup.supplier_id.eq(x),"supplier_name"].iloc[0]) if not sup.empty else ""
            c1,c2,c3 = st.columns(3)
            cost = c1.number_input("Unit cost (₹)", min_value=0.0, value=10.0, step=1.0)
            minq = c2.number_input("Minimum quantity", min_value=0.0, value=5.0, step=1.0)
            maxq = c3.number_input("Maximum quantity", min_value=0.0, value=30.0, step=1.0)
            stock = st.number_input("Initial on-hand quantity", min_value=0.0, value=10.0, step=1.0)
            lead = st.number_input("Supplier lead time (days)", min_value=1, max_value=365, value=7)
            c1,c2,c3,c4 = st.columns(4)
            new_pack = c1.number_input("Pack size (0 = none)", min_value=0.0, value=0.0, step=1.0)
            new_moq = c2.number_input("Minimum order qty", min_value=0.0, value=0.0, step=1.0)
            new_rate = c3.selectbox("GST rate (%)", [0.0, 0.25, 3.0, 5.0, 12.0, 18.0, 28.0], index=5)
            new_hsn = c4.text_input("HSN code")
            if st.form_submit_button("Add product"):
                if not sku.strip() or not pname.strip(): st.error("Product code and product name are required.")
                elif maxq > 0 and minq > maxq: st.error("Maximum quantity should not be less than minimum quantity.")
                else:
                    try:
                        add_product({"sku":sku.strip(),"product_name":pname.strip(),"oem_number":oem,"category":category,"supplier_id":supplier_id,
                                     "unit_cost":cost,"default_markup":25,"description":"User-added product",
                                     "pack_size":new_pack or None,"min_order_qty":new_moq,"tax_rate":new_rate,"hsn_code":new_hsn}, customer_id, stock, minq, maxq, lead)
                        st.success("Product added."); st.rerun()
                    except Exception as exc: st.error(f"Could not add product: {exc}")

# ---------------------------------------------------------------------------
# Suppliers
# ---------------------------------------------------------------------------
elif page == "Suppliers":
    st.title("Suppliers")
    suppliers = get_suppliers(include_inactive=True)
    st.dataframe(suppliers[[c for c in ["supplier_name","contact_name","email","phone","city","state","gstin","lead_time_days","status","source_type"] if c in suppliers.columns]],
                 use_container_width=True, hide_index=True)
    st.caption("Supplier state and GSTIN appear on purchase orders. When the supplier state equals the body shop state, GST is split into CGST + SGST; otherwise IGST applies.")
    if not suppliers.empty and current_role in {"Admin", "Manager"}:
        st.divider(); st.subheader("Edit supplier")
        sel_sup = st.selectbox("Supplier", suppliers["supplier_id"].tolist(), key="edit_supplier_v29",
                               format_func=lambda x: suppliers.loc[suppliers.supplier_id.eq(x), "supplier_name"].iloc[0])
        srow = suppliers[suppliers["supplier_id"].eq(sel_sup)].iloc[0].to_dict()
        val = lambda k: "" if srow.get(k) is None or (isinstance(srow.get(k), float) and pd.isna(srow.get(k))) else str(srow.get(k))
        with st.form("edit_supplier_form_v29"):
            c1, c2 = st.columns(2)
            e_name = c1.text_input("Supplier name*", val("supplier_name"))
            e_contact = c2.text_input("Contact person", val("contact_name"))
            c1, c2 = st.columns(2)
            e_email = c1.text_input("Email", val("email")); e_phone = c2.text_input("Phone", val("phone"))
            e_address = st.text_input("Address", val("address"))
            c1, c2, c3 = st.columns(3)
            e_city = c1.text_input("City", val("city")); e_state = c2.text_input("State", val("state"))
            e_postal = c3.text_input("Postal code", val("postal_code"))
            c1, c2, c3 = st.columns(3)
            e_gstin = c1.text_input("GSTIN", val("gstin"), max_chars=15)
            e_lead = c2.number_input("Default lead time (days)", min_value=1, max_value=365, value=int(float(srow.get("lead_time_days") or 7)))
            e_status = c3.selectbox("Status", ["Active", "Inactive"], index=0 if srow.get("status") == "Active" else 1)
            if st.form_submit_button("Save supplier"):
                if not e_name.strip():
                    st.error("Supplier name is required.")
                elif e_gstin.strip() and len(e_gstin.strip()) != 15:
                    st.error("GSTIN must be 15 characters.")
                else:
                    update_supplier(sel_sup, {"supplier_name": e_name.strip(), "contact_name": e_contact, "email": e_email, "phone": e_phone,
                                              "address": e_address, "city": e_city, "state": e_state, "postal_code": e_postal,
                                              "gstin": e_gstin, "lead_time_days": int(e_lead), "status": e_status})
                    st.success("Supplier saved."); st.rerun()
    st.divider(); st.subheader("Add supplier")
    with st.form("supplier_form", clear_on_submit=True):
        name = st.text_input("Supplier name*")
        contact = st.text_input("Contact person")
        c1,c2 = st.columns(2)
        email = c1.text_input("Email")
        phone = c2.text_input("Phone")
        address = st.text_input("Address")
        c1,c2,c3 = st.columns(3)
        city = c1.text_input("City")
        state = c2.text_input("State")
        gstin = c3.text_input("GSTIN", max_chars=15)
        lead = st.number_input("Default lead time (days)", min_value=1, max_value=365, value=7)
        if st.form_submit_button("Add supplier"):
            if not name.strip(): st.error("Supplier name is required.")
            elif gstin.strip() and len(gstin.strip()) != 15: st.error("GSTIN must be 15 characters.")
            else:
                add_supplier({"supplier_name":name.strip(),"contact_name":contact,"email":email,"phone":phone,"city":city,
                              "state":state,"address":address,"gstin":gstin,"lead_time_days":lead})
                st.success("Supplier added."); st.rerun()

# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------
elif page == "Inventory":
    st.title("Inventory Management")
    # Managers and administrators may choose ALL in the sidebar and inspect every
    # customer-product balance. Technicians are automatically restricted to their
    # assigned body shop by customer_scope().
    cid = customer_scope()
    inv = get_inventory(cid)
    if inv.empty:
        st.warning("No inventory rows exist for this customer. Import source data or add inventory products.")
    else:
        scope_label = "all customers" if cid is None else customer_names.get(cid, str(cid))
        # st.caption(f"Inventory visibility: {scope_label} · {len(inv):,} customer-product stock records")
        c1,c2 = st.columns([1,1])
        q = c1.text_input("Search inventory by code, name, OEM number, or customer")
        stat = c2.selectbox("Stock status", ["All", "Below Minimum", "Above Maximum", "No Thresholds", "Data Quality Note"])
        # Do not truncate the dataset before filtering. The table is paginated for
        # browser performance, while the CSV export always contains every filtered row.
        view = inv.copy()
        if q.strip():
            pat = q.strip().lower()
            search_cols = [c for c in ["sku", "product_name", "oem_number", "customer_name"] if c in view.columns]
            mask = pd.Series(False, index=view.index)
            for col in search_cols:
                mask |= view[col].astype(str).str.lower().str.contains(pat, na=False)
            view = view[mask]
        if stat == "Below Minimum": view = view[(view["on_hand"]-view["reserved"]) < view["minimum_qty"]]
        elif stat == "Above Maximum": view = view[(view["maximum_qty"] > 0) & ((view["on_hand"]-view["reserved"]) > view["maximum_qty"])]
        elif stat == "No Thresholds": view = view[(view["minimum_qty"] <= 0) & (view["maximum_qty"] <= 0)]
        elif stat == "Data Quality Note": view = view[view["data_quality_note"].fillna("").astype(str).str.len() > 0]
        st.write(f"Matching inventory records: **{len(view):,}**")
        display_columns = ["customer_name", "sku", "product_name", "category", "on_hand", "reserved", "minimum_qty", "maximum_qty", "reorder_point", "lead_time_days", "supplier_name", "data_quality_note"]
        if cid is not None:
            display_columns = [c for c in display_columns if c != "customer_name"]
        export_view = view[[c for c in display_columns if c in view.columns]].copy()
        st.download_button("Download all filtered inventory CSV", export_view.to_csv(index=False).encode("utf-8-sig"), "inventory_report.csv", "text/csv")
        page_size = st.selectbox("Rows per page", [100, 250, 500, 1000, 5000, "All"], index=2, key="inventory_page_size")
        if page_size == "All":
            page_view = export_view
        else:
            page_size = int(page_size)
            pages = max(1, int(np.ceil(len(export_view) / page_size)))
            page_no = st.number_input("Page", min_value=1, max_value=pages, value=1, step=1, key="inventory_page_no")
            start = (int(page_no) - 1) * page_size
            page_view = export_view.iloc[start:start + page_size]
            st.caption(f"Showing records {start + 1:,}–{min(start + page_size, len(export_view)):,} of {len(export_view):,}.")
        st.dataframe(page_view, use_container_width=True, hide_index=True, height=450)
        # st.caption("On-hand quantity is the current database balance. It decreases when a technician records product usage and increases when a replenishment receipt is posted. Managers and administrators can view all customer balances using ‘All customers’ in the sidebar.")
        st.divider()
        if current_role in {"Admin", "Manager"}:
            if cid is None:
                st.info("")
                # st.info("You are viewing all customer quantities. To make a stock adjustment, select one specific customer in the sidebar so the adjustment is posted to the correct customer inventory.")
            else:
                st.subheader("Record stock adjustment")
                search_adj = st.text_input("Find product for adjustment", key="adjust_search")
                adj_options = visible_product_options(inv, search_adj, 500)
                if adj_options.empty:
                    st.info("No matching product. Clear or change the search term.")
                else:
                    with st.form("adjustment_form"):
                        pid = st.selectbox("Product", adj_options["product_id"].tolist(), format_func=lambda x: f"{adj_options.loc[adj_options.product_id.eq(x),'sku'].iloc[0]} — {adj_options.loc[adj_options.product_id.eq(x),'product_name'].iloc[0]}")
                        c1,c2 = st.columns(2)
                        delta = c1.number_input("Quantity change (+ receive / - remove)", min_value=-100000.0, max_value=100000.0, value=0.0, step=1.0)
                        ref = c2.text_input("Reference / stock count ID")
                        reason = st.text_input("Reason for adjustment*")
                        if st.form_submit_button("Save stock adjustment"):
                            if not reason.strip(): st.error("Enter an adjustment reason for the audit trail.")
                            else:
                                ok,msg=adjust_stock(cid,pid,delta,reason,ref,created_by=current_username)
                                (st.success if ok else st.error)(msg)
                                if ok: st.rerun()
        else:
            st.info("Technicians can record product consumption. Stock adjustments are restricted to managers and administrators.")

# ---------------------------------------------------------------------------
# AI Recommendations
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Inventory Intelligence — manager-friendly recommendations and demand outlook
# ---------------------------------------------------------------------------
elif page == "Inventory Intelligence":
    st.title("Inventory Intelligence")
    st.caption("Clear actions to help you decide what to order, what to monitor and what needs attention.")
    cid = customer_scope()
    rec = get_recommendation_frame(cid)
    intelligence_tabs = st.tabs(["Actions & Forecast", "Replenishment", "Health & Risk", "Scenario Simulation", "Human Approval", "Copilot", "Traditional vs Intelligence"])
    with intelligence_tabs[0]:
        st.caption("Manager view: review the action, check the suggested quantity, then create supplier-specific purchase orders.")
        if rec.empty:
            st.info("No inventory records are available for the selected customer/body shop.")
        else:
            # Translate technical rule statuses into business language for operational users.
            friendly = {
                "High Stockout Risk": ("Urgent — Order Now", "Create or expedite a purchase order"),
                "Replenishment Required": ("Order Now", "Create a purchase order"),
                "Low Stock / Replenishment Required": ("Order Now", "Create a purchase order"),
                "Stock Risk: Monitor": ("Review Stock", "Check stock and supplier delivery"),
                "Potential Excess Inventory": ("Review Excess", "Pause buying and review usage"),
                "Demand Increasing": ("Review Demand", "Check upcoming requirements"),
                "Data Quality Review": ("Check Data", "Correct stock or threshold information"),
                "Thresholds Not Configured": ("Set Stock Limits", "Configure minimum and maximum quantities"),
                "Within Thresholds (Rule-Based)": ("Sufficient Stock", "Continue normal monitoring"),
                "Normal": ("Sufficient Stock", "Continue normal monitoring"),
            }
            rec = rec.copy()
            rec["business_status"] = rec["risk_status"].map(lambda x: friendly.get(str(x), (str(x), "Review item"))[0])
            rec["business_action"] = rec["risk_status"].map(lambda x: friendly.get(str(x), (str(x), "Review item"))[1])
            urgent_count = int(rec["risk_status"].isin(["High Stockout Risk"]).sum())
            order_count = int((rec["recommended_order_qty"].fillna(0) > 0).sum())
            excess_count = int(rec["risk_status"].eq("Potential Excess Inventory").sum())
            data_count = int(rec["risk_status"].isin(["Data Quality Review", "Thresholds Not Configured"]).sum())
            m1,m2,m3,m4 = st.columns(4)
            m1.metric("Urgent stock risks", f"{urgent_count:,}")
            m2.metric("Products needing an order", f"{order_count:,}")
            m3.metric("Excess stock to review", f"{excess_count:,}")
            m4.metric("Data checks needed", f"{data_count:,}")

            st.subheader("Recommended actions")
            st.write("Start with urgent stock risks, then review items marked Order Now.")
            action_filter = st.selectbox(
                "Show me",
                ["All items needing attention", "Urgent stock risks", "Products to order", "Excess stock", "Data checks", "All products"],
                key="inventory_intelligence_filter",
            )
            if action_filter == "Urgent stock risks":
                shown = rec[rec["risk_status"].eq("High Stockout Risk")]
            elif action_filter == "Products to order":
                shown = rec[rec["recommended_order_qty"].fillna(0).gt(0)]
            elif action_filter == "Excess stock":
                shown = rec[rec["risk_status"].eq("Potential Excess Inventory")]
            elif action_filter == "Data checks":
                shown = rec[rec["risk_status"].isin(["Data Quality Review", "Thresholds Not Configured"])]
            elif action_filter == "All products":
                shown = rec
            else:
                shown = rec[~rec["risk_status"].isin(["Normal", "Within Thresholds (Rule-Based)"])]
            if shown.empty:
                st.success("No products match this view. There are no actions to take for the selected filter.")
            else:
                table = shown[[c for c in ["customer_name", "sku", "product_name", "available_qty", "minimum_qty", "business_status", "recommended_order_qty"] if c in shown.columns]].copy()
                table.rename(columns={"customer_name":"Customer / Body shop", "sku":"Part number", "product_name":"Product", "on_hand":"On hand", "available_qty":"Available", "minimum_qty":"Minimum", "business_status":"Status", "recommended_order_qty":"Order Qty"}, inplace=True)
                st.dataframe(table, use_container_width=True, hide_index=True)
                st.caption("Order Qty accounts for available stock and open purchase orders.")

            # Managers/Admins can turn recommendations into multi-line draft POs directly here.
            if current_role in {"Admin", "Manager"}:
                st.divider()
                st.subheader("Create purchase orders from these recommendations")
                st.caption("Tick the products you want to order. Products are grouped by body shop and supplier. Same-supplier products share one multi-line PO; different suppliers create separate POs.")
                po_candidates = rec[pd.to_numeric(rec["recommended_order_qty"], errors="coerce").fillna(0).gt(0)].copy()
                if po_candidates.empty:
                    st.info("There are no positive order recommendations for the selected customer scope.")
                else:
                    po_table = po_candidates[[c for c in ["customer_id", "customer_name", "product_id", "sku", "product_name", "on_hand", "available_qty", "minimum_qty", "recommended_order_qty", "pack_size", "min_order_qty", "supplier_id", "supplier_name", "unit_cost"] if c in po_candidates.columns]].copy()
                    ii_select_all = st.checkbox("Select all recommended products", value=False, key="intelligence_select_all_v28")
                    po_table.insert(0, "Add to PO", bool(ii_select_all))
                    po_table.rename(columns={"customer_id":"Customer ID", "customer_name":"Customer / Body Shop",
                        "product_id":"Product ID", "sku":"Part Number", "product_name":"Product",
                        "on_hand":"On Hand", "available_qty":"Available", "minimum_qty":"Minimum Qty",
                        "recommended_order_qty":"Order Qty", "pack_size":"Pack Size", "min_order_qty":"MOQ", "supplier_id":"Supplier ID",
                        "supplier_name":"Supplier", "unit_cost":"Unit Cost"}, inplace=True)
                    po_editor = st.data_editor(
                        po_table, key=f"intelligence_recommendation_po_editor_v28_{int(ii_select_all)}", use_container_width=True, hide_index=True,
                        disabled=[c for c in ["Customer ID", "Customer / Body Shop", "Product ID", "Part Number", "Product",
                            "On Hand", "Available", "Minimum Qty", "Pack Size", "MOQ", "Supplier", "Unit Cost"] if c in po_table.columns],
                        column_config={
                            "Add to PO": st.column_config.CheckboxColumn("Add to PO", help="Select this recommended product for procurement."),
                            "Order Qty": st.column_config.NumberColumn("Order Qty", min_value=0, step=1),
                            "Customer ID": None, "Product ID": None, "Supplier ID": None,
                        },
                    )
                    render_grouped_po_builder(po_editor, "intelligence_po_v28", "Inventory Intelligence recommendations",
                                              "Created from Inventory Intelligence recommendations")

            st.divider()
            with st.expander("Product details and demand outlook", expanded=False):
                st.subheader("Understand one product recommendation")
                candidates = shown if not shown.empty else rec
                candidate_ids = candidates["product_id"].tolist()
                selected_pid = st.selectbox(
                    "Choose a product",
                    candidate_ids,
                    format_func=lambda x: f"{candidates.loc[candidates.product_id.eq(x),'sku'].iloc[0]} — {candidates.loc[candidates.product_id.eq(x),'product_name'].iloc[0]}",
                    key="friendly_recommendation_product",
                )
                detail = candidates[candidates["product_id"].eq(selected_pid)].iloc[0]
                status_label = friendly.get(str(detail["risk_status"]), (str(detail["risk_status"]), "Review item"))[0]
                st.markdown(f"**{detail['product_name']} ({detail['sku']}) — {status_label}**")
                d1,d2,d3,d4 = st.columns(4)
                d1.metric("On-hand stock", intfmt(detail["on_hand"]))
                d2.metric("Available stock", intfmt(detail["available_qty"]))
                d3.metric("Minimum stock", intfmt(detail["minimum_qty"]))
                d4.metric("Suggested order", intfmt(detail["recommended_order_qty"]))
                st.info(f"**Why this item is shown:** {detail['explanation']}\n\n**Suggested next step:** {friendly.get(str(detail['risk_status']), (str(detail['risk_status']), 'Review item'))[1]}.")
                if bool(detail["demand_history_available"]):
                    x1,x2,x3 = st.columns(3)
                    x1.metric("Typical daily usage", intfmt(detail["average_daily_demand"]))
                    x2.metric("Estimated usage in 30 days", intfmt(detail["forecast_demand_30d_baseline"]))
                    x3.metric("Supplier lead-time demand", intfmt(detail["lead_time_demand"]))
                else:
                    st.warning("There is no dated usage history for this product. This recommendation is based on the configured minimum/maximum stock levels, not an AI demand forecast.")

                # Forecasting is presented as a plain-language outlook to Managers and Admins.
                st.divider()
                st.subheader("Demand outlook")
                st.write("See the estimated quantity customers may use in the coming period. This is a planning estimate, not an automatic purchase order.")
                inv_for_history = get_inventory(cid)
                product_row = inv_for_history[inv_for_history["product_id"].eq(selected_pid)]
                if product_row.empty:
                    st.info("Select a product that belongs to the selected customer/body shop to view its demand outlook.")
                else:
                    pr = product_row.iloc[0]
                    p_hist = history[(history["customer_id"].eq(pr["customer_id"])) & (history["product_sku"].eq(pr["sku"]))].copy()
                    if p_hist.empty:
                        st.info("No dated usage history is available for this product. Add dated product usage or sales records before generating a demand outlook.")
                    else:
                        monthly_source = ("data_source" in p_hist and p_hist["data_source"].astype(str).str.contains("monthly consumption history",case=False,na=False).any())
                        if "data_source" in p_hist and p_hist["data_source"].astype(str).str.contains("synthetic",case=False,na=False).any():
                            st.warning("Demonstration data: this forecast is based on synthetic sample history and must not be treated as an actual customer prediction.")
                        else:
                            st.caption("Forecast uses the dated usage history available for this product.")
                        if st.button("Generate demand outlook", type="primary", key="run_friendly_demand_outlook"):
                            with st.spinner("Reviewing historical usage and estimating future demand…"):
                                try:
                                    result = forecast_product(p_hist[["date","sales_qty"]], FORECAST_HORIZON_DAYS)
                                    st.session_state["forecast_result"] = result
                                    st.session_state["forecast_product_id"] = selected_pid
                                    st.session_state["forecast_customer_id"] = str(pr["customer_id"])
                                except Exception as exc:
                                    st.error(f"A demand outlook could not be generated: {exc}")
                        result = st.session_state.get("forecast_result")
                        same_forecast = (result is not None and st.session_state.get("forecast_product_id") == selected_pid and st.session_state.get("forecast_customer_id") == str(pr["customer_id"]))
                        if same_forecast:
                            forecast_df = result["forecast"].copy()
                            expected = float(forecast_df["forecast_demand"].sum()) if not forecast_df.empty else 0.0
                            period_label = "next month" if result.get("frequency") == "monthly" else f"next {result.get('forecast_periods', result['horizon'])} days"
                            f1,f2 = st.columns(2)
                            f1.metric(f"Expected usage — {period_label}", f"{expected:,.0f} units")
                            f2.metric("History available", f"{result.get('history_days', 0):,} periods")
                            fig = px.line(forecast_df, x="date", y="forecast_demand", title="Estimated future product usage")
                            fig.update_layout(margin=dict(l=10,r=10,t=45,b=10), xaxis_title="Date", yaxis_title="Estimated units")
                            st.plotly_chart(fig, use_container_width=True)
                            st.caption("Use this estimate as one input to planning. Check current stock, open orders, supplier lead time and business policy before ordering.")
                            download_forecast = forecast_df.rename(columns={"date":"Forecast date", "forecast_demand":"Estimated usage (units)"})
                            st.download_button("Download demand outlook", download_forecast.to_csv(index=False).encode("utf-8-sig"), "demand_outlook.csv", "text/csv")

                            # Technical model comparison is available to Admin only, away from the daily Manager workflow.
                            if current_role == "Admin":
                                with st.expander("Advanced technical analysis — Admin only"):
                                    st.caption("For project evaluation and technical review. The selected model is the one with the lowest Root Mean Squared Error on a chronological holdout; it is not automatically connected to the live replenishment rule engine.")
                                    st.write(f"**Best-performing model in this test:** {result['best_model']}")
                                    st.dataframe(result["metrics"], use_container_width=True, hide_index=True)
                                    test_df = result["test_predictions"]
                                    pred_cols = [c for c in test_df.columns if c != "date"]
                                    test_fig = px.line(test_df, x="date", y=pred_cols, title="Historical demand: actual versus test predictions")
                                    test_fig.update_layout(margin=dict(l=10,r=10,t=45,b=10), xaxis_title="Date", yaxis_title="Units")
                                    st.plotly_chart(test_fig, use_container_width=True)
                                    st.caption(result["evaluation_method"] + ". Percentage error excludes periods with zero actual demand.")
                                    st.download_button("Download technical model metrics", result["metrics"].to_csv(index=False).encode("utf-8-sig"), "forecast_model_metrics.csv", "text/csv")

        if rec.empty:
            st.info("The additional analysis tabs need inventory records for the selected customer/body shop.")
        else:
            with intelligence_tabs[1]:
                st.subheader("Dynamic replenishment & network optimization")
                st.caption("Live in this prototype: demand-aware reorder recommendations for each customer/body shop. The screen is single-location; cross-warehouse transfers and multi-echelon optimization are not currently calculated.")
                st.markdown("**Current calculation path**")
                st.latex(r"\text{Available} = \max(0,\,\text{On hand} - \text{Reserved})")
                st.latex(r"\text{Reorder point} = \left\lceil \bar d\,L + z\,\sigma_d\sqrt{L}\right\rceil")
                st.latex(r"\text{Suggested order} = \max(0,\,\text{Target} - (\text{Available} + \text{On order}))")
                st.write("Here, demand rate and variability come from dated usage history when there are at least 14 recorded periods; otherwise the engine uses the configured minimum/reorder point and maximum quantity. Supplier lead time and configured limits are included. Pack-size/MOQ rounding is applied when the PO is created, not to this base recommendation.")
                c1, c2, c3 = st.columns(3)
                c1.metric("Products with usable history", int(rec.get("demand_history_available", pd.Series(False, index=rec.index)).fillna(False).sum()))
                c2.metric("Products with an order suggestion", int(pd.to_numeric(rec["recommended_order_qty"], errors="coerce").fillna(0).gt(0).sum()))
                c3.metric("Open-order coverage", "Included" if "on_order" in rec.columns else "Not available")
                show = rec[[c for c in ["customer_name","sku","product_name","average_daily_demand","lead_time_days","safety_stock_calculated","effective_reorder_point","on_hand","reserved","on_order","recommended_order_qty"] if c in rec.columns]].copy()
                show.rename(columns={"customer_name":"Body shop","sku":"SKU","product_name":"Product","average_daily_demand":"Avg daily use","lead_time_days":"Lead days","safety_stock_calculated":"Safety stock","effective_reorder_point":"Effective reorder point","on_hand":"On hand","reserved":"Reserved","on_order":"On order","recommended_order_qty":"Suggested qty"}, inplace=True)
                st.dataframe(show.head(300), use_container_width=True, hide_index=True)
                st.info("Algorithm note: reorder point uses a service-level safety-stock approximation (z × demand standard deviation × square root of lead time) where history is sufficient. No transfer optimization or external-signal ingestion is active in this version.")
    
            with intelligence_tabs[2]:
                st.subheader("Inventory health & risk alerts")
                st.caption("Alerts are explainable rules over current stock, reservations, configured thresholds and available usage history.")
                risk_counts = rec["risk_status"].fillna("Unknown").value_counts()
                risk_view = risk_counts.rename_axis("Status").reset_index(name="Products")
                st.dataframe(risk_view, use_container_width=True, hide_index=True)
                excess = rec[pd.to_numeric(rec.get("excess_qty", 0), errors="coerce").fillna(0).gt(0)].copy() if "excess_qty" in rec.columns else rec.iloc[0:0].copy()
                if not excess.empty:
                    excess["Estimated excess value"] = pd.to_numeric(excess["excess_qty"], errors="coerce").fillna(0) * pd.to_numeric(excess.get("unit_cost", 0), errors="coerce").fillna(0)
                    st.markdown("**Potential excess capital**")
                    st.metric("Estimated value above configured maximum", money(excess["Estimated excess value"].sum()))
                risks = rec[rec["risk_status"].isin(["High Stockout Risk","Replenishment Required","Low Stock / Replenishment Required","Stock Risk: Monitor","Potential Excess Inventory","Data Quality Review"])].copy()
                cols = [c for c in ["customer_name","sku","product_name","on_hand","reserved","available_qty","minimum_qty","maximum_qty","lead_time_days","risk_status","explanation"] if c in risks.columns]
                st.dataframe(risks[cols].head(300), use_container_width=True, hide_index=True)
                st.warning("Near-expiry and supplier-delay risk are not calculated yet: this dataset has no batch/expiry dates or actual supplier delivery-performance history. The lead-time input is a configured estimate, not a measured delay signal.")
                st.markdown("**Rules used:** available-stock checks; threshold/reorder-point comparison; demand-based lead-time and safety-stock when history is sufficient; excess quantity versus maximum; and data-quality validation (for example negative stock or inconsistent thresholds).")
    
            with intelligence_tabs[3]:
                st.subheader("Scenario simulation")
                st.caption("What-if estimate using the selected location's available stock, current dated-demand rate, open orders, and configured lead time. It does not write inventory or purchase orders.")
                a, b, c = st.columns(3)
                horizon = a.slider("Projection horizon (days)", 7, 90, 30, key="ii_scenario_horizon")
                uplift = b.slider("Demand change (%)", -50, 100, 0, step=5, key="ii_scenario_demand")
                delay = c.slider("Additional supplier delay (days)", 0, 30, 0, key="ii_scenario_delay")
                price_change = st.slider("Unit-cost change (%)", -30, 100, 0, step=5, key="ii_scenario_price")
                scenario = rec.copy()
                for col in ["average_daily_demand","available_qty","on_order","lead_time_days","recommended_order_qty","unit_cost"]:
                    if col not in scenario.columns: scenario[col] = 0
                    scenario[col] = pd.to_numeric(scenario[col], errors="coerce").fillna(0)
                has_history = scenario.get("demand_history_available", pd.Series(False, index=scenario.index)).fillna(False).astype(bool)
                scenario = scenario[has_history & scenario["average_daily_demand"].gt(0)].copy()
                if scenario.empty:
                    st.info("No selected-scope SKUs have enough dated demand history for this scenario. Add dated usage/sales history; no forecast is invented from a stock snapshot.")
                else:
                    days = float(horizon + delay)
                    scenario["Scenario demand"] = scenario["average_daily_demand"] * days * (1 + uplift / 100.0)
                    scenario["Projected stock position"] = scenario["available_qty"] + scenario["on_order"] - scenario["Scenario demand"]
                    scenario["Scenario status"] = np.where(scenario["Projected stock position"] < 0, "Projected stockout", np.where(scenario["Projected stock position"] < scenario["effective_reorder_point"].fillna(0), "Below reorder point", "Covered"))
                    scenario["Scenario buy value"] = scenario["recommended_order_qty"] * scenario["unit_cost"] * (1 + price_change / 100.0)
                    view = scenario[[c for c in ["customer_name","sku","product_name","available_qty","on_order","Scenario demand","Projected stock position","Scenario status","recommended_order_qty","Scenario buy value"] if c in scenario.columns]].copy()
                    view.rename(columns={"customer_name":"Body shop","sku":"SKU","product_name":"Product","available_qty":"Available now","on_order":"On order","recommended_order_qty":"Base suggested qty"}, inplace=True)
                    st.dataframe(view.head(300), use_container_width=True, hide_index=True)
                    st.metric("Estimated purchase value at scenario price", money(view["Scenario buy value"].sum()))
                    st.caption("Formula summary: project current available stock plus open orders minus average daily usage × (projection days + supplier delay) × (1 + demand change). This is a sensitivity check, not a validated probabilistic simulation.")
    
            with intelligence_tabs[4]:
                st.subheader("Automated recommendations, human approval")
                st.caption("The application can recommend and draft; it does not automatically send or approve purchase orders. Admin/Manager users review quantities, supplier lines and totals, then submit and approve through the PO workflow.")
                try:
                    po_status = get_orders(cid)
                except Exception:
                    po_status = pd.DataFrame()
                if po_status.empty:
                    st.info("No purchase orders are available in this customer scope yet.")
                else:
                    counts = po_status["status"].value_counts()
                    cols = st.columns(min(4, max(1, len(counts))))
                    for col, (status, count) in zip(cols, counts.items()): col.metric(status, int(count))
                    st.dataframe(po_status[[c for c in ["order_number","supplier_name","status","line_count","total_units","grand_total","created_by","submitted_by","approved_by"] if c in po_status.columns]].head(100), use_container_width=True, hide_index=True)
                st.markdown("**Control points:** Draft → Pending Approval → Ordered; Managers cannot approve a PO they created/submitted; pack size/MOQ is previewed; status and receipts are audited.")
    
            with intelligence_tabs[5]:
                st.subheader("Natural-language inventory copilot (local prototype)")
                st.caption("This screen uses transparent local filters and explanations; it is not connected to a generative-AI service, external weather/promotions, email or live ERP signals.")
                question = st.text_input("Ask about this inventory scope", placeholder="Which products are below minimum or at risk of stockout?", key="ii_copilot_question")
                q = question.lower()
                if question.strip():
                    if any(term in q for term in ["excess","overstock","slow"]):
                        answer = rec[rec["risk_status"].eq("Potential Excess Inventory")]
                        reason = "Filtered to products flagged above configured maximum stock. Slow-moving status itself requires more usage-history coverage than this rule currently evaluates."
                    elif any(term in q for term in ["out of stock","stockout","run out","risk"]):
                        answer = rec[rec["risk_status"].eq("High Stockout Risk") | pd.to_numeric(rec["available_qty"], errors="coerce").fillna(0).le(0)]
                        reason = "Filtered to high stockout risk and zero/negative available inventory using the current rule engine."
                    elif any(term in q for term in ["below minimum","reorder","order","buy"]):
                        answer = rec[pd.to_numeric(rec["recommended_order_qty"], errors="coerce").fillna(0).gt(0)]
                        reason = "Filtered to products with a positive suggested replenishment quantity."
                    else:
                        answer = rec[rec["risk_status"].isin(["Data Quality Review","Thresholds Not Configured"])]
                        reason = "No matching intent was recognized; showing data-quality and missing-threshold items as a safe default."
                    st.info(reason)
                    cop_cols = [c for c in ["customer_name","sku","product_name","on_hand","available_qty","recommended_order_qty","risk_status","explanation"] if c in answer.columns]
                    if answer.empty: st.success("No matching products in the current data scope.")
                    else: st.dataframe(answer[cop_cols].head(100), use_container_width=True, hide_index=True)
                st.markdown("**Root-cause explanation**")
                cause_ids = rec["product_id"].drop_duplicates().tolist()
                if cause_ids:
                    cause_pid = st.selectbox("Choose a SKU", cause_ids, format_func=lambda x: f"{rec.loc[rec.product_id.eq(x),'sku'].iloc[0]} — {rec.loc[rec.product_id.eq(x),'product_name'].iloc[0]}", key="ii_copilot_cause_pid")
                    cause = rec[rec["product_id"].eq(cause_pid)].iloc[0]
                    st.write(cause.get("explanation", "No explanation is available."))
                    st.caption("Explanation inputs: stock, reserved quantity, configured limits, open-order quantity, lead time and available demand statistics.")
                st.markdown("**Supplier follow-up draft (not sent)**")
                candidate_rows = rec[pd.to_numeric(rec["recommended_order_qty"], errors="coerce").fillna(0).gt(0)]
                if candidate_rows.empty:
                    st.info("No recommended order lines available to draft a supplier note.")
                else:
                    email_pid = st.selectbox("Select recommended item", candidate_rows["product_id"].drop_duplicates().tolist(), format_func=lambda x: f"{candidate_rows.loc[candidate_rows.product_id.eq(x),'sku'].iloc[0]} — {candidate_rows.loc[candidate_rows.product_id.eq(x),'product_name'].iloc[0]}", key="ii_supplier_draft_pid")
                    erow = candidate_rows[candidate_rows.product_id.eq(email_pid)].iloc[0]
                    subject = f"Delivery update request — {erow.get('sku','item')}"
                    body = f"Hello {erow.get('supplier_name') or 'Supplier'},\n\nPlease confirm availability and expected delivery date for {erow.get('product_name')} ({erow.get('sku')}). Suggested quantity: {float(erow.get('recommended_order_qty') or 0):g}.\n\nPlease advise if there are any delays or changes to the quoted price.\n\nThank you."
                    st.text_input("Draft subject", value=subject, key="ii_supplier_draft_subject")
                    st.text_area("Draft message", value=body, height=180, key="ii_supplier_draft_body")
                    st.caption("Copy/review this draft manually. Outlook/email sending is not enabled from this prototype page.")
    
            with intelligence_tabs[6]:
                st.subheader("Inventory intelligence vs. traditional controls")
                compare = pd.DataFrame([
                    {"Dimension":"Replenishment trigger","Traditional inventory":"Fixed minimum / maximum thresholds and manual review","This prototype":"Configured thresholds plus demand-aware reorder point when history is sufficient"},
                    {"Dimension":"Demand signal","Traditional inventory":"Static averages or no history","This prototype":"Moving average statistics and selectable forecast model comparison on dated usage"},
                    {"Dimension":"Risk explanation","Traditional inventory":"Threshold alert only","This prototype":"Rule status with a plain-language reason and suggested action"},
                    {"Dimension":"Network optimization","Traditional inventory":"Location-by-location reorder","This prototype":"Single customer/body-shop scope; multi-echelon transfers are not implemented"},
                    {"Dimension":"AI/copilot","Traditional inventory":"Manual filtering and report exports","This prototype":"Local intent filters and editable supplier message drafts; no generative model or email send"},
                ])
                st.dataframe(compare, use_container_width=True, hide_index=True)
                st.info("The app has active forecasting/rule-based functions described here. Promotions, weather/external signals, near-expiry lot data, learned supplier-delay signals, cross-location transfers and automatic supplier communication remain future integrations, not live capabilities.")
    
    
    # ---------------------------------------------------------------------------
    # Replenishment Orders
    # ---------------------------------------------------------------------------
elif page == "Replenishment Orders":
    st.title("Purchase Orders")
    # st.caption("Build multi-line purchase orders, edit drafts, submit and approve them in bulk, print GST purchase orders and receive delivered stock.")
    cid = customer_scope(require_one=True)
    inv = get_inventory(cid)
    sup = get_suppliers()
    sup_names = dict(zip(sup["supplier_id"].astype(str), sup["supplier_name"].astype(str))) if not sup.empty else {}
    tab_orders, tab_new, tab_edit, tab_receive = st.tabs(
        ["Orders & approvals", "Create multi-line PO", "Edit draft PO", "Receive stock"])

    # ------------------------------------------------------------------ Orders & bulk workflow
    with tab_orders:
        filter_status = st.selectbox("Filter orders by status", ["All"] + PO_STATUSES, key="po_filter_status_v29")
        view_orders = get_orders(cid, filter_status)
        for message in st.session_state.pop("po_bulk_result_v29", []):
            (st.success if message[0] == "ok" else st.warning)(message[1])
        if view_orders.empty:
            st.info("No orders found for this filter.")
        else:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Orders", f"{len(view_orders):,}")
            m2.metric("Drafts", f"{int(view_orders['status'].eq('Draft').sum()):,}")
            m3.metric("Awaiting approval", f"{int(view_orders['status'].eq('Pending Approval').sum()):,}")
            m4.metric("Value incl. GST", money(view_orders["grand_total"].sum()))
            select_drafts = st.checkbox("Select all Draft orders", key="po_select_drafts_v29")
            select_pending = st.checkbox("Select all orders awaiting approval", key="po_select_pending_v29")
            grid = view_orders[[c for c in ["order_id", "order_number", "supplier_name", "status", "line_count", "total_units",
                                            "total_amount", "total_tax", "grand_total", "expected_delivery_date", "created_by",
                                            "submitted_by", "approved_by"] if c in view_orders.columns]].copy()
            grid.insert(0, "Select", (select_drafts & grid["status"].eq("Draft")) | (select_pending & grid["status"].eq("Pending Approval")))
            grid.rename(columns={"order_number": "PO Number", "supplier_name": "Supplier", "status": "Status",
                                 "line_count": "Lines", "total_units": "Units", "total_amount": "Taxable",
                                 "total_tax": "GST", "grand_total": "Total incl. GST", "expected_delivery_date": "Expected",
                                 "created_by": "Created by", "submitted_by": "Submitted by", "approved_by": "Approved by"}, inplace=True)
            picked = st.data_editor(grid, key=f"po_grid_v29_{int(select_drafts)}{int(select_pending)}_{filter_status}",
                                    use_container_width=True, hide_index=True,
                                    disabled=[c for c in grid.columns if c != "Select"],
                                    column_config={"Select": st.column_config.CheckboxColumn("Select"), "order_id": None,
                                                   "Taxable": st.column_config.NumberColumn(format="₹%.2f"),
                                                   "GST": st.column_config.NumberColumn(format="₹%.2f"),
                                                   "Total incl. GST": st.column_config.NumberColumn(format="₹%.2f")})
            chosen_ids = picked.loc[picked["Select"].fillna(False).astype(bool), "order_id"].tolist()
            actions = ["Submit for approval", "Approve and mark Ordered", "Return to Draft", "Cancel"]
            a1, a2 = st.columns([2, 1])
            action = a1.selectbox("Bulk action for selected orders", actions, key="po_bulk_action_v29",
                                  help="Submit: Draft → Pending Approval. Approve: Pending Approval → Ordered (Admin, or a Manager who did not create/submit the PO). Return to Draft: send back for changes. Cancel: Draft or Pending Approval only.")
            if action == "Approve and mark Ordered" and current_role != "Admin":
                st.caption("As a Manager you can approve only purchase orders that another user created and submitted.")
            if a2.button(f"Apply to {len(chosen_ids)} selected", type="primary", key="po_bulk_apply_v29",
                         disabled=not chosen_ids, use_container_width=True):
                res = bulk_update_order_status(chosen_ids, action, changed_by=current_username, role=current_role)
                out = []
                if res["updated"]:
                    out.append(("ok", f"{action}: {len(res['updated'])} order(s) updated — {', '.join(res['updated'][:12])}{' …' if len(res['updated']) > 12 else ''}"))
                for num, reason in res["skipped"]:
                    out.append(("warn", f"Skipped {num}: {reason}."))
                st.session_state["po_bulk_result_v29"] = out
                st.rerun()
            if chosen_ids:
                import zipfile
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                    for oid in chosen_ids[:50]:
                        hdr, lns = get_purchase_order_report(oid)
                        if hdr:
                            zf.writestr(f"Purchase_Order_{hdr.get('order_number', oid)}.pdf", purchase_order_to_pdf(hdr, lns))
                st.download_button(f"Download PDFs of selected orders (ZIP, max 50)", buffer.getvalue(),
                                   file_name=f"Purchase_Orders_{date.today():%Y%m%d}.zip", mime="application/zip",
                                   key="po_selected_zip_v29")
            po_export = view_orders[[c for c in ["order_number","customer_name","supplier_name","order_date","expected_delivery_date","status","line_count","total_units","pending_units","total_amount","total_tax","grand_total","created_by","approved_by","notes"] if c in view_orders.columns]].rename(columns={
                "order_number":"PO Number","customer_name":"Customer / Body Shop","supplier_name":"Supplier","order_date":"Order Date",
                "expected_delivery_date":"Expected Delivery","status":"Status","line_count":"Lines","total_units":"Units Ordered",
                "pending_units":"Units Pending","total_amount":"Taxable Value","total_tax":"GST","grand_total":"Total incl. GST",
                "created_by":"Created By","approved_by":"Approved By","notes":"Notes"})
            report_downloads(po_export, "purchase_orders_report", "Purchase Orders Report", "purchase_orders_export_v29")
            st.markdown("##### View / print one purchase order")
            po_pick = st.selectbox("Purchase order", view_orders["order_id"].tolist(), key="po_pdf_pick_v29",
                format_func=lambda x: (lambda r: f"{r['order_number']} — {r.get('supplier_name') or 'No supplier'} — {r['status']} — {int(r['line_count'])} line(s) — {money(r['grand_total'])}")(
                    view_orders.loc[view_orders.order_id.eq(x)].iloc[0]))
            po_hdr, po_lines = get_purchase_order_report(po_pick)
            if po_hdr:
                show = po_lines[[c for c in ["sku","product_name","supplier_name","hsn_code","requested_qty","quantity_ordered","quantity_received","unit_cost","taxable_value","tax_rate","tax_amount","line_total"] if c in po_lines.columns]].rename(columns={
                    "sku":"Part No.","product_name":"Product","supplier_name":"Supplier","hsn_code":"HSN","requested_qty":"Requested","quantity_ordered":"Ordered",
                    "quantity_received":"Received","unit_cost":"Unit Cost","taxable_value":"Taxable","tax_rate":"GST %","tax_amount":"GST","line_total":"Line Total"})
                st.dataframe(show, use_container_width=True, hide_index=True)
                st.download_button("Download Purchase Order PDF", purchase_order_to_pdf(po_hdr, po_lines),
                                   file_name=f"Purchase_Order_{po_hdr.get('order_number','PO')}.pdf", mime="application/pdf",
                                   key=f"po_pdf_download_v29_{po_pick}", use_container_width=True)

    # ------------------------------------------------------------------ Manual multi-line PO
    with tab_new:
        st.subheader("Create one purchase order with multiple products")
        st.caption("1) Choose the supplier. 2) Search and tick products, then add them to the PO lines — repeat with other searches as often as needed. 3) Review quantities and create the PO.")
        cart_key = f"manual_po_cart_v29_{cid}"
        cart: dict = st.session_state.setdefault(cart_key, {})
        if inv.empty or sup.empty:
            st.warning("Inventory and at least one active supplier are required to create a purchase order.")
        else:
            n1, n2 = st.columns([2, 1])
            new_sid = n1.selectbox("Supplier*", list(sup_names), format_func=lambda x: sup_names.get(x, x), key=f"manual_po_supplier_v29_{cid}")
            only_supplier = n2.checkbox("Only this supplier's products", value=True, key="manual_po_only_supplier_v29")
            search = st.text_input("Search products (part number, name or OEM number)", key="manual_po_search_v29")
            pool = inv[inv["supplier_id"].astype(str).eq(str(new_sid))] if only_supplier else inv
            opts = visible_product_options(pool, search, 300)
            if opts.empty:
                st.info("No products match. Clear the search or untick 'Only this supplier's products'.")
            else:
                pick = opts[[c for c in ["product_id","sku","product_name","supplier_name","on_hand","minimum_qty","maximum_qty","pack_size","min_order_qty","unit_cost","tax_rate"] if c in opts.columns]].copy()
                suggested = np.where(pd.to_numeric(pick["maximum_qty"], errors="coerce").fillna(0) > 0,
                                     np.maximum(pd.to_numeric(pick["maximum_qty"], errors="coerce").fillna(0) - pd.to_numeric(pick["on_hand"], errors="coerce").fillna(0), 1),
                                     1)
                pick.insert(0, "Add", pick["product_id"].isin(cart.keys()))
                pick.insert(1, "Qty", suggested.astype(float))
                pick.rename(columns={"sku":"Part No.","product_name":"Product","supplier_name":"Default supplier","on_hand":"On hand",
                                     "minimum_qty":"Min","maximum_qty":"Max","pack_size":"Pack size","min_order_qty":"MOQ",
                                     "unit_cost":"Unit cost","tax_rate":"GST %"}, inplace=True)
                st.caption(f"Showing {len(pick):,} product(s){' (first 300 — refine the search)' if len(pool) > 300 and not search else ''}. Ticked rows already in the PO are marked.")
                picked_rows = st.data_editor(pick, key=f"manual_po_pick_v29_{st.session_state.get('manual_po_pick_nonce', 0)}",
                                             use_container_width=True, hide_index=True,
                                             disabled=[c for c in pick.columns if c not in {"Add", "Qty"}],
                                             column_config={"product_id": None, "Add": st.column_config.CheckboxColumn("Add"),
                                                            "Qty": st.column_config.NumberColumn("Qty", min_value=0.0, step=1.0)})
                to_add = picked_rows[picked_rows["Add"].fillna(False).astype(bool) & ~picked_rows["product_id"].isin(cart.keys())]
                if st.button(f"Add {len(to_add)} ticked product(s) to PO lines", key="manual_po_add_v29", disabled=to_add.empty):
                    for _, r in to_add.iterrows():
                        cart[str(r["product_id"])] = float(r["Qty"] or 1)
                    st.session_state["manual_po_pick_nonce"] = st.session_state.get("manual_po_pick_nonce", 0) + 1
                    st.rerun()

            st.markdown(f"##### PO lines ({len(cart)})")
            if not cart:
                st.info("No lines yet. Tick products above and click **Add … to PO lines**.")
            else:
                lines_df = inv[inv["product_id"].astype(str).isin(cart.keys())][[c for c in ["product_id","sku","product_name","supplier_id","supplier_name","pack_size","min_order_qty","unit_cost","tax_rate"] if c in inv.columns]].copy()
                lines_df.insert(0, "Remove", False)
                lines_df["Qty"] = lines_df["product_id"].astype(str).map(cart).astype(float)
                lines_df.rename(columns={"sku":"Part No.","product_name":"Product","supplier_name":"Default supplier","pack_size":"Pack size",
                                         "min_order_qty":"MOQ","unit_cost":"Unit cost","tax_rate":"GST %"}, inplace=True)
                cart_edit = st.data_editor(lines_df, key=f"manual_po_cart_editor_v29_{st.session_state.get('manual_po_cart_nonce', 0)}",
                                           use_container_width=True, hide_index=True,
                                           disabled=[c for c in lines_df.columns if c not in {"Remove", "Qty"}],
                                           column_config={"product_id": None, "supplier_id": None,
                                                          "Remove": st.column_config.CheckboxColumn("Remove"),
                                                          "Qty": st.column_config.NumberColumn("Qty", min_value=0.0, step=1.0)})
                removed_any = False
                for _, r in cart_edit.iterrows():
                    if bool(r["Remove"]) or float(r["Qty"] or 0) <= 0:
                        cart.pop(str(r["product_id"]), None); removed_any = True
                    else:
                        cart[str(r["product_id"])] = float(r["Qty"])
                if removed_any:
                    st.session_state["manual_po_cart_nonce"] = st.session_state.get("manual_po_cart_nonce", 0) + 1
                    st.rerun()
                other_sup = cart_edit[~cart_edit["supplier_id"].astype(str).eq(str(new_sid)) & ~cart_edit["Remove"].astype(bool)]
                if not other_sup.empty:
                    st.warning(f"{len(other_sup)} line(s) have a different default supplier but will be ordered from {sup_names.get(new_sid, new_sid)} on this PO.")
                apply_round = st.checkbox("Round quantities up to pack size / MOQ", value=True, key="manual_po_round_v29")
                preview_lines, _ = preview_po_lines([{"customer_id": cid, "product_id": pid, "supplier_id": new_sid, "quantity": q}
                                                     for pid, q in cart.items()], None, apply_round)
                if not preview_lines.empty:
                    p1, p2, p3, p4 = st.columns(4)
                    p1.metric("Lines", f"{len(preview_lines):,}")
                    p2.metric("Taxable value", money(preview_lines["Taxable Value"].sum()))
                    p3.metric("GST", money(preview_lines["GST"].sum()))
                    p4.metric("Total incl. GST", money(preview_lines["Line Total"].sum()))
                    adjusted = preview_lines[preview_lines["Adjustment"].astype(bool)]
                    if not adjusted.empty:
                        st.info(f"{len(adjusted)} quantity(ies) will be rounded up:")
                        st.dataframe(adjusted[["Part Number","Product","Requested Qty","Pack Size","MOQ","Final Qty","Adjustment"]],
                                     use_container_width=True, hide_index=True)
                h1, h2, h3 = st.columns(3)
                exp = h1.date_input("Expected delivery date", value=date.today() + timedelta(days=7), key="manual_po_expected_v29")
                start_status = h2.selectbox("Initial status", ["Draft", "Pending Approval"], key="manual_po_status_v29")
                notes = h3.text_input("Order notes", key="manual_po_notes_v29")
                c1, c2 = st.columns(2)
                if c1.button(f"Create purchase order with {len(cart)} line(s)", type="primary", key="manual_po_create_v29",
                             use_container_width=True, disabled=not cart):
                    res = create_manual_purchase_order(cid, new_sid, [{"product_id": k, "quantity": v} for k, v in cart.items()],
                                                       exp.isoformat(), notes, start_status, created_by=current_username,
                                                       apply_pack_rounding=apply_round, require_supplier=True)
                    if res["ok"]:
                        st.session_state[cart_key] = {}
                        st.session_state["manual_po_cart_nonce"] = st.session_state.get("manual_po_cart_nonce", 0) + 1
                        st.session_state["manual_po_created_v29"] = (res["order_id"], res["message"])
                        st.rerun()
                    else:
                        st.error(res["message"])
                if c2.button("Clear all lines", key="manual_po_clear_v29", use_container_width=True):
                    st.session_state[cart_key] = {}
                    st.session_state["manual_po_cart_nonce"] = st.session_state.get("manual_po_cart_nonce", 0) + 1
                    st.rerun()
            created = st.session_state.get("manual_po_created_v29")
            if created:
                st.success(created[1])
                po_pdf_download_button(created[0], key=f"manual_po_pdf_v29_{created[0]}", label="Download the new purchase order PDF")

    # ------------------------------------------------------------------ Edit draft
    with tab_edit:
        st.subheader("Edit a draft purchase order")
        drafts = get_orders(cid, "Draft")
        if drafts.empty:
            st.info("There are no Draft orders. Orders awaiting approval can be sent back with **Return to Draft** on the Orders tab.")
        else:
            draft_id = st.selectbox("Draft PO", drafts["order_id"].tolist(), key="edit_draft_pick_v29",
                                    format_func=lambda x: (lambda r: f"{r['order_number']} — {r.get('supplier_name') or 'No supplier'} — {int(r['line_count'])} line(s)")(drafts.loc[drafts.order_id.eq(x)].iloc[0]))
            d_hdr, d_lines = get_purchase_order_report(draft_id)
            e1, e2 = st.columns(2)
            sup_ids = list(sup_names)
            cur_sid = str(d_hdr.get("supplier_id") or "")
            ed_sid = e1.selectbox("Supplier", [""] + sup_ids, index=([""] + sup_ids).index(cur_sid) if cur_sid in sup_ids else 0,
                                  format_func=lambda x: "Not assigned" if not x else sup_names.get(x, x), key=f"edit_draft_sup_v29_{draft_id}")
            try:
                cur_exp = date.fromisoformat(str(d_hdr.get("expected_delivery_date"))[:10])
            except Exception:
                cur_exp = date.today() + timedelta(days=7)
            ed_exp = e2.date_input("Expected delivery date", value=cur_exp, key=f"edit_draft_exp_v29_{draft_id}")
            ed_notes = st.text_input("Notes", value=str(d_hdr.get("notes") or ""), key=f"edit_draft_notes_v29_{draft_id}")
            ed = d_lines[["product_id","sku","product_name","supplier_name","pack_size","min_order_qty","unit_cost","tax_rate","quantity_ordered"]].copy()
            ed.insert(0, "Remove", False)
            ed.rename(columns={"sku":"Part No.","product_name":"Product","supplier_name":"Supplier","pack_size":"Pack size","min_order_qty":"MOQ",
                               "unit_cost":"Unit cost","tax_rate":"GST %","quantity_ordered":"Qty"}, inplace=True)
            ed_lines = st.data_editor(ed, key=f"edit_draft_lines_v29_{draft_id}", use_container_width=True, hide_index=True,
                                      disabled=[c for c in ed.columns if c not in {"Remove", "Qty"}],
                                      column_config={"product_id": None, "Remove": st.column_config.CheckboxColumn("Remove"),
                                                     "Qty": st.column_config.NumberColumn("Qty", min_value=0.0, step=1.0)})
            st.markdown("**Add more products to this draft**")
            add_search = st.text_input("Search products to add", key=f"edit_draft_search_v29_{draft_id}")
            add_pool = inv[~inv["product_id"].isin(d_lines["product_id"])]
            if ed_sid:
                only_sup = st.checkbox("Only this supplier's products", value=True, key=f"edit_draft_only_sup_v29_{draft_id}")
                if only_sup:
                    add_pool = add_pool[add_pool["supplier_id"].astype(str).eq(ed_sid)]
            add_opts = visible_product_options(add_pool, add_search, 300)
            add_ids = st.multiselect("Products to add", add_opts["product_id"].tolist(), key=f"edit_draft_add_v29_{draft_id}",
                                     format_func=lambda x: f"{add_opts.loc[add_opts.product_id.eq(x),'sku'].iloc[0]} — {add_opts.loc[add_opts.product_id.eq(x),'product_name'].iloc[0]}")
            add_qty = st.number_input("Quantity for each added product", min_value=1.0, value=1.0, step=1.0, key=f"edit_draft_add_qty_v29_{draft_id}")
            ed_round = st.checkbox("Round quantities up to pack size / MOQ", value=True, key=f"edit_draft_round_v29_{draft_id}")
            if st.button("Save draft changes", type="primary", key=f"edit_draft_save_v29_{draft_id}"):
                new_lines = [{"product_id": r["product_id"], "quantity": 0 if bool(r["Remove"]) else float(r["Qty"] or 0)}
                             for _, r in ed_lines.iterrows()]
                new_lines += [{"product_id": pid, "quantity": float(add_qty)} for pid in add_ids]
                ok, msg = save_draft_order_lines(draft_id, new_lines, changed_by=current_username, apply_pack_rounding=ed_round,
                                                 supplier_id=ed_sid or "", expected_delivery_date=ed_exp.isoformat(), notes=ed_notes)
                if ok:
                    st.session_state["edit_draft_msg_v29"] = msg
                    for k in [f"edit_draft_lines_v29_{draft_id}", f"edit_draft_add_v29_{draft_id}"]:
                        st.session_state.pop(k, None)
                    st.rerun()
                else:
                    st.error(msg)
            if st.session_state.get("edit_draft_msg_v29"):
                st.success(st.session_state.pop("edit_draft_msg_v29"))

    # ------------------------------------------------------------------ Receive
    with tab_receive:
        st.subheader("Receive delivered stock")
        recv_orders = get_orders(cid)
        recv_orders = recv_orders[recv_orders["status"].isin(["Ordered", "Partially Received"])] if not recv_orders.empty else recv_orders
        if recv_orders.empty:
            st.info("No approved (Ordered) purchase orders are waiting for delivery.")
        else:
            selected_order = st.selectbox("Purchase order", recv_orders["order_id"].tolist(), key="recv_order_v29",
                format_func=lambda x: f"{recv_orders.loc[recv_orders.order_id.eq(x),'order_number'].iloc[0]} — {recv_orders.loc[recv_orders.order_id.eq(x),'supplier_name'].iloc[0] or 'No supplier'} — {recv_orders.loc[recv_orders.order_id.eq(x),'status'].iloc[0]}")
            selected_order_row = recv_orders[recv_orders["order_id"].eq(selected_order)].iloc[0]
            lines = get_order_lines(selected_order)
            lines["outstanding"] = (lines["quantity_ordered"] - lines["quantity_received"]).clip(lower=0)
            st.dataframe(lines[["sku","product_name","supplier_name","quantity_ordered","quantity_received","outstanding"]].rename(columns={
                "sku":"Part No.","product_name":"Product","supplier_name":"Supplier","quantity_ordered":"Ordered","quantity_received":"Received","outstanding":"Outstanding"}),
                use_container_width=True, hide_index=True)
            r1, r2 = st.columns(2)
            with r1:
                with st.form("receive_order_form"):
                    open_lines = lines[lines["outstanding"] > 0]
                    line_pid = st.selectbox("Product line", open_lines["product_id"].tolist(),
                        format_func=lambda x: f"{open_lines.loc[open_lines.product_id.eq(x),'sku'].iloc[0]} — {open_lines.loc[open_lines.product_id.eq(x),'supplier_name'].iloc[0] or 'supplier not set'} — outstanding {float(open_lines.loc[open_lines.product_id.eq(x),'outstanding'].iloc[0]):g}")
                    remaining = float(open_lines.loc[open_lines.product_id.eq(line_pid), "outstanding"].iloc[0]) if line_pid else 0.0
                    receipt_qty = st.number_input("Quantity received", min_value=0.0, max_value=max(remaining, 0.0), value=remaining, step=1.0)
                    if st.form_submit_button("Record receipt for this line"):
                        ok, msg = receive_order_line(selected_order, line_pid, receipt_qty, created_by=current_username)
                        (st.success if ok else st.error)(msg)
                        if ok: st.rerun()
            with r2:
                st.write("Receive every outstanding line in full (e.g. complete delivery).")
                if st.button("Receive all outstanding lines", key="recv_all_v29", use_container_width=True):
                    results = [receive_order_line(selected_order, r["product_id"], float(r["outstanding"]), created_by=current_username)
                               for _, r in lines[lines["outstanding"] > 0].iterrows()]
                    failures = [m for ok, m in results if not ok]
                    if failures:
                        for m in failures: st.error(m)
                    else:
                        st.session_state["recv_msg_v29"] = f"Received {len(results)} line(s) in full; on-hand stock updated."
                        st.rerun()
            if st.session_state.get("recv_msg_v29"):
                st.success(st.session_state.pop("recv_msg_v29"))

# ---------------------------------------------------------------------------
# Product Usage
# ---------------------------------------------------------------------------
elif page == "Product Usage":
    usage_tab = st.container()
    with usage_tab:
        st.title("Repair Orders")
        cid = customer_scope(require_one=True)
        inv = get_inventory(cid)
        st.caption("Record product usage against a vehicle repair order. Successful usage deducts inventory and creates an audit transaction.")
        usage_search = st.text_input("Search product by code or description", key="usage_product_search")
        opts = visible_product_options(inv, usage_search, 500)
        if len(inv) > 500 and not usage_search: st.caption("Showing the first 500 inventory products. Search for a part code or description to locate other products.")
        st.subheader("Create repair invoice — multi-product stock deduction")
        st.caption("When the repair invoice is created, all selected product quantities are deducted together. If any line has insufficient available stock, the invoice is not posted.")
        if opts.empty:
            st.info("No products are available for this customer.")
        else:
            invoice_lines = opts[["product_id","sku","product_name","on_hand","reserved","unit_cost"]].copy()
            invoice_lines.insert(0, "Use", False)
            invoice_lines["Invoice Qty"] = 1.0
            invoice_lines.rename(columns={"sku":"Product Code","product_name":"Product","on_hand":"On Hand",
                                          "reserved":"Reserved","unit_cost":"Unit Cost"}, inplace=True)
            invoice_edited = st.data_editor(
                invoice_lines, key="repair_invoice_lines_editor", use_container_width=True, hide_index=True,
                disabled=["product_id","Product Code","Product","On Hand","Reserved","Unit Cost"],
                column_config={"Use":st.column_config.CheckboxColumn("Add to invoice"),
                               "Invoice Qty":st.column_config.NumberColumn("Qty used",min_value=0.0,step=1.0)}
            )
            i1,i2 = st.columns(2)
            invoice_number = i1.text_input("Invoice number*", key="repair_invoice_number")
            invoice_ro = i2.text_input("Repair order / job card*", key="repair_invoice_ro")
            i1,i2 = st.columns(2)
            invoice_vehicle = i1.text_input("Vehicle registration / reference", key="repair_invoice_vehicle")
            invoice_technician = i2.text_input("Technician name / ID", value=current_user.get("full_name",current_username), key="repair_invoice_technician")
            i1,i2 = st.columns(2)
            invoice_date = i1.date_input("Invoice date", value=date.today(), key="repair_invoice_date")
            invoice_claim = i2.text_input("Insurance claim reference", key="repair_invoice_claim")
            invoice_claim_status = st.selectbox("Insurance claim status", ["Not Required","Pending","Prepared","Submitted","Approved","Rejected"], key="repair_invoice_claim_status")
            invoice_notes = st.text_input("Invoice notes", key="repair_invoice_notes")
            st.markdown("**GST / billing**")
            shop_row = customers[customers["customer_id"].eq(cid)]
            shop_state = str(shop_row["state"].iloc[0]) if not shop_row.empty and pd.notna(shop_row["state"].iloc[0]) else ""
            g1, g2, g3, g4 = st.columns(4)
            invoice_apply_tax = g1.checkbox("Charge GST", value=True, key="repair_invoice_apply_tax",
                                            help="Uses each product's GST rate from the Product Catalogue.")
            invoice_pos = g2.text_input("Place of supply (state)", value=shop_state, key="repair_invoice_pos",
                                        help="Same state as the body shop → CGST + SGST; different state → IGST.")
            invoice_bill_to = g3.text_input("Bill to (owner / insurer)", key="repair_invoice_bill_to")
            invoice_bill_gstin = g4.text_input("Bill-to GSTIN (optional)", max_chars=15, key="repair_invoice_bill_gstin")
            if invoice_apply_tax:
                sel_prev = invoice_edited[invoice_edited["Use"].astype(bool) & pd.to_numeric(invoice_edited["Invoice Qty"], errors="coerce").fillna(0).gt(0)]
                if not sel_prev.empty and "product_id" in sel_prev.columns:
                    prev = inv.set_index("product_id").loc[sel_prev["product_id"]]
                    price = pd.to_numeric(prev["selling_price"], errors="coerce").fillna(0).values
                    rate = pd.to_numeric(prev["tax_rate"], errors="coerce").fillna(18).values
                    qty = pd.to_numeric(sel_prev["Invoice Qty"], errors="coerce").fillna(0).values
                    taxable_prev = float((price * qty).sum()); gst_prev = float((price * qty * rate / 100).sum())
                    st.caption(f"Estimated: taxable {money(taxable_prev)} + GST {money(gst_prev)} = {money(taxable_prev + gst_prev)}")
            invoice_allow_negative = st.checkbox("Allow exceptional negative-stock invoice (Admin override)", key="invoice_negative_override") if current_role == "Admin" else False
            if st.button("Create invoice and deduct selected products", type="primary", key="post_repair_invoice"):
                selected_invoice_lines = invoice_edited[
                    invoice_edited["Use"].astype(bool) &
                    pd.to_numeric(invoice_edited["Invoice Qty"],errors="coerce").fillna(0).gt(0)
                ]
                invoice_payload_lines = [{"product_id":r["product_id"],"quantity":float(r["Invoice Qty"])}
                                         for _,r in selected_invoice_lines.iterrows()]
                ok,msg=create_repair_invoice({
                    "customer_id":cid,"invoice_number":invoice_number,"repair_order":invoice_ro,
                    "vehicle_ref":invoice_vehicle,"technician":invoice_technician,
                    "invoice_date":invoice_date.isoformat(),"insurance_claim_ref":invoice_claim,
                    "claim_status":invoice_claim_status,"notes":invoice_notes,"created_by":current_username,
                    "apply_tax":invoice_apply_tax,"place_of_supply":invoice_pos,"bill_to_name":invoice_bill_to,
                    "bill_to_gstin":invoice_bill_gstin
                },invoice_payload_lines,invoice_allow_negative)
                (st.success if ok else st.error)(msg)
                if ok:
                    get_history.clear()
                    st.session_state.pop("repair_invoice_lines_editor",None)
                    st.rerun()
        st.divider()
        st.subheader("Quick single-product usage (without invoice posting)")
        with st.form("usage_form", clear_on_submit=True):
            if opts.empty:
                st.warning("No products are available for this customer.")
                chosen_pid = ""
            else:
                chosen_pid = st.selectbox("Product", opts["product_id"].tolist(), format_func=lambda x: f"{opts.loc[opts.product_id.eq(x),'sku'].iloc[0]} — {opts.loc[opts.product_id.eq(x),'product_name'].iloc[0]} (on hand {float(opts.loc[opts.product_id.eq(x),'on_hand'].iloc[0]):g})")
            c1,c2 = st.columns(2)
            vehicle = c1.text_input("Vehicle registration / reference")
            ro = c2.text_input("Repair order / job card number*")
            c1,c2 = st.columns(2)
            technician = c1.text_input("Technician name / ID")
            qty = c2.number_input("Quantity used", min_value=0.0, value=1.0, step=1.0)
            c1,c2 = st.columns(2)
            usage_date = c1.date_input("Usage date", value=date.today())
            claim_ref = c2.text_input("Insurance invoice / claim reference")
            claim_status = st.selectbox("Claim status", ["Not Required","Pending","Prepared","Submitted","Approved","Rejected"])
            allow_negative = st.checkbox("Allow exceptional negative-stock transaction (administrator override)") if current_role == "Admin" else False
            notes = st.text_input("Notes")
            submit_usage = st.form_submit_button("Record product usage")
            if submit_usage:
                if not chosen_pid: st.error("Select a product.")
                elif not ro.strip(): st.error("Repair order / job card number is required.")
                else:
                    ok,msg=record_usage({"customer_id":cid,"product_id":chosen_pid,"vehicle_ref":vehicle,"repair_order":ro.strip(),
                                        "technician":technician,"quantity_used":qty,"usage_date":usage_date.isoformat(),
                                        "insurance_claim_ref":claim_ref,"claim_status":claim_status,"notes":notes,
                                        "created_by":current_username}, allow_negative)
                    (st.success if ok else st.error)(msg)
                    if ok:
                        get_history.clear()
                        latest = get_inventory(cid)
                        latest_row = latest[latest["product_id"].eq(chosen_pid)]
                        if not latest_row.empty:
                            st.info(f"Updated on-hand quantity: {float(latest_row.iloc[0]['on_hand']):g}")
                        st.rerun()
        st.divider(); st.subheader("Usage history")
        start = st.date_input("From date", value=date.today()-timedelta(days=30), key="usage_start")
        end = st.date_input("To date", value=date.today(), key="usage_end")
        usage = get_usage_transactions(cid, start.isoformat(), end.isoformat())
        if usage.empty:
            st.info("No product-usage records exist in this period yet.")
        else:
            st.dataframe(usage, use_container_width=True, hide_index=True)
            st.metric("Total usage value", money(pd.to_numeric(usage["total_value"], errors="coerce").fillna(0).sum()))
            report_downloads(usage, "product_usage_report", "Product Usage Report", "usage_report_export_v26",
                             f"Usage transactions from {start.isoformat()} to {end.isoformat()}")
        st.divider(); st.subheader("Repair invoice history")
        invoices = get_repair_invoices(cid)
        if invoices.empty:
            st.info("No repair invoices have been posted in this body shop yet.")
        else:
            invoices["grand_total"] = pd.to_numeric(invoices.get("grand_total"), errors="coerce").fillna(pd.to_numeric(invoices["total_value"], errors="coerce"))
            invoices["tax_total"] = pd.to_numeric(invoices.get("tax_total"), errors="coerce").fillna(0)
            invoice_summary = invoices[["invoice_number","invoice_date","customer_name","repair_order","technician","total_value","tax_total","grand_total","created_by"]].rename(
                columns={"total_value":"taxable_value"}).copy()
            st.dataframe(invoice_summary, use_container_width=True, hide_index=True)
            report_downloads(invoice_summary, "repair_invoice_history", "Repair Invoice History", "invoice_history_export_v26")
            invoice_to_view=st.selectbox("Select an invoice to view, print or export",invoices["invoice_id"].tolist(),
                format_func=lambda x: invoices.loc[invoices.invoice_id.eq(x),"invoice_number"].iloc[0],key="invoice_history_select")
            invoice_header, invoice_lines = get_repair_invoice_report(invoice_to_view)
            if invoice_header:
                h1,h2,h3 = st.columns(3)
                h1.metric("Invoice", invoice_header.get("invoice_number", "—"))
                h2.metric("Repair Order / Job Card", invoice_header.get("repair_order", "—"))
                _gt = invoice_header.get("grand_total")
                h3.metric("Invoice total (incl. GST)", money(_gt if _gt is not None else invoice_header.get("total_value", 0)))
                st.write(f"**Customer / Body Shop:** {invoice_header.get('customer_name','—')} · **Date:** {invoice_header.get('invoice_date','—')}")
                st.write(f"**Vehicle:** {invoice_header.get('vehicle_ref') or '—'} · **Technician:** {invoice_header.get('technician') or '—'}")
                st.write(f"**Insurance Claim:** {invoice_header.get('insurance_claim_ref') or '—'} · **Claim Status:** {invoice_header.get('claim_status') or '—'}")
                st.caption("Supplier shown against each product is the default supplier configured in the product master.")
                detail_cols = [c for c in ["sku","product_name","hsn_code","supplier_name","quantity_used","selling_price","total_value","tax_rate","tax_amount","oem_number"] if c in invoice_lines.columns]
                invoice_display = invoice_lines[detail_cols].rename(columns={"sku":"Product Code","product_name":"Product",
                    "supplier_name":"Supplier","quantity_used":"Qty Used","selling_price":"Unit Selling Price",
                    "total_value":"Taxable","tax_rate":"GST %","tax_amount":"GST","hsn_code":"HSN","oem_number":"OEM Number"})
                st.dataframe(invoice_display, use_container_width=True, hide_index=True)
                p1,p2 = st.columns(2)
                with p1:
                    st.download_button("Print / Download Invoice PDF", repair_invoice_to_pdf(invoice_header, invoice_lines),
                        file_name=f"Repair_Invoice_{invoice_header.get('invoice_number','record')}.pdf",
                        mime="application/pdf", key="repair_invoice_pdf_v28", use_container_width=True)
                excel_invoice = invoice_lines.copy()
                for key, value in invoice_header.items():
                    excel_invoice.insert(0, f"Invoice {key}", value)
                with p2:
                    st.download_button("Download Invoice Excel", dataframe_to_excel(excel_invoice, "Invoice Details"),
                        file_name=f"Repair_Invoice_{invoice_header.get('invoice_number','record')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key="repair_invoice_excel_v26", use_container_width=True)

elif page == "Products Below Minimum":
    st.title("Products Below Minimum")
    # st.caption("Select multiple products and create ONE multi-line draft PO for the selected body shop. Supplier differences do not split the PO: the supplier is shown on each item line. If viewing All customers, products are consolidated separately by body shop so delivery destinations are not mixed.")
    cid_low = customer_scope()
    low_inv = get_inventory(cid_low)
    if low_inv.empty:
        st.info("No inventory records are available for the selected body shop.")
    else:
        for col in ["on_hand", "reserved", "minimum_qty", "maximum_qty", "unit_cost"]:
            low_inv[col] = pd.to_numeric(low_inv[col], errors="coerce").fillna(0)
        low_inv["available_qty"] = low_inv["on_hand"] - low_inv["reserved"]
        low = low_inv[low_inv["on_hand"] < low_inv["minimum_qty"]].copy().reset_index(drop=True)
        low["suggested_order_qty"] = np.where(
            low["maximum_qty"] > 0,
            np.maximum(low["maximum_qty"] - low["on_hand"], 0),
            np.maximum(low["minimum_qty"] - low["on_hand"], 0),
        )
        m1,m2,m3 = st.columns(3)
        m1.metric("Products below minimum", f"{len(low):,}")
        m2.metric("Total available units", intfmt(low["available_qty"].sum()) if not low.empty else "0")
        m3.metric("Products out of stock", f"{int(low['available_qty'].le(0).sum()):,}" if not low.empty else "0")
        if low.empty:
            st.success("No products are currently below their minimum on-hand quantity.")
        else:
            st.markdown("#### Select products to include in a purchase order")
            st.caption("Tick Add to PO for individual products, or use Select all below-minimum products. Review/edit Order Qty before creating orders.")
            auto_select_all = st.checkbox("Select all below-minimum products", value=False, key="below_min_select_all")
            sup_df = get_suppliers()
            supplier_lookup = dict(zip(sup_df["supplier_id"], sup_df["supplier_name"])) if not sup_df.empty else {}
            table = low[["customer_id","customer_name","product_id","sku","product_name","category","on_hand","reserved","available_qty","minimum_qty","maximum_qty","suggested_order_qty","pack_size","min_order_qty","supplier_id","supplier_name","unit_cost"]].copy()
            table.insert(0, "Add to PO", bool(auto_select_all))
            table.rename(columns={"customer_id":"Customer ID", "customer_name":"Customer / Body Shop",
                                  "product_id":"Product ID", "sku":"Product Code", "product_name":"Product",
                                  "category":"Category", "on_hand":"On Hand", "reserved":"Reserved",
                                  "available_qty":"Available Qty", "minimum_qty":"Minimum Qty",
                                  "maximum_qty":"Maximum Qty", "suggested_order_qty":"Order Qty",
                                  "pack_size":"Pack Size", "min_order_qty":"MOQ",
                                  "supplier_id":"Supplier ID", "supplier_name":"Default Supplier", "unit_cost":"Unit Cost"}, inplace=True)
            editor_key = f"below_min_single_table_{int(auto_select_all)}"
            edited = st.data_editor(
                table, key=editor_key, use_container_width=True, hide_index=True,
                disabled=["Customer ID","Customer / Body Shop","Product ID","Product Code","Product","Category",
                          "On Hand","Reserved","Available Qty","Minimum Qty","Maximum Qty","Pack Size","MOQ","Default Supplier","Unit Cost"],
                column_config={
                    "Add to PO": st.column_config.CheckboxColumn("Add to PO", help="Tick to include this product in a draft purchase order."),
                    "Order Qty": st.column_config.NumberColumn("Order Qty", min_value=0, step=1, help="Suggested quantity can be changed before creating the order."),
                    "Customer ID": None, "Product ID": None, "Supplier ID": None,
                },
            )
            render_grouped_po_builder(edited, "below_min_po_v28", "Products Below Minimum", "Created from Products Below Minimum")
            export_low = low.rename(columns={"customer_name":"Customer / Body Shop", "sku":"Product Code", "product_name":"Product",
                                             "on_hand":"On Hand", "reserved":"Reserved", "available_qty":"Available Qty",
                                             "minimum_qty":"Minimum Qty", "maximum_qty":"Maximum Qty",
                                             "suggested_order_qty":"Suggested Order Qty", "supplier_name":"Default Supplier",
                                             "unit_cost":"Unit Cost"})
            report_downloads(export_low, "products_below_minimum", "Products Below Minimum", "below_min_export_v26")

# ---------------------------------------------------------------------------
# Inventory Reports
# ---------------------------------------------------------------------------
elif page == "Inventory Reports":
    st.title("Inventory Reports")
    cid = customer_scope(require_one=True)
    inv = get_inventory(cid)
    rec = get_recommendation_frame(cid)
    c1,c2 = st.columns(2)
    as_of = c1.date_input("Inventory position as of", value=date.today())
    start = c2.date_input("Transaction report from", value=date.today()-timedelta(days=30))
    hist_inv = historical_inventory_as_of(cid, as_of.isoformat())
    if not hist_inv.empty:
        oldest = get_transactions(cid)
        if not oldest.empty and as_of.isoformat() < oldest["transaction_date"].min():
            st.warning("Transaction tracking starts at the initial database snapshot/import date. Earlier historical quantities cannot be reconstructed from this prototype.")
        hist_inv["stock_status"] = np.where(hist_inv["quantity_as_of"] < hist_inv["minimum_qty"], "Low Stock",
                                     np.where((hist_inv["maximum_qty"] > 0) & (hist_inv["quantity_as_of"] > hist_inv["maximum_qty"]), "Potential Excess", "Within Threshold"))
        c1,c2,c3 = st.columns(3)
        c1.metric("Products", f"{hist_inv['product_id'].nunique():,}")
        c2.metric("Quantity as of date", intfmt(hist_inv["quantity_as_of"].sum()))
        c3.metric("Inventory value", money(hist_inv["inventory_value"].sum()))
        show = hist_inv.sort_values("inventory_value", ascending=False)
        st.dataframe(show[["sku","product_name","category","quantity_as_of","minimum_qty","maximum_qty","stock_status","unit_cost","inventory_value","transaction_count"]].head(2000),
                     use_container_width=True, hide_index=True)
        report_downloads(show, "inventory_snapshot_as_of", "Inventory Snapshot", "inventory_snapshot_export_v26",
                         f"Inventory position as of {as_of.isoformat()}")
    st.divider(); st.subheader("Inventory transaction history")
    txn = get_transactions(cid, start_date=start.isoformat(), end_date=as_of.isoformat())
    if txn.empty: st.info("No transactions are recorded in the selected date range.")
    else:
        st.dataframe(txn, use_container_width=True, hide_index=True)
        report_downloads(txn, "inventory_transactions", "Inventory Transaction History", "inventory_transactions_export_v26",
                         f"Transactions from {start.isoformat()} to {as_of.isoformat()}")
    st.divider(); st.subheader("Product risk summary")
    if not rec.empty:
        status_counts = rec["risk_status"].value_counts().rename_axis("Risk status").reset_index(name="Products")
        fig=px.bar(status_counts,x="Risk status",y="Products",text="Products",title="Inventory rules summary")
        st.plotly_chart(fig,use_container_width=True)
        report_downloads(rec, "inventory_risk_summary", "Inventory Risk and Recommendation Summary", "inventory_risk_export_v26")

# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
elif page == "Notifications":
    st.title("Alerts and Notifications")
    cid = customer_scope()
    rec = get_recommendation_frame(cid)
    orders = get_orders(cid)
    alerts = []
    if not rec.empty:
        for r in rec[rec["priority"].isin(["High","Medium"])].itertuples():
            alerts.append({"Priority": r.priority, "Type": r.risk_status, "Customer": r.customer_name, "Product": r.sku,
                           "Message": r.explanation, "Recommended action": r.recommended_action})
    if not orders.empty:
        today = date.today().isoformat()
        late = orders[(orders["expected_delivery_date"].fillna("") < today) & orders["status"].isin(["Ordered","Partially Received"]) ]
        for r in late.itertuples():
            alerts.append({"Priority":"Medium","Type":"Overdue order","Customer":r.customer_name,"Product":r.order_number,
                           "Message":f"Expected delivery date {r.expected_delivery_date} has passed and the order is still {r.status}.","Recommended action":"Follow up with supplier"})
    if alerts:
        adf = pd.DataFrame(alerts)
        order_map={"High":0,"Medium":1,"Low":2}
        adf["_sort"]=adf["Priority"].map(order_map).fillna(3); adf=adf.sort_values("_sort").drop(columns="_sort")
        st.dataframe(adf, use_container_width=True, hide_index=True)
        st.download_button("Download alerts CSV", adf.to_csv(index=False).encode("utf-8-sig"), "inventory_alerts.csv", "text/csv")
    else:
        st.success("No rule-generated high or medium priority alerts for the selected customer scope.")
    st.caption("Alerts are calculated from the current inventory and order data. The prototype does not send email or SMS notifications.")

# ---------------------------------------------------------------------------
# Data Management — clean, preview, then import multi-customer Excel data
# ---------------------------------------------------------------------------
elif page == "Data Management":
    st.title("Data Management and Data Connections")
    st.caption("Import validated Excel data or connect to an authorized customer database containing multiple body shops.")
    with st.expander("Excel workbook template — required sheets and columns", expanded=False):
        st.markdown("""**Required worksheets**
- `Customer_BodyShops`: `CustomerID`, `CustomerName`, `BodyShopID`, `BodyShopName`
- `Suppliers`: `SupplierID`, `SupplierName`
- `Products`: `ProductID`, `SKU_PartNumber`, `ProductName`, `DefaultSupplierID`, `UnitCost`
- `Inventory`: `CustomerID`, `BodyShopID`, `ProductID`, `OnHandQty`, `MinimumQty`, `MaximumQty`

**Optional worksheets**
- `Demand_History`: transaction ID, date, customer/body shop, product and quantity
- `Purchase_Orders`: purchase-order ID, customer/body shop and supplier
- `PO_Lines`: purchase-order ID, line number, product and ordered quantity

Use unique IDs and ensure every shop, product and supplier reference exists in its matching master sheet. One inventory row is allowed per body shop + product combination.""")
        if RELATIONAL_SAMPLE_PATH.exists():
            st.download_button("Download sample Excel workbook", RELATIONAL_SAMPLE_PATH.read_bytes(),
                               file_name="InventraAI_Relational_Excel_Sample.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               key="download_relational_template_v32")
    with st.expander("Import the relational sample workbook (customers, products, inventory, demand and procurement)", expanded=True):
        st.info("The bundled workbook is synthetic demonstration data. Its 120,000 demand rows are monthly aggregate consumption observations, not real customer invoices. The import preserves current inventory as a snapshot and does not replay historical usage against on-hand quantities.")
        clean_c1, clean_c2 = st.columns(2)
        relational_numeric_strategy = clean_c1.selectbox("Fill missing numeric values using", ["median", "mean", "mode", "leave"], index=0, key="relational_numeric_clean_v27",
            help="Applied to missing optional numeric fields across the imported worksheets. IDs, foreign keys and dates are never invented.")
        relational_categorical_strategy = clean_c2.selectbox("Fill missing category fields using", ["mode", "leave"], index=0, key="relational_category_clean_v27")
        zero_on_hand_as_missing = st.checkbox("Treat zero On-Hand Qty as missing and replace it using the selected numeric method", value=False, key="relational_zero_onhand_v27",
            help="Keep this off when zero means the product is genuinely out of stock. Turn it on only if the source system uses zero to mean missing/unreported stock.")
        st.caption("Null/blank values are normalized across all imported sheets. Optional numeric/category fields can be imputed; missing IDs, relationships, dates and transaction references are retained as data-quality issues rather than guessed.")
        if RELATIONAL_SAMPLE_PATH.exists():
            sample_profile = inspect_relational_workbook(RELATIONAL_SAMPLE_PATH)
            a,b,c,d = st.columns(4)
            a.metric("Customers / body shops",f"{sample_profile['customers']:,}")
            b.metric("Products",f"{sample_profile['products']:,}")
            c.metric("Historical demand rows",f"{sample_profile['demand_history']:,}")
            d.metric("Purchase orders",f"{sample_profile['purchase_orders']:,}")
            st.caption(f"Demand history: {sample_profile['demand_start']} to {sample_profile['demand_end']}. The source workbook identifies all records as synthetic.")
            if st.button("Import bundled relational dataset",type="primary",key="import_bundled_relational"):
                with st.spinner("Importing relational master data, stock snapshot, historical demand and purchase orders…"):
                    try:
                        result=import_relational_workbook(RELATIONAL_SAMPLE_PATH,imported_by=current_username,
                            numeric_strategy=relational_numeric_strategy, categorical_strategy=relational_categorical_strategy,
                            zero_on_hand_as_missing=zero_on_hand_as_missing)
                        st.session_state["last_relational_import"]=result
                        st.success(f"Relational dataset imported. {result.get('distinct_customers',0):,} body shops, {result.get('distinct_products',0):,} products, {result.get('distinct_inventory_records',0):,} stock balances, {result.get('demand_rows_inserted',0):,} historical demand rows and {result.get('purchase_orders_imported',0):,} purchase orders added.")
                        st.cache_data.clear()
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Relational dataset import failed: {exc}")
        last_relational = st.session_state.get("last_relational_import")
        if last_relational and last_relational.get("cleaning_report"):
            with st.expander("View relational data-cleaning summary"):
                st.json(last_relational["cleaning_report"])
        uploaded_relational = st.file_uploader("Upload a relational Excel workbook",type=["xlsx"],key="relational_workbook_upload",
                                                help="Use separate sheets for customers/body shops, suppliers, products and shop-wise inventory. Optional demand and PO sheets are supported.")
        if uploaded_relational is not None:
            upload_path=ROOT/"outputs"/"uploaded_relational_workbook.xlsx"
            upload_path.parent.mkdir(parents=True,exist_ok=True)
            upload_path.write_bytes(uploaded_relational.getvalue())
            try:
                upload_profile = inspect_relational_workbook(upload_path)
                st.success("Workbook validation passed. Review the records below before importing.")
                p1,p2,p3,p4 = st.columns(4)
                p1.metric("Body shops",f"{upload_profile['body_shops']:,}")
                p2.metric("Products",f"{upload_profile['products']:,}")
                p3.metric("Suppliers",f"{upload_profile['suppliers']:,}")
                p4.metric("Shop stock rows",f"{upload_profile['inventory']:,}")
                st.caption(f"Also found {upload_profile['demand_history']:,} demand-history rows and {upload_profile['purchase_orders']:,} purchase orders.")
                with st.expander("Preview uploaded master data",expanded=True):
                    preview_xls = pd.ExcelFile(upload_path)
                    for sheet_name in ["Customer_BodyShops","Suppliers","Products","Inventory"]:
                        preview_sheet = pd.read_excel(upload_path,sheet_name=sheet_name,nrows=8)
                        st.markdown(f"**{sheet_name}**")
                        st.dataframe(preview_sheet,use_container_width=True,hide_index=True)
                if st.button("Confirm and import validated workbook",type="primary",key="confirm_import_uploaded_relational"):
                    result=import_relational_workbook(upload_path,imported_by=current_username,
                        numeric_strategy=relational_numeric_strategy, categorical_strategy=relational_categorical_strategy,
                        zero_on_hand_as_missing=zero_on_hand_as_missing)
                    st.session_state["last_relational_import"]=result
                    st.success("Uploaded relational workbook imported successfully.")
                    st.cache_data.clear()
                    st.rerun()
            except Exception as exc:
                st.error(f"Workbook validation failed. No records were imported: {exc}")
    if current_role == "Admin":
        with st.expander("Connect to customer database", expanded=False):
            st.info("Use a dedicated read-only database account. Credentials are used for this session only and are not saved in the project database. Query results are imported into this application's inventory database after preview and validation.")
            db_type = st.selectbox("Database type", ["SQL Server", "PostgreSQL", "MySQL", "SQLite"], key="ext_db_type")
            if db_type == "SQLite":
                db_path = st.text_input("SQLite database file path", placeholder=r"C:\data\customer_inventory.db", key="ext_db_path")
                db_host, db_port, db_name, db_user, db_password = "", "", db_path, "", ""
            else:
                d1,d2 = st.columns(2)
                db_host = d1.text_input("Database host / server", key="ext_db_host")
                db_port = d2.text_input("Port (optional)", key="ext_db_port")
                db_name = st.text_input("Database name", key="ext_db_name")
                d1,d2 = st.columns(2)
                db_user = d1.text_input("Database username", key="ext_db_user")
                db_password = d2.text_input("Database password", type="password", key="ext_db_password")
                if db_type == "SQL Server":
                    db_driver = st.selectbox("ODBC driver", ["ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server"], key="ext_db_driver")
                else:
                    db_driver = ""
            default_query = """SELECT
      CustomerName AS NAME, CustomerNo AS CustomerNo,
      Address AS ADDRESS1, City AS city, Country AS COUNTRY, PostalCode AS ZIPCODE,
      PartNumber AS PART_NO, SupplierName AS Supplier, ProductDescription AS TEXT_VALUE,
      MinimumQty AS MinimumQty, MaximumQty AS MaximumQTY, UnitCost AS productCost,
      OnHandQty AS ProductOnhandQTYInventory, MarkupPercent AS ProductMarkup
    FROM dbo.CustomerBodyShopInventory"""
            db_query = st.text_area("Read-only SQL query (alias columns to the expected names)", value=default_query, height=190, key="ext_db_query")
            st.caption("Required query output: NAME, PART_NO, ProductOnhandQTYInventory. For multiple body shops under one parent customer, alias the unique body-shop name/ID as NAME and CustomerNo (for example BodyShopName AS NAME, BodyShopID AS CustomerNo). Replace the sample table and column names with your customer's actual schema.")
            if st.button("Test connection and preview database data", type="primary", key="test_external_db"):
                try:
                    if db_type == "SQLite":
                        url = build_database_url(db_type, database=db_name)
                    else:
                        url = build_database_url(db_type, host=db_host, port=db_port, database=db_name, username=db_user, password=db_password, driver=locals().get("db_driver", ""))
                    preview_df = run_readonly_query(url, db_query, max_rows=100000)
                    if preview_df.empty:
                        st.warning("The query ran successfully but returned no rows.")
                    else:
                        st.session_state["external_db_preview"] = {"data":preview_df, "query":db_query, "source_type":db_type}
                        st.success(f"Connection successful. Retrieved {len(preview_df):,} row(s). Review the preview below.")
                except Exception as exc:
                    st.error(f"Database connection/query failed: {exc}")
            db_preview = st.session_state.get("external_db_preview")
            if db_preview:
                st.write(f"**Preview from {db_preview['source_type']}** · {len(db_preview['data']):,} rows")
                st.dataframe(db_preview["data"].head(100), use_container_width=True, hide_index=True)
                st.caption("Only the query result is imported. The source database is not modified. Make sure the SQL aliases map to the actual business fields before import.")
                if st.button("Clean, validate and import database query result", key="import_external_db_data"):
                    try:
                        ext_clean, ext_quality = clean_excel_data(db_preview["data"])
                        ext_normalized = normalize_source_excel(ext_clean, already_cleaned=True)
                        ext_normalized["source_name"] = f"{db_preview['source_type']} customer database"
                        ext_normalized["raw_rows"] = len(db_preview["data"])
                        ext_normalized["cleaned_rows"] = len(ext_clean)
                        ext_normalized["cleaning_report"] = ext_quality
                        summary = import_normalized_dataset(ext_normalized, imported_by=current_username)
                        st.session_state["last_import_summary"] = summary
                        st.session_state.pop("external_db_preview", None)
                        st.success(f"Database inventory imported successfully: {summary.get('customer_count',0)} customer(s), {summary.get('distinct_products',0)} product(s).")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not clean/import database query results. Check required aliases and source columns: {exc}")
    st.divider()
    st.subheader("Excel / CSV file import")
    st.write("Import a workbook containing multiple customers and their respective product inventory. Data is cleaned and previewed before any database records are changed.")
    st.warning("Mean/median/mode imputation is suitable for selected descriptive or policy fields, but missing physical on-hand stock is not safely inferred from unrelated products. The default is to set missing on-hand values to zero and retain a data-quality note.")
    source_mode = st.radio("Excel source", ["Upload workbook", "Use bundled DATA.xlsx"], horizontal=True)
    raw_df = None
    source_name = "Uploaded workbook.xlsx"
    source_signature = None
    if source_mode == "Upload workbook":
        uploaded = st.file_uploader("Select Excel workbook (.xlsx) or CSV file", type=["xlsx", "csv"], key="excel_inventory_upload")
        if uploaded is not None:
            source_name = uploaded.name
            try:
                upload_bytes = uploaded.getvalue()
                source_signature = hashlib.sha256(upload_bytes).hexdigest()
                raw_df = pd.read_csv(io.BytesIO(upload_bytes), dtype=str) if source_name.lower().endswith(".csv") else load_raw_excel(upload_bytes)
            except Exception as exc:
                st.error(f"Could not read workbook: {exc}")
    else:
        if SOURCE_XLSX_PATH.exists():
            source_name = SOURCE_XLSX_PATH.name
            st.caption(f"Bundled workbook: `{SOURCE_XLSX_PATH.relative_to(ROOT)}` · {SOURCE_XLSX_PATH.stat().st_size/1024/1024:.2f} MB")
            if st.button("Load bundled workbook for cleaning", key="load_bundled_excel"):
                try:
                    st.session_state["excel_raw_bytes"] = SOURCE_XLSX_PATH.read_bytes()
                    st.session_state["excel_source_name"] = SOURCE_XLSX_PATH.name
                except Exception as exc:
                    st.error(f"Could not load bundled workbook: {exc}")
            if st.session_state.get("excel_raw_bytes"):
                source_name = st.session_state.get("excel_source_name", source_name)
                try:
                    source_signature = hashlib.sha256(st.session_state["excel_raw_bytes"]).hexdigest()
                    raw_df = load_raw_excel(st.session_state["excel_raw_bytes"])
                except Exception as exc:
                    st.error(f"Could not read bundled workbook: {exc}")
        else:
            st.info("No bundled DATA.xlsx was found. Select Upload workbook instead.")

    if raw_df is not None:
        st.subheader("Step 1 — Source workbook profile")
        c1,c2,c3 = st.columns(3)
        c1.metric("Source rows", f"{len(raw_df):,}")
        c2.metric("Source columns", f"{len(raw_df.columns):,}")
        c3.metric("Exact duplicate rows", f"{int(raw_df.duplicated().sum()):,}")
        with st.expander("Original column names and sample"):
            st.write(list(raw_df.columns))
            st.dataframe(raw_df.head(12), use_container_width=True, hide_index=True)

        st.subheader("Step 2 — Select data-cleaning methods")
        c1,c2 = st.columns(2)
        numeric_strategy = c1.selectbox("Missing unit cost / markup values", ["median", "mean", "mode", "leave"], index=0, help="Median is a robust default for skewed values. Mean is useful for roughly symmetric values. Mode uses the most frequent value. Leave keeps missing values flagged.")
        categorical_strategy = c2.selectbox("Missing descriptive/category values", ["mode", "leave"], index=0)
        c1,c2 = st.columns(2)
        threshold_strategy = c1.selectbox("Missing minimum / maximum stock thresholds", ["leave", "median", "mean", "mode"], index=0, help="Leave is recommended because stock policies are product-specific. Only impute thresholds if your supervisor/business policy approves it.")
        on_hand_strategy = c2.selectbox("Missing on-hand quantity", ["zero", "leave", "median", "mean", "mode"], index=0, help="Zero is the conservative default. Mean/median/mode can invent physical stock and should only be selected with an approved business rule.")
        outlier_strategy = st.selectbox("Outlier treatment", ["flag", "cap_iqr"], index=0, format_func=lambda x: "Flag outliers for review (recommended)" if x == "flag" else "Cap extreme unit cost and markup using IQR")
        st.caption("The cleaning pipeline trims text, converts numeric columns, reports invalid values, removes exact duplicate rows, flags extreme values using the interquartile range, and consolidates repeated customer-product rows without summing stock.")

        if st.button("Clean data and generate import preview", type="primary"):
            try:
                options = {"numeric_strategy":numeric_strategy, "threshold_strategy":threshold_strategy,
                           "categorical_strategy":categorical_strategy, "on_hand_strategy":on_hand_strategy,
                           "outlier_strategy":outlier_strategy}
                cleaned, quality = clean_excel_data(raw_df, **options)
                normalized = normalize_source_excel(cleaned, cleaning_options=options, already_cleaned=True)
                normalized["source_name"] = source_name
                normalized["raw_rows"] = quality.get("raw_rows", len(raw_df))
                normalized["cleaned_rows"] = quality.get("cleaned_rows", len(cleaned))
                normalized["cleaning_report"] = quality
                normalized["negative_quantity_rows"] = int(cleaned.get("__source_negative_on_hand", pd.Series(dtype=bool)).sum())
                normalized["missing_on_hand_rows"] = int(cleaned.get("__source_missing_on_hand", pd.Series(dtype=bool)).sum())
                st.session_state["excel_import_preview"] = {"cleaned":cleaned, "quality":quality, "normalized":normalized,
                                                            "source_name":source_name, "signature":source_signature}
                st.success("Cleaning and normalization completed. Review the preview before importing.")
            except Exception as exc:
                st.session_state.pop("excel_import_preview", None)
                st.error(f"Cleaning failed: {exc}")

    preview = st.session_state.get("excel_import_preview")
    if preview and preview.get("signature") != source_signature:
        st.session_state.pop("excel_import_preview", None)
        preview = None
        st.info("The selected workbook has changed. Generate a new cleaning preview before importing.")
    if preview:
        st.divider(); st.subheader("Step 3 — Review cleaned data and import summary")
        q = preview["quality"]
        n = preview["normalized"]
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Cleaned rows", f"{q.get('cleaned_rows',0):,}")
        c2.metric("Customers", f"{n.get('distinct_customers',0):,}")
        c3.metric("Distinct products", f"{n.get('distinct_products',0):,}")
        c4.metric("Customer-product stock rows", f"{n.get('distinct_inventory_records',0):,}")
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Exact duplicates removed", f"{q.get('exact_duplicate_rows_removed',0):,}")
        c2.metric("Invalid customer/SKU rows removed", f"{q.get('invalid_key_rows_removed',0):,}")
        c3.metric("Negative stock rows flagged", f"{n.get('negative_quantity_rows',0):,}")
        c4.metric("Missing stock rows", f"{n.get('missing_on_hand_rows',0):,}")
        st.write("**Customers identified**")
        st.dataframe(n["customers"][["customer_name","brand","city","state","customer_id"]], use_container_width=True, hide_index=True)
        st.write("**Customer-product inventory preview**")
        st.dataframe(n["inventory"].merge(n["products"][["product_id","sku","product_name"]], on="product_id", how="left").merge(n["customers"][["customer_id","customer_name"]], on="customer_id", how="left").head(100), use_container_width=True, hide_index=True)
        with st.expander("Cleaning details by column"):
            st.write("Numeric values imputed", q.get("imputed_numeric", {}))
            st.write("Categorical values imputed", q.get("imputed_categorical", {}))
            st.write("Invalid numeric values converted to missing", q.get("invalid_numeric_values", {}))
            st.write("IQR outlier counts", q.get("outlier_counts", {}))
            st.write(f"Chosen methods: cost/markup={q.get('numeric_strategy')}, min/max thresholds={q.get('threshold_strategy')}, categorical={q.get('categorical_strategy')}, on-hand={q.get('on_hand_strategy')}, outlier={q.get('outlier_strategy')}")
        clean_buffer = io.BytesIO()
        with pd.ExcelWriter(clean_buffer, engine="openpyxl") as writer:
            preview["cleaned"].to_excel(writer, index=False, sheet_name="CleanedData")
            n["customers"].to_excel(writer, index=False, sheet_name="Customers")
            n["products"].to_excel(writer, index=False, sheet_name="Products")
            n["inventory"].to_excel(writer, index=False, sheet_name="Inventory")
        st.download_button("Download cleaned workbook and normalized sheets", clean_buffer.getvalue(), "cleaned_inventory_import.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        import_disabled = n["customers"].empty or n["products"].empty or n["inventory"].empty
        if st.button("Import cleaned data into database", type="primary", disabled=import_disabled):
            with st.spinner("Importing customers, products, suppliers and inventory balances atomically…"):
                try:
                    summary = import_normalized_dataset(n, imported_by=current_username)
                    st.session_state["last_import_summary"] = summary
                    st.session_state.pop("excel_import_preview", None)
                    st.success("Cleaned dataset imported successfully. Select All Customers or a specific body shop in the sidebar to review its stock.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Database import failed: {exc}")

    summary = st.session_state.get("last_import_summary")
    if summary:
        st.divider(); st.subheader("Latest completed import")
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Customers", f"{summary.get('customer_count',0):,}")
        c2.metric("Products", f"{summary.get('distinct_products',0):,}")
        c3.metric("Stock records added", f"{summary.get('inserted_inventory',0):,}")
        c4.metric("Stock records updated", f"{summary.get('updated_inventory',0):,}")
        st.write("Imported customers: " + ", ".join(summary.get("customer_names", [])))
        st.caption(f"{summary.get('duplicate_rows_reconciled',0):,} repeated customer-product rows were consolidated. On-hand uses maximum non-negative source quantity rather than summing repeated rows; verify data-quality notes against the authoritative stock system.")

    st.divider(); st.subheader("Export current application data")
    current_inv = get_inventory(customer_scope())
    current_customers = get_customers(include_inactive=True)
    c1,c2 = st.columns(2)
    with c1:
        st.download_button("Download inventory CSV", current_inv.to_csv(index=False).encode("utf-8-sig"), "inventory_export.csv", "text/csv")
    with c2:
        st.download_button("Download customers CSV", current_customers.to_csv(index=False).encode("utf-8-sig"), "customers_export.csv", "text/csv")
    st.dataframe(current_inv.head(50), use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# Settings / audit
# ---------------------------------------------------------------------------
elif page == "Settings":
    st.title("Settings and Audit Trail")
    st.subheader("Prototype inventory parameters")
    c1,c2,c3 = st.columns(3)
    c1.metric("Default lead time", f"{DEFAULT_LEAD_TIME_DAYS} days")
    c2.metric("Review period", f"{DEFAULT_REVIEW_PERIOD_DAYS} days")
    c3.metric("Safety-stock z value", f"{SERVICE_LEVEL_Z:.3f}")
    st.markdown("**Safety stock assumption:** the calculation uses z × daily demand standard deviation × square root of supplier lead time, assuming independent daily demand and a fixed lead time. Adjust this assumption to match the method approved for your study.")
    st.markdown("**Pricing rule:** Selling Price = Unit Cost × (1 + Markup Percentage / 100). Markup is not the same as margin.")
    st.markdown("**Access control:** this version includes local demo authentication with Admin, Manager and Technician roles. Admin and Manager can view all customers and quantities; Technicians are restricted to their assigned body shop and can record product usage. Replace demo credentials and harden authentication before production use.")
    st.divider(); st.subheader("User and role management")
    if current_role == "Admin":
        user_customers = get_customers()
        with st.form("create_user_form", clear_on_submit=True):
            c1,c2 = st.columns(2)
            new_username = c1.text_input("Username*")
            new_full_name = c2.text_input("Full name*")
            c1,c2 = st.columns(2)
            new_password = c1.text_input("Temporary password (min 8 characters)*", type="password")
            new_role = c2.selectbox("Role", ["Admin", "Manager", "Technician"])
            assigned_customer = None
            if new_role == "Technician" and not user_customers.empty:
                assigned_customer = st.selectbox("Technician body shop", user_customers["customer_id"].tolist(), format_func=lambda x: user_customers.loc[user_customers.customer_id.eq(x),"customer_name"].iloc[0])
            if st.form_submit_button("Create user"):
                try:
                    create_user(new_username, new_full_name, new_password, new_role, assigned_customer)
                    st.success("User account created."); st.rerun()
                except Exception as exc:
                    st.error(f"Could not create user: {exc}")
        user_df = get_users()
        st.dataframe(user_df, use_container_width=True, hide_index=True)
        active_user_ids = user_df[user_df["is_active"].eq(1)]["user_id"].tolist() if not user_df.empty else []
        if active_user_ids:
            target_user = st.selectbox("Select account to deactivate", active_user_ids, format_func=lambda x: user_df.loc[user_df.user_id.eq(x),"username"].iloc[0])
            if st.button("Deactivate selected user"):
                if target_user == current_user["user_id"]:
                    st.error("You cannot deactivate your own account while signed in.")
                else:
                    set_user_active(target_user, False); st.success("User deactivated."); st.rerun()
    else:
        st.info("Only administrators can create or deactivate user accounts.")
    st.divider(); st.subheader("Recent audit events")
    audit = get_audit_log(200)
    if audit.empty: st.info("No audit events recorded.")
    else: st.dataframe(audit,use_container_width=True,hide_index=True)

# ---------------------------------------------------------------------------
# About & Technical Guide — application learning, implementation and viva
# ---------------------------------------------------------------------------
elif page == "About & Technical Guide":
    st.title("About & Technical Guide")
    st.caption("Learning and project-demonstration guide for InventraAI Inventory Intelligence.")
    st.subheader("1. Application overview")
    st.write("InventraAI is a multi-customer automotive body-shop inventory prototype. It combines inventory transaction controls and explainable business rules with demand forecasting where suitable dated history is available.")
    st.markdown("""
    - **Business problem:** manual replenishment decisions, low-stock risk, excess stock and fragmented visibility across body shops.
    - **Users:** Admin, Manager and Technician. Admin controls imports and users; Managers manage inventory and procurement; Technicians record repair consumption for their assigned body shop.
    - **Technology:** Python, Streamlit, SQLite, Pandas, NumPy, Scikit-learn, Statsmodels and Plotly.
    - **Data:** customer/body-shop, product, supplier, stock, demand, purchase order and purchase-order line records.
    """)
    st.subheader("2. Algorithms and their purpose")
    algorithm_table=pd.DataFrame([
        ["Rule-Based Expert System","Identify shortages, stockout risk, excess stock and data-quality issues","Applies configured minimum/maximum, reorder point, available stock, open orders and demand rules."],
        ["Moving Average","Baseline demand forecast","Uses the recent average demand as the next-period estimate."],
        ["Exponential Smoothing","Forecast demand with more weight on recent observations","Updates level/trend estimates using smoothing parameters."],
        ["Linear Regression","Estimate a time/demand trend","Fits a linear relationship using lag, rolling and calendar features."],
        ["Random Forest Regression","Model nonlinear demand patterns","Combines predictions from multiple decision trees."],
        ["Mean Absolute Error","Evaluate forecasts","Average absolute difference between actual and predicted demand."],
        ["Root Mean Squared Error","Evaluate forecasts","Square-root of mean squared errors; larger misses receive greater penalty."],
        ["Mean Absolute Percentage Error","Evaluate forecasts","Average absolute percentage error on non-zero actual-demand observations."],
        ["IQR method","Flag unusual numeric values during data cleaning","Uses Q1 - 1.5×IQR and Q3 + 1.5×IQR as potential outlier boundaries."]
    ],columns=["Algorithm / technique","Purpose","How it works"])
    st.dataframe(algorithm_table,use_container_width=True,hide_index=True)
    with st.expander("Technical details — algorithm implementation"):
        st.markdown("""
        - Forecast code: `src/inventory_expert_system/forecasting.py`, function `forecast_product`.
        - Inventory rules: `src/inventory_expert_system/rules.py`, function `build_recommendations`.
        - Data preparation: `src/inventory_expert_system/data_loader.py`.
        - Model selection: chronological holdout; the lowest Root Mean Squared Error is selected from models that successfully run.
        - Monthly synthetic data is treated as monthly periods. The application does not fabricate daily transactions from monthly totals.
        - Forecast model selection is a model-comparison output; it is not automatically the same thing as the live replenishment recommendation calculation.
        """)
    st.subheader("3. Inventory calculation logic")
    st.latex(r"\text{Lead-Time Demand}=\text{Average Daily Demand}\times\text{Supplier Lead Time}")
    st.latex(r"\text{Safety Stock}=z\times\sigma_{daily}\times\sqrt{\text{Lead Time}}")
    st.latex(r"\text{Reorder Point}=\text{Lead-Time Demand}+\text{Safety Stock}")
    st.latex(r"\text{Suggested Order Qty}=\max(0,\text{Target Stock}-\text{Inventory Position})")
    st.write("Inventory position is available stock plus outstanding open-order quantity. When demand history is unavailable, the system falls back to configured stock thresholds rather than inventing a forecast.")
    with st.expander("Worked example"):
        st.write("Assume average demand is 2 units/day, supplier lead time is 5 days, safety stock is 4 units and target stock is 30 units. Lead-time demand = 10; reorder point = 14. If available stock is 8 and there are no open orders, the suggested order to reach target is 22 units.")
    st.subheader("4. How the application works in the background")
    st.code("Customer database / Excel workbook\\n        ↓\\nValidation, cleaning and relational mapping\\n        ↓\\nSQLite operational database\\n        ↓\\n┌─────────────────────┬────────────────────┐\\n│ Rule-based engine   │ AI/ML forecasting  │\\n│ stock and risk      │ demand estimates   │\\n└─────────────────────┴────────────────────┘\\n        ↓\\nInventory recommendations and procurement\\n        ↓\\nDashboard, reports, repair invoices and stock ledger",language="text")
    st.subheader("5. Code and technical explanation")
    with st.expander("Application folder structure"):
        st.code("dashboard/app.py                         Streamlit screens and user workflow\\nsrc/inventory_expert_system/database.py    SQLite schema, queries and stock transactions\\nsrc/inventory_expert_system/relational_import.py  Relational workbook importer\\nsrc/inventory_expert_system/data_loader.py Data cleaning and legacy workbook mapping\\nsrc/inventory_expert_system/rules.py       Explainable inventory rules\\nsrc/inventory_expert_system/forecasting.py Moving Average, Exponential Smoothing, Linear Regression and Random Forest\\nsrc/inventory_expert_system/external_database.py Read-only customer database connectivity\\ntests/                                     Automated unit tests\\ndata/demo/                                 Synthetic demonstration data",language="text")
    st.markdown("**Key database entities**")
    st.write("Customers (parent customer reference + BodyShopID), Suppliers, Products, Inventory, Inventory Transactions, Usage Transactions, Repair Invoices, Repair Invoice Lines, Orders, Order Lines, Users, Audit Log and Dataset Imports.")
    st.caption("In the bundled relational workbook, BodyShopID is the operational inventory key; CustomerID is retained as the parent customer reference so multiple shops can belong to one customer.")
    st.markdown("**Stock movement logic**")
    st.code("Repair invoice posted: on_hand_after = on_hand_before - quantity_used\\nGoods receipt recorded: on_hand_after = on_hand_before + quantity_received\\nAvailable stock = on_hand - reserved\\nA receipt cannot exceed the outstanding purchase-order line quantity.",language="text")
    st.subheader("6. Project limitations and future enhancements")
    st.markdown("""
    **Current limitations**
    - The bundled workbook is synthetic demonstration data, not live customer data.
    - Its demand observations are monthly aggregates, not invoice-level daily consumption.
    - External customer database integration is read-only and snapshot-based; it does not continuously synchronize or write back.
    - Supplier communication and automatic email/SMS alerts are not implemented.
    - Authentication is suitable for a local academic prototype only, not production deployment without security hardening.

    **Future enhancements**
    - Approved scheduled database synchronization and configurable schema mappings.
    - Actual repair invoice/usage integration and supplier purchase-order integration.
    - More historical data, forecast monitoring and model retraining.
    - Approval workflows, supplier notifications, audit exports and production security controls.
    """)
    st.subheader("7. Project demonstration and viva preparation")
    st.markdown("""
    **Suggested demonstration sequence**
    1. Sign in as Admin and show the customer/body-shop and product dataset.
    2. Open Inventory and filter products below minimum.
    3. Use the automatic select-all option and create a draft procurement order.
    4. Mark the order as Ordered, record a partial/full receipt and show the on-hand increase.
    5. Create a multi-product repair invoice and show the on-hand deduction.
    6. Open Inventory Intelligence to review manager-friendly actions and the demand outlook; Admin can open advanced model analysis.
    7. Explain the rule-based reorder point, safety stock and recommendation reason.

    **Viva questions**
    - **Why use both rules and ML?** Rules enforce transparent operational policies; ML estimates future demand where historical data is sufficient.
    - **Why chronological validation?** It tests on later periods and avoids training on future observations.
    - **Why RMSE?** It penalizes large forecast misses more strongly; MAE and MAPE provide complementary views.
    - **What happens when there is no demand history?** The application uses configured stock thresholds and flags that a forecast is unavailable.
    - **How is stock accuracy maintained?** Repair invoices and goods receipts update on-hand stock and create transaction/audit records.
    """)

