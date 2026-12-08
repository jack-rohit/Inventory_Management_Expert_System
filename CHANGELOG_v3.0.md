# InventraAI v3.0 — Consolidated multi-item procurement and Intelligence workbench

## Consolidated PO correction
- Products selected from **Products Below Minimum** or **Inventory Intelligence** now create one multi-line PO per body shop, even if the selected product defaults point to different suppliers.
- Each line snapshots its supplier; mixed-vendor POs show the supplier on the preview, order detail and PDF. Supplier differences no longer create additional POs.
- Different body shops remain separate POs because each PO has a single receiving/delivery destination.
- The approval workflow accepts a mixed-vendor PO only when every line has an active supplier. Receiving continues to update the selected body shop inventory.
- PDF identifies a mixed-vendor PO as an internal consolidated planning/approval document, and advises confirming dispatch with each supplier separately.

## Inventory Intelligence tabs
- Added separate tabs for Actions & Forecast, Replenishment, Health & Risk, Scenario Simulation, Human Approval, Copilot, and Traditional vs Intelligence.
- Each tab summarizes its calculation approach and implementation status.
- Scenario controls estimate demand uplift, added supplier delay and unit-cost changes without changing inventory or creating POs.
- Copilot prototype supports transparent local filters, displays rule explanations and prepares an editable supplier follow-up draft; it does not send email or invoke a generative model.
- Limitations are called out: no external promotion/weather feeds, expiry-lot tracking, measured supplier delay risk or multi-echelon transfer optimization.
