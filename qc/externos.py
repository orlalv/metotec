"""Prueba internacional de los controles METOTEC con datos abiertos (NO toca nada en vivo).
Suiza (MeteoSwiss OGD, 10 min) y Alemania (DWD, 10 min): ~8 estaciones cercanas, 2 años.
Brasil (INMET, horario): 1 estación + 2 vecinas, 5 años.
Pasos: descargar → formato METOTEC → (a) EXACTO tipo B nivel 2–3 con prueba_simulada_v2 (CH, DE)
(b) climatología propia (p1–p99 por mes y hora con los años previos, aplicada al último año)
(c) alertas en ventanas reales = posibles errores reales de su red."""
import argparse, io, json, math, re, sys, time, zipfile, urllib.request
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
UA = {"User-Agent": "Mozilla/5.0 (metotec-qc prueba internacional)"}
KT = 1.943844


def get(url, t=180):
    for i in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=t).read()
        except Exception as e:
            err = e; time.sleep(5)
    raise err


def km(a, b, c, d):
    p = math.pi / 180
    return 6371 * math.acos(max(-1, min(1, math.sin(a * p) * math.sin(c * p) + math.cos(a * p) * math.cos(c * p) * math.cos((b - d) * p))))


def suiza(n=8, centro=(46.81, 6.94), desde="2024-12-01"):
    B = "https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/"
    M = pd.read_csv(io.BytesIO(get(B + "ogd-smn_meta_stations.csv")), sep=";", encoding="cp1252")
    M["km"] = [km(centro[0], centro[1], a, b) for a, b in zip(M.station_coordinates_wgs84_lat, M.station_coordinates_wgs84_lon)]
    out, meta = [], []
    for _, r in M.sort_values("km").iterrows():
        if len(meta) >= n:
            break
        ab = r.station_abbr.lower(); fr = []
        for suf in ("historical_2020-2029", "recent"):
            try:
                fr.append(pd.read_csv(io.BytesIO(get(f"{B}{ab}/ogd-smn_{ab}_t_{suf}.csv")), sep=";", encoding="cp1252"))
            except Exception as e:
                print("CH sin", ab, suf, e)
        if not fr:
            continue
        D = pd.concat(fr); D["momento"] = pd.to_datetime(D.reference_timestamp, format="%d.%m.%Y %H:%M")
        if "tre200s0" not in D or D.tre200s0.notna().mean() < 0.5:
            continue
        D = D[D.momento >= desde]
        o = pd.DataFrame({"codigo": "CH-" + r.station_abbr, "momento": D.momento, "T": D.get("tre200s0"), "Td": D.get("tde200s0"), "HR": D.get("ure200s0"),
                          "P_est": D.get("prestas0"), "ff10": D.get("fkl010z0") * KT if "fkl010z0" in D else np.nan, "dd10": D.get("dkl010z0")})
        out.append(o); meta.append(dict(codigo="CH-" + r.station_abbr, nombre=r.station_name, lat=r.station_coordinates_wgs84_lat, lon=r.station_coordinates_wgs84_lon, alt=float(r.station_height_masl)))
        print("CH", r.station_abbr, r.station_name, len(o), flush=True)
    return pd.concat(out), meta


def dwd_zip(url):
    z = zipfile.ZipFile(io.BytesIO(get(url)))
    f = [x for x in z.namelist() if x.startswith("produkt")][0]
    D = pd.read_csv(z.open(f), sep=";", na_values=[-999, "-999"], skipinitialspace=True); D.columns = [c.strip() for c in D.columns]
    D["momento"] = pd.to_datetime(D.MESS_DATUM.astype(str), format="%Y%m%d%H%M"); return D


def alemania(n=8, centro=(48.14, 11.58), desde="2024-12-01"):
    B = "https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/10_minutes/"
    txt = get(B + "air_temperature/recent/zehn_min_tu_Beschreibung_Stationen.txt").decode("latin-1").splitlines()
    S = []
    for l in txt[2:]:
        p = l.split()
        if len(p) > 6 and p[0].isdigit():
            S.append(dict(id=int(p[0]), hasta=p[2], alt=float(p[3]), lat=float(p[4]), lon=float(p[5]), nombre=" ".join(p[6:-2])))
    S = pd.DataFrame(S); S = S[S.hasta >= "20261101"]; S["km"] = [km(centro[0], centro[1], a, b) for a, b in zip(S.lat, S.lon)]
    lst = {}
    for prod in ("air_temperature", "wind"):
        h = get(B + prod + "/historical/").decode("latin-1"); lst[prod] = re.findall(r'href="(10minutenwerte_[^"]+_hist\.zip)"', h)
    out, meta = [], []
    for _, r in S.sort_values("km").iterrows():
        if len(meta) >= n:
            break
        sid = f"{r.id:05d}"; fr = {}
        try:
            for prod, tag in (("air_temperature", "TU"), ("wind", "wind")):
                parts = [dwd_zip(f"{B}{prod}/recent/10minutenwerte_{tag}_{sid}_akt.zip")]
                for f in lst[prod]:
                    m = re.match(rf"10minutenwerte_{tag}_{sid}_(\d{{8}})_(\d{{8}})_hist\.zip", f, re.I)
                    if m and m.group(2) >= desde.replace("-", ""):
                        parts.append(dwd_zip(B + prod + "/historical/" + f))
                fr[prod] = pd.concat(parts).drop_duplicates("momento")
        except Exception as e:
            print("DE sin", sid, e); continue
        T, W = fr["air_temperature"], fr["wind"]
        D = T.merge(W[["momento", "FF_10", "DD_10"]], on="momento", how="left"); D = D[D.momento >= desde]
        o = pd.DataFrame({"codigo": "DE-" + sid, "momento": D.momento, "T": D.TT_10, "Td": D.TD_10, "HR": D.RF_10, "P_est": D.PP_10, "ff10": D.FF_10 * KT, "dd10": D.DD_10})
        out.append(o); meta.append(dict(codigo="DE-" + sid, nombre=r.nombre, lat=r.lat, lon=r.lon, alt=r.alt)); print("DE", sid, r.nombre, len(o), flush=True)
    return pd.concat(out), meta


def brasil(base="A001", n_vec=2, anios=range(2021, 2026)):
    out, meta, sel = [], {}, None
    for y in anios:
        try:
            z = zipfile.ZipFile(io.BytesIO(get(f"https://portal.inmet.gov.br/uploads/dadoshistoricos/{y}.zip", 600)))
        except Exception as e:
            print("BR sin", y, e); continue
        hdr = {}
        for f in z.namelist():
            if not f.upper().endswith(".CSV"):
                continue
            h = z.open(f).read(800).decode("latin-1").splitlines()
            d = {l.split(";")[0].strip(":").upper(): l.split(";")[1] for l in h[:8] if ";" in l}
            try:
                hdr[f] = dict(cod=d.get("CODIGO (WMO)") or d.get("CÓDIGO (WMO)"), lat=float(d["LATITUDE"].replace(",", ".")), lon=float(d["LONGITUDE"].replace(",", ".")),
                              alt=float(d.get("ALTITUDE", "0").replace(",", ".")), nombre=d.get("ESTACAO") or d.get("ESTAÇÃO"))
            except Exception:
                pass
        if sel is None:
            b = [v for v in hdr.values() if v["cod"] == base][0]
            sel = sorted(hdr.values(), key=lambda v: km(b["lat"], b["lon"], v["lat"], v["lon"]))[:1 + n_vec]; sel = [s["cod"] for s in sel]
        for f, v in hdr.items():
            if v["cod"] not in sel:
                continue
            D = pd.read_csv(z.open(f), sep=";", skiprows=8, encoding="latin-1", decimal=",", na_values=["-9999", -9999])
            c = {k: [x for x in D.columns if k in x.upper()] for k in ("DATA", "HORA", "BULBO SECO", "PONTO DE ORVALHO", "UMIDADE RELATIVA DO AR, HORARIA", "ESTACAO, HORARIA", "VELOCIDADE HORARIA", "DIRE")}
            hh = D[c["HORA"][0]].astype(str).str.replace(" UTC", "").str.replace(":", "").str.zfill(4)
            mom = pd.to_datetime(D[c["DATA"][0]].astype(str).str.replace("/", "-") + " " + hh.str[:2] + ":00", errors="coerce")
            o = pd.DataFrame({"codigo": "BR-" + v["cod"], "momento": mom, "T": D[c["BULBO SECO"][0]], "Td": D[c["PONTO DE ORVALHO"][0]], "HR": D[c["UMIDADE RELATIVA DO AR, HORARIA"][0]],
                              "P_est": D[c["ESTACAO, HORARIA"][0]] if c["ESTACAO, HORARIA"] else np.nan, "ff10": D[c["VELOCIDADE HORARIA"][0]] * KT if c["VELOCIDADE HORARIA"] else np.nan})
            out.append(o); meta["BR-" + v["cod"]] = dict(codigo="BR-" + v["cod"], nombre=v["nombre"], lat=v["lat"], lon=v["lon"], alt=v["alt"])
        print("BR", y, sel, flush=True)
    return pd.concat(out).dropna(subset=["momento"]), list(meta.values())


def senamhi_sondeo():
    """Intento rápido SENAMHI (puede bloquear IPs de nube); solo registra qué responde."""
    for u in ["https://www.senamhi.gob.pe/mapas/mapa-estaciones-2/", "https://www.senamhi.gob.pe/site/descarga-datos/",
              "https://www.senamhi.gob.pe/?p=estaciones", "https://www.datosabiertos.gob.pe/search/field_topic/medio-ambiente?query=senamhi"]:
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36", "Accept-Language": "es-PE,es"}), timeout=40).read()
            print("SENAMHI OK", u, len(b), flush=True)
        except Exception as e:
            print("SENAMHI FALLA", u, repr(e)[:160], flush=True)


def peru(n=4, centro=(-18.05, -70.27), anios=(2024, 2025, 2026)):
    """NOAA ISD (global-hourly): estaciones peruanas más cercanas a Tacna/Arica."""
    senamhi_sondeo()
    H = pd.read_csv(io.BytesIO(get("https://www.ncei.noaa.gov/pub/data/noaa/isd-history.csv")), dtype=str)
    H = H[(H.CTRY == "PE")].dropna(subset=["LAT", "LON"])
    H["LAT"] = H.LAT.astype(float); H["LON"] = H.LON.astype(float); print("PE en ISD", len(H), H.END.max(), flush=True); H = H[H.END >= "20240601"]
    H["km"] = [km(centro[0], centro[1], a, b) for a, b in zip(H.LAT, H.LON)]
    H = H.sort_values("km").head(n).copy(); print(H[["USAF", "WBAN", "STATION NAME", "km"]].to_string(), flush=True)
    out, meta = [], []
    for _, r in H.iterrows():
        sid = r.USAF + r.WBAN; cod = "PE-" + r.USAF
        for y in anios:
            D = None
            for u in (f"https://www.ncei.noaa.gov/data/global-hourly/access/{y}/{sid}.csv",):
                try:
                    b = get(u, 300); print("ISD", u, len(b), b[:150], flush=True)
                    D = pd.read_csv(io.BytesIO(b), dtype=str, low_memory=False)
                except Exception as e:
                    print("ISD sin", u, e, flush=True)
            if D is None:
                for u in (f"https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/by-year/{y}/psv/GHCNh_PEM000{r.USAF[:5]}_{y}.psv",):
                    try:
                        b = get(u, 300); print("GHCNh", u, len(b), b[:300], flush=True)
                        G = pd.read_csv(io.BytesIO(b), sep="|", dtype=str, low_memory=False)
                        D = pd.DataFrame({"DATE": G["DATE"], "TMP": G["temperature"].astype(str) , "DEW": G["dew_point_temperature"].astype(str), "SLP": G.get("sea_level_pressure", pd.Series(dtype=str)).astype(str), "GH": 1})
                    except Exception as e:
                        print("GHCNh sin", u, e, flush=True)
            if D is None:
                continue
            def num(col, esc=10.0, falt=("+9999", "99999")):
                if col not in D: return np.nan
                v = D[col].str.split(",").str[0]
                return pd.to_numeric(v.where(~v.isin(falt)), errors="coerce") / esc
            if "GH" in D:
                T = pd.to_numeric(D.TMP, errors="coerce"); Td = pd.to_numeric(D.DEW, errors="coerce"); P = pd.to_numeric(D.SLP, errors="coerce")
            else:
                T = num("TMP"); Td = num("DEW"); P = num("SLP")
            ff = pd.to_numeric(D["WND"].str.split(",").str[3], errors="coerce") if "WND" in D else np.nan
            if isinstance(ff, pd.Series): ff = ff.where(ff != 9999) / 10 * KT
            o = pd.DataFrame({"codigo": cod, "momento": pd.to_datetime(D.DATE, errors="coerce").dt.floor("h"), "T": T, "Td": Td, "P_mar": P, "ff10": ff})
            o["HR"] = 100 * np.exp(17.625 * o.Td / (243.04 + o.Td)) / np.exp(17.625 * o["T"] / (243.04 + o["T"]))
            o["P_est"] = np.nan
            out.append(o.dropna(subset=["momento"]).drop_duplicates(["codigo", "momento"]))
        meta.append(dict(codigo=cod, nombre=str(r["STATION NAME"]).title(), lat=r.LAT, lon=r.LON, alt=float(r["ELEV(M)"] or 0)))
        print("PE", cod, r["STATION NAME"], flush=True)
    D = pd.concat(out)
    D = D.set_index("momento").groupby("codigo").resample("1h").first().drop(columns="codigo", errors="ignore").reset_index()
    return D, meta


def climatologia(D, sal, pais):
    """p1–p99 por estación, mes y hora con los años previos; cuenta horas fuera en el último año."""
    H = D[D.momento.dt.minute == 0].copy(); H["mes"] = H.momento.dt.month; H["hora"] = H.momento.dt.hour
    fin = H.momento.max(); corte = fin - pd.Timedelta(days=365)
    A, B = H[H.momento < corte], H[H.momento >= corte]
    filas, top = [], []
    for v in ("T", "Td", "HR", "P_est"):
        q = A.groupby(["codigo", "mes", "hora"])[v].quantile([0.01, 0.99]).unstack()
        q.columns = ["p01", "p99"]; X = B.join(q, on=["codigo", "mes", "hora"]).dropna(subset=[v, "p01"])
        f = (X[v] < X.p01) | (X[v] > X.p99)
        filas.append(dict(pais=pais, var=v, horas=len(X), fuera=int(f.sum()), pct=round(100 * f.mean(), 2) if len(X) else None))
        Y = X[f].copy(); Y["exceso"] = np.where(Y[v] > Y.p99, Y[v] - Y.p99, Y.p01 - Y[v]); Y["var"] = v
        top.append(Y.sort_values("exceso", ascending=False).head(15)[["codigo", "momento", "var", v, "p01", "p99", "exceso"]].rename(columns={v: "valor"}))
    pd.DataFrame(filas).to_csv(sal / f"{pais}_climatologia.csv", index=False); pd.concat(top).to_csv(sal / f"{pais}_climatologia_top.csv", index=False)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--pais", required=True); ap.add_argument("--n", type=int, default=1000); ap.add_argument("--salida", default="salida/internacional")
    a = ap.parse_args(); sal = Path(a.salida); sal.mkdir(parents=True, exist_ok=True)
    D, meta = {"CH": suiza, "DE": alemania, "BR": brasil, "PE": peru}[a.pais]()
    D = D.drop_duplicates(["codigo", "momento"]).sort_values(["codigo", "momento"])
    for c in ("P_mar", "P_std", "Rad", "fx10", "dd2", "ff2", "rr1m", "rr6", "rr24", "Tn12", "Tx12"):     # las pruebas esperan todas las columnas de una EMA chilena
        if c not in D:
            D[c] = np.nan
    D.to_parquet(sal / f"{a.pais}_datos.parquet")
    (sal / f"{a.pais}_estaciones.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    print(a.pais, "filas", len(D), "estaciones", D.codigo.nunique(), D.momento.min(), D.momento.max(), flush=True)
    climatologia(D, sal, a.pais)
    if a.pais in ("CH", "DE", "PE"):            # EXACTO tipo B con las mismas pruebas del nivel 2–3 de la red DMC
        import prueba_simulada_v2 as V
        d = sal / f"{a.pais}_dir"; d.mkdir(exist_ok=True); (d / "estaciones.json").write_text(json.dumps(meta))
        V.cargar = lambda raiz, d0, d1: D
        ns = argparse.Namespace(datos=str(d), dias=("2024-01-01:2026-12-01" if a.pais == "PE" else "2024-12-01:2026-12-01"), n=a.n, n_sanas=1000, n_sint=50, parte=0, partes=1, solo="", sin_fa=False, unir=None, salida=str(sal / f"{a.pais}_exacto"))
        V.parte(ns)


if __name__ == "__main__":
    main()
