from pathlib import Path
import os

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DEMO_DATA_DIR = DATA_DIR / "demo"
SOURCE_DATA_DIR = DATA_DIR / "source"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
DB_PATH = Path(os.getenv("IMES_DB_PATH", str(DATA_DIR / "inventory_expert_system.db")))
SOURCE_XLSX_PATH = SOURCE_DATA_DIR / "DATA.xlsx"
SERVICE_LEVEL_Z = 1.645  # Approx. 95% one-sided service-level assumption
DEFAULT_LEAD_TIME_DAYS = 7
DEFAULT_REVIEW_PERIOD_DAYS = 30
FORECAST_HORIZON_DAYS = 30
MIN_HISTORY_DAYS_FOR_ML = 60
