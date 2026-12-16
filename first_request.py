import json
from datetime import datetime, timezone
from getpass import getpass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def get_daily_bars(ticker, api_key):
    url = (
        f"https://api.massive.com/v2/aggs/ticker/{ticker}"
        "/range/1/day/2026-10-26/2026-10-30?sort=asc"
    )
    request = Request(url, headers={"Authorization": f"Bearer {api_key}"})

    try:
        with urlopen(request, timeout=15) as response:
            data = json.load(response)
    except HTTPError as error:
        raise SystemExit(f"{ticker}: Massive respondió con HTTP {error.code}.")
    except URLError:
        raise SystemExit(f"{ticker}: no se pudo conectar con Massive.")

    return data.get("results", [])


api_key = getpass("Clave API de Massive: ").strip()

if not api_key:
    raise SystemExit("No se ha pegado ninguna clave.")

spy = {bar["t"]: bar["c"] for bar in get_daily_bars("SPY", api_key)}
rsp = {bar["t"]: bar["c"] for bar in get_daily_bars("RSP", api_key)}

if len(spy) != 5 or spy.keys() != rsp.keys():
    raise SystemExit("Esperábamos cinco sesiones con las mismas fechas en ambos ETF.")

print("Fecha       | Cierre SPY  | Cierre RSP")

for timestamp in sorted(spy):
    date = datetime.fromtimestamp(timestamp / 1000, tz=timezone.utc).date()
    print(f"{date}  | {spy[timestamp]:.2f} USD | {rsp[timestamp]:.2f} USD")

first_session = min(spy)
last_session = max(spy)

spy_return_pct = (spy[last_session] / spy[first_session] - 1) * 100
rsp_return_pct = (rsp[last_session] / rsp[first_session] - 1) * 100

gap_pp = rsp_return_pct - spy_return_pct

print()
print(f"Variación de SPY: {spy_return_pct:+.2f} %")
print(f"Variación de RSP: {rsp_return_pct:+.2f} %")
print(f"Diferencia RSP − SPY: {gap_pp:+.2f} puntos porcentuales")