import sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from inventory_expert_system.data_loader import normalize_source_excel


def test_source_import_reconciles_duplicate_parts_without_summing_stock():
    source = pd.DataFrame([
        {"NAME": "Test Body Shop", "CustomerNo": "123", "PART_NO": "P001", "Supplier": "Supplier A",
         "TEXT_VALUE": "Bolt", "MinimumQty": 5, "MaximumQTY": 30, "productCost": 10,
         "ProductOnhandQTYInventory": 8, "ProductMarkup": 20},
        {"NAME": "Test Body Shop", "CustomerNo": "123", "PART_NO": "P001", "Supplier": "Supplier A",
         "TEXT_VALUE": "Bolt", "MinimumQty": 5, "MaximumQTY": 30, "productCost": 12,
         "ProductOnhandQTYInventory": 11, "ProductMarkup": 25},
        {"NAME": "Test Body Shop", "CustomerNo": "123", "PART_NO": "P002", "Supplier": "Supplier A",
         "TEXT_VALUE": "Gloves", "MinimumQty": 0, "MaximumQTY": 0, "productCost": 15,
         "ProductOnhandQTYInventory": -2, "ProductMarkup": 0},
    ])
    result = normalize_source_excel(source)
    inv = result["inventory"].set_index("product_id")
    sku_by_id = result["products"].set_index("product_id")["sku"].to_dict()
    p1_id = next(pid for pid, sku in sku_by_id.items() if sku == "P001")
    p2_id = next(pid for pid, sku in sku_by_id.items() if sku == "P002")
    assert inv.loc[p1_id, "on_hand"] == 11  # maximum row value, not 8 + 11
    assert inv.loc[p1_id, "minimum_qty"] == 5
    assert inv.loc[p1_id, "maximum_qty"] == 30
    assert inv.loc[p2_id, "on_hand"] == 0  # negative source stock is not imported as available stock
    assert result["raw_rows"] == 3
    assert result["duplicate_rows_reconciled"] == 1
    assert result["negative_quantity_rows"] == 1
    assert result["threshold_gaps"] == 1
