# app.py
# Parts 4-6: interactive Dash dashboard (reads openalex.db with SQL)
# Run:  python app.py   then open http://127.0.0.1:8050
import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Dash, Input, Output, dcc, html

from data_pipeline import QUERIES

DB_FILE = Path(__file__).with_name("openalex.db")
if not DB_FILE.exists():
    raise SystemExit("openalex.db not found. Put it in the same folder as app.py.")

FIRST_YEAR, LAST_YEAR = 2015, 2025

# two-letter code -> (three-letter code for the map, country name)
COUNTRIES = {
    "AE": ("ARE", "United Arab Emirates"),
    "AF": ("AFG", "Afghanistan"),
    "AL": ("ALB", "Albania"),
    "AR": ("ARG", "Argentina"),
    "AT": ("AUT", "Austria"),
    "AU": ("AUS", "Australia"),
    "BA": ("BIH", "Bosnia and Herzegovina"),
    "BD": ("BGD", "Bangladesh"),
    "BE": ("BEL", "Belgium"),
    "BG": ("BGR", "Bulgaria"),
    "BH": ("BHR", "Bahrain"),
    "BO": ("BOL", "Bolivia"),
    "BR": ("BRA", "Brazil"),
    "BT": ("BTN", "Bhutan"),
    "BW": ("BWA", "Botswana"),
    "CA": ("CAN", "Canada"),
    "CH": ("CHE", "Switzerland"),
    "CL": ("CHL", "Chile"),
    "CN": ("CHN", "China"),
    "CO": ("COL", "Colombia"),
    "CU": ("CUB", "Cuba"),
    "CY": ("CYP", "Cyprus"),
    "CZ": ("CZE", "Czechia"),
    "DE": ("DEU", "Germany"),
    "DK": ("DNK", "Denmark"),
    "DZ": ("DZA", "Algeria"),
    "EC": ("ECU", "Ecuador"),
    "EE": ("EST", "Estonia"),
    "EG": ("EGY", "Egypt"),
    "ES": ("ESP", "Spain"),
    "ET": ("ETH", "Ethiopia"),
    "FI": ("FIN", "Finland"),
    "FJ": ("FJI", "Fiji"),
    "FR": ("FRA", "France"),
    "GB": ("GBR", "United Kingdom"),
    "GE": ("GEO", "Georgia"),
    "GH": ("GHA", "Ghana"),
    "GR": ("GRC", "Greece"),
    "GT": ("GTM", "Guatemala"),
    "GY": ("GUY", "Guyana"),
    "HK": ("HKG", "Hong Kong"),
    "HR": ("HRV", "Croatia"),
    "HU": ("HUN", "Hungary"),
    "ID": ("IDN", "Indonesia"),
    "IE": ("IRL", "Ireland"),
    "IL": ("ISR", "Israel"),
    "IN": ("IND", "India"),
    "IQ": ("IRQ", "Iraq"),
    "IR": ("IRN", "Iran"),
    "IT": ("ITA", "Italy"),
    "JO": ("JOR", "Jordan"),
    "JP": ("JPN", "Japan"),
    "KE": ("KEN", "Kenya"),
    "KH": ("KHM", "Cambodia"),
    "KR": ("KOR", "South Korea"),
    "KW": ("KWT", "Kuwait"),
    "KZ": ("KAZ", "Kazakhstan"),
    "LB": ("LBN", "Lebanon"),
    "LK": ("LKA", "Sri Lanka"),
    "LS": ("LSO", "Lesotho"),
    "LT": ("LTU", "Lithuania"),
    "LU": ("LUX", "Luxembourg"),
    "LV": ("LVA", "Latvia"),
    "LY": ("LBY", "Libya"),
    "MA": ("MAR", "Morocco"),
    "MD": ("MDA", "Moldova"),
    "MK": ("MKD", "North Macedonia"),
    "MN": ("MNG", "Mongolia"),
    "MO": ("MAC", "Macao"),
    "MT": ("MLT", "Malta"),
    "MU": ("MUS", "Mauritius"),
    "MX": ("MEX", "Mexico"),
    "MY": ("MYS", "Malaysia"),
    "NG": ("NGA", "Nigeria"),
    "NI": ("NIC", "Nicaragua"),
    "NL": ("NLD", "Netherlands"),
    "NO": ("NOR", "Norway"),
    "NP": ("NPL", "Nepal"),
    "NZ": ("NZL", "New Zealand"),
    "OM": ("OMN", "Oman"),
    "PA": ("PAN", "Panama"),
    "PE": ("PER", "Peru"),
    "PH": ("PHL", "Philippines"),
    "PK": ("PAK", "Pakistan"),
    "PL": ("POL", "Poland"),
    "PS": ("PSE", "Palestine"),
    "PT": ("PRT", "Portugal"),
    "PY": ("PRY", "Paraguay"),
    "QA": ("QAT", "Qatar"),
    "RE": ("REU", "Réunion"),
    "RO": ("ROU", "Romania"),
    "RS": ("SRB", "Serbia"),
    "RU": ("RUS", "Russia"),
    "RW": ("RWA", "Rwanda"),
    "SA": ("SAU", "Saudi Arabia"),
    "SD": ("SDN", "Sudan"),
    "SE": ("SWE", "Sweden"),
    "SG": ("SGP", "Singapore"),
    "SI": ("SVN", "Slovenia"),
    "SK": ("SVK", "Slovakia"),
    "SO": ("SOM", "Somalia"),
    "SV": ("SLV", "El Salvador"),
    "SY": ("SYR", "Syria"),
    "TH": ("THA", "Thailand"),
    "TN": ("TUN", "Tunisia"),
    "TR": ("TUR", "Türkiye"),
    "TW": ("TWN", "Taiwan"),
    "TZ": ("TZA", "Tanzania"),
    "UA": ("UKR", "Ukraine"),
    "US": ("USA", "United States"),
    "UY": ("URY", "Uruguay"),
    "UZ": ("UZB", "Uzbekistan"),
    "VE": ("VEN", "Venezuela"),
    "VN": ("VNM", "Vietnam"),
    "XK": ("XKX", "Kosovo"),
    "YE": ("YEM", "Yemen"),
    "ZA": ("ZAF", "South Africa"),
    "ZM": ("ZMB", "Zambia"),
    "ZW": ("ZWE", "Zimbabwe"),
}


def country_name(code):
    return COUNTRIES.get(code, (None, code))[1]


def query(sql, params=()):
    conn = sqlite3.connect(DB_FILE)
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


def marks_for(values):
    return ",".join("?" * len(values))


def paper_filter(years, oa):
    """WHERE clause shared by the queries on the works table."""
    where = f"w.publication_year BETWEEN ? AND ? AND w.is_oa IN ({marks_for(oa)})"
    return where, [int(years[0]), int(years[1]), *oa]


def country_filter(countries):
    if not countries:   # nothing selected = all countries
        return "", []
    return f" AND i.country_code IN ({marks_for(countries)})", list(countries)


def empty_figure(title, message="No data. Tick at least one access type or widen the filters."):
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False, xref="paper", yref="paper", x=0.5, y=0.5)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(title=title, template="plotly_white")
    return fig


# ---------- Part 4: charts ----------

def trend_figure(years):
    df = query(QUERIES["papers_per_year"], (int(years[0]), int(years[1])))
    title = "Papers on AI in education per year (all matching papers)"
    if df.empty:
        return empty_figure(title)
    df["growth"] = df["growth_pct"].apply(lambda g: "n/a" if pd.isna(g) else f"{g:+.1f}%")

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df["publication_year"], y=df["n_papers_total"], mode="lines",
                             line=dict(color="#9aa5b1"), showlegend=False, hoverinfo="skip"))
    for era, color in [("Pre-ChatGPT", "#1f6f8b"), ("Post-ChatGPT", "#d1495b")]:
        part = df[df["era"] == era]
        if not part.empty:
            fig.add_trace(go.Scatter(
                x=part["publication_year"], y=part["n_papers_total"], mode="markers", name=era,
                marker=dict(size=12, color=color), customdata=part[["growth"]],
                hovertemplate="Year %{x}<br>Papers: %{y:,}<br>Growth: %{customdata[0]}<extra></extra>"))
    if years[0] <= 2022 and years[1] >= 2023:
        fig.add_vline(x=2022.9, line_dash="dash", line_color="#555",
                      annotation_text="ChatGPT released (Nov 2022)", annotation_position="top left")
    fig.update_layout(title=title, template="plotly_white", legend_title_text="Period",
                      xaxis_title="Publication year", yaxis_title="Number of papers")
    fig.update_xaxes(dtick=1)
    return fig


def map_figure(years, countries, oa):
    title = "Where the research comes from (top-cited sample)"
    if not oa:
        return empty_figure(title)
    where, params = paper_filter(years, oa)
    extra, extra_params = country_filter(countries)
    # DISTINCT first, so a paper with many authors is counted once per country
    df = query(f"""
        SELECT country_code, COUNT(*) AS n_papers,
               AVG(cited_by_count) AS avg_citations, 100.0 * AVG(is_oa) AS oa_share
        FROM (SELECT DISTINCT i.country_code, w.work_id, w.cited_by_count, w.is_oa
              FROM works w
              JOIN authorships a ON w.work_id = a.work_id
              JOIN institutions i ON a.inst_id = i.inst_id
              WHERE {where} AND i.country_code IS NOT NULL{extra})
        GROUP BY country_code
    """, params + extra_params)
    if df.empty:
        return empty_figure(title)
    df["iso3"] = df["country_code"].map(lambda c: COUNTRIES.get(c, (None, c))[0])
    df["country"] = df["country_code"].map(country_name)
    fig = px.choropleth(
        df, locations="iso3", color="n_papers", hover_name="country",
        hover_data={"iso3": False, "n_papers": True, "avg_citations": ":.1f", "oa_share": ":.0f"},
        color_continuous_scale="Teal", range_color=(0, int(df["n_papers"].max())), title=title,
        labels={"n_papers": "Papers", "avg_citations": "Avg. citations", "oa_share": "Open access (%)"})
    fig.update_geos(showframe=False, showcountries=True, projection_type="natural earth",
                    fitbounds=False, projection_rotation=dict(lon=0),
                    lonaxis_range=[-180, 180], lataxis_range=[-58, 85])
    fig.update_layout(margin=dict(l=10, r=10, t=50, b=10), height=520)
    return fig


def institution_figure(years, countries, oa):
    title = "Top 20 institutions: output vs. impact (top-cited sample)"
    if not oa:
        return empty_figure(title)
    where, params = paper_filter(years, oa)
    extra, extra_params = country_filter(countries)
    df = query(f"""
        WITH links AS (
            SELECT i.inst_id, i.name, i.country_code, w.work_id, w.cited_by_count, a.author_id
            FROM works w
            JOIN authorships a ON w.work_id = a.work_id
            JOIN institutions i ON a.inst_id = i.inst_id
            WHERE {where}{extra}
        ),
        papers AS (SELECT DISTINCT inst_id, work_id, cited_by_count FROM links),
        impact AS (
            SELECT inst_id, COUNT(*) AS n_papers, AVG(cited_by_count) AS avg_citations
            FROM papers GROUP BY inst_id
        ),
        people AS (
            SELECT inst_id, name, country_code, COUNT(DISTINCT author_id) AS n_authors
            FROM links GROUP BY inst_id
        )
        SELECT name, country_code, n_papers, avg_citations, n_authors
        FROM impact JOIN people USING (inst_id)
        ORDER BY n_papers DESC, avg_citations DESC, name
        LIMIT 20
    """, params + extra_params)
    if df.empty:
        return empty_figure(title)
    df["country"] = df["country_code"].fillna("Unknown").map(country_name)
    fig = px.scatter(
        df, x="n_papers", y="avg_citations", size="n_authors", color="country",
        hover_name="name", size_max=35, title=title,
        hover_data={"n_papers": True, "avg_citations": ":.1f", "n_authors": True},
        labels={"n_papers": "Number of papers", "avg_citations": "Average citations per paper",
                "n_authors": "Authors (bubble size)", "country": "Country"})
    fig.update_layout(template="plotly_white")
    return fig


# ---------- Part 5: layout ----------

app = Dash(__name__)
app.title = "AI in Education Research"

app.index_string = """<!DOCTYPE html>
<html>
<head>
{%metas%}<title>{%title%}</title>{%favicon%}{%css%}
<style>
body { margin: 0; background: #f3f6f8; color: #17212b; font-family: "Segoe UI", Arial, sans-serif; }
.page { max-width: 1200px; margin: 0 auto; padding: 24px; }
h1 { margin: 0 0 8px; color: #12475a; }
.panel, .card { background: white; border: 1px solid #d9e1e7; border-radius: 8px; padding: 16px; }
.panel { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 20px; }
.panel label.title { display: block; font-weight: 600; margin-bottom: 8px; }
.grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
#summary { font-weight: 600; margin: 16px 0; }
.note { color: #52606d; font-size: 14px; }
</style>
</head>
<body>{%app_entry%}<footer>{%config%}{%scripts%}{%renderer%}</footer></body>
</html>"""

country_codes = query(
    "SELECT DISTINCT country_code FROM institutions WHERE country_code IS NOT NULL")["country_code"]
country_options = sorted(
    ({"label": country_name(c), "value": c} for c in country_codes), key=lambda o: o["label"])

app.layout = html.Div(className="page", children=[
    html.H1("How fast is AI in education research growing?"),
    html.P("Research papers from OpenAlex, 2015–2025. Use the filters below and hover over "
           "any chart for details."),
    html.Div(className="panel", children=[
        html.Div([
            html.Label("Publication years", className="title"),
            dcc.RangeSlider(id="years", min=FIRST_YEAR, max=LAST_YEAR, step=1,
                            value=[FIRST_YEAR, LAST_YEAR],
                            marks={y: f"’{y % 100}" for y in range(FIRST_YEAR, LAST_YEAR + 1)}),
        ]),
        html.Div([
            html.Label("Countries (empty = all)", className="title"),
            dcc.Dropdown(id="countries", options=country_options, value=[], multi=True,
                         placeholder="All countries"),
        ]),
        html.Div([
            html.Label("Access type", className="title"),
            dcc.Checklist(id="oa", value=[1, 0], options=[
                {"label": " Open access", "value": 1},
                {"label": " Not open access", "value": 0}]),
        ]),
    ]),
    html.Div(id="summary"),
    html.Div(className="grid", children=[
        html.Div(dcc.Graph(id="trend"), className="card"),
        html.Div(dcc.Graph(id="map"), className="card"),
        html.Div(dcc.Graph(id="institutions"), className="card"),
    ]),
    html.P("Note: the trend chart counts all matching papers, so only the year filter applies to it. "
           "The map and institution chart use a sample of the most cited papers (up to 300 per year) "
           "and respond to all filters. A paper with authors in several countries counts once in "
           "each.", className="note"),
])


# ---------- Part 6: callbacks ----------

@app.callback(Output("trend", "figure"), Input("years", "value"))
def update_trend(years):
    return trend_figure(years)


@app.callback(
    Output("map", "figure"),
    Output("institutions", "figure"),
    Output("summary", "children"),
    Input("years", "value"),
    Input("countries", "value"),
    Input("oa", "value"),
)
def update_sample_charts(years, countries, oa):
    countries, oa = countries or [], oa or []
    n = 0
    if oa:
        where, params = paper_filter(years, oa)
        extra, extra_params = country_filter(countries)
        if countries:
            where += f""" AND w.work_id IN (
                SELECT a.work_id FROM authorships a
                JOIN institutions i ON a.inst_id = i.inst_id
                WHERE 1=1{extra})"""
        n = int(query(f"SELECT COUNT(*) AS n FROM works w WHERE {where}",
                      params + extra_params)["n"][0])
    return (map_figure(years, countries, oa),
            institution_figure(years, countries, oa),
            f"{n:,} sample papers match your filters.")


if __name__ == "__main__":
    app.run(debug=False)
