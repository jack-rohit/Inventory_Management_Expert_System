import sys
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from inventory_expert_system.forecasting import forecast_product


def test_forecast_produces_model_metrics_and_requested_horizon():
    rng=np.random.default_rng(1)
    dates=pd.date_range("2025-01-01", periods=180, freq="D")
    y=np.maximum(0, 4 + 1.3*np.sin(2*np.pi*np.arange(len(dates))/7) + rng.normal(0,0.8,len(dates))).round().astype(int)
    result=forecast_product(pd.DataFrame({"date":dates,"sales_qty":y}), horizon=21)
    assert len(result["forecast"]) == 21
    assert result["forecast"]["forecast_demand"].ge(0).all()
    assert {"Model","Mean Absolute Error","Root Mean Squared Error","Mean Absolute Percentage Error (%)","Selected"}.issubset(result["metrics"].columns)
    assert result["metrics"]["Selected"].sum() == 1


def test_monthly_aggregate_history_is_forecast_as_monthly_periods():
    dates=pd.date_range("2025-01-01",periods=12,freq="MS")
    history=pd.DataFrame({"date":dates,"sales_qty":[10,12,9,11,14,13,15,12,16,14,18,17]})
    result=forecast_product(history,horizon=30)
    assert result["frequency"] == "monthly"
    assert result["forecast_periods"] == 1
    assert len(result["forecast"]) == 1
    assert result["forecast"]["date"].iloc[0] == pd.Timestamp("2026-01-01")
