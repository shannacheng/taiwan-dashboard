"""
Taiwan macro dashboard: data retrieval.

Downloads 8 series from primary sources, parses them into tidy CSVs in data/,
and appends one line per series to data/refresh_log.csv.

    python fetch_data.py               # download from the sources (used by GitHub Actions)
    python fetch_data.py --from-raw    # re-parse the raw files already in data/raw/ (no network)

If one source fails, the previous CSV for that series is kept and the failure
is logged; the other series still update.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RAW = DATA / "raw"
START_YEAR = 2016  # sample period shown on the dashboard
HEADERS = {"User-Agent": "Mozilla/5.0 (Taiwan macro dashboard; student project)"}


def roc_now() -> int:
    """Current year in the Republic of China (Minguo) calendar, e.g. 2026 -> 115."""
    return date.today().year - 1911


# --------------------------------------------------------------------------- #
# Parsers: each takes the raw text and returns {series_id: [(date_str, value)]}
# --------------------------------------------------------------------------- #

def _roc_month(label: str):
    """'115年10月' or '115年 10月' -> '2026-10'; anything else (annual rows) -> None."""
    m = re.fullmatch(r"\s*(\d{2,3})年\s*(\d{1,2})月\s*", label)
    if not m:
        return None
    return f"{int(m.group(1)) + 1911}-{int(m.group(2)):02d}"


def _roc_quarter(label: str):
    """'115年第3季' -> '2026-Q3'."""
    m = re.fullmatch(r"\s*(\d{2,3})年第(\d)季\s*", label)
    if not m:
        return None
    return f"{int(m.group(1)) + 1911}-Q{m.group(2)}"


def _num(s: str):
    s = s.strip().replace(",", "")
    if s in ("", ".", "-", "…", "NA"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_fred(text: str, sid: str):
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        v = _num(r.get(sid, ""))
        d = r.get("observation_date") or r.get("DATE")
        if v is not None and d and int(d[:4]) >= START_YEAR:
            rows.append((d, v))
    return rows


def parse_twdusd(text):
    return {"twdusd": parse_fred(text, "DEXTAUS")}


def parse_bis_reer(text):
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        v = _num(r.get("OBS_VALUE", ""))
        if v is not None and int(r["TIME_PERIOD"][:4]) >= START_YEAR:
            rows.append((r["TIME_PERIOD"], v))
    return {"reer": sorted(rows)}


MON = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}


def parse_fed_h10(text):
    """Federal Reserve H.10 historical page for the TWD: rows like '20-NOV-26 | 32.9700' ('ND' = no data)."""
    rows = []
    for d, v in re.findall(r"(\d{1,2}-[A-Z]{3}-\d{2})\s*</th>\s*<td[^>]*>\s*([\d.]+|ND)\s*<", text):
        if v == "ND":
            continue
        dd, mon, yy = d.split("-")
        year = 2000 + int(yy) if int(yy) < 70 else 1900 + int(yy)
        if year >= START_YEAR:
            rows.append((f"{year}-{MON[mon]:02d}-{int(dd):02d}", float(v)))
    return {"twdusd": sorted(rows)}


def parse_current_account(texts):
    """Current account (CBC balance of payments, US$ mn, quarterly) divided by nominal GDP
    (DGBAS, US$ mn, quarterly). Transformation: rolling 4-quarter sums, CA / GDP x 100."""
    ca_text, gdp_text = texts
    ca = {}
    for r in csv.reader(io.StringIO(ca_text)):
        if len(r) >= 2 and re.fullmatch(r"\d{4}Q[1-4]", r[0].strip()):
            v = _num(r[1])
            if v is not None:
                ca[r[0].strip().replace("Q", "-Q")] = v
    gdp = dict(_dgbas_rows_all(gdp_text, _roc_quarter))
    keys = sorted(k for k in ca if k in gdp)
    out = []
    for i in range(3, len(keys)):
        win = keys[i - 3:i + 1]
        if int(win[-1][:4]) >= START_YEAR:
            out.append((win[-1], round(100 * sum(ca[k] for k in win) / sum(gdp[k] for k in win), 2)))
    if not out:
        raise ValueError("current account: no overlapping quarters")
    return {"ca_gdp": out}


def parse_mof_trade(text):
    """MOF trade CSV: label, total trade, exports, imports, balance (US$ million)."""
    exports, balance = {}, {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 5:
            continue
        ym = _roc_month(row[0])
        if not ym:
            continue  # skips header, annual totals and 'Jan-to-date' rows
        x, b = _num(row[2]), _num(row[4])
        if x is not None:
            exports[ym] = x
        if b is not None:
            balance[ym] = b
    # Transformation: year-over-year % change in the US$ value of exports
    yoy = []
    for ym, v in sorted(exports.items()):
        y, m = ym.split("-")
        prev = exports.get(f"{int(y) - 1}-{m}")
        if prev and int(y) >= START_YEAR:
            yoy.append((ym, round(100 * (v / prev - 1), 2)))
    bal = [(ym, round(v / 1000, 3)) for ym, v in sorted(balance.items()) if int(ym[:4]) >= START_YEAR]
    lvl = [(ym, round(v / 1000, 3)) for ym, v in sorted(exports.items()) if int(ym[:4]) >= START_YEAR]
    return {"exports_yoy": yoy, "exports_level": lvl, "trade_balance": bal}


def _dgbas_rows(text, labeler):
    rows = []
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 2:
            continue
        d = labeler(row[0])
        v = _num(row[1])
        if d and v is not None and int(d[:4]) >= START_YEAR:
            rows.append((d, v))
    return rows


def _dgbas_rows_all(text, labeler):
    rows = []
    for row in csv.reader(io.StringIO(text)):
        if len(row) >= 2:
            d, v = labeler(row[0]), _num(row[1])
            if d and v is not None:
                rows.append((d, v))
    return rows


def parse_cpi_headline(text):
    return {"cpi_headline": _dgbas_rows(text, _roc_month)}


def parse_cpi_core(text):
    return {"cpi_core": _dgbas_rows(text, _roc_month)}


def parse_gdp(text):
    return {"gdp_growth": _dgbas_rows(text, _roc_quarter)}


def parse_cbc_rate(text):
    """CBC discount-rate change dates -> rate in effect at the end of each month."""
    changes = []
    for r in csv.reader(io.StringIO(text)):
        if len(r) >= 2 and re.fullmatch(r"\d{8}", r[0].strip()):
            changes.append((r[0].strip(), float(r[1])))
    changes.sort()
    out, today = [], date.today()
    y, m = START_YEAR, 1
    while (y, m) <= (today.year, today.month):
        cutoff = f"{y}{m:02d}31"
        in_effect = [v for d, v in changes if d <= cutoff]
        if in_effect:
            out.append((f"{y}-{m:02d}", in_effect[-1]))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    last = changes[-1]
    out_meta = {"last_change": f"{last[0][:4]}-{last[0][4:6]}-{last[0][6:]}", "rate": last[1]}
    return {"policy_rate": out, "_policy_rate_meta": out_meta}


def parse_cbc_reserves(text):
    """CBC FX reserves (US$ bn, end of month). Dates look like '2026.10' but October
    is sometimes written '2004.1' (trailing zero dropped), so a 1-digit month = x10."""
    rows = []
    for r in csv.reader(io.StringIO(text)):
        if len(r) < 2 or "." not in r[0]:
            continue
        ys, ms = r[0].strip().split(".")
        m = int(ms) * 10 if len(ms) == 1 else int(ms)
        v = _num(r[1])
        if v is not None and int(ys) >= START_YEAR and 1 <= m <= 12:
            rows.append((f"{ys}-{m:02d}", v))
    return {"fx_reserves": sorted(rows)}


# --------------------------------------------------------------------------- #
# Source registry
# --------------------------------------------------------------------------- #
DGBAS = "https://nstatdb.dgbas.gov.tw/dgbasall/webMain.aspx"


def sources():
    end = f"{roc_now() + 5}12"  # far-future end date: DGBAS returns everything up to the latest release
    return [
        {"id": "twdusd", "url": "https://www.federalreserve.gov/releases/h10/hist/dat00_ta.htm",
         "parse": parse_fed_h10, "html_ok": True,
         "fallback": {"url": f"https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXTAUS&cosd={START_YEAR}-01-01",
                      "parse": parse_twdusd}},
        {"id": "reer", "url": f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/M.R.B.TW?format=csv&startPeriod={START_YEAR}-01",
         "parse": parse_bis_reer},
        {"id": "ca_gdp", "url": "https://www.cbc.gov.tw/public/data/OpenData/經研處/BPA2Q01.csv",
         "url2": f"{DGBAS}?sys=220&funid=A018101010&outmode=3&ym={START_YEAR - 1911 - 1}01&ymt={roc_now() + 5}04&cycle=2&outkind=11&compmode=0&fldlst=00001&utf=1",
         "parse": parse_current_account},
        {"id": "mof_trade", "url": "https://web02.mof.gov.tw/njswww/webMain.aspx?sys=220&ym=9000&kind=21&type=4&funid=i8101&cycle=41&outmode=12&compmode=00&outkind=1&fld0=1&codlst0=11001001&utf=1",
         "parse": parse_mof_trade},
        {"id": "cpi_headline", "url": f"{DGBAS}?sys=220&funid=A030101015&outmode=3&ym={START_YEAR - 1911}01&ymt={end}&cycle=1&outkind=11&compmode=2&fldlst=1&utf=1",
         "parse": parse_cpi_headline},
        {"id": "cpi_core", "url": f"{DGBAS}?sys=220&funid=A030103015&outmode=3&ym={START_YEAR - 1911}01&ymt={end}&cycle=1&outkind=11&compmode=2&fldlst=001&utf=1",
         "parse": parse_cpi_core},
        {"id": "gdp_growth", "url": f"{DGBAS}?sys=220&funid=A018101010&outmode=3&ym={START_YEAR - 1911}01&ymt={roc_now() + 5}04&cycle=2&outkind=11&compmode=0&fldlst=001&utf=1",
         "parse": parse_gdp},
        {"id": "policy_rate", "url": "https://www.cbc.gov.tw/public/data/OpenData/經研處/EG28D01.csv",
         "parse": parse_cbc_rate},
        {"id": "fx_reserves", "url": "https://www.cbc.gov.tw/public/data/OpenData/WebF3.csv",
         "parse": parse_cbc_reserves},
    ]


def decode(content: bytes) -> str:
    for enc in ("utf-8-sig", "cp950", "big5"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def download(url: str, tries: int = 2, html_ok: bool = False) -> str:
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=(10, 30))
            r.raise_for_status()
            text = decode(r.content)
            if not html_ok and text.lstrip().lower().startswith(("<!doctype", "<html", "<?xml")):
                raise ValueError("source returned HTML/XML instead of data")
            return text
        except Exception as e:  # noqa: BLE001
            last = e
            if i + 1 < tries:
                time.sleep(3)
    raise RuntimeError(f"download failed after {tries} tries: {last}")


def fetch_source(src, from_raw: bool):
    """Return parsed series for one source; tries the fallback URL if the main one fails."""
    raw_file = RAW / f"{src['id']}.txt"
    if from_raw:
        texts = [raw_file.read_text(encoding="utf-8")]
        if src.get("url2"):
            texts.append((RAW / f"{src['id']}_2.txt").read_text(encoding="utf-8"))
        try:
            parsed = src["parse"](texts if len(texts) > 1 else texts[0])
            if not any(v for k, v in parsed.items() if not k.startswith("_")):
                raise ValueError("empty")
        except Exception:  # noqa: BLE001  (raw file saved from the fallback source)
            if not src.get("fallback"):
                raise
            parsed = src["fallback"]["parse"](texts[0])
        return parsed, "raw"
    try:
        text = download(src["url"], html_ok=src.get("html_ok", False))
        if src.get("url2"):
            text2 = download(src["url2"])
            (RAW / f"{src['id']}_2.txt").write_text(text2, encoding="utf-8")
            parsed = src["parse"]([text, text2])
        else:
            parsed = src["parse"](text)
        raw_file.write_text(text, encoding="utf-8")
        return parsed, src["url"]
    except Exception as e:  # noqa: BLE001
        fb = src.get("fallback")
        if not fb:
            raise
        print(f"      {src['id']}: main source failed ({str(e)[:120]}); trying fallback")
        text = download(fb["url"])
        raw_file.write_text(text, encoding="utf-8")
        return fb["parse"](text), fb["url"]


def write_series(sid, rows):
    with open(DATA / f"{sid}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "value"])
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-raw", action="store_true", help="parse files in data/raw/ instead of downloading")
    args = ap.parse_args()
    DATA.mkdir(exist_ok=True)
    RAW.mkdir(exist_ok=True)

    meta_path = DATA / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {"series": {}}
    run_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    log_rows, n_ok, n_fail = [], 0, 0

    for src in sources():
        try:
            parsed, used_url = fetch_source(src, args.from_raw)
            for sid, rows in parsed.items():
                if sid.startswith("_"):
                    meta.setdefault("extra", {})[sid[1:]] = rows
                    continue
                if not rows:
                    raise ValueError(f"{sid}: parsed 0 observations")
                write_series(sid, rows)
                meta["series"][sid] = {"last_success": run_time, "n_obs": len(rows),
                                       "latest_date": rows[-1][0], "latest_value": rows[-1][1],
                                       "status": "ok", "url": src["url"], "used": used_url}
                log_rows.append([run_time, sid, "ok", len(rows), rows[-1][0], rows[-1][1], ""])
                print(f"OK    {sid:14s} n={len(rows):5d}  latest {rows[-1][0]} = {rows[-1][1]}")
            n_ok += 1
        except Exception as e:  # noqa: BLE001
            n_fail += 1
            msg = str(e).replace("\n", " ")[:200]
            print(f"FAIL  {src['id']:14s} {msg}", file=sys.stderr)
            log_rows.append([run_time, src["id"], "FAILED (kept previous data)", "", "", "", msg])
            for sid, s in meta["series"].items():
                if s.get("url") == src["url"]:
                    s["status"] = "stale"

    if args.from_raw:
        meta["mode_note"] = (f"Offline build at {run_time}: parsed from raw source files saved earlier, "
                             "not a live download. The scheduled GitHub run replaces this.")
    else:
        meta.pop("mode_note", None)
    if n_ok:
        meta["last_run"] = run_time
        if n_fail == 0:
            meta["last_successful_refresh"] = run_time
    meta["last_run_failures"] = n_fail
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    log_path = DATA / "refresh_log.csv"
    new = not log_path.exists()
    with open(log_path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["run_time_utc", "series", "status", "n_obs", "latest_obs", "latest_value", "error"])
        w.writerows(log_rows)

    print(f"\nRun {run_time}: {n_ok} sources OK, {n_fail} failed.")
    sys.exit(1 if n_ok == 0 else 0)


if __name__ == "__main__":
    main()
