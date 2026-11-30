"""
Spain Economic Monitor
How is Spain growing vs. Europe, how is inflation doing, and what impact does the ECB have?

Data are pulled live from primary sources (Eurostat and the European Central Bank)
and cached for 6 hours, so the dashboard refreshes itself automatically on that schedule.
"""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import io

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
REFRESH_HOURS = 6
START = "2015-01"
CHICAGO = ZoneInfo("America/Chicago")

EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
ECB = "https://data-api.ecb.europa.eu/service/data/"

PEERS = ["ES", "EA21", "DE", "FR", "IT"]
NAMES = {"ES": "Spain", "EA21": "Euro area", "EA": "Euro area", "DE": "Germany",
         "FR": "France", "IT": "Italy"}
COLORS = {"Spain": "#C60B1E", "Euro area": "#1F4E9C", "Germany": "#8C8C8C",
          "France": "#B5B5B5", "Italy": "#5E5E5E", "Spain core": "#F1A400",
          "ECB deposit rate": "#1F4E9C", "Spread": "#F1A400", "EUR/USD": "#1F4E9C"}

# One place for every series definition. Fix a code here if a source ever changes it.
SERIES = {
    "gdp": {
        "title": "Real GDP growth",
        "source": "eurostat", "dataset": "namq_10_gdp",
        "filters": {"na_item": "B1GQ", "s_adj": "SCA", "unit": "CLV_PCH_SM"},
        "geos": PEERS,
        "units": "% change vs. same quarter of previous year",
        "freq": "Quarterly",
        "transform": "None. Eurostat publishes the y/y growth rate of chain-linked volumes, "
                     "seasonally and calendar adjusted.",
        "link": "https://ec.europa.eu/eurostat/databrowser/view/namq_10_gdp/default/table",
    },
    "unemp": {
        "title": "Unemployment rate",
        "source": "eurostat", "dataset": "une_rt_m",
        "filters": {"s_adj": "SA", "age": "TOTAL", "sex": "T", "unit": "PC_ACT"},
        "geos": PEERS,
        "units": "% of labour force, seasonally adjusted",
        "freq": "Monthly",
        "transform": "None.",
        "link": "https://ec.europa.eu/eurostat/databrowser/view/une_rt_m/default/table",
    },
    "hicp": {
        "title": "HICP inflation (headline)",
        "source": "eurostat", "dataset": "prc_hicp_minr",
        "filters": {"unit": "RCH_A", "coicop18": "TOTAL"},
        "geos": PEERS,
        "units": "% change vs. same month of previous year",
        "freq": "Monthly",
        "transform": "None. Annual rate of change as published (ECOICOP ver. 2, 2025=100).",
        "link": "https://ec.europa.eu/eurostat/databrowser/view/prc_hicp_minr/default/table",
    },
    "core": {
        "title": "HICP core inflation (excl. energy, food, alcohol & tobacco)",
        "source": "eurostat", "dataset": "prc_hicp_minr",
        "filters": {"unit": "RCH_A", "coicop18": "TOT_X_NRG_FOOD"},
        "geos": ["ES", "EA21"],
        "units": "% change vs. same month of previous year",
        "freq": "Monthly",
        "transform": "None. Annual rate of change as published (ECOICOP ver. 2, 2025=100).",
        "link": "https://ec.europa.eu/eurostat/databrowser/view/prc_hicp_minr/default/table",
    },
    "dfr": {
        "title": "ECB deposit facility rate",
        "source": "ecb", "key": "FM/D.U2.EUR.4F.KR.DFR.LEV",
        "units": "% per year",
        "freq": "Daily (changes only at ECB policy meetings)",
        "transform": "None.",
        "link": "https://data.ecb.europa.eu/data/datasets/FM/FM.D.U2.EUR.4F.KR.DFR.LEV",
    },
    "yields": {
        "title": "10-year government bond yields",
        "source": "eurostat", "dataset": "irt_lt_mcby_m",
        "filters": {"int_rt": "MCBY"},
        "geos": ["ES", "DE", "IT", "FR"],
        "units": "% per year (monthly average); spread in basis points",
        "freq": "Monthly",
        "transform": "Spread = (Spain yield − Germany yield) × 100, in basis points.",
        "link": "https://ec.europa.eu/eurostat/databrowser/view/irt_lt_mcby_m/default/table",
    },
    "eurusd": {
        "title": "EUR/USD exchange rate",
        "source": "ecb", "key": "EXR/D.USD.EUR.SP00.A",
        "units": "US dollars per 1 euro (a rise = stronger euro)",
        "freq": "Daily (ECB reference rate, business days)",
        "transform": "None.",
        "link": "https://data.ecb.europa.eu/data/datasets/EXR/EXR.D.USD.EUR.SP00.A",
    },
}

# ---------------------------------------------------------------------------
# Data retrieval
# ---------------------------------------------------------------------------
def _to_date(period: str) -> pd.Timestamp:
    """Convert '2026-Q2', '2026-09' or '2026-09-15' to a timestamp."""
    if "Q" in period:
        return pd.Period(period.replace("-", ""), freq="Q").to_timestamp()
    return pd.Timestamp(period)


def fetch_eurostat(dataset, filters, geos):
    params = [(k, v) for k, v in filters.items()]
    params += [("geo", g) for g in geos]
    params.append(("sinceTimePeriod", START))
    r = requests.get(EUROSTAT + dataset, params=params, timeout=60)
    r.raise_for_status()
    js = r.json()

    # JSON-stat 2.0: values are stored flat; rebuild each observation's coordinates.
    ids, sizes = js["id"], js["size"]
    cats = {}
    for d in ids:
        index = js["dimension"][d]["category"]["index"]
        cats[d] = sorted(index, key=index.get)
    rows = []
    for flat, value in js["value"].items():
        flat = int(flat)
        coords = {}
        for d, size in zip(reversed(ids), reversed(sizes)):
            coords[d] = cats[d][flat % size]
            flat //= size
        rows.append({"geo": coords["geo"], "date": _to_date(coords["time"]), "value": value})
    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError("No observations returned")
    df["name"] = df["geo"].map(NAMES).fillna(df["geo"])
    return df.sort_values(["geo", "date"]).reset_index(drop=True)


def fetch_ecb(key):
    url = f"{ECB}{key}?format=csvdata&startPeriod={START}-01"
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))[["TIME_PERIOD", "OBS_VALUE"]]
    df.columns = ["date", "value"]
    df["date"] = pd.to_datetime(df["date"])
    df = df.dropna()
    if df.empty:
        raise ValueError("No observations returned")
    return df.sort_values("date").reset_index(drop=True)


@st.cache_resource
def refresh_log():
    """Log of refresh runs; kept for as long as the app server is running."""
    return []


@st.cache_data(ttl=REFRESH_HOURS * 3600, show_spinner="Downloading latest data from Eurostat and the ECB…")
def load_all():
    data, status = {}, {}
    for sid, cfg in SERIES.items():
        try:
            if cfg["source"] == "eurostat":
                data[sid] = fetch_eurostat(cfg["dataset"], cfg["filters"], cfg["geos"])
            else:
                data[sid] = fetch_ecb(cfg["key"])
            status[sid] = "OK"
        except Exception as e:  # keep going if one source fails
            data[sid] = None
            status[sid] = f"FAILED: {type(e).__name__}"
    stamp = datetime.now(timezone.utc)
    ok = sum(v == "OK" for v in status.values())
    refresh_log().append({
        "Refresh time (UTC)": stamp.strftime("%Y-%m-%d %H:%M:%S"),
        "Refresh time (Chicago)": stamp.astimezone(CHICAGO).strftime("%Y-%m-%d %H:%M:%S"),
        "Result": "Success" if ok == len(SERIES) else f"Partial ({ok}/{len(SERIES)} series)",
        **{SERIES[s]["title"]: v for s, v in status.items()},
    })
    return data, status, stamp


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def spain(df):
    return df[df["geo"] == "ES"] if df is not None and "geo" in df else df


def latest(df, geo=None):
    """Latest (date, value) for a series, optionally for one country."""
    if df is None:
        return None, None
    d = df[df["geo"] == geo] if geo else df
    d = d.dropna(subset=["value"])
    if d.empty:
        return None, None
    row = d.iloc[-1]
    return row["date"], row["value"]


def year_ago(df, geo=None):
    """Value about 12 months before the latest observation."""
    if df is None:
        return None
    d = df[df["geo"] == geo] if geo else df
    d = d.dropna(subset=["value"])
    if d.empty:
        return None
    target = d["date"].iloc[-1] - pd.DateOffset(years=1)
    prior = d[d["date"] <= target]
    return None if prior.empty else prior["value"].iloc[-1]


def fmt_date(ts, freq):
    if ts is None:
        return "n/a"
    if freq.startswith("Quarterly"):
        return f"{ts.year}-Q{ts.quarter}"
    if freq.startswith("Monthly"):
        return ts.strftime("%b %Y")
    return ts.strftime("%d %b %Y")


def latest_obs(sid):
    df = DATA[sid]
    if df is None:
        return "n/a"
    geo = "ES" if "geo" in df else None
    return fmt_date(latest(df, geo)[0], SERIES[sid]["freq"])


def caption(sid, extra=""):
    c = SERIES[sid]
    st.caption(
        f"**Units:** {c['units']} · **Frequency:** {c['freq']} · "
        f"**Source:** [{'Eurostat' if c['source'] == 'eurostat' else 'European Central Bank'}]({c['link']}) · "
        f"**Latest observation:** {latest_obs(sid)} · **Transformation:** {c['transform']} {extra}"
    )


def line_chart(df, title, ytitle, start, hline=None, step=False):
    fig = go.Figure()
    for name, g in df[df["date"] >= start].groupby("name", sort=False):
        is_es = name.startswith("Spain")
        fig.add_trace(go.Scatter(
            x=g["date"], y=g["value"], name=name, mode="lines",
            line=dict(color=COLORS.get(name), width=3.5 if is_es else 1.8,
                      shape="hv" if step else "linear"),
        ))
    if hline is not None:
        fig.add_hline(y=hline[0], line_dash="dash", line_color="black",
                      annotation_text=hline[1], annotation_position="top left")
    fig.update_layout(title=title, yaxis_title=ytitle, height=400, hovermode="x unified",
                      legend=dict(orientation="h", y=-0.15), margin=dict(t=50, b=10))
    return fig


def missing(sid):
    st.warning(f"{SERIES[sid]['title']} could not be downloaded on the last refresh. "
               f"It will be retried automatically.")


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Spain Economic Monitor", page_icon="🇪🇸", layout="wide")

DATA, STATUS, STAMP = load_all()

st.title("🇪🇸 Spain Economic Monitor")
st.markdown(
    "**Questions:** (1) How is Spain growing compared with other European economies? "
    "(2) How is inflation doing? (3) What impact is ECB monetary policy having on Spain?"
)

c1, c2 = st.columns([3, 1])
c1.info(
    f"**Last successful data refresh:** {STAMP.strftime('%Y-%m-%d %H:%M UTC')} "
    f"({STAMP.astimezone(CHICAGO).strftime('%Y-%m-%d %I:%M %p')} Chicago). "
    f"Data refresh automatically every {REFRESH_HOURS} hours. "
    f"Each chart shows its own *latest observation* date, which is when the source last published data."
)
if c2.button("🔄 Refresh now"):
    load_all.clear()
    st.rerun()

start = pd.Timestamp(st.sidebar.slider("Start year", 2015, 2025, 2019), 1, 1)
st.sidebar.markdown(
    "**Comparison group:** Spain, euro area (EA21, the 21 countries using the euro since "
    "Bulgaria joined in Jan 2026; Eurostat back-calculates it for earlier years), Germany, France, Italy."
)

# KPI row ---------------------------------------------------------------------
def kpi(col, label, sid, geo, unit, bp=False):
    d, v = latest(DATA[sid], geo)
    prev = year_ago(DATA[sid], geo)
    if v is None:
        col.metric(label, "n/a")
        return
    delta = None
    if prev is not None:
        delta = f"{(v - prev) * (100 if bp else 1):+.{0 if bp else 2}f}{' bp' if bp else ' pp' if unit == '%' else ''} vs 1y ago"
    val = f"{v * 100:.0f} bp" if bp else (f"{v:.4f}" if unit == "" else f"{v:.1f}%")
    col.metric(f"{label} ({fmt_date(d, SERIES[sid]['freq'])})", val, delta, delta_color="off")

spread_df = None
if DATA["yields"] is not None:
    y = DATA["yields"].pivot_table(index="date", columns="geo", values="value")
    if {"ES", "DE"} <= set(y.columns):
        spread_df = (y["ES"] - y["DE"]).dropna().rename("value").reset_index()

k = st.columns(6)
kpi(k[0], "Spain GDP y/y", "gdp", "ES", "%")
kpi(k[1], "Spain inflation", "hicp", "ES", "%")
kpi(k[2], "Euro-area inflation", "hicp", "EA21", "%")
kpi(k[3], "Spain unemployment", "unemp", "ES", "%")
kpi(k[4], "ECB deposit rate", "dfr", None, "%")
kpi(k[5], "EUR/USD", "eurusd", None, "")

tab1, tab2, tab3, tab4 = st.tabs(
    ["1 · Growth vs Europe", "2 · Inflation", "3 · ECB impact", "Data, refresh log & verification"]
)

# 1. Growth --------------------------------------------------------------------
with tab1:
    if DATA["gdp"] is not None:
        _, es = latest(DATA["gdp"], "ES")
        _, ea = latest(DATA["gdp"], "EA21")
        if es is not None and ea is not None:
            st.markdown(f"**Takeaway:** Spain's economy grew **{es:.1f}%** year-on-year in the latest quarter, "
                        f"versus **{ea:.1f}%** for the euro area, "
                        f"{'outpacing' if es > ea else 'lagging'} the bloc by {abs(es - ea):.1f} percentage points.")
        st.plotly_chart(line_chart(DATA["gdp"], "Real GDP growth, % y/y", "% y/y", start,
                                   hline=(0, "")), width="stretch")
        caption("gdp")
    else:
        missing("gdp")

    if DATA["unemp"] is not None:
        st.plotly_chart(line_chart(DATA["unemp"], "Unemployment rate", "% of labour force", start),
                        width="stretch")
        caption("unemp")
    else:
        missing("unemp")

# 2. Inflation -----------------------------------------------------------------
with tab2:
    if DATA["hicp"] is not None:
        _, es = latest(DATA["hicp"], "ES")
        _, ea = latest(DATA["hicp"], "EA21")
        if es is not None and ea is not None:
            st.markdown(f"**Takeaway:** Spanish inflation is **{es:.1f}%** versus **{ea:.1f}%** in the euro area, "
                        f"{abs(es - 2):.1f} pp {'above' if es > 2 else 'below'} the ECB's 2% target.")
        st.plotly_chart(line_chart(DATA["hicp"], "HICP inflation, % y/y", "% y/y", start,
                                   hline=(2, "ECB target 2%")), width="stretch")
        caption("hicp")
    else:
        missing("hicp")

    if DATA["hicp"] is not None and DATA["core"] is not None:
        both = pd.concat([
            spain(DATA["hicp"]).assign(name="Spain"),
            spain(DATA["core"]).assign(name="Spain core"),
            DATA["core"][DATA["core"]["geo"] == "EA21"].assign(name="Euro area"),
        ])
        st.plotly_chart(line_chart(both, "Headline vs core inflation (Spain) and euro-area core",
                                   "% y/y", start, hline=(2, "ECB target 2%")), width="stretch")
        caption("core", "Euro-area line here is core inflation.")
    else:
        missing("core")

# 3. ECB impact ----------------------------------------------------------------
with tab3:
    st.markdown("Spain has no monetary policy of its own: the ECB sets one interest rate for all euro "
                "members. These charts show how that rate compares with Spain's inflation, and how "
                "it feeds through to Spanish borrowing costs and the euro.")
    if DATA["dfr"] is not None and DATA["hicp"] is not None:
        d = DATA["dfr"].assign(name="ECB deposit rate")
        comb = pd.concat([d, spain(DATA["hicp"]).assign(name="Spain")])
        _, rate = latest(DATA["dfr"])
        _, es = latest(DATA["hicp"], "ES")
        if rate is not None and es is not None:
            st.markdown(f"**Takeaway:** the ECB deposit rate is **{rate:.2f}%** and Spanish inflation is "
                        f"**{es:.1f}%**, a real policy rate of about **{rate - es:+.1f}%** for Spain "
                        f"({'restrictive' if rate - es > 0 else 'still accommodative'} from Spain's point of view).")
        fig = line_chart(comb, "ECB deposit facility rate vs Spain HICP inflation", "%", start)
        fig.data[0].line.shape = "hv"
        st.plotly_chart(fig, width="stretch")
        caption("dfr", "Spain inflation series: see Inflation tab.")
    else:
        missing("dfr")

    if DATA["yields"] is not None:
        st.plotly_chart(line_chart(DATA["yields"], "10-year government bond yields", "%", start),
                        width="stretch")
        if spread_df is not None:
            s = spread_df.assign(value=spread_df["value"] * 100, name="Spread")
            st.plotly_chart(line_chart(s, "Spain – Germany 10-year spread", "basis points", start),
                            width="stretch")
        caption("yields")
    else:
        missing("yields")

    if DATA["eurusd"] is not None:
        st.plotly_chart(line_chart(DATA["eurusd"].assign(name="EUR/USD"), "EUR/USD (US$ per €)",
                                   "US$ per €", start), width="stretch")
        caption("eurusd")
    else:
        missing("eurusd")

# 4. Data, log, verification ---------------------------------------------------
with tab4:
    st.subheader("Refresh log")
    st.caption("One row per data download. A refresh counts as successful even if the sources "
               "have published no new data since the previous one.")
    st.dataframe(pd.DataFrame(refresh_log()[::-1]), width="stretch", hide_index=True)

    st.subheader("Verification: latest Spain observation for each series")
    rows = []
    for sid, cfg in SERIES.items():
        df = DATA[sid]
        geo = "ES" if df is not None and "geo" in df else None
        d, v = latest(df, geo)
        rows.append({
            "Series": cfg["title"] + (" (Spain)" if geo else ""),
            "Latest observation": fmt_date(d, cfg["freq"]),
            "Value": None if v is None else round(v, 4),
            "Units": cfg["units"],
            "Check it here": cfg["link"],
            "Status": STATUS[sid],
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True,
                 column_config={"Check it here": st.column_config.LinkColumn()})

    st.subheader("Download all data")
    frames = []
    for sid, df in DATA.items():
        if df is not None:
            out = df.copy()
            out["series"] = SERIES[sid]["title"]
            frames.append(out)
    if frames:
        csv = pd.concat(frames)[["series", "geo", "date", "value"]] if "geo" in pd.concat(frames) \
            else pd.concat(frames)
        st.download_button("Download CSV", csv.to_csv(index=False), "spain_dashboard_data.csv")

st.divider()
st.caption("Sources: Eurostat (national accounts, labour force, HICP, bond yields) and the European "
           "Central Bank Data Portal (policy rate, exchange rate). Built with an AI coding agent (Claude).")
