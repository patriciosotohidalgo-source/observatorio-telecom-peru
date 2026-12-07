# Observatorio de Reclamos de Telecomunicaciones (OSIPTEL)

Streamlit dashboard for the final project of 1FIS0301 Analytics and Data Visualization (UPC, 2026-02).

## Run locally

```bash
cd TF/dashboard
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Data

`data/osiptel_dashboard.db` (~0.9 MB) holds the three analytic marts (`x_operador_anio`, `x_departamento_anio`, `x_operador_departamento_mes`) exported from the full project database `TP/sql/osiptel.db` (~1 GB). Regenerate it after any change to the full database:

```bash
python build_data.py
```

`data/peru_departamental.geojson` holds the department boundaries (INEI, via github.com/juaneladio/peru-geojson).

## Deploy to Streamlit Community Cloud

1. Push the contents of `TF/dashboard/` (including `data/` and `.streamlit/`) to a GitHub repository.
2. In share.streamlit.io choose **Create app**, select `observatorio-telecom-peru`, branch `main`, main file `app.py`.
3. Deploy. The app reads only files inside this folder; it needs no secrets.

## What it shows

- Cuadro 1: national summary for the selected operators, selected year vs previous year.
- Lámina 1: choropleth by department for the chosen indicator; Cuadro 2: department ranking.
- Gráfico 1: mobile complaints per 1,000 lines by operator, 2016–2025.
- Gráfico 2: share of complaints escalated to TRASU by operator for the selected year.

Department-level mobile complaint rates exist only from 2023; the map shows an explanatory empty state for earlier years.
