import argparse
from datetime import date
from math import isfinite
from pathlib import Path

import duckdb


def format_return(value):
    return "N/D" if value is None else f"{value:+.2f} %"


parser = argparse.ArgumentParser(
    description="Compara los ETF y mide la amplitud sectorial."
)
parser.add_argument(
    "--top",
    type=int,
    help="Número de resultados con mayor divergencia entre RSP y SPY.",
)
parser.add_argument(
    "--window",
    type=int,
    choices=(1, 5, 20, 60),
    default=1,
    help="Sesiones que abarca el cálculo de la rentabilidad.",
)
parser.add_argument(
    "--min-gap",
    type=float,
    help="Divergencia mínima en puntos porcentuales.",
)
parser.add_argument(
    "--episodes",
    action="store_true",
    help="Agrupa alertas consecutivas que favorecen al mismo ETF.",
)
parser.add_argument(
    "--forward",
    action="store_true",
    help="Muestra la rentabilidad posterior de SPY.",
)
parser.add_argument(
    "--similar-to",
    type=date.fromisoformat,
    help="Busca episodios anteriores parecidos al iniciado en esta fecha (AAAA-MM-DD).",
)
args = parser.parse_args()

if args.similar_to is not None:
    args.episodes = True
    args.forward = True

if args.top is not None and args.top < 1:
    parser.error("--top debe ser mayor que cero.")

if args.min_gap is not None and (not isfinite(args.min_gap) or args.min_gap < 0):
    parser.error("--min-gap debe ser un número finito mayor o igual a cero.")

if args.episodes and (args.min_gap is None or args.min_gap <= 0):
    parser.error("--episodes requiere un --min-gap mayor que cero.")

if args.forward and not args.episodes:
    parser.error("--forward requiere --episodes.")

csv_path = Path(__file__).resolve().parent / "data" / "processed" / "daily_prices.csv"

query = """
    WITH previous_closes AS (
        SELECT
            session_date,
            ticker,
            close_usd,
            LAG(close_usd, ?) OVER (
                PARTITION BY ticker ORDER BY session_date
            ) AS previous_close
        FROM read_csv(?)
    ), daily_returns AS (
        SELECT
            session_date,
            ticker,
            (close_usd / previous_close - 1) * 100 AS return_pct,
            ticker IN (
                'XLB', 'XLC', 'XLE', 'XLF', 'XLI', 'XLK',
                'XLP', 'XLRE', 'XLU', 'XLV', 'XLY'
            ) AS is_sector
        FROM previous_closes
        WHERE previous_close IS NOT NULL
    ), comparison AS (
        SELECT
            session_date,
            MAX(return_pct) FILTER (WHERE ticker = 'SPY') AS spy_return,
            MAX(return_pct) FILTER (WHERE ticker = 'RSP') AS rsp_return,
            MAX(return_pct) FILTER (WHERE ticker = 'QQQ') AS qqq_return,
            MAX(return_pct) FILTER (WHERE ticker = 'IWM') AS iwm_return,
            COUNT(*) FILTER (WHERE is_sector AND return_pct > 0) AS sectors_up,
            COUNT(*) FILTER (WHERE is_sector AND return_pct < 0) AS sectors_down,
            COUNT(*) FILTER (WHERE is_sector AND return_pct = 0) AS sectors_flat
        FROM daily_returns
        GROUP BY session_date
    )
    SELECT
        session_date,
        spy_return,
        rsp_return,
        qqq_return,
        iwm_return,
        rsp_return - spy_return AS gap_pp,
        sectors_up,
        sectors_down,
        sectors_flat
    FROM comparison
"""

parameters = [args.window, str(csv_path)]
date_column = "session_date"
gap_column = "gap_pp"

if args.episodes:
    query = f"""
        WITH daily_comparison AS (
            {query}
        ), numbered AS (
            SELECT
                session_date,
                gap_pp,
                ROW_NUMBER() OVER (ORDER BY session_date) AS session_number
            FROM daily_comparison
        ), flagged AS (
            SELECT session_date, gap_pp, session_number, SIGN(gap_pp) AS direction
            FROM numbered
            WHERE ABS(gap_pp) >= ?
        ), episode_rows AS (
            SELECT
                session_date,
                gap_pp,
                direction,
                session_number - ROW_NUMBER() OVER (
                    PARTITION BY direction ORDER BY session_date
                ) AS episode_id
            FROM flagged
        )
        SELECT
            MIN(session_date) AS start_date,
            MAX(session_date) AS end_date,
            COUNT(*) AS window_count,
            FIRST(session_date ORDER BY ABS(gap_pp) DESC, session_date DESC) AS peak_date,
            FIRST(gap_pp ORDER BY ABS(gap_pp) DESC, session_date DESC) AS peak_gap_pp,
            FIRST(gap_pp ORDER BY session_date) AS start_gap_pp
        FROM episode_rows
        GROUP BY direction, episode_id
    """
    parameters.append(args.min_gap)
    date_column = "start_date"
    gap_column = "peak_gap_pp"
elif args.min_gap is not None:
    query += "WHERE ABS(rsp_return - spy_return) >= ?"
    parameters.append(args.min_gap)

if args.forward:
    query = f"""
        WITH episodes AS (
            {query}
        ), spy_closes AS (
            SELECT
                session_date,
                close_usd,
                LEAD(close_usd, 5) OVER (ORDER BY session_date) AS close_after_5,
                LEAD(close_usd, 20) OVER (ORDER BY session_date) AS close_after_20,
                LEAD(session_date, 5) OVER (ORDER BY session_date) AS date_after_5,
                LEAD(session_date, 20) OVER (ORDER BY session_date) AS date_after_20
            FROM read_csv(?)
            WHERE ticker = 'SPY'
        )
        SELECT
            episodes.*,
            (close_after_5 / close_usd - 1) * 100 AS spy_after_5,
            (close_after_20 / close_usd - 1) * 100 AS spy_after_20,
            date_after_5,
            date_after_20
        FROM episodes
        LEFT JOIN spy_closes ON episodes.start_date = spy_closes.session_date
    """
    parameters.append(str(csv_path))

if args.similar_to is not None:
    query = f"""
        WITH historical_episodes AS (
            {query}
        ), reference AS (
            SELECT start_date, start_gap_pp
            FROM historical_episodes
            WHERE start_date = ?
        )
        SELECT
            reference.start_gap_pp AS reference_gap_pp,
            candidate.start_date,
            candidate.start_gap_pp,
            ABS(candidate.start_gap_pp - reference.start_gap_pp) AS distance_pp,
            CASE
                WHEN candidate.date_after_5 <= reference.start_date
                THEN candidate.spy_after_5
            END AS known_after_5,
            CASE
                WHEN candidate.date_after_20 <= reference.start_date
                THEN candidate.spy_after_20
            END AS known_after_20
        FROM historical_episodes AS candidate
        CROSS JOIN reference
        WHERE candidate.start_date < reference.start_date
            AND SIGN(candidate.start_gap_pp) = SIGN(reference.start_gap_pp)
        ORDER BY distance_pp, candidate.start_date DESC
        LIMIT ?
    """
    parameters.extend([args.similar_to, args.top if args.top is not None else 5])
elif args.top is None:
    query += f" ORDER BY {date_column}"
else:
    query += f" ORDER BY ABS({gap_column}) DESC, {date_column} DESC LIMIT ?"
    parameters.append(args.top)

with duckdb.connect() as connection:
    rows = connection.execute(query, parameters).fetchall()

if not rows:
    if args.similar_to is not None:
        raise SystemExit(
            "No se encontraron comparables. Usa una fecha de la columna Inicio "
            "del informe de episodios y comprueba que haya algún episodio anterior "
            "con divergencia del mismo signo."
        )
    if args.min_gap is not None:
        raise SystemExit(
            f"No hay comparaciones válidas con una divergencia "
            f"de al menos {args.min_gap:g} pp."
        )
    raise SystemExit(
        f"Se necesitan al menos {args.window + 1} cierres para esta ventana."
    )

if args.similar_to is not None:
    reference_gap = rows[0][0]
    print(f"Episodio de referencia: {args.similar_to} | Divergencia inicial: {reference_gap:+.2f} pp")
    print(f"Episodios similares mostrados: {len(rows)}")
    print("Inicio      | RSP - SPY | Distancia | SPY +5    | SPY +20")

    for _, start, initial_gap, distance_pp, after_5, after_20 in rows:
        print(
            f"{start}  | {initial_gap:+.2f} pp  | {distance_pp:.2f} pp"
            f"   | {format_return(after_5):>9} | {format_return(after_20):>9}"
        )
    raise SystemExit(0)

if args.episodes:
    print(f"Episodios mostrados: {len(rows)}")
    header = "Inicio      | Fin         | Ventanas | Fecha pico  | RSP - SPY en el pico"
    if args.forward:
        header += " | SPY +5    | SPY +20"
    print(header)

    for start, end, count, peak_date, peak_gap, _start_gap, *forward_returns in rows:
        line = f"{start}  | {end}  | {count:8} | {peak_date}  | {peak_gap:+.2f} pp"
        if args.forward:
            after_5, after_20 = forward_returns[:2]
            line += f" | {format_return(after_5):>9} | {format_return(after_20):>9}"
        print(line)
    raise SystemExit(0)

print(f"Ventanas mostradas: {len(rows)}")
print(f"Rentabilidad de {args.window} sesiones")
print("Fecha       |      SPY |      RSP |      QQQ |      IWM | RSP - SPY | Sectores + / - / =")

for session_date, spy_return, rsp_return, qqq_return, iwm_return, gap_pp, up, down, flat in rows:
    returns = (spy_return, rsp_return, qqq_return, iwm_return)
    columns = " | ".join(f"{format_return(value):>8}" for value in returns)
    gap = "N/D" if gap_pp is None else f"{gap_pp:+.2f} pp"
    sector_counts = f"{up} / {down} / {flat}" if up + down + flat else "N/D"

    print(f"{session_date}  | {columns} | {gap:>8} | {sector_counts}")