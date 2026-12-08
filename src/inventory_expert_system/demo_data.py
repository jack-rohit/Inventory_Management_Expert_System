"""Generate deterministic, clearly labelled synthetic demonstration data."""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd

CUSTOMER_SPECS = [
    ("CUST-HYU", "Hyundai Body Shop - Demo", "Hyundai", "Pune", "Maharashtra", 0.0),
    ("CUST-TAT", "Tata Body Shop - Demo", "Tata", "Mumbai", "Maharashtra", 0.0),
    ("CUST-KIA", "Kia Service Centre - Demo", "Kia", "Bengaluru", "Karnataka", 0.0),
    ("CUST-MG", "MG Body Shop - Demo", "MG", "Hyderabad", "Telangana", 0.0),
    ("CUST-MAR", "Maruti Service Centre - Demo", "Maruti", "Nashik", "Maharashtra", 0.0),
    ("CUST-SUZ", "Suzuki Body Shop - Demo", "Suzuki", "Chennai", "Tamil Nadu", 0.0),
]
CATEGORY_NAMES = ["Automotive Consumables", "Fasteners", "Electrical", "Safety", "Tools", "Cleaning & Maintenance"]
PRODUCT_PREFIX = {"Automotive Consumables": "AC", "Fasteners": "FA", "Electrical": "EL", "Safety": "SF", "Tools": "TL", "Cleaning & Maintenance": "CM"}
PRODUCT_NAME_PARTS = {
    "Automotive Consumables": ["Brake Cleaner", "Thread Locker", "Panel Wipe", "Seam Sealer", "Adhesive", "Masking Tape", "Polishing Compound", "Rust Protection", "Assembly Paste", "Workshop Lubricant"],
    "Fasteners": ["Hex Bolt", "Flange Nut", "Washer Set", "Self-Tapping Screw", "Rivet", "Clip Fastener", "Threaded Rod", "Lock Nut", "Panel Clip", "Screw Assortment"],
    "Electrical": ["Cable Tie", "Fuse Kit", "Connector Set", "Insulation Tape", "Terminal", "Wire Loom", "Relay", "Heat Shrink Tube", "Electrical Cleaner", "Wiring Clip"],
    "Safety": ["Nitrile Gloves", "Safety Glasses", "Dust Mask", "Ear Protection", "Hi-Vis Vest", "Face Shield", "Absorbent Pad", "Safety Sign", "Protective Sleeve", "First Aid Refill"],
    "Tools": ["Socket Set", "Trim Removal Tool", "Torque Bit Set", "Hand Riveter", "Panel Tool", "Measuring Gauge", "Inspection Mirror", "Pliers", "Torque Wrench", "Applicator Gun"],
    "Cleaning & Maintenance": ["Microfibre Cloth", "Degreaser", "Surface Cleaner", "Detailing Brush", "Shop Towel", "Glass Cleaner", "Cleaning Pad", "Wash Sponge", "Maintenance Spray", "Absorbent Granules"],
}
SUPPLIER_SPECS = [
    ("SUP-WURTH", "Wurth India Limited", "support@wurth.example", "+91-20-0000-0001", 7, "Pune"),
    ("SUP-AUTO", "AutoParts India", "sales@autoparts.example", "+91-20-0000-0002", 5, "Mumbai"),
    ("SUP-MOTO", "MotoSupply Wholesale", "orders@motosupply.example", "+91-80-0000-0003", 9, "Bengaluru"),
    ("SUP-INDUS", "Industrial Fasteners Co.", "sales@fasteners.example", "+91-40-0000-0004", 12, "Hyderabad"),
    ("SUP-SAFE", "SafeWork Supplies", "help@safework.example", "+91-44-0000-0005", 4, "Chennai"),
]


def generate_demo_files(output_dir: str | Path, seed: int = 20261024, history_days: int = 90) -> None:
    """Create the CSV files used by the app; all generated values are synthetic."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    today = pd.Timestamp.today().normalize()
    dates = pd.date_range(end=today, periods=history_days, freq="D")

    customers = []
    for cid, name, brand, city, state, markup in CUSTOMER_SPECS:
        customers.append({
            "customer_id": cid, "customer_name": name, "brand": brand,
            "address": f"{int(rng.integers(10, 999))} Sample Industrial Road",
            "city": city, "state": state, "postal_code": f"{int(rng.integers(100000, 999999))}",
            "country": "India", "email": f"inventory.{brand.lower().replace(' ', '')}@example.test",
            "phone": f"+91-90000{int(rng.integers(10000, 99999))}",
            "markup_percent": markup, "status": "Active", "source_type": "Synthetic demo data"
        })
    customer_df = pd.DataFrame(customers)

    suppliers = []
    for sid, name, email, phone, lead_time, city in SUPPLIER_SPECS:
        suppliers.append({"supplier_id": sid, "supplier_name": name, "contact_name": "Demo Supplier Contact",
                          "email": email, "phone": phone, "lead_time_days": lead_time, "city": city,
                          "status": "Active", "source_type": "Synthetic demo data"})
    supplier_df = pd.DataFrame(suppliers)

    products = []
    idx = 0
    for cat in CATEGORY_NAMES:
        for n in range(1, 17):
            idx += 1
            namepart = PRODUCT_NAME_PARTS[cat][(n - 1) % len(PRODUCT_NAME_PARTS[cat])]
            product_name = f"{namepart} {n:02d}"
            supplier = SUPPLIER_SPECS[int(rng.integers(0, len(SUPPLIER_SPECS)))][0]
            cost = float([1, 2, 5, 10, 20][(idx - 1) % 5])
            markup = 0.0
            products.append({
                "product_id": f"PROD-{idx:04d}", "sku": f"DEMO-{idx:04d}",
                "product_name": product_name, "description": f"Demo {cat.lower()} item for inventory planning",
                "oem_number": f"OEM-{idx:06d}", "category": cat, "supplier_id": supplier,
                "unit_cost": cost, "default_markup": markup, "unit": "each", "status": "Active",
                "data_source": "Synthetic demo data"
            })
    product_df = pd.DataFrame(products)

    inventory_rows, sales_rows = [], []
    for cust_i, cust in customer_df.iterrows():
        selected = rng.choice(product_df.index.to_numpy(), size=60, replace=False)
        for pair_i, prod_idx in enumerate(selected):
            prod = product_df.iloc[int(prod_idx)]
            base_daily = float(np.clip(rng.lognormal(mean=0.20, sigma=0.75), 0.08, 6.0))
            cust_factor = float(rng.uniform(0.75, 1.30))
            trend = float(rng.uniform(-0.00035, 0.00065))
            cat_phase = CATEGORY_NAMES.index(prod["category"]) * 0.6
            sales_values = []
            for day_i, day in enumerate(dates):
                weekly_factor = [1.10, 1.08, 1.05, 1.02, 1.0, 0.76, 0.62][day.dayofweek]
                yearly_factor = 1.0 + 0.16 * np.sin(2 * np.pi * day.dayofyear / 365.25 + cat_phase)
                promo = int(rng.random() < 0.035)
                promo_factor = 1.55 if promo else 1.0
                rate = max(0.02, base_daily * cust_factor * weekly_factor * yearly_factor * (1 + trend * day_i) * promo_factor)
                qty = int(rng.poisson(rate))
                sales_values.append(qty)
                sales_rows.append({"customer_id": cust["customer_id"], "product_sku": prod["sku"],
                                   "date": day.strftime("%Y-%m-%d"), "sales_qty": qty, "promotion_flag": promo,
                                   "data_source": "Synthetic demo data"})
            last30 = np.array(sales_values[-30:], dtype=float)
            avg30 = float(last30.mean())
            std30 = float(last30.std(ddof=1)) if len(last30) > 1 else 0.0
            lead_time = int(SUPPLIER_SPECS[[x[0] for x in SUPPLIER_SPECS].index(prod["supplier_id"])][4])
            safety = int(np.ceil(1.645 * std30 * np.sqrt(lead_time)))
            rop = max(1, int(np.ceil(avg30 * lead_time + safety)))
            min_qty = max(1, int(np.ceil(rop * 0.8)))
            max_qty = max(min_qty + 5, int(np.ceil(rop + avg30 * 24)))
            if pair_i % 17 == 0:
                on_hand = max(0, int(rop * 0.18))
            elif pair_i % 13 == 0:
                on_hand = max_qty + int(rng.integers(10, 70))
            elif pair_i % 19 == 0:
                on_hand = 0
            else:
                on_hand = int(rng.integers(max(0, int(rop * 0.45)), max(int(rop + 1), max_qty + 1)))
            reserved = min(on_hand, int(rng.integers(0, max(1, min(8, on_hand + 1)))))
            inventory_rows.append({
                "customer_id": cust["customer_id"], "product_id": prod["product_id"],
                "on_hand": on_hand, "reserved": reserved, "minimum_qty": min_qty,
                "maximum_qty": max_qty, "reorder_point": rop, "lead_time_days": lead_time,
                "markup_percent": float(cust["markup_percent"]), "target_qty": max_qty,
                "source_rows": 1, "data_quality_note": "", "avg_daily_demand_hint": round(avg30, 3)
            })
    inv_df = pd.DataFrame(inventory_rows)
    history_df = pd.DataFrame(sales_rows)

    customer_df.to_csv(output_dir / "customers.csv", index=False)
    supplier_df.to_csv(output_dir / "suppliers.csv", index=False)
    product_df.to_csv(output_dir / "products.csv", index=False)
    inv_df.to_csv(output_dir / "inventory.csv", index=False)
    history_df.to_csv(output_dir / "sales_history.csv", index=False)

    # Usage examples are optional seed data for reports, kept separate from live SQLite transactions.
    (output_dir / "README_DATA.txt").write_text(
        "SYNTHETIC DEMONSTRATION DATA\n\n"
        "These CSV files are generated for the MBA prototype and are not actual customer records.\n"
        f"The sales history contains {history_days} days per demo customer/product combination.\n"
        "The supplied DATA.xlsx is separate source data and contains inventory/catalog fields without dated sales history.\n",
        encoding="utf-8"
    )


if __name__ == "__main__":
    from .config import DEMO_DATA_DIR
    generate_demo_files(DEMO_DATA_DIR)
    print(f"Demo data generated in {DEMO_DATA_DIR}")
