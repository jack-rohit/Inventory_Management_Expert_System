"""Excel cleaning, preview and normalization for multi-customer inventory imports.

The import pipeline is deliberately conservative: stock quantities are not summed
across duplicate catalogue rows. They are reconciled per customer and SKU using
maximum non-negative stock by default, with data-quality notes retained for review.
"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import hashlib
import re
from typing import Any

import numpy as np
import pandas as pd

from .config import DEMO_DATA_DIR, SOURCE_XLSX_PATH, DEFAULT_LEAD_TIME_DAYS
from .demo_data import generate_demo_files


ALIASES = {
    "customer_name": ["name", "customername", "customer", "bodyshop", "bodyshopname"],
    "customer_no": ["customerno", "customernumber", "customerid", "customercode"],
    "sku": ["partno", "part_no", "sku", "productcode", "productid", "itemcode"],
    "description": ["textvalue", "description", "productname", "itemdescription", "name"],
    "supplier": ["supplier", "suppliername", "vendor", "vendorname"],
    "minimum_qty": ["minimumqty", "minimumquantity", "minqty", "minimumstock"],
    "maximum_qty": ["maximumqty", "maximumquantity", "maxqty", "maximumstock"],
    "unit_cost": ["productcost", "unitcost", "cost", "purchaseprice"],
    "on_hand": ["productonhandqtyinventory", "onhand", "onhandquantity", "quantityonhand", "stockqty", "quantity"],
    "markup": ["productmarkup", "markup", "markuppercent", "markuppercentage"],
    "oem": ["oem", "oemnumber", "oem_number", "manufacturerpartnumber"],
    "address": ["address1", "address", "customeraddress"],
    "city": ["city", "town"],
    "state": ["state", "province"],
    "postal_code": ["zipcode", "postalcode", "pincode", "postcode"],
    "country": ["country", "countryname"],
    "email": ["email", "emailaddress"],
    "phone": ["phone", "contactnumber", "mobile", "telephone"],
}
NUMERIC_FIELDS = ["minimum_qty", "maximum_qty", "unit_cost", "on_hand", "markup"]


def ensure_demo_data() -> None:
    needed = ["customers.csv", "suppliers.csv", "products.csv", "inventory.csv", "sales_history.csv"]
    if any(not (DEMO_DATA_DIR / f).exists() for f in needed):
        generate_demo_files(DEMO_DATA_DIR)


def load_demo_sales_history() -> pd.DataFrame:
    ensure_demo_data()
    hist = pd.read_csv(DEMO_DATA_DIR / "sales_history.csv", parse_dates=["date"])
    hist["sales_qty"] = pd.to_numeric(hist["sales_qty"], errors="coerce").fillna(0).clip(lower=0)
    return hist


def load_raw_excel(source) -> pd.DataFrame:
    """Read Excel values as text initially to preserve product/customer identifiers."""
    if isinstance(source, (str, Path)):
        return pd.read_excel(source, dtype=str)
    if isinstance(source, bytes):
        return pd.read_excel(BytesIO(source), dtype=str)
    if hasattr(source, "read"):
        return pd.read_excel(source, dtype=str)
    raise TypeError("Source must be a file path, bytes, or uploaded file object.")


def _key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).strip().lower())


def _slug(value: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", str(value).upper()).strip("-")[:40] or "UNKNOWN"


def _stable_id(prefix: str, value: str, length: int = 12) -> str:
    digest = hashlib.sha1(str(value).strip().upper().encode("utf-8")).hexdigest()[:length].upper()
    return f"{prefix}-{digest}"


def _find_columns(df: pd.DataFrame) -> dict[str, str]:
    normalized = {_key(c): str(c) for c in df.columns}
    found: dict[str, str] = {}
    for target, names in ALIASES.items():
        for alias in names:
            if _key(alias) in normalized:
                found[target] = normalized[_key(alias)]
                break
    missing = [x for x in ["customer_name", "sku", "on_hand"] if x not in found]
    if missing:
        raise ValueError(
            "Excel file is missing required columns for: " + ", ".join(missing)
            + ". Required fields are customer name, product code/SKU and on-hand quantity. "
            + "Detected columns: " + ", ".join(map(str, df.columns))
        )
    return found


def _strategy_fill(series: pd.Series, strategy: str, default: float | str = 0):
    non_missing = series.dropna()
    if non_missing.empty:
        return default
    if strategy == "mean":
        return float(non_missing.mean())
    if strategy == "median":
        return float(non_missing.median())
    if strategy == "mode":
        modes = non_missing.mode(dropna=True)
        return modes.iloc[0] if not modes.empty else default
    if strategy == "zero":
        return 0
    return np.nan


def clean_excel_data(
    source: pd.DataFrame,
    *,
    numeric_strategy: str = "median",
    threshold_strategy: str = "leave",
    categorical_strategy: str = "mode",
    on_hand_strategy: str = "zero",
    outlier_strategy: str = "flag",
) -> tuple[pd.DataFrame, dict]:
    """Clean an uploaded workbook and return a cleaned preview plus a quality report.

    Numeric imputation supports mean, median, mode or leave-missing. On-hand stock
    uses a separate conservative policy (zero/mean/median/mode/leave-missing),
    because inventing physical stock can create unsafe recommendations. Text columns
    are trimmed and category/supplier gaps can be filled using mode. Outliers are
    flagged by IQR; optional capping is limited to cost and markup, never stock.
    """
    allowed_numeric = {"mean", "median", "mode", "leave"}
    allowed_threshold = {"mean", "median", "mode", "leave"}
    allowed_categorical = {"mode", "leave"}
    allowed_onhand = {"zero", "mean", "median", "mode", "leave"}
    allowed_outliers = {"flag", "cap_iqr"}
    if numeric_strategy not in allowed_numeric:
        raise ValueError(f"Unsupported numeric imputation strategy: {numeric_strategy}")
    if threshold_strategy not in allowed_threshold:
        raise ValueError(f"Unsupported threshold imputation strategy: {threshold_strategy}")
    if categorical_strategy not in allowed_categorical:
        raise ValueError(f"Unsupported categorical imputation strategy: {categorical_strategy}")
    if on_hand_strategy not in allowed_onhand:
        raise ValueError(f"Unsupported on-hand imputation strategy: {on_hand_strategy}")
    if outlier_strategy not in allowed_outliers:
        raise ValueError(f"Unsupported outlier strategy: {outlier_strategy}")

    df = source.copy()
    raw_rows = len(df)
    df.columns = [str(c).strip() for c in df.columns]
    # Normalize text values without altering the contents of identifiers.
    for col in df.columns:
        if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
            series = df[col].astype("string").str.strip()
            series = series.replace({"": pd.NA, "nan": pd.NA, "NaN": pd.NA, "None": pd.NA, "NULL": pd.NA, "N/A": pd.NA})
            df[col] = series

    mapping = _find_columns(df)
    imputed_counts: dict[str, int] = {}
    invalid_numeric_counts: dict[str, int] = {}
    outlier_counts: dict[str, int] = {}

    for logical in NUMERIC_FIELDS:
        actual = mapping.get(logical)
        if not actual:
            continue
        original = df[actual]
        parsed = pd.to_numeric(original, errors="coerce").astype("float64")
        invalid_numeric_counts[actual] = int((original.notna() & parsed.isna()).sum())
        df[actual] = parsed
        # Preserve source quality flags before imputation so the final import can
        # distinguish a measured zero from a value that was filled during cleaning.
        df[f"__source_missing_{logical}"] = df[actual].isna()
        if logical == "on_hand":
            df["__source_negative_on_hand"] = df[actual].lt(0)
        missing_before = int(df[actual].isna().sum())
        if logical == "on_hand":
            strategy = on_hand_strategy
        elif logical in {"minimum_qty", "maximum_qty"}:
            strategy = threshold_strategy
        else:
            strategy = numeric_strategy
        fill_strategy = "zero" if strategy == "zero" else strategy
        fill_value = _strategy_fill(df[actual], fill_strategy, default=(0 if logical == "on_hand" else np.nan))
        if strategy != "leave" and pd.notna(fill_value):
            df[actual] = df[actual].fillna(fill_value)
        imputed_counts[actual] = missing_before - int(df[actual].isna().sum())

        # Only cost and markup are candidates for capping. Do not cap stock quantities
        # or policy thresholds: those may legitimately be high for fast-moving SKUs.
        if logical in {"unit_cost", "markup"} and df[actual].notna().sum() >= 8:
            q1, q3 = df[actual].quantile([0.25, 0.75])
            iqr = float(q3 - q1)
            if iqr > 0:
                lower, upper = float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)
                mask = df[actual].lt(lower) | df[actual].gt(upper)
                outlier_counts[actual] = int(mask.sum())
                if outlier_strategy == "cap_iqr":
                    df[actual] = df[actual].clip(lower=lower, upper=upper)
            else:
                outlier_counts[actual] = 0

    categorical_imputed: dict[str, int] = {}
    for logical in ["supplier", "description", "city", "state", "country", "email", "phone", "address"]:
        actual = mapping.get(logical)
        if not actual:
            continue
        missing = int(df[actual].isna().sum())
        if categorical_strategy == "mode" and missing:
            mode_values = df[actual].dropna().mode()
            if not mode_values.empty:
                df[actual] = df[actual].fillna(mode_values.iloc[0])
        categorical_imputed[actual] = missing - int(df[actual].isna().sum())

    # Essential keys are never fabricated. Remove rows that cannot be assigned.
    customer_col, sku_col = mapping["customer_name"], mapping["sku"]
    invalid_key_rows = int((df[customer_col].isna() | df[sku_col].isna()).sum())
    df = df[df[customer_col].notna() & df[sku_col].notna()].copy()
    df[sku_col] = df[sku_col].astype(str).str.strip()
    df = df[df[sku_col].ne("")].copy()

    # Exact duplicate rows contain no additional transaction detail and are safe to drop.
    before_exact = len(df)
    df = df.drop_duplicates().copy()
    exact_duplicates_removed = before_exact - len(df)

    report = {
        "raw_rows": raw_rows,
        "cleaned_rows": len(df),
        "invalid_key_rows_removed": invalid_key_rows,
        "exact_duplicate_rows_removed": exact_duplicates_removed,
        "imputed_numeric": imputed_counts,
        "imputed_categorical": categorical_imputed,
        "invalid_numeric_values": invalid_numeric_counts,
        "outlier_counts": outlier_counts,
        "numeric_strategy": numeric_strategy,
        "threshold_strategy": threshold_strategy,
        "categorical_strategy": categorical_strategy,
        "on_hand_strategy": on_hand_strategy,
        "outlier_strategy": outlier_strategy,
        "customer_count": int(df[customer_col].nunique()),
        "distinct_sku_count": int(df[sku_col].nunique()),
    }
    return df, report


def _first_nonblank(series: pd.Series, default: str = "") -> str:
    clean = series.dropna().astype(str).str.strip()
    clean = clean[clean.ne("") & clean.str.lower().ne("nan")]
    if clean.empty:
        return default
    counts = clean.value_counts()
    return str(counts.index[0])


def _category_from_text(text: str) -> str:
    s = str(text).lower()
    if any(k in s for k in ["bolt", "screw", "nut", "washer", "rivet", "thread", "fastener"]): return "Fasteners"
    if any(k in s for k in ["glove", "safety", "mask", "glasses", "vest", "ear protection"]): return "Safety"
    if any(k in s for k in ["cable", "wire", "electrical", "fuse", "terminal", "connector", "relay"]): return "Electrical"
    if any(k in s for k in ["tool", "wrench", "pliers", "socket", "bit set", "applicator"]): return "Tools"
    if any(k in s for k in ["cleaner", "cleaning", "cloth", "degreaser", "rost off", "spray", "lubricant"]): return "Cleaning & Maintenance"
    return "Automotive Consumables"


def normalize_source_excel(source, cleaning_options: dict | None = None, already_cleaned: bool = False) -> dict:
    """Normalize workbook into customer, product, supplier and customer-stock tables.

    Multiple customers are supported. Inventory is grouped by customer + SKU, while
    product catalogue items are shared by SKU. Repeated rows are reconciled with max
    non-negative on-hand quantity (not sum) to avoid duplicate-line stock inflation.
    """
    raw = source.copy() if isinstance(source, pd.DataFrame) else load_raw_excel(source)
    options = cleaning_options or {}
    if already_cleaned:
        df = raw.copy()
        mapping = _find_columns(df)
        cleaning_report = {"raw_rows": len(raw), "cleaned_rows": len(df), "customer_count": int(df[mapping["customer_name"]].nunique()),
                           "distinct_sku_count": int(df[mapping["sku"]].nunique()), "numeric_strategy": options.get("numeric_strategy", "median"),
                           "categorical_strategy": options.get("categorical_strategy", "mode"), "on_hand_strategy": options.get("on_hand_strategy", "zero"),
                           "outlier_strategy": options.get("outlier_strategy", "flag"), "imputed_numeric": {}, "imputed_categorical": {},
                           "invalid_numeric_values": {}, "outlier_counts": {}, "exact_duplicate_rows_removed": 0, "invalid_key_rows_removed": 0}
    else:
        df, cleaning_report = clean_excel_data(raw, **options) if options else clean_excel_data(raw)
    mapping = _find_columns(df)

    def source_col(logical: str):
        return mapping.get(logical)

    def series_for(logical: str, default=""):
        c = source_col(logical)
        return df[c] if c else pd.Series([default] * len(df), index=df.index)

    customer_name_col = source_col("customer_name")
    customer_no_col = source_col("customer_no")
    sku_col = source_col("sku")
    desc_col = source_col("description")
    supplier_col = source_col("supplier")
    numeric_map = {k: source_col(k) for k in NUMERIC_FIELDS}

    df["_customer_name"] = series_for("customer_name").fillna("Imported Customer").astype(str).str.strip()
    df["_customer_ref"] = series_for("customer_no").fillna("").astype(str).str.strip()
    df["_customer_key"] = np.where(df["_customer_ref"].ne(""), df["_customer_ref"], df["_customer_name"].str.upper())
    df["_sku"] = df[sku_col].astype(str).str.strip()
    df["_description"] = series_for("description").fillna("").astype(str).str.strip()
    df["_supplier"] = series_for("supplier").fillna("Imported Supplier").astype(str).str.strip().replace("", "Imported Supplier")

    for logical in NUMERIC_FIELDS:
        actual = numeric_map.get(logical)
        df[f"_{logical}"] = pd.to_numeric(df[actual], errors="coerce") if actual else np.nan
    df["_on_hand_original_missing"] = df.get("__source_missing_on_hand", df["_on_hand"].isna()).fillna(False).astype(bool)
    df["_negative_stock"] = df.get("__source_negative_on_hand", df["_on_hand"].lt(0)).fillna(False).astype(bool)
    df["_stock_nonnegative"] = df["_on_hand"].where(df["_on_hand"] >= 0)

    # Build customer master records from unique customer identifiers. The number of
    # customers is normally small, so a short loop is appropriate here.
    customer_rows = []
    customer_key_to_id: dict[str, str] = {}
    customer_groups = df.groupby("_customer_key", sort=False)
    for customer_key, grp in customer_groups:
        customer_name = _first_nonblank(grp["_customer_name"], "Imported Customer")
        customer_no = _first_nonblank(grp["_customer_ref"], customer_name)
        customer_id = _stable_id("IMP-CUST", customer_no)
        customer_key_to_id[str(customer_key)] = customer_id
        def group_scalar(logical, default=""):
            c = source_col(logical)
            return _first_nonblank(grp[c], default) if c else default
        brand = next((b for b in ["Hyundai", "Tata", "Kia", "MG", "Maruti", "Suzuki"] if b.lower() in customer_name.lower()), customer_name)
        customer_rows.append({
            "customer_id": customer_id, "customer_name": customer_name, "brand": brand,
            "address": group_scalar("address"), "city": group_scalar("city"),
            "state": group_scalar("state"), "postal_code": group_scalar("postal_code"),
            "country": group_scalar("country", "India") or "India", "email": group_scalar("email"),
            "phone": group_scalar("phone"), "markup_percent": 0.0, "source_type": "Imported Excel",
        })
    customers = pd.DataFrame(customer_rows)
    customer_key_series = pd.Series(customer_key_to_id)
    df["_customer_id"] = df["_customer_key"].map(customer_key_to_id)

    # Supplier master: one row per distinct supplier.
    supplier_names = sorted(set(x for x in df["_supplier"].dropna().astype(str) if x.strip())) or ["Imported Supplier"]
    supplier_rows = []
    supplier_name_to_id = {}
    for name in supplier_names:
        sid = _stable_id("SUP-IMP", name)
        supplier_name_to_id[name] = sid
        supplier_rows.append({"supplier_id": sid, "supplier_name": name, "contact_name": "", "email": "", "phone": "",
                              "lead_time_days": DEFAULT_LEAD_TIME_DAYS, "city": "", "status": "Active", "source_type": "Imported Excel"})
    df["_supplier_id"] = df["_supplier"].map(supplier_name_to_id)
    suppliers = pd.DataFrame(supplier_rows)

    def grouped_mode(frame: pd.DataFrame, key_col: str, value_col: str, output_name: str) -> pd.Series:
        values = frame[[key_col, value_col]].dropna(subset=[value_col]).copy()
        if values.empty:
            return pd.Series(dtype=object, name=output_name)
        counts = values.groupby([key_col, value_col], sort=False, dropna=False).size().rename("_n").reset_index()
        counts.sort_values("_n", ascending=False, kind="stable", inplace=True)
        return counts.drop_duplicates(key_col).set_index(key_col)[value_col].rename(output_name)

    # One shared product catalogue row per SKU. Grouped aggregations are vectorized
    # so workbooks with tens of thousands of part numbers remain practical to import.
    product_group = df.groupby("_sku", sort=False, dropna=False)
    product_summary = pd.DataFrame(index=product_group.size().index)
    product_summary["description"] = grouped_mode(df, "_sku", "_description", "description")
    product_summary["supplier_id"] = grouped_mode(df, "_sku", "_supplier_id", "supplier_id")
    product_summary["oem_number"] = grouped_mode(df.assign(_oem=series_for("oem").fillna("")), "_sku", "_oem", "oem_number") if source_col("oem") else ""
    df["_cost_positive"] = df["_unit_cost"].where(df["_unit_cost"] > 0)
    df["_markup_valid"] = df["_markup"].where(df["_markup"] >= 0)
    product_summary["unit_cost"] = product_group["_cost_positive"].median()
    product_summary["default_markup"] = product_group["_markup_valid"].median()
    product_summary["product_id"] = product_summary.index.to_series().map(lambda sku: _stable_id("IMP-PROD", sku))
    product_summary["product_name"] = product_summary["description"].fillna("").astype(str).str.strip()
    product_summary.loc[product_summary["product_name"].eq(""), "product_name"] = [f"Imported product {sku}" for sku in product_summary.index[product_summary["product_name"].eq("")]]
    product_summary["category"] = product_summary["description"].fillna("").map(_category_from_text)
    product_summary["sku"] = product_summary.index.astype(str)
    product_summary["unit_cost"] = pd.to_numeric(product_summary["unit_cost"], errors="coerce").fillna(0).clip(lower=0).round(2)
    product_summary["default_markup"] = pd.to_numeric(product_summary["default_markup"], errors="coerce").fillna(0).clip(lower=0).round(2)
    product_summary["unit"] = "each"
    product_summary["status"] = "Active"
    product_summary["data_source"] = "Imported Excel"
    product_summary["supplier_id"] = product_summary["supplier_id"].where(product_summary["supplier_id"].notna(), None)
    products = product_summary.reset_index(drop=True)[["product_id", "sku", "product_name", "description", "oem_number", "category", "supplier_id", "unit_cost", "default_markup", "unit", "status", "data_source"]]
    sku_to_product = dict(zip(products["sku"], products["product_id"]))
    df["_product_id"] = df["_sku"].map(sku_to_product)

    # Reconcile inventory by (customer, product). Never sum duplicate snapshot rows
    # by default: they may represent catalogue/price variants of the same SKU.
    df["_min_positive"] = df["_minimum_qty"].where(df["_minimum_qty"] > 0)
    df["_max_positive"] = df["_maximum_qty"].where(df["_maximum_qty"] > 0)
    stock_group = df.groupby(["_customer_id", "_product_id"], sort=False, dropna=False)
    stock_summary = stock_group.agg(
        source_rows=("_sku", "size"),
        on_hand=("_stock_nonnegative", "max"),
        stock_value_count=("_on_hand", "nunique"),
        has_negative_stock=("_negative_stock", "any"),
        missing_on_hand=("_on_hand_original_missing", "any"),
        minimum_qty=("_min_positive", "max"),
        maximum_qty=("_max_positive", "max"),
        unit_cost=("_cost_positive", "median"),
        markup=("_markup_valid", "median"),
    ).reset_index()
    stock_summary["on_hand"] = stock_summary["on_hand"].fillna(0).clip(lower=0)
    for col in ["minimum_qty", "maximum_qty", "unit_cost", "markup"]:
        stock_summary[col] = pd.to_numeric(stock_summary[col], errors="coerce").fillna(0).clip(lower=0)
    stock_summary["reorder_point"] = stock_summary["minimum_qty"].where(stock_summary["minimum_qty"] > 0, np.nan)
    stock_summary["target_qty"] = stock_summary["maximum_qty"].where(stock_summary["maximum_qty"] > 0, np.nan)
    stock_summary["reserved"] = 0.0
    stock_summary["lead_time_days"] = DEFAULT_LEAD_TIME_DAYS
    stock_summary["markup_percent"] = stock_summary["markup"]
    stock_summary["supplier_name"] = stock_summary["_product_id"].map(products.set_index("product_id")["supplier_id"]).map(
        suppliers.set_index("supplier_id")["supplier_name"].to_dict()).fillna("Imported Supplier")

    # Generate readable quality notes in one pass.
    quality_notes = []
    for r in stock_summary.itertuples(index=False):
        notes = []
        if r.source_rows > 1:
            notes.append(f"{int(r.source_rows)} rows for this customer/SKU consolidated; on-hand uses maximum non-negative value, not sum.")
        if r.stock_value_count > 1:
            notes.append("Source rows disagree on on-hand quantity; verify against authoritative stock source.")
        if r.has_negative_stock:
            notes.append("Negative source stock found; excluded from available on-hand stock.")
        if r.missing_on_hand:
            notes.append("Missing on-hand source value found; cleaned using selected missing-value rule.")
        if r.minimum_qty == 0 and r.maximum_qty == 0:
            notes.append("Minimum and maximum thresholds are not configured.")
        if r.minimum_qty > 0 and r.maximum_qty > 0 and r.minimum_qty > r.maximum_qty:
            notes.append("Minimum quantity exceeds maximum quantity; review thresholds.")
        if r.minimum_qty >= 1000 and (r.maximum_qty == 0 or r.minimum_qty > 10 * r.maximum_qty):
            notes.append("Minimum quantity is unusually high relative to maximum quantity; verify units/policy.")
        quality_notes.append(" ".join(notes))
    stock_summary["data_quality_note"] = quality_notes
    stock_summary["source_rows"] = stock_summary["source_rows"].astype(int)
    stock_summary.rename(columns={"_customer_id": "customer_id", "_product_id": "product_id"}, inplace=True)
    inventory = stock_summary[["customer_id", "product_id", "on_hand", "reserved", "minimum_qty", "maximum_qty",
                               "reorder_point", "lead_time_days", "markup_percent", "target_qty", "source_rows",
                               "data_quality_note", "unit_cost", "supplier_name"]].copy()

    raw_rows = len(raw)
    customer_product_rows = int(len(inventory))
    return {
        "customers": customers,
        "suppliers": suppliers,
        "products": products,
        "inventory": inventory,
        "raw_rows": raw_rows,
        "cleaned_rows": int(len(df)),
        "distinct_customers": int(len(customers)),
        "distinct_products": int(len(products)),
        "distinct_inventory_records": int(customer_product_rows),
        "duplicate_rows_reconciled": max(0, int(len(df) - customer_product_rows)),
        "negative_quantity_rows": int(df["_negative_stock"].sum()),
        "missing_on_hand_rows": int(df["_on_hand_original_missing"].sum()),
        "threshold_gaps": int(((inventory["minimum_qty"] == 0) & (inventory["maximum_qty"] == 0)).sum()),
        "source_name": "Uploaded Excel workbook",
        "cleaning_report": cleaning_report,
    }


def bundled_source_available() -> bool:
    return SOURCE_XLSX_PATH.exists()
