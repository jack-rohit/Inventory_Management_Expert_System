import sys
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from inventory_expert_system.demo_data import generate_demo_files


def test_demo_generator_creates_six_body_shop_examples(tmp_path):
    generate_demo_files(tmp_path, seed=123, history_days=45)
    customers=pd.read_csv(tmp_path/"customers.csv")
    inventory=pd.read_csv(tmp_path/"inventory.csv")
    products=pd.read_csv(tmp_path/"products.csv")
    sales=pd.read_csv(tmp_path/"sales_history.csv")
    assert len(customers) == 6
    assert set(["Hyundai","Tata","Kia","MG","Maruti","Suzuki"]).issubset(set(customers["brand"]))
    assert not inventory.empty
    assert set(products["unit_cost"].unique()).issubset({1, 2, 5, 10, 20})
    assert products["default_markup"].eq(0).all()
    assert customers["markup_percent"].eq(0).all()
    assert len(sales) == len(inventory) * 45
    assert sales["sales_qty"].ge(0).all()
