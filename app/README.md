# Traffic accidents · Madrid 2026 — Shiny for Python

Interactive visual analysis tool (Data Visualization course, 2026/2027).

## Structure
```
Data visualization/
├── DataCleaning_Group8.ipynb    # data cleaning: data/raw  ->  data/processed
├── data/
│   ├── raw/                     # original CSV + official district shapefile (Madrid Geoportal)
│   └── processed/               # personas / accidentes (.csv + .parquet), distritos.geojson
└── app/
    ├── app.py                   # Shiny for Python application (English UI)
    ├── requirements.txt         # dependencies
    ├── theme/
    │   ├── madrid_yeti.css      # compiled theme loaded by app.py (Bootswatch Yeti, modified)
    │   └── build_theme.py       # regenerates the CSS (needs `pip install shinyswatch libsass`)
    └── data/
        ├── accidentes.parquet   # copy of data/processed/accidentes.parquet (1 row per accident)
        └── distritos.geojson    # copy of data/processed/distritos.geojson (WGS84)
```

**Theme.** The app uses Bootswatch *Yeti* modified: deep navy accent (#1d3557) so that interface colour never
competes with data colour (blue = accident type, red = severity), light-grey page with white cards, Open Sans in
the interface and in the charts. Edit `theme/build_theme.py` and run it to change the theme; deployment only needs
the compiled `theme/madrid_yeti.css`.

**Updating the data.** The notebook writes to `data/processed/`. After running it again, copy
`accidentes.parquet` and `distritos.geojson` into `app/data/`, which is the only folder that is deployed.

> **Language note.** The data files keep the original Spanish column names and category
> values published by the City of Madrid.
> Accident types and severity levels are translated to English in memory when the app starts
> (`LABELS_EN` dictionary in `app.py`). District and street names are kept in Spanish.

## Run locally
```bash
cd app
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
shiny run app.py --reload          # opens http://127.0.0.1:8000
```
Requires Python ≥ 3.11 and an internet connection (CARTO/OpenStreetMap base map tiles).

## Deploy to shinyapps.io
1. Create an account at https://www.shinyapps.io and copy your token from *Account → Tokens*.
2. ```bash
   pip install rsconnect-python
   rsconnect add --account <ACCOUNT> --name <ACCOUNT> --token <TOKEN> --secret <SECRET>
   rsconnect deploy shiny . --name <ACCOUNT> --title madrid-traffic-accidents-2026
   ```

## Deploy to Posit Connect Cloud
1. Push the `app/` folder to a public GitHub repository.
2. At https://connect.posit.cloud → *Publish* → *Shiny* → select the repository, the branch and `app.py` as the primary file.

## Views and interactions
| Question | Idiom | Interaction |
|---|---|---|
| Q1 | District choropleth → 300 m hexagons → points (depending on zoom) | Click a district = selection (filters heatmap and lines); zoom/pan; colour metric |
| Q1 | Day × hour heatmap | Click/box-select cells = filters the map; count or % |
| Q2 | Weekly lines by accident type / severity / vulnerable user | Visible series, count ↔ %, temporal brushing = filters map, heatmap and Q3 |
| Q3 | Bubbles (unit = district, hour or type) + trend + Spearman's ρ | Choice of X, Y and unit; minimum threshold; tooltip; click a district = highlights it on the map |

Shared filters: accident type, alcohol test and period.

Technical note: Plotly click/selection events are sent to the server through a small script
(`Shiny.setInputValue`), which is more reliable than `FigureWidget` callbacks when traces are redrawn.
