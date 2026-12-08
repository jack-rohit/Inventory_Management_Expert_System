import sys
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from inventory_expert_system.rules import build_recommendations, calculate_safety_stock, calculate_reorder_point


def sample_inventory(**overrides):
    row = {
        "customer_id":"CUST-TEST", "customer_name":"Test Body Shop", "product_id":"P-001", "sku":"TEST-001",
        "product_name":"Test part", "category":"Fasteners", "on_hand":5, "reserved":0,
        "minimum_qty":8, "maximum_qty":100, "reorder_point":10, "lead_time_days":5,
        "unit_cost":10, "data_quality_note":"", "customer_markup":25
    }
    row.update(overrides)
    return pd.DataFrame([row])


def test_inventory_with_demand_history_is_flagged_for_replenishment():
    dates=pd.date_range("2026-01-01", periods=90, freq="D")
    history=pd.DataFrame({"customer_id":"CUST-TEST", "product_sku":"TEST-001", "date":dates, "sales_qty":[4,5,6,4,5,7,3]*12+[5,6,4,7,5,6]})
    rec=build_recommendations(sample_inventory(), history)
    assert rec.loc[0,"priority"] == "High"
    assert rec.loc[0,"recommended_order_qty"] > 0
    assert "lead-time demand" in rec.loc[0,"explanation"]


def test_no_history_uses_stock_thresholds_and_does_not_invent_forecast():
    rec=build_recommendations(sample_inventory(on_hand=2), pd.DataFrame())
    assert rec.loc[0,"risk_status"] == "Low Stock / Replenishment Required"
    assert rec.loc[0,"recommended_order_qty"] > 0
    assert pd.isna(rec.loc[0,"forecast_demand_30d_baseline"])
    assert "no dated demand history" in rec.loc[0,"explanation"]


def test_missing_thresholds_are_flagged():
    rec=build_recommendations(sample_inventory(on_hand=10, minimum_qty=0, maximum_qty=0, reorder_point=None), pd.DataFrame())
    assert rec.loc[0,"risk_status"] == "Thresholds Not Configured"
    assert rec.loc[0,"recommended_order_qty"] == 0


def test_inconsistent_thresholds_are_flagged():
    rec=build_recommendations(sample_inventory(minimum_qty=50, maximum_qty=20), pd.DataFrame())
    assert rec.loc[0,"risk_status"] == "Data Quality Review"


def test_inventory_formula_helpers():
    safety=calculate_safety_stock(2,4)
    assert safety == 7
    assert calculate_reorder_point(3,4,7) == 19
