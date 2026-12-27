"""
Builds the app theme: Bootswatch "Yeti" modified for the Madrid traffic accidents tool.

Run it only when you want to change the theme (it needs `pip install shinyswatch libsass`):
    python theme/build_theme.py
It writes theme/madrid_yeti.css, which app.py loads. The deployed app does not need shinyswatch
or libsass, only the compiled CSS file.

Design decisions
- Base: Yeti (flat, square corners, Open Sans).
- Accent colour: deep navy #1d3557 instead of Yeti's cyan #008cba. Yeti's cyan is very close to the
  blue used for data ("Two-vehicle collision", bubbles), and red is reserved for severity, so the
  interface uses a colour that no chart uses: UI colour never competes with data colour.
- Neutral light-grey page and white cards, so that strong colours appear only in the data.
- The only red in the interface is a thin line under the navbar and the stripe of the
  "serious injury or death" KPI: the same red as "Serious or fatal" in the charts.
"""
from pathlib import Path

import shinyswatch

NAVY = "#1d3557"
RED = "#b10026"      # darkest class of the YlOrRd scale used on the map and heatmap
PAGE = "#f3f5f7"

theme = shinyswatch.theme.yeti
theme.add_defaults(**{
    "primary": NAVY,
    "navbar-bg": NAVY,
    "link-color": NAVY,
})
theme.add_rules(f"""
body, .bslib-page-navbar {{ background-color: {PAGE}; }}
.navbar {{ box-shadow: inset 0 -3px 0 {RED}; }}
.navbar-brand {{ font-weight: 700; letter-spacing: .01em; }}
.brand-sub {{ font-weight: 300; font-size: .82rem; opacity: .8; margin-left: .7rem; }}

.card {{ border: 1px solid #e1e5ea; box-shadow: 0 1px 2px rgba(16, 24, 40, .05); }}
.card-header {{ background-color: #fff; border-bottom: 1px solid #e9ecef; }}
.card-title-row {{ display: flex; align-items: center; gap: .6rem; }}
.q-badge {{ background: {NAVY}; color: #fff; font-weight: 700; font-size: .72rem;
           padding: 3px 8px; letter-spacing: .05em; }}
.card-title-row strong {{ font-size: 1rem; }}

.form-check-input {{ border-color: #8a94a3; }}   /* unchecked radios/checkboxes visible on white */
.bslib-sidebar-layout > .sidebar {{ background-color: #fff; border-right: 1px solid #e1e5ea; }}

.bslib-value-box.kpi {{ background: #fff; border: 1px solid #e1e5ea; border-left: 5px solid {NAVY}; }}
.bslib-value-box.kpi.kpi-grave {{ border-left-color: {RED}; }}
.bslib-value-box.kpi .value-box-showcase {{ color: {NAVY}; opacity: .85; }}
.bslib-value-box.kpi.kpi-grave .value-box-showcase {{ color: {RED}; }}
.bslib-value-box.kpi .value-box-showcase svg {{ width: 2.1rem !important; height: 2.1rem !important; }}
.bslib-value-box.kpi .value-box-showcase {{ flex: 0 0 auto !important; max-width: 4.5rem !important;
                                            padding-left: 1.1rem !important; padding-right: .2rem !important; }}
.bslib-value-box.kpi .value-box-value {{ font-weight: 600; font-size: 1.45rem; }}
.bslib-value-box.kpi .value-box-title {{ text-transform: uppercase; font-size: .74rem;
                                          letter-spacing: .05em; color: #5f6368; }}
""")

out = Path(__file__).parent / "madrid_yeti.css"
out.write_text(theme.to_css(), encoding="utf-8")
print(f"Written {out} ({out.stat().st_size / 1024:.0f} KB)")
