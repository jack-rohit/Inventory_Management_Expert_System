# Inventra AI v3.2 — THE INVENTORY INTELLIGENCE

## Manager-friendly Inventory Intelligence
- Replaced lengthy primary-screen explanations with concise business statuses: Urgent — Order Now, Order Now, Review Stock, Review Excess, Review Demand, Check Data, Set Stock Limits and Sufficient Stock.
- Reduced the main recommendation table to decision fields: customer/body shop, part number, product, available quantity, minimum, status and order quantity.
- Moved individual recommendation details and demand outlook into a collapsed product-details panel. Admin-only model comparison remains in advanced technical analysis.

## Supplier-specific multi-line purchase orders
- Changed the shared grouping logic used by Products Below Minimum and Inventory Intelligence.
- Grouping key is now body shop + supplier. Multiple products from one supplier are combined into one PO with multiple line items; different suppliers always produce separate POs.
- Fallback supplier is resolved before grouping. A PO cannot be created without a supplier through the manual PO workflow.
- Updated preview rows, open-draft merge behavior, confirmation text and test coverage to match the supplier-specific rule.

## Simple demonstration pricing
- Set product demo costs to a repeating ₹1, ₹2, ₹5, ₹10 and ₹20 pattern.
- Set demo markup to zero so the selling price equals the demo unit cost.
- Reduced the packaged operational demo database to 6 body shops, 5 suppliers, 96 products and 360 shop-wise inventory balances, with 90 days of synthetic daily demand history and two supplier-specific sample draft POs. The separate 10-shop / 10,000-product workbook remains available for larger import and analysis demonstrations.
- Updated the packaged SQLite product prices and stored PO/invoice line snapshots, the relational demo workbook, source DATA.xlsx, and generated CSV demo files.
- GST rates and calculations are retained. These amounts are illustrative demo values only.

## Relational Excel upload and validation
- Four master-data worksheets are required: Customer_BodyShops, Suppliers, Products and Inventory.
- Demand_History, Purchase_Orders and PO_Lines are optional.
- Added a validation and preview step before the import confirmation; Admin and Manager roles can upload/import workbooks, while external database connections remain Admin-only.
- Added explicit checks for required columns, empty master sheets, duplicate IDs/keys, negative quantities/costs, supplier/product references, PO-line references, and valid CustomerID + BodyShopID combinations.
- The import remains transactional and fingerprinted to avoid repeated imports.

## Validation
- Python compilation: dashboard/app.py, database.py, relational_import.py and demo_data.py.
- Full automated test suite: 55 passed.
- Tested full bundled relational workbook profile and a four-sheet workbook profile/import using a temporary database.
- No live browser-based Streamlit user-acceptance test is claimed.
