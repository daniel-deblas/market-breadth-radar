import argparse
import csv
import json
from datetime import date, datetime, timezone
from getpass import getpass
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def get_daily_bars(ticker, api_key, start, end):
    url = (
        f"https://api.massive.com/v2/aggs/ticker/{ticker}"
        f"/range/1/day/{start}/{end}?sort=asc"
    )
    request = Request(url, headers={"Authorization": f"Bearer {api_key}"})

    try:
        with urlopen(request, timeout=15) as response:
            data = json.load(response)
    except HTTPError as error:
        raise SystemExit(f"{ticker}: Massive respondió con HTTP {error.code}.")
    except URLError:
        raise SystemExit(f"{ticker}: no se pudo conectar con Massive.")

    return {bar["t"]: bar["c"] for bar in data.get("results", [])}


parser = argparse.ArgumentParser(description="Descarga cierres diarios de ETF.")
parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 10, 26))
parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 10, 30))
parser.add_argument(
    "--sectors",
    action="store_true",
    help="Incluye los 11 ETF sectoriales.",
)
args = parser.parse_args()

if args.start > args.end:
    parser.error("--start debe ser anterior o igual a --end.")

api_key = getpass("Clave API de Massive: ").strip()
if not api_key:
    raise SystemExit("No se ha pegado ninguna clave.")

tickers = ("SPY", "RSP", "QQQ", "IWM")

if args.sectors:
    tickers += (
        "XLB", "XLC", "XLE", "XLF", "XLI", "XLK",
        "XLP", "XLRE", "XLU", "XLV", "XLY",
    )

closes_by_ticker = {}

for index, ticker in enumerate(tickers):
    if index > 0 and index % 5 == 0:
        print("Pausa de 61 segundos por el límite de Massive...", flush=True)
        sleep(61)

    print(f"Descargando {ticker}...", flush=True)
    closes_by_ticker[ticker] = get_daily_bars(ticker, api_key, args.start, args.end)

reference_sessions = closes_by_ticker["SPY"].keys()
if len(reference_sessions) < 2:
    raise SystemExit("Se necesitan al menos dos sesiones de SPY.")

for ticker in tickers[1:]:
    if closes_by_ticker[ticker].keys() != reference_sessions:
        raise SystemExit(f"{ticker}: sus sesiones no coinciden con las de SPY.")

sessions = sorted(reference_sessions)
price_rows = []

print("Fecha       | " + " | ".join(f"{ticker + ' (USD)':>10}" for ticker in tickers))

for timestamp in sessions:
    session_date = datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc).date()
    displayed_prices = []

    for ticker, prices in closes_by_ticker.items():
        close = prices[timestamp]
        price_rows.append([session_date, ticker, close])
        displayed_prices.append(f"{close:10.2f}")

    print(f"{session_date}  | " + " | ".join(displayed_prices))

csv_path = Path(__file__).resolve().parent / "data" / "processed" / "daily_prices.csv"
csv_path.parent.mkdir(parents=True, exist_ok=True)

with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
    writer = csv.writer(csv_file)
    writer.writerow(["session_date", "ticker", "close_usd"])
    writer.writerows(price_rows)

print(f"Guardadas {len(price_rows)} filas en {csv_path}")

first_session = sessions[0]
last_session = sessions[-1]
returns_pct = {}

for ticker, prices in closes_by_ticker.items():
    change_pct = (prices[last_session] / prices[first_session] - 1) * 100
    returns_pct[ticker] = change_pct
    print(f"Variación de {ticker}: {change_pct:+.2f} %")

gap_pp = returns_pct["RSP"] - returns_pct["SPY"]
print(f"Diferencia RSP - SPY: {gap_pp:+.2f} pp")