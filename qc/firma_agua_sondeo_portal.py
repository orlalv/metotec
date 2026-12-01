"""Sondeo: rutas /application/datos/ del portal para minutarios EMA (como getDatosSaclim)."""
import re, html, requests, io, zipfile
B = "https://climatologia.meteochile.gob.cl"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0"
for p in ["/application/historico/datosHistoricosEma/330020", "/application/diario/datosDiariosEstacionAutomatica/330020/2025/07/10"]:
    h = s.get(B + p, timeout=60).text
    print("==", p)
    for a in sorted(set(re.findall(r"""(?:href|src|action|url)\s*[=:]\s*["']([^"']+)""", h))):
        a = html.unescape(a)
        if "datos" in a.lower() and "producto" not in a: print("  L", a)
    for m in sorted(set(re.findall(r"/application/datos/[A-Za-z]+[^\"'<> ]*", h))): print("  D", html.unescape(m))
    i = h.find("descargaDatos"); print("  FRAG", re.sub(r"\s+", " ", html.unescape(h[i-200:i+3000])) if i > 0 else "-")
def prueba(u):
    try:
        q = s.get(B + u, timeout=120)
    except Exception as e:
        print("ERR", u, e); return
    tipo = q.headers.get("content-type", ""); print(f"-- {u} -> {q.status_code} {tipo} {len(q.content)}B")
    if q.content[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(q.content))
        for n in z.namelist()[:3]:
            t = z.read(n).decode("utf-8", "replace").splitlines(); print("   ZIP", n, len(t), "líneas"); print("   ", t[:4])
    elif "html" not in tipo: print("   ", q.content[:300])
for v in ("AguaCaida", "Agua6Horas", "AguaCaidaDelMinuto", "Precipitacion", "Temperatura"):
    prueba(f"/application/datos/getDatosSaclim/330020_2025_{v}_")
for f in ("getDatosEma", "getDatosMinutarios", "getDatosEmaMinutarios", "getDatosMinutariosEma", "getDatosHistoricosEma", "getDatosEmaMensual"):
    for suf in ("/330020_2025_07_", "/330020_2025_AguaCaida_", "/330020_2025_"):
        prueba(f"/application/datos/{f}{suf}")
