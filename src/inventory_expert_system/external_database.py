"""Read-only connector helpers for customer inventory databases."""
from __future__ import annotations
import re
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
import pandas as pd


def build_database_url(db_type: str, host: str = "", port: str = "", database: str = "",
                      username: str = "", password: str = "", driver: str = "ODBC Driver 18 for SQL Server"):
    kind = db_type.lower()
    if kind == "sqlite":
        return f"sqlite:///{database}"
    dialects = {
        "sql server": ("mssql+pyodbc", 1433),
        "postgresql": ("postgresql+psycopg", 5432),
        "mysql": ("mysql+pymysql", 3306),
    }
    if kind not in dialects:
        raise ValueError("Unsupported database type.")
    dialect, default_port = dialects[kind]
    query = {"driver": driver, "TrustServerCertificate": "yes"} if kind == "sql server" else {}
    return URL.create(dialect, username=username or None, password=password or None,
                      host=host, port=int(port or default_port), database=database,
                      query=query)


def run_readonly_query(connection_url, query: str, max_rows: int = 100000) -> pd.DataFrame:
    """Execute one read-only SELECT/CTE query and return a bounded dataframe."""
    sql = (query or "").strip()
    if not sql:
        raise ValueError("Enter a SELECT query.")
    # Deliberately reject DDL/DML, comments and multi-statement input. Use a DB
    # account that has SELECT-only permissions as the actual security boundary.
    if not re.match(r"^(SELECT|WITH)\b", sql, flags=re.IGNORECASE):
        raise ValueError("Only SELECT or WITH queries are allowed.")
    if ";" in sql.rstrip(";") or "--" in sql or "/*" in sql:
        raise ValueError("Only one query is allowed; comments and multiple statements are not supported.")
    if re.search(r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|TRUNCATE|EXEC|CALL|GRANT|REVOKE)\b", sql, flags=re.IGNORECASE):
        raise ValueError("The query contains a write/administrative SQL keyword and was blocked.")
    engine = create_engine(connection_url, pool_pre_ping=True, connect_args={"timeout": 15} if str(connection_url).startswith("sqlite") else {})
    try:
        with engine.connect() as con:
            result = pd.read_sql_query(text(sql), con)
        if len(result) > max_rows:
            result = result.head(max_rows).copy()
            result.attrs["truncated"] = True
        return result
    finally:
        engine.dispose()
