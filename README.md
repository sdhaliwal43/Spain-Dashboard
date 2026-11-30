# 🇪🇸 Spain Economic Monitor

A Streamlit dashboard answering three questions:

1. **How is Spain growing compared with other European economies?**
2. **How is Spain's inflation doing?**
3. **What impact is ECB monetary policy having on Spain?**

## Indicators

| # | Indicator | Units | Frequency | Source (dataset / series key) | Transformation |
|---|---|---|---|---|---|
| 1 | Real GDP growth (ES, euro area, DE, FR, IT) | % y/y | Quarterly | Eurostat `namq_10_gdp` (B1GQ, SCA, CLV_PCH_SM) | None. Published y/y rate of chain-linked volumes, seasonally and calendar adjusted |
| 2 | Unemployment rate (same countries) | % of labour force, SA | Monthly | Eurostat `une_rt_m` | None |
| 3 | HICP headline inflation (same countries) | % y/y | Monthly | Eurostat `prc_hicp_minr` (RCH_A, TOTAL) | None |
| 4 | HICP core inflation (ES, euro area) | % y/y | Monthly | Eurostat `prc_hicp_minr` (RCH_A, TOT_X_NRG_FOOD) | None. Excludes energy, food, alcohol and tobacco |
| 5 | ECB deposit facility rate | % per year | Daily | ECB `FM.D.U2.EUR.4F.KR.DFR.LEV` | None |
| 6 | 10-year government bond yields (ES, DE, IT, FR) and Spain–Germany spread | %, spread in basis points | Monthly | Eurostat `irt_lt_mcby_m` | Spread = (ES − DE) × 100 |
| 7 | EUR/USD | **US dollars per 1 euro** (a rise = stronger euro) | Daily | ECB `EXR.D.USD.EUR.SP00.A` | None |

**Sample period:** 2015 to latest. That covers the pre-COVID baseline, the pandemic, the 2022 inflation surge, the 2022–23 ECB hikes and the 2024–25 cuts. The sidebar sets the start year shown on the charts.

**Notes**
- The euro area is **EA21**, the 21 euro countries including Bulgaria, which joined on 1 Jan 2026. Eurostat back-calculates it for earlier years.
- From January 2026 the HICP uses the **ECOICOP version 2** classification with 2025 = 100. `prc_hicp_minr` is the new monthly dataset, and Eurostat publishes ECOICOP 2 back series to 1996.

## How the automatic refresh works
- The app downloads every series directly from the Eurostat and ECB APIs, with no API keys needed.
- Data are cached for **6 hours**. After that, the next visit downloads fresh data and redraws all charts. The **🔄 Refresh now** button forces a download.
- The banner shows the **last successful refresh** time in UTC and Chicago time. Each chart caption shows its own **latest observation** date, which is when the source last published.
- The **Data, refresh log & verification** tab records every refresh: timestamp, result, and status of each series. A refresh is successful even when the sources have published nothing new.
- If one source is down, the other charts still load, and that series is retried on the next refresh.

## Setup (GitHub web editor + Streamlit Community Cloud)
1. Create a new GitHub repository, e.g. `spain-dashboard`.
2. **Add file → Create new file** three times and paste in `app.py`, `requirements.txt` and `README.md`. Commit each one.
3. Go to [share.streamlit.io](https://share.streamlit.io) → **Create app** → choose the repo, branch `main`, main file `app.py` → **Deploy**.

## Verification
Open the **Data, refresh log & verification** tab. For each series it lists the latest Spain value and date, with a link to the original Eurostat or ECB page. Open each link, find the same date, and confirm that the value matches.

## Refresh evidence
Click **🔄 Refresh now**, open the refresh log tab, and take a screenshot showing the new log row and the banner timestamp.

---
Built with an AI coding agent (Claude, Anthropic). Data: Eurostat and the European Central Bank.
