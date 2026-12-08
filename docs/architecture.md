# Architecture and Business Logic

## Components

1. **Data layer:** supplied stock snapshot plus synthetic demo CSVs; SQLite stores users, customers, products, inventory, supplier, order, usage, transaction and audit records.
2. **Excel import pipeline:** reads multi-customer workbooks, cleans data, shows a preview, normalizes a shared product catalogue and customer-specific inventory balances, then imports only after administrator confirmation.
3. **Data cleaning:** trims text, converts invalid numeric cells, uses configurable mean/median/mode strategies for selected fields, preserves missing stock flags, flags IQR outliers and removes exact duplicate rows. Minimum/maximum policy fields remain missing by default instead of being imputed.
4. **Expert-system engine:** transparent rules evaluate thresholds, lead-time demand, safety stock, stock-on-order and data-quality issues.
5. **Forecasting engine:** Moving Average, Exponential Smoothing, Linear Regression and Random Forest are compared on a chronological holdout where dated usage history exists.
6. **Streamlit UI:** dashboard, customer, product, supplier, inventory, recommendation, replenishment, usage, reporting, data-management and settings screens.
7. **Role-based views:** Admin and Manager can view all customers and stock balances. Technicians are assigned one customer and can record product usage. Admin controls imports and user creation.
8. **Audit/transaction layer:** imports, receipts, usage, stock adjustments and order status changes are recorded.

## Inventory equations

- Available quantity = On-hand quantity − Reserved quantity.
- Lead-time demand = Average daily demand × Supplier lead time in days.
- Safety stock = z × Standard deviation of daily demand × square root of supplier lead time in days.
- Demand-derived reorder point = Lead-time demand + Safety stock.
- Usage movement: new on-hand = previous on-hand − quantity used.
- Receipt movement: new on-hand = previous on-hand + quantity received.

## Import rules

- Customers are identified by customer number where available; otherwise customer name is used.
- Product catalogue is shared by SKU; stock is separate by customer + product.
- Duplicate customer-product rows use maximum non-negative on-hand quantity by default, not a sum. The choice is conservative because repeated lines can represent catalogue price/markup variants.
- Missing physical on-hand is zero/flagged by default. Missing minimum/maximum thresholds remain unconfigured by default.
- Unit cost and markup can use mean, median or mode imputation, or remain missing. Outlier capping applies only to unit cost and markup; stock quantity and stock-policy thresholds are never capped automatically.

## Data provenance

- `Synthetic demo data`: generated for demonstration and forecasting tests; not real customer usage.
- `Imported Excel`: user-provided inventory/customer snapshot; it may contain no dated sales or usage history.

## Security boundary

Login passwords are stored as salted PBKDF2 hashes. The local demonstration seeds three sample accounts. UI role filtering is provided for academic testing but is not a substitute for production server-side authorization, secure password reset, HTTPS, audit controls, backups and security review.


## External customer database ingestion (v2.1)

The Admin Data Management module supports SQL Server, PostgreSQL, MySQL and SQLite through SQLAlchemy. An authorized read-only SELECT/CTE query returns a dataframe; SQL aliases map source-specific schemas to the shared customer/product/inventory import contract. Results are previewed, cleaned and normalized before being imported into the application's SQLite store. The integration is an on-demand snapshot import, not a continuous bidirectional synchronization service. The source database is never updated by this workflow.

## Below-minimum procurement workflow (v2.1)

Admin and Manager users can filter inventory to on-hand quantities below each product's minimum. Selected items can be grouped by body shop and converted into separate draft procurement orders. The suggested order quantity fills to maximum where configured, otherwise to minimum; users can edit the quantity before order creation.
