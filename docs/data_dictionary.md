# Data Dictionary

## Excel source field mapping

| Source field | Application field | Treatment |
|---|---|---|
| `NAME` / `CustomerName` | Customer name | Grouped by customer number where available |
| `CustomerNo` | Customer identifier | Stable customer key; if absent, customer name is used |
| `ADDRESS1`, `city`, `state`, `COUNTRY`, `ZIPCODE` | Customer address fields | Trimmed and carried forward where present |
| `PART_NO` | Product code / SKU | Kept as text to preserve leading zeros |
| `Supplier` | Supplier name | Supplier record created/associated on import |
| `TEXT_VALUE` | Product description | Most frequent non-empty value per SKU |
| `MinimumQty` | Minimum quantity | Maximum positive value across repeated customer/SKU lines; missing remains unconfigured by default |
| `MaximumQTY` | Maximum quantity | Maximum positive value across repeated customer/SKU lines; missing remains unconfigured by default |
| `productCost` | Unit cost | Median positive value for repeated rows; missing value can be imputed by mean/median/mode or left blank |
| `ProductOnhandQTYInventory` | On-hand quantity | Maximum non-negative value per customer/SKU, never summed by default |
| `ProductMarkup` | Markup percentage | Median non-negative value for repeated rows; missing value can use mean/median/mode or remain blank |

## Data cleaning controls

- String trimming and blank/null normalization.
- Numeric conversion with invalid-value counts.
- Mean, median, mode or leave-missing for selected numeric attributes.
- Mode or leave-missing for descriptive/category fields.
- Conservative zero/leave/optional statistical fill for missing on-hand; selected policy is visible in the preview.
- Minimum/maximum stock thresholds remain unconfigured by default when missing.
- IQR outlier flags; optional IQR capping limited to unit cost and markup.
- Exact duplicate row removal; repeated customer/SKU rows are reconciled separately.

## Application entities

- **User:** username, salted password hash, role (`Admin`, `Manager`, `Technician`), assigned customer for technicians, active status.
- **Customer:** body-shop name, brand, location, contacts, markup percentage and status.
- **Product:** shared product code, name, description, OEM number, category, supplier, cost and default markup.
- **Inventory:** customer-specific on-hand and reserved quantities, minimum/maximum quantities, reorder point, lead time, customer-specific markup and data-quality note.
- **Inventory transaction:** date/type, quantity change, before/after balances, reference, notes and actor.
- **Product usage:** customer, product, vehicle, repair order, technician, quantity, usage date, values and insurance claim fields.
- **Replenishment order:** order/customer/supplier, dates, status, notes and creator; order lines contain ordered/received quantities and unit costs.
