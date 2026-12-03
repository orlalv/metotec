import re, urllib.request
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
def g(u):
    try:
        b=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=40).read().decode("utf-8","replace"); print("OK",u,len(b)); return b
    except Exception as e: print("FALLA",u,repr(e)[:150]); return ""
h=g("https://observatorio.senamhi.gob.pe/investigadores/interoperabilidad/servicios-espaciales")
for u in sorted(set(re.findall(r"https?://[^\s\"'<>)]+",h)))[:80]: print("URL",u)
for p in sorted(set(re.findall(r"/[a-z0-9\-]+(?:/[a-z0-9\-{}]+)+",h)))[:80]: print("RUTA",p)
for u in ["https://observatorio.senamhi.gob.pe/","https://observatorio.senamhi.gob.pe/api/docs","https://observatorio.senamhi.gob.pe/investigadores/interoperabilidad/api","https://idesep.senamhi.gob.pe/geoserver/ows?service=WFS&request=GetCapabilities"]:
    b=g(u)
    for x in sorted(set(re.findall(r"https?://[^\s\"'<>)]+",b)))[:40]: print("  ->",x)
