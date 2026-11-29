# Taiwan · Macro & currency monitor

**Question:** Is Taiwan's AI-server export boom strengthening the New Taiwan dollar, and how is the central bank responding?

The dashboard shows 8 indicators from primary sources (DGBAS, Ministry of Finance, Central Bank of the ROC (Taiwan), Federal Reserve H.10 and BIS). It refreshes every day through GitHub Actions and is published with GitHub Pages.

| File | What it does |
|---|---|
| `fetch_data.py` | Downloads every series, parses it, writes `data/*.csv`, updates `data/meta.json` and appends to `data/refresh_log.csv` |
| `build_dashboard.py` | Builds `docs/index.html` (the dashboard) from the CSVs |
| `.github/workflows/refresh.yml` | Runs both scripts daily at 09:17 UTC and commits the results |
| `VERIFICATION.md`, `evidence/` | Data checks against the original sources and the refresh demonstration |
| `PROMPT.md` | The instructions given to the AI agent |

## One-time setup (about 10 minutes)

1. **Create a repository.** On github.com, click **New repository**, name it e.g. `taiwan-dashboard`, make it **Public** (Pages is free for public repos), and create it.
2. **Upload the files.** Click **uploading an existing file**, drag in *everything inside* this folder (including the hidden `.github` folder; on a Mac press `Cmd+Shift+.` in Finder to show it), and commit.
   - If the web uploader skips `.github`, create the file instead: **Add file → Create new file**, name it `.github/workflows/refresh.yml`, and paste in the contents.
3. **Allow the workflow to commit.** Go to **Settings → Actions → General → Workflow permissions**, select **Read and write permissions**, and save.
4. **Turn on Pages.** Go to **Settings → Pages → Build and deployment**, set Source to **Deploy from a branch**, Branch to **main**, folder **/docs**, and save. After a minute your dashboard is live at `https://<your-username>.github.io/taiwan-dashboard/`.
5. **Run the first refresh.** Go to **Actions → Refresh Taiwan dashboard → Run workflow**. When it turns green, reload the dashboard. The orange "offline build" note disappears and **Last successful refresh** shows the new time.

After that it runs on its own every day. To change the time, edit the `cron` line in the workflow (times are in UTC).

## Run locally (optional)

```bash
pip install -r requirements.txt
python fetch_data.py        # download
python build_dashboard.py   # build docs/index.html, then open it in a browser
```

## Notes and limitations

- The example page in `docs/` was built from a snapshot downloaded on 27 Nov 2026 (`python fetch_data.py --from-raw`). The first GitHub run replaces it with a live download.
- The DGBAS and MOF query URLs are not formally documented APIs. If an agency changes its site, that series is flagged **stale** on the dashboard and the failure appears in the Actions log and `data/refresh_log.csv`. The other series keep updating.
- FRED and the IMF API block GitHub's servers, so the dashboard uses the Fed's own H.10 page (FRED only as backup) and the central bank's balance-of-payments data.
- FX-reserve changes mix intervention with valuation effects, so they are only a rough proxy for intervention.
