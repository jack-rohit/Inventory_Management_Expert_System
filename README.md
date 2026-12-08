# Inventra AI v3.2 - THE INVENTORY INTELLIGENCE

## v3.2 manager experience and procurement update
- Inventory Intelligence now presents short business statuses such as **Order Now**, **Review Stock**, **Review Excess**, **Check Data** and **Sufficient Stock**. Product-level explanations and demand outlook are tucked into a collapsed details panel; technical model comparisons remain Admin-only.
- Every grouped PO workflow creates **one multi-line PO per body shop and supplier**. Selecting three products from two suppliers creates two POs; products from the same supplier share one PO. Different body shops remain separate.
- Prototype product costs use simple demo values of ₹1, ₹2, ₹5, ₹10 and ₹20. Demo selling price matches cost (zero demo markup); configured GST rates are still applied in PO and invoice calculations. These are illustrative values, not market prices.
- Relational Excel import supports the four required master-data sheets (Customer_BodyShops, Suppliers, Products and Inventory). Demand_History, Purchase_Orders and PO_Lines are optional. The uploaded workbook is validated and previewed before an Admin or Manager confirms import; required columns, duplicates, numeric values and cross-sheet relationships are checked.
- The packaged SQLite database is a compact demo: 6 body shops, 5 suppliers, 96 products, 360 shop-wise stock balances, 90 days of synthetic daily demand history and 2 sample draft POs. The separate relational sample workbook retains 10 body shops, 10 suppliers and 10,000 product records for larger import/analysis demonstrations.

## v3.1 visual redesign and rebrand (retained)
- Updated the Streamlit application identity and dashboard to the Inventra AI brand.
- The navigation shell, dashboard KPIs, stock-health visualization, risk insights and PO pipeline are retained.
- Dashboard search filters the visible attention and priority lists; it does not search or change records outside the current customer scope.

## v3.0 updates (historical behavior superseded by v3.2)
- Earlier releases grouped selected products into one PO per body shop, even when suppliers differed. v3.2 now splits POs by body shop and supplier.
- **Inventory Intelligence workbench tabs:** Actions & Forecast, Replenishment, Health & Risk, Scenario Simulation, Human Approval, Copilot, and Traditional vs Intelligence, with calculation summaries and explicit prototype limitations.
- See `CHANGELOG_v3.0.md` for details.

## v2.9.1 update (historical behavior)
- Earlier releases grouped products by body shop. See v3.2 for the current supplier-specific grouping rule. Different body shops remain separate.

## v2.9 updates
- **Multi-line manual purchase orders:** build one PO with as many products as needed (search, tick, add, repeat), edit draft POs (add/change/remove lines).
- **Bulk workflow:** select many POs and Submit for approval, Approve (segregation of duties for Managers), Return to Draft or Cancel; receive all outstanding lines at once.
- **Pack size and MOQ:** order quantities are rounded up automatically on every PO path, with previews of each adjustment.
- **GST:** product GST rate and HSN, supplier/body-shop GSTIN and state, CGST+SGST or IGST, GST summary by rate and amount in words on PO and repair invoice PDFs (TAX INVOICE when the body-shop GSTIN is recorded).
- See `CHANGELOG_v2.9.md` for details.

## v2.8 updates (historical behavior)
- Earlier versions grouped multiple products into one PO per body shop. The current v3.2 rule creates one PO per body shop and supplier.
- Live preview of the POs that will be created, optional merge into an existing open Draft PO, and PDF/ZIP download of created POs.
- New supplier-facing **Purchase Order PDF**; rebuilt **Repair Invoice PDF** with wrapped text, repeated headers, multi-page flow and "Page X of Y".
- See `CHANGELOG_v2.8.md` for details.


## v2.6 updates
- One-table below-minimum selection with checkboxes and reliable grouped draft purchase-order creation.
- Repair invoice history with customer, repair-order, supplier and consumed-item details, plus PDF and Excel exports.
- PDF and Excel exports for key inventory, procurement, usage and transaction reports.
- See `CHANGELOG_v2.6.md` for details.

## Project overview

**MBA AIML project | Python + Streamlit + SQLite**

Product costs and selling prices in the demonstration data are intentionally small illustrative amounts (₹1, ₹2, ₹5, ₹10 and ₹20). Demo markup is zero so the selling price is easy to explain. GST calculations continue to use the configured product tax rate. Do not treat these values as real supplier quotations or market prices.

This is a local academic prototype for multi-customer automotive body-shop inventory management. It combines a transparent rule-based expert system with demand forecasting where dated usage history exists.

## Included application capabilities

- **Dashboard:** product count, total on-hand quantity, low-stock products, stock-risk items, replenishment recommendations, possible excess stock, inventory value and open orders.
- **Multi-customer support:** one shared product catalogue with separate inventory balances for each customer/body shop.
- **Multiple data sources:** upload Excel workbooks or connect to an authorized SQL Server, PostgreSQL, MySQL or SQLite customer database. Run a read-only query, preview the result, clean/validate it and explicitly import it into the application. Database query columns are mapped using SQL aliases to the documented source field names.
- **Data cleaning:** trim and normalize text, preserve product codes as text, convert invalid numeric values, impute selected fields using mean/median/mode, remove exact duplicate rows, flag outliers using the interquartile range (IQR), and optionally cap extreme unit-cost/markup values.
- **Inventory:** on-hand, reserved and available quantities, minimum/maximum levels, lead time, data-quality notes and full transaction history. Admin and Manager can select All customers, search/filter across every customer-product balance, paginate the complete result set, or export all filtered rows to CSV.
- **Repair operations:** record technician consumption against vehicle and repair/job-card references, post multi-product repair invoices, and review usage/invoice history. On successful usage, on-hand quantity is reduced by the used quantity and a USAGE transaction records before/after balances. Negative stock is blocked by default; an administrator can authorize an exceptional override.
- **Products below minimum:** a separate Inventory menu screen lists items below minimum. Admin and Manager can select individual products or automatically select all listed products, edit order quantities and create draft purchase orders grouped by body shop and default supplier.
- **Procurement:** the separate **Purchase Orders & Goods Receipt** screen creates and tracks orders, changes status, records partial/full receipts, and adds the received quantity to on-hand inventory. The receipt screen displays before/after quantities. Receipts cannot exceed the outstanding order quantity.
- **Relational workbook import:** includes a bundled synthetic workbook with 10 customers/body shops, 10,000 products, 10 suppliers, 10,000 inventory balances, 120,000 dated monthly consumption records, 120 purchase orders and 485 source PO lines. Repeated product lines within a PO are combined because the operational order table stores one line per product per order.
- **Role-based views:** Admin and Manager can select **All customers** and see inventory quantities across all body shops. Technicians are restricted to their assigned body shop and can record product usage. Admins and Managers can upload and import validated Excel workbooks. Only Admin can manage user accounts and connect to external customer databases; Managers can manage operational stock and replenishment.
- **AI and expert-system recommendations:** rule-based reasons for low stock, stockout risk, excess stock, replenishment and data-quality review.
- **Forecasting:** Moving Average, Exponential Smoothing, Linear Regression and Random Forest on chronological holdout data when dated sales/usage history exists. Monthly aggregate history is handled as monthly periods; daily history is handled as daily periods. The application does not invent daily usage from monthly totals.
- **Reports and audit:** inventory snapshots, usage history, transactions, orders, imports and audit events. Key reports and repair invoice history can be exported as print-ready PDF and Excel workbooks.

## First-run demonstration logins

The packaged SQLite file is a compact synthetic demonstration database (6 body shops, 5 suppliers, 96 products, 360 shop-wise stock balances and 90 days of synthetic daily demand history). It also includes two sample draft POs split by supplier. The separate relational sample workbook contains the larger dataset (10 body shops, 10 suppliers, 10,000 products, 10,000 inventory balances and 120,000 monthly demand rows). On a new empty local database, the application seeds the compact sample from `data/demo/` and includes its synthetic daily demand history before creating demo accounts. The demo Technician is assigned to the first seeded body shop. Existing databases are not overwritten automatically.

The application creates these local demo accounts when the SQLite database is initialized for the first time:

| Role | Username | Password | Access |
|---|---|---|---|
| Administrator | `admin` | `Admin@12345` | All customers, all modules, Excel import, user management, external database connections |
| Manager | `manager` | `Manager@12345` | All customers, inventory, product usage, replenishment, reports, Excel import |
| Technician | `technician` | `Tech@12345` | Assigned body shop only; product usage and assigned stock view |

**Security note:** these are demonstration credentials for a local academic prototype. Change them before using any real or confidential business data. The included login uses salted PBKDF2 password hashes, but the application is not production-hardened. A production deployment requires HTTPS, password reset/change controls, stronger session management, server-side authorization checks, backups and security review.

An Administrator can create additional Admin, Manager or Technician accounts under **Settings → User and role management**. Each Technician account must be assigned to a specific customer/body shop.

## Run in VS Code on Windows

Install Python 3.11+ and VS Code. Extract the ZIP, then open the `Inventory_Management_Expert_System_AI` folder in VS Code.

### Option A — automated setup

1. Double-click `run_windows.bat` or run it from the VS Code terminal.
2. The script creates `.venv`, installs the packages in `requirements.txt`, and launches Streamlit.
3. Open the local URL printed in the terminal, normally `http://localhost:8501`.
4. Sign in with one of the demo accounts above.

### Option B — manual setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python scripts\generate_demo_data.py
streamlit run dashboard\app.py
```

If PowerShell blocks environment activation:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run dashboard\app.py
```

### Run tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

## Excel import workflow

For relational multi-sheet uploads, provide these required sheets: `Customer_BodyShops`, `Suppliers`, `Products`, and `Inventory`. Optional sheets are `Demand_History`, `Purchase_Orders`, and `PO_Lines`. The uploader validates the workbook and displays a master-data preview before the Admin or Manager confirms import. Customer/body-shop, product, supplier and stock keys must resolve across sheets; invalid workbooks are rejected before database changes.

1. Sign in as **Administrator**.
2. Open **Data Management → Upload workbook** or select the bundled `DATA.xlsx`.
3. Inspect the source row/column profile and original sample.
4. Select cleaning methods:
   - Unit cost and markup missing values: mean, median, mode or leave missing.
   - Minimum/maximum thresholds: leave missing by default; optional mean/median/mode only where an approved policy supports imputation.
   - Descriptive/category fields: fill with mode or leave missing.
   - Missing on-hand stock: set to zero by default, leave for review, or use mean/median/mode only when explicitly justified. Statistical imputation of physical stock can invent inventory.
   - Outliers: flag for review (recommended) or cap extreme unit cost/markup values using IQR. Stock quantities and min/max thresholds are not automatically capped.
5. Click **Clean data and generate import preview**. Review customers, products, customer-product stock rows, imputation counts, invalid numeric values, missing stock, negative stock and duplicate counts.
6. Optionally download the cleaned workbook and normalized customer/product/inventory sheets.
7. Click **Import cleaned data into database** only after reviewing the preview.
8. Admin and Manager can select **All customers** or a particular body shop in the sidebar to see the imported quantities. The Inventory screen provides pagination, an **All** rows option, and a CSV export of the complete filtered result (not just the current page).

### Multi-customer and duplicate handling

- Each unique customer number becomes a separate customer record. If no customer number is supplied, customer name is used as the customer key.
- Product catalogue items are shared by product code/SKU.
- Inventory is maintained separately for each customer + product combination.
- Repeated rows for a customer/SKU are consolidated using the maximum non-negative on-hand value by default, not a sum. This avoids inflating stock when duplicate catalogue rows contain price/markup variants.
- Duplicate, conflicting, negative, missing and inconsistent records are flagged. Reconcile them against the authoritative stock system before operational use.

## Bundled relational demonstration workbook

A clean first launch automatically imports `data/demo/Inventory_Management_Relational_Synthetic_Dataset.xlsx`. The data is synthetic and is intended for academic demonstration only. It is not actual customer or supplier information.

The workbook's `BodyShopID` is used as the operational customer key in the application, while `CustomerID` is retained as the parent customer reference. This allows one parent customer to have multiple body-shop inventory locations. The workbook's `Demand_History` sheet describes monthly aggregate consumption observations. The importer stores these as historical usage records for analysis and forecasting, but it does **not** replay them as stock deductions. The `Inventory` sheet is the current stock snapshot. Historical purchase-order receipts are imported as historical PO line quantities and do **not** increment current stock again.

If you already have a v2.1/v2.2 local database, existing records are retained. Sign in as Admin and use **Data Management → Import the relational sample workbook** to merge/update the bundled data. The importer uses a source-file fingerprint and source transaction IDs to avoid duplicate history imports. `User_Roles` is retained as reference data in the workbook; it does not create application logins because the sheet intentionally contains no passwords. Create or assign actual accounts under Settings after reviewing access requirements.

## Repair invoice stock movement

1. Open **Repair Operations → Repair Invoices & Product Usage**.
2. Select one or more parts using the checkbox and enter the quantity used for each.
3. Enter a unique invoice number and repair order/job-card reference.
4. Click **Create invoice and deduct selected products**.
5. The application validates all selected lines, creates the invoice and deducts stock atomically. The on-hand quantity decreases by the invoice line quantity and the stock ledger records the before/after balance.

This is a prototype repair-invoice posting workflow. It does not create a tax-compliant GST invoice or integrate with an external billing system.

## Automatic procurement from below-minimum products

1. Open **Inventory → Products Below Minimum** as Admin or Manager.
2. Optionally enable **Automatically select every product below minimum**.
3. Review the selected products and suggested order quantities; uncheck any item that should not be ordered and edit quantities where required.
4. The app creates one consolidated draft PO per body shop and supplier. Multiple selected products from the same supplier are line items on one PO; products from different suppliers create separate POs. A fallback supplier can be selected for products without a default supplier.
5. Mark the draft order as Ordered before recording a receipt. When a Manager records a receipt, on-hand quantity increases by the quantity received.

## Customer database connection

1. Sign in as **Administrator** and open **Data Management → Connect to customer database**.
2. Select SQL Server, PostgreSQL, MySQL or SQLite. Enter the server/database and credentials. For SQL Server, install the matching Microsoft ODBC Driver on Windows.
3. Ask the customer's DBA for a dedicated **read-only** account and a query/view that exposes the relevant body-shop, product and inventory fields.
4. Edit the sample SQL to match the customer's schema. Alias the output columns to these names: `NAME` (customer/body shop name), `CustomerNo` (optional customer key), `PART_NO` (SKU), `ProductOnhandQTYInventory` (on-hand quantity). Optional aliases include `ADDRESS1`, `city`, `COUNTRY`, `ZIPCODE`, `Supplier`, `TEXT_VALUE`, `MinimumQty`, `MaximumQTY`, `productCost` and `ProductMarkup`.
5. Click **Test connection and preview database data**. Review the returned rows, then click **Clean, validate and import database query result**.
6. The source database is only queried; the application does not write back to it. This version performs an on-demand snapshot import, not continuous real-time synchronization. Re-run the query when a refreshed snapshot is required.

Credentials are not written to the application SQLite database. Use network restrictions, encrypted database connections, least-privilege accounts and your organization's security approval before connecting to business data. The sample SQL table and column names are placeholders and must be replaced with the customer's actual schema.

## Products below minimum and procurement

In **Inventory → Products Below Minimum**, Admin and Manager can see products where on-hand quantity is below the configured minimum. When All customers is selected, the list spans all body shops. Select multiple products, review/edit the suggested order quantities and preview the result. Products for the same body shop are combined as multiple line items on **one PO**, even if the products have different default suppliers; each item's supplier remains listed on its line. Products for different body shops are separate POs because they have different delivery destinations. Suggested quantity is maximum quantity minus on-hand when a maximum is configured; otherwise it is minimum quantity minus on-hand. Each order remains a Draft until advanced through the normal procurement workflow.

## Inventory quantity movement

**Technician product usage:**

`New on-hand = Previous on-hand - Quantity used`

The application checks available quantity (`on-hand - reserved`) before recording the usage. When accepted, it inserts a usage record, updates inventory, creates a USAGE stock transaction with before/after quantities and records an audit event.

**Replenishment receipt:**

`New on-hand = Previous on-hand + Quantity received`

The order must be in Ordered or Partially Received status. A receipt cannot exceed the outstanding ordered quantity. Partial receipt quantity is stored on the order line; when the full quantity has been received, the order is marked Received.

All successful stock movements are written to `inventory_transactions`. Dashboard and inventory views re-read the database after each successful operation, so Admin and Manager see the updated quantities on the next render. Inventory exports and the paginated view include the selected customer scope; use **All customers** to inspect balances across every body shop. Re-importing a snapshot does not overwrite reserved quantities.

## Supplied `DATA.xlsx` limitations

The bundled workbook contains 48,852 source rows and approximately 26,965 distinct product codes. Its columns include customer, part number, supplier, description, minimum/maximum quantities, unit cost, on-hand quantity and markup. It is an inventory/product snapshot; it does **not** contain dated sales or usage history. It can support inventory import and rule-based stock checks but cannot independently validate demand forecasts. The demo workspace includes a separate synthetic daily demand history for forecasting demonstrations; it must not be presented as real customer history.

## Forecasting and expert-system logic

When dated demand history exists, the prototype estimates average daily demand, lead-time demand, safety stock and reorder point. It compares Moving Average, Exponential Smoothing, Linear Regression and Random Forest with a chronological holdout. Forecast outputs support the expert-system rules; they do not automatically authorize a purchase.

When dated demand history is unavailable, the application uses configured min/max/reorder thresholds and flags missing policies rather than fabricating a forecast.

## Project structure

```text
Inventory_Management_Expert_System_AI/
├── dashboard/app.py
├── src/inventory_expert_system/
│   ├── config.py
│   ├── database.py
│   ├── data_loader.py
│   ├── demo_data.py
│   ├── forecasting.py
│   ├── external_database.py
│   └── rules.py
├── data/demo/
├── data/source/DATA.xlsx
├── docs/
├── scripts/
├── tests/
├── requirements.txt
├── run_windows.bat
└── README.md
```

## Academic and operational limitations

- Demo customers and dated demand history are synthetic.
- The supplied workbook lacks dated usage history; collect authorized transaction history before making claims about actual customer demand forecasting.
- Demo login credentials and UI role filtering are intended for a local academic prototype, not production authentication or security.
- Mean/median/mode imputation is optional and must be justified by the data field. Do not infer physical stock quantities or product-specific stock policies without business approval.
- Inventory values imported from duplicate source lines require reconciliation. The importer deliberately does not sum repeated on-hand values.
- Supplier ordering, insurer submission, live supplier APIs, email/SMS notifications and multi-user production hosting are outside this academic prototype.


## v2.4 user experience update

The AI Recommendations page is now presented as **Inventory Intelligence**. Managers see plain-language recommended actions and a simple demand outlook. Admins can expand the advanced technical analysis to inspect forecasting model comparison metrics. The demand outlook is clearly identified as an estimate, and the live replenishment rules are not described as using the selected forecast model unless that integration is implemented. See `CHANGELOG_v2.4.md`.


## v2.5 navigation update
The sidebar is now grouped into Workspace, Inventory, Procurement, Repair Operations, Inventory Intelligence, Reports & Alerts, Administration, and Help & Documentation. **Products Below Minimum** is a standalone Inventory page, separate from repair/product usage. **Purchase Orders & Goods Receipt** is the procurement workspace, while **Repair Invoices & Product Usage** contains repair consumption and invoice history. Menu visibility follows the existing Admin, Manager and Technician role restrictions. See `CHANGELOG_v2.5.md`.


## v2.7 — Inventory Intelligence ordering and data cleaning

Admins and Managers can now select recommended items directly from **Inventory Intelligence** and create draft purchase orders without navigating to the below-minimum screen. The order service groups selected lines into one multi-item PO for each body-shop + supplier combination.

Relational workbook import normalizes null-like values across imported sheets and supports mean/median/mode imputation for eligible numeric fields and mode imputation for eligible categorical fields. IDs, foreign keys, dates and transaction references are not fabricated. The optional **Treat zero On-Hand Qty as missing** setting is disabled by default: a measured zero is normally a real stockout, not missing data. Enable it only if the source system uses zero to mean unreported stock.

## Run InventraAI locally

1. Create and activate a Python virtual environment.
2. Install packages from `requirements.txt`.
3. Run `streamlit run dashboard/app.py`.
4. On first launch, use the local demo accounts shown on the sign-in screen and change them before using real data.

The dashboard is designed for wide desktop screens and remains usable on narrower viewports. A local Streamlit installation is required; the Python source can be syntax-checked with `python -m py_compile dashboard/app.py`.
