"""Profile the supplied workbook for an import sanity check."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from inventory_expert_system.data_loader import normalize_source_excel
from inventory_expert_system.config import SOURCE_XLSX_PATH
result=normalize_source_excel(SOURCE_XLSX_PATH)
print(f"Customer: {result['customer']['customer_name']} ({result['customer']['customer_id']})")
print(f"Raw rows: {result['raw_rows']:,}")
print(f"Distinct part numbers: {len(result['products']):,}")
print(f"Rows consolidated as duplicates: {result['duplicate_rows_reconciled']:,}")
print(f"Rows with negative stock: {result['negative_quantity_rows']:,}")
print(f"Products with both min/max thresholds missing: {result['threshold_gaps']:,}")
print("Note: this workbook contains no dated demand history; forecasts require dated sales/usage records.")
