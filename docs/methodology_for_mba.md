# Suggested Methodology for MBA AIML Report

1. Identify stockout, excess inventory and replenishment decision requirements.
2. Inspect the supplied inventory snapshot and document data-quality issues.
3. Import multiple customers and map their separate product inventory balances.
4. Clean source data using appropriate numeric and categorical imputation, IQR outlier review, text normalization and duplicate handling; retain a preview and import only after review.
5. Define transparent business rules and document inventory terms.
6. Use synthetic, labelled demo demand history to develop and test the forecasting pipeline where real dated history is unavailable.
7. Implement product usage as an inventory transaction that deducts the consumed quantity.
8. Implement order receipt as an inventory transaction that adds the received quantity and updates the order-line receipt balance.
9. Apply Admin, Manager and Technician views: Admin/Manager can inspect all customer quantities; Technicians can record usage for their assigned body shop.
10. Test import, cleaning, role assignment, stock usage, partial/full receipts, duplicate receipts and inventory calculations.
11. Report recommendation correctness against expected outcomes, plus forecasting accuracy where dated demand history exists.
12. State limitations and distinguish synthetic demonstration results from actual customer findings.

## Data integrity principles

- Keep one product catalogue identity per SKU and one inventory balance per customer + SKU.
- Do not sum duplicate snapshot lines unless a source-system rule confirms they are separate physical stock.
- Do not statistically invent on-hand quantities or min/max stock policy by default.
- Record each usage and receipt with before/after quantity and an audit actor.
- Block consumption above available stock by default; any negative-stock exception is an administrator-only override in the local prototype.
