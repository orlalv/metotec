"""Control de los METAR/SPECI de los aeródromos (pestaña oculta «METAR», Ctrl+Shift+M).

Cada pasada (cada 10 min, desde correr.py):
  1. trae los METAR/SPECI de las últimas ~26 h como circularon por la red aeronáutica internacional (copia NOAA del archivo IEM);
  2. trae los mismos mensajes desde SACLIM (historialDeCodificacion del día y del anterior);
  3. los compara (iguales, distintos, solo en uno de los dos lados);
  4. revisa cada mensaje con las reglas de la clave (FM 15 OMM / Anexo 3 OACI), con la serie de METAR anteriores (saltos,
     valores u observaciones repetidas) y con la estación automática del mismo aeródromo en la ventana :40–:00;
  5. deja el estado en KV (qc/metar) y el registro de casos en datos/metar/AAAA/MM/DD.json (nada se borra).
No toca las alertas en vivo del control. Uso aparte para probar con el archivo: python qc/metar.py --probar RAIZ_DATOS DESDE HASTA."""
import json, re, sys, time, io, csv, gzip
from datetime import datetime, timezone, timedelta, date
from pathlib import Path
import numpy as np
import pandas as pd
import requests

VERSION = "metar-1 (2026-12-22)"
IEM = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
HS = 6          # horas de SACLIM que se vuelven a comparar en cada pasada (lo anterior ya quedó en el registro)
UA = {"User-Agent": "METOTEC-DMC control de calidad (contacto.metotec@gmail.com)"}

# ------------------------------------------------------------------ lectura del mensaje
WX = r"(?P<int>[-+]|VC)?(?P<des>MI|BC|PR|DR|BL|SH|TS|FZ)?(?P<fen>(?:DZ|RA|SN|SG|PL|GR|GS|UP|IC|BR|FG|FU|VA|DU|SA|HZ|PO|SQ|FC|SS|DS)*)"
RX_WX = re.compile(r"^" + WX + r"$")
PRECIP = {"DZ", "RA", "SN", "SG", "PL", "GR", "GS", "UP", "IC"}
OSCUR = {"BR", "FG", "FU", "VA", "DU", "SA", "HZ"}
SIN_INT = {"FG", "BR", "HZ", "FU", "DU", "SA", "VA", "PO", "SQ"}


def fen_de(g):
    """'+SHRA' → (int, des, [fen])"""
    m = RX_WX.match(g)
    if not m or not (m.group("des") or m.group("fen")):
        return None
    f = m.group("fen")
    return m.group("int") or "", m.group("des") or "", [f[i:i + 2] for i in range(0, len(f), 2)]


def leer(msg):
    """Decodifica el cuerpo de un METAR/SPECI (sin la tendencia). Devuelve dict; 'raros' son grupos no reconocidos."""
    t = msg.replace("=", " ").split()
    o = dict(tipo="METAR", cor=False, auto=False, nil=False, hhmm=None, dd=None, ff=None, vrb=False, fx=None, dn=None, dx=None, cavok=False,
             vis=None, vmin=None, rvr=[], wx=[], re=[], nubes=[], vv=None, nsc=False, T=None, Td=None, Q=None, tend="", raros=[], falta=False, oaci=None)
    i = 0
    while i < len(t) and t[i] in ("METAR", "SPECI", "COR"):
        if t[i] == "SPECI": o["tipo"] = "SPECI"
        if t[i] == "COR": o["cor"] = True
        i += 1
    if i < len(t) and re.match(r"^[A-Z]{4}$", t[i]): o["oaci"] = t[i]; i += 1
    if i < len(t) and re.match(r"^\d{6}Z$", t[i]): o["hhmm"] = t[i][2:6]; i += 1
    cuerpo = []
    for k, x in enumerate(t[i:]):
        if x in ("NOSIG", "TEMPO", "BECMG", "RMK"):
            o["tend"] = " ".join(t[i + k:]); break
        cuerpo.append(x)
    for x in cuerpo:
        if x == "COR": o["cor"] = True; continue
        if x == "AUTO": o["auto"] = True; continue
        if x == "NIL": o["nil"] = True; continue
        m = re.match(r"^(\d{3}|VRB|///)(\d{2,3}|//)(?:G(\d{2,3}))?KT$", x)
        if m:
            if m.group(1) == "///" or m.group(2) == "//": o["falta"] = True; continue
            o["vrb"] = m.group(1) == "VRB"; o["dd"] = None if o["vrb"] else int(m.group(1)); o["ff"] = int(m.group(2))
            o["fx"] = int(m.group(3)) if m.group(3) else None; continue
        if re.match(r"^\d{3}V\d{3}$", x): o["dn"], o["dx"] = int(x[:3]), int(x[4:]); continue
        if x == "CAVOK": o["cavok"] = True; continue
        m = re.match(r"^(\d{4})(N|NE|E|SE|S|SW|W|NW|NDV)?$", x)
        if m and not o["nubes"] and o["T"] is None:
            if o["vis"] is None: o["vis"] = int(m.group(1))
            else: o["vmin"] = int(m.group(1))          # visibilidad mínima (con o sin dirección)
            continue
        if re.match(r"^R\d{2}[LCR]?/", x): o["rvr"].append(x); continue
        if re.match(r"^R/+$", x): o["falta"] = True; continue
        if x.startswith("RE") and fen_de(x[2:]): o["re"].append(x); continue
        if x.startswith("WS"): continue
        f = fen_de(x)
        if f and o["T"] is None: o["wx"].append(x); continue
        m = re.match(r"^(FEW|SCT|BKN|OVC|///)(\d{3}|///)(CB|TCU|///)?$", x)
        if m:
            if m.group(1) != "///" and m.group(2) != "///": o["nubes"].append((m.group(1), int(m.group(2)) * 100, m.group(3) if m.group(3) != "///" else None))
            else: o["falta"] = True
            continue
        m = re.match(r"^VV(\d{3}|///)$", x)
        if m: o["vv"] = None if m.group(1) == "///" else int(m.group(1)) * 100; continue
        if x in ("NSC", "NCD", "SKC", "CLR"): o["nsc"] = True; continue
        m = re.match(r"^(M?\d{2}|//)/(M?\d{2}|//)?$", x)
        if m:
            f_ = lambda s: None if not s or s == "//" else (-int(s[1:]) if s.startswith("M") else int(s))
            o["T"], o["Td"] = f_(m.group(1)), f_(m.group(2)); continue
        m = re.match(r"^Q(\d{4}|////)$", x)
        if m: o["Q"] = None if m.group(1) == "////" else int(m.group(1)); continue
        if set(x) <= set("/"): o["falta"] = True; continue
        o["raros"].append(x)
    return o


def cuerpo_txt(msg):
    """El mensaje sin prefijo ni hora (para comparar observaciones)."""
    return re.sub(r"\s+", " ", re.sub(r"^.*?\d{6}Z\s*", "", msg.replace("=", ""))).strip()


def normal(msg):
    return re.sub(r"\s+", " ", re.sub(r"^(METAR|SPECI)\s+(COR\s+)?", "", msg.replace("=", " "))).strip()


# ------------------------------------------------------------------ reglas de la clave (un mensaje)
def escala_vis(v):
    if v is None or v == 9999: return True
    if v < 800: return v % 50 == 0
    if v < 5000: return v % 100 == 0
    return v % 1000 == 0


def reglas_clave(o):
    C = []
    add = lambda r, n, d: C.append((r, n, d))
    if o["nil"]:
        return C
    dep = None if o["T"] is None or o["Td"] is None else o["T"] - o["Td"]
    F = [(g, fen_de(g)) for g in o["wx"]]
    fen = {f for _, (i, d, L) in F for f in L}
    desc = {d for _, (i, d, L) in F if d}
    # --- valores
    if o["T"] is not None and o["Td"] is not None and o["Td"] > o["T"]: add("Td mayor que T", 2, f"T {o['T']} / Td {o['Td']}")
    if o["Q"] is not None and not 940 <= o["Q"] <= 1050: add("QNH fuera de rango", 2, f"Q{o['Q']:04d}")
    if not o["auto"] and not o["falta"]:
        if o["T"] is None: add("Falta T/Td", 1, "sin grupo de temperatura")
        if o["Q"] is None: add("Falta QNH", 1, "sin grupo QNH")
    for x in o["raros"]: add("Grupo no reconocido", 1, f"«{x}»")
    # --- fenómeno y temperatura
    T = o["T"]
    for g, (i, d, L) in F:
        if T is not None and d == "FZ" and T > 3: add("Engelante con T sobre 0", 2 if T > 5 else 1, f"{g} con T {T} °C")
        if T is not None and set(L) & {"SN", "SG", "PL"} and T > 6: add("Nieve con T alta", 2 if T > 10 else 1, f"{g} con T {T} °C")
        # --- descriptores
        if d == "SH" and L and not set(L) <= {"RA", "SN", "GS", "GR", "PL", "UP"}: add("Descriptor SH mal usado", 2, f"«{g}»: SH solo con RA, SN, GS, GR, PL o UP")
        if d == "FZ" and not set(L) <= {"FG", "DZ", "RA", "UP"}: add("Descriptor FZ mal usado", 2, f"«{g}»: FZ solo con FG, DZ, RA o UP")
        if d in ("MI", "BC", "PR") and L != ["FG"]: add(f"Descriptor {d} mal usado", 2, f"«{g}»: {d} solo con FG")
        if d in ("BL", "DR") and not set(L) <= {"SN", "DU", "SA"}: add(f"Descriptor {d} mal usado", 2, f"«{g}»: {d} solo con SN, DU o SA")
        if d == "TS" and L and not set(L) <= {"RA", "SN", "GR", "GS", "PL", "UP"}: add("Descriptor TS mal usado", 2, f"«{g}»: TS solo con RA, SN, GR, GS, PL o UP")
        if i == "VC" and not (d in ("SH", "TS") and not L) and not (L == ["FG"] and not d) and not (d in ("BL",) and set(L) <= {"DU", "SA", "SN"}) \
                and not (not d and set(L) <= {"PO", "FC", "VA", "DS", "SS"}):
            add("VC mal usado", 2, f"«{g}»: VC solo con FG, SH, TS, PO, BLDU, BLSA, BLSN, DS, SS, FC o VA")
        # --- intensidad
        if i in ("+", "-") and L and set(L) <= SIN_INT | {"FC"} and not (i == "+" and L == ["FC"]):
            add("Intensidad en fenómeno que no la lleva", 2, f"«{g}»")
        if i in ("+", "-") and d in ("MI", "BC", "PR", "BL", "DR") and not (set(L) & PRECIP):
            add("Intensidad en fenómeno que no la lleva", 2, f"«{g}»")
    # --- combinaciones
    if "FG" in fen and "BR" in fen: add("FG y BR juntos", 2, "niebla y neblina en el mismo METAR")
    if "GR" in fen and not desc & {"TS", "SH"}: add("GR sin TS ni SH", 1, "el granizo se informa con TS o SH")
    if "TS" in desc and not any(c == "CB" for _, _, c in o["nubes"]) and not o["auto"]: add("TS sin CB", 1, "con tormenta se informa la nube CB")
    if fen & PRECIP and o["cavok"]: add("Precipitación con CAVOK", 2, f"{' '.join(o['wx'])} con CAVOK")
    if "SH" in desc and o["nsc"] and not o["nubes"] and not o["auto"]: add("Chubasco sin nube convectiva", 1, f"{' '.join(o['wx'])} con NSC (el chubasco viene de CB o TCU)")
    pre = [g for g, (i, d, L) in F if set(L) & PRECIP]
    if len(pre) > 1: add("Precipitación en varios grupos", 1, f"{' '.join(pre)}: varias precipitaciones van en un solo grupo (ej. -RADZ)")
    # --- fenómeno y visibilidad / humedad
    v = 10000 if o["cavok"] or o["vis"] == 9999 else o["vis"]
    vm = v if o["vmin"] is None or v is None else min(v, o["vmin"])     # con visibilidad mínima en una dirección, el fenómeno puede ser de ese sector
    for g, (i, d, L) in F:
        if "FG" in L and not d and i != "VC" and v is not None and v >= 1000: add("FG con visibilidad ≥ 1000 m", 2, f"{g} con {o['vis']} m")
        if "BR" in L and v is not None and not (1000 <= v <= 5000 or 1000 <= vm <= 5000): add("BR fuera de 1000–5000 m", 2, f"BR con {o['vis']} m")
        for x in ("HZ", "FU", "DU", "SA"):
            if x in L and not d and i != "VC" and v is not None and vm > 5000: add(f"{x} con visibilidad > 5000 m", 2, f"{g} con {o['vis'] or 'CAVOK'}")
    if dep is not None:
        if fen & {"FG", "BR"} and dep > 3: add("Niebla o neblina con aire seco", 2 if dep > 5.5 else 1, f"{' '.join(o['wx'])} con T−Td {dep} °C")
        if fen & {"HZ", "FU", "DU"} and dep <= 1: add("Litometeoro con aire saturado", 1, f"{' '.join(o['wx'])} con T−Td {dep} °C (sería BR)")
        if fen & {"DZ"} and dep > 5: add("Llovizna con aire seco", 1, f"DZ con T−Td {dep} °C")
    if o["ff"] is not None and o["ff"] >= 60: add("Viento improbable", 2, f"{o['ff']} kt")
    if not escala_vis(o["vis"]): add("Visibilidad fuera de la escala", 1, f"{o['vis']} m no es un valor de la escala de cifrado")
    if o["rvr"] and v is not None and v > 1500: add("RVR con visibilidad > 1500 m", 1, f"RVR informado con {o['vis']} m")
    # --- nubes
    alt = [h for _, h, _ in o["nubes"]]
    if alt != sorted(alt): add("Capas de nubes desordenadas", 2, " ".join(f"{a}{h // 100:03d}" for a, h, _ in o["nubes"]))
    okt = {"FEW": 1, "SCT": 3, "BKN": 5, "OVC": 8}
    req = [1, 3, 5]
    k = 0
    for a, h, c in o["nubes"]:
        if c: continue
        if k < 3 and okt[a] < req[k]: add("Regla de capas incumplida", 1, " ".join(f"{a}{h // 100:03d}{c or ''}" for a, h, c in o["nubes"])); break
        k += 1
    if sum(1 for *_, c in o["nubes"] if not c) > 3: add("Más de 3 capas", 1, "sin contar CB/TCU van máximo 3 capas")
    if o["vv"] is not None and v is not None and v >= 1500: add("VV con buena visibilidad", 1, f"VV con {o['vis']} m")
    if o["nsc"] and o["nubes"]: add("NSC junto con nubes", 2, "")
    if o["cavok"] and (o["vis"] is not None or o["wx"] or o["nubes"] or o["vv"] is not None): add("CAVOK incoherente", 2, "CAVOK con visibilidad, fenómeno o nubes")
    if o["cavok"] and any(c == "CB" for *_, c in o["nubes"]): add("CAVOK incoherente", 2, "CAVOK con CB")
    # --- viento
    if o["ff"] is not None:
        var = None if o["dn"] is None else (o["dx"] - o["dn"]) % 360
        if o["vrb"] and o["ff"] >= 3 and "TS" not in desc and not (var is not None and var >= 180):
            add("VRB con viento de 3 kt o más", 1, f"VRB{o['ff']:02d}KT")
        if o["dn"] is not None and o["ff"] < 3: add("Variación con viento débil", 1, f"{o['dn']:03d}V{o['dx']:03d} con {o['ff']} kt")
        if var is not None and var < 60: add("Variación menor de 60°", 1, f"{o['dn']:03d}V{o['dx']:03d}")
        if o["fx"] is not None and o["fx"] - o["ff"] < 10: add("Racha mal informada", 1, f"G{o['fx']} con media {o['ff']} kt (debe superar en ≥ 10 kt)")
        if o["ff"] == 0 and (o["fx"] or (o["dd"] or 0) != 0): add("Calma incoherente", 2, "calma con dirección o racha")
    # --- tendencia
    if "NOSIG" in o["tend"] and re.search(r"TEMPO|BECMG", o["tend"]): add("NOSIG con TEMPO/BECMG", 2, o["tend"])
    return C


# ------------------------------------------------------------------ estación automática en la ventana
def qnh_de(r, alt):
    if pd.notna(r.get("P_std")): return float(r["P_std"])
    if pd.notna(r.get("P_est")) and alt is not None:
        return (float(r["P_est"]) ** 0.190263 + 8.417286e-5 * alt) ** (1 / 0.190263)
    return np.nan


_AC = {}


def ventana(A, cod, t, alt, ini=20):
    """Minutos de la EMA del aeródromo entre t−ini y t (t = hora del mensaje)."""
    k = (id(A), cod)
    if k not in _AC:
        _AC.clear() if len(_AC) > 200 else None
        _AC[k] = A[A["codigo"] == cod].sort_values("momento").reset_index(drop=True)
    g0 = _AC[k]; m = g0["momento"].values
    g = g0.iloc[m.searchsorted(np.datetime64(t - pd.Timedelta(minutes=ini)), "right"):m.searchsorted(np.datetime64(t), "right")]
    if len(g) < 5: return None
    q = g.apply(lambda r: qnh_de(r, alt), axis=1)
    w = g[(g["momento"] > t - pd.Timedelta(minutes=10))]
    return dict(n=len(g), T=(g["T"].min(), g["T"].max()), Td=(g["Td"].min(), g["Td"].max()), Q=(np.nanmin(q), np.nanmax(q)) if q.notna().any() else (np.nan, np.nan),
                ff=w["ff10"].mean() if len(w) else np.nan, dd=g["dd10"].iloc[-1], dds=g["dd10"].tolist(), ffs=g["ff10"].tolist(),
                fx=g["fx10"].max(), HR=g["HR"].iloc[-1], rr=g["rr1m"].sum(min_count=1))


def fuera(x, rango, margen):
    lo, hi = rango
    if x is None or pd.isna(lo) or pd.isna(hi): return None
    return 0.0 if lo - margen <= x <= hi + margen else round(min(abs(x - lo), abs(x - hi)), 1)


def difang(a, b):
    return abs((a - b + 180) % 360 - 180)


def reglas_ema(o, w, w1):
    """o = METAR leído, w = ventana de la hora, w1 = ventana de una hora antes (para «lectura de otra hora»)."""
    C = []
    add = lambda r, n, d: C.append((r, n, d))
    if w is None or o["nil"]:
        return C
    otra = []
    for var, marg, un, aviso, grave in (("T", 0.6, "°C", 1.5, 3), ("Td", 0.6, "°C", 2, 4), ("Q", 1.0, "hPa", 2, 4)):
        x = o[var]
        d = fuera(x, w[var], marg)
        if d is None or d < aviso: continue
        lo, hi = w[var]
        rng = f"{lo:.1f}" if abs(hi - lo) < 0.05 else f"{lo:.1f}–{hi:.1f}"
        add(f"{var if var != 'Q' else 'QNH'} no calza con la EMA", 2 if d >= grave else 1, f"METAR {x} {un}; EMA en la ventana {rng} {un}")
        if w1 is not None and fuera(x, w1[var], marg) == 0: otra.append(var)
    if otra: add("Lectura de otra hora", 1, f"{', '.join(otra)} calza con la EMA de una hora antes")
    ff = w["ff"]
    if o["ff"] is not None and pd.notna(ff):
        if o["ff"] == 0 and ff >= 6: add("Calma con viento en la EMA", 1, f"METAR calma; EMA {ff:.0f} kt")
        elif o["vrb"] and ff >= 7 and o["dn"] is None: add("VRB con viento firme en la EMA", 1, f"METAR VRB{o['ff']:02d}; EMA {ff:.0f} kt de {w['dd']:.0f}°")
        elif o["dd"] is not None and o["ff"] >= 5 and ff >= 5 and pd.notna(w["dd"]):
            dmin = min(difang(o["dd"], x) for x in w["dds"] if pd.notna(x))
            if dmin > 50: add("Dirección no calza con la EMA", 2 if dmin > 90 else 1, f"METAR {o['dd']:03d}°; EMA {w['dd']:.0f}° (diferencia {dmin:.0f}°)")
        if abs(o["ff"] - ff) > max(5, 0.4 * ff): add("Velocidad no calza con la EMA", 2 if abs(o["ff"] - ff) > max(10, 0.8 * ff) else 1, f"METAR {o['ff']} kt; EMA media 10 min {ff:.1f} kt")
        fx = w["fx"]
        if pd.notna(fx) and o["fx"] is None and fx >= max(ff, o["ff"]) + 10 and fx >= 20: add("Racha sin informar", 1, f"EMA racha {fx:.0f} kt con media {ff:.0f} kt")
        if o["fx"] is not None and pd.notna(fx) and abs(o["fx"] - fx) > 8: add("Racha no calza con la EMA", 1, f"METAR G{o['fx']}; EMA {fx:.0f} kt")
    fen = {f for g in o["wx"] for f in (fen_de(g) or ("", "", []))[2]}
    gpre = [g for g in o["wx"] if not g.startswith("VC") and set((fen_de(g) or ("", "", []))[2]) & {"RA", "DZ"}]
    if gpre and w["rr"] == 0 and pd.notna(w["HR"]) and w["HR"] < 75: add("Lluvia sin señal en la EMA", 1, f"{' '.join(gpre)} con pluviómetro en 0 y HR {w['HR']:.0f} %")
    if pd.notna(w["rr"]) and w["rr"] >= 0.4 and not (fen & PRECIP) and not o["re"] and not any("SH" in g or "TS" in g for g in o["wx"]):
        add("EMA con lluvia y METAR sin fenómeno", 1, f"pluviómetro {w['rr']:.1f} mm en la ventana")
    return C


# ------------------------------------------------------------------ serie de mensajes de un aeródromo
def reglas_serie(L, A, cod, alt):
    """L = lista ordenada de (t, o) de METAR de horario (sin SPECI). Devuelve {t: [casos]} sobre la serie."""
    out = {}
    add = lambda t, r, n, d: out.setdefault(t, []).append((r, n, d))
    for k in range(1, len(L) - 1):
        (t0, a), (t1, b), (t2, c) = L[k - 1], L[k], L[k + 1]
        if (t2 - t0) > pd.Timedelta(minutes=70): continue
        for var, lim, cerca, un in (("Q", 3, 1, "hPa"), ("T", 5, 2, "°C"), ("Td", 6, 2, "°C")):
            x0, x1, x2 = a[var], b[var], c[var]
            if None in (x0, x1, x2): continue
            if abs(x1 - x0) >= lim and abs(x1 - x2) >= lim and abs(x0 - x2) <= cerca:
                add(t1, f"Salto de {var if var != 'Q' else 'QNH'}", 2, f"{x0} → {x1} → {x2} {un}")
    # repetidos: mismo valor o misma observación en METAR seguidos mientras la EMA cambió
    for k in range(1, len(L)):
        (t0, a), (t1, b) = L[k - 1], L[k]
        if t1 - t0 > pd.Timedelta(minutes=70): continue
        w0 = ventana(A, cod, t0, alt) if A is not None else None
        w1 = ventana(A, cod, t1, alt) if A is not None else None
        if w0 is None or w1 is None: continue
        for var, lim, un in (("T", 1.6, "°C"), ("Td", 1.6, "°C"), ("Q", 1.6, "hPa")):
            if a[var] is None or a[var] != b[var]: continue
            m0, m1 = np.mean(w0[var]), np.mean(w1[var])
            if pd.notna(m0) and pd.notna(m1) and abs(m1 - m0) >= lim:
                add(t1, f"{var if var != 'Q' else 'QNH'} repetido", 1, f"{b[var]} {un} igual que el METAR anterior; la EMA cambió {m1 - m0:+.1f} {un}")
    # viento repetido en 3 METAR seguidos con la EMA moviéndose
    for k in range(2, len(L)):
        tr = L[k - 2:k + 1]
        if tr[-1][0] - tr[0][0] > pd.Timedelta(minutes=130): continue
        vs = [(o["dd"], o["ff"], o["vrb"]) for _, o in tr]
        if vs[0][1] is None or vs[0][1] < 3 or len(set(vs)) != 1: continue
        ws = [ventana(A, cod, t, alt) for t, _ in tr] if A is not None else []
        if not ws or any(w is None for w in ws): continue
        ffs = [w["ff"] for w in ws]; dds = [w["dd"] for w in ws]
        rf = np.nanmax(ffs) - np.nanmin(ffs)
        rd = max(difang(x, y) for x in dds for y in dds if pd.notna(x) and pd.notna(y)) if all(pd.notna(dds)) else 0
        if rf >= 5 or rd >= 40:
            v = tr[-1][1]
            add(tr[-1][0], "Viento repetido", 1, f"{'VRB' if v['vrb'] else f'{v['dd']:03d}'}{v['ff']:02d}KT en 3 METAR seguidos; la EMA varió {rf:.0f} kt y {rd:.0f}°")
    # observación completa repetida (mismo cuerpo, distinta hora)
    for k in range(2, len(L)):
        cs = [o["_cuerpo"] for _, o in L[k - 2:k + 1]]
        if len(set(cs)) == 1 and L[k][0] - L[k - 2][0] <= pd.Timedelta(minutes=130):
            add(L[k][0], "Observación repetida", 1, f"igual a los 2 METAR anteriores: «{cs[0]}»")
    return out


# ------------------------------------------------------------------ fuentes
def red(oacis, desde, hasta):
    """METAR/SPECI de la red (IEM) entre dos fechas (UTC). → DataFrame oaci, t, msg."""
    p = [("station", o) for o in oacis] + [("data", "metar"), ("tz", "Etc/UTC"), ("format", "onlycomma"), ("latlon", "no"), ("missing", "empty"),
         ("direct", "no"), ("report_type", 3), ("report_type", 4), ("year1", desde.year), ("month1", desde.month), ("day1", desde.day),
         ("hour1", desde.hour), ("year2", hasta.year), ("month2", hasta.month), ("day2", hasta.day), ("hour2", hasta.hour), ("minute2", 59)]
    r = requests.get(IEM, params=p, timeout=90, headers=UA)
    r.raise_for_status()
    F = [x for x in csv.DictReader(io.StringIO(r.text)) if x.get("metar")]
    return pd.DataFrame([(x["station"], pd.Timestamp(x["valid"]), x["metar"]) for x in F], columns=["oaci", "t", "msg"])


SYNOP = []      # SYNOP de la última descarga (cod, 'AAAA-MM-DD HH:MM', mensaje): se guardan para las reglas de nieve


def saclim(cods, dias, pausa=0.2):
    """METAR/SPECI ingresados en SACLIM (historial de codificación). → DataFrame cod, t, msg. Deja los SYNOP en SYNOP."""
    import periodo as PE
    filas = []
    SYNOP.clear()
    for c in cods:
        for d in dias:
            for k in range(2):
                try:
                    m = PE.descargar_dia(c, d, timeout=40); break
                except Exception:
                    m = None; time.sleep(3)
            for hh, msg in (m or {}).get("metar", []):
                filas.append((c, pd.Timestamp(f"{d.isoformat()} {hh}"), msg.strip()))
            for hh, msg in (m or {}).get("synop", []):
                SYNOP.append((c, f"{d.isoformat()} {hh}", msg.strip()))
            time.sleep(pausa)
    return pd.DataFrame(filas, columns=["cod", "t", "msg"])


# ------------------------------------------------------------------ revisión de un período
def hora_msg(o, t_ref):
    """Hora del mensaje según su grupo DDHHMMZ (si no hay, la de la fuente)."""
    if not o["hhmm"]: return t_ref
    t = t_ref.replace(hour=int(o["hhmm"][:2]), minute=int(o["hhmm"][2:]), second=0)
    if t - t_ref > pd.Timedelta(hours=12): t -= pd.Timedelta(days=1)
    if t_ref - t > pd.Timedelta(hours=12): t += pd.Timedelta(days=1)
    return t


def revisar(AER, R, S, A):
    """AER: {cod: (oaci, nombre, alt)}; R: red (oaci, t, msg); S: SACLIM (cod, t, msg) o None; A: minutario EMA.
    Devuelve (casos, ultimos) con un caso por regla y mensaje."""
    casos, ult = [], {}
    por_oaci = {v[0]: c for c, v in AER.items()}
    R = R.assign(cod=R["oaci"].map(por_oaci)).dropna(subset=["cod"]) if len(R) else R.assign(cod=[])
    for cod, (oaci, nombre, alt) in AER.items():
        r = R[R["cod"] == cod]; s = S[S["cod"] == cod] if S is not None and len(S) else None
        if s is not None and not len(s): s = None      # sin SACLIM para el aeródromo: no se compara
        M = {}   # (t, tipo) → {"red": msg, "saclim": msg}
        for fuente, G in (("red", r), ("saclim", s)):
            if G is None: continue
            for t, msg in zip(G["t"], G["msg"]):
                o = leer(msg)
                tm = hora_msg(o, t)
                M.setdefault((tm, o["tipo"]), {})[fuente] = msg
        if not M: continue
        # un mismo mensaje puede venir con hora distinta en cada fuente (ej. AUTO 0959Z en la red y 10:00 en SACLIM): se juntan si están a ≤ 5 min
        for k in sorted(M):
            if k not in M or set(M[k]) != {"red"}: continue
            par = [j for j in M if j != k and j[1] == k[1] and set(M[j]) == {"saclim"} and abs(j[0] - k[0]) <= pd.Timedelta(minutes=5)]
            if par: M[par[0]]["red"] = M.pop(k)["red"]
        ult_red = max((k[0] for k, d in M.items() if "red" in d), default=None)
        claves = sorted(M)
        serie = []
        for (tm, tipo) in claves:
            d = M[(tm, tipo)]
            msg = d.get("saclim") or d.get("red")
            o = leer(msg); o["_cuerpo"] = cuerpo_txt(msg)
            d["_o"] = o
            if tipo == "METAR" and tm.minute in (0, 30): serie.append((tm, o))
        S_ = reglas_serie(serie, A, cod, alt)
        for (tm, tipo) in claves:
            d = M[(tm, tipo)]; o = d["_o"]
            L = [("clave",) + x for x in reglas_clave(o)]
            if A is not None:
                L += [("ema",) + x for x in reglas_ema(o, ventana(A, cod, tm, alt), ventana(A, cod, tm - pd.Timedelta(hours=1), alt))]
            L += [("serie",) + x for x in S_.get(tm, [])]
            if s is not None:
                a, b = d.get("saclim"), d.get("red")
                if a and b and normal(a) != normal(b):
                    da, db = normal(a).split(), normal(b).split()
                    dif = [x for x in da if x not in db]; dif2 = [x for x in db if x not in da]
                    L.append(("red", "SACLIM y red distintos", 2, f"SACLIM: {' '.join(dif) or '—'} · red: {' '.join(dif2) or '—'}"))
                elif a and not b and ult_red is not None and ult_red > tm:   # solo si la red ya trae mensajes posteriores (evita el atraso de la copia)
                    L.append(("red", "No llegó a la red", 1, "está en SACLIM pero no en la copia internacional, que sí trae mensajes posteriores"))
                elif b and not a: L.append(("red", "No está en SACLIM", 1, "circuló por la red pero no está en el historial de SACLIM"))
            for grupo, regla, nivel, det in L:
                casos.append(dict(cod=cod, oaci=oaci, nombre=nombre, t=tm.strftime("%Y-%m-%d %H:%M"), tipo=tipo, auto=o["auto"], grupo=grupo,
                                  regla=regla, nivel=nivel, detalle=det, saclim=d.get("saclim"), red=d.get("red")))
        tm, tipo = claves[-1]
        d = M[claves[-1]]
        ult[cod] = dict(oaci=oaci, nombre=nombre, t=tm.strftime("%Y-%m-%d %H:%M"), tipo=tipo, saclim=d.get("saclim"), red=d.get("red"))
    return casos, ult


# ------------------------------------------------------------------ sonda única: ¿publica el portal la nieve por variable?
NIEVE_VARS = ["NieveFresca", "Nieve", "NieveAcumulada", "EspesorNieve", "AlturaNieve", "NieveFrescaDiaria", "EstadoSuelo"]


def sonda_nieve(raiz, cod="950001"):
    """Una sola vez (si no existe metar/sonda_nieve.json): prueba nombres de variable de nieve en getDatosSaclim (portal
    público, sin clave) y la página del producto RE1014 «Nieve Fresca Diaria». Guarda el estado HTTP y el tamaño."""
    f = Path(raiz) / "metar" / "sonda_nieve.json"
    if f.exists(): return
    import zipfile
    a = datetime.now(timezone.utc).year
    out = {"cod": cod, "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "variables": {}}
    for v in NIEVE_VARS:
        try:
            r = requests.get(f"https://climatologia.meteochile.gob.cl/application/datos/getDatosSaclim/{cod}_{a}_{v}_", headers=UA, timeout=60)
            x = {"http": r.status_code, "bytes": len(r.content), "tipo": r.headers.get("content-type", "")}
            if r.ok and r.content[:2] == b"PK":
                z = zipfile.ZipFile(io.BytesIO(r.content)); n = z.namelist()[0]
                x["archivo"] = n; x["cabecera"] = z.read(n)[:400].decode("utf-8", "replace")
            out["variables"][v] = x
        except Exception as e:
            out["variables"][v] = {"error": str(e)}
        time.sleep(0.5)
    try:
        r = requests.get("https://climatologia.meteochile.gob.cl/application/requerimiento/producto/RE1014", headers=UA, timeout=60)
        out["RE1014"] = {"http": r.status_code, "enlaces": sorted(set(re.findall(r'href="([^"]*(?:ieve|RE1014|diario)[^"]*)"', r.text)))[:40]}
    except Exception as e:
        out["RE1014"] = {"error": str(e)}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ pasada en vivo
def aerodromos(E):
    E = E[E["oaci"].notna() & (E["oaci"].astype(str).str.len() == 4)]
    return {r["codigo"]: (r["oaci"], r["nombre"], None if pd.isna(r["alt"]) else float(r["alt"])) for r in E.to_dict("records")}


def correr(E, raiz, A, subir=None, horas=26):
    ahora = pd.Timestamp.now(tz="UTC").tz_localize(None)
    AER = aerodromos(E)
    est = {"version": VERSION, "aerodromos": len(AER), "errores": []}
    try:
        R = red([v[0] for v in AER.values()], ahora - pd.Timedelta(hours=horas), ahora)
        est["red"] = len(R)
    except Exception as e:
        R = pd.DataFrame(columns=["oaci", "t", "msg"]); est["errores"].append(f"red: {e}")
    try:
        dias = sorted({(ahora - pd.Timedelta(hours=h)).date() for h in (0, HS)})
        S = saclim(list(AER), dias)
        S = S[S["t"] >= ahora - pd.Timedelta(hours=HS)]
        est["saclim"] = len(S)
    except Exception as e:
        S = None; est["errores"].append(f"saclim: {e}")
    casos, ult = revisar(AER, R, S, A)
    lim = (ahora - pd.Timedelta(minutes=35)).strftime("%Y-%m-%d %H:%M")   # «no llegó a la red / no está en SACLIM»: se espera media hora
    casos = [c for c in casos if not (c["grupo"] == "red" and c["regla"] in ("No llegó a la red", "No está en SACLIM") and c["t"] > lim)]
    ini = (ahora - pd.Timedelta(hours=HS)).strftime("%Y-%m-%d %H:%M")    # la comparación con SACLIM solo cubre sus últimas HS horas
    casos = [c for c in casos if not (c["grupo"] == "red" and c["t"] < ini)]
    # registro diario: nada se borra
    nuevos = 0
    por_dia = {}
    for c in casos: por_dia.setdefault(c["t"][:10], []).append(c)
    for d_ in {ahora.strftime("%Y-%m-%d"), ini[:10]}: por_dia.setdefault(d_, [])
    for dia, g in por_dia.items():
        f = Path(raiz) / "metar" / dia[:4] / dia[5:7] / f"{dia}.json"; f.parent.mkdir(parents=True, exist_ok=True)
        prev = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        vivos = {f"{c['oaci']}|{c['t']}|{c['tipo']}|{c['regla']}" for c in g}
        for k in [k for k, v in prev.items() if v.get("grupo") == "red" and v["t"] >= ini and k not in vivos]:
            del prev[k]
        for c in g:
            k = f"{c['oaci']}|{c['t']}|{c['tipo']}|{c['regla']}"
            if k not in prev: prev[k] = dict(c, visto=ahora.strftime("%Y-%m-%d %H:%M")); nuevos += 1
            else: prev[k].update(saclim=c["saclim"], red=c["red"], detalle=c["detalle"])
        f.write_text(json.dumps(prev, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    est["casos"], est["nuevos"] = len(casos), nuevos
    try:   # SYNOP de los aeródromos (mensajes públicos del historial de codificación), un archivo por día
        sd = {}
        for c, t, msg in SYNOP: sd.setdefault(t[:10], {}).setdefault(c, {})[t[11:]] = msg
        for dia, g in sd.items():
            f = Path(raiz) / "metar" / "synop" / dia[:4] / dia[5:7] / f"{dia}.json"; f.parent.mkdir(parents=True, exist_ok=True)
            prev = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
            for c, hs in g.items(): prev.setdefault(c, {}).update(hs)
            f.write_text(json.dumps(prev, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
        est["synop"] = len(SYNOP)
    except Exception as e:
        est["errores"].append(f"synop: {e}")
    try:
        sonda_nieve(raiz)
    except Exception as e:
        est["errores"].append(f"sonda nieve: {e}")
    sem = {}
    for c in casos:
        if c["t"] >= (ahora - pd.Timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"):
            sem[c["cod"]] = max(sem.get(c["cod"], 0), c["nivel"])
    res = dict(version=VERSION, generado=datetime.now(timezone.utc).isoformat(timespec="seconds"), fuentes=dict(red="NOAA/IEM", saclim="historial de codificación SACLIM", ema="minutario DMC"),
               aerodromos=[dict(cod=c, oaci=v[0], nombre=v[1], nivel=sem.get(c, 0), ultimo=ult.get(c)) for c, v in sorted(AER.items(), key=lambda x: x[0])],
               casos=sorted(casos, key=lambda c: c["t"], reverse=True), errores=est["errores"])
    if subir:
        est["kv"] = subir("qc/metar", json.dumps(res, ensure_ascii=False, default=str))
    (Path(raiz) / "metar").mkdir(parents=True, exist_ok=True)
    (Path(raiz) / "metar" / "estado.json").write_text(json.dumps(dict(est, generado=res["generado"]), ensure_ascii=False, indent=1), encoding="utf-8")
    return est
