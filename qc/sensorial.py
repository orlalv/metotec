"""Control de las observaciones de las estaciones con observador (servicio getRecientesSaclim).

Tres niveles:
  sistema      las reglas de control del sistema de ingreso (reglas_sistema.json), evaluadas sobre lo grabado
  codificacion reglas de codificación (OMM / manual) que el sistema no exige
  evolucion    coherencia con las horas anteriores (W1W2, RRR6, tendencia, niebla, nubosidad, precipitación)
  sensor       lo anotado frente a la estación automática del mismo lugar

No se guarda ni se muestra el identificador del observador.
"""
import math
import json, math, re
from pathlib import Path
import numpy as np
import pandas as pd

AQUI = Path(__file__).parent
REGLAS = json.loads((AQUI / "reglas_sistema.json").read_text(encoding="utf-8"))
SD = "SD"     # valor ingresado como "Sin Dato"


# ======================================================================= lectura
def _num(v):
    if v is None or v == "":
        return None
    try:
        x = float(v)
        return int(x) if x.is_integer() else x
    except (TypeError, ValueError):
        return v


def leer(js):
    """Devuelve {momento (Timestamp): {Elemento: {componente: valor | 'SD'}}} solo con lo que el observador ingresó."""
    nombres = {k: v.get("elementoNombreCorto") for k, v in (js.get("datosElementos") or {}).items()}
    obs = {}
    for bloque in js.get("datos") or []:
        for t, h in (bloque or {}).items():
            d = (h or {}).get("datos") or {}
            o = {}
            for eid, lineas in d.items():
                el = nombres.get(eid)
                if not el:
                    continue
                for comps in (lineas or {}).values():
                    for cn, c in (comps or {}).items():
                        if c.get("SinDato") is None:          # elemento no aplicable a esta hora
                            continue
                        o.setdefault(el, {})[cn] = SD if c.get("SinDato") else _num(c.get("valor"))
                        if c.get("RevisadoQA"):
                            o.setdefault("_qa", set()).add(el)
            if o:
                obs[pd.Timestamp(t)] = o
    return dict(sorted(obs.items()))


def v(o, el, comp=None):
    """Valor numérico o None (Sin Dato o no ingresado)."""
    x = (o.get(el) or {}).get(comp or el)
    return None if x == SD or isinstance(x, str) else x


def ingresado(o, el, comp=None):
    return (comp or el) in (o.get(el) or {})


OBSERVADOR = ("WWSINOP", "W1W2", "Nubes", "N", "CapaNube")


def importada(o):
    """Observación cargada por un proceso de importación (solo datos de sensor, sin nada que ingrese un observador:
    tiempo presente/pasado ni nubosidad). En esas no se puede exigir coherencia con ww, W1W2 o METAR."""
    if "_obs" in o:                   # observación armada desde los mensajes (revisión de un período): lo dice el mensaje
        return not o["_obs"]
    return not any(el in o for el in OBSERVADOR)


def es_sd(o, el, comp=None):
    return (o.get(el) or {}).get(comp or el) == SD


# ======================================================================= reglas del sistema
class _V:
    """Valor que, si falta, hace falsas todas las comparaciones (como un dato ausente)."""
    def __init__(self, x): self.x = x
    JS = False        # el dato faltante se compara como en JavaScript (null < 1 es verdadero, null == 0 es falso)
    COMODIN = False   # el dato faltante cumple cualquier comparación (beneficio de la duda)
    def _c(self, o, f, igualdad=False):
        a, b = self.x, (o.x if isinstance(o, _V) else o)
        a = None if isinstance(a, str) else a
        b = None if isinstance(b, str) else b
        if a is None or b is None:
            if _V.COMODIN:
                return True
            if not _V.JS:
                return False
            if igualdad:
                return f(a, b)
            a, b = a or 0, b or 0
        return f(a, b)
    __eq__ = lambda s, o: s._c(o, lambda a, b: a == b, True)
    __ne__ = lambda s, o: s._c(o, lambda a, b: a != b, True)
    __lt__ = lambda s, o: s._c(o, lambda a, b: a < b)
    __le__ = lambda s, o: s._c(o, lambda a, b: a <= b)
    __gt__ = lambda s, o: s._c(o, lambda a, b: a > b)
    __ge__ = lambda s, o: s._c(o, lambda a, b: a >= b)
    def _a(self, o, f):
        a, b = self.x, (o.x if isinstance(o, _V) else o)
        return _V(None if a is None or b is None or isinstance(a, str) or isinstance(b, str) else f(a, b))
    __add__ = lambda s, o: s._a(o, lambda a, b: a + b)
    __radd__ = lambda s, o: s._a(o, lambda a, b: b + a)
    __sub__ = lambda s, o: s._a(o, lambda a, b: a - b)
    __rsub__ = lambda s, o: s._a(o, lambda a, b: b - a)
    __mul__ = lambda s, o: s._a(o, lambda a, b: a * b)
    __rmul__ = lambda s, o: s._a(o, lambda a, b: b * a)
    __truediv__ = lambda s, o: s._a(o, lambda a, b: a / b if b else None)
    __rtruediv__ = lambda s, o: s._a(o, lambda a, b: b / a if a else None)
    __pow__ = lambda s, o: s._a(o, lambda a, b: a ** b)
    def __bool__(self): return bool(self.x) and not isinstance(self.x, str)
    def __hash__(self): return hash(self.x)


def _en(x, lista):
    x = x.x if isinstance(x, _V) else x
    return x is not None and not isinstance(x, str) and x in lista


def _round(x):
    x = x.x if isinstance(x, _V) else x
    return _V(None if x is None or isinstance(x, str) else math.floor(x + 0.5))


def _abs(x):
    x = x.x if isinstance(x, _V) else x
    return _V(None if x is None or isinstance(x, str) else abs(x))


_REF = re.compile(r"(#?)\b([A-Za-z][A-Za-z0-9]*)\.([A-Za-z][A-Za-z0-9]*)\b")


def _compilar(f):
    refs, conhash = set(), set()
    def rep(m):
        refs.add((m.group(2), m.group(3)))
        if m.group(1):
            conhash.add((m.group(2).lower(), m.group(3).lower()))
        return f'_S("{m.group(2)}","{m.group(3)}")' if m.group(1) else f'_G("{m.group(2)}","{m.group(3)}")'
    s = _REF.sub(rep, f)
    s = re.sub(r"(\S+|\([^()]*\))\s+[Ii]n\s*\(([^)]*)\)", lambda m: f"_EN({m.group(1)},({m.group(2).replace(';', ',')},))", s)
    s = s.replace("<>", "!=").replace("^", "**").replace("=<", "<=").replace("=>", ">=")   # SACLIM acepta =< y =>
    s = re.sub(r"(?<![<>!=])=(?!=)", "==", s)
    s = re.sub(r"\bROUND\(|\bRound\(", "_R(", s)
    s = re.sub(r"\bABS\(|\bAbs\(", "_A(", s)
    if "TotalTriple" in s or "[" in s:
        return None, refs, conhash
    try:
        return compile(s, "<regla>", "eval"), refs, conhash
    except SyntaxError:
        return None, refs, conhash


# Controles de SACLIM que el equipo indicó que en SACLIM no existen como tal: neblina (BR / ww 10) con visibilidad entre 1000 y 5000 m.
# La visibilidad se ingresa tal cual; solo se avisa por neblina con más de 8000 m (VV_FEN, regla C02/C03 de codificación).
IGNORAR_SISTEMA = {"2972", "3102"}
_COMP = [(r, *_compilar(r["f"])) for r in REGLAS if r.get("vig") and str(r["id"]) not in IGNORAR_SISTEMA]


def reglas_sistema(o):
    """Reglas del sistema que falla la observación grabada. Solo se evalúan si todos sus elementos están en la observación."""
    claves = {(el.lower(), c.lower()) for el, cs in o.items() if not el.startswith("_") for c in cs}
    sinDato = {(el.lower(), c.lower()) for el, cs in o.items() if not el.startswith("_") for c, x in cs.items() if x == SD}
    def G(el, c):
        x = (o.get(el) or {}).get(c)
        if x is None:
            for e2, cs in o.items():
                if not e2.startswith("_") and e2.lower() == el.lower():
                    for c2, val in cs.items():
                        if c2.lower() == c.lower():
                            x = val
        return _V(None if x == SD else x)
    def S(el, c):
        for e2, cs in o.items():
            if not e2.startswith("_") and e2.lower() == el.lower():
                for c2, val in cs.items():
                    if c2.lower() == c.lower():
                        return val == SD
        return False
    env = {"_G": G, "_S": S, "_EN": _en, "_R": _round, "_A": _abs}
    out = []
    for r, code, refs, conhash in _COMP:
        if code is None or not refs or not all((e.lower(), c.lower()) in claves for e, c in refs):
            continue
        # si la regla no contempla "Sin Dato" (#) en un campo que está Sin Dato, no se aplica
        if any((e.lower(), c.lower()) in sinDato and (e.lower(), c.lower()) not in conhash for e, c in refs):
            continue
        try:
            ok = bool(eval(code, {"__builtins__": {}}, env))
            if not ok:                    # se confirma también como lo evalúa el sistema (dato faltante = null)
                _V.JS = True
                ok = bool(eval(code, {"__builtins__": {}}, env))
            if not ok:                    # y que falle sea cual sea el valor de los campos Sin Dato
                _V.JS, _V.COMODIN = False, True
                ok = bool(eval(code, {"__builtins__": {}}, env))
        except Exception:
            continue
        finally:
            _V.JS = _V.COMODIN = False
        if not ok:
            out.append(("sistema", r["id"], 2 if r.get("obl") else 1, r["m"].replace("ERROR :", "").strip()))
    return out


# ======================================================================= utilidades de clave
def categoria_W(ww):
    """Cifra de tiempo pasado (W) que corresponde a un ww del período."""
    if ww is None:
        return None
    if ww >= 95 or ww in (17, 29, 91, 92, 93, 94):
        return 9
    if 80 <= ww <= 90 or ww in (25, 26, 27):
        return 8
    if 70 <= ww <= 79 or ww in (22, 23):
        return 7
    if 60 <= ww <= 69 or ww == 21:
        return 6
    if 50 <= ww <= 59 or ww in (20, 24):      # 24 engelante: W 5 o 6 (se usa la cota inferior)
        return 5
    if 40 <= ww <= 49 or ww == 28:
        return 4
    if 30 <= ww <= 39:
        return 3
    return None


# fenómenos METAR en SACLIM (WWMETAR FEN1..FEN3x): código → sigla (vistos en el servicio)
# orden de la tabla METAR (visto: 1 DZ, 2 RA, 3 SN, 9 BR, 10 FG, 15 HZ)
FEN_METAR = {1: "DZ", 2: "RA", 3: "SN", 4: "SG", 5: "IC", 6: "PL", 7: "GR", 8: "GS", 9: "BR", 10: "FG", 11: "FU", 12: "VA", 13: "DU", 14: "SA", 15: "HZ",
             16: "PO", 17: "SQ", 18: "FC", 19: "SS", 20: "DS"}
DESC_METAR = {1: "MI", 2: "BC", 3: "DR", 4: "BL", 5: "SH", 6: "TS", 7: "FZ", 8: "PR"}      # tabla de SACLIM (confirmada)
INT_METAR = {1: "-", 2: "", 3: "+", 4: "VC"}                                              # IntProx 4 = VC (en la vecindad)
FEN_W = {"DZ": 5, "RA": 6, "SN": 7, "SG": 7, "FG": 4}   # categoría de tiempo pasado (W) que respalda cada fenómeno
FEN_PRECIP = {"DZ", "RA", "SN", "SG", "PL", "GR", "GS"}


CL_CONV = (1, 2, 3, 8, 9)      # CL con cúmulos o cumulonimbos
NOM_C = {0: "Ci", 1: "Cc", 2: "Cs", 3: "Ac", 4: "As", 5: "Ns", 6: "Sc", 7: "St", 8: "Cu", 9: "Cb", 10: "TCu"}
PIE = 3.281


def fen_metar(o):
    """Siglas de los fenómenos METAR ingresados en esa hora."""
    out = []
    for k in ("FEN1", "FEN12", "FEN13", "FEN2", "FEN22", "FEN23", "FEN3", "FEN32", "FEN33"):
        x = v(o, "WWMETAR", k)
        if x is not None:
            out.append(FEN_METAR.get(int(x), f"código {int(x)}"))
    return out


def metar_grupos(o):
    """Grupos de tiempo presente del METAR como texto (intensidad + descriptor + fenómenos), p. ej. ['-SHSN', 'BR']."""
    out = []
    for ii, dd, ff in (("IntProx", "DESC", ("FEN1", "FEN2", "FEN3")), ("IntProx2", "DESC2", ("FEN12", "FEN22", "FEN32")), ("IntProx3", "DESC3", ("FEN13", "FEN23", "FEN33"))):
        fen = [FEN_METAR.get(int(x), f"?{int(x)}") for x in (v(o, "WWMETAR", k) for k in ff) if x is not None]
        d = v(o, "WWMETAR", dd); i = v(o, "WWMETAR", ii)
        if not fen and d is None:
            continue
        out.append((INT_METAR.get(int(i), "") if i is not None else "") + (DESC_METAR.get(int(d), "") if d is not None else "") + "".join(fen))
    return out


def metar_raw(o):
    """Grupos del tiempo presente del METAR tal como están en SACLIM: [(intensidad, descriptor, [fenómenos])] con códigos numéricos (None si no hay)."""
    out = []
    for ii, dd, ff in (("IntProx", "DESC", ("FEN1", "FEN2", "FEN3")), ("IntProx2", "DESC2", ("FEN12", "FEN22", "FEN32")), ("IntProx3", "DESC3", ("FEN13", "FEN23", "FEN33"))):
        fen = [int(x) for x in (v(o, "WWMETAR", k) for k in ff) if x is not None]
        i, d = v(o, "WWMETAR", ii), v(o, "WWMETAR", dd)
        i, d = (int(i) if i is not None else None), (int(d) if d is not None else None)
        if fen or d is not None or i in (1, 3):
            out.append((i, d, fen))
    return out


SIN_INT = {9, 10, 11, 12, 13, 14, 15}          # BR FG FU VA DU SA HZ: no llevan intensidad
PRECIP_F = {1, 2, 3, 4, 5, 6, 7, 8}            # DZ RA SN SG IC PL GR GS
SH_OK = {2, 3, 6, 7, 8}                        # con SH solo RA SN PL GR GS
DR_OK = {3, 13, 14}                            # DR/BL solo SN DU SA
TS_OK = {2, 3, 6, 7, 8}                        # con TS solo RA SN PL GR GS (o sola)
FZ_OK = {10, 1, 2}                             # con FZ solo FG DZ RA
D_MI, D_BC, D_DR, D_BL, D_SH, D_TS, D_FZ, D_PR = 1, 2, 3, 4, 5, 6, 7, 8


# tiempo reciente de SACLIM (reWW): código → (nombre, descriptor y fenómeno que seguirían en el tiempo presente si no hubiera terminado)
RE_METAR = {1: ("REFZDZ", D_FZ, 1), 2: ("REFZRA", D_FZ, 2), 3: ("REDZ", None, 1), 4: ("RERA", None, 2), 5: ("RESN", None, 3), 6: ("RESG", None, 4), 7: ("REPL", None, 6),
            8: ("RESHRA", D_SH, 2), 9: ("RESHSN", D_SH, 3), 10: ("RESHGR", D_SH, 7), 11: ("RESHGS", D_SH, 8), 12: ("REBLSN", D_BL, 3), 13: ("REDS", None, None),
            14: ("RESS", None, None), 15: ("RETS", D_TS, None), 16: ("REFC", None, None), 17: ("REVA", None, None)}


# ww de SYNOP que equivale a cada tiempo reciente del METAR
RE_WW = {1: {56, 57}, 2: {66, 67}, 3: {50, 51, 52, 53, 54, 55}, 4: {60, 61, 62, 63, 64, 65}, 5: {70, 71, 72, 73, 74, 75}, 6: {77}, 7: {79}, 8: {80, 81, 82},
         9: {85, 86}, 10: {89, 90}, 11: {87, 88}, 12: {36, 37, 38, 39}, 15: {17, 95, 96, 97, 98, 99}}


def metar_texto(o):
    """Tiempo presente y reciente del METAR como texto (p. ej. 'SHSN BR RERA'), para «Mis alertas»."""
    return " ".join(metar_grupos(o) + [RE_METAR[c][0] for c in re_codigos(o) if c in RE_METAR])


def re_codigos(o):
    if importada(o):                  # los METAR importados traen reWW=1 solo como bandera de «hubo tiempo reciente», no como código
        return []
    return [int(x) for x in (v(o, "reWW", k) for k in ("reWW", "reWW2", "reWW3")) if x is not None]


def metar_forma(o, hr=None, ts=None, ff=None, vv=None, ww=None):
    """Errores de cifrado del tiempo presente del METAR (guía de tiempo presente): combinaciones imposibles o sin intensidad válida. [(regla, nivel, mensaje)]."""
    G = metar_raw(o)
    out = []
    for c_ in re_codigos(o):                      # lo reciente no puede ser lo mismo que el ww del SYNOP de la misma hora
        if ww is not None and int(ww) in RE_WW.get(c_, ()):
            out.append(("C59", 2, f"el METAR informa {RE_METAR[c_][0]} (tiempo reciente) pero el SYNOP tiene ww {int(ww):02d}, que es ese mismo fenómeno en el tiempo presente: lo reciente ya terminó. "
                        f"Debería ir: o el ww de tiempo presente, o el {RE_METAR[c_][0]}, pero no los dos"))
    if not G:
        return out
    txt = lambda g: (INT_METAR.get(g[0], "") if g[0] in (1, 3, 4) else "") + (DESC_METAR.get(g[1], "") if g[1] is not None else "") + "".join(FEN_METAR.get(f, f"?{f}") for f in g[2])
    todos = [f for g in G if g[0] != 4 for f in g[2]]
    if 9 in todos and 10 in todos:
        out.append(("C43", 2, "el METAR informa BR (neblina) y FG (niebla) a la vez: se excluyen por la visibilidad (FG bajo 1000 m, BR de 1000 a 5000 m). Debería ir uno de los dos"))
    if 9 in todos and 15 in todos:
        out.append(("C49", 1, "el METAR informa BR (neblina) y HZ (calima) a la vez: uno es húmedo y el otro seco; revisar"))
    vistos = set()
    for g in G:
        for f in g[2]:
            k = (g[0] == 4, g[1], f)
            if k in vistos:
                out.append(("C44", 2, f"el METAR repite {FEN_METAR.get(f, f)} en dos grupos ({', '.join(txt(x) for x in G if f in x[2])}): el mismo fenómeno se cifra una sola vez"))
            vistos.add(k)
    for g in G:
        i, d, fen = g
        t = txt(g)
        if i == 4:                                                           # VC: solo VCTS, VCSH, VCFG, VCBLSN/DU/SA, PO, DS, SS, FC y VA
            bien = ((d == D_TS or d == D_SH) and not fen) or (d is None and (fen == [10] or (fen and all(f == 12 or f >= 16 for f in fen)))) \
                or (d == D_BL and fen and all(f in (3, 13, 14) for f in fen))
            if not bien and (fen or d is not None):
                out.append(("C53", 2, f"el METAR informa {t}: VC (en la vecindad) solo se usa con TS, SH, FG, ventisca alta (BLSN, BLDU, BLSA), PO, DS, SS, FC y VA. La lluvia, la nieve, la llovizna, la neblina y la calima en la vecindad no se cifran con VC"))
            if fen == [10] and d is None and vv is not None and vv < 1000:
                out.append(("C56", 1, f"el METAR informa VCFG con visibilidad de {vv} m en la estación: si la niebla está en la estación es FG, no VCFG"))
            continue
        if i in (1, 3):
            if (fen and all(f in SIN_INT for f in fen)) or (d in (D_DR, D_BL, D_MI, D_BC, D_PR) and fen) or (d == D_FZ and fen == [10]):
                out.append(("C45", 2, f"el METAR informa {t} con intensidad ({'débil' if i == 1 else 'fuerte'}), pero ese fenómeno no lleva intensidad (la neblina, la niebla, la calima, el humo, el polvo, la arena, las ventiscas y MI, BC, PR van sin signo). Debería ir: intensidad moderada o sin intensidad"))
            elif not fen:
                out.append(("C45", 1, f"el METAR tiene intensidad {'débil' if i == 1 else 'fuerte'} sin ningún fenómeno en el grupo"))
        if d == D_SH:
            if not fen:
                out.append(("C46", 2, "el METAR informa SH (chubasco) sin fenómeno: SH solo existe con precipitación (SHRA, SHSN…) o como VCSH"))
            elif any(f not in SH_OK for f in fen):
                out.append(("C46", 2, f"el METAR informa {t}: SH (chubasco) solo va con RA, SN, PL, GR o GS (no existe SHDZ, SHSG ni SH con niebla, neblina o calima)"))
        if d in (D_DR, D_BL) and fen and any(f not in DR_OK for f in fen):
            out.append(("C47", 2, f"el METAR informa {t}: DR y BL (ventiscas) solo van con SN, DU o SA"))
        if d in (D_MI, D_BC, D_PR) and (not fen or any(f != 10 for f in fen)):
            out.append(("C54", 2, f"el METAR informa {t}: MI, BC y PR son solo de niebla (MIFG, BCFG, PRFG)"))
        if d == D_TS and fen and any(f not in TS_OK for f in fen):
            out.append(("C55", 2, f"el METAR informa {t}: la tormenta (TS) solo va con RA, SN, PL, GR o GS (no existe TSDZ ni TSSG), o sola"))
        if d == D_FZ and (not fen or any(f not in FZ_OK for f in fen)):
            out.append(("C57", 2, f"el METAR informa {t}: FZ (engelante) solo va con FG, DZ o RA (FZFG, FZDZ, FZRA)"))
        if d in (D_DR, D_BL) and 3 in fen and ff is not None and ff < (10 if d == D_DR else 15):
            out.append(("C48", 1, f"el METAR informa {t} con viento de {ff:g} kt: {'DR (ventisca baja)' if d == D_DR else 'BL (ventisca alta)'} necesita al menos {10 if d == D_DR else 15} kt"))
    fg_sin_fz = any(10 in g[2] and g[1] != D_FZ and g[0] != 4 and g[1] not in (D_MI, D_BC, D_PR) for g in G)
    if fg_sin_fz and ts is not None and ts < 0:
        out.append(("C50", 1, f"el METAR informa FG con temperatura de {ts:g} °C: bajo 0 °C la niebla se cifra FZFG"))
    if fg_sin_fz and hr is not None and hr < 90:
        out.append(("C51", 1, f"el METAR informa FG con humedad relativa de {hr:g} %: la niebla exige aire casi saturado (90 % o más); revisar si es HZ o FU"))
    for c_ in re_codigos(o):                      # lo reciente ya terminó: no puede seguir en el tiempo presente
        nom, dd, ff_ = RE_METAR.get(c_, (None, None, None))
        if not nom or (dd is None and ff_ is None):
            continue
        for g in G:
            if g[0] == 4 or g[1] != dd:
                continue
            if (ff_ is None and dd == D_TS) or (ff_ is not None and ff_ in g[2]):
                out.append(("C58", 2, f"el METAR informa {nom} (tiempo reciente) y además {txt(g)} en el tiempo presente: lo reciente ya terminó; si sigue ocurriendo va solo en el tiempo presente. Debería ir: {txt(g)} sin {nom}, o {nom} sin {txt(g)} si ya terminó"))
                break
    prec = [g for g in G if g[0] != 4 and g[2] and all(f in PRECIP_F for f in g[2]) and g[1] is None]
    if len(prec) >= 2 and len({f for g in prec for f in g[2]}) >= 2:
        out.append(("C52", 1, f"el METAR informa precipitaciones mezcladas en grupos separados ({', '.join(txt(g) for g in prec)}): van en un solo grupo, con la dominante primero (p. ej. -RASN)"))
    return out


def fen_w(o):
    """[(categoría W, texto)] que respalda el METAR de esa hora: SH con precipitación = chubascos (8), TS = tormenta (9), SN = nieve (7), RA 6, DZ 5, FG 4."""
    out = []
    for g in metar_grupos(o):
        if g.startswith("VC"):
            continue                                 # en la vecindad, no en la estación
        fen = [g[i:i + 2] for i in range(len(g) - 1) if g[i:i + 2] in FEN_W or g[i:i + 2] in FEN_PRECIP]
        c_ = [FEN_W[f] for f in fen if f in FEN_W]
        if "TS" in g:
            out.append((9, g))
        elif "SH" in g and any(f in FEN_PRECIP for f in fen):
            out.append((8, g))
        elif c_:
            out.append((max(c_), g))
    return out


VV_FEN = 8000                     # humo, calima, polvo, neblina: se avisa solo sobre esta visibilidad (m)
PRECIP = set(range(50, 100)) - {76, 77, 78}           # precipitación en la estación (ww 76 cristales: no siempre se mide)
VIS_SYNOP = set(range(0, 5001, 100)) | set(range(6000, 30001, 1000)) | set(range(35000, 70001, 5000)) | {70000, 75000, 80000, 90000}


# ======================================================================= codificación (una hora)
def _es(T): return 6.112 * math.exp(17.62 * T / (243.12 + T))
def hr_de(T, Td): return 100 * _es(Td) / _es(T)
def td_de(T, HR):
    g = math.log(max(HR, 0.1) / 100) + 17.62 * T / (243.12 + T)
    return 243.12 * g / (17.62 - g)


def codificacion(o):
    out = []
    add = lambda cod, niv, msg: out.append(("codificacion", cod, niv, msg))
    ww, VV, N = v(o, "WWSINOP", "ww"), v(o, "VVSINOP", "VV"), v(o, "N")
    CL, CM, CH, Nh = v(o, "Nubes", "Cl"), v(o, "Nubes", "Cm"), v(o, "Nubes", "Ch"), v(o, "Nubes", "Nh")
    HR, Ts, Td = v(o, "HR"), v(o, "Ts"), v(o, "Td")
    for c_, n_, m_ in metar_forma(o, HR, Ts, v(o, "VTO", "ff"), v(o, "VVMETAR", "Reinante"), ww):
        add(c_, n_, m_)
    if VV is not None and ww is not None:
        if 42 <= ww <= 49 and VV >= 1000:
            add("C01", 2, f"niebla en la estación (ww {ww}) con visibilidad de {VV} m: la niebla exige menos de 1000 m")
        if ww == 10 and VV < 1000:
            add("C02", 2, f"neblina (ww 10) con visibilidad de {VV} m: con menos de 1000 m es niebla")
        if ww == 10 and VV > VV_FEN:
            add("C02", 1, f"neblina (ww 10) con visibilidad de {VV} m: la neblina se informa hasta 5000 m")
        if ww in (4, 5, 6, 7) and VV > VV_FEN:     # humo, calima, polvo: con más de 8 km casi seguro es un error
            add("C03", 1, f"humo, calima o polvo (ww {ww:02d}) con visibilidad de {VV} m: se informa con 5000 m o menos")
        if ww in (11, 12) and VV < 1000:
            add("C04", 1, f"niebla baja (ww {ww}) con visibilidad de {VV} m: si la visibilidad es menor de 1000 m es niebla (40–49)")
        if VV < 1000 and ww < 40 and ww not in PRECIP and ww not in (4, 6, 7, 8, 9, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39):
            add("C05", 1, f"visibilidad de {VV} m sin un fenómeno que la explique (ww {ww:02d})")
    if VV is not None and ww is not None and 1000 <= VV < 5000 and ww <= 3:
        sug = "neblina (10)" if (HR or 0) >= 80 else "bruma o calima (05)"
        add("C33", 2, f"visibilidad de {VV} m con ww {ww:02d} (sin fenómeno): con menos de 5000 m debe informarse lo que la reduce, p. ej. {sug} o precipitación")
    fm = fen_metar(o)
    VVm = v(o, "VVMETAR", "Reinante")
    if "BR" in fm and VVm is not None:       # la visibilidad se ingresa tal cual: solo se avisa fuera de lo posible para neblina
        # La visibilidad mínima direccional también cuenta: «9999 3000W BR» es válido (neblina en un sector). Frei 15-12-2026 14 UTC:
        # la alerta solo miraba la reinante y llevó a corregir mal. El límite de 5000 m es criterio OACI (Anexo 3) / OMM 306,
        # no una regla de SACLIM: por eso es solo informativo y nunca un error.
        VVmin = v(o, "VVMETAR", "Minima")
        if VVm < 1000:
            add("C02", 2, f"el METAR informa BR (neblina) con visibilidad de {VVm} m: con menos de 1000 m es niebla")
        elif VVm > VV_FEN and (VVmin is None or VVmin > VV_FEN):
            add("C02", 0, f"el METAR informa BR (neblina) con visibilidad reinante de {VVm} m" + (f" y mínima de {VVmin} m" if VVmin is not None else "")
                + ": según el Anexo 3 de la OACI y el Manual 306 de la OMM, BR se asocia a visibilidades de 1000 a 5000 m (criterio OACI/OMM, no regla de SACLIM). Revisar con la estación antes de corregir")
    if ww is not None and fm:
        if ("DZ" in fm or "RA" in fm or "SN" in fm) and not (ww in PRECIP or 20 <= ww <= 29 or 13 <= ww <= 16):
            add("C34", 2, f"el METAR informa {'/'.join(f for f in fm if f in ('DZ', 'RA'))} y el SYNOP ww {ww:02d} no tiene precipitación")
        if "BR" in fm and ww not in (10,) and ww < 10:
            add("C35", 1, f"el METAR informa BR (neblina) y el SYNOP ww {ww:02d}: correspondería ww 10 si no hay otro fenómeno más importante")
        if "FG" in fm and ww < 40 and ww not in (11, 12, 28):     # ww 50–99 (precipitación) tiene prioridad sobre la niebla
            add("C36", 2, f"el METAR informa FG (niebla) y el SYNOP ww {ww:02d} no es niebla (40–49)")
        if "HZ" in fm and ww < 4:
            add("C37", 1, f"el METAR informa HZ (calima) y el SYNOP ww {ww:02d}: correspondería ww 05")
    if VV is not None and VV not in VIS_SYNOP:
        add("C06", 1, f"visibilidad {VV} m no se puede cifrar en SYNOP (pasos de 100 m hasta 5 km y de 1 km hasta 30 km)")
    if ww == 10 and HR is not None and HR < 60:
        add("C07", 1, f"neblina (ww 10) con humedad de {HR} %: la neblina es con aire húmedo")
    if ww == 5 and HR is not None and HR >= 90:
        add("C08", 1, f"calima (ww 05) con humedad de {HR} %: con aire tan húmedo es neblina")
    if ww is not None and CL is not None and N not in (9, None):
        if 50 <= ww <= 59 and CL in (1, 2, 3, 9):
            add("C09", 1, f"llovizna (ww {ww}) con nubes bajas cumuliformes (CL {CL}): la llovizna cae de St o Sc")
        # chubascos: de Cu, TCu, Cb o Sc (el Sc, sobre todo cumulogenitus o castellanus, también los da)
        capas_c = {(o.get("CapaNube") or {}).get(k) for k in ("C", "C2", "C3", "C4", "C5", "C6")}
        if 80 <= ww <= 90 and CL not in (1, 2, 3, 4, 5, 8, 9) and not capas_c & {6, 8, 9, 10}:
            add("C10", 1, f"chubasco (ww {ww}) sin nubes que lo den: CL {CL} y ninguna capa de Cu, TCu, Cb ni Sc")
        if (ww >= 95 or ww == 17) and CL not in (3, 9):
            add("C11", 1, f"tormenta (ww {ww}) sin cumulonimbo (CL {CL})")
        if ww in (61, 63, 65, 71, 73, 75) and N is not None and N < 7:
            add("C12", 1, f"precipitación continua (ww {ww}) con N {N}: la precipitación continua es con cielo cubierto")
    if ww is not None and Ts is not None:
        if 50 <= ww <= 69 and ww not in (56, 57, 66, 67) and Ts < -3:
            add("C13", 1, f"llovizna o lluvia líquida (ww {ww}) con {Ts} °C: correspondería engelante o nieve")
    # nubosidad
    capas = [(v(o, "CapaNube", f"Ns{s}"), v(o, "CapaNube", f"C{s}"), v(o, "CapaNube", f"hshshs{s}")) for s in ("", "2", "3", "4", "5", "6")]
    capas = [c for c in capas if c[0] is not None]
    if N == 0 and capas:
        add("C14", 2, "N 0 (despejado) con capas de nubes ingresadas")
    if N is not None and N not in (9,) and capas and max(c[0] for c in capas) > N:
        add("C15", 2, f"una capa tiene más octas ({max(c[0] for c in capas)}) que la nubosidad total N {N}")
    if N is not None and 0 < N <= 8 and not capas and not es_sd(o, "CapaNube", "Ns"):
        add("C16", 1, f"N {N} sin capas de nubes ingresadas")
    hs = [c[2] for c in capas if c[2] is not None]
    if hs != sorted(hs):
        add("C17", 1, "capas de nubes no ordenadas de la más baja a la más alta")
    # C18: con superposición, N no puede superar la suma de las capas (sí puede ser menor, porque las capas se tapan)
    suma = sum(c[0] for c in capas if c[0] is not None)
    if N is not None and N not in (9,) and capas and N > suma:
        add("C18", 1, f"N {N} mayor que la suma de las capas ({suma} octas): falta una capa o la cantidad de alguna")
    i8 = next((i for i, c in enumerate(capas) if c[0] == 8), None)
    if i8 is not None and i8 < len(capas) - 1:
        add("C19", 1, "hay capas por encima de una capa de 8 octas: con 8 octas no se ven las nubes superiores")
    # altura de las capas en pies en vez de metros (el nefobasímetro/cielómetro entrega pies; hshshs va en metros)
    for Ns_, C_, h_ in capas:
        if h_ is None or C_ is None:
            continue
        if C_ == 7 and h_ > 900:
            add("C38", 1, f"St con base a {h_:g} m: el estrato rara vez pasa de 600 m. Si el dato viene del cielómetro (en pies) serían {h_ / 3.281:.0f} m")
        elif C_ in (5, 6, 8, 9, 10) and h_ > 3000:
            add("C39", 1, f"{NOM_C.get(C_, C_)} con base a {h_:g} m: muy alta para una nube baja. Si el dato viene del cielómetro (en pies) serían {h_ / 3.281:.0f} m")
    # C61 · racha informada que no supera al viento medio en 10 kt (norma de cifrado: solo se informa si lo supera en 10 kt o más)
    rch, ffm = (o.get("Racha") or {}).get("fmfm"), v(o, "VTO", "ff")
    if isinstance(rch, (int, float)) and ffm is not None and rch > 0:
        if rch <= ffm:
            add("C61", 2, f"racha {rch:g} kt no supera al viento medio ({ffm:g} kt): la racha debe ser mayor que el viento medio")
        elif rch - ffm < 10:
            add("C61", 1, f"racha {rch:g} kt con viento medio {ffm:g} kt: supera al medio en solo {rch - ffm:g} kt; se informa solo si lo supera en 10 kt o más")
    # C60 · campo cruzado: un valor copiado en la casilla de otra variable (HR = Td, QFF = QFE en estaciones bajas)
    HRc, QFEc, QFFc = v(o, "HR"), v(o, "QFE"), v(o, "QFF")
    if HRc is not None and Td is not None and HRc == Td and HRc < 40 and Td > 3 and Ts is not None and abs(hr_de(Ts, Td) - HRc) > 15:
        add("C60", 2, f"HR {HRc:g} % es igual al Td ({Td:g} °C): probable copia de casilla. Con Ts {Ts} °C y Td {Td} °C la HR es {hr_de(Ts, Td):.0f} %")
    if HRc is not None and Ts is not None and HRc == Ts and Td is not None and abs(hr_de(Ts, Td) - HRc) > 15:
        add("C60", 2, f"HR {HRc:g} % es igual a la Ts ({Ts:g} °C): probable copia de casilla. Con Ts y Td la HR es {hr_de(Ts, Td):.0f} %")
    if QFEc is not None and QFFc is not None and QFEc == QFFc and QFFc < 1040:
        add("C60", 1, f"QFE y QFF iguales ({QFEc:g} hPa): salvo en una estación a nivel del mar, la QFF queda sobre la QFE (≈ 1,2 hPa cada 10 m de altura). Probable copia de casilla")
    # coherencia Ts–Td–HR (fórmula de Magnus, la que usan las estaciones)
    if Ts is not None and Td is not None:
        if Td > Ts + 0.05:
            add("C41", 2, f"Td {Td} °C mayor que Ts {Ts} °C: el punto de rocío no puede superar a la temperatura")
        elif HR is not None:
            hc = hr_de(Ts, Td)
            if abs(hc - HR) > 3:
                add("C41H", 2 if abs(hc - HR) > 10 else 1, f"HR {HR:g} %: con Ts {Ts} °C y Td {Td} °C corresponde {hc:.0f} %. "
                    f"Si la HR es correcta, el Td sería {td_de(Ts, HR):.1f} °C; si el Td es correcto, debería ir HR {hc:.0f} %")
    if Nh is not None and N is not None and N != 9 and Nh > N:
        add("C20", 2, f"Nh {Nh} mayor que N {N}")
    # CL con Cu o Cb (1, 2, 3, 8, 9) pero ningún grupo 8NsChshs con C = 8 (Cu) o 9 (Cb)
    # CL 8 = Cu y Sc a distinta altura: el Cu puede no ir en los grupos 8 si no es la capa más baja y cubre menos de 3/8
    # (2.ª capa ≥ 3/8, 3.ª ≥ 5/8; solo el Cb va siempre), así que basta con que esté la capa de Sc
    # Solo se avisa si no hay ninguna capa de nube baja (Sc, St, Cu, Cb, TCu): con alguna, puede ser la que se informó
    if CL in CL_CONV and (capas or (N or 0) > 0) and not any(c[1] in (6, 7, 8, 9, 10) for c in capas):
        add("C40", 1, f"CL {CL} indica " + ("Cb" if CL in (3, 9) else "Cu") + " pero no hay ninguna capa de nube baja en los grupos 8")
    if CL in (3, 9) and capas and not any(c[1] == 9 for c in capas):
        add("C21", 1, f"CL {CL} (cumulonimbo) sin una capa de Cb")
    if any(c[1] == 9 for c in capas) and CL not in (3, 9):
        add("C22", 1, f"capa de Cb con CL {CL}: con cumulonimbo CL es 3 o 9")
    # tipo de nube frente al fenómeno (capas: 4 As, 5 Ns, 6 Sc, 7 St, 8 Cu, 9 Cb, 10 TCu)
    tipos = {c[1] for c in capas if c[1] is not None}
    if ww is not None and tipos:
        if (ww >= 95 or ww == 17) and 9 not in tipos:
            add("C29", 1, f"tormenta (ww {ww}) sin capa de Cb")
        if (60 <= ww <= 69 or 70 <= ww <= 75) and tipos <= {8, 9, 10} and CM in (0, None):
            add("C30", 1, f"precipitación no chubascosa (ww {ww}) con solo nubes cumuliformes y sin As/Ns: correspondería chubasco (80–86)")
        if 50 <= ww <= 59 and tipos <= {8, 9, 10}:
            add("C31", 1, f"llovizna (ww {ww}) con solo nubes cumuliformes en las capas: la llovizna cae de St o Sc")
    if 10 in tipos and CL not in (2, 3, 9, None):
        add("C32", 1, f"capa de TCu con CL {CL}: el Cu congestus es CL 2 (o 3/9 si hay Cb)")
    for d, nube, nom in (("Dl", CL, "bajas"), ("Dm", CM, "medias"), ("Dh", CH, "altas")):
        dv = v(o, "DirNubes", d)
        if dv not in (None, 0, 9) and nube == 0:
            add("C23", 1, f"dirección de nubes {nom} ({d} {dv}) sin nubes {nom}")
    # viento
    dd, ff, vrb = v(o, "VTO", "dd"), v(o, "VTO", "ff"), v(o, "VTO", "VRB")
    if ff == 0 and dd not in (None, 0):
        add("C24", 2, f"calma (ff 0) con dirección {dd}°: en calma la dirección es 0")
    if ff not in (None, 0) and dd == 0 and vrb != 1:
        add("C25", 2, f"viento de {ff} kt con dirección 0")
    if dd is not None and dd > 360:
        add("C26", 2, f"dirección del viento {dd}°")
    # tiempo pasado
    W1, W2 = v(o, "W1W2", "W1"), v(o, "W1W2", "W2")
    if W1 is not None and W2 is not None and W1 < W2:
        add("C27", 2, f"W1 {W1} menor que W2 {W2}")
    rr_, tz_ = v(o, "RRR6", "RRR6"), v(o, "RRR6", "Traza")
    if tz_ == 1 and rr_ not in (None, 0):
        add("C42", 1, f"RRR6 {rr_:g} mm marcado además como traza: la traza va con RRR6 0.0. Debería ir: RRR6 {rr_:g} sin traza, o 0.0 con traza")
    return out


# ======================================================================= valores inusuales (con o sin observador)
import limites as _L
LIMITES = {k: _L.con_unidad(k) for k in ("Ts", "Td", "HR", "QFE", "QFF", "QNH")}      # tabla única: qc/limites.py
SALTO = {k: _L.pico_horario(k) for k in ("Ts", "Td", "HR", "QFE", "QFF", "QNH")}       # cambio en 1 h que, si se devuelve a la hora siguiente, es un pico aislado


def inusuales(t, o, hist, A=None):
    """Valores fuera de lo físicamente posible o picos aislados entre horas. Se aplica a todas las observaciones,
    también a las importadas (ahí no se exige coherencia con ww, pero un valor imposible o un pico sí se avisa)."""
    out = []
    add = lambda cod, niv, msg: out.append(("evolucion", cod, niv, msg))
    for el, (lo, hi, u) in LIMITES.items():
        x = v(o, el)
        if x is not None and not (lo <= x <= hi):
            add("E19", 2, f"{el} {x} {u}: fuera de lo posible ({lo} a {hi} {u})")
    for el in ("RRR6", "RRR1h"):
        x = v(o, el)
        if x is not None and (x < 0 or x > (150 if el == "RRR6" else 60)):
            add("E19", 2, f"{el} {x} mm: valor inusual para {'6 horas' if el == 'RRR6' else 'una hora'}")
    ant, sig = hist.get(t - pd.Timedelta(hours=1)), hist.get(t + pd.Timedelta(hours=1))
    for el, lim in SALTO.items():
        x, xa = v(o, el), v(ant, el) if ant else None
        if x is None or xa is None:
            continue
        xs = v(sig, el) if sig else None
        if abs(x - xa) > lim and xs is None and not _sensor_marco(A, t, COL_SENSOR.get(el), x, TOL_BASE.get(el, 0)):
            add("E19", 1, f"{el} {x}: pasó de {xa} a {x} en una hora")
    return out + digitacion(t, o, hist, A)


# ======================================================================= errores de digitación (secuencia de ±10 h)
DIG_EL = {"Ts": ("Ts", None, 3, "°C"), "Td": ("Td", None, 4, "°C"), "HR": ("HR", None, 15, "%"), "QFE": ("QFE", None, 2, "hPa"),
          "QFF": ("QFF", None, 2, "hPa"), "QNH": ("QNH", None, 2, "hPa"), "ff": ("VTO", "ff", 10, "kt")}


def _variantes(x):
    """Valores que resultan de los errores de tecla típicos sobre lo anotado: un dígito cambiado, dos dígitos vecinos invertidos,
    coma corrida y signo cambiado."""
    dec = 0 if float(x).is_integer() and abs(x) >= 100 or (float(x).is_integer() and "." not in repr(x)) else 1
    txt = f"{abs(x):.{dec}f}"
    neg = x < 0
    out = []
    dig = [i for i, c in enumerate(txt) if c.isdigit()]
    for i in dig:                                         # un dígito cambiado
        for d in "0123456789":
            if d != txt[i]:
                out.append((txt[:i] + d + txt[i + 1:], "un dígito cambiado"))
    for a_, b_ in zip(dig, dig[1:]):                       # dígitos vecinos invertidos (saltando la coma)
        if txt[a_] != txt[b_]:
            l = list(txt); l[a_], l[b_] = l[b_], l[a_]
            out.append(("".join(l), "dígitos invertidos"))
    res = []
    for t_, tipo in out:
        try:
            y = float(t_)
        except ValueError:
            continue
        res.append((-y if neg else y, tipo))
    res += [(x * 10, "coma corrida"), (x / 10, "coma corrida"), (-x, "signo cambiado")]
    return res


TOL_BASE = {"Ts": 0.3, "Td": 0.3, "HR": 3, "QFE": 0.5, "QFF": 0.5, "QNH": 0.5, "ff": 2}   # tolerancias base acordadas


def _sensor_marco(A, t, col, x, tol, minutos=60, b=0.0):
    """¿La estación automática marcó x (± tol, descontada la diferencia propia b) en algún minuto de la hora previa?
    Si el sensor también tuvo el valor (o el salto), el dato del observador es real: no se alerta."""
    if A is None or not len(A) or not col or col not in A:
        return False
    w = A[(A["momento"] > t - pd.Timedelta(minutes=minutos)) & (A["momento"] <= t)][col].dropna()
    return bool(len(w)) and float((w + b - x).abs().min()) <= tol + 1e-9


COL_SENSOR = {"Ts": "T", "Td": "Td", "HR": "HR", "QFE": "P_est", "QFF": "P_mar", "QNH": "P_std", "ff": "ff10"}


def digitacion(t, o, hist, A=None):
    out = []
    W = A[(A["momento"] > t - pd.Timedelta(minutes=20)) & (A["momento"] <= t)] if A is not None and len(A) else None
    add = lambda cod, niv, msg: out.append(("evolucion", cod, niv, msg))
    for el, (e1, e2, lim, u) in DIG_EL.items():
        x = v(o, e1, e2)
        if x is None:
            continue
        vec = [(k, hist.get(t + pd.Timedelta(hours=k))) for k in range(-10, 11) if k]    # horas vecinas (sin recorrer todo el historial)
        pts = [(float(k), v(h, e1, e2)) for k, h in vec if h is not None]
        pts = [(a_, b_) for a_, b_ in pts if b_ is not None]
        antes, desp = [p for p in pts if p[0] < 0], [p for p in pts if p[0] > 0]
        if len(pts) < 5 or not antes or not desp:          # hace falta secuencia a los dos lados
            continue
        X = np.array([p[0] for p in pts]); Y = np.array([p[1] for p in pts])
        grado = 2 if len(pts) >= 7 else 1
        c = np.polyfit(X, Y, grado)
        res = Y - np.polyval(c, X)
        sd = float(np.sqrt(np.mean(res ** 2))) if len(res) > grado + 1 else 0.0
        esp = float(np.polyval(c, 0))
        # interpolación con las horas más cercanas (más fiel que el ajuste si hay un cambio brusco real)
        pa, ps = max(antes), min(desp)
        lin = pa[1] + (ps[1] - pa[1]) * (0 - pa[0]) / (ps[0] - pa[0])
        dev = min(abs(x - esp), abs(x - lin))
        umbral = max(lim, 4 * sd)
        if dev <= umbral:
            continue
        col = COL_SENSOR.get(el)
        if _sensor_marco(A, t, col, x, max(TOL_BASE[el], lim / 3)):      # la estación automática también lo marcó: fue real
            continue
        if W is not None and col in W and W[col].notna().any() and el in ("QFE", "QFF", "QNH") and abs(x - float(W[col].median())) <= 1.5:
            continue
        ref = esp if abs(x - esp) < abs(x - lin) else lin
        tol = max(lim / 2, 2 * sd)
        cand = [(abs(y - ref), y, tipo) for y, tipo in _variantes(x) if abs(y - ref) <= tol]
        orden = {"dígitos invertidos": 0, "signo cambiado": 1, "coma corrida": 2, "un dígito cambiado": 3}
        fmt = (lambda y: f"{y:.0f}") if el in ("HR", "ff") else (lambda y: f"{y:.1f}")
        if cand:
            cand.sort(key=lambda c_: (round(c_[0] / max(tol, 1e-9), 1), orden[c_[2]]))
            _, y, tipo = cand[0]
            add("E20", 2, f"{el} {x} {u}: la secuencia de las horas vecinas esperaba ~{fmt(ref)} {u}. Parece {tipo} "
                f"({fmt(x)} en vez de {fmt(y)}). Debería ir: {fmt(y)} {u}")
        elif dev > 2 * umbral:
            add("E20", 1, f"{el} {x} {u}: se sale de la secuencia de las horas vecinas (esperado ~{fmt(ref)} {u}, "
                f"{len(antes)} horas antes y {len(desp)} después); no lo explica un error de tecla simple")
    out += _digitacion_dd(t, o, hist, A)
    return out


def _digitacion_dd(t, o, hist, A=None):
    """Dirección del viento que se sale de la de las horas vecinas (las dos de antes y las dos de después parecidas entre sí),
    con viento de al menos 6 kt, y que la estación automática no marcó."""
    dd, ff = v(o, "VTO", "dd"), v(o, "VTO", "ff")
    if not dd or (ff or 0) < 6 or dd > 360:
        return []
    ang = lambda a, b: abs((a - b + 180) % 360 - 180)
    vec = []
    for k in (-2, -1, 1, 2):
        h = hist.get(t + pd.Timedelta(hours=k))
        d_, f_ = (v(h, "VTO", "dd"), v(h, "VTO", "ff")) if h else (None, None)
        if d_ and (f_ or 0) >= 6:
            vec.append(d_)
    if len(vec) < 3 or max(ang(a, b) for a in vec for b in vec) > 60:       # sin una dirección estable alrededor no se puede decir
        return []
    ref = vec[0]
    if ang(dd, ref) <= 90:
        return []
    if A is not None and len(A) and "dd10" in A:
        w = A[(A["momento"] > t - pd.Timedelta(minutes=60)) & (A["momento"] <= t)]["dd10"].dropna()
        if len(w) and min(ang(dd, float(a)) for a in w) <= 30:              # la automática también giró: fue real
            return []
    cand = [y for y, _ in _variantes(dd) if 0 < y <= 360 and ang(y, ref) <= 30]
    msg = f"dirección {dd}°: las horas vecinas tienen viento estable de ~{ref}° y la estación automática no marcó ese giro"
    return [("evolucion", "E20", 2 if cand else 1, msg + (f". Parece error de tecla. Debería ir: {cand[0]:.0f}°" if cand else ""))]


# ======================================================================= evolución (con las horas anteriores)
def evolucion(t, o, hist, A=None):
    """hist: {momento: obs} de la misma estación (incluye t)."""
    out = inusuales(t, o, hist, A)
    add = lambda cod, niv, msg: out.append(("evolucion", cod, niv, msg))
    ant = hist.get(t - pd.Timedelta(hours=1))
    ww, N, VV = v(o, "WWSINOP", "ww"), v(o, "N"), v(o, "VVSINOP", "VV")
    if ant:
        wa, Na, VVa = v(ant, "WWSINOP", "ww"), v(ant, "N"), v(ant, "VVSINOP", "VV")
        if wa is not None and ww is not None:
            if wa in PRECIP and ww < 20 and ww not in (17,):
                add("E01", 1, f"a la hora anterior había precipitación (ww {wa}) y ahora ww {ww:02d}: si terminó en la última hora corresponde ww 20–27")
            cla, cl = v(ant, "Nubes", "Cl"), v(o, "Nubes", "Cl")
            if 50 <= wa <= 59 and 80 <= ww <= 90 and cla == cl and cl not in (2, 3, 9):
                add("E03", 1, f"pasó de llovizna (ww {wa}) a chubasco (ww {ww}) con las mismas nubes bajas (CL {cl}) y sin cúmulos de desarrollo")
            if 80 <= wa <= 90 and ww in (61, 63, 65) and cla == cl and cl in (1, 2, 3, 9):
                add("E04", 1, f"pasó de chubasco (ww {wa}) a lluvia continua (ww {ww}) sin cambiar las nubes bajas (CL {cl})")
            if 42 <= ww <= 47 and VV is not None and VVa is not None and VVa > 0:
                cambio = (VV - VVa) / VVa
                if ww in (42, 43) and cambio < -0.2:
                    add("E05", 1, f"ww {ww} (la niebla se adelgazó) pero la visibilidad bajó de {VVa} a {VV} m")
                if ww in (46, 47) and cambio > 0.2:
                    add("E06", 1, f"ww {ww} (la niebla se espesó) pero la visibilidad subió de {VVa} a {VV} m")
        if ww in (1, 3) and N is not None and Na is not None:
            if ww == 1 and N > Na:
                add("E07", 1, f"ww 01 (las nubes se disuelven) pero N subió de {Na} a {N}")
            if ww == 3 and N < Na:
                add("E08", 1, f"ww 03 (las nubes se forman) pero N bajó de {Na} a {N}")
        # E21 · salto brusco de nubosidad en una hora (8 → 0, 0 → 8, 7 → 1…) sin fenómeno que lo explique
        n_ok = lambda x: x is not None and 0 <= x <= 8
        if n_ok(N) and n_ok(Na) and abs(N - Na) >= 6:
            fen = lambda w: w is not None and (w in PRECIP or 40 <= w <= 49 or w == 10 or 20 <= w <= 29)
            cambio_vv = VV is not None and VVa not in (None, 0) and abs(VV - VVa) / VVa > 0.5
            if not (fen(ww) or fen(wa) or cambio_vv or (ww == 1 and N < Na) or (ww == 3 and N > Na)):
                add("E21", 1, f"la nubosidad pasó de N {Na} a N {N} en una hora sin precipitación, niebla ni cambio de visibilidad que lo explique: revisar ambas horas")
        # E22 · nubosidad que va y vuelve (8 → 0 → 8) o que oscila varias veces seguidas
        ant2 = hist.get(t - pd.Timedelta(hours=2))
        N2 = v(ant2, "N") if ant2 else None
        if n_ok(N2) and n_ok(Na) and n_ok(N) and abs(Na - N2) >= 5 and abs(Na - N) >= 5 and abs(N - N2) <= 2:
            add("E22", 1, f"N {Na} a las {(t - pd.Timedelta(hours=1)):%H} UTC entre N {N2} y N {N}: la hora anterior parece un valor aislado de nubosidad")
        else:
            serie_n = [v(hist.get(t - pd.Timedelta(hours=k)), "N") if hist.get(t - pd.Timedelta(hours=k)) else None for k in range(6, -1, -1)]
            serie_n = [x for x in serie_n if n_ok(x)]
            if len(serie_n) >= 5:
                d = [b - a for a, b in zip(serie_n, serie_n[1:])]
                vueltas = sum(1 for x, y in zip(d, d[1:]) if x * y < 0 and abs(x) >= 3 and abs(y) >= 3)
                if vueltas >= 3:
                    add("E22", 1, f"la nubosidad oscila en las últimas horas ({' '.join(str(x) for x in serie_n)} octas) sin fenómeno que lo explique: revisar la secuencia")
        qa, qn = v(ant, "QFE"), v(o, "QFE")       # QFE: en estaciones altas el QFF depende de la temperatura
        if qa is not None and qn is not None and abs(qn - qa) > 2.5:
            add("E09", 1, f"QFE cambió {qn - qa:+.1f} hPa en una hora")
    # capa más baja que se multiplica por ~3,3 respecto de la hora anterior (y vuelve a la siguiente, si ya está): pies en vez de metros
    sig = hist.get(t + pd.Timedelta(hours=1))
    C0, h0 = v(o, "CapaNube", "C"), v(o, "CapaNube", "hshshs")
    if ant and C0 is not None and h0:
        Ca, ha = v(ant, "CapaNube", "C"), v(ant, "CapaNube", "hshshs")
        Cs_, hs_ = (v(sig, "CapaNube", "C"), v(sig, "CapaNube", "hshshs")) if sig else (None, None)
        sube = Ca == C0 and ha and 2.7 <= h0 / ha <= 4.0
        vuelve = not sig or (Cs_ == C0 and hs_ and 2.7 <= h0 / hs_ <= 4.0)
        if sube and vuelve and h0 >= 300:
            add("E18", 1, f"la base de {NOM_C.get(C0, C0)} pasó de {ha:g} m a {h0:g} m (×{h0 / ha:.1f})" + (f" y a la hora siguiente volvió a {hs_:g} m" if sig else "")
                + f": parece anotada en pies (en metros serían {h0 / PIE:.0f} m)")
    # período de tiempo pasado
    per = 6 if t.hour % 6 == 0 else 3
    horas = [hist.get(t - pd.Timedelta(hours=k)) for k in range(1, per)]
    n_horas = len([h for h in horas if h])                       # horas en punto con observación (para saber si hay datos suficientes)
    # observaciones del período (t-per, t), también las de media hora (SPECI)
    disponibles = [hist[x] for x in sorted(hist) if t - pd.Timedelta(hours=per) < x < t and hist[x]]
    W1, W2 = v(o, "W1W2", "W1"), v(o, "W1W2", "W2")
    # el tiempo pasado (W1 W2) es lo ocurrido ANTES de la observación: principales (00, 06, 12, 18) 6 h; intermedias 3 h.
    # El ww y el METAR de la propia hora son tiempo presente y no cuentan.
    previas = [hist.get(t - pd.Timedelta(hours=k)) for k in range(1, per + 1)]
    if W1 is not None and len([h for h in previas if h]) >= per - 2:
        # categorías W de lo informado en el período, con su origen (ww de cada hora o fenómeno de los METAR)
        fuentes = []
        # el ww de la hora t-per describe el tiempo de la hora ANTERIOR al período (ej.: para las 18 UTC, el ww de las 12 es de 11–12): no cuenta.
        ini = t - pd.Timedelta(hours=per)
        # período = (t-6 h, t) para 00/06/12/18 y (t-3 h, t) para 03/09/15/21: sin la hora que lo abre ni la propia observación.
        # Incluye todas las observaciones de ese tramo, también las de media hora (SPECI, p. ej. 17:36).
        for tk in sorted(x for x in hist if ini < x < t):
            hk = hist[tk]
            if not hk:
                continue
            hh = f"{tk:%H}" if tk.minute == 0 else f"{tk:%H:%M}"
            wk = v(hk, "WWSINOP", "ww"); ck = categoria_W(wk)
            if ck is not None:
                fuentes.append((ck, f"ww {wk:02d} a las {hh} UTC"))
            for c_m, txt in fen_w(hk):
                fuentes.append((c_m, f"{txt} en el METAR de las {hh} UTC"))
        cats = [c_ for c_, _ in fuentes]
        dist = sorted(set(cats), reverse=True)      # categorías distintas, de mayor a menor
        mx = dist[0] if dist else None
        NOMW = {3: "ventisca/tempestad de polvo", 4: "niebla", 5: "llovizna", 6: "lluvia", 7: "nieve o lluvia y nieve", 8: "chubascos", 9: "tormenta"}
        de = lambda c_: ", ".join(sorted({d_ for cc, d_ in fuentes if cc == c_})[:3])
        if mx is not None and W1 < mx:
            add("E10", 2, f"tiempo pasado: en las {per} h anteriores hubo {NOMW.get(mx, mx)} ({de(mx)}), que corresponde a W {mx}, pero W1 es {W1}. "
                f"W1 debe ser la categoría más alta del período (sin contar la hora de la observación). Debería ir: W1 {mx}" + (f", W2 {dist[1]}" if len(dist) > 1 else (f", W2 {W1}" if W1 in (0, 1, 2) else "")))
        elif W2 is not None and len(dist) >= 2 and W2 < dist[1] and W1 != dist[1]:
            add("E10", 2, f"tiempo pasado: en el período de {per} h hubo {NOMW.get(dist[0], dist[0])} ({de(dist[0])}) y {NOMW.get(dist[1], dist[1])} ({de(dist[1])}), "
                f"pero W2 es {W2}. W2 debe ser la segunda categoría más alta. Debería ir: W1 {dist[0]}, W2 {dist[1]}")
        # W1 con precipitación o tormenta: también la respalda el tiempo presente de la observación (puede haber empezado en el período)
        cat_hoy = [categoria_W(v(o, "WWSINOP", "ww"))] + [c_m for c_m, _ in fen_w(o)]
        # Solo se puede afirmar que «nada lo respalda» si hubo observaciones DENTRO del período. Las sinópticas que observan cada 3 h
        # (p. ej. faros de la Armada) no tienen nada entre medio: sin esto E11 saltaba siempre (falsa alarma, Isla Quiriquina 12-12 15 UTC).
        dentro = [x for x in hist if ini < x < t and hist[x]]
        # la precipitación medida también respalda: RRR6 > 0 o traza en la propia observación principal o en la siguiente (cubre el período)
        sig = hist.get(t + pd.Timedelta(hours=(6 - t.hour % 6) % 6)) if t.hour % 6 else None
        medida = any(x is not None and ((v(x, "RRR6", "RRR6") or 0) > 0 or bool(v(x, "RRR6", "Traza"))) for x in ([o] if t.hour % 6 == 0 else []) + [sig])
        if W1 >= 5 and dentro and not medida and (mx is None or mx < 5) and not any(c_ is not None and c_ >= 5 for c_ in cat_hoy):
            add("E11", 1, f"W1 {W1} (precipitación o tormenta en el período de {per} h) sin ningún ww ni METAR horario que lo respalde")
    rr6, tz = v(o, "RRR6", "RRR6"), v(o, "RRR6", "Traza")
    if t.hour % 6 == 0 and rr6 == 0 and not tz and not importada(o) and ((W1 or 0) in (5, 6, 7, 8) or (W2 or 0) in (5, 6, 7, 8) or (ww is not None and 50 <= ww <= 90)):
        add("E17", 1, f"precipitación informada (W1 {W1}, W2 {W2}, ww {ww}) y RRR6 0 sin traza: si llovió o lloviznó debe ir al menos traza")
    # precipitación del período
    rr, traza = v(o, "RRR6", "RRR6"), v(o, "RRR6", "Traza")
    if ingresado(o, "RRR6", "RRR6") and n_horas >= 4:
        hubo = any(v(h, "WWSINOP", "ww") in PRECIP or 20 <= (v(h, "WWSINOP", "ww") or 0) <= 27 or any(f in FEN_PRECIP for f in fen_metar(h)) for h in disponibles) or (ww in PRECIP) or any(f in FEN_PRECIP for f in fen_metar(o))
        if hubo and not ((rr or 0) > 0 or traza == 1):
            add("E12", 2, "en las últimas 6 h se informó precipitación y RRR6 es 0 sin traza")
        hubo_w = any((v(h, "W1W2", "W1") or 0) >= 5 or (v(h, "W1W2", "W2") or 0) >= 5 for h in [o] + disponibles) or \
                 any(f in FEN_W and FEN_W[f] >= 5 for h in [o] + disponibles for f in fen_metar(h))
        # solo se omite en observaciones importadas; si un observador no ingresó tiempo presente/pasado, igual se avisa
        if (rr or 0) > 0 and not hubo and not hubo_w:
            if not importada(o):
                # con el pluviómetro automático se sabe cuál de los dos está mal
                w6 = A[(A["momento"] > t - pd.Timedelta(hours=6)) & (A["momento"] <= t)] if A is not None and not A.empty and "rr1m" in A else None
                suma = round(float(w6["rr1m"].sum()), 1) if w6 is not None and len(w6) >= 300 else None
                sin_ww = all(v(h, "WWSINOP", "ww") is None for h in [o] + disponibles)
                if suma is None:
                    add("E13", 1, f"RRR6 {rr} mm sin ninguna hora con precipitación informada en el período")
                elif suma == 0:
                    add("E13", 2, f"RRR6 {rr} mm sin ninguna hora con precipitación informada en el período, y el pluviómetro automático tampoco marcó nada en las 6 h: "
                        f"el RRR6 está mal. Debería ir: RRR6 0")
                elif not sin_ww:     # estación que hace SYNOP: llovió y no quedó en ww ni W1W2
                    add("E13", 1, f"RRR6 {rr} mm y el pluviómetro automático marcó {suma:.1f} mm en las 6 h, pero ninguna hora informó precipitación (ww, W1W2 ni METAR): "
                        f"faltó informar el tiempo presente o reciente")
                # estación sin SYNOP (solo METAR): la lluvia que paró antes de la hora no queda en el METAR que entrega SACLIM; el pluviómetro la confirma
    if traza == 1 and not importada(o) and A is not None and len(A) and "rr1m" in A:
        w6 = A[(A["momento"] > t - pd.Timedelta(hours=6)) & (A["momento"] <= t)]
        fen = any(v(h, "WWSINOP", "ww") is not None and (v(h, "WWSINOP", "ww") in PRECIP or 10 <= v(h, "WWSINOP", "ww") <= 49)
                  or fen_metar(h) for h in [o] + disponibles)
        # el tiempo pasado de la misma observación también informa precipitación (Frei 17-12-2026 06 UTC: W1 8, chubascos)
        fen = fen or any((v(h, "W1W2", "W1") or 0) >= 5 or (v(h, "W1W2", "W2") or 0) >= 5 for h in [o] + disponibles)
        if len(w6) >= 300 and float(w6["rr1m"].sum()) == 0 and not fen:
            # código propio: antes usaba E21 (salto de nubosidad) y la página la mostraba con ese nombre
            add("E23", 0, "RRR6 traza sin ningún fenómeno informado en las 6 h (ni precipitación en ww, W1W2 o METAR, ni neblina o niebla) y el pluviómetro en 0: confirmar la traza")
    # tendencia barométrica
    a, ppp = v(o, "a", "a"), v(o, "a", "ppp")
    h3 = hist.get(t - pd.Timedelta(hours=3))
    if a is not None and h3 is not None and v(h3, "QFE") is not None and v(o, "QFE") is not None:
        d = round(v(o, "QFE") - v(h3, "QFE"), 1)
        if ppp is not None and abs(abs(d) - ppp) > 0.5:
            add("E14", 2 if abs(abs(d) - ppp) > 1.0 else 1, f"ppp {ppp} hPa, pero el QFE anotado cambió {d:+.1f} hPa en 3 horas")
        if d >= 0.5 and a >= 5:
            add("E15", 2, f"característica a {a} (presión que baja) con QFE que subió {d:+.1f} hPa")
        if d <= -0.5 and a <= 3:
            add("E16", 2, f"característica a {a} (presión que sube) con QFE que bajó {d:+.1f} hPa")
    # observación repetida
    seq = [hist.get(t - pd.Timedelta(hours=k)) for k in range(0, 6)]
    if all(seq):
        firma = lambda h: (v(h, "N"), v(h, "Nubes", "Cl"), v(h, "Nubes", "Cm"), v(h, "Nubes", "Ch"), v(h, "VVSINOP", "VV"), v(h, "WWSINOP", "ww"),
                           v(h, "CapaNube", "Ns"), v(h, "CapaNube", "hshshs"))
        ts = [v(h, "Ts") for h in seq]
        if len({firma(h) for h in seq}) == 1 and N not in (0, None) and None not in ts and max(ts) - min(ts) >= 4:
            add("E17", 1, "nubosidad, visibilidad y tiempo presente idénticos durante 6 horas mientras la temperatura cambió más de 4 °C (posible observación repetida)")
    return out


# ======================================================================= frente a la estación automática
# (elemento, columna de la automática, diferencia grande para avisar, para nivel 2, unidad)
SENSOR = (("Ts", "T", 1.5, 3, "°C"), ("Td", "Td", 2.5, 5, "°C"), ("HR", "HR", 12, 25, "%"), ("QFE", "P_est", 2, 4, "hPa"), ("QFF", "P_mar", 2, 4, "hPa"), ("QNH", "P_std", 2, 4, "hPa"))
DIF_FF = 10                        # viento: diferencia grande con la automática (kt)
PRES = ("QFE", "QFF", "QNH")
TOL_SIN_SESGO = 2.0                # presión sin horas suficientes del observador para conocer su diferencia habitual


VENTANA_RACHA = 20                 # minutos antes de la hora en que el observador pudo hacer la observación (racha)
VENTANA = 15                       # minutos antes de la hora en que el observador pudo leer los instrumentos
TOL_PANTALLA = {"Ts": 0.1, "Td": 0.1, "HR": 1, "QFE": 0.2, "QFF": 0.2, "QNH": 0.2}   # solo el redondeo de lo que muestra la estación


def _auto(t, A):
    g = A[(A["momento"] <= t) & (A["momento"] > t - pd.Timedelta(minutes=10))].sort_values("momento")
    if not g.empty:
        return g.iloc[-1]
    g = A[(A["momento"] - t).abs() <= pd.Timedelta(minutes=30)]       # respaldo: el dato más cercano a la hora (±30 min)
    return None if g.empty else g.loc[(g["momento"] - t).abs().idxmin()]


def sesgos(obs, A):
    """Diferencia típica observador − automática de cada variable (mediana de las horas disponibles, mínimo 4).
    Una diferencia constante es de instrumento o de altura del sensor, no un error de la observación."""
    if A is None or A.empty:
        return {}
    dif = {el: [] for el, *_ in SENSOR}
    for t, o in obs.items():
        if importada(o):              # las horas importadas son copia del sensor: no dicen nada de lo que lee el observador
            continue
        r = _auto(t, A)
        if r is None:
            continue
        for el, col, *_ in SENSOR:
            x, y = v(o, el), r.get(col)
            if x is not None and y is not None and pd.notna(y):
                dif[el].append(x - y)
    return {el: float(np.median(d)) for el, d in dif.items() if len(d) >= 3}


def frente_sensor(t, o, A, sesgo=None):
    """A: DataFrame minutario de la estación automática del mismo código."""
    out = []
    sesgo = sesgo or {}
    if A is None or A.empty:
        return out
    r = _auto(t, A)
    if r is None:
        return out
    add = lambda cod, niv, msg: out.append(("sensor", cod, niv, msg))
    # El observador toma los datos de la propia estación automática (no hay instrumentos convencionales) en los minutos previos a
    # la hora, y SACLIM no guarda la hora de ingreso. Por eso lo anotado debe estar entre lo que marcó la automática de HH−15 a
    # HH:00, con una tolerancia que solo cubre el redondeo de la pantalla (sin descontar sesgos). Si además el valor no existió
    # en toda la hora previa, no salió de la estación (error de digitación, dato copiado o inventado): nivel alto.
    # El observador toma los datos de la estación automática en los minutos previos a la hora (SACLIM no guarda la hora de
    # ingreso). Si lo anotado aparece en algún minuto de la hora previa (tolerancia base, descontada la diferencia propia de la
    # estación en presión), no se alerta. Si no, solo se avisa con diferencias grandes (SENSOR): lo fino lo ve la serie.
    W = A[(A["momento"] > t - pd.Timedelta(minutes=VENTANA)) & (A["momento"] <= t)]
    for el, col, s1, s2, u in SENSOR:
        x, y = v(o, el), r.get(col)
        if x is None or y is None or pd.isna(y):
            continue
        # presión: lo que muestra la estación puede estar referido a otra altura (umbral de pista); esa diferencia constante se descuenta
        b = sesgo.get(el, 0.0) if el in PRES and abs(sesgo.get(el, 0.0)) >= 0.3 else 0.0
        if _sensor_marco(A, t, col, x, TOL_BASE[el], 60, b):
            continue
        serie = W[col].dropna() if col in W else pd.Series(dtype=float)
        if not len(serie):
            serie = pd.Series([float(y)])
        lo, hi = float(serie.min()) + b, float(serie.max()) + b
        if el in PRES and float(x).is_integer():   # presión ingresada en hPa enteros: vale truncada o redondeada
            lo, hi = math.floor(lo), math.ceil(hi)
        d = 0.0 if lo <= x <= hi else min(abs(x - lo), abs(x - hi))
        if d <= s1 + 1e-9:
            continue
        niv = 2 if d > s2 else 1
        extra = ""
        if el == "Ts" and float(x).is_integer():
            niv, extra = 1, " Ts anotada sin decimal: revisar si se omitió el decimal"
        rango_txt = (f"entre {lo:g} y {hi:g} {u}" if hi > lo else f"{lo:g} {u}") + f" de {(t - pd.Timedelta(minutes=VENTANA)):%H:%M} a {t:%H:%M}"
        add("S" + el, niv, f"{el} anotado {x} {u} y la estación automática marcó {rango_txt} (diferencia {d:.1f} {u}"
            + (f", descontada la diferencia propia de la estación {b:+.1f}" if b else "") + "); el valor no aparece en ningún minuto de la hora previa." + extra)
    def _otra_ventana(A, t, col, x, horas=2, tol=1.0):
        """Momento (fuera de la ventana de la observación, dentro de las 2 h previas) en que el sensor marcó ese valor, o None."""
        if col not in A:
            return None
        w = A[(A["momento"] > t - pd.Timedelta(hours=horas)) & (A["momento"] <= t - pd.Timedelta(minutes=VENTANA + 1))]
        w = w[(w[col] - x).abs() <= tol]
        return None if w.empty else w["momento"].max()
    ff = v(o, "VTO", "ff")
    sff = W["ff10"].dropna() if "ff10" in W else pd.Series(dtype=float)
    if not len(sff) and pd.notna(r.get("ff10")):
        sff = pd.Series([float(r.get("ff10"))])
    if ff is not None and len(sff):
        lo, hi = float(sff.min()), float(sff.max())
        d = 0 if lo <= ff <= hi else min(abs(ff - lo), abs(ff - hi))
        kmh = ff / 1.852
        dk = 0 if lo <= kmh <= hi else min(abs(kmh - lo), abs(kmh - hi))
        if d >= 3 and dk < d and dk <= 1.5:
            add("Sffkmh", 2, f"viento anotado {ff} kt y la estación automática marcó " + (f"entre {lo:.0f} y {hi:.0f} kt" if round(hi) > round(lo) else f"{lo:.0f} kt")
                + f": {ff} km/h son {kmh:.0f} kt, justo lo de la estación. Parece anotado en km/h en vez de nudos (correspondería {round(kmh)} kt)")
        elif ff == 0 and lo >= 3 and not _sensor_marco(A, t, "ff10", 0, 1):
            # calma anotada con viento sostenido (Diego Aracena 16-12-2026: 00000 con 4–8 kt): la calma es menos de 1 kt
            add("Sff", 2, f"calma (0 kt) anotada y la estación automática marcó entre {lo:.0f} y {hi:.0f} kt en los {VENTANA} min previos, "
                "sin bajar de 1 kt en la hora: la calma es viento menor que 1 kt")
        elif d > DIF_FF and not _sensor_marco(A, t, "ff10", ff, TOL_BASE["ff"]):
            txt = f"viento anotado {ff} kt y la estación automática marcó " + (f"entre {lo:.0f} y {hi:.0f} kt en los {VENTANA} min previos" if hi > lo else f"{lo:.0f} kt")
            s2m = W["ff2"].dropna() if "ff2" in W else pd.Series(dtype=float)
            otra = _otra_ventana(A, t, "ff10", ff)
            if len(s2m) and float(s2m.min()) - 1 <= ff <= float(s2m.max()) + 1:
                txt += f". Coincide con el viento de 2 minutos ({s2m.min():.0f}–{s2m.max():.0f} kt): para SYNOP y METAR corresponde el promedio de 10 minutos"
            elif otra:
                txt += f". Ese viento de 10 min se dio a las {otra:%H:%M}, fuera de la ventana de la observación: probable lectura a otra hora"
            add("Sff", 2 if d > 2 * DIF_FF else 1, txt)
    ffa = r.get("ff10")
    dd, dda = v(o, "VTO", "dd"), r.get("dd10")
    if dd and dda is not None and pd.notna(dda) and (ff or 0) >= 6 and (ffa or 0) >= 6:
        dif = abs((dd - dda + 180) % 360 - 180)
        if dif > 60:
            add("Sdd", 1, f"dirección anotada {dd}° y la estación automática marca {dda:.0f}° (diferencia {dif:.0f}°)")
    # racha (norma: «durante el período de diez minutos que precede a la observación, si la racha máxima excede a la velocidad
    # media en 10 kt o más, se informa»). SACLIM no da la hora exacta en que se observó, así que se prueban todas las ventanas de
    # 10 min que terminan entre HH:50 y HH:00; en cada una se compara la racha máxima con el viento medio de esa misma ventana.
    # Solo se alerta si lo informado no calza con NINGUNA de esas ventanas.
    _rng = lambda c: (lambda a, b: f"{a}" if a == b else f"{a} a {b}")(round(min(q["fx"] for q in c)), round(max(q["fx"] for q in c)))
    rach = (o.get("Racha") or {}).get("fmfm")
    rach = rach if isinstance(rach, (int, float)) else None
    if "fx10" in A and (ingresado(o, "VTO", "ff") or ff is not None):
        vent = []
        for k in range(0, VENTANA_RACHA + 1):       # posibles horas de observación (cada minuto de la ventana)
            fin = t - pd.Timedelta(minutes=k)
            # fx10 y ff10 de cada minuto ya son la racha máxima (3 s) y el viento medio de los 10 min que terminan en ese minuto
            fila = A.loc[A["momento"] == fin]
            if len(fila) and pd.notna(fila["fx10"].iloc[0]) and pd.notna(fila["ff10"].iloc[0]):
                vent.append(dict(fin=fin, fx=float(fila["fx10"].iloc[0]), tfx=fin, med=float(fila["ff10"].iloc[0])))
        if len(vent) >= 10:
            con = [x for x in vent if x["fx"] - x["med"] >= 10]
            rango = f"{vent[-1]['fin']:%H:%M}–{vent[0]['fin']:%H:%M}"
            if rach is None and len(con) == len(vent):
                x = max(con, key=lambda q: q["fx"])
                add("Sracha", 1, f"sin racha informada y la estación automática marcó racha de {x['fx']:.0f} kt en los 10 min que terminan a las {x['tfx']:%H:%M}, sobre un medio de {x['med']:.0f} kt; "
                    f"en todas las ventanas de 10 min que terminan entre {rango} la racha superó al medio en 10 kt o más: correspondía informar racha de {_rng(con)} kt")
            elif rach is not None and not con:
                mx = max(vent, key=lambda q: q["fx"] - q["med"])
                add("Sracha", 1, f"racha informada {rach} kt, pero en ninguna ventana de 10 min que termina entre {rango} la racha superó al medio en 10 kt "
                    f"(lo más cerca: {mx['fx']:.0f} kt sobre {mx['med']:.0f} kt): no correspondía informar racha")
            elif rach is not None and con and min(abs(rach - q["fx"]) for q in con) >= 5:
                otra = _otra_ventana(A, t, "fx10", rach)
                add("Sracha", 1, f"racha informada {rach} kt y la racha de la estación automática en las ventanas posibles ({rango}) fue de "
                    f"{_rng(con)} kt: no calza con ningún momento posible"
                    + (f". Esa racha se dio a las {otra:%H:%M}, fuera de la ventana de 10 min de la observación: probable lectura a otra hora" if otra else ""))
    rr = v(o, "RRR6", "RRR6")
    if ingresado(o, "RRR6", "RRR6"):
        w = A[(A["momento"] > t - pd.Timedelta(hours=6)) & (A["momento"] <= t)]
        if len(w) >= 300:                         # al menos 5 h de datos minutarios
            suma = round(float(w["rr1m"].sum()), 1)
            r6 = rr or 0
            traza = v(o, "RRR6", "Traza") == 1
            d = round(abs(suma - r6), 1)
            if traza:
                if suma >= 0.2:
                    add("SRRR6", 1, f"RRR6 anotado como traza y el pluviómetro automático sumó {suma:.1f} mm en 6 h. Debería ir: RRR6 {suma:.1f}")
            elif d >= 0.1:
                add("SRRR6", 2 if d > max(1.0, 0.3 * max(suma, r6)) else 1,
                    f"RRR6 anotado {r6:g} mm y el pluviómetro automático sumó {suma:.1f} mm en las 6 h cerradas a las {t:%H}:00 (diferencia {d:.1f} mm; la precipitación debe calzar exacta)")
    out += precipitacion_hora(t, o, A)
    return out


VENTANA_PRESENTE = 20              # minutos antes de la hora: la lluvia en ese lapso es tiempo presente; antes, en la hora, tiempo reciente


def precipitacion_hora(t, o, A):
    """Lluvia del pluviómetro automático en la última hora frente al tiempo presente (ww y METAR) que informó el observador."""
    out = []
    if importada(o) or "rr1m" not in A:
        return out
    ww, fm = v(o, "WWSINOP", "ww"), fen_metar(o)
    if ww is None and not ingresado(o, "WWMETAR", "FEN1"):
        return out                                 # la hora no trae tiempo presente que revisar
    H = A[(A["momento"] > t - pd.Timedelta(minutes=60)) & (A["momento"] <= t)].dropna(subset=["rr1m"])
    if len(H) < 45:
        return out
    add = lambda cod, niv, msg: out.append(("sensor", cod, niv, msg))
    corte = t - pd.Timedelta(minutes=VENTANA_PRESENTE)
    P, R = H[H["momento"] > corte], H[H["momento"] <= corte]
    llueve_m = "RA" in fm or "DZ" in fm
    pres = (ww is not None and ww in PRECIP) or llueve_m
    re_m = any(v(o, "reWW", k) is not None for k in ("reWW", "reWW2", "reWW3"))     # tiempo reciente del METAR (RERA, REDZ…)
    rec = (ww is not None and 20 <= ww <= 27) or re_m
    tramo = lambda X: (lambda Y: f"{Y['momento'].min():%H:%M}" + (f"–{Y['momento'].max():%H:%M}" if len(Y) > 1 else ""))(X[X["rr1m"] > 0])
    ww_txt = f"ww {ww}, " if ww is not None else ""          # sin SYNOP (aeronáutica u hora intermedia): solo el METAR
    m_txt = ("METAR " + " ".join(fm)) if fm else "METAR sin fenómenos"
    sp, sr = round(float(P["rr1m"].sum()), 1), round(float(R["rr1m"].sum()), 1)
    debe_p = ("tiempo presente de precipitación (ww 50–69 u 80–82; RA, DZ o SHRA en el METAR)" if ww is not None
              else "precipitación en el METAR (RA, DZ o SHRA)")       # estación o hora sin SYNOP: solo el METAR
    niebla = any(f in ("BR", "FG") for f in fm)
    if sp >= 0.2 and not pres:
        add("SPRE", 2, f"el pluviómetro automático marcó {sp:.1f} mm a las {tramo(P)} (en los {VENTANA_PRESENTE} min previos a la observación) y se informó {ww_txt}{m_txt}: "
            f"llovía al observar. Debería ir: {debe_p}")
    elif sp > 0 and not pres:            # un solo pulso de 0.1 mm: puede ser goteo de niebla o rocío en el embudo
        add("SPRE", 1, f"el pluviómetro automático marcó solo {sp:.1f} mm a las {tramo(P)} (en los {VENTANA_PRESENTE} min previos a la observación) y se informó {ww_txt}{m_txt}. "
            + ("Con neblina o niebla puede ser goteo en el embudo y no precipitación; revisar si hubo llovizna" if niebla else f"Revisar si hubo llovizna; si la hubo, debería ir: {debe_p}"))
    elif sp == 0 and sr >= 0.2 and not pres and not rec and (ww is not None or "reWW" in o):
        add("SPRE", 1, f"el pluviómetro automático marcó {sr:.1f} mm a las {tramo(R)} y paró antes de la observación, pero se informó {ww_txt}{m_txt} sin tiempo reciente. "
            + ("Debería ir: tiempo reciente (ww 20 llovizna, 21 lluvia, 25 chubasco; RERA o REDZ en el METAR)" if ww is not None else "Debería ir: RERA o REDZ en el METAR"))
    elif sp == 0 and sr == 0 and pres and not (ww is not None and (68 <= ww <= 79 or 83 <= ww <= 90)):   # nieve o granizo: el pluviómetro puede no marcar
        add("SPRE", 1, f"se informó precipitación ({ww_txt}{m_txt}) y el pluviómetro automático no marcó nada en la última hora "
            f"(una llovizna débil puede no alcanzar 0.2 mm; revisar si de verdad hubo)")
    return out


# ======================================================================= extremas del observador frente al minutario
# TnAM/TxAM (se ingresan con la observación de las 12 UTC: período 00–12 UTC) y TnPM/TxPM (con la de las 00 UTC: 12–00 UTC).
# Cada una trae su valor y su FechaHora en hora local. Se compara con el minutario de la estación automática, de la que el
# observador toma el dato: el valor debe ser el mínimo/máximo real del período y, a la hora indicada, la estación debe haber
# marcado ese valor. Si el valor se repitió en otros momentos, se mencionan todos.
ZONA_EST = {"270001": "Pacific/Easter", "510005": "America/Punta_Arenas", "520006": "America/Punta_Arenas",
            "530005": "America/Punta_Arenas", "550001": "America/Punta_Arenas", "950001": "America/Punta_Arenas"}
EXTREMAS = (("TnAM", "mínima", True), ("TxAM", "máxima", False), ("TnPM", "mínima", True), ("TxPM", "máxima", False))
TOL_EXT = 0.2                     # frente a la extrema de la estación (se ven diferencias de 0,1–0,2 por redondeo de pantalla)


def _extremas(t, o, A, codigo, hist=None, oficial=None):
    """oficial: extremas del resumen diario de la estación (dmc.extremas_oficiales): valor y hora oficiales."""
    out = []
    if A is None or A.empty or "T" not in A:
        return out
    add = lambda cod, niv, msg: out.append(("sensor", cod, niv, msg))
    from zoneinfo import ZoneInfo
    Z = ZoneInfo(ZONA_EST.get(str(codigo), "America/Santiago"))
    a_loc = lambda x: x.tz_localize("UTC").tz_convert(Z).tz_localize(None)
    a_utc = lambda x: pd.Timestamp(x).tz_localize(Z, ambiguous="NaT", nonexistent="shift_forward").tz_convert("UTC").tz_localize(None)
    W = A[(A["momento"] > t - pd.Timedelta(hours=12)) & (A["momento"] <= t)].dropna(subset=["T"]).sort_values("momento")
    if len(W) < 2:
        return out
    paso = W["momento"].diff().median() / pd.Timedelta(minutes=1)
    if len(W) * paso < 0.8 * 720:                 # menos del 80 % del período con datos: no se puede afirmar nada
        return out
    # La estación calcula sus extremas con muestras de segundos, por eso pueden quedar hasta ~1 °C más allá del mínimo/máximo de
    # los valores por minuto (es lo que ve el observador en pantalla). Tn12/Tx12 del minutario se usan solo si son plausibles
    # (más extremos que el valor por minuto, a menos de 1 °C): según la estación cambian a las 10 o a las 12 UTC y en la fila de
    # las 12:00 pueden traer todavía la extrema de ayer, así que se buscan en las 2 h previas y los 20 min siguientes.
    cerca_t = A[(A["momento"] > t - pd.Timedelta(hours=2)) & (A["momento"] <= t + pd.Timedelta(minutes=20))]
    for el, nom, minimo in EXTREMAS:
        x = v(o, el)
        fh = ((o.get(el) or {}).get("FechaHora"))
        if x is None:
            continue
        ser = float(W["T"].min() if minimo else W["T"].max())
        col = "Tn12" if minimo else "Tx12"
        ofi = None
        if (el, t.hour) in (("TnAM", 12), ("TxPM", 0)) and col in cerca_t:
            cand = [float(c) for c in cerca_t[col].dropna().unique() if (ser - 1.0 <= c <= ser + 0.05) if minimo] if minimo else \
                   [float(c) for c in cerca_t[col].dropna().unique() if ser - 0.05 <= c <= ser + 1.0]
            if cand:
                ofi = min(cand, key=lambda c: abs(c - x))   # la que calza mejor con lo anotado (si hay varias plausibles)
        hora_ofi = None
        # el «momento» de temperaturaExtremas viene en hora LOCAL de la estación (no UTC, aunque el servicio diga timezone UTC)
        of = [dict(x_, momento=a_utc(x_["momento"])) for x_ in (oficial or []) if x_["tipo"] == ("min" if minimo else "max")]
        of = [x_ for x_ in of if pd.notna(x_["momento"]) and t - pd.Timedelta(hours=12) < x_["momento"] <= t]
        if of:                                        # extrema oficial (resumen diario): manda sobre el minutario
            o_ = min(of, key=lambda x_: x_["valor"]) if minimo else max(of, key=lambda x_: x_["valor"])
            # se usa solo si es coherente con el minutario (la del día puede no cubrir todo el período de 12 h)
            if (o_["valor"] <= ser + 0.05 and o_["valor"] >= ser - 1.0) if minimo else (ser - 0.05 <= o_["valor"] <= ser + 1.0):
                ofi, hora_ofi = o_["valor"], o_["momento"]
        real = ofi if ofi is not None else ser
        # tolerancia: exacta frente a la extrema oficial; sin ella, unas décimas hacia afuera por las muestras de segundos
        if ofi is not None:
            ok = abs(round(x - real, 1)) <= TOL_EXT
        else:
            ok = (round(ser - 0.6, 1) <= x <= round(ser + 0.3, 1)) if minimo else (round(ser - 0.3, 1) <= x <= round(ser + 0.6, 1))
        fuente = "según el resumen diario oficial" if hora_ofi is not None else "según la extrema de la estación" if ofi is not None else "según el minutario"
        cerca_real = W.loc[(W["T"] - real).abs() <= max(0.05, abs(real - ser) + 0.05), "momento"]
        horas_real = f"{a_loc(hora_ofi):%H:%M}" if hora_ofi is not None else ", ".join(f"{a_loc(m):%H:%M}" for m in _agrupar(cerca_real))
        periodo = f"{a_loc(t - pd.Timedelta(hours=12)):%H:%M}–{a_loc(t):%H:%M}"
        d = round(x - real, 1)
        # 1) valor
        if not ok:
            nunca = (minimo and x < round(ser - 1.0, 1)) or (not minimo and x > round(ser + 1.0, 1))   # ni con muestras de segundos
            # ¿es la extrema del período anterior (la otra casilla) repetida? p. ej. la TxPM de ayer ingresada también como TxAM
            Wp = A[(A["momento"] > t - pd.Timedelta(hours=24)) & (A["momento"] <= t - pd.Timedelta(hours=12))].dropna(subset=["T"])
            otra = {"TnAM": "TnPM", "TxAM": "TxPM", "TnPM": "TnAM", "TxPM": "TxAM"}[el]
            rep = len(Wp) > 0 and abs(x - float(Wp["T"].min() if minimo else Wp["T"].max())) <= 0.6 and \
                  (x <= float(Wp["T"].min()) + 0.05 if minimo else x >= float(Wp["T"].max()) - 0.05)
            if rep:
                tp = Wp.loc[(Wp["T"] - x).abs() <= 0.6, "momento"]
                cuando = f" (a las {a_loc(tp.iloc[0]):%H:%M} local del período anterior)" if len(tp) else ""
                lin = "MNM" if minimo else "MAX"
                nota_rep = (f"Coincide con la {nom} de las últimas 24 h{cuando}, fuera del bloque de la {el}: probable lectura de "
                            f"«T 24H {lin}» en vez de «T 12H {lin}» en la pantalla de la estación, o lectura después de las {t:%H} UTC "
                            f"(la ventana de 12 h ya se corrió). ")
            else:
                nota_rep = ""
            add("SEXT", 2 if nunca or abs(d) > 0.5 else 1,
                (f"{el} {x} °C: la estación automática nunca {'bajó' if minimo else 'subió'} a ese valor en el período ({periodo} local); " if nunca
                 else f"{el} {x} °C, pero ") + f"la {nom} real fue {real:.1f} °C ({fuente}), cerca de las {horas_real}. " + nota_rep +
                f"Debería ir: {real:.1f} °C a las {horas_real.replace(', ', ' o ')}" + (" (el minutario empata en esas horas)" if ", " in horas_real and hora_ofi is None else ""))
        # 2) hora
        if not isinstance(fh, str) or not re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d", fh):
            continue
        tu = a_utc(fh[:16])
        if pd.isna(tu):
            continue
        if not (t - pd.Timedelta(hours=12) <= tu <= t):
            if str(codigo) != "270001":            # Isla de Pascua: el huso que usa el observador no es seguro
                add("SEXH", 1, f"{el} con hora {fh[11:16]} del {fh[8:10]}/{fh[5:7]}: queda fuera del período de la {nom} ({periodo} local). "
                    f"La {nom} real fue {real:.1f} °C cerca de las {horas_real}. Debería ir: {horas_real.replace(', ', ' o ')}")
            continue
        # si el valor real de la extrema se repite en varias horas del minutario (un solo decimal) y no hay hora oficial, no se puede saber
        # cuál es la que da el portal: no se avisa por la hora
        if hora_ofi is None and len(list(_agrupar(cerca_real))) > 1:
            continue
        # ±1 min: la hora de la extrema que muestra la estación (de sus muestras de segundos) puede caer en el minuto siguiente
        # o anterior al registro por minuto; esa diferencia no es un error
        if hora_ofi is not None:                  # con la hora oficial basta compararla (±1 min)
            rep = W[(W["momento"] - tu).abs() <= pd.Timedelta(minutes=1)]      # el valor se repitió a la hora anotada: también vale
            if ok and abs(tu - hora_ofi) > pd.Timedelta(minutes=1) and not (len(rep) and float((rep["T"] - x).abs().min()) <= 0.15):
                add("SEXH", 1, f"{el} {x} °C a las {fh[11:16]}: según el resumen diario oficial la {nom} fue a las {a_loc(hora_ofi):%H:%M}. "
                    f"Debería ir: {a_loc(hora_ofi):%H:%M}")
            continue
        cerca = W[(W["momento"] - tu).abs() <= pd.Timedelta(minutes=1)]
        if cerca.empty or not ok:                  # si el valor ya está mal, la alerta de valor trae la hora que corresponde
            continue
        en_hora = float(cerca["T"].iloc[int((cerca["T"] - x).abs().values.argmin())])   # el más parecido de esos minutos
        if abs(en_hora - x) > 0.5:
            donde = W.loc[(W["T"] - x).abs() <= 0.15, "momento"]
            otras = ", ".join(f"{a_loc(m):%H:%M}" for m in _agrupar(donde))
            add("SEXH", 2 if abs(en_hora - x) > 2 else 1, f"{el} {x} °C a las {fh[11:16]}: a esa hora la estación automática marcaba {en_hora:.1f} °C. "
                + (f"El valor {x} °C se registró a las {otras}. Debería ir: {otras.replace(', ', ' o ')}" if otras
                   else f"La {nom} real fue {real:.1f} °C cerca de las {horas_real}. Debería ir: {horas_real.replace(', ', ' o ')}"))
    # 3) extrema que cae en un bloque (AM 00–12 UTC o PM 12–00 UTC) y no se ingresó. Se evalúa con la observación de las 00 UTC,
    # cuando ya están los dos bloques del día local. Solo se avisa si la extrema NO fue reportada en su bloque: se busca en todas las
    # observaciones del bloque (y la hora siguiente), por valor (±0.6 °C) o porque su hora (FechaHora) cae dentro del bloque.
    if t.hour == 0 and hist is not None:
        Wm = A[(A["momento"] > t - pd.Timedelta(hours=24)) & (A["momento"] <= t - pd.Timedelta(hours=12))].dropna(subset=["T"])
        cub = lambda w: len(w) > 1 and len(w) * (w["momento"].diff().median() / pd.Timedelta(minutes=1)) >= 0.8 * 720

        def reportada(el, ini, fin, valor):
            for k, ob in hist.items():
                if not (ini < k <= fin + pd.Timedelta(hours=1)):
                    continue
                x_ = v(ob, el)
                if x_ is None:
                    continue
                fh_ = (ob.get(el) or {}).get("FechaHora")
                tu_ = a_utc(fh_[:16]) if isinstance(fh_, str) and re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d", fh_) else None
                if abs(x_ - valor) <= 0.6 or (tu_ is not None and pd.notna(tu_) and ini < tu_ <= fin):
                    return True
            return False

        if cub(Wm) and cub(W):
            t0 = t - pd.Timedelta(hours=24); t12 = t - pd.Timedelta(hours=12)
            mx_m, mx_t = float(Wm["T"].max()), float(W["T"].max())
            if mx_m > mx_t + 0.2 and not reportada("TxAM", t0, t12, mx_m):
                tm = Wm["momento"].iloc[int(Wm["T"].values.argmax())]
                add("SEXF", 1, f"Se dio una máxima AM ({mx_m:.1f} °C a las {a_loc(tm):%H:%M}), más alta que la de la tarde ({mx_t:.1f} °C), y no se ingresó. "
                    f"Debería ir: Tmax AM {mx_m:.1f} °C a las {a_loc(tm):%H:%M}")
            mn_m, mn_t = float(Wm["T"].min()), float(W["T"].min())
            if mn_t < mn_m - 0.2 and not reportada("TnPM", t12, t, mn_t):
                tn = W["momento"].iloc[int(W["T"].values.argmin())]
                add("SEXF", 1, f"Se dio una mínima PM ({mn_t:.1f} °C a las {a_loc(tn):%H:%M}), más baja que la de la mañana ({mn_m:.1f} °C), y no se ingresó. "
                    f"Debería ir: Tmin PM {mn_t:.1f} °C a las {a_loc(tn):%H:%M}")
    return out


NOM_EXT = {"TnAM": "Tmin AM", "TxAM": "Tmax AM", "TnPM": "Tmin PM", "TxPM": "Tmax PM"}


def nombre_ext(txt):
    """Nombres que ve el usuario: Tmax AM, Tmin AM, Tmax PM, Tmin PM (los códigos TxAM… son solo internos)."""
    return re.sub(r"\b(T[nx][AP]M)\b", lambda m: NOM_EXT[m.group(1)], txt)


def extremas(t, o, A, codigo, hist=None, oficial=None):
    return [(a, b, c, nombre_ext(d)) for a, b, c, d in _extremas(t, o, A, codigo, hist, oficial)]


TOL_TS_EXT = 0.05           # sin margen: un Ts por hora no puede quedar más allá de la extrema real (solo el redondeo a 1 decimal)


def ts_fuera_extremas(t, o, A, hist):
    """SEXC: un Ts ingresado en el período (12 h que cierran a las 00 y 12 UTC) más bajo que la mínima real o más alto que la máxima real
    del mismo período según la estación automática. Un Ts instantáneo no puede salirse de la mínima y la máxima del período."""
    out = []
    if t.hour not in (0, 12) or not hist or A is None or A.empty or "T" not in A:
        return out
    W = A[(A["momento"] > t - pd.Timedelta(hours=12)) & (A["momento"] <= t)].dropna(subset=["T"]).sort_values("momento")
    if len(W) < 2:
        return out
    paso = W["momento"].diff().median() / pd.Timedelta(minutes=1)
    if len(W) * paso < 0.8 * 720:
        return out
    mn, mx = float(W["T"].min()), float(W["T"].max())
    per = "AM" if t.hour == 12 else "PM"
    malos = []
    for k in range(0, 12):
        tk = t - pd.Timedelta(hours=k)
        h = hist.get(tk) if k else o
        x = v(h, "Ts") if h else None
        if x is None:
            continue
        if x < mn - TOL_TS_EXT:
            malos.append((tk, x, "bajo", mn, mn - x))
        elif x > mx + TOL_TS_EXT:
            malos.append((tk, x, "sobre", mx, x - mx))
    for tk, x, lado, real, d in sorted(malos):
        out.append(("sensor", "SEXC", 2, f"Ts {x:g} °C a las {tk:%H:%M} UTC: {'más bajo que la mínima' if lado == 'bajo' else 'más alto que la máxima'} real del período {per} "
                    f"({real:.1f} °C según la estación automática, {d:.1f} °C de diferencia). Un Ts no puede quedar fuera de las extremas del período: es un error de digitación"))
    return out[:3]


def _hm(o, el):
    fh = (o.get(el) or {}).get("FechaHora")
    return fh[11:16] if isinstance(fh, str) and re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d", fh) else None


def extremas_repetidas(t, o, hist):
    """La extrema ingresada (TnAM, TxAM, TnPM, TxPM) igual a la del día anterior: mismo valor, misma hora (al minuto) o ambos.
    Si coinciden valor y hora, solo avisa «ambos» (sospechoso); valor u hora solos son informativos (a veces es el tiempo).
    Compara con la misma extrema de los días previos (la misma hora UTC) y cuenta los días seguidos."""
    out = []
    if not hist:
        return out
    for el, nom, minimo in EXTREMAS:
        x, hm = v(o, el), _hm(o, el)
        if x is None:
            continue
        nv = nh = nb = 0
        sv = sh = sb = True
        for k in range(1, 8):
            p = hist.get(t - pd.Timedelta(hours=24 * k))
            xp = v(p, el) if p else None
            if xp is None:
                break
            hp = _hm(p, el)
            iv = abs(xp - x) < 0.05
            ih = hm is not None and hp is not None and hm == hp
            sv, sh, sb = sv and iv, sh and ih, sb and iv and ih
            nv, nh, nb = nv + sv, nh + sh, nb + sb
            if not (sv or sh):
                break
        dias = lambda n: "el día anterior" if n == 1 else f"los {n} días anteriores"
        if nb:
            out.append(("sensor", "SXRA", 1, f"{el} {x:g} °C a las {hm}: mismo valor y misma hora que {dias(nb)} ({nb + 1} días seguidos). "
                        f"Revisar si se copió la extrema del día anterior"))
            continue
        if nv:
            out.append(("sensor", "SXRV", 0, f"{el} {x:g} °C: mismo valor que {dias(nv)} ({nv + 1} días seguidos)" + (f"; la hora cambia ({hm})" if hm else "")
                        + ". Puede ser el tiempo; confirmar con la automática"))
        if nh:
            out.append(("sensor", "SXRH", 0, f"{el} {x:g} °C a las {hm}: misma hora (al minuto) que {dias(nh)} ({nh + 1} días seguidos); el valor cambia. "
                        "Puede ser casualidad; confirmar con la automática"))
    return [(a, b, c, nombre_ext(d)) for a, b, c, d in out]


def extremas_records(t, o, codigo, records):
    """La extrema ingresada (TnAM, TxAM, TnPM, TxPM) frente a los récords de la estación (qc/recordhist.py): RHA si supera la máxima o
    mínima de toda su historia (sospechoso: confirmar), RHM si supera el récord de ese mes (informativo)."""
    out = []
    if not records or str(codigo) not in records:
        return out
    import recordhist as RC
    for el, nom, minimo in EXTREMAS:
        x = v(o, el)
        if x is None:
            continue
        fh = (o.get(el) or {}).get("FechaHora")
        fecha = fh[:10] if isinstance(fh, str) and re.match(r"\d{4}-\d\d-\d\d", fh) else str(t)[:10]
        r = RC.comparar(records, codigo, fecha, minimo, x)
        if r:
            niv, txt = r
            out.append(("sensor", "RHA" if niv else "RHM", niv, nombre_ext(f"{el} {txt}")))
    return out


def records_pv(t, o, codigo, records, hist):
    """Precipitación (RRR6 y acumulado de 24 h del observador) y viento medio frente a los récords de la estación: RHP/RHV (sospechoso),
    RHPM/RHVM (récord del mes, informativo). records = {"p": …, "v": …}."""
    out = []
    if not records:
        return out
    import recordhist as RC
    fecha = str(t)[:10]
    rr = v(o, "RRR6", "RRR6")
    if rr is not None and records.get("p"):
        acc, n = rr, 1
        for k in (1, 2, 3):
            h = (hist or {}).get(t - pd.Timedelta(hours=6 * k))
            x = v(h, "RRR6", "RRR6") if h else None
            if x is not None:
                acc += x; n += 1
        for x, pal in ((acc if n == 4 else None, "acumulado de 24 h"), (rr, "RRR6")):
            r = RC.comparar_pp(records["p"], codigo, fecha, x) if x is not None else None
            if r:
                out.append(("sensor", "RHP" if r[0] else "RHPM", r[0], f"{pal} {r[1]}"))
                break
    ff = v(o, "VTO", "ff")
    if ff is not None and records.get("v"):
        r = RC.comparar_viento(records["v"], codigo, fecha, ff)
        if r:
            out.append(("sensor", "RHV" if r[0] else "RHVM", r[0], r[1][0].upper() + r[1][1:]))
    return out


def _agrupar(momentos, salto=10):
    """De una lista de minutos en que se repite un valor, deja el primero de cada racha (separadas por más de «salto» min)."""
    res, ant = [], None
    for m in sorted(momentos):
        if ant is None or (m - ant) > pd.Timedelta(minutes=salto):
            res.append(m)
        ant = m
    return res[:4]


# ======================================================================= columnas «Ingresado» y «Debería ir»
_EL_REGLA = {"STs": "Ts", "STd": "Td", "SHR": "HR", "SQFE": "QFE", "SQFF": "QFF", "SQNH": "QNH", "Sff": "ff", "Sffkmh": "ff", "Sdd": "dd"}
_U = {"Ts": "°C", "Td": "°C", "HR": "%", "QFE": "hPa", "QFF": "hPa", "QNH": "hPa", "ff": "kt", "dd": "°"}
_COMP_EL = {"Ts": ("Ts", None), "Td": ("Td", None), "HR": ("HR", None), "QFE": ("QFE", None), "QFF": ("QFF", None), "QNH": ("QNH", None),
            "ff": ("VTO", "ff"), "dd": ("VTO", "dd")}
_FMT = {"Ts": "{:.1f}", "Td": "{:.1f}", "HR": "{:.0f}", "QFE": "{:.1f}", "QFF": "{:.1f}", "QNH": "{:.1f}", "ff": "{:.0f}", "dd": "{:.0f}"}
_DESV = {"Ts": 1.5, "Td": 2.5, "HR": 12}


def _el_de(h):
    r = h["regla"]
    if r in _EL_REGLA:
        return _EL_REGLA[r]
    m = re.match(r"(Ts|Td|HR|QFE|QFF|QNH)\b", h.get("msg", ""))
    if m:
        return m.group(1)
    if re.match(r"viento anotado", h.get("msg", "")):
        return "ff"
    if re.match(r"dirección", h.get("msg", "")):
        return "dd"
    return None


def _valor_ref(el, t, A, hist, sg=None):
    """Valor de referencia de un elemento a la hora t: lo que marcó el sensor al minuto de la hora y, si no hay, la interpolación
    de las horas vecinas del observador. Devuelve (valor, fuente) o (None, None)."""
    e1, e2 = _COMP_EL[el]
    col = {"Ts": "T", "Td": "Td", "HR": "HR", "QFE": "P_est", "QFF": "P_mar", "QNH": "P_std", "ff": "ff10", "dd": "dd10"}[el]
    vecinas = []
    for k in (-1, 1, -2, 2):
        h_ = hist.get(t + pd.Timedelta(hours=k)) if hist else None
        x = v(h_, e1, e2) if h_ else None
        if x is not None:
            vecinas.append((k, x))
    interp = None
    ant = [x for k, x in vecinas if k < 0]; sig = [x for k, x in vecinas if k > 0]
    if ant and sig:
        interp = (ant[0] + sig[0]) / 2
    elif ant or sig:
        interp = (ant or sig)[0]
    sens = None
    if A is not None and len(A) and col in A:
        w = A[(A["momento"] > t - pd.Timedelta(minutes=15)) & (A["momento"] <= t)][col].dropna()
        if len(w):
            sens = float(w.iloc[-1]) + ((sg or {}).get(el, 0) if el in PRES else 0)
    if sens is not None and (interp is None or abs(sens - interp) <= 3 * (_DESV.get(el, 2))):
        return sens, "sensor"
    if interp is not None:
        return interp, "horas vecinas"
    return (sens, "sensor") if sens is not None else (None, None)


def campos(h, o, t, hist, A, sg=None):
    """Agrega a un hallazgo de observaciones «ingresado» y «deberia» (siempre que se puedan deducir): lo que anotó el observador y lo que
    debería ir, a partir del propio aviso, del sensor y de la secuencia de horas vecinas."""
    msg = h.get("msg", "")
    r = h["regla"]
    if r in ("C41", "C41H"):
        Ts, Td, HR = v(o, "Ts"), v(o, "Td"), v(o, "HR")
        h["ingresado"] = " · ".join(f"{n} {x:g}" for n, x in (("Ts", Ts), ("Td", Td), ("HR", HR)) if x is not None)
        refs = {el: _valor_ref(el, t, A, hist, sg)[0] for el in ("Ts", "Td", "HR")}
        val = {"Ts": Ts, "Td": Td, "HR": HR}
        dev = {el: abs(val[el] - refs[el]) / _DESV[el] for el in val if val[el] is not None and refs[el] is not None}
        mal = max(dev, key=dev.get) if dev and max(dev.values()) > 0.3 else None
        if mal:
            h["deberia"] = f"{mal} " + _FMT[mal].format(refs[mal]) + f" {_U[mal]}"
        elif r == "C41H" and Ts is not None and Td is not None and Td <= Ts:
            h["deberia"] = f"HR {hr_de(Ts, Td):.0f} % (o Td {td_de(Ts, HR):.1f} °C)" if HR else f"HR {hr_de(Ts, Td):.0f} %"
        elif r == "C41" and HR is not None and Ts is not None:
            h["deberia"] = f"Td {min(td_de(Ts, HR), Ts):.1f} °C (con la HR anotada)"
        return h
    if r in ("SRRR6", "E12", "E13") or (r == "E17" and msg.startswith("precipitación informada")):
        rr = v(o, "RRR6", "RRR6")
        tz = (o.get("RRR6") or {}).get("Traza")
        if rr is not None or tz:
            h["ingresado"] = "RRR6 traza" if tz and not rr else f"RRR6 {rr:g} mm"
        if A is not None and len(A) and "rr1m" in A:
            w = A[(A["momento"] > t - pd.Timedelta(hours=6)) & (A["momento"] <= t)]
            if len(w) >= 300 and not re.search(r"Debería ir:", msg):
                suma = float(w["rr1m"].fillna(0).sum())
                h["deberia"] = "RRR6 " + ("traza" if 0 < suma < 0.2 else f"{suma:.1f} mm") + " (pluviómetro automático, 6 h)"
        return h
    if r == "SPRE":
        ww = v(o, "WWSINOP", "ww")
        if ww is not None:
            h["ingresado"] = f"ww {ww:g}"
        return h
    el = _el_de(h)
    if el is None or el not in _COMP_EL:
        return h
    e1, e2 = _COMP_EL[el]
    x = v(o, e1, e2)
    if x is None:
        return h
    h.setdefault("ingresado", f"{el} {x:g} {_U[el]}")
    if not re.search(r"Debería ir:", msg):
        ref, fuente = _valor_ref(el, t, A, hist, sg)
        if ref is not None and abs(ref - x) > 1e-9:
            h["deberia"] = f"{el} " + _FMT[el].format(ref) + f" {_U[el]} ({'lo que marcó el sensor' if fuente == 'sensor' else 'según las horas vecinas'})"
    return h


# ======================================================================= ciclo
EXT_PP = {"SEXT", "SEXH", "SEXF", "SEXC", "SXRA", "SXRV", "SXRH", "RHA", "RHM", "RHP", "RHPM", "SRRR6", "SPRE", "E12", "E13", "E17"}     # extremas y precipitación



# ── Visor congelado ────────────────────────────────────────────────────────────────────────────────────────────
# Chillán 13/14-12-2026: el visor de la estación quedó pegado en lo que marcaba el 12-12 a las 22:39 y durante 17 horas se
# reportaron los mismos Ts, Td, HR, QFE, QFF y viento, mientras la automática seguía cambiando. El control lo veía como 5 a 10
# alertas sueltas por hora. Esta regla lo junta en una sola y busca de qué minuto salieron los valores.
VC_N = 3            # observaciones seguidas idénticas
VC_SALTO = 4        # horas máximas entre una observación y la siguiente (sirve también para sinópticas cada 3 h)
VC_CAMBIO = {"T": 1.0, "P_est": 1.0}      # la automática debe haber cambiado al menos esto en el tramo (°C, hPa)


def visor_congelado(t, o, hist, A=None):
    """Valores repetidos: una variable (o todas, visor congelado) igual en VC_N observaciones seguidas mientras la estación
    automática cambió de verdad. Chillán 13/14-12-2026 (todo pegado 17 h) y Diego Aracena 16-12-2026 (viento 00000 9 h con
    la automática entre 3 y 11 kt)."""
    VARS = {"Ts": (("Ts",), "T", 1.0, "°C"), "Td": (("Td",), "Td", 1.0, "°C"), "HR": (("HR",), "HR", 5.0, "%"),
            "QFE": (("QFE",), "P_est", 1.0, "hPa"), "QFF": (("QFF",), "P_mar", 1.0, "hPa"), "viento": (None, "ff10", 3.0, "kt")}
    def val(h, k):
        if k == "viento":
            dd, ff = v(h, "VTO", "dd"), v(h, "VTO", "ff")
            return None if ff is None else (0 if ff == 0 else dd, ff)
        return v(h, *VARS[k][0])
    prev = sorted((x for x in hist if x < t and hist[x]), reverse=True)
    rep = {}
    for k in VARS:
        x0 = val(o, k)
        if x0 is None:
            continue
        seq = [t]
        for x in prev:
            if seq[-1] - x > pd.Timedelta(hours=VC_SALTO) or val(hist[x], k) != x0:
                break
            seq.append(x)
        if len(seq) >= VC_N:
            rep[k] = (x0, seq)
    if not rep:
        return []
    todas = all(k in rep for k in ("Ts", "Td", "HR", "QFE", "QFF"))
    n = min(len(rep[k][1]) for k in ("Ts", "Td", "HR", "QFE", "QFF")) if todas else 0
    if todas and (n - VC_N) % 3:             # una alerta al completar VC_N y luego cada 3 más
        return []
    def cambio(k, ini):
        """(cambió de verdad, texto con lo que marcó la automática) o None si no hay minutario."""
        if A is None or A.empty:
            return None
        col, umbral, u = VARS[k][1], VARS[k][2], VARS[k][3]
        W = A[(A["momento"] >= ini - pd.Timedelta(minutes=15)) & (A["momento"] <= t)]
        if col not in W or not W[col].notna().any():
            return None
        lo, hi = float(W[col].min()), float(W[col].max())
        if k == "viento":
            x0 = rep[k][0]
            ok = (hi - lo >= umbral) or (x0[1] == 0 and lo >= umbral)      # calma anotada con viento sostenido
            return ok, f"viento de 10 min entre {lo:.0f} y {hi:.0f} kt"
        return hi - lo >= umbral, f"{k} entre {lo:.1f} y {hi:.1f} {u}"
    if todas:
        ini = min(rep[k][1][-1] for k in ("Ts", "Td", "HR", "QFE", "QFF"))
        Ts, Td, HR, QFE, QFF = (rep[k][0] for k in ("Ts", "Td", "HR", "QFE", "QFF"))
        txt = f"Ts {Ts} °C, Td {Td} °C, HR {HR:.0f} %, QFE {QFE} hPa, QFF {QFF} hPa"
        if "viento" in rep:
            dd, ff = rep["viento"][0]
            txt += f", viento {0 if not dd else dd:03.0f}°/{ff:.0f} kt"
        msg = f"{n} observaciones seguidas idénticas ({ini:%d/%m %H}–{t:%d/%m %H} UTC): {txt}"
        niv = 1
        c = [cambio(k, ini) for k in ("Ts", "QFE")]
        if any(x is not None for x in c):
            if not any(x and x[0] for x in c):
                return []                    # tiempo realmente estable: la automática tampoco cambió
            niv = 2
            msg += ", mientras la estación automática cambió (" + ", ".join(x[1] for x in c if x) + ")"
            B = A[A["momento"] < ini - pd.Timedelta(minutes=15)]
            if len(B) and {"T", "Td", "HR", "P_est"} <= set(B.columns):
                m = B[((B["T"] - Ts).abs() < 0.05) & ((B["Td"] - Td).abs() < 0.05) & ((B["HR"] - HR).abs() < 0.5) & ((B["P_est"] - QFE).abs() < 0.15)]
                if len(m):
                    msg += f". Esos valores son los que marcó la automática el {m['momento'].iloc[-1]:%d/%m a las %H:%M} UTC"
        msg += ". Probable visor o pantalla congelada: revisar el equipo y corregir las observaciones con el minutario"
        return [("sensor", "SVC", niv, msg)]
    # variables sueltas repetidas: además de que la automática cambie, el valor repetido tiene que NO calzar con ella en la
    # mayoría de las horas repetidas (si calza, es un valor estable bien leído: QFE 976 con la automática en 975,7–976,8)
    TOL = {"Ts": 0.5, "Td": 0.5, "HR": 5, "QFE": 0.5, "QFF": 0.5, "viento": 3}
    def no_calza(k, x0, x):
        W = A[(A["momento"] > x - pd.Timedelta(minutes=VENTANA)) & (A["momento"] <= x)][VARS[k][1]].dropna()
        if not len(W):
            return False
        y = x0[1] if k == "viento" else x0
        if k == "viento" and y == 0:
            return float(W.min()) >= 3       # calma anotada con viento sostenido (igual que la regla de calma)
        tol = TOL[k] + (0.5 if k != "viento" and float(y) == round(float(y)) else 0)   # algunas estaciones anotan enteros
        return float((W - y).abs().min()) > tol
    partes, niv = [], 0
    for k, (x0, seq) in rep.items():
        if (len(seq) - VC_N) % 3:
            continue
        c = cambio(k, seq[-1])
        if c is None or not c[0]:
            continue                         # sin minutario o la automática tampoco cambió
        mal = sum(no_calza(k, x0, x) for x in seq[:-1])     # sin contar la primera (de ahí se copió)
        if mal < max(2, (len(seq) - 1) * 2 // 3):
            continue
        if k == "viento":
            dd, ff = x0
            vt = "calma (00000)" if ff == 0 else f"{0 if not dd else dd:03.0f}{ff:02.0f} kt"
            partes.append(f"viento {vt} repetido en {len(seq)} observaciones ({seq[-1]:%d/%m %H}–{t:%d/%m %H} UTC) y la automática marcó {c[1]}")
        else:
            partes.append(f"{k} {x0} repetido en {len(seq)} observaciones ({seq[-1]:%d/%m %H}–{t:%d/%m %H} UTC) y la automática marcó {c[1]}")
        niv = 2
    if not partes:
        return []
    return [("sensor", "SVR", niv, "; ".join(partes) + ". Probable valor copiado de la observación anterior o lectura pegada: corregir con el minutario")]


def revisar(codigo, obs, A=None, horas=None, sat=None, horas_ext=None, oficial=None, records=None):
    """Revisa las horas indicadas (por defecto la última) de una estación. Devuelve lista de hallazgos.
    horas_ext: horas (contadas desde la última) en que se revisan además las extremas y la precipitación, más atrás de «horas»
    (para no perder lo de un fin de semana largo)."""
    if not obs:
        return []
    ts = sorted(obs)
    sel = ts[-(horas or 1):]
    ext = [t for t in ts if t not in set(sel) and horas_ext and t > ts[-1] - pd.Timedelta(hours=horas_ext)]
    out = []
    from satelite import sensorial as satelital
    sg = sesgos(obs, A)
    for el in PRES:                               # diferencia constante con la automática: informativo, una vez por estación y día
        if abs(sg.get(el, 0)) >= 0.5:
            out.append(dict(codigo=str(codigo), hora=str(ts[-1].normalize()), tipo="sensor", regla="SB" + el, nivel=0, revisado="no",
                            msg=f"{el} del observador difiere en forma constante {sg[el]:+.1f} hPa de la estación automática (diferencia propia: altura del sensor o de pista; ya se descuenta al comparar)"))
    for t in sel:
        o = obs[t]
        for tipo, cod, niv, msg in reglas_sistema(o) + codificacion(o) + evolucion(t, o, obs, A) + visor_congelado(t, o, obs, A) + frente_sensor(t, o, A, sg) + extremas(t, o, A, codigo, obs, oficial) + extremas_repetidas(t, o, obs) + ts_fuera_extremas(t, o, A, obs) + extremas_records(t, o, codigo, (records or {}).get("t")) + records_pv(t, o, codigo, records, obs) + satelital(t, o, sat):
            out.append(campos(dict(codigo=str(codigo), hora=str(t), tipo=tipo, regla=cod, nivel=niv, msg=msg, revisado="si" if o.get("_qa") else "no"), o, t, obs, A, sg))
    for t in ext:
        o = obs[t]
        for tipo, cod, niv, msg in evolucion(t, o, obs, A) + frente_sensor(t, o, A, sg) + extremas(t, o, A, codigo, obs, oficial) + extremas_repetidas(t, o, obs) + ts_fuera_extremas(t, o, A, obs) + extremas_records(t, o, codigo, (records or {}).get("t")) + records_pv(t, o, codigo, records, obs):
            if cod in EXT_PP:
                out.append(campos(dict(codigo=str(codigo), hora=str(t), tipo=tipo, regla=cod, nivel=niv, msg=msg, revisado="si" if o.get("_qa") else "no"), o, t, obs, A, sg))
    return una_por_dia(out)


REC_COD = ("RHA", "RHM", "RHP", "RHPM", "RHV", "RHVM")


def una_por_dia(out):
    """Los récords se repiten hora a hora cuando el valor sigue subiendo: deja uno por estación, día, elemento y tipo (el de la última hora, que
    es el valor más extremo), y si el día tiene récord de toda la historia no deja además el del mes del mismo elemento."""
    def clave(h):
        return (h["hora"][:10], " ".join(h["msg"].split(" ")[:2]))
    ult = {}
    for h in out:
        if h["regla"] in REC_COD:
            k = (h["regla"],) + clave(h)
            if k not in ult or h["hora"] > ult[k]["hora"]:
                ult[k] = h
    graves = {k[1:] for k in ult if k[0] in ("RHA", "RHP", "RHV")}
    res = []
    for h in out:
        if h["regla"] in REC_COD:
            k = (h["regla"],) + clave(h)
            if ult[k] is not h:
                continue
            if h["regla"] in ("RHM", "RHPM", "RHVM") and clave(h) in graves:
                continue
        res.append(h)
    return res
