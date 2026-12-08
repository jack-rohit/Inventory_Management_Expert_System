# Supplied workbook profile and import assumptions

The bundled `data/source/DATA.xlsx` was profiled for the academic prototype.

| Profile item | Observed value |
|---|---:|
| Source rows | 48,852 |
| Distinct part numbers after normalization | 26,965 |
| Rows consolidated beyond one row per part number | 21,887 |
| Source rows with negative on-hand quantity | 178 |
| Products where both minimum and maximum thresholds are missing/zero | 148 |
| Dated sales/usage history in this workbook | Not present |

## Import assumptions

- The workbook is a product/inventory snapshot, not transaction history. Do not train or claim a validated demand forecast from this workbook alone.
- Some part numbers appear on multiple source rows, including different price/markup/description variants. To avoid inflating stock by summing duplicated catalogue rows, the importer resolves on-hand inventory using the maximum non-negative source value per part number.
- Minimum and maximum thresholds are resolved to the maximum positive value per part number; unit cost and markup are summarized using medians of valid values. The data-quality note indicates repeated rows, stock disagreements, negative source stock, and missing/inconsistent thresholds for review.
- Negative source stock rows are not imported as negative available stock. Their existence is retained in the data-quality note and must be reconciled with the authoritative business system.
- Products without dated usage history get threshold-based expert rules only. Demand-derived reorder/safety-stock calculations and forecasts are shown only when suitable historical data exists.
- The source file represents one Hyundai body-shop customer; all additional body-shop customers and sales history in demo mode are synthetic examples.

These assumptions enable a reproducible demonstration but are not a substitute for source-system reconciliation before any operational use.
