"""Historia de fenómenos (ww) y condiciones de cada observación, para los «límites de ocurrencia» (nivel 3).
Fuente: historialDeCodificacion (SYNOP de cada día, público), decodificado con periodo.decodificar_synop.
Uso: python qc/ww_hist.py RAIZ_DATOS COD [--desde 2016 --hasta 2025]
Salida: RAIZ/ww/<cod>/<año>.csv.gz con hora, ww, W1, W2, N, dd, ff, racha, VV, Ts, Td, Nh, CL, CM, CH, capa1 (tipo, altura). Reanuda: salta años ya hechos."""
import argparse, sys, time, gzip, io, csv
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import periodo as PE
import sensorial as SEN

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
        f = sal / f"{an}.csv.gz"
        if f.exists():
            continue
        filas, fallas, d = [], 0, date(an, 1, 1)
        while d.year == an:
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
            d += timedelta(days=1); time.sleep(o.pausa)
        if not filas and fallas > 300:
            print(o.cod, an, "sin respuesta del portal; se reintentará", flush=True); continue
        b = io.StringIO(); w = csv.writer(b); w.writerow(COLS); w.writerows(filas)
        f.write_bytes(gzip.compress(b.getvalue().encode()))
        print(o.cod, an, len(filas), "observaciones,", fallas, "días con falla", flush=True)


if __name__ == "__main__":
    main()
