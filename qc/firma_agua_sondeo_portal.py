"""Sondeo del portal (RE3017/RE5006): envía el formulario y muestra qué devuelve (enlaces de descarga, formato)."""
import re, html, requests
B = "https://climatologia.meteochile.gob.cl"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0"
def csrf(prod):
    h = s.get(f"{B}/application/requerimiento/producto/{prod}", timeout=60).text
    return re.search(r'name="csrf"[^>]*value="([^"]+)"|value="([^"]+)"[^>]*name="csrf"', h).group(1) or ""
def mostrar(r, tag):
    ct = r.headers.get("content-type", ""); print(f"== {tag} -> {r.status_code} {ct} {len(r.content)}B url={r.url}")
    print("   CD:", r.headers.get("content-disposition"))
    if "html" in ct:
        h = r.text
        for a in sorted(set(re.findall(r'href="([^"]+)"', h))):
            a = html.unescape(a)
            if any(k in a.lower() for k in ("descarga", "csv", "zip", "minut", "re3017", "re5006", "download", "archivo", "datos")):
                print("   A", a)
        for f in re.findall(r"<form[^>]*>", h): print("   FORM", html.unescape(f))
        for i in re.findall(r"<(?:input|select|option)[^>]*>", h)[:60]: print("   IN", html.unescape(i)[:160])
        m = re.search(r"<main.*?</main>|<div class=\"container.*", h, re.S)
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)); i = txt.find("Estaci"); print("   TXT", txt[-2500:])
    else:
        print("   HEAD", r.content[:800])
c = csrf("RE3017")
r = s.post(f"{B}/application/requerimiento/procesaFormularioEstacion/RE3017", data={"codigo": "330020", "csrf": c, "send": "Generar"}, timeout=180)
mostrar(r, "RE3017 330020")
c = csrf("RE5006")
for f in ("10-07-2025", "2025-07-10", "10/07/2025"):
    r = s.post(f"{B}/application/requerimiento/procesaFormularioEstacionFecha/RE5006", data={"codigo": "330020", "fecha": f, "csrf": c, "send": "Generar"}, timeout=180)
    mostrar(r, "RE5006 " + f)
    if "html" not in r.headers.get("content-type", ""): break
