import re, urllib.request, json
UA={"User-Agent":"Mozilla/5.0"}
def g(u,t=90):
    return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=t).read().decode("utf-8","replace")
B="https://idesep.senamhi.gob.pe/geoserver/ows"
h=g(B+"?service=WFS&request=GetCapabilities")
ft=re.findall(r"<FeatureType[^>]*>\s*<Name>([^<]+)</Name>\s*<Title>([^<]*)</Title>",h)
print("capas",len(ft))
sel=[(n,t) for n,t in ft if re.search(r"esta|obs|temp|tiempo|meteo|hora|calidad|dato",n+t,re.I)]
for n,t in sel: print("CAPA",n,"|",t)
for n,t in sel[:12]:
    try:
        j=json.loads(g(B+f"?service=WFS&version=2.0.0&request=GetFeature&typeNames={n}&count=2&outputFormat=application/json"))
        f=j.get("features",[]); print("== ",n,"n",j.get("totalFeatures"),"props",json.dumps(f[0]["properties"],ensure_ascii=False)[:600] if f else None)
    except Exception as e: print("ERR",n,repr(e)[:120])
