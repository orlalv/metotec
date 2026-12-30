"""Ciclo de control de calidad: descarga → archivo → pruebas → resultados.

Uso:
  python qc/correr.py --datos ../datos            (descarga del portal; necesita DMC_USUARIO y DMC_TOKEN)
  python qc/correr.py --datos ../datos --json muestra.json --sin-modelo   (prueba local)

Archivo: <datos>/ema/AAAA/MM/DD/HH.csv.gz (hora UTC de inicio), una fila por estación y minuto.
Resultados: qc_ultimo.json; si hay credenciales de Cloudflare se suben al KV (clave "qc/ultimo").
"""
import argparse, json, os, sys, traceback
from datetime import datetime, timezone, timedelta
from pathlib import Path
import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).parent))
import kvlimite as KVL
import dmc, pruebas as P, superauto as SUP, modelo as MO, wrf as WRF, sensorial as SEN, satelite as SAT, historial as HIS, incendios_qc as INC, boletin as BOL, boletin_ext as BOLX, productos as PRO, pluviometros as PLU, reputacion as REP, externas_vec as EV

VERSION = "0.1"


def archivar(D, raiz):
    raiz = Path(raiz) / "ema"
    n = 0
    for hora, g in D.groupby(D["momento"].dt.floor("h")):
        f = raiz / hora.strftime("%Y/%m/%d/%H.csv.gz")
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.exists():
            g = pd.concat([pd.read_csv(f, parse_dates=["momento"], dtype={"codigo": str}), g])
        g = g.drop_duplicates(["codigo", "momento"], keep="last").sort_values(["codigo", "momento"])
        g.to_csv(f, index=False, float_format="%.6g", compression={"method": "gzip", "mtime": 0})
        n += 1
    return n


def archivar_ob(raiz, H, M, W):
    """Guarda estación + Open-Meteo + WRF-DMC por hora (ob/AAAA/MM/DD.csv.gz) para calibrar el control O−B
    (sesgo y dispersión por estación, variable y hora) y verificar qué modelo atina más."""
    if H is None or not len(H):
        return 0
    C = ["T", "Td", "HR", "P_mar", "ff10", "rr1h"]
    S = H[["codigo", "momento"] + [c for c in C if c in H]].copy()
    if M is not None and len(M):
        S = S.merge(M[["codigo", "momento"] + [c for c in C if c in M]].rename(columns=lambda c: c if c in ("codigo", "momento") else c + "_om"),
                    on=["codigo", "momento"], how="left")
    if W is not None and len(W):
        S = S.merge(W[["codigo", "momento"] + [c for c in W.columns if c.endswith("_w")]], on=["codigo", "momento"], how="left")
    S = S[S["momento"] == S["momento"].dt.floor("h")]
    n = 0
    for dia, g in S.groupby(S["momento"].dt.floor("D")):
        f = Path(raiz) / "ob" / dia.strftime("%Y/%m/%d.csv.gz")
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.exists():
            g = pd.concat([pd.read_csv(f, parse_dates=["momento"], dtype={"codigo": str}), g])
        g = g.drop_duplicates(["codigo", "momento"], keep="last").sort_values(["momento", "codigo"])
        g.to_csv(f, index=False, float_format="%.5g", compression={"method": "gzip", "mtime": 0})
        n += len(g)
    return n


def leer_archivo(raiz, fin, horas=6):
    raiz = Path(raiz) / "ema"
    partes = []
    for k in range(horas + 1):
        h = (fin - pd.Timedelta(hours=k)).floor("h")
        f = raiz / h.strftime("%Y/%m/%d/%H.csv.gz")
        if f.exists():
            partes.append(pd.read_csv(f, parse_dates=["momento"], dtype={"codigo": str}))
    return pd.concat(partes, ignore_index=True).drop_duplicates(["codigo", "momento"]) if partes else pd.DataFrame(columns=dmc.COLS)


def leer_clusters(ruta):
    p = Path(ruta)
    if not p.exists():
        return None
    C = pd.read_csv(p, dtype=str)
    return dict(zip(C.iloc[:, 0].str.strip(), C.iloc[:, 1].str.strip()))


def subir_kv(clave, texto):
    acc, tok, ns = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("KV_ID")
    if not (acc and tok and ns):
        return "sin credenciales"
    omitir = KVL.decidir(clave, texto)
    if omitir:
        return omitir
    u = f"https://api.cloudflare.com/client/v4/accounts/{acc}/storage/kv/namespaces/{ns}/values/{clave}"
    r = requests.put(u, headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}, data=texto.encode("utf-8"), timeout=60)
    KVL.anotar(clave, texto, r.status_code)
    return f"{r.status_code}"


def leer_kv(clave):
    """Lee una clave del KV (None si no hay credenciales o no existe)."""
    acc, tok, ns = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("KV_ID")
    if not (acc and tok and ns):
        return None
    r = requests.get(f"https://api.cloudflare.com/client/v4/accounts/{acc}/storage/kv/namespaces/{ns}/values/{clave}",
                     headers={"Authorization": f"Bearer {tok}"}, timeout=30)
    return r.json() if r.ok else None


def ultimos_valores(obs, n=6):
    """Valores principales de las últimas n observaciones (para «Mis alertas»)."""
    out = []
    for t in sorted(obs)[-n:]:
        o = obs[t]
        d = dict(h=t.strftime("%Y-%m-%d %H:%M"), Ts=SEN.v(o, "Ts"), Td=SEN.v(o, "Td"), HR=SEN.v(o, "HR"), ff=SEN.v(o, "VTO", "ff"),
                 dd=SEN.v(o, "VTO", "dd"), VV=SEN.v(o, "VVSINOP", "VV"), ww=SEN.v(o, "WWSINOP", "ww"), RRR6=SEN.v(o, "RRR6", "RRR6"), QFE=SEN.v(o, "QFE"),
                 W1=SEN.v(o, "W1W2", "W1"), W2=SEN.v(o, "W1W2", "W2"), fm=SEN.metar_texto(o) or None)
        out.append({k: x for k, x in d.items() if x is not None})
    return out


CASILLAS = ("WWSINOP", "W1W2", "a", "N", "Nubes", "CapaNube", "VVSINOP", "WWMETAR", "VTO", "RRR6", "Ts", "Td", "HR", "QFE", "QFF", "QNH", "TxAM", "TnAM", "TxPM", "TnPM")


def casillas(obs, n=30):
    """Casillas ingresadas por el observador en las últimas n observaciones (para la tabla «ver casillas» de la página)."""
    out = {}
    for t in sorted(obs)[-n:]:
        o = obs[t]
        d = {el: {c: x for c, x in (o.get(el) or {}).items() if not isinstance(x, set) and x is not None and x != "SD"} for el in CASILLAS if el in o}
        d = {el: c for el, c in d.items() if c}
        out[t.strftime("%Y-%m-%d %H:%M")] = d
    return out


def _norm(o):
    return {el: {c: x for c, x in d.items() if not isinstance(x, (set, list))} for el, d in (o or {}).items() if el != "_qa" and isinstance(d, dict)}


def detectar_cambios(previo, obs, ahora):
    """Casillas que el observador (o el sistema) cambió en SACLIM desde la pasada anterior: [{hora, el, c, antes, despues, visto}]."""
    out = []
    for t, o in obs.items():
        p = previo.get(t)
        if not p:
            continue
        a, b = _norm(p), _norm(o)
        for el in sorted(set(a) | set(b)):
            for c in sorted(set(a.get(el, {})) | set(b.get(el, {}))):
                x, y = a.get(el, {}).get(c), b.get(el, {}).get(c)
                if x != y and x is not None:       # solo valores corregidos o borrados; lo que llega por primera vez (sensores que se completan después) no es un cambio
                    out.append(dict(hora=t.strftime("%Y-%m-%d %H:%M"), el=el, c=c, antes=x, despues=y, visto=ahora.strftime("%Y-%m-%d %H:%M")))
    return out


def registrar_cambios(raiz, nuevos_por_cod, ahora, dias=7):
    """Acumula los cambios detectados (sensorial/cambios.json, últimos «dias» días) y devuelve el registro por estación."""
    f = Path(raiz) / "sensorial" / "cambios.json"
    try:
        reg = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except Exception:
        reg = {}
    corte = (ahora - pd.Timedelta(days=dias)).strftime("%Y-%m-%d %H:%M")
    for cod, L in nuevos_por_cod.items():
        reg.setdefault(cod, []).extend(L)
    for cod in list(reg):
        reg[cod] = [x for x in reg[cod] if x["visto"] >= corte][-300:]
        if not reg[cod]:
            del reg[cod]
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(reg, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return reg


SONDEO_NOM = {}


def completitud_obs(raiz, cods, nombres, dias=40, base=14):
    """Etapa 3 · completitud de observaciones: horas con mensaje por estación y día (últimos «dias» días, UTC)
    y programa de cada estación (horas cubiertas al menos la mitad de los últimos «base» días). Sube qc/completitud."""
    import gzip
    global SONDEO_NOM
    try:
        SONDEO_NOM = {x["codigo"]: x["nombre"].strip() for x in json.loads((Path(raiz) / "sensoriales.json").read_text())["estaciones"] if x.get("nombre")}
    except Exception:
        SONDEO_NOM = {}
    hoy = datetime.now(timezone.utc).date()
    H = {c: {} for c in cods}
    for k in range(dias):
        d = hoy - pd.Timedelta(days=k)
        f = Path(raiz) / "sensorial" / f"{d:%Y/%m/%d}.json.gz"
        if not f.exists():
            continue
        try:
            js = json.loads(gzip.decompress(f.read_bytes()))
        except Exception:
            continue
        for c in cods:
            hs = set((js.get(c) or {}).keys())
            H[c][str(d)] = "".join("1" if f"{h:02d}" in hs else "0" for h in range(24))
    est = []
    for c in cods:
        D = H[c]
        ult = [D[x] for x in sorted(D)[-base - 1:-1]] or list(D.values())     # sin contar hoy (día incompleto)
        prog = [h for h in range(24) if ult and sum(s[h] == "1" for s in ult) >= max(1, len(ult) / 2)]
        m = nombres.get(c) or {}
        nom = m.get("nombre") or NOMBRES_OBS.get(c) or SONDEO_NOM.get(c)
        lat = m.get("lat") if m.get("lat") is not None else (COORD_OBS.get(c) or (None,))[0]
        est.append(dict(codigo=c, nombre=nom, lat=lat, programa=prog, dias=D))
    txt = json.dumps(dict(generado=datetime.now(timezone.utc).isoformat(timespec="seconds"), estaciones=est), ensure_ascii=False, default=str)
    return subir_kv("qc/completitud", txt)


# estaciones con observador (listas de la DMC: 57 + 63 con horarios, unidas)
# nombres de estaciones con observador que no están en el catastro de EMA
NOMBRES_OBS = {"340116": "Independencia, Rancagua Ad.", "350007": "Punta Carranza, faro", "360015": "Isla Quiriquina, faro",
               "360020": "Punta Hualpén, faro", "360969": "Centro Meteorológico Marítimo de Talcahuano", "380004": "Isla Mocha",
               "400009": "Cañal Bajo, Osorno Ad.", "410007": "Punta Corona, faro", "410932": "Centro Meteorológico Marítimo de Puerto Montt",
               "420014": "Mocopulli Ad.", "430003": "Isla Guafo, faro", "430004": "Alto Palena Ad.", "460001": "Chile Chico Ad.",
               "460002": "Cabo Raper, faro", "470001": "Lord Cochrane Ad.", "470002": "Isla San Pedro, faro", "520002": "Punta Dungeness, faro",
               "520003": "Evangelistas, faro", "530907": "Centro Meteorológico Marítimo de Punta Arenas", "550002": "Cabo de Hornos",
               "560002": "Islas Diego Ramírez", "200910": "Centro Meteorológico Marítimo de Iquique", "260007": "Isla San Félix", "290005": "Punta Tortuga, faro",
               "330002": "Punta Ángeles, faro", "330028": "Punta Panul, faro", "330066": "La Punta, Juan Fernández Ad.", "950002": "Arturo Prat, Base Antártica",
               "950003": "Bernardo O'Higgins, Base Antártica", "950006": "Antártica, Bahía Fildes Gobernación Marítima"}
# coordenadas aproximadas (lat, lon) de las estaciones con observador que no vienen en el catastro de EMA
COORD_OBS = {"200910": (-20.21, -70.15), "260007": (-26.29, -80.10), "290005": (-29.93, -71.35), "330002": (-33.02, -71.65),
             "330028": (-33.57, -71.62), "330066": (-33.67, -78.93), "340116": (-34.17, -70.78), "350007": (-35.60, -72.63), "360015": (-36.62, -73.06),
             "360020": (-36.75, -73.18), "360969": (-36.72, -73.11), "380004": (-38.37, -73.91), "400009": (-40.61, -73.06),
             "410007": (-41.78, -73.88), "410932": (-41.48, -72.94), "420014": (-42.34, -73.72), "430003": (-43.57, -74.83),
             "430004": (-43.61, -71.80), "460001": (-46.58, -71.69), "460002": (-46.80, -75.62), "470001": (-47.24, -72.59),
             "470002": (-47.72, -74.89), "520002": (-52.40, -68.43), "520003": (-52.40, -75.10), "530907": (-53.16, -70.91),
             "550002": (-55.97, -67.27), "560002": (-56.48, -68.72), "950002": (-62.48, -59.66), "950003": (-63.32, -57.90),
             "950006": (-62.20, -58.96)}
ESTACIONES_OBS = ["180005", "200006", "200910", "220002", "230001", "260007", "270001", "270008",
                  "290004", "290005", "320041", "330002", "330007", "330019", "330020",
                  "330021", "330028", "330030", "330031", "330066", "330163",
                  "340031", "340116", "350007", "360011", "360015", "360019", "360020",
                  "360969", "370033", "380004", "380029", "390006", "400009", "410005", "410007",
                  "410932", "420014", "430001", "430002", "430003", "430004", "430009", "450001",
                  "450004", "450005", "460001", "460002", "470001", "470002", "510005", "520002",
                  "520003", "520006", "530005", "530907", "550001", "550002", "560002", "950001",
                  "950002", "950003", "950006"]
HORAS = 24          # todas las reglas
HORAS_EXT = 96      # extremas y precipitación (4 días: fin de semana largo)


def obs_archivo(raiz, cod, fin, horas=HORAS_EXT):
    """Observaciones guardadas en el archivo de METOTEC (sensorial/AAAA/MM/DD.json.gz) de las últimas «horas»."""
    import gzip
    out = {}
    for k in range(horas // 24 + 2):
        dia = (fin - pd.Timedelta(days=k)).strftime("%Y/%m/%d")
        f = Path(raiz) / "sensorial" / f"{dia}.json.gz"
        if not f.exists():
            continue
        for hh, o in json.loads(gzip.decompress(f.read_bytes())).get(cod, {}).items():
            t = pd.Timestamp(dia.replace("/", "-") + f" {hh}:00")
            if t > fin - pd.Timedelta(hours=horas + 1):
                out[t] = o
    return out


FALLAS_RESUMEN = []      # extremas del resumen diario descartadas (se informan como falla en estaciones automáticas)


def control_sensorial(E, raiz, pausa=0.3, SAT=None):
    """Baja las observaciones de las estaciones con observador, las archiva y las revisa. Sube el resultado al KV (qc/sensorial)."""
    import time, gzip
    p = Path(raiz) / "sensoriales.json"
    # las del sondeo (que solo recorrió la lista de EMA) más la lista fija de estaciones con observador:
    # Prat, O'Higgins y otras no tienen EMA en el catastro y el sondeo nunca las probó
    cods = [x["codigo"] for x in json.loads(p.read_text())["estaciones"] if x["horas"] > 0] if p.exists() else []
    cods += [c for c in ESTACIONES_OBS if c not in cods]
    nombres = E.set_index("codigo")[["nombre", "oaci", "lat", "lon"]].to_dict("index")
    resultado, n_obs, fallas = [], 0, 0
    archivo, revisadas, cambios_nuevos = {}, {}, {}
    # minutario de las últimas 26 h, leído una sola vez (las extremas necesitan el período de 12 h de cada observación)
    ahora = pd.Timestamp.utcnow().tz_localize(None)
    A_todo = leer_archivo(raiz, ahora, horas=HORAS_EXT + 14)
    RECORDS = {}
    try:   # récords históricos de temperatura (series de 1990 en adelante); se guardan para la pestaña «Récord histórico»
        import recordhist as RC
        RECORDS = RC.todos(raiz, E.to_dict("records"))   # {t: temperatura, p: precipitación, v: viento}
    except Exception:
        RECORDS = {}
    for cod in cods:
        try:
            obs = SEN.leer(dmc.descargar(f"getRecientesSaclim/{cod}", timeout=90))
        except Exception:
            fallas += 1
            continue
        n_obs += len(obs)
        A = A_todo[A_todo["codigo"] == cod] if len(A_todo) else A_todo
        previo = obs_archivo(raiz, cod, ahora)
        nuevos = detectar_cambios(previo, obs, ahora)
        todas = {**previo, **obs}
        oficial = None
        try:   # extremas oficiales (valor con todos los decimales y hora) del resumen diario de la estación
            js_r = dmc.descargar(f"getEmaResumenDiario/{cod}", timeout=60)
            oficial, mal_ofi = dmc.validar_extremas(dmc.extremas_oficiales(js_r), A)     # se valida antes de usarla (rango y minutos)
            for x in mal_ofi:
                var = "Tn" if x["tipo"] == "min" else "Tx"
                FALLAS_RESUMEN.append(P.alerta(cod, "extremas", var, 2, x["momento"], x["valor"], x.get("ref"),
                                               f"{'Mínima' if x['tipo'] == 'min' else 'Máxima'} del resumen diario {x['valor']:.1f} °C ({x['motivo']}): "
                                               f"falla del sensor o del servicio; el control usa los minutos de la estación"))
            mu = Path(raiz) / "muestras" / f"resumen_{cod}.json"      # una muestra por estación para verificar el formato
            if not mu.exists():
                mu.parent.mkdir(parents=True, exist_ok=True)
                mu.write_text(json.dumps(js_r, ensure_ascii=False)[:200000], encoding="utf-8")
        except Exception:
            pass
        hall = SEN.revisar(cod, todas, A, horas=HORAS, sat=(SAT or {}).get(cod), horas_ext=HORAS_EXT, oficial=oficial, records=RECORDS)
        hall = [h for h in hall if not HIS.omitir_1828(raiz, cod, h, ahora)]   # 1828 en ingresos tardíos (Mocopulli, >10 h)
        revisadas[cod] = [str(t) for t in sorted(obs)[-HORAS:]]
        cambios_nuevos[cod] = nuevos
        for t, o in obs.items():
            archivo.setdefault(t.strftime("%Y/%m/%d"), {}).setdefault(cod, {})[t.strftime("%H")] = {k: x for k, x in o.items() if k != "_qa"}
        m = dict(nombres.get(cod) or {"nombre": NOMBRES_OBS.get(cod, cod)})
        if m.get("lat") is None and cod in COORD_OBS:
            m["lat"], m["lon"] = COORD_OBS[cod]
        resultado.append(dict(codigo=cod, nombre=m.get("nombre"), oaci=m.get("oaci"), lat=m.get("lat"), lon=m.get("lon"),
                              ultima=str(max(obs)) if obs else None, horas=len(obs), hallazgos=hall, ult=ultimos_valores(obs), cas=casillas(todas), cambios=[],
                              nivel=max([h["nivel"] for h in hall], default=0)))
        time.sleep(pausa)
    try:
        reg = registrar_cambios(raiz, {c: L for c, L in cambios_nuevos.items() if L}, ahora)
        for r_ in resultado:
            r_["cambios"] = reg.get(r_["codigo"], [])[-60:]
    except Exception:
        pass
    # archivo de observaciones (sin identificador del observador)
    for dia, d in archivo.items():
        f = Path(raiz) / "sensorial" / f"{dia}.json.gz"
        f.parent.mkdir(parents=True, exist_ok=True)
        previo = json.loads(gzip.decompress(f.read_bytes())) if f.exists() else {}
        for cod, hs in d.items():
            previo.setdefault(cod, {}).update(hs)
        f.write_bytes(gzip.compress(json.dumps(previo, ensure_ascii=False, sort_keys=True).encode("utf-8"), mtime=0))
    try:
        comp = completitud_obs(raiz, cods, nombres)
    except Exception:
        comp = f"error: {traceback.format_exc(limit=1)}"
    txt = json.dumps(dict(generado=datetime.now(timezone.utc).isoformat(timespec="seconds"), estaciones=resultado), ensure_ascii=False, default=str)
    Path("qc_sensorial.json").write_text(txt, encoding="utf-8")
    return {"estaciones": len(resultado), "observaciones": n_obs, "fallas": fallas, "hallazgos": sum(len(r["hallazgos"]) for r in resultado),
            "kv": subir_kv("qc/sensorial", txt), "completitud": comp}, resultado, revisadas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", default="datos")
    ap.add_argument("--json")
    ap.add_argument("--sin-modelo", action="store_true")
    ap.add_argument("--salida", default="qc_ultimo.json")
    ap.add_argument("--sensorial", choices=["auto", "si", "no"], default="auto")
    ap.add_argument("--boletin", choices=["auto", "si", "no"], default="auto")
    a = ap.parse_args()
    estado = {"version": VERSION, "inicio": datetime.now(timezone.utc).isoformat(timespec="seconds"), "errores": []}

    js = json.load(open(a.json, encoding="utf-8")) if a.json else dmc.descargar()
    E, D = dmc.leer(js)
    estado.update(estaciones=len(E), con_datos=int(D["codigo"].nunique()) if len(D) else 0, registros=len(D),
                  desde=str(D["momento"].min()) if len(D) else None, hasta=str(D["momento"].max()) if len(D) else None)
    Path(a.datos).mkdir(parents=True, exist_ok=True)
    E.to_json(Path(a.datos) / "estaciones.json", orient="records", force_ascii=False, indent=0)
    estado["horas_archivadas"] = archivar(D, a.datos) if len(D) else 0
    try:   # rellena huecos del archivo con los respaldos del Worker de Cloudflare (si el control estuvo detenido)
        import respaldo
        estado["respaldo"] = respaldo.aplicar(a.datos, archivar)
    except Exception:
        estado["errores"].append(f"respaldo: {traceback.format_exc(limit=2)}")

    fin = D["momento"].max() if len(D) else pd.Timestamp.utcnow().tz_localize(None)
    A = leer_archivo(a.datos, fin, horas=6)
    H = P.horario(A)

    M = None
    if not a.sin_modelo:
        try:
            M = MO.obtener(E)
            estado["modelo"] = len(M)
            if MO.ULTIMOS_ERRORES:       # llegó parte: se usa lo que hay y se deja el motivo de lo que faltó
                estado["errores"].append(f"modelo_parcial: {len(MO.ULTIMOS_ERRORES)} lotes sin respuesta ({MO.ULTIMOS_ERRORES[0]})")
        except Exception as e:
            estado["errores"].append(f"modelo: {e}")

    W = None
    if not a.sin_modelo:
        try:
            estado.update(WRF.sincronizar(E, a.datos))
        except Exception as e:
            estado["errores"].append(f"wrf: {e}")
        try:
            W = WRF.referencia(a.datos, fin - pd.Timedelta(hours=6), fin)
            estado["wrf_ref"] = len(W)
        except Exception as e:
            estado["errores"].append(f"wrf_ref: {e}")

    sat = None
    try:
        sat = SAT.obtener()
        estado["satelite"] = dict(imagenes=len(sat.get("frames", [])), ultima=sat["frames"][-1]["t"] if sat.get("frames") else None)
    except Exception as e:
        estado["errores"].append(f"satelite: {e}")

    clusters = leer_clusters(Path(__file__).parent / "clusters.csv")
    V = P.vecinas_de(E)      # criterio propio: distancia ≤ 120 km y altura ≤ 500 m (los grupos de Dinámica Costera quedan para series y homogeneización)
    aisladas = {c for c, L in V.items() if len(L) < 3}

    XEXT = None       # vecinas externas (INIA…): solo para comparar, nunca se muestran como estaciones
    try:
        XEXT = EV.cargar(leer_kv, E, ahora=fin)
        if XEXT is not None:
            estado["externas"] = dict(estaciones=len(XEXT.cat), con_vecinas=sum(1 for L in XEXT.vec.values() if L), desactivadas=len(XEXT.off), generado=XEXT.generado,
                                      pp_archivadas=EV.archivar_pp(a.datos, XEXT), ta_archivadas=EV.archivar_ta(a.datos, XEXT))
            H26 = P.horario(leer_archivo(a.datos, fin, horas=26))
            dsv = EV.desvios(XEXT, H26, E, V) if len(H26) else {}
            estado["externas"]["desviadas"] = len(dsv)
            estado["externas"]["kv_desvio"] = subir_kv(EV.KV_DESVIO, json.dumps({"generado": datetime.now(timezone.utc).isoformat(timespec="seconds"), "desvios": dsv}, ensure_ascii=False))
    except Exception:
        estado["errores"].append(f"externas: {traceback.format_exc(limit=2)}")

    cal = None
    try:   # calibración por estación (sesgo y dispersión O−B); se recalcula una vez por semana
        import calibrar as CAL
        cal = CAL.cargar(a.datos)
        estado["calibracion"] = dict(dias=cal["dias"], filas=cal["filas"], activa=cal["dias"] >= 14)
    except Exception:
        estado["errores"].append(f"calibración: {traceback.format_exc(limit=2)}")
    alertas = []
    A10 = leer_archivo(a.datos, fin, horas=10)     # la HR pegada se avisa desde 10 h
    for nombre, f in [("rango", lambda: P.rango(A)), ("rango_zona", lambda: P.rango_zona(A, E)), ("clima", lambda: P.rango_clima(H, a.datos)), ("salto", lambda: P.saltos(A)), ("pegado", lambda: P.pegados(A10)),
                      ("coherencia", lambda: P.coherencia(H.groupby("codigo").tail(1), E)), ("vecinas", lambda: P.vecinas(H, E, V, XEXT)),
                      ("modelo", lambda: P.modelo(H, M, aisladas, cal, E)), ("wrf", lambda: P.modelo_dmc(H, W, aisladas, cal, E)), ("lluvia", lambda: P.lluvia(H, M, V, XEXT)), ("agua", lambda: P.agua_artificial(A, E, V)),
                      ("satelite", lambda: SAT.ema(H, A, E, sat)), ("extremas", lambda: P.extremas(leer_archivo(a.datos, fin, horas=48)))]:
        try:
            alertas += f()
        except Exception:
            estado["errores"].append(f"{nombre}: {traceback.format_exc(limit=2)}")
    try:   # FANTASMA de Isla de Pascua (Mataveri 270001): modelo Open-Meteo + normal + anomalía 24 h; coeficientes ajustados con pronóstico histórico (simulacion/fantasma); informativa
        import fantasma as FAN
        al_f, info_f = FAN.evaluar(a.datos, leer_archivo(a.datos, fin, horas=30), M)
        alertas += al_f; estado["fantasma"] = info_f
    except Exception:
        estado["errores"].append(f"fantasma: {traceback.format_exc(limit=2)}")
    vvirt = {}
    try:   # vecina virtual (WRF-DMC + valle) de las aisladas: solo informativa, no genera alertas; calibración semanal (vecina-virtual.yml)
        import vecina_virtual as VV
        vvirt = VV.referencia(H, W, E, VV.cargar(a.datos))
        estado["vecina_virtual"] = len(vvirt)
    except Exception:
        estado["errores"].append(f"vecina_virtual: {traceback.format_exc(limit=2)}")
    try:   # SAT-TR: caída brusca de temperatura contrastada con GOES-19 (tormenta real o sensor); baja a informativo los saltos explicados
        al_t, ev_t = SAT.tormentas(A, E, sat, V)
        alertas += al_t
        estado["tormentas"] = dict(eventos=ev_t, saltos_explicados=SAT.explicar_saltos(alertas, ev_t), catalogados=SAT.catalogar(a.datos, ev_t))
    except Exception:
        estado["errores"].append(f"tormentas: {traceback.format_exc(limit=2)}")
    comp_al, comp = P.completitud(A, E)
    alertas += comp_al
    try:
        n0 = len(alertas); alertas = P.consenso(alertas, H, M, W); estado["consenso_quitados"] = n0 - len(alertas)
    except Exception:
        estado["errores"].append(f"consenso: {traceback.format_exc(limit=2)}")

    terminados = []
    try:   # fallas de sensor (rango, salto, pegado) agrupadas por episodio
        import episodios as EP
        alertas, terminados = EP.agrupar(alertas, a.datos)
    except Exception:
        estado["errores"].append(f"episodios: {traceback.format_exc(limit=2)}")

    # resumen por estación
    ult = H.sort_values("momento").groupby("codigo").tail(1).set_index("codigo") if len(H) else pd.DataFrame()
    mod_ult = {}
    if M is not None and len(H):
        X = H.merge(M, on=["codigo", "momento"], suffixes=("", "_m")).sort_values("momento").groupby("codigo").tail(1).set_index("codigo")
        mod_ult = {c: {v: (None if pd.isna(X.at[c, v + "_m"]) else round(float(X.at[c, v + "_m"]), 1)) for v in ("T", "Td", "HR", "P_mar", "ff10") if v + "_m" in X} for c in X.index}
    if W is not None and len(W) and len(H):
        Y = H.merge(W, on=["codigo", "momento"]).sort_values("momento").groupby("codigo").tail(1).set_index("codigo")
        for cc in Y.index:
            d = mod_ult.setdefault(cc, {})
            for v in ("T", "HR", "ff10"):
                x = Y.at[cc, v + "_w"]
                d[v + "_wrf"] = None if pd.isna(x) else round(float(x), 1)
            d["n_wrf"] = int(Y.at[cc, "n_w"])
    # serie de las últimas 6 horas: estación frente a WRF-DMC y Open-Meteo (vista "Contraste con modelos")
    serie = {}
    try:
        if len(H):
            S = H[H["momento"] > H["momento"].max() - pd.Timedelta(hours=6)][["codigo", "momento", "T", "Td", "HR", "P_mar", "ff10"]]
            if M is not None and len(M):
                S = S.merge(M[["codigo", "momento", "T", "Td", "HR", "P_mar", "ff10"]].rename(columns=lambda c: c if c in ("codigo", "momento") else c + "_om"),
                            on=["codigo", "momento"], how="left")
            if W is not None and len(W):
                S = S.merge(W[["codigo", "momento", "T_w", "HR_w", "ff10_w"]], on=["codigo", "momento"], how="left")
            CS = ["T", "T_w", "T_om", "Td", "Td_om", "HR", "HR_w", "HR_om", "P_mar", "P_mar_om", "ff10", "ff10_w", "ff10_om"]
            for c in CS:
                if c not in S:
                    S[c] = np.nan
            r1 = lambda x: None if pd.isna(x) else round(float(x), 1)
            for cod, g in S.sort_values("momento").groupby("codigo"):
                serie[cod] = [[str(m)[11:16]] + [r1(x) for x in fila] for m, *fila in g[["momento"] + CS].itertuples(index=False)]
    except Exception:
        estado["errores"].append(f"serie: {traceback.format_exc(limit=2)}")
    cerc = {}
    try:   # incendios cerca de las estaciones (producto de METOTEC sobre GOES-19 y FIRMS)
        INC.ultimo = INC.obtener()
        cerc = INC.cercania(E, INC.ultimo)
        alertas = INC.aplicar(alertas, cerc, H["momento"].max() if len(H) else pd.Timestamp.now(), P.alerta)
        estado["incendios_cerca"] = len(cerc)
        # público: estaciones a ≤ 30 km de un incendio de las últimas 6 h, con su evolución (para el visor de incendios)
        c30 = INC.cercania(E, INC.ultimo, horas=12, radio=30)
        pub = []
        nom = E.set_index("codigo")
        for cod, c in c30.items():
            g = H[H["codigo"] == cod].sort_values("momento").tail(7)
            fila = lambda x: None if pd.isna(x) else round(float(x), 1)
            ser = [[str(m)[11:16]] + [fila(r.get(v)) for v in ("T", "HR", "ff10", "dd10")] for m, r in zip(g["momento"], g.to_dict("records"))]
            ua = A[A["codigo"] == cod].sort_values("momento").tail(1)          # último dato minutario (casi en tiempo real)
            u = ua.iloc[0] if len(ua) else None
            act = {} if u is None else {v: (None if pd.isna(u.get(v)) else round(float(u[v]), 1)) for v in ("T", "HR", "ff10", "dd10", "fx10") if v in u}
            if u is not None:
                act["hora"] = str(u["momento"])[11:16]
            pub.append(dict(actual=act, codigo=cod, nombre=nom.at[cod, "nombre"], lat=float(nom.at[cod, "lat"]), lon=float(nom.at[cod, "lon"]),
                            alt=None if pd.isna(nom.at[cod, "alt"]) else float(nom.at[cod, "alt"]), **c, serie=ser))
        estado["kv_incendios"] = subir_kv("pub/incendios_estaciones", json.dumps({"generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                          "campos": ["hora", "T", "HR", "ff10", "dd10"], "estaciones": pub}, ensure_ascii=False))
    except Exception as e:
        estado["errores"].append(f"incendios: {e}")
    try:
        estado["ob_filas"] = archivar_ob(a.datos, H, M, W)
    except Exception:
        estado["errores"].append(f"archivo O−B: {traceback.format_exc(limit=2)}")
    por = {}
    for al in alertas:
        por.setdefault(al["codigo"], []).append(al)
    est = []
    for r in E.to_dict("records"):
        c = r["codigo"]
        al = por.get(c, [])
        u = ult.loc[c] if c in getattr(ult, "index", []) else None
        val = {} if u is None else {v: (None if pd.isna(u[v]) else round(float(u[v]), 1)) for v in ("T", "Td", "HR", "P_mar", "ff10", "dd10", "rr1h") if v in u}
        nivel = max([x["nivel"] for x in al], default=0)
        if c not in set(A["codigo"]):
            nivel, estado_txt = 3, "sin datos"
        else:
            estado_txt = ["bien", "sospechoso", "erróneo"][nivel]
        est.append(dict(codigo=c, nombre=r["nombre"], oaci=r["oaci"], lat=r["lat"], lon=r["lon"], alt=r["alt"], nivel=nivel, estado=estado_txt,
                        aislada=c in aisladas, vecinas=V.get(c, []), completitud=comp.get(c), hora=None if u is None else str(u["momento"]),
                        valores=val, modelo=mod_ult.get(c, {}), serie=serie.get(c, []), incendio=cerc.get(c), verif=(cal or {}).get("verif", {}).get(c), vecina_virtual=vvirt.get(c), alertas=al))
    res = dict(verif_dias=(cal or {}).get("dias", 0), verif_resumen=(cal or {}).get("resumen"), serie_campos=["hora", "T", "T_w", "T_om", "Td", "Td_om", "HR", "HR_w", "HR_om", "P_mar", "P_mar_om", "ff10", "ff10_w", "ff10_om"], generado=datetime.now(timezone.utc).isoformat(timespec="seconds"), datos_hasta=estado["hasta"], version=VERSION,
               fuentes={"estaciones": "DMC, red automática", "modelo": " + ".join(x for x in ["WRF-DMC" if W is not None and len(W) else "", "Open-Meteo" if M is not None else ""] if x) or None, "satelite": "GOES-19 (NOAA)" if sat else None},
               resumen={k: sum(1 for e in est if e["estado"] == k) for k in ("bien", "sospechoso", "erróneo", "sin datos")},
               estaciones=est)
    # estado de las fuentes de esta pasada (lo muestra el indicador «Servicios» de la página)
    falla = lambda k: any(str(x).startswith(k) for x in estado["errores"])
    res["servicios"] = {"dmc": True, "modelo": M is not None and not falla("modelo:"), "wrf": W is not None and len(W) > 0 and not falla("wrf"), "satelite": bool(sat) and not falla("satelite"),
                        "errores": [str(x).split(":")[0] for x in estado["errores"]][:8],
                        "motivos": {str(x).split(":")[0]: str(x).split(":", 1)[-1].strip()[:200] for x in estado["errores"]}}
    hacer = a.sensorial == "si" or (a.sensorial == "auto" and not a.json)      # en cada pasada (cada 10 min)
    sen_res = sen_rev = None
    if hacer:
        try:
            estado["sensorial"], sen_res, sen_rev = control_sensorial(E, a.datos, SAT=SAT.series(sat))
        except Exception:
            estado["errores"].append(f"sensorial: {traceback.format_exc(limit=2)}")
    try:   # Super automático: control estricto de las estaciones sin observador
        sj = Path(a.datos) / "sensoriales.json"
        cods_obs = [x["codigo"] for x in json.loads(sj.read_text())["estaciones"] if x["horas"] > 0] if sj.exists() else []
        cods_obs += [c for c in ESTACIONES_OBS if c not in cods_obs]
        sup = SUP.correr(a.datos, E, set(cods_obs) | set(ESTACIONES_OBS), leer_archivo, V=V, M=M, aisladas=aisladas, X=XEXT)
        for e_ in sup.get("errores", []):      # fallos de la comparación con vecinas: se registran, no se ocultan
            estado["errores"].append(f"super: {e_}")
        estado["diario"] = SUP.diario(a.datos)
        estado["super"] = dict(estaciones=len(sup["estaciones"]), hallazgos=sum(len(e["hallazgos"]) for e in sup["estaciones"]),
                               kv=subir_kv("qc/super", json.dumps(sup, ensure_ascii=False)))
    except Exception:
        estado["errores"].append(f"super: {traceback.format_exc(limit=2)}")
    for f_ in FALLAS_RESUMEN:      # extrema imposible del resumen diario: falla aparte, en estaciones automáticas
        alertas.append(f_)
        for e_ in est:
            if e_["codigo"] == f_["codigo"]:
                e_["alertas"].append(f_); e_["nivel"] = max(e_["nivel"], 2)
                if e_["estado"] == "bien" or e_["estado"] == "sospechoso":
                    e_["estado"] = "erróneo"
    res["resumen"] = {k: sum(1 for e in est if e["estado"] == k) for k in ("bien", "sospechoso", "erróneo", "sin datos")}
    try:   # historial: nada se borra; lo corregido queda marcado
        dias = HIS.actualizar(a.datos, datetime.now(timezone.utc), sen_res, sen_rev, [x for x in alertas if x["prueba"] != "completitud"] + terminados,
                              E.set_index("codigo")["nombre"].to_dict())
        estado["historial"] = {d: subir_kv(f"qc/hist/{d}", t) for d, t in dias.items()}
    except Exception:
        estado["errores"].append(f"historial: {traceback.format_exc(limit=2)}")
    if a.boletin != "no" and not a.json:   # boletín climatológico diario: entre las 10:00 y las 13:00 hora local (o forzado)
        try:
            estado["boletin"] = BOL.correr(a.datos, forzar=a.boletin == "si", subir=subir_kv)
        except Exception:
            estado["errores"].append(f"boletin: {traceback.format_exc(limit=2)}")
        try:   # boletín extendido: estaciones DMC con observador que no salen en el informe (mismo horario)
            estado["boletin_ext"] = BOLX.correr(a.datos, forzar=a.boletin == "si", subir=subir_kv)
        except Exception:
            estado["errores"].append(f"boletin_ext: {traceback.format_exc(limit=2)}")
    if not a.json:   # productos públicos: extremas del día y lluvia con observador
        try:
            estado["productos"] = PRO.correr(a.datos, subir=subir_kv)
        except Exception:
            estado["errores"].append(f"productos: {traceback.format_exc(limit=2)}")
        try:   # pluviómetros que podrían no estar marcando: cada 6 h (usa el modelo de varios días y las imágenes de las últimas 12 h)
            pf = Path(a.datos) / "productos" / "pluviometros.json"
            pv = json.loads(pf.read_text(encoding="utf-8")) if pf.exists() else {}
            prev = pv.get("generado", "")
            if not prev or pv.get("version") != PLU.VERSION or (datetime.now(timezone.utc).replace(tzinfo=None) - datetime.strptime(prev, "%Y-%m-%d %H:%M")).total_seconds() >= 6 * 3600:
                estado["pluviometros"] = PLU.correr(a.datos, subir=subir_kv, sat=sat, ext=XEXT)
        except Exception:
            estado["errores"].append(f"pluviometros: {traceback.format_exc(limit=2)}")
        try:   # reputación y estado de las estaciones (semáforo, cuarentena, en revisión)
            estado["reputacion"] = REP.correr(a.datos, subir=subir_kv)
        except Exception:
            estado["errores"].append(f"reputacion: {traceback.format_exc(limit=2)}")
    if not a.json:   # control de los METAR/SPECI de los aeródromos (pestaña oculta «METAR»); no genera alertas en vivo
        try:
            import metar as MET
            A26 = leer_archivo(a.datos, fin, horas=27)
            A26 = A26[A26["codigo"].isin(set(E.loc[E["oaci"].notna(), "codigo"]))]
            estado["metar"] = MET.correr(E, a.datos, A26, subir=subir_kv)
        except Exception:
            estado["errores"].append(f"metar: {traceback.format_exc(limit=2)}")
    try:   # nivel 9 · archivo de las marcas del equipo (Resuelto, Falsa alarma, Omitir, Real) para medir el desempeño de cada regla
        hoy = datetime.now(timezone.utc).date(); n = 0
        atras = 4 if (Path(a.datos) / "rev").exists() else 30      # la primera vez se recupera el último mes
        for k in range(atras):
            dia = (hoy - timedelta(days=k)).isoformat()
            R = leer_kv(f"qc/rev/{dia}")
            if R:
                f = Path(a.datos) / "rev" / dia[:4] / f"{dia}.json"; f.parent.mkdir(parents=True, exist_ok=True)
                txt = json.dumps(R, ensure_ascii=False, sort_keys=True, indent=0)
                if not f.exists() or f.read_text(encoding="utf-8") != txt:
                    f.write_text(txt, encoding="utf-8"); n += 1
        estado["marcas_archivadas"] = n
    except Exception:
        estado["errores"].append(f"marcas: {traceback.format_exc(limit=2)}")
    txt = json.dumps(res, ensure_ascii=False, default=str)
    Path(a.salida).write_text(txt, encoding="utf-8")
    estado["kv"] = subir_kv("qc/ultimo", txt)
    estado["alertas"] = len(alertas)
    estado["resumen"] = res["resumen"]
    estado["fin"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (Path(a.datos) / "estado.json").write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(estado, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
