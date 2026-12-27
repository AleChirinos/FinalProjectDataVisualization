"""
Traffic accidents in Madrid (January–July 2026)
Interactive visual analysis tool · Shiny for Python (English version)

Q1 · When and where are accidents concentrated? (map + hour × day heatmap, linked)
Q2 · How do accident counts and severity evolve week by week? (lines + temporal brushing)
Q3 · Is the accident profile related to its severity? (bubbles + Spearman's ρ)

"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from pyproj import Transformer
from scipy.stats import spearmanr
from shiny import App, reactive, render, ui
from shinywidgets import output_widget, render_widget
from faicons import icon_svg
import plotly.basewidget as _bw

# The plotly frontend sends internal map properties (e.g. "map._derived") that the
# Python schema does not recognise; they are dropped to avoid exceptions.
_relayout_orig = _bw.BaseFigureWidget.plotly_relayout


def _relayout_limpio(self, relayout_data, **kwargs):
    relayout_data = {k: v for k, v in relayout_data.items() if "_derived" not in k}
    return _relayout_orig(self, relayout_data, **kwargs) if relayout_data else None


_bw.BaseFigureWidget.plotly_relayout = _relayout_limpio

# ════════════════════════════════════════════════════════════════════════════
# 1. DATA (loaded once when the app starts)
# ════════════════════════════════════════════════════════════════════════════
HERE = Path(__file__).parent
ACC = pd.read_parquet(HERE / "data" / "accidentes.parquet")
ACC["gravedad_accidente"] = ACC["gravedad_accidente"].astype(str)
ACC["alcohol_positivo"] = ACC["alcohol_positivo"].fillna(False).astype(bool)
ACC["n_heridos_graves"] = ACC["n_graves"] + ACC["n_fallecidos"]
ACC["gravedad_3"] = ACC["gravedad_accidente"].replace({"Grave": "Serious or fatal",
                                                         "Fallecido": "Serious or fatal",
                                                         "Leve": "Minor",
                                                         "Sin asistencia": "No medical assistance",
                                                         "Ileso": "No medical assistance"})

# ── English labels for the Spanish category values (display only) ─────────
LABELS_EN = {
    "grupo_accidente": {
        "Colisión doble": "Two-vehicle collision", "Alcance": "Rear-end collision",
        "Choque contra obstáculo": "Hit fixed obstacle", "Atropello a persona": "Pedestrian hit",
        "Caída": "Fall", "Colisión múltiple": "Multi-vehicle collision",
        "Otras causas": "Other causes", "Vuelco": "Rollover",
    },
    "tipo_accidente": {
        "Colisión lateral": "Side collision", "Colisión fronto-lateral": "Front-side collision",
        "Choque contra obstáculo fijo": "Hit fixed obstacle", "Alcance": "Rear-end collision",
        "Caída": "Fall", "Solo salida de la vía": "Ran off the road",
        "Atropello a persona": "Pedestrian hit", "Vuelco": "Rollover",
        "Colisión frontal": "Head-on collision", "Colisión múltiple": "Multi-vehicle collision",
        "Despeñamiento": "Fell off the road", "Otro": "Other",
        "Atropello a animal": "Animal hit", "Sin especificar": "Unspecified",
    },
}
for _col, _map in LABELS_EN.items():
    ACC[_col] = ACC[_col].map(_map).fillna(ACC[_col])

with open(HERE / "data" / "distritos.geojson", encoding="utf-8") as fh:
    GEO = json.load(fh)
for feat in GEO["features"]:
    feat["id"] = int(feat["properties"]["cod_distrito"])

DISTRITOS = (ACC[["cod_distrito", "distrito"]].drop_duplicates()
             .sort_values("cod_distrito").reset_index(drop=True))
NOMBRE_DIST = dict(zip(DISTRITOS["cod_distrito"], DISTRITOS["distrito"]))
AREA_KM2 = {f["id"]: f["properties"]["area_km2"] for f in GEO["features"]}

FECHA_MIN, FECHA_MAX = ACC["fecha"].min().date(), ACC["fecha"].max().date()
DIAS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DIAS_CORTOS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Categorical palette (extended Okabe–Ito; colour-blind safe) — used in every view
GRUPOS = ["Two-vehicle collision", "Rear-end collision", "Hit fixed obstacle", "Pedestrian hit",
          "Fall", "Multi-vehicle collision", "Other causes", "Rollover"]
COLOR_GRUPO = dict(zip(GRUPOS, ["#0072B2", "#E69F00", "#009E73", "#D55E00",
                                "#CC79A7", "#56B4E9", "#7F7F7F", "#F0E442"]))
COLOR_GRAVEDAD = {"No medical assistance": "#9E9E9E", "Minor": "#F4A261", "Serious or fatal": "#B2182B"}
COLOR_VULN = {"With vulnerable user": "#D55E00", "No vulnerable user": "#0072B2"}
SEQ = "YlOrRd"   # sequential scale for magnitudes (map and heatmap)
# The colour of magnitudes is shown in 7 classes (the course recommends 3–11 levels):
SEQ7 = ["#ffffb2", "#fed976", "#feb24c", "#fd8d3c", "#fc4e2a", "#e31a1c", "#b10026"]  # ColorBrewer YlOrRd-7


def clases(valores, metodo="cuantiles", k=7):
    """Class breaks: quantiles (map: same number of regions per colour) or equal intervals (heatmap)."""
    v = pd.Series(valores, dtype=float).dropna()
    if v.empty or v.max() == v.min():
        lo = float(v.min()) if len(v) else 0.0
        return [lo, lo + 1.0], 0
    dec = 0 if (v.max() >= 20 or np.allclose(v, v.round())) else 1   # counts -> whole numbers
    if metodo == "cuantiles":
        bordes = np.quantile(v, np.linspace(0, 1, k + 1))
    else:
        bordes = np.linspace(min(0.0, v.min()), v.max(), k + 1)
    bordes = np.unique(np.round(bordes, dec))
    bordes[0], bordes[-1] = min(bordes[0], v.min()), max(bordes[-1], v.max())
    if len(bordes) < 2:
        bordes = np.array([v.min(), v.max()])
    return bordes.tolist(), dec


def escala_clases(traza, valores, bordes, dec, sufijo=""):
    """Colours each value by its class: one flat colour per class and a legend of equal-height
    blocks labelled with the class range (z holds the class, the real value goes in the tooltip)."""
    n = len(bordes) - 1
    cols = [SEQ7[i] for i in np.linspace(0, len(SEQ7) - 1, n).round().astype(int)] if n < len(SEQ7) else SEQ7
    v = np.asarray(valores, dtype=float)
    idx = np.clip(np.searchsorted(bordes, v, side="right") - 1, 0, n - 1) + 0.5
    escala = []
    for k, c in enumerate(cols):
        escala += [[k / n, c], [(k + 1) / n, c]]
    traza.z = np.where(np.isnan(v), np.nan, idx).tolist()
    traza.colorscale = escala
    traza.zmin, traza.zmax = 0, n
    traza.colorbar.tickvals = [k + 0.5 for k in range(n)]
    traza.colorbar.ticktext = [f"{bordes[k]:,.{dec}f}–{bordes[k + 1]:,.{dec}f}{sufijo}" for k in range(n)]
SELECT = "#1b1b1b"

SEMANA_SANTA = ("2026-03-30", "2026-04-05")
JULIO_PROVISIONAL = "2026-07-01"   # data provisional until six months after year end

# ── Hexbins precomputed in UTM (EPSG:25830) ───────────────────────────────
HEX_R = 300.0   # hexagon radius in metres
_to_ll = Transformer.from_crs(25830, 4326, always_xy=True)


def _hex_axial(x, y, s):
    q = (np.sqrt(3) / 3 * x - y / 3) / s
    r = (2 / 3 * y) / s
    cx, cz = q, r
    cy = -cx - cz
    rx, ry, rz = np.round(cx), np.round(cy), np.round(cz)
    dx, dy, dz = np.abs(rx - cx), np.abs(ry - cy), np.abs(rz - cz)
    m1 = (dx > dy) & (dx > dz)
    m2 = ~m1 & (dy > dz)
    rx = np.where(m1, -ry - rz, rx)
    rz = np.where(~m1 & ~m2, -rx - ry, rz)
    return rx.astype(int), rz.astype(int)


_geo_ok = ACC["coordenada_x_utm"].notna()
_q, _r = _hex_axial(ACC.loc[_geo_ok, "coordenada_x_utm"].to_numpy(),
                    ACC.loc[_geo_ok, "coordenada_y_utm"].to_numpy(), HEX_R)
ACC["hex_id"] = None
ACC.loc[_geo_ok, "hex_id"] = [f"{a}_{b}" for a, b in zip(_q, _r)]


def _hex_geojson(ids):
    feats = []
    ang = np.deg2rad(30 + 60 * np.arange(7))
    for hid in ids:
        q, r = map(int, hid.split("_"))
        cx = HEX_R * np.sqrt(3) * (q + r / 2)
        cy = HEX_R * 1.5 * r
        lon, lat = _to_ll.transform(cx + HEX_R * np.cos(ang), cy + HEX_R * np.sin(ang))
        feats.append({"type": "Feature", "id": hid, "properties": {},
                      "geometry": {"type": "Polygon",
                                   "coordinates": [list(map(list, zip(lon, lat)))]}})
    return {"type": "FeatureCollection", "features": feats}


HEX_GEO = _hex_geojson(sorted(ACC["hex_id"].dropna().unique()))

# ── UI options ───────────────────────────────────────────────────────
X_VARS = {
    "pct_vulnerables": "% vulnerable users",
    "pct_alcohol": "% drivers positive for alcohol",
    "personas_acc": "People per accident",
}
Y_VARS = {
    "pct_graves": "% serious or fatal accidents",
    "pct_graves_heridos": "% of injured: serious or killed",
}
UNIDADES = {"distrito": "District", "hora_dia": "Hour of day", "grupo_accidente": "Accident type"}
SERIES_POR = {"grupo": "Accident type", "gravedad": "Accident severity",
              "vulnerable": "Vulnerable user"}
SERIES_OPC = {"grupo": GRUPOS, "gravedad": list(COLOR_GRAVEDAD),
              "vulnerable": list(COLOR_VULN)}
SERIES_DEF = {"grupo": GRUPOS[:5], "gravedad": list(COLOR_GRAVEDAD),
              "vulnerable": list(COLOR_VULN)}

PLOT_FONT = dict(family="Open Sans, system-ui, sans-serif", size=12, color="#222")   # same font as the theme
CFG = dict(displaylogo=False, modeBarButtonsToRemove=["toImage", "autoScale2d"])


def base_layout(**kw):
    lay = dict(template="plotly_white", font=PLOT_FONT, margin=dict(l=10, r=10, t=10, b=10),
               hoverlabel=dict(bgcolor="white", font_size=12))
    lay.update(kw)
    return lay


# ════════════════════════════════════════════════════════════════════════════
# 2. USER INTERFACE
# ════════════════════════════════════════════════════════════════════════════
def card_header(titulo, pregunta):
    # "Q1 · question" -> badge "Q1" + title + question, so each view is tied to its analysis question
    q, _, texto = pregunta.partition(" · ")
    return ui.card_header(ui.tags.div(
        ui.tags.div(ui.tags.span(q, class_="q-badge"), ui.tags.strong(titulo), class_="card-title-row"),
        ui.tags.div(texto, class_="pregunta")))


sidebar = ui.sidebar(
    ui.tags.h6("Shared filters", class_="sb-title"),
    ui.input_checkbox_group("tipos", "Accident type", choices=GRUPOS, selected=GRUPOS),
    ui.tags.div(
        ui.input_action_link("tipos_todos", "All"), " · ",
        ui.input_action_link("tipos_ninguno", "None"), class_="mini-links"),
    ui.input_radio_buttons("alcohol", "Alcohol test in the accident",
                           choices={"todos": "All", "si": "At least one positive",
                                    "no": "No positives"}, selected="todos"),
    ui.input_date_range("fechas", "Period (or drag on the weekly chart)",
                        start=FECHA_MIN, end=FECHA_MAX, min=FECHA_MIN, max=FECHA_MAX,
                        language="en", weekstart=1, format="dd/mm/yyyy", separator="to"),
    ui.hr(),
    ui.tags.h6("Active selections", class_="sb-title"),
    ui.output_ui("estado_selecciones"),
    ui.input_action_button("limpiar", "Clear selections", class_="btn-outline-dark btn-sm w-100"),
    ui.hr(),
    ui.tags.small("Source: City of Madrid · Open Data Portal. "
                  "Accidents recorded by the Municipal Police, 01/01–31/07/2026.",
                  class_="text-muted"),
    width=290, open="desktop",
)

panel_p1 = ui.layout_columns(
    ui.card(
        card_header("Accident map", "Q1 · Where are they concentrated?"),
        ui.layout_columns(
            ui.input_select("map_capa", None,
                            {"auto": "Layer: automatic by zoom", "distritos": "Layer: districts",
                             "hex": "Layer: hexagons (300 m)", "puntos": "Layer: accidents"},
                            selected="auto"),
            ui.input_select("map_metrica", None,
                            {"dens": "Colour: accidents per km²",
                             "pct_graves": "Colour: % serious or fatal"}, selected="dens"),
            col_widths=(6, 6), class_="controls-row"),
        output_widget("mapa", height="470px"),
        ui.tags.div("Click a district to select it (filters the heatmap and the lines). "
                    "Zoom in to see hexagons and individual accidents. Colours: 7 quantile classes "
                    "(each colour holds about the same number of districts or hexagons). Hexagons have "
                    "equal area, so their count is already a density.", class_="hint"),
        full_screen=True,
    ),
    ui.card(
        card_header("Weekly hourly pattern", "Q1 · When are they concentrated?"),
        ui.input_radio_buttons("heat_norm", None, {"n": "No. of accidents",
                                                    "pct": "% of filtered total"},
                               selected="n", inline=True),
        output_widget("heatmap", height="470px"),
        ui.tags.div("Click a cell or drag a box to select time slots "
                    "(filters the map). Double-click to deselect. Colours: 7 equal-interval classes.",
                    class_="hint"),
        full_screen=True,
    ),
    col_widths=(7, 5),
)

panel_p2 = ui.card(
    card_header("Weekly evolution", "Q2 · How do accident counts and severity evolve from January to July 2026?"),
    ui.layout_columns(
        ui.input_select("serie_por", "Series by", SERIES_POR, selected="grupo"),
        ui.input_radio_buttons("serie_modo", "Measure", {"n": "No. of accidents",
                                                        "pct": "% of the week"},
                               selected="n", inline=True),
        ui.input_checkbox_group("series", "Visible series", choices=GRUPOS,
                                selected=SERIES_DEF["grupo"], inline=True),
        ui.input_switch("incompletas", "Include incomplete weeks", value=False),
        col_widths=(3, 2, 5, 2), class_="controls-row",
    ),
    output_widget("lineas", height="360px"),
    ui.tags.div("Drag horizontally over the chart to filter the period of the map and the heatmap. "
                "The grey band marks Holy Week (30/03–05/04); the orange band marks July, whose data "
                "are still provisional (the final drop is not necessarily real).", class_="hint"),
    full_screen=True,
)

panel_p3 = ui.card(
    card_header("Accident profile vs. severity",
                "Q3 · Is the accident profile related to its severity? Does it hold across units?"),
    ui.layout_columns(
        ui.tags.div(
            ui.input_radio_buttons("unidad", "Aggregation unit (1 bubble =)", UNIDADES,
                                   selected="distrito"),
            ui.input_select("x_var", "X axis · profile", X_VARS, selected="pct_vulnerables"),
            ui.input_select("y_var", "Y axis · severity", Y_VARS, selected="pct_graves"),
            ui.input_slider("min_n", "Minimum accidents per bubble", 10, 300, 30, step=10),
            ui.output_ui("spearman_box"),
            class_="p3-controls",
        ),
        ui.tags.div(
            output_widget("burbujas", height="440px"),
            ui.tags.div("Size = no. of accidents. Vulnerable users = pedestrian, motorcycle, bicycle or PMV (e-scooter). "
                        "Extreme and selected districts are labelled; hover to see the rest. With unit "
                        "'District', clicking a bubble highlights that district on the map. "
                        "Uses the period and accident type filters, not the alcohol filter (it is an X-axis variable).",
                        class_="hint"),
        ),
        col_widths=(3, 9),
    ),
    full_screen=True,
)

guia = ui.tags.div(
    ui.markdown("""
### How to use the tool

**Shared filters (sidebar)** — accident type, alcohol test and period affect every view.

**Q1 · Map ↔ heatmap**
- Click a district → selects it (black outline). The heatmap and the lines show only the selected district(s).
- Click or drag a box on the heatmap → selects day × hour slots. The map shows only accidents in those slots.
- Zoom the map → with the automatic layer, the map switches from districts to hexagons (300 m) and then to individual accidents.

**Q2 · Weekly lines**
- Choose the series (type, severity or vulnerable user) and toggle between counts and % of the week.
- Drag horizontally to filter the period of the other views (synchronised with the date selector).

**Q3 · Bubbles**
- Choose the unit (district, hour, type), the profile variable (X) and the severity variable (Y).
- The dashed line is an indicative linear fit; the association is measured with **Spearman's ρ** (monotonic and robust to outliers).

### Definitions
- **Accident**: a Municipal Police case file (`num_expediente`). The original file has one row per person involved.
- **Serious or fatal**: at least one person hospitalised for more than 24 h or killed within 24 h.
- **No medical assistance**: blank injury level or code 14 (*Sin asistencia sanitaria*). It means nobody received medical care, not that nobody was hurt.
- **Vulnerable user**: pedestrian, or rider of a motorcycle, moped, bicycle or personal mobility vehicle (PMV, e.g. e-scooter).
- **Colour classes**: magnitudes use 7 classes of the ColorBrewer YlOrRd sequential scale: quantiles on the map (comparison between regions of skewed values) and equal intervals on the heatmap (true size of the peaks).
- **Weeks**: Monday to Sunday; the partial weeks at both ends are excluded by default.
- **Labels**: accident types and severity levels are translated from the original Spanish categories; district names are kept in Spanish.

Data: [Traffic accidents – detail, City of Madrid](https://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle) ·
Boundaries: [City of Madrid Geoportal](https://geoportal.madrid.es/IDEAM_WBGEOPORTAL/dataset.iam?id=541f4ef6-762b-11e9-861d-ecb1d753f6e8)
"""),
    class_="guia",
)


JS = """
(function(){
  function send(name, val){ if (window.Shiny && Shiny.setInputValue) Shiny.setInputValue(name, val, {priority: 'event'}); }
  var FIRST = {mapa: 'plotly_click', heatmap: 'plotly_click', lineas: 'plotly_selected', burbujas: 'plotly_click'};
  function bound(id, gd){
    // plotly.newPlot() purges listeners: check whether ours are still attached
    var ev = gd._ev; if (!ev || !ev.listeners) return false;
    return ev.listeners(FIRST[id]).some(function(f){ return f._dv; });
  }
  function on(gd, name, fn){ fn._dv = true; gd.on(name, fn); }
  function bind(id, gd){
    if (bound(id, gd)) return;
    if (id === 'mapa'){
      on(gd, 'plotly_click', function(e){ var p=e.points&&e.points[0]; if(p && p.curveNumber===0) send('map_click', p.location); });
      on(gd, 'plotly_relayout', function(e){ var z=e['map.zoom']; if(z===undefined && e.map) z=e.map.zoom; if(z!==undefined) send('map_zoom', z); });
    }
    if (id === 'heatmap'){
      on(gd, 'plotly_click', function(e){ var p=e.points&&e.points[0]; if(p && p.curveNumber===1) send('heat_click', [p.y, p.x]); });
      on(gd, 'plotly_selected', function(e){ if(!e) return; var c=e.points.filter(function(p){return p.curveNumber===1;}).map(function(p){return [p.y,p.x];}); if(c.length) send('heat_sel', c); });
      on(gd, 'plotly_deselect', function(){ send('heat_desel', Date.now()); });
    }
    if (id === 'lineas'){
      on(gd, 'plotly_selected', function(e){ if(!e) return; var r=e.range&&e.range.x; if(r) send('brush', r);
        else if(e.points&&e.points.length){ var xs=e.points.map(function(p){return p.x;}).sort(); send('brush',[xs[0], xs[xs.length-1]]); } });
    }
    if (id === 'burbujas'){
      on(gd, 'plotly_click', function(e){ var p=e.points&&e.points[0]; if(p && p.curveNumber===0 && p.customdata!==undefined && p.customdata!==null) send('bub_click', p.customdata); });
    }
  }
  var mapReady = null;
  function checkMap(gd){
    // the map style loads asynchronously: notify the server so it repaints the layers
    try {
      var m = gd._fullLayout.map._subplot.map;
      if (m && m.isStyleLoaded() && mapReady !== gd) { mapReady = gd; send('map_ready', Date.now()); }
    } catch(e) {}
  }
  setInterval(function(){
    var gm = document.querySelector('#mapa .js-plotly-plot'); if (gm) checkMap(gm);
    ['mapa','heatmap','lineas','burbujas'].forEach(function(id){
      var el=document.getElementById(id); if(!el) return;
      var gd=el.querySelector('.js-plotly-plot'); if(gd && gd.on) bind(id, gd);
    });
  }, 500);
})();
"""

CSS = """
:root { --bs-body-font-size: 0.92rem; }
.pregunta { font-size: .82rem; color: #5f6368; font-weight: 400; }
.hint { font-size: .76rem; color: #6c757d; padding: 2px 4px 0; }
.sb-title { font-size: .78rem; text-transform: uppercase; letter-spacing: .05em; color: #6c757d; margin-bottom: .2rem; }
.mini-links { font-size: .78rem; margin-top: -.6rem; margin-bottom: .6rem; }
.controls-row .form-group, .controls-row .shiny-input-container { margin-bottom: .2rem; }
.controls-row .shiny-options-group { display: flex; flex-wrap: wrap; gap: 0 .8rem; }
.controls-row label.control-label { font-size: .78rem; color: #5f6368; }
.p3-controls label.control-label { font-size: .82rem; font-weight: 600; }
.sel-chip { display: inline-block; background: #f1f3f4; border-radius: 10px; padding: 1px 8px; margin: 2px 2px; font-size: .78rem; }
.rho { background: #f8f9fa; border-left: 3px solid #1d3557; padding: 8px 10px; font-size: .85rem; border-radius: 4px; }
.guia { max-width: 860px; padding: 1rem 1.5rem; }
.bslib-value-box .value-box-value { font-size: 1.5rem; }
"""

app_ui = ui.page_navbar(
    ui.nav_panel(
        "Analysis dashboard",
        ui.layout_sidebar(
            sidebar,
            ui.layout_columns(
                ui.value_box("Accidents", ui.output_text("kpi_acc"),
                             showcase=icon_svg("car-burst"), showcase_layout="left center", class_="kpi"),
                ui.value_box("People involved", ui.output_text("kpi_pers"),
                             showcase=icon_svg("users"), showcase_layout="left center", class_="kpi"),
                ui.value_box("With serious injury or death", ui.output_text("kpi_graves"),
                             showcase=icon_svg("truck-medical"), showcase_layout="left center", class_="kpi kpi-grave"),
                ui.value_box("With positive alcohol test", ui.output_text("kpi_alc"),
                             showcase=icon_svg("martini-glass"), showcase_layout="left center", class_="kpi"),
                col_widths=(3, 3, 3, 3), fill=False,
            ),
            panel_p1, panel_p2, panel_p3,
            fillable=False,
        ),
    ),
    ui.nav_panel("Guide and definitions", guia),
    title=ui.tags.span("Traffic accidents · Madrid",
                       ui.tags.span("January–July 2026 · interactive visual analysis", class_="brand-sub")),
    header=ui.TagList(ui.tags.style(CSS), ui.tags.script(JS)),
    theme=HERE / "theme" / "madrid_yeti.css",   # Bootswatch Yeti, modified (see theme/build_theme.py)
    fillable=False,
    window_title="Traffic accidents Madrid 2026",
)


# ════════════════════════════════════════════════════════════════════════════
# 3. SERVER LOGIC
# ════════════════════════════════════════════════════════════════════════════
def server(input, output, session):
    sel_dist = reactive.value(frozenset())     # selected districts (map / bubbles)
    sel_cells = reactive.value(frozenset())    # heatmap cells (day 1-7, hour 0-23)
    zoom = reactive.value(9.6)

    # ── Filters ──────────────────────────────────────────────────────────────
    def _filtrar(df, tipos=True, alcohol=True, fechas=True, dist=False, cells=False):
        m = np.ones(len(df), dtype=bool)
        if tipos:
            m &= df["grupo_accidente"].isin(input.tipos()).to_numpy()
        if alcohol and input.alcohol() != "todos":
            m &= (df["alcohol_positivo"] == (input.alcohol() == "si")).to_numpy()
        if fechas:
            d0, d1 = input.fechas()
            if d0 and d1:
                m &= ((df["fecha"] >= pd.Timestamp(d0)) & (df["fecha"] <= pd.Timestamp(d1))).to_numpy()
        if dist and sel_dist():
            m &= df["cod_distrito"].isin(sel_dist()).to_numpy()
        if cells and sel_cells():
            key = df["dia_semana_num"] * 100 + df["hora_dia"]
            m &= key.isin({d * 100 + h for d, h in sel_cells()}).to_numpy()
        return df[m]

    @reactive.calc
    def df_mapa():        # the map responds to the heatmap time slots
        return _filtrar(ACC, cells=True)

    @reactive.calc
    def df_heat():        # the heatmap responds to the map districts
        return _filtrar(ACC, dist=True)

    @reactive.calc
    def df_lineas():      # the lines show the whole period (they define the brush)
        return _filtrar(ACC, fechas=False, dist=True)

    @reactive.calc
    def df_burbujas():    # Q3: period and type; not alcohol (analysis variable)
        return _filtrar(ACC, alcohol=False)

    @reactive.calc
    def df_kpi():
        return _filtrar(ACC, dist=True, cells=True)

    # ── Sidebar actions ───────────────────────────────────────────
    @reactive.effect
    @reactive.event(input.tipos_todos)
    def _():
        ui.update_checkbox_group("tipos", selected=GRUPOS)

    @reactive.effect
    @reactive.event(input.tipos_ninguno)
    def _():
        ui.update_checkbox_group("tipos", selected=[])

    @reactive.effect
    @reactive.event(input.limpiar)
    def _():
        sel_dist.set(frozenset())
        sel_cells.set(frozenset())
        ui.update_date_range("fechas", start=FECHA_MIN, end=FECHA_MAX)

    def toggle_dist(cod):
        with reactive.isolate():
            s = set(sel_dist())
            s.symmetric_difference_update({int(cod)})
            sel_dist.set(frozenset(s))

    @render.ui
    def estado_selecciones():
        chips = []
        for c in sorted(sel_dist()):
            chips.append(ui.tags.span(f"District: {NOMBRE_DIST[c].title()}", class_="sel-chip"))
        if sel_cells():
            chips.append(ui.tags.span(f"{len(sel_cells())} day × hour slots", class_="sel-chip"))
        d0, d1 = input.fechas()
        if d0 and d1 and (d0 != FECHA_MIN or d1 != FECHA_MAX):
            chips.append(ui.tags.span(f"Period: {d0:%d/%m} – {d1:%d/%m}", class_="sel-chip"))
        return ui.tags.div(*chips) if chips else ui.tags.small("None", class_="text-muted")

    # ── KPIs ────────────────────────────────────────────────────────────────
    @render.text
    def kpi_acc():
        return f"{len(df_kpi()):,}"

    @render.text
    def kpi_pers():
        return f"{int(df_kpi()['n_personas'].sum()):,}"

    @render.text
    def kpi_graves():
        d = df_kpi()
        n = int(d["grave_o_fallecido"].sum())
        return f"{n:,} ({100 * n / max(len(d), 1):.1f}%)"

    @render.text
    def kpi_alc():
        d = df_kpi()
        n = int(d["alcohol_positivo"].sum())
        return f"{n:,} ({100 * n / max(len(d), 1):.1f}%)"

    # ════════════════════════════════════════════════════════════════════════
    # Q1a · MAP (persistent FigureWidget: traces are updated, not recreated)
    # ════════════════════════════════════════════════════════════════════════
    @render_widget
    def mapa():
        fig = go.FigureWidget(
            data=[
                # 0 · district choropleth
                go.Choroplethmap(geojson=GEO, locations=[], z=[], colorscale=SEQ,
                                 marker=dict(opacity=0.72, line=dict(width=0.8, color="white")),
                                 colorbar=dict(thickness=10, len=0.6, x=0.99, title=dict(text="")),
                                 hovertemplate="%{customdata[0]}<br>%{customdata[1]}<extra></extra>",
                                 name="distritos"),
                # 1 · hexagons
                go.Choroplethmap(geojson=HEX_GEO, locations=[], z=[], colorscale=SEQ, visible=False,
                                 marker=dict(opacity=0.75, line=dict(width=0.3, color="white")),
                                 colorbar=dict(thickness=10, len=0.6, x=0.99, title=dict(text="acc. per<br>hexagon")),
                                 hovertemplate="%{customdata} accidents in this hexagon<extra></extra>",
                                 name="hex"),
                # 2 · individual accidents
                go.Scattermap(lat=[], lon=[], mode="markers", visible=False,
                              marker=dict(size=7, opacity=0.8), hovertemplate="%{text}<extra></extra>",
                              name="puntos"),
                # 3 · outline of selected districts
                go.Choroplethmap(geojson=GEO, locations=[], z=[], showscale=False,
                                 colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
                                 marker=dict(line=dict(width=3.5, color=SELECT)),
                                 hoverinfo="skip", name="seleccion"),
            ],
            layout=base_layout(map=dict(style="carto-positron", center=dict(lat=40.43, lon=-3.68),
                                        zoom=9.9),
                               showlegend=False, clickmode="event", dragmode="pan"),
        )

        return fig

    @reactive.effect
    @reactive.event(input.map_click)
    def _():
        toggle_dist(input.map_click())

    @reactive.effect
    @reactive.event(input.map_zoom)
    def _():
        zoom.set(round(float(input.map_zoom()), 2))

    _estado = {"listo": None}

    @reactive.calc
    def capa_activa():
        capa = input.map_capa()
        if capa != "auto":
            return capa
        z = zoom()
        return "distritos" if z < 12.2 else ("hex" if z < 14 else "puntos")

    @reactive.effect
    def _update_mapa():
        w = mapa.widget
        if w is None:
            return
        # map_ready only forces a redraw; the data is drawn even if the base map never loads
        listo = input.map_ready() if input.map_ready.is_set() else None
        if listo is not None and listo != _estado["listo"]:
            _estado["listo"] = listo
            w.data[0].locations = []           # force a redraw once the style has loaded
            w.data[3].locations = []
        d = df_mapa()
        capa = capa_activa()
        metrica = input.map_metrica()

        agg = (d.groupby("cod_distrito")
               .agg(n=("num_expediente", "size"), g=("grave_o_fallecido", "sum"))
               .reindex(DISTRITOS["cod_distrito"], fill_value=0))
        agg["dens"] = agg["n"] / agg.index.map(AREA_KM2)
        agg["pct_graves"] = np.where(agg["n"] > 0, 100 * agg["g"] / agg["n"].clip(lower=1), np.nan)
        etiqueta = {"n": "accidents", "dens": "acc./km²", "pct_graves": "% serious"}[metrica]
        fmt = {"n": "{:,.0f} accidents", "dens": "{:,.1f} accidents/km²",
               "pct_graves": "{:.1f}% serious or fatal"}[metrica]
        textos = [f"{fmt.format(v)} · n = {n}" if pd.notna(v) else "no data"
                  for v, n in zip(agg[metrica], agg["n"])]

        with w.batch_update():
            t0, t1, t2, t3 = w.data
            t0.locations = agg.index.tolist()
            escala_clases(t0, agg[metrica], *clases(agg[metrica], "cuantiles"),
                          sufijo="%" if metrica == "pct_graves" else "")
            t0.customdata = [[NOMBRE_DIST[c].title(), t] for c, t in zip(agg.index, textos)]
            t0.colorbar.title.text = etiqueta
            t0.visible = capa == "distritos"

            if capa == "hex":
                h = d.dropna(subset=["hex_id"]).groupby("hex_id").size()
                t1.locations, t1.customdata = h.index.tolist(), h.tolist()
                escala_clases(t1, h, *clases(h, "cuantiles"))
            t1.visible = capa == "hex"

            if capa == "puntos":
                p = d[d["tiene_coordenadas"]]
                t2.lat, t2.lon = p["lat"].tolist(), p["lon"].tolist()
                t2.marker.color = p["gravedad_3"].map(COLOR_GRAVEDAD).tolist()
                t2.marker.size = np.where(p["grave_o_fallecido"], 11, 6).tolist()
                t2.text = (p["fecha_hora"].dt.strftime("%d/%m/%Y %H:%M") + "<br>" +
                           p["localizacion"].str.title() + "<br>" + p["tipo_accidente"] +
                           " · " + p["gravedad_3"] + "<br>" + p["n_personas"].astype(str) +
                           " people").tolist()
            t2.visible = capa == "puntos"

            sel = sorted(sel_dist())
            t3.locations, t3.z = sel, [1] * len(sel)

    # ════════════════════════════════════════════════════════════════════════
    # Q1b · HEATMAP hour × day
    # ════════════════════════════════════════════════════════════════════════
    _hx, _hy = np.meshgrid(np.arange(24), np.arange(1, 8))

    @render_widget
    def heatmap():
        fig = go.FigureWidget(
            data=[
                go.Heatmap(x=list(range(24)), y=list(range(1, 8)), z=np.zeros((7, 24)),
                           colorscale=SEQ, hoverinfo="skip", xgap=1, ygap=1,
                           colorbar=dict(thickness=10, len=0.8)),
                # invisible point layer for clicks and box selection
                go.Scatter(x=_hx.ravel(), y=_hy.ravel(), mode="markers",
                           marker=dict(size=16, symbol="square", opacity=0.01, color="black"),
                           hovertemplate="%{text}<extra></extra>", text=[""] * 168,
                           selected=dict(marker=dict(opacity=0.01)),
                           unselected=dict(marker=dict(opacity=0.01)), name="celdas"),
            ],
            layout=base_layout(
                xaxis=dict(title="Hour of day", dtick=2, range=[-0.5, 23.5], fixedrange=True,
                           showgrid=False),
                yaxis=dict(tickvals=list(range(1, 8)), ticktext=DIAS_CORTOS, autorange="reversed",
                           fixedrange=True, showgrid=False),
                dragmode="select", clickmode="event", showlegend=False,
                margin=dict(l=10, r=10, t=10, b=40)),
        )
        return fig

    @reactive.effect
    @reactive.event(input.heat_click)
    def _():
        dd, hh = input.heat_click()
        s = set(sel_cells())
        s.symmetric_difference_update({(int(dd), int(hh))})
        sel_cells.set(frozenset(s))

    @reactive.effect
    @reactive.event(input.heat_sel)
    def _():
        sel_cells.set(frozenset((int(dd), int(hh)) for dd, hh in input.heat_sel()))

    @reactive.effect
    @reactive.event(input.heat_desel)
    def _():
        sel_cells.set(frozenset())

    @reactive.effect
    def _update_heatmap():
        w = heatmap.widget
        if w is None:
            return
        d = df_heat()
        tab = (d.groupby(["dia_semana_num", "hora_dia"]).size()
               .unstack(fill_value=0).reindex(index=range(1, 8), columns=range(24), fill_value=0))
        total = max(int(tab.to_numpy().sum()), 1)
        z = tab.to_numpy().astype(float)
        if input.heat_norm() == "pct":
            z = 100 * z / total
        textos = [f"{DIAS[dd - 1]} · {hh:02d}:00–{hh:02d}:59<br>{int(tab.loc[dd, hh])} accidents "
                  f"({100 * tab.loc[dd, hh] / total:.1f}% of total)"
                  for dd, hh in zip(_hy.ravel(), _hx.ravel())]
        shapes = [dict(type="rect", x0=h - 0.5, x1=h + 0.5, y0=dd - 0.5, y1=dd + 0.5,
                       line=dict(color=SELECT, width=2.5), fillcolor="rgba(0,0,0,0)")
                  for dd, h in sel_cells()]
        with w.batch_update():
            escala_clases(w.data[0], z, *clases(z.ravel(), "intervalos"),
                          sufijo="%" if input.heat_norm() == "pct" else "")
            w.data[0].colorbar.title.text = "%" if input.heat_norm() == "pct" else "acc."
            w.data[1].text = textos
            w.layout.shapes = shapes

    # ════════════════════════════════════════════════════════════════════════
    # Q2 · WEEKLY LINES
    # ════════════════════════════════════════════════════════════════════════
    @reactive.effect
    @reactive.event(input.serie_por)
    def _():
        por = input.serie_por()
        ui.update_checkbox_group("series", choices=SERIES_OPC[por], selected=SERIES_DEF[por],
                                 inline=True)

    @render_widget
    def lineas():
        fig = go.FigureWidget(layout=base_layout(
            dragmode="select", selectdirection="h", hovermode="x unified",
            legend=dict(orientation="h", y=1.12, x=0),
            xaxis=dict(title=None, tickformat="%d %b", showgrid=False),
            yaxis=dict(title="Accidents per week", rangemode="tozero", fixedrange=True),
            margin=dict(l=10, r=10, t=30, b=10)))
        return fig

    @reactive.effect
    def _update_lineas():
        w = lineas.widget
        if w is None:
            return
        d = df_lineas()
        if not input.incompletas():
            d = d[d["semana_completa"]]
        por, modo = input.serie_por(), input.serie_modo()
        col = {"grupo": "grupo_accidente", "gravedad": "gravedad_3", "vulnerable": "vuln"}[por]
        if por == "vulnerable":
            d = d.assign(vuln=np.where(d["con_vulnerable"], "With vulnerable user",
                                       "No vulnerable user"))
        colores = {"grupo": COLOR_GRUPO, "gravedad": COLOR_GRAVEDAD, "vulnerable": COLOR_VULN}[por]
        semanas = pd.Index(sorted(ACC.loc[ACC["semana_completa"] | input.incompletas(),
                                          "semana_inicio"].unique()))
        tab = d.groupby(["semana_inicio", col]).size().unstack(fill_value=0).reindex(semanas, fill_value=0)
        tot = tab.sum(axis=1).replace(0, np.nan)
        val = 100 * tab.div(tot, axis=0) if modo == "pct" else tab
        visibles = [s for s in input.series() if s in val.columns or s in colores]

        traces = []
        for s in visibles:
            y = val[s] if s in val.columns else pd.Series(0, index=semanas)
            n = tab[s] if s in tab.columns else pd.Series(0, index=semanas)
            traces.append(go.Scatter(
                x=semanas, y=y.round(2), mode="lines+markers", name=s,
                line=dict(color=colores.get(s, "#444"), width=2.2), marker=dict(size=5),
                customdata=n, hovertemplate=(f"{s}: %{{y:.1f}}% (%{{customdata}})<extra></extra>"
                                             if modo == "pct" else f"{s}: %{{y}}<extra></extra>")))
        # invisible helper trace (y = 0) that captures the brush over every week
        traces.append(go.Scatter(x=semanas, y=[0] * len(semanas), mode="markers",
                                 marker=dict(opacity=0), hoverinfo="skip", showlegend=False,
                                 name="_brush"))

        d0, d1 = input.fechas()
        shapes = [dict(type="rect", xref="x", yref="paper", x0=SEMANA_SANTA[0], x1=SEMANA_SANTA[1],
                       y0=0, y1=1, fillcolor="rgba(0,0,0,0.07)", line=dict(width=0), layer="below"),
                  dict(type="rect", xref="x", yref="paper", x0=JULIO_PROVISIONAL, x1=str(FECHA_MAX),
                       y0=0, y1=1, fillcolor="rgba(230,159,0,0.10)", line=dict(width=0), layer="below")]
        if d0 and d1 and (d0 != FECHA_MIN or d1 != FECHA_MAX):
            shapes.append(dict(type="rect", xref="x", yref="paper", x0=str(d0), x1=str(d1), y0=0, y1=1,
                               fillcolor="rgba(0,114,178,0.10)",
                               line=dict(color="#0072B2", width=1, dash="dot"), layer="below"))
        with w.batch_update():
            w.data = []
            w.add_traces(traces)
            w.layout.shapes = shapes
            w.layout.yaxis.title.text = "% of the week's accidents" if modo == "pct" else "Accidents per week"
            w.layout.yaxis.ticksuffix = "%" if modo == "pct" else ""
            w.layout.annotations = [dict(x=SEMANA_SANTA[0], y=1.0, xref="x", yref="paper",
                                         text="Holy Week", showarrow=False, xanchor="left",
                                         yanchor="top", font=dict(size=10, color="#666")),
                                    dict(x=JULIO_PROVISIONAL, y=1.0, xref="x", yref="paper",
                                         text="Provisional data", showarrow=False, xanchor="left",
                                         yanchor="top", font=dict(size=10, color="#8a5a00"))]

    @reactive.effect
    @reactive.event(input.brush)
    def _():
        x0, x1 = pd.to_datetime(input.brush()[0]), pd.to_datetime(input.brush()[1])
        ini = max(x0.date(), FECHA_MIN)
        fin = min(x1.date(), FECHA_MAX)
        if fin > ini:
            ui.update_date_range("fechas", start=ini, end=fin)

    # ════════════════════════════════════════════════════════════════════════
    # Q3 · BUBBLES (profile vs. severity) + Spearman
    # ════════════════════════════════════════════════════════════════════════
    @reactive.calc
    def perfil():
        d = df_burbujas()
        u = input.unidad()
        t = d.groupby(u).agg(
            n=("num_expediente", "size"), personas=("n_personas", "sum"),
            vulnerables=("n_vulnerables", "sum"),
            cond_pos=("n_conductores_alcohol_positivo", "sum"),
            cond_test=("n_conductores_alcohol_conocido", "sum"),
            graves=("grave_o_fallecido", "sum"), heridos=("n_heridos", "sum"),
            heridos_graves=("n_heridos_graves", "sum"),
            cod=("cod_distrito", "first"))
        t["pct_vulnerables"] = 100 * t["vulnerables"] / t["personas"]
        t["pct_alcohol"] = 100 * t["cond_pos"] / t["cond_test"].replace(0, np.nan)
        t["personas_acc"] = t["personas"] / t["n"]
        t["pct_graves"] = 100 * t["graves"] / t["n"]
        t["pct_graves_heridos"] = 100 * t["heridos_graves"] / t["heridos"].replace(0, np.nan)
        if u == "distrito":
            t["etiqueta"] = t.index.str.title()
        elif u == "hora_dia":
            t["etiqueta"] = [f"{h:02d}:00" for h in t.index]
        else:
            t["etiqueta"] = t.index
        return t[t["n"] >= input.min_n()].dropna(subset=[input.x_var(), input.y_var()])

    @reactive.calc
    def rho():
        t = perfil()
        if len(t) < 4:
            return None
        r, p = spearmanr(t[input.x_var()], t[input.y_var()])
        return r, p, len(t)

    @render.ui
    def spearman_box():
        res = rho()
        if res is None:
            return ui.tags.div("Too few units to estimate the correlation.", class_="rho")
        r, p, n = res
        fuerza = ("very weak" if abs(r) < .2 else "weak" if abs(r) < .4 else
                  "moderate" if abs(r) < .6 else "strong")
        sentido = "positive" if r > 0 else "negative"
        sig = "significant (p < 0.05)" if p < .05 else "not significant (p ≥ 0.05)"
        return ui.tags.div(
            ui.tags.div(ui.tags.strong(f"Spearman's ρ = {r:.2f}")),
            ui.tags.div(f"{fuerza.capitalize()} {sentido} association, {sig}."),
            ui.tags.div(f"p = {p:.3f} · n = {n} units", class_="text-muted"),
            class_="rho")

    @render_widget
    def burbujas():
        return go.FigureWidget(layout=base_layout(
            showlegend=False, hovermode="closest", clickmode="event", dragmode="pan",
            margin=dict(l=10, r=10, t=10, b=10)))

    @reactive.effect
    def _update_burbujas():
        w = burbujas.widget
        if w is None:
            return
        t = perfil()
        xv, yv, u = input.x_var(), input.y_var(), input.unidad()
        sel = sel_dist()
        if len(t):
            size = 12 + 38 * np.sqrt(t["n"] / t["n"].max())
        else:
            size = []
        if u == "grupo_accidente":
            color = [COLOR_GRUPO.get(g, "#444") for g in t.index]
        elif u == "hora_dia":
            color = ["#0072B2"] * len(t)
        else:
            color = ["#0072B2"] * len(t)
        # selection is shown as on the map: thick black outline (same highlight encoding in every view)
        marcado = [(u == "distrito" and c in sel) for c in t["cod"]]
        line_w = [3.5 if m else 0.8 for m in marcado]
        line_c = [SELECT if m else "white" for m in marcado]

        hover = [f"<b>{e}</b><br>{X_VARS[xv]}: {x:.2f}<br>{Y_VARS[yv]}: {y:.2f}<br>"
                 f"Accidents: {n:,} · people: {pp:,}"
                 for e, x, y, n, pp in zip(t["etiqueta"], t[xv], t[yv], t["n"], t["personas"])]
        # Labels: 21 districts overlap, so only extreme and selected ones are labelled
        if u == "distrito" and len(t) > 10:
            clave = set(t[yv].nlargest(3).index) | set(t[yv].nsmallest(2).index) | \
                    set(t[xv].nlargest(2).index) | set(t[xv].nsmallest(1).index) | \
                    set(t.index[t["cod"].isin(sel)])
            etiquetas = [e if i in clave else "" for i, e in zip(t.index, t["etiqueta"])]
        else:
            etiquetas = t["etiqueta"].tolist()
        traces = [go.Scatter(
            x=t[xv], y=t[yv], mode="markers+text", text=etiquetas, textposition="top center",
            textfont=dict(size=11, color="#333"), hovertext=hover, hoverinfo="text",
            customdata=t["cod"] if u == "distrito" else None,
            marker=dict(size=size, color=color, opacity=0.72, sizemode="diameter",
                        line=dict(color=line_c, width=line_w)), name="unidades")]
        if len(t) >= 3:
            b, a = np.polyfit(t[xv], t[yv], 1)
            xs = np.linspace(t[xv].min(), t[xv].max(), 20)
            traces.append(go.Scatter(x=xs, y=a + b * xs, mode="lines", hoverinfo="skip",
                                     line=dict(color="#555", dash="dash", width=1.5), name="trend"))
        with w.batch_update():
            w.data = []
            w.add_traces(traces)
            w.layout.xaxis.title.text = X_VARS[xv]
            w.layout.yaxis.title.text = Y_VARS[yv]

    @reactive.effect
    @reactive.event(input.bub_click)
    def _():
        if input.unidad() == "distrito":
            toggle_dist(input.bub_click())


app = App(app_ui, server)
