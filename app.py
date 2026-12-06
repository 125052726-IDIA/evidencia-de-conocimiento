import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(page_title="Incidencia Delictiva en Chicago", layout="wide")

GRIS_CONTEXTO = "#B9C3D1"
AZUL_DESTAQUE = "#1C4C9A"
PALETA_GRUPOS = ["#1C4C9A", "#E69F00", "#56B4E9", "#009E73", "#0072B2", "#B9C3D1"]

token = st.secrets.get("mi_token", "")
if not token or token in ["PEGA_AQUI_TU_TOKEN_REAL", "PEGA_AQUI_TU_APP_TOKEN", "AQUI_VA_TU_TOKEN", "PEGA_AQUI_EL_TOKEN"]:
    st.error("Falta configurar el token de la API en Secrets. Agrega 'mi_token' para continuar.")
    st.stop()

@st.cache_data(ttl=3600)
def cargar_datos(app_token):
    url = "https://data.cityofchicago.org/resource/ijzp-q8t2.json"
    headers = {"X-App-Token": app_token}
    params = {
        "$limit": 600,
        "$where": "latitude IS NOT NULL AND longitude IS NOT NULL AND primary_type IS NOT NULL AND date IS NOT NULL",
        "$order": "date DESC"
    }
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        if resp.status_code != 200:
            return None, f"La API respondió con código de error {resp.status_code}. Verifica tu token."
        data = resp.json()
        if not data:
            return None, "La API no devolvió registros."
        df = pd.DataFrame(data)
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df["fecha"] = df["date"].dt.date
        df["hora"] = df["date"].dt.hour
        df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
        df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
        df["district"] = pd.to_numeric(df["district"], errors="coerce")
        df = df.dropna(subset=["fecha", "hora", "latitude", "longitude", "district", "primary_type"])
        
        top_cats = df["primary_type"].value_counts().nlargest(6).index.tolist()
        df = df[df["primary_type"].isin(top_cats)].copy()
        return df, None
    except requests.exceptions.RequestException as e:
        return None, f"Error de conexión con la API: {e}"

df, error_msg = cargar_datos(token)

if error_msg:
    st.error(error_msg)
    st.stop()

st.sidebar.header("Filtros de Análisis")

min_fecha = df["fecha"].min()
max_fecha = df["fecha"].max()

rango_fechas = st.sidebar.date_input(
    "Rango de fechas del incidente",
    value=(min_fecha, max_fecha),
    min_value=min_fecha,
    max_value=max_fecha
)

categorias_disponibles = sorted(df["primary_type"].unique().tolist())
categorias_sel = st.sidebar.multiselect(
    "Tipo de delito (grupos principales)",
    options=categorias_disponibles,
    default=categorias_disponibles
)

if isinstance(rango_fechas, tuple) and len(rango_fechas) == 2:
    df_filtrado = df[(df["fecha"] >= rango_fechas[0]) & (df["fecha"] <= rango_fechas[1])]
else:
    df_filtrado = df.copy()

df_filtrado = df_filtrado[df_filtrado["primary_type"].isin(categorias_sel)]

if df_filtrado.empty:
    st.warning("No hay datos para la combinación de fechas y categorías seleccionada. Ajusta los filtros.")
    st.stop()

st.title("Monitoreo de Incidencia Delictiva en Chicago")
st.caption("Datos abiertos en tiempo real vía Socrata Open Data API (Chicago Data Portal)")

col_m1, col_m2, col_m3 = st.columns(3)
total_casos = len(df_filtrado)
pct_arrestos = (df_filtrado["arrest"].astype(str).str.lower() == "true").mean() * 100
hora_pico = int(df_filtrado["hora"].mode()[0])

col_m1.metric("Incidentes registrados", f"{total_casos:,} casos")
col_m2.metric("Tasa de arresto efectivo", f"{pct_arrestos:.1f} %")
col_m3.metric("Hora con mayor incidencia", f"{hora_pico:02d}:00 hrs")

st.divider()

c1, c2 = st.columns(2)

with c1:
    conteo_cat = df_filtrado["primary_type"].value_counts().reset_index()
    conteo_cat.columns = ["Categoria", "Casos"]
    conteo_cat = conteo_cat.sort_values("Casos", ascending=False)
    mayor_cat = conteo_cat.iloc[0]["Categoria"]
    colores_barras = [AZUL_DESTAQUE if cat == mayor_cat else GRIS_CONTEXTO for cat in conteo_cat["Categoria"]]

    fig_comp = go.Figure(go.Bar(
        x=conteo_cat["Casos"],
        y=conteo_cat["Categoria"],
        orientation="h"
    fig_comp.update_yaxes(autorange="reversed"),
        marker_color=colores_barras,
        text=conteo_cat["Casos"],
        textposition="outside"
    ))
    fig_comp.update_layout(
        title=f"{mayor_cat} lidera la incidencia con {conteo_cat.iloc[-1]['Casos']} casos",
        xaxis_title="Cantidad de incidentes (casos)",
        yaxis_title="Categoría delictiva",
        showlegend=False,
        template="plotly_white",
        margin=dict(t=50, b=40)
    )
    st.plotly_chart(fig_comp, use_container_width=True)

with c2:
    fig_dist = px.histogram(
        df_filtrado,
        x="hora",
        nbins=24,
        color_discrete_sequence=[AZUL_DESTAQUE]
    )
    fig_dist.update_traces(marker_line_color="white", marker_line_width=1)
    fig_dist.update_layout(
        title=f"La actividad delictiva se concentra alrededor de las {hora_pico:02d}:00 hrs",
        xaxis_title="Hora del día (0 a 23 hrs)",
        yaxis_title="Frecuencia (incidentes)",
        showlegend=False,
        template="plotly_white",
        margin=dict(t=50, b=40)
    )
    st.plotly_chart(fig_dist, use_container_width=True)

c3, c4 = st.columns(2)

with c3:
    evolucion = df_filtrado.groupby("fecha").size().reset_index(name="Casos")
    dia_max = evolucion.loc[evolucion["Casos"].idxmax()]
    fig_evol = px.line(
        evolucion,
        x="fecha",
        y="Casos",
        markers=True,
        color_discrete_sequence=[AZUL_DESTAQUE]
    )
    fig_evol.update_layout(
        title=f"El pico diario alcanzó {dia_max['Casos']} reportes el {dia_max['fecha']}",
        xaxis_title="Fecha del reporte (día)",
        yaxis_title="Total de reportes (casos/día)",
        showlegend=False,
        template="plotly_white",
        margin=dict(t=50, b=40)
    )
    st.plotly_chart(fig_evol, use_container_width=True)

with c4:
    fig_rel = px.scatter(
        df_filtrado,
        x="longitude",
        y="latitude",
        color="primary_type",
        color_discrete_sequence=PALETA_GRUPOS,
        opacity=0.8
    )
    fig_rel.update_layout(
        title="Los delitos se agrupan en corredores urbanos de latitud 41.7° a 41.9° N",
        xaxis_title="Longitud geográfica (grados Oeste)",
        yaxis_title="Latitud geográfica (grados Norte)",
        legend_title="Categoría",
        showlegend=True,
        template="plotly_white",
        margin=dict(t=50, b=40)
    )
    st.plotly_chart(fig_rel, use_container_width=True)
