"""v3.2 relational Excel upload validation tests."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from inventory_expert_system import database as db
from inventory_expert_system.relational_import import inspect_relational_workbook, import_relational_workbook


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "v32_import.db")
    db.initialize_database(seed_demo=False)
    return db


def _workbook(path, invalid_shop=False):
    customer = pd.DataFrame([{
        "CustomerID": "C001", "CustomerName": "Demo Customer", "BodyShopID": "SHOP01",
        "BodyShopName": "Demo Workshop", "AddressLine1": "Demo Road", "City": "Pune",
        "State": "Maharashtra", "Country": "India", "PostalCode": "411001", "IsActive": 1,
    }])
    suppliers = pd.DataFrame([{
        "SupplierID": "SUP01", "SupplierName": "Demo Supplier", "ContactPerson_Anonymized": "Contact",
        "Email_Anonymized": "demo@example.test", "Phone_Anonymized": "0000000000",
        "City": "Pune", "State": "Maharashtra", "Country": "India",
        "DefaultLeadTimeDays": 5, "MinimumOrderValue": 0, "Currency": "INR", "IsActive": 1,
    }])
    products = pd.DataFrame([{
        "ProductID": "P001", "SKU_PartNumber": "SKU001", "ProductName": "Demo Part",
        "Description": "Demo item", "OEMNumber": "OEM001", "Category": "Parts",
        "BrandOrVehicleMake": "Demo", "UnitOfMeasure": "each", "DefaultSupplierID": "SUP01",
        "UnitCost": 5, "MarkupPercent": 0, "SellingPrice": 5, "IsActive": 1, "Notes": "",
    }])
    inventory = pd.DataFrame([{
        "CustomerID": "C001", "BodyShopID": "WRONG" if invalid_shop else "SHOP01",
        "ProductID": "P001", "OnHandQty": 4, "ReservedQty": 0, "MinimumQty": 2,
        "MaximumQty": 10, "ManualReorderPoint": 2, "SafetyStockQty": 1,
        "LastStockUpdatedDate": "2026-12-01", "StockLocation_Bin": "A1", "Notes": "",
    }])
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        customer.to_excel(writer, sheet_name="Customer_BodyShops", index=False)
        suppliers.to_excel(writer, sheet_name="Suppliers", index=False)
        products.to_excel(writer, sheet_name="Products", index=False)
        inventory.to_excel(writer, sheet_name="Inventory", index=False)
    return path


def test_four_required_sheets_can_be_previewed_and_imported(isolated_db, tmp_path):
    path = _workbook(tmp_path / "four_sheets.xlsx")
    profile = inspect_relational_workbook(path)
    assert profile["body_shops"] == 1
    assert profile["products"] == 1
    assert profile["suppliers"] == 1
    assert profile["inventory"] == 1
    assert profile["demand_history"] == 0
    result = import_relational_workbook(path, imported_by="test")
    assert result["distinct_customers"] == 1
    assert result["distinct_products"] == 1
    assert result["distinct_inventory_records"] == 1
    assert len(isolated_db.get_inventory()) == 1


def test_invalid_shop_reference_is_rejected_before_import(isolated_db, tmp_path):
    path = _workbook(tmp_path / "invalid.xlsx", invalid_shop=True)
    with pytest.raises(ValueError, match="CustomerID \\+ BodyShopID"):
        inspect_relational_workbook(path)
    assert len(isolated_db.get_inventory()) == 0
    assert len(isolated_db.get_customers()) == 0
