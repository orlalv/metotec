"""METAR y SPECI tal como se distribuyeron por la red internacional (copia de la NOAA que guarda el archivo IEM de la
Universidad Estatal de Iowa, mesonet.agron.iastate.edu). No pasan por SACLIM ni por el control de calidad de la DMC:
sirven para revisar los errores de los mensajes emitidos y compararlos con lo que quedó en la base climatológica.
Uso: python qc/metar_iem.py SALIDA --oaci SCEL,SCFA --desde 2016 --hasta 2026
Salida: SALIDA/metar_iem/<OACI>/<año>.csv.gz con columnas valid (UTC), metar (texto original)."""
import argparse, csv, gzip, io, sys, time
from datetime import date
from pathlib import Path
import requests

URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"

def bajar(oaci, anio):
    fin = min(date(anio, 12, 31), date.today())
    p = {"station": oaci, "data": "metar", "year1": anio, "month1": 1, "day1": 1, "year2": fin.year, "month2": fin.month, "day2": fin.day,
         "tz": "Etc/UTC", "format": "onlycomma", "latlon": "no", "missing": "empty", "trace": "T", "direct": "no", "report_type": [3, 4]}
    for intento in range(5):
        try:
            r = requests.get(URL, params=p, timeout=180, headers={"User-Agent": "METOTEC-DMC control de calidad (contacto.metotec@gmail.com)"})
            if r.status_code == 200 and r.text.startswith("station"):
                return list(csv.DictReader(io.StringIO(r.text)))
            print(f"  {oaci} {anio}: HTTP {r.status_code}", file=sys.stderr)
        except Exception as e:
            print(f"  {oaci} {anio}: {e}", file=sys.stderr)
        time.sleep(15 * (intento + 1))
    return None

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("salida"); ap.add_argument("--oaci", required=True)
    ap.add_argument("--desde", type=int, default=2016); ap.add_argument("--hasta", type=int, default=date.today().year)
    a = ap.parse_args()
    for oaci in [x.strip().upper() for x in a.oaci.split(",") if x.strip()]:
        for anio in range(a.desde, a.hasta + 1):
            filas = bajar(oaci, anio)
            if filas is None: continue
            d = Path(a.salida) / "metar_iem" / oaci; d.mkdir(parents=True, exist_ok=True)
            with gzip.open(d / f"{anio}.csv.gz", "wt", newline="") as f:
                w = csv.writer(f); w.writerow(["valid", "metar"])
                for x in filas:
                    if x.get("metar"): w.writerow([x["valid"], x["metar"]])
            print(f"{oaci} {anio}: {len(filas)} mensajes", flush=True)
            time.sleep(3)

if __name__ == "__main__":
    main()
