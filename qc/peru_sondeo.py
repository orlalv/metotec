"""Sondeo SENAMHI: busca la estación automática más cercana a Arica y baja sus datos.
También baja los METAR de Tacna (SPTN) desde IEM. Guarda todo en salida/peru/."""
import json, math, re, os, sys, time, urllib.request, urllib.parse
OUT = "salida/peru"; os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (metotec-qc prueba)"}
def get(url, t=60):
    r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=t)
    return r.read().decode("utf-8", "replace")
log = open(f"{OUT}/log.txt", "w")
def L(*a): print(*a); print(*a, file=log); log.flush()

BASE = "https://www.senamhi.gob.pe/mapas/mapa-estaciones-2/"
try:
    html = get(BASE, 150); open(f"{OUT}/mapa.html", "w").write(html)
    m = re.search(r"PruebaTest\s*=\s*(\[.*?\]);", html, re.S)
    est = json.loads(m.group(1)) if m else []
    L("estaciones en el mapa:", len(est))
except Exception as e:
    L("ERROR mapa", e); est = []
ari = (-18.35, -70.34)
def d(a): return 6371*math.acos(min(1, math.sin(math.radians(a[0]))*math.sin(math.radians(ari[0])) + math.cos(math.radians(a[0]))*math.cos(math.radians(ari[0]))*math.cos(math.radians(a[1]-ari[1]))))
for e in est:
    try: e["_km"] = round(d((float(e["lat"]), float(e["lon"]))), 1)
    except Exception: e["_km"] = 9e9
est.sort(key=lambda e: e["_km"])
json.dump(est[:40], open(f"{OUT}/cercanas.json", "w"), ensure_ascii=False, indent=1)
for e in est[:15]: L(e.get("_km"), e.get("nom"), e.get("cate"), e.get("estado"), e.get("cod"), e.get("cod_old"))
autos = [e for e in est if "AUTO" in str(e.get("estado", "")).upper()][:3]
for e in autos:
    for ym in ["202611", "202610", "202609"]:
        q = urllib.parse.urlencode({"estaciones": e["cod"], "CBOFiltro": ym, "t_e": e.get("ico", "M"),
             "estado": e["estado"], "cod_old": e.get("cod_old", ""), "cate_esta": e["cate"], "alt": e.get("alt", "")})
        url = BASE + "_dato_esta_tipo02.php?" + q
        try:
            t = get(url); fn = f"{OUT}/senamhi_{e['cod']}_{ym}.html"; open(fn, "w").write(t)
            L("OK", url, len(t), "filas<tr>:", t.count("<tr"))
        except Exception as ex: L("ERROR", url, ex)
        time.sleep(2)
# METAR Tacna
for st in ["SPTN"]:
    url = ("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=%s&data=all&year1=2025&month1=12&day1=1"
           "&year2=2026&month2=12&day2=3&tz=Etc/UTC&format=onlycomma&latlon=yes&missing=M&trace=T&report_type=3&report_type=4") % st
    try:
        t = get(url, 180); open(f"{OUT}/metar_{st}.csv", "w").write(t); L("METAR", st, t.count("\n"), "líneas")
    except Exception as ex: L("ERROR METAR", st, ex)
