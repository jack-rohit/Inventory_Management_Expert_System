from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from inventory_expert_system.demo_data import generate_demo_files
from inventory_expert_system.config import DEMO_DATA_DIR

generate_demo_files(DEMO_DATA_DIR)
print(f"Generated synthetic demo CSVs in: {DEMO_DATA_DIR}")
