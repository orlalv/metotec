"""Historia de fenómenos (ww) y condiciones de cada observación, para los «límites de ocurrencia» (nivel 3).
Fuente: historialDeCodificacion (SYNOP de cada día, público), decodificado con periodo.decodificar_synop.
Uso: python qc/ww_hist.py RAIZ_DATOS COD [--desde 2016 --hasta 2025]
Salida: RAIZ/ww/<cod>/<año>.csv.gz (SYNOP) y <año>_metar.csv.gz (METAR/SPECI: fenómenos, visibilidad, viento, racha, T, Td, QNH, nubes) con hora, ww, W1, W2, N, dd, ff, racha, VV, Ts, Td, Nh, CL, CM, CH, capa1 (tipo, altura). Reanuda: salta años ya hechos."""
import argparse, re, sys, time, gzip, io, csv
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import periodo as PE
import sensorial as SEN

COLS_M = ["hora", "tipo", "wx", "re", "vis", "dd", "ff", "VRB", "racha", "T", "Td", "Q", "nubes", "auto", "tendencia", "msg"]
RX_TEND = re.compile(r"\s(TEMPO|BECMG|NOSIG|RMK|FM\d{4}|TL\d{4}|AT\d{4})(\s|=|$)")
COLS = ["hora", "ww", "W1", "W2", "N", "dd", "ff", "VRB", "racha", "VV", "Ts", "Td", "Nh", "CL", "CM", "CH", "C1", "h1"]


def fila(dia, hh, o):
    g = lambda el, c: (o.get(el) or {}).get(c)
    sd = lambda x: None if x == SEN.SD else x
    return [f"{dia} {hh}", g("WWSINOP", "ww"), g("W1W2", "W1"), g("W1W2", "W2"), g("N", "N"), g("VTO", "dd"), g("VTO", "ff"), g("VTO", "VRB"),
            g("Racha", "fmfm"), g("VVSINOP", "VV"), g("Ts", "Ts"), g("Td", "Td"), sd(g("Nubes", "Nh")), sd(g("Nubes", "Cl")), sd(g("Nubes", "Cm")),
            sd(g("Nubes", "Ch")), g("CapaNube", "C"), g("CapaNube", "hshshs")]


def main():
    a = argparse.ArgumentParser(); a.add_argument("raiz"); a.add_argument("cod"); a.add_argument("--desde", type=int, default=2016); a.add_argument("--hasta", type=int, default=2025)
    a.add_argument("--pausa", type=float, default=0.25); o = a.parse_args()
    sal = Path(o.raiz) / "ww" / o.cod; sal.mkdir(parents=True, exist_ok=True)
    for an in range(o.desde, o.hasta + 1):
        f, fm = sal / f"{an}.csv.gz", sal / f"{an}_metar.csv.gz"
        if f.exists() and fm.exists() and an < date.today().year:   # el año en curso se vuelve a bajar entero
            continue
        filas, metar, fallas, d = [], [], 0, date(an, 1, 1)
        while d.year == an and d < date.today():           # el año en curso: hasta ayer
            for k in range(3):
                try:
                    m = PE.descargar_dia(o.cod, d, timeout=60); break
                except Exception:
                    m = None; time.sleep(5 * (k + 1))
            if m is None:
                fallas += 1
            else:
                for hh, msg in m["synop"]:
                    try:
                        x = PE.decodificar_synop(msg)
                    except Exception:
                        continue
                    if x:
                        filas.append(fila(d.isoformat(), hh, x))
                for hh, msg in m["metar"]:
                    try:
                        cuerpo = RX_TEND.split(msg, maxsplit=1)[0]   # sin la tendencia (TEMPO/BECMG/NOSIG) ni RMK
                        tend = msg[len(cuerpo):].strip()
                        x = PE.decodificar_metar(cuerpo)
                    except Exception:
                        continue
                    metar.append([f"{d.isoformat()} {hh}", "SPECI" if msg.startswith("SPECI") else "METAR", " ".join(x["fen"]), " ".join(x["re"]), x.get("vis"),
                                  x.get("dd"), x.get("ff"), int(bool(x.get("vrb"))), x.get("fx"), x.get("T"), x.get("Td"), x.get("Q"),
                                  " ".join(f"{a}{h}{c or ''}" for a, h, c in x["nubes"]), int(x["auto"]), tend, msg.strip()])
            d += timedelta(days=1); time.sleep(o.pausa)
        if not filas and fallas > 300:
            print(o.cod, an, "sin respuesta del portal; se reintentará", flush=True); continue
        for ff_, cols, rows in ((f, COLS, filas), (fm, COLS_M, metar)):
            b = io.StringIO(); w = csv.writer(b); w.writerow(cols); w.writerows(rows)
            ff_.write_bytes(gzip.compress(b.getvalue().encode()))
        print(o.cod, an, len(filas), "SYNOP,", len(metar), "METAR/SPECI,", fallas, "días con falla", flush=True)


if __name__ == "__main__":
    main()
