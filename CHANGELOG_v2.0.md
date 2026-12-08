# Version 2.0 – Excel Cleaning, Stock Movement and Visibility

- Added multi-customer Excel upload with a clean-and-preview step before database import.
- Added mean, median, and mode imputation choices with data-quality reporting, exact duplicate removal, and IQR outlier review/treatment for selected numeric cost fields.
- Shared product catalogue records by SKU while preserving separate stock balances for each customer.
- Added local Admin, Manager, and Technician demo roles and customer visibility restrictions.
- Technician product usage now reduces on-hand quantity and writes a USAGE transaction with before/after balances.
- Replenishment receipts now increase on-hand quantity and update partial/full receipt status; over-receipts are rejected.
- Admin and Manager can view all customer inventory balances using the All customers filter, paginate all records, and export all filtered quantities.
- Re-imports no longer reset reserved quantities.
- Added automated tests for cleaning, multi-customer data, usage deduction, receipt addition, role visibility, and reservation preservation.
