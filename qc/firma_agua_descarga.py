"""Firma del agua en el pluviómetro (nivel 7 · SICCAP): descarga de la lluvia histórica de estaciones automáticas.

Solo análisis: no toca las alertas en vivo. Primero sondea qué variante del servicio de la DMC entrega el agua caída
del minuto (getDatosRecientesEma/{cod}/{año}/{mes} y variantes por día) y con qué cadencia; luego baja todo el periodo
pedido guardando  momento;rr  (mm del intervalo) y la cadencia observada.

Salida (rama datos):  firma_agua/{cod}/{año}-{mm}.csv.gz  ·  firma_agua/sondeo.json
Uso: python qc/firma_agua_descarga.py --datos datos --plan qc/firma_agua_plan.json"""
import argparse, gzip, json, os, sys, time
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).parent))
import dmc

LLUVIA = ["aguaCaidaDelMinuto", "aguaCaida", "aguaCaida6Horas", "aguaCaida24Horas", "precipitacion"]


def pedir(ruta, u, t, timeout=120):
    r = requests.get(dmc.BASE + ruta, params={"usuario": u, "token": t}, timeout=timeout)
    txt = r.text.strip()
    if r.status_code != 200 or not txt or txt.strip('"').lower().startswith("sin informaci"):
        return r.status_code, None
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, None


def registros(js):
    de = (js or {}).get("datosEstaciones") or {}
    lista = [de] if isinstance(de, dict) and "datos" in de else (de if isinstance(de, list) else [])
    out = []
    for e in lista:
        out += [d for d in e.get("datos") or [] if d.get("momento")]
    return out, (lista[0].get("estacion") if lista else None)


def resumen(js):
    R, est = registros(js)
    if not R:
        return dict(n=0)
    ms = sorted(str(d["momento"])[:19] for d in R)
    claves = sorted({k for d in R for k in d})
    import datetime as D
    dif = [(D.datetime.fromisoformat(b) - D.datetime.fromisoformat(a)).total_seconds() / 60 for a, b in zip(ms, ms[1:])]
    dif.sort()
    con = {k: sum(1 for d in R if dmc.numero(d.get(k)) not in (None,)) for k in claves if "agua" in k.lower() or "precip" in k.lower()}
    return dict(n=len(R), primero=ms[0], ultimo=ms[-1], paso_mediana_min=dif[len(dif) // 2] if dif else None, claves=claves,
                con_dato_lluvia=con, estacion=est, ejemplo=R[len(R) // 2])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", default="datos")
    ap.add_argument("--plan", default="qc/firma_agua_plan.json")
    ap.add_argument("--minutos", type=int, default=150)
    a = ap.parse_args()
    u, t = os.environ["DMC_USUARIO"], os.environ["DMC_TOKEN"]
    plan = json.loads(Path(a.plan).read_text())
    raiz = Path(a.datos) / "firma_agua"
    raiz.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    # 1) sondeo de variantes con una estación y un mes conocidos
    S = {}
    for ruta in ["getDatosRecientesEma/330020/2025/06", "getDatosRecientesEma/330020/2025/06/15", "getDatosRecientesEma/330020/2025/6/15",
                 "getDatosEma/330020/2025/06", "getDatosMinutariosEma/330020/2025/06", "getDatosHistoricosEma/330020/2025/06",
                 "getDatosRecientesEma/330020"]:
        try:
            st, js = pedir(ruta, u, t)
            S[ruta] = dict(status=st, **(resumen(js) if js else dict(n=0)))
        except Exception as e:
            S[ruta] = dict(error=str(e)[:200])
        print(ruta, {k: S[ruta].get(k) for k in ("status", "n", "paso_mediana_min", "con_dato_lluvia")}, flush=True)
    (raiz / "sondeo.json").write_text(json.dumps(S, ensure_ascii=False, indent=1, default=str))

    # 2) descarga por estación y mes; si el servicio trae días, pide día a día (más fino)
    dia_ok = (S.get("getDatosRecientesEma/330020/2025/06/15") or {}).get("n", 0) > 0 and \
             ((S["getDatosRecientesEma/330020/2025/06/15"].get("paso_mediana_min") or 99) < (S["getDatosRecientesEma/330020/2025/06"].get("paso_mediana_min") or 99))
    estado = {}
    for cod, meses in plan.items():
        for am in meses:
            f = raiz / cod / f"{am}.csv.gz"
            if f.exists():
                continue
            if time.time() - t0 > a.minutos * 60:
                print("tiempo agotado"); break
            y, m = am.split("-")
            R = []
            try:
                if dia_ok:
                    import calendar
                    for d in range(1, calendar.monthrange(int(y), int(m))[1] + 1):
                        _, js = pedir(f"getDatosRecientesEma/{cod}/{y}/{m}/{d:02d}", u, t)
                        R += registros(js)[0]
                        time.sleep(0.1)
                else:
                    _, js = pedir(f"getDatosRecientesEma/{cod}/{y}/{m}", u, t)
                    R = registros(js)[0]
            except Exception as e:
                estado[f"{cod}/{am}"] = f"error {e}"[:200]
                continue
            filas = {}
            for d in R:
                v = {k: dmc.numero(d.get(k)) for k in LLUVIA if k in d}
                filas[str(d["momento"])[:19]] = v
            f.parent.mkdir(parents=True, exist_ok=True)
            txt = "momento;" + ";".join(LLUVIA) + "\n" + "".join(
                k + ";" + ";".join("" if filas[k].get(c) is None else f"{filas[k][c]:g}" for c in LLUVIA) + "\n" for k in sorted(filas))
            f.write_bytes(gzip.compress(txt.encode(), mtime=0))
            estado[f"{cod}/{am}"] = len(filas)
            print(cod, am, len(filas), flush=True)
            time.sleep(0.2)
    prev = raiz / "estado.json"
    E = json.loads(prev.read_text()) if prev.exists() else {}
    E.update(estado)
    prev.write_text(json.dumps(E, indent=1))


if __name__ == "__main__":
    main()
