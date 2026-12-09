# BTCUSDT research and forward paper trading

A local Python system for testing BTCUSDT perpetual strategies with one reserved or open trade and a fixed $15 planned-loss ceiling. The registered study ran from a $1,000 starting balance through **December 8, 2026 UTC**. Run A, including the spot proxy, and perpetual-only Run B each ended at **$808.24**. Both made the same 72 trades. No candidate qualified. The frozen paper account records forecasts and stays in cash.

Read the results, including the annual returns, regime examples, confidence calibration, cost stress and paired early exits. The audit independently reconstructs a winner, a loser and the worst loss from public source candles. [Research report](reports/phase1-bbf670646f50/report.md) · [Audit](reports/phase1-bbf670646f50/audit.md) · [Protocol](PROTOCOL.md) · [Trader glossary](glossary.MD)

## Set up in Windows PowerShell

Use the repository root as the working directory. This study used 64-bit CPython 3.14.8 on Windows. The first path below is the installed interpreter on this computer. The fallback uses the Windows Python launcher.

```powershell
Set-Location "$env:USERPROFILE\btc-trading-bot-version1"
$PythonExe = Join-Path $env:LOCALAPPDATA 'Python\pythoncore-3.14-64\python.exe'
if (Test-Path -LiteralPath $PythonExe) { & $PythonExe -m venv .venv } else { py -3.14 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e .
.\.venv\Scripts\trader.exe --help
```

## Start or resume forward paper trading

```powershell
.\.venv\Scripts\trader.exe paper
```

Use Ctrl+C to stop. Running the command again reopens the same SQLite account. A decision reserves the sole slot and precommits its bracket and expiry. Two processes share the same reservation. A late startup records when it actually observed the signal. The public feed and committed policy work with the versioned artifacts included in this checkout.

```powershell
.\.venv\Scripts\trader.exe paper --once
.\.venv\Scripts\trader.exe status
```

## Reproduce the pinned study

```powershell
.\.venv\Scripts\trader.exe download --pinned
.\.venv\Scripts\trader.exe research --workers 4
.\.venv\Scripts\trader.exe report
.\.venv\Scripts\trader.exe audit
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Each command can be rerun after an interruption. The downloader validates and reuses monthly caches. Research checkpoints resolved examples by month and simulations by account. Four workers process independent months. Each account's decisions remain chronological. A completed frozen evaluation is reused. A clean Git export using only the original raw inputs reproduced all 20 trade ledgers byte for byte, along with the forecast, equity and audit outputs. [Reproduction record](reports/phase1-bbf670646f50/reproduction.json)

The default downloader selects the latest fully completed UTC day with verified trade, mark and settlement coverage. An explicit end date is inclusive. Changing the active manifest archives its predecessor under `reports/manifests/`. Supply an archived JSON path after `download --pinned` to restore it. The development-only command writes the selection before opening the final evaluation period.

```powershell
.\.venv\Scripts\trader.exe download
.\.venv\Scripts\trader.exe download --end 2026-12-08
.\.venv\Scripts\trader.exe research --development-only --workers 4
```

The registered configuration fixes hourly decisions, a four-hour forecast, four-hour maximum holding time, $45 daily loss allowance, 2× leverage and $2,000 maximum exposure. To run a separately configured study, copy the JSON, change the settings, and pass the new file before the command using `trader --config .\config\my-study.json research`. Each configuration and manifest pair gets its own study directory. [Phase 1 settings](config/phase1.json)

## Files on this computer

| Location | Contents |
|---|---|
| `reports/data-manifest.json` | Official URLs, archive checksums, REST hashes, exact coverage, rejected off-grid intervals and source gaps |
| `artifacts/phase1-bbf670646f50/` | Original registration, frozen probability and risk settings, code revision and deployment decision |
| `reports/phase1-bbf670646f50/` | Report, equity chart, trial log, quarterly selections, setup estimates, account breakdowns, risk overruns and audit traces |
| `outputs/phase1-bbf670646f50/run-A-headline-trades.csv` | Full spot-proxy-plus-contract ledger |
| `outputs/phase1-bbf670646f50/run-B-headline-trades.csv` | Full perpetual-only ledger |
| `outputs/phase1-bbf670646f50/` | Each comparison and stress ledger, hourly forecasts, decision logs, continuation estimates, daily equity and headline minute marks |
| `paper/phase1-bbf670646f50/account.sqlite3` | Persistent forward account and timestamped event journal |

Binance daily and monthly trade and mark archives provide the bulk data. The public market-data API supplies missing archive coverage and funding settlements. All orders and cash flows are simulated. [Binance public archive documentation](https://github.com/binance/binance-public-data) · [Binance USDⓈ-M market data](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)
