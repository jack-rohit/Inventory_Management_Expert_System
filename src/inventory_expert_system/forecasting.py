"""Demand forecasting models and time-ordered evaluation."""
from __future__ import annotations
import warnings
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error
from .config import FORECAST_HORIZON_DAYS, MIN_HISTORY_DAYS_FOR_ML

try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
except Exception:  # pragma: no cover - explicit fallback in environments without statsmodels
    ExponentialSmoothing = None


def _clean_history(history: pd.DataFrame) -> pd.DataFrame:
    if history is None or history.empty:
        raise ValueError("No dated demand history is available for this product.")
    df = history.copy()
    if "date" not in df.columns or "sales_qty" not in df.columns:
        raise ValueError("History must contain 'date' and 'sales_qty' columns.")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["sales_qty"] = pd.to_numeric(df["sales_qty"], errors="coerce")
    df = df.dropna(subset=["date", "sales_qty"])
    df["sales_qty"] = df["sales_qty"].clip(lower=0)
    if df.empty:
        raise ValueError("History does not contain valid dates and demand quantities.")
    df = df.groupby("date", as_index=False)["sales_qty"].sum().sort_values("date")
    gaps = df["date"].sort_values().diff().dt.days.dropna()
    monthly = bool(len(gaps) >= 5 and 24 <= float(gaps.median()) <= 40)
    if monthly:
        df["date"] = df["date"].dt.to_period("M").dt.to_timestamp()
        df = df.groupby("date", as_index=False)["sales_qty"].sum().sort_values("date")
        df = df.set_index("date").asfreq("MS", fill_value=0).reset_index()
        if len(df) < 8:
            raise ValueError("At least 8 monthly demand observations are required for a monthly baseline forecast.")
        df.attrs["frequency"] = "monthly"
    else:
        df = df.set_index("date").asfreq("D", fill_value=0).reset_index()
        if len(df) < 14:
            raise ValueError("At least 14 days of dated demand history are required for a daily baseline forecast.")
        df.attrs["frequency"] = "daily"
    return df


def _features(values: list[float] | np.ndarray, index: int, target_date: pd.Timestamp) -> dict:
    vals = list(map(float, values))
    if len(vals) == 0:
        vals = [0.0]
    dow = target_date.dayofweek
    doy = target_date.dayofyear
    return {
        "lag_1": vals[-1],
        "lag_7": vals[-7] if len(vals) >= 7 else float(np.mean(vals)),
        "lag_14": vals[-14] if len(vals) >= 14 else float(np.mean(vals)),
        "lag_28": vals[-28] if len(vals) >= 28 else float(np.mean(vals)),
        "rolling_mean_7": float(np.mean(vals[-7:])),
        "rolling_mean_28": float(np.mean(vals[-28:])),
        "rolling_std_28": float(np.std(vals[-28:], ddof=1)) if len(vals[-28:]) > 1 else 0.0,
        "day_of_week": dow,
        "month": target_date.month,
        "day_of_year_sin": float(np.sin(2 * np.pi * doy / 365.25)),
        "day_of_year_cos": float(np.cos(2 * np.pi * doy / 365.25)),
        "time_index": index,
    }


def _feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    vals = df["sales_qty"].astype(float).tolist()
    feats = []
    for i, row in enumerate(df.itertuples(index=False)):
        feats.append(_features(vals[:i], i, pd.Timestamp(row.date)))
    return pd.DataFrame(feats, index=df.index)


def _recursive_predict(model, history_values: list[float], future_dates: pd.DatetimeIndex) -> np.ndarray:
    values = list(map(float, history_values))
    predictions = []
    for future_date in future_dates:
        features = pd.DataFrame([_features(values, len(values), pd.Timestamp(future_date))])
        prediction = max(0.0, float(model.predict(features)[0]))
        predictions.append(prediction)
        values.append(prediction)
    return np.array(predictions, dtype=float)


def _fit_exponential(series: pd.Series, frequency: str = "daily"):
    if ExponentialSmoothing is None:
        return None
    vals = series.astype(float).to_numpy()
    if frequency == "monthly":
        if len(vals) >= 24:
            model = ExponentialSmoothing(vals, trend="add", seasonal="add", seasonal_periods=12, initialization_method="estimated")
        else:
            model = ExponentialSmoothing(vals, trend="add" if len(vals) >= 8 else None, seasonal=None, initialization_method="estimated")
    elif len(vals) < 28:
        model = ExponentialSmoothing(vals, trend=None, seasonal=None, initialization_method="estimated")
    else:
        model = ExponentialSmoothing(vals, trend="add", seasonal="add", seasonal_periods=7, initialization_method="estimated")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return model.fit(optimized=True, remove_bias=False)


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> dict:
    actual = np.asarray(actual, dtype=float)
    predicted = np.clip(np.asarray(predicted, dtype=float), 0, None)
    mae = float(mean_absolute_error(actual, predicted))
    rmse = float(np.sqrt(mean_squared_error(actual, predicted)))
    nonzero = np.abs(actual) > 1e-8
    mape = float(np.mean(np.abs((actual[nonzero] - predicted[nonzero]) / actual[nonzero])) * 100) if nonzero.any() else np.nan
    return {"Mean Absolute Error": round(mae, 3), "Root Mean Squared Error": round(rmse, 3),
            "Mean Absolute Percentage Error (%)": round(mape, 2) if np.isfinite(mape) else np.nan,
            "Non-zero test days": int(nonzero.sum())}


def forecast_product(history: pd.DataFrame, horizon: int = FORECAST_HORIZON_DAYS) -> dict:
    """Compare models on a chronological holdout and forecast the next `horizon` days.

    The holdout evaluation is multi-step from a single cutoff, avoiding random splitting.
    The model with the lowest Root Mean Squared Error is selected among successful models.
    """
    df = _clean_history(history)
    frequency = df.attrs.get("frequency", "daily")
    y = df["sales_qty"].astype(float).reset_index(drop=True)
    n = len(y)
    if frequency == "monthly":
        test_len = min(3, max(1, int(round(n * 0.2))))
        if n - test_len < 6:
            test_len = max(1, n - 6)
        forecast_periods = max(1, int(round(int(horizon) / 30)))
        future_freq = "MS"
        next_date = pd.Timestamp(df["date"].iloc[-1]).to_period("M").to_timestamp() + pd.offsets.MonthBegin(1)
    else:
        test_len = min(30, max(7, int(round(n * 0.2))))
        if n - test_len < 28:
            test_len = max(1, n - 28)
        forecast_periods = int(horizon)
        future_freq = "D"
        next_date = df["date"].iloc[-1] + pd.Timedelta(days=1)
    cutoff = n - test_len
    train_y = y.iloc[:cutoff]
    test_y = y.iloc[cutoff:]
    test_dates = pd.DatetimeIndex(df["date"].iloc[cutoff:])
    future_dates = pd.date_range(next_date, periods=forecast_periods, freq=future_freq)

    metric_rows, holdout_predictions, future_predictions = [], {}, {}

    # Moving-average baseline; monthly histories use a three-month window.
    ma_window = 3 if frequency == "monthly" else 28
    ma_name = "Moving Average (3-month)" if frequency == "monthly" else "Moving Average (28-day)"
    train_mean = float(train_y.tail(min(ma_window, len(train_y))).mean())
    holdout_predictions[ma_name] = np.repeat(train_mean, len(test_y))
    future_predictions[ma_name] = np.repeat(float(y.tail(min(ma_window, len(y))).mean()), forecast_periods)
    metric_rows.append({"Model": ma_name, **_metrics(test_y.to_numpy(), holdout_predictions[ma_name])})

    # Exponential smoothing.
    if ExponentialSmoothing is not None and len(train_y) >= (8 if frequency == "monthly" else 21):
        try:
            fitted_train = _fit_exponential(train_y, frequency)
            pred = np.asarray(fitted_train.forecast(len(test_y)), dtype=float)
            holdout_predictions["Exponential Smoothing"] = np.clip(pred, 0, None)
            fitted_full = _fit_exponential(y, frequency)
            future_predictions["Exponential Smoothing"] = np.clip(np.asarray(fitted_full.forecast(forecast_periods), dtype=float), 0, None)
            metric_rows.append({"Model": "Exponential Smoothing", **_metrics(test_y.to_numpy(), holdout_predictions["Exponential Smoothing"])})
        except Exception as exc:
            # The rest of the pipeline is allowed to run if seasonal fitting is unstable.
            pass

    # Supervised features for Linear Regression and Random Forest.
    feature_frame = _feature_frame(df)
    feature_frame["target"] = y.to_numpy()
    feature_frame["date"] = df["date"].to_numpy()
    valid = feature_frame.dropna().reset_index(drop=True)
    feature_columns = [c for c in feature_frame.columns if c not in {"target", "date"}]
    train_rows = valid[valid["date"] < df["date"].iloc[cutoff]]
    test_rows = valid[valid["date"] >= df["date"].iloc[cutoff]]
    fitted_models = {}
    if len(train_rows) >= (8 if frequency == "monthly" else 20) and len(test_rows) >= 1:
        model_specs = [
            ("Linear Regression", LinearRegression()),
            ("Random Forest", RandomForestRegressor(n_estimators=160, max_depth=10, min_samples_leaf=2,
                                                       random_state=42, n_jobs=-1)),
        ]
        for name, model in model_specs:
            try:
                model.fit(train_rows[feature_columns], train_rows["target"])
                # Use recursive predictions from the cutoff; future actual values are not used as lags.
                test_pred = _recursive_predict(model, train_y.tolist(), test_dates)
                future_pred = _recursive_predict(model, y.tolist(), future_dates)
                holdout_predictions[name] = test_pred
                future_predictions[name] = future_pred
                fitted_models[name] = model
                metric_rows.append({"Model": name, **_metrics(test_y.to_numpy(), test_pred)})
            except Exception:
                continue

    metrics = pd.DataFrame(metric_rows)
    if metrics.empty:
        raise RuntimeError("No forecasting model could be evaluated on this series.")
    metrics = metrics.sort_values(["Root Mean Squared Error", "Mean Absolute Error"], ascending=True).reset_index(drop=True)
    best_model = str(metrics.iloc[0]["Model"])
    metrics["Selected"] = metrics["Model"].eq(best_model)

    future = pd.DataFrame({"date": future_dates, "forecast_demand": future_predictions[best_model]})
    future["forecast_demand"] = future["forecast_demand"].clip(lower=0).round(2)
    test = pd.DataFrame({"date": test_dates, "actual_demand": test_y.to_numpy()})
    for name, preds in holdout_predictions.items():
        test[name] = np.clip(np.asarray(preds), 0, None).round(2)
    historical = df.copy()
    historical["sales_qty"] = historical["sales_qty"].astype(float)
    return {
        "metrics": metrics,
        "best_model": best_model,
        "forecast": future,
        "test_predictions": test,
        "historical": historical,
        "horizon": int(horizon),
        "forecast_periods": int(forecast_periods),
        "frequency": frequency,
        "history_days": int(len(df)),
        "test_days": int(len(test_y)),
        "evaluation_method": "Chronological holdout; multi-step forecasts from the cutoff date",
        "notice": ("Monthly aggregate observations are converted to monthly periods; no daily usage pattern is inferred. " if frequency == "monthly" else "") + "Synthetic history is for demonstration only when the selected dataset is marked synthetic. Results are not business-validated predictions."
    }
