# Evidence of verification

## 1. Data checks: one observation per series against the original source

Each value below was read from the dashboard's own CSV output and compared with the
**original publisher's** web page (not the API the pipeline downloads from).
Checked on 27 Nov 2026 (current account and TWD source re-checked 29 Nov 2026). Screenshots are in `evidence/`.

| # | Series (chart) | Observation checked | Dashboard value | Value on original source | Original source page | Match | Screenshot |
|---|---|---|---|---|---|---|---|
| 1 | TWD per USD | 20 Nov 2026 | 32.97 | 32.9700 | Federal Reserve Board, H.10 historical rates for the New Taiwan dollar (federalreserve.gov/releases/h10/hist/dat00_ta.htm). This page is now also the download source. | ✅ | `1_twdusd_fed_h10.jpg` |
| 2 | Real effective exchange rate (broad, 2020=100) | Oct 2026 | 95.84 | 95.840 | BIS Data Portal, series M.R.B.TW, table view | ✅ | `2_reer_bis_portal.jpg` |
| 3 | Current account, % of GDP (rolling 4 quarters) | 2026 Q3 | 24.65% | CBC current account 2025Q4–2026Q3 = 69,690 + 62,586 + 57,552 + 68,785 = US$258,613 mn; DGBAS nominal GDP, same quarters = 259,465 + 253,801 + 257,559 + 278,256 = US$1,049,081 mn; 258,613 ÷ 1,049,081 = **24.65%** (recomputed by hand from the two official files) | CBC open data BPA2Q01 (balance of payments, quarterly); DGBAS national accounts | ✅ | — |
| 4 | Merchandise exports | Oct 2026 | level US$96.76 bn; YoY +58.92% | US$967.6億 (=96.76 bn); +58.9% YoY | Ministry of Finance press release "115年10月海關進出口貿易初步統計" (9 Nov 2026) | ✅ (this also checks our YoY transformation) | `4_exports_mof_release.jpg` |
| 5 | CPI inflation, headline and core | Oct 2026 | 2.33% / 2.23% | 2.33% / 2.23% | DGBAS key indicators page, CPI (stat.gov.tw) | ✅ | `5_cpi_dgbas.jpg` |
| 6 | Real GDP growth | 2026 Q3 (preliminary) | 14.39% | 14.39% | DGBAS key indicators page, economic growth (stat.gov.tw) | ✅ | `6_gdp_dgbas.jpg` |
| 7 | Policy (discount) rate | Rate in effect Nov 2026 | 2.000%, since 22 Mar 2024 | 2%, last changed 2024/3/22 | Central Bank (CBC) discount-rate history page | ✅ | `7_policy_rate_cbc.jpg` |
| 8 | FX reserves | End-Oct 2026 | US$596.44 bn | US$5,964.37億 (=596.437 bn), down 43.08億 on the month (dashboard: 600.75 → 596.44) | CBC press release "115年10月底外匯存底" (5 Nov 2026) | ✅ | `8_fx_reserves_cbc.jpg` |

Parser checks I also ran:

- The CBC reserves CSV writes October as `2021.1` (a dropped trailing zero). The parser treats a one-digit month as ×10, and the output has exactly 12 months for every full year from 2016 to 2025.
- The MOF trade file mixes annual totals and year-to-date rows (e.g. `115年 (1~10月)`) with monthly rows. Only monthly rows are kept.
- DGBAS and MOF dates use the ROC (Minguo) calendar (115年 = 2026). They are converted by adding 1911.

**Note on sources.** The first GitHub run (29 Nov 2026) showed that FRED (time-out) and the IMF API (403 Forbidden) block GitHub's cloud servers. TWD/USD now downloads from the Federal Reserve's own H.10 page, with FRED as a backup. The current account now uses Taiwan's central bank balance-of-payments data instead of the IMF WEO. (An IMF cross-check on 27 Nov 2026 showed 22% of GDP for 2026, consistent with these figures.)

## 2. Refresh demonstration

**Failure handling (tested).** I deliberately corrupted one source (REER) and re-ran the pipeline. The other 8 sources updated. REER kept its previous data and was flagged `stale` on the dashboard. "Last successful refresh" stayed at the previous fully successful run. The log recorded `FAILED (kept previous data)`.

**Scheduled refresh on GitHub (to be completed after setup):**
1. In the repository, open **Actions → Refresh Taiwan dashboard → Run workflow**.
2. When the run turns green, open it and expand the *Download data from the sources* step. It prints one line per series:
   ```
   OK    twdusd         n= 2720  latest 2026-11-20 = 32.97
   OK    reer           n=  130  latest 2026-10 = 95.84
   ...
   Run 2026-11-28 09:17 UTC: 9 sources OK, 0 failed.
   ```
3. Screenshot that log, and the dashboard header showing **Last successful refresh** with the new time. Add both screenshots here.
4. The commit history will show a "Data refresh <timestamp>" commit for each run, and `data/refresh_log.csv` keeps a permanent per-series log.

The values need not change between runs if no source has published new data. The refresh time still updates.
