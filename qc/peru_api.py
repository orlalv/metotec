import urllib.request, json, math, random
import numpy as np, pandas as pd
UA={"User-Agent":"Mozilla/5.0"}
B="https://idesep.senamhi.gob.pe/geoserver/ows"
def g(u,t=120): return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=t).read().decode("utf-8","replace")
def wfs(n,c=5000): return json.loads(g(B+f"?service=WFS&version=2.0.0&request=GetFeature&typeNames={n}&count={c}&outputFormat=application/json"))["features"]
for n in ["g_semap_esta_ctrl_calidad:view_semap_esta","g_dbphisis:estaciones_monitoreo","g_99_01:99_01_001_03_001_000_0000_00_00"]:
    try:
        f=wfs(n,3); print("== ",n,json.dumps(f[0]["properties"],ensure_ascii=False)[:700])
    except Exception as e: print("ERR",n,repr(e)[:150])
def km(a,b,c,d):
    p=math.pi/180; return 6371*math.acos(max(-1,min(1,math.sin(a*p)*math.sin(c*p)+math.cos(a*p)*math.cos(c*p)*math.cos((b-d)*p))))
res=[];hall=[]
for var,ws,campo in [("Tmax","g_04_05:04_05","tempmaxima"),("Tmin","g_04_04:04_04","tempminima")]:
    for k,per in [("005","1ra década nov"),("006","2da década nov"),("007","3ra década nov")]:
        try: F=wfs(f"{ws}_{k}_03_002_512_0000_00_00")
        except Exception as e: print("ERR",var,per,e); continue
        D=pd.DataFrame([f["properties"] for f in F]).dropna(subset=["anomalia","latitud","longitud"])
        D=D[D.mes.astype(str)=="11"]
        if len(D)<30: print("pocas",var,per,len(D)); continue
        la,lo,al,an=D.latitud.values,D.longitud.values,D.altitud.fillna(0).values,D.anomalia.values.astype(float)
        V=[[j for j in range(len(D)) if j!=i and km(la[i],lo[i],la[j],lo[j])<=150 and abs(al[i]-al[j])<=600] for i in range(len(D))]
        def dif(a):
            return np.array([a[i]-np.median(a[V[i]]) if len(V[i])>=3 else np.nan for i in range(len(a))])
        d=dif(an); ok=~np.isnan(d); s=1.4826*np.nanmedian(np.abs(d-np.nanmedian(d)))
        z=(d-np.nanmedian(d))/s; fl=np.where(ok&(np.abs(z)>3.5))[0]
        for i in fl: hall.append(dict(var=var,periodo=per,codigo=D.codigo.iloc[i],estacion=D.estacion.iloc[i],valor=D[campo].iloc[i],anomalia=an[i],dif_vecinas=round(d[i],2),z=round(z[i],1),vecinas=len(V[i])))
        idx=np.where(ok)[0]; rng=random.Random(42); det={}
        for sesgo in (2,3,4,6):
            hit=0
            for _ in range(500):
                i=rng.choice(list(idx)); a=an.copy(); a[i]+=sesgo
                zi=(a[i]-np.median(a[V[i]])-np.nanmedian(d))/s; hit+=abs(zi)>3.5
            det[sesgo]=round(100*hit/500,1)
        res.append(dict(var=var,periodo=per,estaciones=len(D),con_vecinas=int(ok.sum()),sigma=round(s,2),alertas_reales=len(fl),**{f"det_+{k}C":v for k,v in det.items()}))
        print("RES",res[-1],flush=True)
print("TABLA");print(pd.DataFrame(res).to_string())
print("HALLAZGOS");print(pd.DataFrame(hall).to_string() if hall else "ninguno")
