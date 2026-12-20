# Market Breadth Radar
# Market Breadth Radar

A Python and DuckDB project that compares daily returns for SPY and RSP.
It downloads closing prices from Massive, saves them locally as CSV, and
ranks trading sessions by the absolute difference in returns.

## Setup

Requires Python 3.12 and a Massive API key.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run

Download prices for October 2026. The script prompts for your API key.

```powershell
.\.venv\Scripts\python.exe .\first_request.py --start 2026-10-01 --end 2026-10-30
```

Show the five sessions with the largest divergence.

```powershell
.\.venv\Scripts\python.exe .\analyze_prices.py --top 5
```

Run the analysis without `--top` to list all daily returns in date order.
The difference is calculated as RSP return minus SPY return, in percentage points.

Downloaded prices are stored locally in `data/processed/daily_prices.csv`.