"""Remove the local SQLite database so the app re-seeds the synthetic demo data."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from inventory_expert_system.config import DB_PATH
for path in [DB_PATH, Path(str(DB_PATH)+"-wal"), Path(str(DB_PATH)+"-shm")]:
    if path.exists(): path.unlink()
print("Local database removed. Restart Streamlit to recreate it from synthetic demo CSVs.")
