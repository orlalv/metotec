"""Boletín extendido: las estaciones DMC con observador que no salen en el Informe Climatológico Diario Nacional.

Mismo formato y colores que el boletín (qc/boletin.py), solo con mínima, máxima de ayer y agua caída 24 h. Los valores se
arman con lo que ingresó el observador en SACLIM:
  - Tmín = TnAM de las 12 UTC; Tmáx de ayer = la mayor entre TxAM y TxPM del día (igual que el boletín);
  - agua caída 24 h = suma de los RRR6 de 18, 00, 06 y 12 UTC.
Estaciones «en línea» (con minutario en METOTEC): se revisan como el boletín, contra la automática (qc/boletin.revisar_dia).
Estaciones «sin datos en línea»: solo coherencia de lo que anotó el observador (Ts horaria, bloque de la extrema, RRR6 y ww).
Resultado: datos/boletin_ext/AAAA/MM/DD.json y la clave «qc/boletin_ext/AAAA-MM-DD» del KV.
"""
import json, re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
import boletin as BOL

CL, MAG = BOL.CL, BOL.MAG
# (código, nombre, zona, grupo) — de norte a sur dentro de cada grupo
ESTACIONES = [
    ("320041", "Viña del Mar Ad. (Torquemada)", CL, "linea"), ("330163", "Peldehue Ad.", CL, "linea"),
    ("370033", "María Dolores, Los Ángeles Ad.", CL, "linea"), ("380029", "La Araucanía Ad.", CL, "linea"),
    ("430001", "Quellón Ad.", CL, "linea"), ("430002", "Futaleufú Ad.", CL, "linea"), ("430009", "Melinka Ad.", CL, "linea"),
    ("450001", "Puerto Aysén Ad.", CL, "linea"), ("510005", "Teniente Gallardo, Puerto Natales Ad.", MAG, "linea"),
    ("530005", "Fuentes Martínez, Porvenir Ad.", MAG, "linea"),
    ("330066", "La Punta, Juan Fernández Ad.", CL, "sin"), ("340116", "Independencia, Rancagua Ad.", CL, "sin"),
    ("400009", "Cañal Bajo, Osorno Ad.", CL, "sin"), ("420014", "Mocopulli Ad.", CL, "sin"), ("430004", "Alto Palena Ad.", CL, "sin"),
    ("460001", "Chile Chico Ad.", CL, "sin"), ("470001", "Lord Cochrane Ad.", CL, "sin"),
]
COLS = ["tn", "tn_h", "tx", "tx_h", "rr24"]
VACIAS = ["acum", "ant", "normal_f", "defsup", "normal_a"]      # columnas del boletín que aquí no se usan


def _hhmm(fh):
    return str(fh)[11:16] if fh and re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d", str(fh)) else None


def valores(o, dia, t12):
    """Columnas del boletín (tn, tn_h, tx, tx_h, rr24) con lo ingresado por el observador; y qué bloques de RRR6 faltan."""
    v = {c: "." for c in COLS}
    ob = o.get(t12)
    tn = BOL._v(ob, "TnAM")
    if tn is not None:
        v["tn"], v["tn_h"] = f"{tn:.1f}", _hhmm(((ob or {}).get("TnAM") or {}).get("FechaHora")) or "."
    ayer = str(dia - timedelta(days=1))
    cands = []
    for hh, el in ((t12 - pd.Timedelta(hours=24), "TxAM"), (t12 - pd.Timedelta(hours=12), "TxPM"), (t12, "TxAM")):
        x = o.get(hh)
        xv, fh = BOL._v(x, el), ((x or {}).get(el) or {}).get("FechaHora")
        if hh == t12 and not str(fh or "").startswith(ayer):
            continue
        if xv is not None:
            cands.append((xv, _hhmm(fh)))
    if cands:
        x, h = max(cands, key=lambda c: c[0])
        v["tx"], v["tx_h"] = f"{x:.1f}", h or "."
    hs = [t12 - pd.Timedelta(hours=k) for k in (18, 12, 6, 0)]
    r6 = [BOL._v(o.get(h), "RRR6") for h in hs]
    traza = any(BOL._v(o.get(h), "RRR6", "Traza") == 1 for h in hs)
    faltan = [f"{h:%H}" for h, x in zip(hs, r6) if x is None]
    if len(faltan) == 4:
        v["rr24"] = "."
    else:
        s = round(sum(x for x in r6 if x is not None), 1)
        v["rr24"] = f"{s:.1f}" if s > 0 else "S/P"
    v.update({c: "" for c in VACIAS})
    return v, faltan, traza, dict(zip([f"{h:%H}" for h in hs], r6))


def _ts(o, desde, hasta):
    return {t: BOL._v(x, "Ts") for t, x in o.items() if desde <= t <= hasta and BOL._v(x, "Ts") is not None}


def _ww(x):
    w = ((x or {}).get("WWSINOP") or {}).get("ww")
    return w if isinstance(w, (int, float)) else None


def coherencia(f, o, t12, zona, marca):
    """Estaciones sin minutario: lo que anotó el observador debe ser coherente consigo mismo."""
    Z = ZoneInfo(zona)
    v = f["v"]
    a_utc = lambda h, base: (pd.Timestamp(f"{base} {h}").tz_localize(Z).tz_convert("UTC").tz_localize(None))
    for col, ini, fin, minimo in (("tn", t12 - pd.Timedelta(hours=12), t12, True), ("tx", t12 - pd.Timedelta(hours=24), t12 - pd.Timedelta(hours=12), False)):
        val = BOL.num(v[col])
        if val is None:
            continue
        nombre = "mínima" if minimo else "máxima de ayer"
        T = _ts(o, ini, fin)
        if T:
            ext = min(T.values()) if minimo else max(T.values())
            th = [t for t, x in T.items() if x == ext][0]
            if (minimo and val > ext + 0.05) or (not minimo and val < ext - 0.05):
                marca(col, "err", f"Ts {ext:.1f} · {th:%H} UTC",
                      f"{nombre.capitalize()} {val:.1f} °C, pero el observador anotó Ts {ext:.1f} °C a las {th:%H} UTC: la {nombre} "
                      f"{'no puede ser mayor' if minimo else 'no puede ser menor'} que una temperatura del mismo período.",
                      dict(valor=f"{'≤' if minimo else '≥'} {ext:.1f}", fuente="observador"))
        h = v[col + "_h"]
        if re.fullmatch(r"\d\d:\d\d", h or "") and col not in f["marcas"]:
            # la hora (local) debe caer en su bloque UTC; se prueba con el día local de hoy y el de ayer
            base = [(t12 - pd.Timedelta(hours=k)).date() for k in (0, 24)]
            cu = [a_utc(h, b) for b in base]
            dentro = [c for c in cu if ini - pd.Timedelta(minutes=1) <= c <= fin]
            if not dentro:
                marca(col + "_h", "warn", "fuera del bloque",
                      f"Hora de la {nombre} {h} (local): no cae en el bloque {ini:%H}–{fin:%H} UTC en que debe ocurrir.")
            elif T:
                c = dentro[0]
                cerca = [x for t, x in T.items() if abs((t - c).total_seconds()) <= 3600]
                if cerca and min(abs(x - val) for x in cerca) > 3.0:
                    x = min(cerca, key=lambda x: abs(x - val))
                    marca(col + "_h", "warn", f"Ts {x:.1f} a esa hora",
                          f"Hora de la {nombre} {h}: en la hora más cercana el observador anotó Ts {x:.1f} °C, {abs(x - val):.1f} °C de la {nombre} ({val:.1f} °C).")


def lluvia_ww(f, o, t12, r6, marca):
    """RRR6 = 0 con lluvia en el tiempo presente (ww 50–99) de alguna hora del bloque."""
    for k, hh in ((18, "18"), (12, "00"), (6, "06"), (0, "12")):
        fin = t12 - pd.Timedelta(hours=k)
        if r6.get(hh) != 0:
            continue
        ws = [(t, _ww(x)) for t, x in o.items() if fin - pd.Timedelta(hours=6) < t <= fin and _ww(x) is not None]
        ll = [(t, w) for t, w in ws if 50 <= w <= 99 and w not in (76, 77, 78)]
        if ll and "rr24" not in f["marcas"]:
            t, w = ll[0]
            marca("rr24", "warn", f"ww {w:.0f} · {t:%H} UTC",
                  f"RRR6 de las {hh} UTC = 0, pero a las {t:%H} UTC el observador anotó ww {w:.0f} (precipitación). Revisar el RRR6 o el ww.")


def revisar_dia(dia, raiz):
    t12 = pd.Timestamp(f"{dia} 12:00")
    OBS = BOL.observador(raiz, dia)
    zona = {c: z for c, _, z, _ in ESTACIONES}
    filas_bol, extra = [], {}
    for cod, nom, z, g in ESTACIONES:
        o = OBS.get(cod, {})
        v, faltan, traza, r6 = valores(o, dia, t12)
        filas_bol.append(dict(nombre=nom, v=v))
        extra[nom] = (cod, g, o, faltan, traza, r6)
    cods = lambda n: ((extra[n][0], extra[n][0], zona[extra[n][0]]) if extra[n][1] == "linea" else (None, extra[n][0], zona[extra[n][0]]))
    res = BOL.revisar_dia(dia, dict(filas=filas_bol), raiz, None, codigos=cods)
    for f in res["filas"]:
        cod, g, o, faltan, traza, r6 = extra[f["nombre"]]
        f["grupo"] = g
        f["marcas"] = {c: m for c, m in f["marcas"].items() if c in COLS}

        def marca(col, nivel, corto, msg, real=None, f=f):
            f["marcas"][col] = dict(nivel=nivel, sub=corto, msg=msg, real=real)
            res["items"].append(dict(estacion=f["nombre"], col=col, nivel=nivel, msg=msg, real=real))
        if not o:
            for c in COLS:
                f["marcas"][c] = dict(nivel="info", sub="sin observación", msg=None, real=None)
            continue
        if g == "sin":
            coherencia(f, o, t12, zona[cod], marca)
        lluvia_ww(f, o, t12, r6, marca)
        if faltan and len(faltan) < 4 and "rr24" not in f["marcas"]:
            f["marcas"]["rr24"] = dict(nivel="info", sub=f"sin RRR6 {', '.join(faltan)} UTC", msg=None, real=None)
        elif traza and f["v"]["rr24"] == "S/P" and "rr24" not in f["marcas"]:
            f["marcas"]["rr24"] = dict(nivel="info", sub="traza", msg=None, real=None)
        for c in COLS:
            if f["v"][c] == "." and c not in f["marcas"]:
                f["marcas"][c] = dict(nivel="info", sub="sin dato", msg=None, real=None)
    res["items"] = [x for x in res["items"] if x["col"] in COLS]
    res["fecha_txt"] = f"{pd.Timestamp(dia):%d-%m-%Y}"
    res["tipo"] = "ext"
    return res


def correr(raiz, ahora=None, forzar=False, subir=None):
    """Entre las 07:00 y las 13:00 hora local (igual que el boletín), revisa el día y guarda el resultado."""
    ahora = ahora or datetime.now(timezone.utc)
    local = ahora.astimezone(ZoneInfo(CL))
    if not forzar and not (7 <= local.hour < 13):
        return "fuera de horario"
    dia = local.date()
    res = revisar_dia(dia, raiz)
    f = Path(raiz) / "boletin_ext" / f"{dia:%Y/%m/%d}.json"
    previo = json.loads(f.read_text()) if f.exists() else None
    res["pasadas"] = (previo or {}).get("pasadas", []) + [f"{local:%H:%M}"]
    res["revisado"] = ahora.isoformat(timespec="seconds")
    f.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(res, ensure_ascii=False)
    f.write_text(txt, encoding="utf-8")
    kv = subir(f"qc/boletin_ext/{dia}", txt) if subir else None
    return dict(dia=str(dia), estaciones=len(res["filas"]), hallazgos=len(res["items"]), kv=kv)
