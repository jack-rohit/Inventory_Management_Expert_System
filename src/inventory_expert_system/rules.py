"""Explainable inventory rules and recommendation calculations."""
from __future__ import annotations
import math
import numpy as np
import pandas as pd
from .config import SERVICE_LEVEL_Z, DEFAULT_LEAD_TIME_DAYS, DEFAULT_REVIEW_PERIOD_DAYS


def _num(value, default=0.0) -> float:
    try:
        if pd.isna(value):
            return float(default)
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _text(value) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def calculate_safety_stock(daily_demand_std: float, lead_time_days: int, z: float = SERVICE_LEVEL_Z) -> int:
    """Approximate safety stock under independent daily demand and a fixed lead time."""
    std = max(0.0, float(daily_demand_std or 0))
    lead = max(1, int(lead_time_days or DEFAULT_LEAD_TIME_DAYS))
    return int(math.ceil(max(0.0, z) * std * math.sqrt(lead)))


def calculate_reorder_point(avg_daily_demand: float, lead_time_days: int, safety_stock: float) -> int:
    lead_demand = max(0.0, float(avg_daily_demand or 0)) * max(1, int(lead_time_days or DEFAULT_LEAD_TIME_DAYS))
    return int(math.ceil(lead_demand + max(0.0, float(safety_stock or 0))))


def _demand_stats(history: pd.DataFrame) -> pd.DataFrame:
    if history is None or history.empty:
        return pd.DataFrame(columns=["customer_id", "product_sku", "avg_daily_demand_30d", "std_daily_demand_30d", "avg_daily_demand_7d", "avg_daily_demand_prev7d", "history_days"])
    h = history.copy()
    h["date"] = pd.to_datetime(h["date"], errors="coerce")
    h["sales_qty"] = pd.to_numeric(h["sales_qty"], errors="coerce").fillna(0).clip(lower=0)
    h = h.dropna(subset=["date", "customer_id", "product_sku"])
    if h.empty:
        return pd.DataFrame(columns=["customer_id", "product_sku", "avg_daily_demand_30d", "std_daily_demand_30d", "avg_daily_demand_7d", "avg_daily_demand_prev7d", "history_days"])
    is_monthly_aggregate = ("data_source" in h.columns and
        h["data_source"].astype(str).str.contains("monthly consumption history", case=False, na=False).any())
    if is_monthly_aggregate:
        h["month"] = h["date"].dt.to_period("M")
        monthly = h.groupby(["customer_id", "product_sku", "month"], as_index=False)["sales_qty"].sum()
        monthly["days_in_month"] = monthly["month"].dt.days_in_month
        monthly["daily_rate"] = monthly["sales_qty"] / monthly["days_in_month"].clip(lower=1)
        latest = monthly["month"].max()
        last3 = monthly[monthly["month"] >= latest - 2]
        out = last3.groupby(["customer_id", "product_sku"])["daily_rate"].agg(
            avg_daily_demand_30d="mean", std_daily_demand_30d="std").reset_index()
        out["std_daily_demand_30d"] = out["std_daily_demand_30d"].fillna(0)
        out["avg_daily_demand_7d"] = out["avg_daily_demand_30d"]
        out["avg_daily_demand_prev7d"] = out["avg_daily_demand_30d"]
        counts = last3.groupby(["customer_id", "product_sku"]).size().rename("months_observed").reset_index()
        out = out.merge(counts, on=["customer_id", "product_sku"], how="left")
        out["history_days"] = out["months_observed"].fillna(0).astype(int) * 30
        return out.drop(columns=["months_observed"])
    as_of = h["date"].max().normalize()
    last30 = h[h["date"] >= as_of - pd.Timedelta(days=29)]
    last7 = h[h["date"] >= as_of - pd.Timedelta(days=6)]
    prev7 = h[(h["date"] >= as_of - pd.Timedelta(days=13)) & (h["date"] < as_of - pd.Timedelta(days=6))]
    keys = ["customer_id", "product_sku"]
    a = last30.groupby(keys)["sales_qty"].agg(avg_daily_demand_30d="mean", std_daily_demand_30d="std", history_days="count").reset_index()
    b = last7.groupby(keys)["sales_qty"].mean().rename("avg_daily_demand_7d").reset_index()
    c = prev7.groupby(keys)["sales_qty"].mean().rename("avg_daily_demand_prev7d").reset_index()
    out = a.merge(b, on=keys, how="left").merge(c, on=keys, how="left")
    out["std_daily_demand_30d"] = out["std_daily_demand_30d"].fillna(0)
    return out


def build_recommendations(inventory: pd.DataFrame, history: pd.DataFrame | None = None,
                          open_orders: pd.DataFrame | None = None, review_period_days: int = DEFAULT_REVIEW_PERIOD_DAYS,
                          z: float = SERVICE_LEVEL_Z) -> pd.DataFrame:
    """Return product-level inventory recommendations with human-readable reasons.

    If time-series data is available, the system uses recent demand statistics to calculate
    lead-time demand and a safety-stock-based reorder point. Without history (as in DATA.xlsx),
    it falls back to explicitly configured inventory thresholds and flags missing configuration.
    """
    if inventory is None or inventory.empty:
        return pd.DataFrame()
    inv = inventory.copy()
    for col in ["on_hand", "reserved", "minimum_qty", "maximum_qty", "reorder_point", "lead_time_days", "unit_cost"]:
        if col not in inv.columns:
            inv[col] = 0
    if "product_id" not in inv or "customer_id" not in inv:
        raise ValueError("Inventory data must include customer_id and product_id.")
    inv["on_hand"] = pd.to_numeric(inv["on_hand"], errors="coerce").fillna(0)
    inv["reserved"] = pd.to_numeric(inv["reserved"], errors="coerce").fillna(0).clip(lower=0)
    inv["minimum_qty"] = pd.to_numeric(inv["minimum_qty"], errors="coerce").fillna(0).clip(lower=0)
    inv["maximum_qty"] = pd.to_numeric(inv["maximum_qty"], errors="coerce").fillna(0).clip(lower=0)
    inv["reorder_point"] = pd.to_numeric(inv["reorder_point"], errors="coerce")
    inv["lead_time_days"] = pd.to_numeric(inv["lead_time_days"], errors="coerce").fillna(DEFAULT_LEAD_TIME_DAYS).clip(lower=1)
    inv["sku"] = inv.get("sku", inv["product_id"]).astype(str)
    inv["data_quality_note"] = inv.get("data_quality_note", "").fillna("").astype(str) if isinstance(inv.get("data_quality_note", ""), pd.Series) else ""

    stats = _demand_stats(history)
    if not stats.empty:
        inv = inv.merge(stats, left_on=["customer_id", "sku"], right_on=["customer_id", "product_sku"], how="left")
    else:
        for c in ["avg_daily_demand_30d", "std_daily_demand_30d", "avg_daily_demand_7d", "avg_daily_demand_prev7d", "history_days"]:
            inv[c] = np.nan
    inv.drop(columns=["product_sku"], errors="ignore", inplace=True)

    if open_orders is not None and not open_orders.empty:
        inv = inv.merge(open_orders[["customer_id", "product_id", "on_order"]], on=["customer_id", "product_id"], how="left")
    if "on_order" not in inv:
        inv["on_order"] = 0.0
    inv["on_order"] = pd.to_numeric(inv["on_order"], errors="coerce").fillna(0).clip(lower=0)

    results = []
    for row in inv.to_dict("records"):
        on_hand = _num(row.get("on_hand"))
        reserved = _num(row.get("reserved"))
        available = max(0.0, on_hand - reserved)
        min_qty = _num(row.get("minimum_qty"))
        max_qty = _num(row.get("maximum_qty"))
        lead = max(1, int(_num(row.get("lead_time_days"), DEFAULT_LEAD_TIME_DAYS)))
        on_order = _num(row.get("on_order"))
        inventory_position = available + on_order
        avg_daily = _num(row.get("avg_daily_demand_30d"), 0)
        std_daily = _num(row.get("std_daily_demand_30d"), 0)
        history_days = int(_num(row.get("history_days"), 0))
        has_history = history_days >= 14  # Enough for basic demand-based rules; forecasting models have stricter minimums.
        lead_demand = avg_daily * lead if has_history else np.nan
        safety = calculate_safety_stock(std_daily, lead, z) if has_history else np.nan
        calculated_rop = calculate_reorder_point(avg_daily, lead, safety) if has_history else np.nan
        explicit_rop = _num(row.get("reorder_point"), 0)
        if has_history:
            threshold_values = [v for v in [explicit_rop, min_qty, calculated_rop] if not pd.isna(v) and v > 0]
            reorder_used = max(threshold_values) if threshold_values else 0
            target = max_qty if max_qty > reorder_used else max(reorder_used + math.ceil(avg_daily * review_period_days), reorder_used + 1)
            forecast_30 = avg_daily * 30
            days_supply = available / avg_daily if avg_daily > 0 else np.inf
        else:
            # For the supplied stock snapshot, don't invent demand or forecast values.
            reorder_used = explicit_rop if explicit_rop > 0 else min_qty
            forecast_30 = np.nan
            days_supply = np.nan
            if max_qty > 0 and max_qty >= reorder_used:
                target = max_qty
            elif reorder_used > 0:
                target = reorder_used
            else:
                target = np.nan

        quality_note = _text(row.get("data_quality_note"))
        bad_thresholds = max_qty > 0 and min_qty > 0 and max_qty < min_qty
        negative_source_stock = on_hand < 0
        action = "No immediate action"
        status = "Normal"
        priority = "Low"
        explanation = "Inventory is within the configured policy thresholds."
        order_qty = 0
        excess_qty = max(0.0, available - max_qty) if max_qty > 0 else 0.0

        if negative_source_stock:
            status, priority = "Data Quality Review", "High"
            action = "Investigate negative source stock"
            explanation = "The recorded on-hand quantity is negative. Validate the source inventory and reconcile stock transactions before relying on replenishment calculations."
        elif "verify threshold units/policy" in quality_note.lower():
            status, priority = "Data Quality Review", "Medium"
            action = "Validate unusual minimum quantity"
            explanation = "The configured minimum quantity is unusually high relative to the maximum quantity or the maximum is not configured. Verify the unit and business threshold before accepting a replenishment quantity."
        elif bad_thresholds:
            status, priority = "Data Quality Review", "High"
            action = "Correct minimum/maximum thresholds"
            explanation = "Configured maximum quantity is lower than minimum quantity. Correct the policy thresholds before calculating a reliable order quantity."
        elif has_history:
            if max_qty > 0 and available > max_qty:
                status, priority = "Potential Excess Inventory", "Medium"
                action = "Review excess stock"
                explanation = f"Available stock ({available:g}) exceeds the configured maximum ({max_qty:g}). Review demand and purchasing before ordering more."
            elif available < lead_demand:
                status, priority = "High Stockout Risk", "High"
                action = "Urgent replenishment review"
                explanation = f"Available stock ({available:g}) is below estimated lead-time demand ({lead_demand:.1f}) for {lead} days. Estimated safety stock is {safety:.0f} units."
            elif available < reorder_used:
                status, priority = "Replenishment Required", "High" if available <= 0 else "Medium"
                action = "Create replenishment order" if inventory_position < target else "Follow up existing order"
                order_qty = max(0, int(math.ceil((target or 0) - inventory_position)))
                explanation = f"Available stock ({available:g}) is below the effective reorder point ({reorder_used:g}); estimated lead-time demand is {lead_demand:.1f} and safety stock is {safety:.0f}."
            elif avg_daily > 0 and days_supply < lead * 1.25:
                status, priority = "Stock Risk: Monitor", "Medium"
                action = "Monitor and review replenishment"
                explanation = f"Estimated days of supply ({days_supply:.1f}) is close to supplier lead time ({lead} days)."
                order_qty = max(0, int(math.ceil((target or 0) - inventory_position))) if inventory_position < reorder_used else 0
            elif avg_daily > 0 and (row.get("avg_daily_demand_7d") or 0) > (_num(row.get("avg_daily_demand_prev7d"), 0) * 1.5 + 0.1):
                status, priority = "Demand Increasing", "Medium"
                action = "Review upcoming demand"
                explanation = "Recent 7-day average demand is meaningfully higher than the preceding 7-day average. Check whether the change is sustained."
            else:
                status, priority = "Normal", "Low"
                action = "Continue monitoring"
                explanation = f"Available stock ({available:g}) covers the calculated reorder threshold ({reorder_used:g}) under current demand estimates."
            if order_qty == 0 and status in {"High Stockout Risk", "Replenishment Required", "Stock Risk: Monitor"} and inventory_position < (target or 0):
                order_qty = max(0, int(math.ceil((target or 0) - inventory_position)))
        else:
            if max_qty > 0 and available > max_qty:
                status, priority = "Potential Excess Inventory", "Medium"
                action = "Review excess stock"
                explanation = f"Available stock ({available:g}) exceeds maximum quantity ({max_qty:g}). No dated demand history is available to estimate whether this stock is excessive relative to future demand."
            elif min_qty > 0 and available < min_qty:
                status = "Low Stock / Replenishment Required"
                priority = "High" if available <= 0 or available < min_qty * 0.5 else "Medium"
                action = "Replenishment review"
                target = max_qty if max_qty > min_qty else min_qty
                order_qty = max(0, int(math.ceil(target - inventory_position)))
                explanation = f"Available stock ({available:g}) is below the configured minimum quantity ({min_qty:g}). The supplied dataset contains no dated demand history, so this recommendation uses stock thresholds only."
            elif min_qty == 0 and max_qty == 0:
                status, priority = "Thresholds Not Configured", "Medium"
                action = "Configure inventory thresholds"
                explanation = "No dated demand history and no minimum/maximum stock thresholds are available for this item. Configure a reorder policy before recommending an order quantity."
            else:
                status, priority = "Within Thresholds (Rule-Based)", "Low"
                action = "Continue monitoring"
                explanation = "The item is within the configured threshold rules. Demand-based risk cannot be assessed until dated product-usage or sales history is available."

        if quality_note:
            explanation += " Source data note: " + quality_note
        if not has_history:
            explanation += " Forecast status: no dated demand history is available for this customer/product pair."

        result = dict(row)
        result.update({
            "available_qty": round(available, 2), "inventory_position": round(inventory_position, 2),
            "average_daily_demand": round(avg_daily, 3) if has_history else np.nan,
            "forecast_demand_30d_baseline": round(forecast_30, 1) if has_history else np.nan,
            "lead_time_demand": round(lead_demand, 1) if has_history else np.nan,
            "safety_stock_calculated": int(safety) if has_history else np.nan,
            "calculated_reorder_point": int(calculated_rop) if has_history else np.nan,
            "effective_reorder_point": round(reorder_used, 1) if reorder_used > 0 else np.nan,
            "days_of_supply": round(days_supply, 1) if has_history and np.isfinite(days_supply) else np.nan,
            "recommended_target_stock": round(target, 1) if not pd.isna(target) else np.nan,
            "recommended_order_qty": int(order_qty), "excess_qty": round(excess_qty, 1),
            "demand_history_available": has_history, "history_days": history_days,
            "risk_status": status, "priority": priority, "recommended_action": action,
            "explanation": explanation
        })
        results.append(result)

    out = pd.DataFrame(results)
    priority_order = {"High": 0, "Medium": 1, "Low": 2}
    out["_priority_sort"] = out["priority"].map(priority_order).fillna(3)
    out.sort_values(["_priority_sort", "recommended_order_qty", "sku"], ascending=[True, False, True], inplace=True)
    out.drop(columns=["_priority_sort"], inplace=True)
    return out.reset_index(drop=True)
