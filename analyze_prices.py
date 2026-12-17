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
    SELECT session_date, spy_return, rsp_return, rsp_return - spy_return AS gap_pp
    FROM comparison
    ORDER BY session_date
"""

with duckdb.connect() as connection:
    rows = connection.execute(query, [str(csv_path)]).fetchall()

print("Fecha       | SPY       | RSP       | Diferencia RSP − SPY")

for session_date, spy_return, rsp_return, gap_pp in rows:
    print(f"{session_date}  | {spy_return:+.2f} %   | {rsp_return:+.2f} %   | {gap_pp:+.2f} pp")