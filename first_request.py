import argparse
import csv
import json
from datetime import date, datetime, timezone
from getpass import getpass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import argparse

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


parser = argparse.ArgumentParser(description="Descarga cierres diarios de SPY y RSP.")
parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 10, 26))
parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 10, 30))
args = parser.parse_args()

if args.start > args.end:
    parser.error("--start debe ser anterior o igual a --end.")

api_key = getpass("Clave API de Massive: ").strip()
if not api_key:
    raise SystemExit("No se ha pegado ninguna clave.")

spy = get_daily_bars("SPY", api_key, args.start, args.end)
rsp = get_daily_bars("RSP", api_key, args.start, args.end)

if len(spy) < 2 or spy.keys() != rsp.keys():
    raise SystemExit("Se necesitan al menos dos sesiones coincidentes en ambos ETF.")

sessions = sorted(spy)
price_rows = []

print("Fecha       | Cierre SPY  | Cierre RSP")
for timestamp in sessions:
    session_date = datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc).date()
    print(f"{session_date}  | {spy[timestamp]:.2f} USD | {rsp[timestamp]:.2f} USD")
    price_rows.append([session_date, "SPY", spy[timestamp]])
    price_rows.append([session_date, "RSP", rsp[timestamp]])

csv_path = Path(__file__).resolve().parent / "data" / "processed" / "daily_prices.csv"
csv_path.parent.mkdir(parents=True, exist_ok=True)

with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
    writer = csv.writer(csv_file)
    writer.writerow(["session_date", "ticker", "close_usd"])
    writer.writerows(price_rows)

print(f"Guardadas {len(price_rows)} filas en {csv_path}")

first_session = sessions[0]
last_session = sessions[-1]
spy_return_pct = (spy[last_session] / spy[first_session] - 1) * 100
rsp_return_pct = (rsp[last_session] / rsp[first_session] - 1) * 100

print(f"Variación de SPY: {spy_return_pct:+.2f} %")
print(f"Variación de RSP: {rsp_return_pct:+.2f} %")
print(f"Diferencia RSP − SPY: {rsp_return_pct - spy_return_pct:+.2f} pp")