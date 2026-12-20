import argparse
from pathlib import Path

import duckdb


csv_path = Path(__file__).resolve().parent / "data" / "processed" / "daily_prices.csv"

query = """
    WITH previous_closes AS (
        SELECT
            session_date,
            ticker,
            close_usd,
            LAG(close_usd) OVER (
                PARTITION BY ticker ORDER BY session_date
            ) AS previous_close
        FROM read_csv(?)
    ), daily_returns AS (
        SELECT
            session_date,
            ticker,
            (close_usd / previous_close - 1) * 100 AS return_pct
        FROM previous_closes
        WHERE previous_close IS NOT NULL
    ), comparison AS (
        SELECT
            session_date,
            MAX(return_pct) FILTER (WHERE ticker = 'SPY') AS spy_return,
            MAX(return_pct) FILTER (WHERE ticker = 'RSP') AS rsp_return
        FROM daily_returns
        GROUP BY session_date
    )
    SELECT
        session_date,
        spy_return,
        rsp_return,
        rsp_return - spy_return AS gap_pp
    FROM comparison
"""

parser = argparse.ArgumentParser(description="Compara las rentabilidades de SPY y RSP.")
parser.add_argument("--top", type=int, help="Número de sesiones con mayor divergencia.")
args = parser.parse_args()

parameters = [str(csv_path)]

if args.top is None:
    query += "ORDER BY session_date"
else:
    if args.top < 1:
        parser.error("--top debe ser mayor que cero.")
    query += "ORDER BY ABS(gap_pp) DESC, session_date DESC LIMIT ?"
    parameters.append(args.top)

with duckdb.connect() as connection:
    rows = connection.execute(query, parameters).fetchall()

print("Fecha       | SPY       | RSP       | Diferencia RSP - SPY")

for session_date, spy_return, rsp_return, gap_pp in rows:
    print(
        f"{session_date}  | {spy_return:+.2f} %   "
        f"| {rsp_return:+.2f} %   | {gap_pp:+.2f} pp"
    )