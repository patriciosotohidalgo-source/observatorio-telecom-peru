"""Export the slim dataset the dashboard ships with.

The full project database (TP/sql/osiptel.db, ~1 GB) is too big for Streamlit Cloud,
so this copies only the three analytic marts the dashboard reads.

Usage (from TF/dashboard): python build_data.py
"""
import os
import shutil
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_DB = os.path.join(HERE, "..", "..", "TP", "sql", "osiptel.db")
SRC_GEO = os.path.join(HERE, "..", "..", "TP", "eda", "geo", "peru_departamental_simple.geojson")
OUT_DIR = os.path.join(HERE, "data")
OUT_DB = os.path.join(OUT_DIR, "osiptel_dashboard.db")
TABLES = ["x_operador_anio", "x_departamento_anio", "x_operador_departamento_mes"]

os.makedirs(OUT_DIR, exist_ok=True)
if os.path.exists(OUT_DB):
    os.remove(OUT_DB)
con = sqlite3.connect(OUT_DB)
con.execute("ATTACH DATABASE ? AS src", (SRC_DB,))
for t in TABLES:
    con.execute(f"CREATE TABLE {t} AS SELECT * FROM src.{t}")
con.commit()
con.execute("DETACH DATABASE src")
con.execute("VACUUM")
con.close()
shutil.copy(SRC_GEO, os.path.join(OUT_DIR, "peru_departamental.geojson"))
print(f"{OUT_DB}: {os.path.getsize(OUT_DB) / 1e6:.1f} MB")
