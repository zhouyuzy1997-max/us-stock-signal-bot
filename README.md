# US Stock Signal Bot

**English | [简体中文](README.zh-CN.md)**

A scheduled US-stock briefing tool: pull market data → compute buy/sell signals via a 5-indicator vote → fetch real financial news → have **Claude write analyst-grade commentary** → auto-post to your Slack channel.

It's meant as a decision-support "morning brief / intraday recap" — **not automated trading, and not investment advice**.

## What you get

Every day a structured report lands in Slack:

- 🚦 **Signal overview** — which tickers are buy / sell / hold
- ⚠️ **Strategy alerts** — add-on zones, hedging timing, etc. (based on your own methodology)
- 📈 **Per-ticker commentary** — each ticker with a signal gets "conclusion + plain-language read + judgment"
- 🌐 **News read** — 3-5 stories most relevant to today's signals, **each with a clickable source link**
- 🔎 **Cross-signal contradiction analysis** — flags conflicts between indicators, or between indicators and news, and gives a leaning
- 📋 **Full signal table**

👉 See a full example at [docs/sample-report.md](docs/sample-report.md).

## How it works

```
Scheduler (launchd / cron)
      ↓ fires on schedule each day
run_brief.sh  ── wakes up Claude Code (CLI)
      ↓
1. fetch_and_analyze.py   pull prices + compute 5-indicator vote → reports/report_*.json
2. fetch_news.py          fetch real news per ticker + macro topics → reports/news_*.json
3. Claude reads both + augments online → writes the analysis per run_report.md
4. send_slack.py          posts to your Slack channel as a bot
```

**How signals are computed**: five technical indicators each cast a vote (50-day MA, 200-day MA, Bollinger Bands, RSI, Stochastic). ≥3 bullish votes = buy, ≥3 bearish = sell, otherwise hold. Money flow (MFI + OBV) and a fear gauge (VIX-proxy ETF) are layered on top.

**Why the analysis is good**: the deep commentary is done by Claude. `run_report.md` instructs it to act as an analyst rather than a signal translator, with a hard "only real data, never fabricate" guardrail. The stronger the model, the better the output.

## Prerequisites

| Item | Purpose | Cost |
|---|---|---|
| Python 3 | Runs the data scripts | Free |
| [Twelve Data](https://twelvedata.com) API key | Market data source | Free tier available |
| Slack App + Bot Token | Posts reports to Slack | Free |
| [Claude Code](https://claude.com/claude-code) | CLI Claude — does the analysis and writing | Usage-based |

## Quick start

```bash
# 1. Clone
git clone <your-repo-url>
cd us-stock-signal-bot

# 2. Install Python deps
pip install -r requirements.txt

# 3. Configure secrets: copy the template, fill in your own keys
cp .env.example .env
# then open .env and fill in the 3 values (see inline comments)

# 4. Run the data scripts once to confirm data comes through
python3 fetch_and_analyze.py
python3 fetch_news.py

# 5. Run the full pipeline via Claude Code (must be installed and logged in)
bash run_brief.sh 盘后    # "盘后" = post-close recap
```

Once it works, schedule it to run daily (see "Scheduling" below).

## Configuration

- **Change the watchlist**: edit [`watchlist.json`](watchlist.json) — add/remove tickers by sector.
- **Change signal thresholds**: edit [`signal_rules.json`](signal_rules.json) — MA periods, vote threshold, methodology thresholds.
- **Change the analysis style**: edit [`run_report.md`](run_report.md) — this is Claude's "runbook"; report tone and depth are governed here.

## Scheduling

**macOS (launchd)**: put a `.plist` in `~/Library/LaunchAgents/`, use `StartCalendarInterval` to set the time, and call `run_brief.sh`. ⚠️ macOS privacy protection: a script under `Documents/Desktop/Downloads` gets blocked (`Operation not permitted`) — place the script in an unprotected dir (e.g. `~/.local/`) and have it `cd` into the project.

**Linux (cron)**:
```
0 11 * * 1-5  /path/to/run_brief.sh 盘后    # Mon–Fri 11:00, post-close recap
```

## Project layout

```
fetch_and_analyze.py   pull prices + compute 5-indicator signals (pure logic, testable)
fetch_news.py          fetch real financial news (Yahoo Finance / Google News RSS, free, no key)
send_slack.py          post messages to Slack
test_analyze.py        unit tests (pytest)
signal_rules.json      signal threshold config
watchlist.json         watchlist of tickers
run_report.md          Claude's runbook (analysis requirements, report format)
run_brief.sh           scheduled-task entry script
.env.example           config template (copy to .env, fill your own values)
```

## Run the tests

```bash
python3 -m pytest test_analyze.py -q
```

## Disclaimer

This project is for technical learning and information aggregation only. **All output is not investment advice.** You bear all risk of any decisions made based on it. Data comes from third parties and is not guaranteed to be accurate, timely, or complete.

## License

[MIT](LICENSE)
