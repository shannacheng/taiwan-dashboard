# Prompt used to produce the dashboard

AI coding agent: **Claude (Anthropic)**, used as an agent that could write and run code, search the web, and use a browser.

## 1. Initial instruction (verbatim)

> I have an assignment for my international finance class. Let's work on it.
> *[pasted the assignment brief: choose one country, use an AI coding agent to build a dashboard that answers a question and updates automatically; 4–8 indicators from primary sources; label units, frequency, source and latest observation; explain quotation conventions and transformations; automate and verify the refresh; submit the dashboard, the prompt and evidence of verification]*
> *[attached the course case packet with the Colombia example dashboard]*

## 2. Decisions given when the agent asked

- Country: **Taiwan**
- Question: *Is the AI-chip export boom strengthening the New Taiwan dollar, and how is the central bank responding?*
- Automation: **GitHub Actions** (scheduled in the cloud; publish the page with GitHub Pages)

## 3. Consolidated prompt (reproducible version)

> Build an automatically refreshing macro dashboard for **Taiwan** that helps answer: *"Is Taiwan's AI-server export boom strengthening the New Taiwan dollar, and how is the central bank responding?"*
>
> **Indicators (8), primary sources only, sample from January 2016:**
> 1. Real GDP growth, YoY %, quarterly (DGBAS)
> 2. Merchandise exports, YoY % change in US$ value, monthly (Ministry of Finance; compute YoY yourself from the levels and state the formula)
> 3. Current account balance, % of GDP, rolling 4-quarter sums (Central Bank BoP current account ÷ DGBAS nominal GDP in US$)
> 4. Foreign exchange reserves, US$ bn, end of month (Central Bank of the ROC (Taiwan))
> 5. TWD per USD, daily (Federal Reserve H.10 page; FRED as backup). State the quotation convention: a rise = TWD depreciation.
> 6. Real effective exchange rate, broad, 2020 = 100, monthly (BIS). State that a rise = real appreciation.
> 7. CBC discount rate, converted from change dates to the rate in effect at each month end (CBC)
> 8. Headline and core CPI inflation, YoY %, monthly (DGBAS)
>
> **Each chart must show:** title, units, frequency, source with a link, latest observation value and date, and a note explaining any transformation or quotation convention.
>
> **Automation:** a Python script downloads every series, writes tidy CSVs, and appends to a refresh log. A second script builds a static HTML page (Plotly). A GitHub Actions workflow runs both daily and commits the results. GitHub Pages serves the page from `docs/`. Show the **last successful refresh time separately** from each series' latest observation date. If one source fails, keep its previous data, flag it as stale, and do not update the "last successful refresh" time.
>
> **Verification:** test each endpoint before writing parsers. Check one observation per series against the original publisher's own page and record the result. Demonstrate the refresh with the workflow log.
>
> Follow the layout of the course example (Colombia dashboard): pairs of small line charts grouped by theme.

## 4. Follow-up instruction after the first live run

> *[shared the GitHub Actions log: FRED timed out and the IMF API returned 403 Forbidden; the page build then crashed]*
> Fix it.

The agent switched both series to sources that allow cloud servers, shortened the retries, and made the page show "data unavailable" for a missing series instead of crashing.

## 5. How the AI was used (for transparency)

- The agent found and tested the data endpoints for each agency, including undocumented query URLs for the DGBAS statistical database, and fixed parsing issues it found (ROC calendar dates, the CBC "2021.1 = October" date quirk, an end-date bug in the quarterly GDP query).
- It wrote `fetch_data.py`, `build_dashboard.py` and the workflow, then ran the parsers on a real data snapshot to build the example dashboard.
- It verified one value per series against each publisher's web page (see `VERIFICATION.md`).
- Remaining judgement calls were mine: country, question, indicator choice and interpretation.
