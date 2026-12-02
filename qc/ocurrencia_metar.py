"""Ocurrencia y coherencia del fenómeno en el METAR/SPECI (2016–2025). Complementa a qc/ocurrencia.py (SYNOP).

1. SINTAXIS del grupo de tiempo presente del METAR (OMM n.º 306, código FM 15 / Anexo 3 OACI):
   intensidad solo con precipitación (o DS/SS/FC), MI/BC/PR solo con FG, DR/BL solo con DU/SA/SN, FZ solo con FG/DZ/RA,
   SH solo con RA/SN/GS/GR/PL, VC solo con FG/PO/FC/DS/SS/TS/SH/BLDU/BLSA/BLSN/VA, sin grupos repetidos.
2. OCURRENCIA en el METAR, igual que en el SYNOP: «nunca visto» / «raro en el mes» con validación cruzada por año.
3. SYNOP contra METAR a la misma hora: niebla, precipitación (sí/no y tipo) y tormenta deben coincidir.
Entrada: datos/ww/{cod}/{año}_metar.csv.gz y {año}.csv.gz. Salida: datos/ocurrencia/metar_*.csv y sinop_vs_metar*.csv."""
import argparse, json, re
from pathlib import Path
import pandas as pd
from ocurrencia import leer as leer_synop, C as CAT_WW, MESES

PRECIP = {"DZ", "RA", "SN", "SG", "IC", "PL", "GR", "GS", "UP"}
OBSC = {"BR", "FG", "FU", "VA", "DU", "SA", "HZ", "PY"}
OTROS = {"PO", "SQ", "FC", "SS", "DS"}
DESC = {"MI", "BC", "PR", "DR", "BL", "SH", "TS", "FZ"}
RX = re.compile(r"^(?P<int>[+-]|VC)?(?P<desc>MI|BC|PR|DR|BL|SH|TS|FZ)?(?P<fen>(?:DZ|RA|SN|SG|IC|PL|GR|GS|UP|BR|FG|FU|VA|DU|SA|HZ|PY|PO|SQ|FC|SS|DS)*)$")


def validar(g):
    """Devuelve el motivo si el grupo wx del METAR no es válido; None si está bien."""
    m = RX.match(g)
    if not m or (not m["desc"] and not m["fen"]):
        return "grupo desconocido"
    i, d = m["int"], m["desc"]
    f = re.findall(r"..", m["fen"])
    if len(set(f)) < len(f):
        return "fenómeno repetido dentro del grupo"
    pr = [x for x in f if x in PRECIP]
    if len(f) > 1 and [x for x in f if x not in PRECIP]:
        return "mezcla de precipitación con otro fenómeno en un mismo grupo"
    if i in ("+", "-") and not pr and not (set(f) & {"DS", "SS", "FC"}) and not (d == "TS" and not f):
        return f"intensidad «{i}» sin precipitación"
    if i in ("+", "-") and d == "TS" and not f:
        return "intensidad con TS sin precipitación"
    if d in ("MI", "BC", "PR") and f != ["FG"]:
        return f"{d} solo se usa con FG"
    if d in ("DR", "BL") and (len(f) != 1 or f[0] not in {"DU", "SA", "SN"}):
        return f"{d} solo se usa con DU, SA o SN"
    if d == "FZ" and (not f or set(f) - {"FG", "DZ", "RA", "UP"}):
        return "FZ solo se usa con FG, DZ o RA"
    if d == "SH" and f and set(f) - {"RA", "SN", "GS", "GR", "PL", "UP"}:
        return "SH solo con RA, SN, GS, GR o PL"
    if i == "VC" and not ((d in (None, "SH", "TS", "BL") and (not f or set(f) <= {"FG", "PO", "FC", "DS", "SS", "VA", "DU", "SA", "SN"}))):
        return "VC con un fenómeno que no admite «en las cercanías»"
    if d in ("MI", "BC", "PR") and i in ("+", "-"):
        return "intensidad con MI/BC/PR"
    return None


def categorias(wx, T=None):
    """Categorías (las mismas del ww) presentes en el campo wx del METAR."""
    cs = set()
    for g in str(wx).split():
        m = RX.match(g)
        if not m:
            continue
        i, d = m["int"], m["desc"]; f = set(re.findall(r"..", m["fen"]))
        if i == "VC":
            cs.add("tormenta" if d == "TS" else "precipitación a la vista" if d == "SH" else "niebla en bancos o baja" if "FG" in f else "polvo o arena levantados / remolinos")
            continue
        if d == "TS":
            cs.add("tormenta")
        if f & {"GR", "GS"}:
            cs.add("granizo")
        if f & {"SN", "SG", "IC", "PL"}:
            cs.add("ventisca / nieve levantada" if d in ("BL", "DR") else "nieve o aguanieve")
        if "FG" in f:
            cs.add("niebla en bancos o baja" if d in ("MI", "BC", "PR") else "niebla")
        if "BR" in f:
            cs.add("neblina")
        if f & {"HZ", "FU", "VA"}:
            cs.add("humo o polvo en suspensión")
        if f & {"DU", "SA", "PO", "DS", "SS"}:
            cs.add("polvo o arena levantados / remolinos")
        if f & {"SQ", "FC"}:
            cs.add("tromba / turbonada")
        if f & {"RA", "DZ", "UP"} or (d == "SH" and not f):
            if d == "SH":
                cs.add("chubasco")
            elif "RA" in f:
                cs.add("lluvia")
            else:
                cs.add("llovizna")
        if d == "FZ" and f & {"DZ", "RA"}:
            cs.add("engelante")
    return cs


def leer_metar(raiz):
    fr = []
    for f in sorted(Path(raiz, "ww").glob("*/*_metar.csv.gz")):
        try:
            d = pd.read_csv(f, dtype={"wx": str, "re": str})
        except Exception:
            continue
        if len(d):
            d["codigo"] = f.parent.name; fr.append(d)
    M = pd.concat(fr, ignore_index=True)
    M["hora"] = pd.to_datetime(M["hora"], errors="coerce")
    M = M.dropna(subset=["hora"]).drop_duplicates(["codigo", "hora", "tipo"], keep="last")
    M["wx"] = M["wx"].fillna("").str.strip()
    for v in ("T", "Td", "vis"):
        M[v] = pd.to_numeric(M[v], errors="coerce")
    M["anio"], M["mes"] = M["hora"].dt.year, M["hora"].dt.month
    return M


def ocurrencia(E, tot, nom, fuente):
    """E: una fila por (observación, categoría). tot: observaciones por (codigo, anio, mes)."""
    T = tot.to_dict()
    tot_cm = tot.groupby(level=[0, 2]).sum().to_dict()
    anios = tot.reset_index().groupby("codigo")["anio"].unique().to_dict()
    fen = E.groupby(["codigo", "anio", "mes", "cat"]).size()
    f_cc = E.groupby(["codigo", "cat"]).size().to_dict(); f_cac = E.groupby(["codigo", "anio", "cat"]).size().to_dict()
    f_cmc = E.groupby(["codigo", "mes", "cat"]).size().to_dict()
    out = []
    for (cod, anio, mes, cat), k in fen.items():
        if len(set(anios.get(cod, [])) - {anio}) < 5:
            continue
        en_otros = f_cc[(cod, cat)] - f_cac[(cod, anio, cat)]
        n_om = tot_cm.get((cod, mes), 0) - T.get((cod, anio, mes), 0); k_om = f_cmc[(cod, mes, cat)] - k
        grado = "nunca visto" if en_otros == 0 else "raro en el mes" if n_om and k_om <= 2 and k_om / n_om < 0.001 else None
        if not grado:
            continue
        o = E[(E.codigo == cod) & (E.anio == anio) & (E.mes == mes) & (E.cat == cat)].sort_values("hora").iloc[0]
        out.append(dict(fuente=fuente, codigo=cod, nombre=nom.get(cod), anio=anio, mes=MESES[mes - 1], fenomeno=cat, grado=grado, veces=int(k),
                        primera=str(o.hora), codigo_informado=o.get("wx", o.get("ww")), en_otros_anios_total=int(en_otros), en_otros_anios_ese_mes=int(k_om)))
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--datos", default="datos"); ap.add_argument("--salida", default="datos/ocurrencia")
    ap.add_argument("--estaciones", default="datos/estaciones.json")
    a = ap.parse_args()
    try:
        nom = {str(e["codigo"]): e.get("nombre") for e in json.loads(Path(a.estaciones).read_text())}
    except Exception:
        nom = {}
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    M = leer_metar(a.datos)
    print("METAR/SPECI", len(M), "estaciones", M.codigo.nunique(), "con fenómeno", (M.wx != "").sum())
    # 1. sintaxis
    err = []
    for r in M[M.wx != ""].itertuples():
        gs = r.wx.split()
        if len(set(gs)) < len(gs):
            err.append((r.codigo, r.hora, r.tipo, r.wx, "grupo repetido"))
        for g in dict.fromkeys(gs):
            mot = validar(g)
            if mot:
                err.append((r.codigo, r.hora, r.tipo, r.wx, f"{g}: {mot}"))
        if any(g.startswith("FZFG") for g in gs) and r.T > 3:
            err.append((r.codigo, r.hora, r.tipo, r.wx, f"FZFG con T {r.T:g} °C"))
        if "FG" in re.findall(r"(?<![A-Z])(?:[+-])?FG", r.wx) and r.vis >= 1000 and not re.search(r"(MI|BC|PR|VC)FG", r.wx):
            err.append((r.codigo, r.hora, r.tipo, r.wx, f"FG con visibilidad {r.vis:g} m (debe ser < 1000 m)"))
        if re.search(r"(?<![A-Z])BR", r.wx) and pd.notna(r.vis) and (r.vis < 1000 or r.vis > 5000):
            err.append((r.codigo, r.hora, r.tipo, r.wx, f"BR con visibilidad {r.vis:g} m (debe ser 1000–5000 m)"))
    S = pd.DataFrame(err, columns=["codigo", "hora", "tipo", "wx", "motivo"]); S["nombre"] = S.codigo.map(nom)
    S.to_csv(out / "metar_sintaxis.csv", index=False)
    print("\nSINTAXIS: grupos inválidos", len(S)); print(S.motivo.str.replace(r"^[^:]*: ", "", regex=True).str.replace(r"\d+(\.\d+)?", "N", regex=True).value_counts().head(15).to_string())
    # 2. ocurrencia en el METAR
    M["cats"] = M.apply(lambda r: sorted(categorias(r.wx)), axis=1)
    E = M[["codigo", "hora", "anio", "mes", "wx", "cats"]].explode("cats").dropna(subset=["cats"]).rename(columns={"cats": "cat"})
    tot = M.groupby(["codigo", "anio", "mes"]).size()
    K = ocurrencia(E, tot, nom, "METAR")
    K.to_csv(out / "metar_casos.csv", index=False)
    print("\nOCURRENCIA METAR:", (K.grado == "nunca visto").sum() if len(K) else 0, "nunca visto,", (K.grado == "raro en el mes").sum() if len(K) else 0, "raros")
    if len(K):
        print(K[K.grado == "nunca visto"].head(40).to_string(index=False))
    # 3. SYNOP contra METAR a la misma hora
    D = leer_synop(a.datos)
    Mh = M[M.tipo == "METAR"].drop_duplicates(["codigo", "hora"], keep="last").set_index(["codigo", "hora"])
    X = D.join(Mh[["wx", "vis", "cats"]], on=["codigo", "hora"], how="inner")
    X = X[X.ww.notna() | (X.wx != "")]
    def grupo(cats):
        c = set(cats or [])
        pr = c & {"llovizna", "lluvia", "chubasco", "nieve o aguanieve", "granizo", "engelante"}
        return dict(niebla="niebla" in c, precip=bool(pr), tipo=sorted(pr), tormenta="tormenta" in c)
    inc = []
    for r in X.itertuples():
        ww = int(r.ww) if pd.notna(r.ww) else None
        cs = CAT_WW.get(ww) if ww is not None else None
        s = grupo([cs] if cs else []); m = grupo(r.cats)
        if ww is not None and 20 <= ww <= 29:   # fenómeno de la hora anterior: no se compara
            continue
        mot = []
        if s["niebla"] and not m["niebla"] and ww not in (40, 41):
            mot.append("niebla en SYNOP y no en METAR")
        if m["niebla"] and not s["niebla"] and ww not in (11, 12, 28):
            mot.append("niebla en METAR y no en SYNOP")
        if s["precip"] != m["precip"]:
            mot.append("precipitación en " + ("SYNOP" if s["precip"] else "METAR") + " y no en " + ("METAR" if s["precip"] else "SYNOP"))
        elif s["precip"] and s["tipo"] != m["tipo"]:
            mot.append(f"tipo distinto: SYNOP {'/'.join(s['tipo'])} · METAR {'/'.join(m['tipo'])}")
        if s["tormenta"] != m["tormenta"]:
            mot.append("tormenta solo en " + ("SYNOP" if s["tormenta"] else "METAR"))
        for x in mot:
            inc.append(dict(codigo=r.codigo, nombre=nom.get(r.codigo), hora=r.hora, ww=ww, wx=r.wx, vis_metar=r.vis, VV_synop=r.VV, motivo=x))
    I = pd.DataFrame(inc); I.to_csv(out / "sinop_vs_metar.csv", index=False)
    n = len(X)
    R = I.groupby("motivo").size().rename("casos").to_frame() if len(I) else pd.DataFrame()
    if len(R):
        R["por_1000_horas_comparadas"] = (1000 * R.casos / n).round(2); R.to_csv(out / "sinop_vs_metar_resumen.csv")
    P = (I.groupby(["codigo", "nombre"]).size().rename("incoherencias").to_frame().join(X.groupby("codigo").size().rename("horas"), on="codigo")) if len(I) else pd.DataFrame()
    if len(P):
        P["por_1000_horas"] = (1000 * P.incoherencias / P.horas).round(1); P.sort_values("por_1000_horas", ascending=False).to_csv(out / "sinop_vs_metar_por_estacion.csv")
    print(f"\nSYNOP vs METAR: {n} horas comparadas, {len(I)} incoherencias"); print(R.sort_values("casos", ascending=False).head(15).to_string() if len(R) else "")
    print(P.sort_values("por_1000_horas", ascending=False).head(12).to_string() if len(P) else "")
    res = json.loads((out / "resumen.json").read_text()) if (out / "resumen.json").exists() else {}
    res.update(metar_obs=int(len(M)), metar_estaciones=int(M.codigo.nunique()), metar_sintaxis=int(len(S)),
               metar_nunca_visto=int((K.grado == "nunca visto").sum()) if len(K) else 0, metar_raro=int((K.grado == "raro en el mes").sum()) if len(K) else 0,
               synop_metar_horas=int(n), synop_metar_incoherencias=int(len(I)))
    (out / "resumen.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
