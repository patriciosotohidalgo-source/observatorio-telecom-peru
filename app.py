"""Observatorio de Reclamos de Telecomunicaciones: Peru telecom complaints dashboard (OSIPTEL PUNKU).

Run locally:  streamlit run app.py
Data: data/osiptel_dashboard.db (built by build_data.py from TP/sql/osiptel.db).
"""
import json
import os
import sqlite3

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "data", "osiptel_dashboard.db")
GEOJSON = os.path.join(HERE, "data", "peru_departamental.geojson")

FIRST_YEAR, LAST_YEAR = 2016, 2025  # 2026 only has January–June
OPERATORS = ["CLARO", "MOVISTAR", "ENTEL", "BITEL", "OTROS"]
COLORS = {"CLARO": "#2a78d6", "MOVISTAR": "#eb6834", "ENTEL": "#1baf7a", "BITEL": "#eda100", "OTROS": "#8a8984"}
OP_LABEL = {"CLARO": "Claro", "MOVISTAR": "Movistar", "ENTEL": "Entel", "BITEL": "Bitel", "OTROS": "Otros"}

INK, INK2, RULE, PAPER, BAND = "#1b1f24", "#4f5560", "#d9d6cd", "#f7f6f2", "#0d366b"
SEQ = [[0, "#e3eefc"], [0.25, "#a9cbf4"], [0.5, "#5b9be6"], [0.75, "#1c5cab"], [1, "#0d366b"]]
FONT = "'Source Sans', 'Source Sans 3', sans-serif"  # Streamlit ships "Source Sans"

DEP_LABEL = {
    "AMAZONAS": "Amazonas", "ANCASH": "Áncash", "APURIMAC": "Apurímac", "AREQUIPA": "Arequipa",
    "AYACUCHO": "Ayacucho", "CAJAMARCA": "Cajamarca", "CUSCO": "Cusco", "HUANCAVELICA": "Huancavelica",
    "HUANUCO": "Huánuco", "ICA": "Ica", "JUNIN": "Junín", "LA LIBERTAD": "La Libertad",
    "LAMBAYEQUE": "Lambayeque", "LIMA Y CALLAO": "Lima y Callao", "LORETO": "Loreto",
    "MADRE DE DIOS": "Madre de Dios", "MOQUEGUA": "Moquegua", "PASCO": "Pasco", "PIURA": "Piura",
    "PUNO": "Puno", "SAN MARTIN": "San Martín", "TACNA": "Tacna", "TUMBES": "Tumbes", "UCAYALI": "Ucayali",
}
GEO_TO_DEP = {"LIMA": "LIMA Y CALLAO", "CALLAO": "LIMA Y CALLAO"}

# Map indicators: label, unit for legends, number format, first year with department data, operator split.
INDICATORS = {
    "reclamos_movil": ("Reclamos móviles por 1,000 líneas", "reclamos por 1,000 líneas", "{:.1f}", 2023, True),
    "averias": ("Reclamos por avería por 1,000 accesos fijos", "averías por 1,000 accesos", "{:.0f}", 2016, False),
    "internet_fijo": ("Internet fijo por 100 líneas móviles", "conexiones por 100 líneas", "{:.1f}", 2016, False),
    "fibra": ("Conexiones de internet fijo por fibra óptica", "% de conexiones", "{:.0f} %", 2016, False),
    "trasu": ("Expedientes TRASU resueltos a favor del usuario", "% de expedientes", "{:.0f} %", 2017, False),
}
SOURCE = "Fuente: OSIPTEL – PUNKU. Elaboración propia."


# ----------------------------------------------------------------------------- data
@st.cache_data
def query(sql, params=()):
    with sqlite3.connect(DB) as con:
        return pd.read_sql_query(sql, con, params=params)


@st.cache_data
def geojson():
    with open(GEOJSON, encoding="utf-8") as f:
        return json.load(f)


def national_summary(year, ops):
    """National indicators for the selected operators, for year and year - 1."""
    marks = ",".join("?" * len(ops))
    df = query(f"SELECT * FROM x_operador_anio WHERE anio IN (?, ?) AND grupo IN ({marks})", (year - 1, year, *ops))

    def calc(d):
        if d.empty:
            return None
        mob = d.dropna(subset=["reclamos_movil_x1000_lineas"])
        return {
            "reclamos": d.reclamos.sum(),
            "tasa_movil": 1000 * mob.reclamos_movil.sum() / mob.lineas_moviles.sum() if not mob.empty else None,
            "lineas": d.lineas_moviles.sum() / 1e6,
            "escalamiento": 100 * d.apelaciones.sum() / d.reclamos.sum() if d.reclamos.sum() else None,
            "trasu_favor": 100 * d.trasu_a_favor_usuario.sum() / d.trasu_resueltos.sum() if d.trasu_resueltos.sum() else None,
        }

    return calc(df[df.anio == year]), calc(df[df.anio == year - 1])


def department_values(indicator, year, ops):
    """One value per department (dep_key) for the chosen indicator."""
    if indicator == "reclamos_movil":
        marks = ",".join("?" * len(ops))
        d = query(f"""
            SELECT m.dep_key, sum(m.reclamos_movil) AS reclamos,
                   sum(CASE WHEN m.mes = last.mes THEN m.lineas_moviles END) AS lineas
            FROM x_operador_departamento_mes m
            JOIN (SELECT max(mes) AS mes FROM x_operador_departamento_mes WHERE anio = ?) last
            WHERE m.anio = ? AND m.grupo IN ({marks}) GROUP BY m.dep_key""", (year, year, *ops))
        d["valor"] = 1000 * d.reclamos / d.lineas
    else:
        d = query("SELECT * FROM x_departamento_anio WHERE anio = ?", (year,))
        fixed = d.internet_fijo.fillna(0) + d.tv_paga.fillna(0) + d.lineas_fijas.fillna(0)
        d["valor"] = {
            "averias": 1000 * d.reclamos_averias / fixed.where(fixed > 0),
            "internet_fijo": 100 * d.internet_fijo / d.lineas_moviles,
            "fibra": d.fibra_pct,
            "trasu": d.trasu_a_favor_pct,
        }[indicator]
    d = d[d.dep_key.isin(DEP_LABEL)][["dep_key", "valor"]].dropna()
    return d.sort_values("valor", ascending=False).reset_index(drop=True)


# ----------------------------------------------------------------------------- formatting
def fmt_num(v, pattern="{:,.0f}"):
    return "—" if v is None or pd.isna(v) else pattern.format(v)


def fmt_change(cur, prev, kind):
    if cur is None or prev is None or pd.isna(cur) or pd.isna(prev):
        return "—"
    if kind == "pp":
        return f"{cur - prev:+.1f} p. p."
    return f"{100 * (cur - prev) / prev:+.1f} %" if prev else "—"


def caption(kind, number, title):
    st.markdown(f'<p class="ap-label"><span>{kind} {number}.</span> {title}</p>', unsafe_allow_html=True)


def source(note=""):
    st.markdown(f'<p class="ap-source">{SOURCE} {note}</p>', unsafe_allow_html=True)


def base_layout(fig, height):
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor=PAPER, plot_bgcolor=PAPER,
        font=dict(family=FONT, size=13, color=INK), hoverlabel=dict(font_family=FONT, bgcolor="white"),
    )
    return fig


# ----------------------------------------------------------------------------- page
st.set_page_config(page_title="Observatorio de Reclamos de Telecomunicaciones", page_icon=":material/map:", layout="wide")
st.markdown(f"""
<style>
  html, body, [class*="st-"] {{ font-variant-numeric: tabular-nums; }}
  ::selection {{ background: #cfe0f7; color: {INK}; }}
  .block-container {{ padding-top: 0; max-width: 1360px; }}
  header[data-testid="stHeader"] {{ background: transparent; }}
  .ap-band {{ background: {BAND}; color: #fff; margin: 0 -100vw 1.25rem; padding: 1.4rem 100vw 1.2rem; }}
  .ap-band h1 {{ color: #fff; font-size: 1.75rem; font-weight: 700; letter-spacing: -0.01em; margin: 0; padding: 0; }}
  .ap-band p {{ color: #c9d9f0; margin: .25rem 0 0; font-size: 0.98rem; }}
  .ap-label {{ font-size: 0.98rem; color: {INK}; margin: .6rem 0 .35rem; padding-bottom: .3rem;
               border-bottom: 1px solid {BAND}; }}
  .ap-label span {{ font-weight: 700; color: {BAND}; }}
  .ap-source {{ font-size: 0.82rem; color: {INK2}; margin: .45rem 0 1.6rem; }}
  table.ap-table {{ width: 100%; border-collapse: collapse; font-size: 0.95rem; border: none; table-layout: fixed; }}
  table.ap-table th, table.ap-table td {{ border-left: none !important; border-right: none !important;
                                          border-top: none !important; background: transparent !important; }}
  table.ap-table th:first-child {{ width: 46%; }}
  table.ap-table th {{ text-align: right; font-weight: 600; color: {INK2}; border-bottom: 1px solid {RULE};
                       padding: .35rem .6rem; }}
  table.ap-table th:first-child, table.ap-table td:first-child {{ text-align: left; }}
  table.ap-table td {{ text-align: right; padding: .4rem .6rem; border-bottom: 1px solid {RULE}; color: {INK}; }}
  table.ap-table tr:last-child td {{ border-bottom: 1px solid {BAND}; }}
  table.ap-table td.cur {{ font-weight: 700; }}
  .ap-notes {{ font-size: 0.88rem; color: {INK2}; columns: 2 22rem; column-gap: 2.5rem; }}
  .ap-notes p {{ margin: 0 0 .5rem; break-inside: avoid; }}
</style>
<div class="ap-band">
  <h1>Observatorio de Reclamos de Telecomunicaciones</h1>
  <p>Perú, {FIRST_YEAR}–{LAST_YEAR} · Supervisión por operadora y departamento · Datos OSIPTEL – PUNKU</p>
</div>
""", unsafe_allow_html=True)

f1, f2, f3 = st.columns([1, 2.2, 2.2])
year = f1.selectbox("Año", list(range(LAST_YEAR, FIRST_YEAR - 1, -1)), index=0)
ops = f2.multiselect("Operadoras", OPERATORS, default=OPERATORS[:4], format_func=OP_LABEL.get)
indicator = f3.selectbox("Indicador del mapa", list(INDICATORS), format_func=lambda k: INDICATORS[k][0])

if not ops:
    st.info("Selecciona al menos una operadora para ver los indicadores.")
    st.stop()

# --- Cuadro 1: national summary
cur, prev = national_summary(year, ops)
caption("Cuadro", 1, f"Resumen nacional de las operadoras seleccionadas, {year} frente a {year - 1}")
if cur is None:
    st.info(f"No hay datos de las operadoras seleccionadas para {year}.")
else:
    p = prev or {}
    rows = [
        ("Reclamos presentados", fmt_num(cur["reclamos"]), fmt_num(p.get("reclamos")),
         fmt_change(cur["reclamos"], p.get("reclamos"), "pct")),
        ("Reclamos móviles por 1,000 líneas", fmt_num(cur["tasa_movil"], "{:.1f}"), fmt_num(p.get("tasa_movil"), "{:.1f}"),
         fmt_change(cur["tasa_movil"], p.get("tasa_movil"), "pct")),
        ("Líneas móviles en servicio (millones)", fmt_num(cur["lineas"], "{:.2f}"), fmt_num(p.get("lineas"), "{:.2f}"),
         fmt_change(cur["lineas"], p.get("lineas"), "pct")),
        ("Reclamos que escalan al TRASU (%)", fmt_num(cur["escalamiento"], "{:.1f}"), fmt_num(p.get("escalamiento"), "{:.1f}"),
         fmt_change(cur["escalamiento"], p.get("escalamiento"), "pp")),
        ("Expedientes TRASU a favor del usuario (%)", fmt_num(cur["trasu_favor"], "{:.1f}"),
         fmt_num(p.get("trasu_favor"), "{:.1f}"), fmt_change(cur["trasu_favor"], p.get("trasu_favor"), "pp")),
    ]
    body = "".join(f"<tr><td>{a}</td><td class='cur'>{b}</td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in rows)
    st.markdown(f"""<table class="ap-table"><thead><tr><th>Indicador</th><th>{year}</th><th>{year - 1}</th>
                <th>Variación</th></tr></thead><tbody>{body}</tbody></table>""", unsafe_allow_html=True)
    source("Tasa móvil: reclamos del año entre líneas al cierre del año. Variación de porcentajes en puntos porcentuales (p. p.).")

# --- Lámina 1 + Cuadro 2: map and ranking
label, unit, pattern, first_year, by_operator = INDICATORS[indicator]
values = (department_values(indicator, year, ops if by_operator else OPERATORS) if year >= first_year
          else pd.DataFrame(columns=["dep_key", "valor"]))
scope = "operadoras seleccionadas" if by_operator else "todas las operadoras"
map_col, rank_col = st.columns([1.55, 1], gap="large")

with map_col:
    caption("Lámina", 1, f"{label} por departamento, {year} ({scope})")
    if values.empty:
        st.info(f"OSIPTEL no publica este indicador por departamento para {year}. "
                f"Hay datos desde {first_year}: elige otro año u otro indicador.")
    else:
        gj = geojson()
        lookup = values.set_index("dep_key").valor
        geo_rows = []
        for feat in gj["features"]:
            name = feat["properties"]["NOMBDEP"]
            key = GEO_TO_DEP.get(name, name)
            if key in lookup.index:
                geo_rows.append((name, lookup[key], DEP_LABEL[key]))
        g = pd.DataFrame(geo_rows, columns=["geo", "valor", "nombre"])
        g["texto"] = g.valor.map(lambda v: pattern.format(v))
        fig = go.Figure(go.Choropleth(
            geojson=gj, featureidkey="properties.NOMBDEP", locations=g.geo, z=g.valor,
            colorscale=SEQ, zauto=False, zmin=0, zmax=float(g.valor.max()), marker_line_color="white", marker_line_width=0.8,
            customdata=g[["nombre", "texto"]],
            hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]} " + unit + "<extra></extra>",
            colorbar=dict(title=dict(text=unit, side="right", font=dict(size=12, color=INK2)), thickness=12, len=0.6,
                          outlinewidth=0, tickfont=dict(size=11, color=INK2)),
        ))
        fig.update_geos(fitbounds="locations", visible=False, bgcolor=PAPER, projection_type="mercator")
        st.plotly_chart(base_layout(fig, 560), use_container_width=True, config={"displayModeBar": False})
        source("Lima y Callao se reportan juntos y comparten color. Pasa el cursor sobre un departamento para ver su valor.")

with rank_col:
    caption("Cuadro", 2, "Departamentos ordenados de mayor a menor")
    if values.empty:
        st.caption("Sin ranking: el indicador no tiene datos por departamento para el año elegido.")
    else:
        table = pd.DataFrame({
            "N.º": range(1, len(values) + 1),
            "Departamento": values.dep_key.map(DEP_LABEL),
            "Valor": values.valor.round(1),
        })
        st.dataframe(
            table, hide_index=True, height=560, use_container_width=True,
            column_config={
                "N.º": st.column_config.NumberColumn(width="small"),
                "Valor": st.column_config.ProgressColumn(unit, format="%.1f", min_value=0,
                                                         max_value=float(values.valor.max())),
            },
        )
        source("Una tasa baja no implica necesariamente mejor servicio: también puede reflejar menos canales de atención.")

# --- Gráfico 1: trend by operator
trend = query(f"""SELECT anio, grupo, reclamos_movil_x1000_lineas AS tasa FROM x_operador_anio
                  WHERE anio BETWEEN {FIRST_YEAR} AND {LAST_YEAR} AND reclamos_movil_x1000_lineas IS NOT NULL""")
trend = trend[trend.grupo.isin(ops)]
g1, g2 = st.columns([1.55, 1], gap="large")
with g1:
    caption("Gráfico", 1, f"Reclamos móviles por 1,000 líneas según operadora, {FIRST_YEAR}–{LAST_YEAR}")
    if trend.empty:
        st.info("Las operadoras seleccionadas no tienen líneas móviles con reclamos registrados.")
    else:
        fig = go.Figure()
        for op in [o for o in OPERATORS if o in trend.grupo.unique()]:
            d = trend[trend.grupo == op].sort_values("anio")
            fig.add_trace(go.Scatter(
                x=d.anio, y=d.tasa, name=OP_LABEL[op], mode="lines+markers",
                line=dict(color=COLORS[op], width=2), marker=dict(size=7, line=dict(color=PAPER, width=1.5)),
                hovertemplate=f"<b>{OP_LABEL[op]}</b> · %{{x}}<br>%{{y:.1f}} reclamos por 1,000 líneas<extra></extra>",
            ))
            last = d.iloc[-1]
            fig.add_annotation(x=last.anio, y=last.tasa, text=f" {OP_LABEL[op]} {last.tasa:.1f}", showarrow=False,
                               xanchor="left", font=dict(size=12, color=INK))
        fig.add_vline(x=year, line_width=1, line_dash="dot", line_color=INK2)
        fig.update_xaxes(tickvals=list(range(FIRST_YEAR, LAST_YEAR + 1)), showgrid=False,
                         range=[FIRST_YEAR - 0.4, LAST_YEAR + 1.3], tickfont=dict(color=INK2))
        fig.update_yaxes(rangemode="tozero", gridcolor=RULE, zeroline=False, tickfont=dict(color=INK2),
                         title=dict(text="Reclamos por 1,000 líneas", font=dict(size=12, color=INK2)))
        fig.update_layout(legend=dict(orientation="h", y=1.08, x=0), hovermode="closest")
        st.plotly_chart(base_layout(fig, 400), use_container_width=True, config={"displayModeBar": False})
        source(f"La línea punteada marca el año seleccionado ({year}).")

# --- Gráfico 2: escalation to TRASU
esc = query("SELECT grupo, reclamos, apelaciones FROM x_operador_anio WHERE anio = ?", (year,))
esc = esc[esc.grupo.isin(ops) & (esc.reclamos > 0)].copy()
esc["pct"] = 100 * esc.apelaciones / esc.reclamos
esc = esc.dropna(subset=["pct"]).sort_values("pct")
with g2:
    caption("Gráfico", 2, f"Reclamos que escalan al TRASU según operadora, {year}")
    if esc.empty:
        st.info(f"No hay apelaciones registradas para las operadoras seleccionadas en {year}.")
    else:
        fig = go.Figure(go.Bar(
            x=esc.pct, y=esc.grupo.map(OP_LABEL), orientation="h",
            marker=dict(color=[COLORS[o] for o in esc.grupo], cornerradius=3),
            text=esc.pct.map(lambda v: f"{v:.1f} %"), textposition="outside", cliponaxis=False, width=0.55,
            textfont=dict(color=INK, size=12),
            hovertemplate="<b>%{y}</b><br>%{x:.1f} % de los reclamos<extra></extra>",
        ))
        fig.update_xaxes(rangemode="tozero", gridcolor=RULE, ticksuffix=" %", tickfont=dict(color=INK2),
                         range=[0, esc.pct.max() * 1.25])
        fig.update_yaxes(tickfont=dict(color=INK))
        st.plotly_chart(base_layout(fig, 400), use_container_width=True, config={"displayModeBar": False})
        source("Apelaciones ante el TRASU entre reclamos presentados en primera instancia.")

# --- Notas técnicas
caption("Notas", "técnicas", "")
st.markdown(f"""<div class="ap-notes">
<p>Los datos son agregados mensuales que las propias operadoras reportan a OSIPTEL; no hay información por usuario.</p>
<p>Las tasas usan como denominador las líneas o accesos al cierre de cada año, para comparar operadoras de distinto tamaño.</p>
<p>La tasa móvil por departamento solo está disponible desde 2023. 2026 no se incluye porque solo trae enero a junio.</p>
<p>Lima y Callao se reportan como una sola región. Los reclamos por avería de Claro muestran una discontinuidad de reporte.</p>
<p>Una tasa baja de reclamos no implica necesariamente mejor servicio: puede reflejar subregistro o menos canales de atención.</p>
<p>Proyecto final del curso 1FIS0301 Analytics and Data Visualization, UPC, 2026-02. {SOURCE}</p>
</div>""", unsafe_allow_html=True)
