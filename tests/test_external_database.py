import sqlite3
import pytest
from inventory_expert_system.external_database import build_database_url, run_readonly_query


def test_sqlite_external_database_select(tmp_path):
    db = tmp_path / 'customer.db'
    with sqlite3.connect(db) as con:
        con.execute('CREATE TABLE inventory (CustomerName TEXT, PartNumber TEXT, OnHandQty REAL)')
        con.execute('INSERT INTO inventory VALUES (?, ?, ?)', ('Hyundai Body Shop', 'ABC001', 12))
    url = build_database_url('SQLite', database=str(db))
    result = run_readonly_query(url, 'SELECT CustomerName AS NAME, PartNumber AS PART_NO, OnHandQty AS ProductOnhandQTYInventory FROM inventory')
    assert len(result) == 1
    assert result.iloc[0]['NAME'] == 'Hyundai Body Shop'
    assert result.iloc[0]['ProductOnhandQTYInventory'] == 12


def test_external_database_rejects_write_query(tmp_path):
    url = build_database_url('SQLite', database=str(tmp_path / 'customer.db'))
    with pytest.raises(ValueError):
        run_readonly_query(url, 'DELETE FROM inventory')
