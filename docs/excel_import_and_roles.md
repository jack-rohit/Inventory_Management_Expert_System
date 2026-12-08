# Excel Import, Cleaning, Roles and Stock Movements

## Excel import workflow

The import screen is available to administrators. The user uploads an `.xlsx` workbook or selects the bundled source file. The pipeline then: reads identifiers as text, trims cell values, maps known column aliases, coerces numeric fields, counts invalid numeric values, handles missing values using selected strategies, identifies IQR outliers, removes exact duplicate rows, groups customers, shares products by SKU and keeps separate inventory rows by customer and product.

The import is a two-stage process: **Clean and Preview** first; **Import Cleaned Data** second. The preview includes customer count, product count, customer-product inventory records, exact duplicate rows removed, missing/negative stock values and imputation/outlier counts. A cleaned workbook with normalized sheets can be downloaded before import.

## Stock movement formulas

- Product use: `on_hand_after = on_hand_before - quantity_used`.
- Replenishment receipt: `on_hand_after = on_hand_before + quantity_received`.
- Available stock: `on_hand - reserved`.

Both usage and receipt operations write to the stock transaction ledger. Partial receipts increase on-hand by the partial quantity and leave the balance pending on the order line. Over-receipt is rejected.

## Role visibility

- **Admin:** all customers and quantities; all screens; Excel import; user management; exceptional negative-stock override.
- **Manager:** all customers and quantities; inventory adjustment, replenishment receipts, usage and reports.
- **Technician:** assigned body shop only; can record repair-related product usage; cannot import or adjust stock.

Demo accounts are local-only. Change credentials and perform a security review before using confidential or production data.

## Full inventory visibility

Managers and administrators can set the sidebar customer filter to **All customers**. The Inventory page searches and filters across the full customer-product result set, shows row counts, supports pagination (including an All rows option), and downloads the entire filtered result to CSV. When viewing all customers, stock adjustments are disabled until one specific customer is selected, preventing a quantity change from being applied to the wrong customer.

Excel re-import updates imported stock snapshot values and logs any stock difference as an import adjustment; it does not overwrite reserved quantities maintained by the operational application. Reconcile imported on-hand snapshots against live stock before using re-import in a working environment.
