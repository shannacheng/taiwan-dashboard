"""
Taiwan macro dashboard: build docs/index.html from the CSVs in data/.
Run after fetch_data.py. The page is static (Plotly from a CDN) so GitHub Pages can host it.
"""
from __future__ import annotations

import csv
import html
import json
import shutil
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"

BLUE, ORANGE = "#257de0", "#f47230"   # categorical slots 1 and 2 (validated palette)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

QUESTION = ("Taiwan's AI-server export boom has pushed growth to multi-decade highs. "
            "Is that boom strengthening the New Taiwan dollar, and how is the central bank responding?")

# One entry per chart. 'series' lists (csv_name, legend label, color).
CHARTS = [
    {"section": "1 · Is the export boom real?",
     "id": "gdp", "title": "Real GDP growth", "units": "Year over year, %",
     "series": [("gdp_growth", "Real GDP", BLUE)], "kind": "bar",
     "freq": "Quarterly", "source": "DGBAS (Directorate-General of Budget, Accounting and Statistics), national accounts",
     "link": "https://nstatdb.dgbas.gov.tw/dgbasall/webMain.aspx?sys=210&funid=A018101010",
     "note": "Official growth rate as published by DGBAS (no transformation). The latest quarter is a preliminary estimate."},
    {"id": "exports", "title": "Merchandise exports", "units": "Year over year change in US$ value, %",
     "series": [("exports_yoy", "Exports", BLUE)], "kind": "line", "zero": True,
     "freq": "Monthly", "source": "Ministry of Finance, Department of Statistics: trade statistics (general trade system)",
     "link": "https://web02.mof.gov.tw/njswww/WebMain.aspx?sys=100&funid=defjsptgl",
     "note": "Transformation: 100 × (exports in month t ÷ exports in the same month a year earlier − 1), computed from US$-million levels. YoY removes seasonality; Lunar New Year timing can still move Jan/Feb."},

    {"section": "2 · How big is the external surplus?",
     "id": "ca", "title": "Current account balance", "units": "% of GDP, rolling 4 quarters",
     "series": [("ca_gdp", "Current account", BLUE)], "kind": "bar",
     "freq": "Quarterly", "source": "Central Bank of the ROC (Taiwan), balance of payments (BPA2Q01); DGBAS nominal GDP in US$",
     "link": "https://www.cbc.gov.tw/public/data/OpenData/經研處/BPA2Q01.csv",
     "note": "Transformation: (sum of the current account over the last 4 quarters) ÷ (sum of nominal GDP in US$ over the same 4 quarters) × 100. Positive = surplus."},
    {"id": "reserves", "title": "Foreign exchange reserves", "units": "US$ billions, end of month",
     "series": [("fx_reserves", "FX reserves", BLUE)], "kind": "line",
     "freq": "Monthly", "source": "Central Bank of the Republic of China (Taiwan), Foreign Exchange Department",
     "link": "https://www.cbc.gov.tw/public/data/OpenData/WebF3.csv",
     "note": "Level as published. Changes reflect intervention and valuation effects (bond prices, cross-currency moves), so they are only a rough proxy for intervention."},

    {"section": "3 · What is the currency doing?",
     "id": "twd", "title": "Nominal exchange rate", "units": "New Taiwan dollars per 1 US dollar",
     "series": [("twdusd", "TWD per USD", BLUE)], "kind": "line",
     "freq": "Daily (business days)", "source": "Federal Reserve Board, H.10 release (noon buying rates in New York); FRED DEXTAUS as backup",
     "link": "https://www.federalreserve.gov/releases/h10/hist/dat00_ta.htm",
     "note": "Quotation: TWD per USD (indirect for Taiwan). A RISE means the TWD WEAKENS. No transformation."},
    {"id": "reer", "title": "Real effective exchange rate", "units": "Index, 2020 = 100 (broad basket, 64 economies)",
     "series": [("reer", "REER", BLUE)], "kind": "line", "ref": 100,
     "freq": "Monthly (average)", "source": "Bank for International Settlements, effective exchange rate indices (WS_EER, M.R.B.TW)",
     "link": "https://data.bis.org/topics/EER/BIS,WS_EER,1.0/M.R.B.TW",
     "note": "CPI-deflated, trade-weighted. A RISE means the TWD gets STRONGER in real terms (opposite direction to the TWD/USD chart). Rebased by BIS, not by us."},

    {"section": "4 · How is the central bank responding?",
     "id": "rate", "title": "Central bank policy rate (discount rate)", "units": "Percent per year",
     "series": [("policy_rate", "Discount rate", BLUE)], "kind": "step",
     "freq": "Changes at quarterly board meetings; shown as rate in effect at month end",
     "source": "Central Bank of the Republic of China (Taiwan), rediscount rate history (EG28D01)",
     "link": "https://www.cbc.gov.tw/tw/lp-640-1-1-60.html",
     "note": "Transformation: the list of rate-change dates is converted to the rate in effect at the end of each month."},
    {"id": "cpi", "title": "Consumer price inflation", "units": "Year over year, %",
     "series": [("cpi_headline", "Headline CPI", BLUE), ("cpi_core", "Core CPI (excl. fruit, vegetables & energy)", ORANGE)],
     "kind": "line", "ref": 2,
     "freq": "Monthly", "source": "DGBAS, consumer price index (base 2021 = 100)",
     "link": "https://nstatdb.dgbas.gov.tw/dgbasall/webMain.aspx?sys=210&funid=A030101015",
     "note": "Official YoY rates published by DGBAS. Dotted line at 2% = CBC's informal comfort level. The last 3 months can be revised."},
]


def read(name):
    with open(DATA / f"{name}.csv", encoding="utf-8") as f:
        return [(r["date"], float(r["value"])) for r in csv.DictReader(f)]


def to_x(d: str) -> str:
    """Map 'YYYY-MM', 'YYYY-Qn', 'YYYY' and 'YYYY-MM-DD' to an ISO date Plotly understands."""
    if "-Q" in d:
        y, q = d.split("-Q")
        return f"{y}-{3 * int(q) - 1:02d}-15"   # mid-quarter
    if len(d) == 4:
        return f"{d}-07-01"
    if len(d) == 7:
        return f"{d}-15"
    return d


def pretty(d: str) -> str:
    if "-Q" in d:
        return d.replace("-", " ")
    if len(d) == 4:
        return d
    if len(d) == 7:
        y, m = d.split("-")
        return f"{MONTHS[int(m) - 1]} {y}"
    y, m, dd = d.split("-")
    return f"{int(dd)} {MONTHS[int(m) - 1]} {y}"


def fmt(v, units):
    if "billions" in units:
        return f"{v:,.1f}"
    return f"{v:,.2f}"


def chart_payload(c, meta):
    traces, latest_txt = [], ""
    if c["kind"] == "bar_proj":
        rows = read(c["series"][0][0])
        this_year = date.today().year
        act = [(d, v) for d, v in rows if int(d) < this_year]
        proj = [(d, v) for d, v in rows if int(d) >= this_year]
        traces.append({"type": "bar", "name": "Actual", "x": [to_x(d) for d, _ in act], "y": [v for _, v in act],
                       "marker": {"color": BLUE}, "hovertemplate": "%{x|%Y}: %{y:.1f}% of GDP<extra>Actual</extra>"})
        traces.append({"type": "bar", "name": "IMF projection", "x": [to_x(d) for d, _ in proj], "y": [v for _, v in proj],
                       "marker": {"color": "rgba(37,125,224,0.30)", "line": {"color": BLUE, "width": 1},
                                  "pattern": {"shape": "/", "fgcolor": BLUE, "size": 6}},
                       "hovertemplate": "%{x|%Y}: %{y:.1f}% of GDP<extra>IMF projection</extra>"})
        d, v = act[-1]
        latest_txt = f"{v:.1f} · {d} (latest actual; projections to {proj[-1][0]})" if proj else f"{v:.1f} · {d}"
        return traces, latest_txt

    for name, label, color in c["series"]:
        rows = read(name)
        x, y = [to_x(d) for d, _ in rows], [v for _, v in rows]
        t = {"name": label, "x": x, "y": y}
        if c["kind"] == "bar":
            t.update(type="bar", marker={"color": color}, hovertemplate="%{y:.2f}%<extra>" + label + "</extra>")
            t["customdata"] = [pretty(d) for d, _ in rows]
            t["hovertemplate"] = "%{customdata}: %{y:.2f}%<extra></extra>"
        else:
            t.update(type="scatter", mode="lines", line={"color": color, "width": 2,
                                                         "shape": "hv" if c["kind"] == "step" else "linear"})
            t["hovertemplate"] = "%{y:.2f}<extra>" + label + "</extra>"
        traces.append(t)
        d, v = rows[-1]
        piece = f"{fmt(v, c['units'])} · {pretty(d)}"
        if c["kind"] == "step":
            pm = meta.get("extra", {}).get("policy_rate_meta", {})
            if pm:
                piece = f"{v:.3f} · in effect since {pretty(pm['last_change'])}"
        latest_txt = piece if not latest_txt else latest_txt + f"  |  core {piece}"
    if len(c["series"]) > 1:
        latest_txt = "headline " + latest_txt
    return traces, latest_txt


def layout(c):
    lay = {
        "margin": {"l": 44, "r": 12, "t": 8, "b": 28}, "height": 250,
        "paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
        "font": {"family": "Inter, system-ui, -apple-system, Segoe UI, sans-serif", "size": 11, "color": "#666666"},
        "xaxis": {"showgrid": False, "linecolor": "#d9d9d9", "ticks": "outside", "tickcolor": "#d9d9d9"},
        "yaxis": {"gridcolor": "#ececec", "gridwidth": 1, "zeroline": False, "tickformat": ",~r"},
        "hovermode": "x unified" if c["kind"] in ("line", "step") else "closest",
        "hoverlabel": {"bgcolor": "#ffffff", "bordercolor": "#d9d9d9", "font": {"color": "#191919"}},
        "showlegend": len(c["series"]) > 1 or c["kind"] == "bar_proj",
        "legend": {"orientation": "h", "y": 1.12, "x": 0, "font": {"size": 11, "color": "#191919"}},
        "bargap": 0.25, "barmode": "overlay", "shapes": [],
    }
    if c["kind"] == "line" and c["id"] == "twd":
        lay["yaxis"]["autorange"] = True
    ref = c.get("ref", 0 if c.get("zero") or c["kind"] in ("bar", "bar_proj") else None)
    if ref is not None:
        lay["shapes"].append({"type": "line", "xref": "paper", "x0": 0, "x1": 1, "y0": ref, "y1": ref,
                              "line": {"color": "#9c9c9c", "width": 1, "dash": "dot" if ref else "solid"}})
    if lay["showlegend"]:
        lay["margin"]["t"] = 28
    return lay


def main():
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    DOCS.mkdir(exist_ok=True)
    (DOCS / "data").mkdir(exist_ok=True)
    for f in DATA.glob("*.csv"):
        shutil.copy(f, DOCS / "data" / f.name)

    cards, figs, current_section = [], {}, None
    for c in CHARTS:
        try:
            traces, latest = chart_payload(c, meta)
            figs[c["id"]] = {"data": traces, "layout": layout(c)}
        except FileNotFoundError:
            latest = "data unavailable: the source could not be downloaded yet (see refresh log)"
            figs[c["id"]] = {"data": [], "layout": layout(c)}
        s_ids = [s[0] for s in c["series"]]
        status = "stale" if any(meta["series"].get(s, {}).get("status") == "stale" for s in s_ids) else "ok"
        csv_links = " ".join(f'<a href="data/{s}.csv">{s}.csv</a>' for s in s_ids)
        if c.get("section"):
            if current_section:
                cards.append("</div>")
            cards.append(f'<h2>{html.escape(c["section"])}</h2><div class="grid">')
            current_section = c["section"]
        badge = ('<span class="badge stale" title="The last download of this series failed; showing the previous data">'
                 '⚠ stale</span>' if status == "stale" else "")
        cards.append(f"""
<section class="card">
  <div class="card-head"><h3>{html.escape(c['title'])} {badge}</h3><p class="units">{html.escape(c['units'])}</p></div>
  <div id="fig-{c['id']}" class="fig" role="img" aria-label="{html.escape(c['title'])} chart"></div>
  <p class="latest"><span class="lbl">Latest observation</span> {html.escape(latest)}</p>
  <dl class="meta">
    <dt>Frequency</dt><dd>{html.escape(c['freq'])}</dd>
    <dt>Source</dt><dd><a href="{c['link']}">{html.escape(c['source'])}</a></dd>
    <dt>Notes</dt><dd>{html.escape(c['note'])}</dd>
    <dt>Data</dt><dd>{csv_links}</dd>
  </dl>
</section>""")
    cards.append("</div>")

    # status table + refresh log
    rows = []
    for sid, s in meta["series"].items():
        ld = pretty(str(s['latest_date']))
        rows.append(f"<tr><td>{sid}</td><td>{ld}</td><td>{s['latest_value']}</td>"
                    f"<td>{s['n_obs']}</td><td>{s['last_success']}</td><td class='{s['status']}'>{s['status']}</td></tr>")
    log_lines = []
    log_path = DATA / "refresh_log.csv"
    if log_path.exists():
        with open(log_path, encoding="utf-8") as f:
            log_lines = list(csv.reader(f))[1:][-30:]
    log_html = "".join("<tr>" + "".join(f"<td>{html.escape(x)}</td>" for x in r[:6]) + "</tr>" for r in reversed(log_lines))

    last_ok = meta.get("last_successful_refresh", "never")
    last_run = meta.get("last_run", "never")
    fails = meta.get("last_run_failures", 0)
    mode_note = meta.get("mode_note", "")
    built = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    page = TEMPLATE.format(
        question=html.escape(QUESTION), cards="\n".join(cards), figs=json.dumps(figs),
        last_ok=last_ok, last_run=last_run, fails=fails, built=built,
        fail_note=(f'<span class="stale">{fails} source(s) failed on the last run — see log</span>' if fails else
                   '<span class="ok">all sources OK on the last run</span>'),
        mode_note=(f'<p class="mode">{html.escape(mode_note)}</p>' if mode_note else ""),
        status_rows="".join(rows), log_rows=log_html)
    (DOCS / "index.html").write_text(page, encoding="utf-8")
    print("wrote", DOCS / "index.html")


TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Taiwan macro dashboard</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>
<style>
  :root {{ --surface:#ffffff; --page:#f7f7f5; --ink:#191919; --ink2:#666666; --rule:#e4e4e4; --blue:#257de0; --warn:#b35c00; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--page); color:var(--ink); font:14px/1.5 Inter, system-ui, -apple-system, "Segoe UI", sans-serif; }}
  .wrap {{ max-width:1180px; margin:0 auto; padding:28px 20px 60px; }}
  header h1 {{ font-size:26px; margin:0 0 4px; letter-spacing:-0.01em; }}
  header .q {{ font-size:15px; color:var(--ink2); max-width:820px; margin:0 0 16px; }}
  .status {{ display:flex; flex-wrap:wrap; gap:8px 28px; background:var(--surface); border:1px solid var(--rule);
             border-radius:10px; padding:12px 16px; font-size:13px; }}
  .status b {{ font-weight:600; }}
  .status .k {{ color:var(--ink2); }}
  .mode {{ font-size:12px; color:var(--warn); margin:8px 0 0; }}
  h2 {{ font-size:17px; margin:32px 0 12px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(440px, 1fr)); gap:16px; }}
  .card {{ background:var(--surface); border:1px solid var(--rule); border-radius:10px; padding:14px 16px 12px; }}
  .card h3 {{ font-size:15px; margin:0; }}
  .units {{ margin:0; color:var(--ink2); font-size:12.5px; }}
  .fig {{ height:250px; margin-top:4px; }}
  .latest {{ margin:6px 0 8px; font-size:14px; font-weight:600; font-variant-numeric:tabular-nums; }}
  .latest .lbl {{ font-weight:400; color:var(--ink2); font-size:12px; margin-right:6px; }}
  dl.meta {{ display:grid; grid-template-columns:76px 1fr; gap:2px 10px; margin:0; font-size:12px; color:var(--ink2);
             border-top:1px solid var(--rule); padding-top:8px; }}
  dl.meta dt {{ font-weight:600; color:var(--ink); }}
  dl.meta dd {{ margin:0; }}
  a {{ color:#1b64be; }}
  .badge.stale {{ font-size:11px; color:var(--warn); border:1px solid var(--warn); border-radius:4px; padding:0 4px; margin-left:4px; }}
  table {{ border-collapse:collapse; width:100%; font-size:12.5px; background:var(--surface); font-variant-numeric:tabular-nums; }}
  th, td {{ text-align:left; padding:5px 8px; border-bottom:1px solid var(--rule); }}
  th {{ color:var(--ink2); font-weight:600; }}
  td.ok, .ok {{ color:#008a17; }} td.stale, .stale {{ color:var(--warn); }}
  details {{ margin-top:14px; }} summary {{ cursor:pointer; font-weight:600; }}
  footer {{ margin-top:32px; font-size:12px; color:var(--ink2); }}
  @media (max-width:520px) {{ .grid {{ grid-template-columns:1fr; }} }}
</style></head>
<body><div class="wrap">
<header>
  <h1>Taiwan · Macro &amp; currency monitor</h1>
  <p class="q"><b>Question.</b> {question}</p>
  <div class="status">
    <div><span class="k">Last successful refresh</span> <b>{last_ok}</b></div>
    <div><span class="k">Last run</span> <b>{last_run}</b> · {fail_note}</div>
    <div><span class="k">Schedule</span> <b>daily, 09:17 UTC</b> (GitHub Actions)</div>
    <div><span class="k">Page built</span> {built}</div>
  </div>
  {mode_note}
  <p class="units" style="margin-top:8px">"Latest observation" on each chart is the period the data refer to, which is separate from when this page last fetched them.</p>
</header>
{cards}
<h2>Data status &amp; refresh log</h2>
<table><thead><tr><th>Series</th><th>Latest observation</th><th>Value</th><th>Obs.</th><th>Last fetched OK</th><th>Status</th></tr></thead>
<tbody>{status_rows}</tbody></table>
<details><summary>Refresh log (most recent 30 entries)</summary>
<table><thead><tr><th>Run (UTC)</th><th>Series</th><th>Status</th><th>Obs.</th><th>Latest obs.</th><th>Value</th></tr></thead>
<tbody>{log_rows}</tbody></table></details>
<footer>Sample: January 2016 onward. All data come from official primary sources linked on each chart.
Built with Python + Plotly; refreshed automatically by a scheduled GitHub Actions workflow.</footer>
</div>
<script>
const FIGS = {figs};
for (const [id, fig] of Object.entries(FIGS)) {{
  Plotly.newPlot("fig-" + id, fig.data, fig.layout, {{displayModeBar:false, responsive:true}});
}}
</script>
</body></html>
"""

if __name__ == "__main__":
    main()
