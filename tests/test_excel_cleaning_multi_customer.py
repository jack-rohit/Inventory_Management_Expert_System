import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from inventory_expert_system.data_loader import clean_excel_data, normalize_source_excel


def sample_multicustomer():
    return pd.DataFrame([
        {"NAME": "Hyundai Body Shop", "CustomerNo": "101", "PART_NO": "000A", "Supplier": "Supplier A",
         "TEXT_VALUE": "Brake Bolt", "MinimumQty": "5", "MaximumQTY": "20", "productCost": "10",
         "ProductOnhandQTYInventory": "8", "ProductMarkup": "20"},
        {"NAME": "Hyundai Body Shop", "CustomerNo": "101", "PART_NO": "000A", "Supplier": "Supplier A",
         "TEXT_VALUE": "Brake Bolt", "MinimumQty": "5", "MaximumQTY": "20", "productCost": "12",
         "ProductOnhandQTYInventory": "9", "ProductMarkup": "25"},
        {"NAME": "Tata Body Shop", "CustomerNo": "102", "PART_NO": "000A", "Supplier": "Supplier A",
         "TEXT_VALUE": "Brake Bolt", "MinimumQty": "3", "MaximumQTY": "15", "productCost": "10",
         "ProductOnhandQTYInventory": "4", "ProductMarkup": "15"},
        {"NAME": "Tata Body Shop", "CustomerNo": "102", "PART_NO": "000B", "Supplier": "Supplier B",
         "TEXT_VALUE": "Safety Gloves", "MinimumQty": None, "MaximumQTY": "25", "productCost": "bad",
         "ProductOnhandQTYInventory": None, "ProductMarkup": None},
    ])


def test_cleaning_reports_imputation_and_missing_physical_stock():
    cleaned, report = clean_excel_data(sample_multicustomer(), numeric_strategy="median", on_hand_strategy="zero")
    assert report["raw_rows"] == 4
    assert report["customer_count"] == 2
    assert report["distinct_sku_count"] == 2
    assert report["invalid_numeric_values"]["productCost"] == 1
    assert cleaned["ProductOnhandQTYInventory"].iloc[-1] == 0
    assert bool(cleaned["__source_missing_on_hand"].iloc[-1]) is True
    assert report["imputed_numeric"]["MinimumQty"] == 0  # stock policy thresholds remain missing for review by default


def test_multi_customer_import_keeps_separate_balances_for_shared_sku():
    cleaned, report = clean_excel_data(sample_multicustomer())
    normalized = normalize_source_excel(cleaned, already_cleaned=True)
    assert normalized["customers"]["customer_name"].nunique() == 2
    assert len(normalized["products"]) == 2
    assert len(normalized["inventory"]) == 3
    shared = normalized["inventory"].merge(normalized["products"][["product_id", "sku"]], on="product_id")
    shared = shared[shared["sku"].eq("000A")]
    assert len(shared) == 2
    assert sorted(shared["on_hand"].tolist()) == [4.0, 9.0]
    assert normalized["duplicate_rows_reconciled"] == 1
    assert normalized["missing_on_hand_rows"] == 1


def test_cleaning_mean_mode_median_supported():
    df = sample_multicustomer()
    for strategy in ["mean", "median", "mode"]:
        cleaned, _ = clean_excel_data(df, numeric_strategy=strategy, threshold_strategy=strategy, on_hand_strategy="zero")
        assert cleaned["MinimumQty"].isna().sum() == 0
        assert cleaned["productCost"].isna().sum() == 0


def test_normalized_excel_import_stores_customer_specific_inventory(tmp_path, monkeypatch):
    from inventory_expert_system import database as db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "multi_customer_import.db")
    db.initialize_database(seed_demo=False)
    cleaned, quality = clean_excel_data(sample_multicustomer())
    normalized = normalize_source_excel(cleaned, already_cleaned=True)
    normalized.update({"source_name": "multi-customer-test.xlsx", "raw_rows": quality["raw_rows"],
                       "cleaned_rows": quality["cleaned_rows"]})

    summary = db.import_normalized_dataset(normalized, imported_by="test-admin")
    imported = db.get_inventory()
    shared_sku = imported[imported.sku.eq("000A")].sort_values("customer_name")

    assert summary["distinct_customers"] == 2
    assert summary["distinct_inventory_records"] == 3
    assert len(shared_sku) == 2
    assert sorted(shared_sku.on_hand.tolist()) == [4.0, 9.0]


def test_relational_null_cleaning_across_sheets_and_zero_stock_policy():
    from inventory_expert_system.relational_import import clean_relational_frames

    frames = {
        "Inventory": pd.DataFrame({"CustomerID": ["C1", "C1"], "ProductID": ["P1", "P2"],
                                   "OnHandQty": [0, None], "MinimumQty": [4, None], "ReservedQty": [0, None]}),
        "Products": pd.DataFrame({"ProductID": ["P1", "P2"], "Category": ["Body", None],
                                  "UnitCost": [10.0, None], "SKU_PartNumber": ["0001", "0002"]}),
    }
    kept, report = clean_relational_frames(frames, numeric_strategy="median", categorical_strategy="mode")
    assert kept["Inventory"]["OnHandQty"].iloc[0] == 0  # valid stockout is preserved by default
    assert kept["Inventory"]["OnHandQty"].iloc[1] == 0  # missing stock defaults from median of known values (zero)
    assert kept["Products"]["UnitCost"].iloc[1] == 10.0
    assert kept["Products"]["Category"].iloc[1] == "Body"
    assert "CustomerID" not in report["sheets"]["Inventory"]["numeric_imputed"]  # keys are never imputed

    replaced, _ = clean_relational_frames(frames, numeric_strategy="median", zero_on_hand_as_missing=True)
    # Here the only known non-zero value is absent; all stock becomes unresolved, so it stays null
    assert pd.isna(replaced["Inventory"]["OnHandQty"].iloc[0])
