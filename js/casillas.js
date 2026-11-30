/* Tabla de las casillas que ingresó el observador en las horas anteriores a una alerta (hasta 12 observaciones), con la hora
   de la alerta resaltada. Al pasar el mouse sobre un número se muestra qué significa (ww, W1/W2, nubes, N, fenómenos METAR…). */
(function(){
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);
const WW = {0: "Sin evolución de las nubes observada", 1: "Nubes disolviéndose o menos desarrolladas", 2: "Estado del cielo sin cambio", 3: "Nubes formándose o desarrollándose", 4: "Visibilidad reducida por humo", 5: "Calima", 6: "Polvo en suspensión", 7: "Polvo o arena levantados por el viento", 8: "Torbellinos de polvo o arena", 9: "Tormenta de polvo o arena a la vista",
  10: "Neblina (bruma)", 11: "Bancos de niebla poco profundos", 12: "Niebla poco profunda continua", 13: "Relámpagos sin trueno", 14: "Precipitación a la vista, no llega al suelo", 15: "Precipitación a la vista, lejana (más de 5 km)", 16: "Precipitación a la vista, cercana (menos de 5 km)", 17: "Tormenta sin precipitación", 18: "Turbonada", 19: "Tromba marina o embudo",
  20: "Llovizna reciente (no al momento)", 21: "Lluvia reciente", 22: "Nieve reciente", 23: "Lluvia y nieve reciente", 24: "Llovizna o lluvia engelante reciente", 25: "Chubasco de lluvia reciente", 26: "Chubasco de nieve reciente", 27: "Chubasco de granizo reciente", 28: "Niebla reciente", 29: "Tormenta reciente",
  30: "Tormenta de polvo/arena débil o moderada, disminuyendo", 31: "Tormenta de polvo/arena sin cambio", 32: "Tormenta de polvo/arena, comenzando", 33: "Tormenta de polvo/arena fuerte, disminuyendo", 34: "Tormenta de polvo/arena fuerte, sin cambio", 35: "Tormenta de polvo/arena fuerte, aumentando", 36: "Ventisca baja débil", 37: "Ventisca baja fuerte", 38: "Ventisca alta débil", 39: "Ventisca alta fuerte",
  40: "Niebla a distancia", 41: "Niebla en bancos", 42: "Niebla, cielo visible, se adelgaza", 43: "Niebla, cielo invisible, se adelgaza", 44: "Niebla, cielo visible, sin cambio", 45: "Niebla, cielo invisible, sin cambio", 46: "Niebla, cielo visible, se espesa", 47: "Niebla, cielo invisible, se espesa", 48: "Niebla con escarcha, cielo visible", 49: "Niebla con escarcha, cielo invisible",
  50: "Llovizna débil intermitente", 51: "Llovizna débil continua", 52: "Llovizna moderada intermitente", 53: "Llovizna moderada continua", 54: "Llovizna fuerte intermitente", 55: "Llovizna fuerte continua", 56: "Llovizna engelante débil", 57: "Llovizna engelante moderada o fuerte", 58: "Llovizna y lluvia débiles", 59: "Llovizna y lluvia moderadas o fuertes",
  60: "Lluvia débil intermitente", 61: "Lluvia débil continua", 62: "Lluvia moderada intermitente", 63: "Lluvia moderada continua", 64: "Lluvia fuerte intermitente", 65: "Lluvia fuerte continua", 66: "Lluvia engelante débil", 67: "Lluvia engelante moderada o fuerte", 68: "Lluvia y nieve débiles", 69: "Lluvia y nieve moderadas o fuertes",
  70: "Nevada débil intermitente", 71: "Nevada débil continua", 72: "Nevada moderada intermitente", 73: "Nevada moderada continua", 74: "Nevada fuerte intermitente", 75: "Nevada fuerte continua", 76: "Cristales de hielo", 77: "Granos de nieve", 78: "Cristales de nieve aislados", 79: "Gránulos de hielo",
  80: "Chubascos de lluvia débiles", 81: "Chubascos de lluvia moderados o fuertes", 82: "Chubascos de lluvia violentos", 83: "Chubascos de lluvia y nieve débiles", 84: "Chubascos de lluvia y nieve moderados o fuertes", 85: "Chubascos de nieve débiles", 86: "Chubascos de nieve moderados o fuertes", 87: "Chubascos de granizo menudo débiles", 88: "Chubascos de granizo menudo moderados o fuertes", 89: "Chubascos de granizo débiles",
  90: "Chubascos de granizo moderados o fuertes", 91: "Lluvia débil, tormenta en la hora anterior", 92: "Lluvia moderada o fuerte, tormenta en la hora anterior", 93: "Nieve o granizo débil, tormenta en la hora anterior", 94: "Nieve o granizo moderado o fuerte, tormenta en la hora anterior", 95: "Tormenta débil o moderada, con lluvia o nieve", 96: "Tormenta débil o moderada, con granizo", 97: "Tormenta fuerte, con lluvia o nieve", 98: "Tormenta con tormenta de polvo o arena", 99: "Tormenta fuerte con granizo"};
const WP = {0: "Nubosidad ≤ 1/2 todo el período", 1: "Nubosidad > 1/2 parte del período y ≤ 1/2 el resto", 2: "Nubosidad > 1/2 todo el período", 3: "Tormenta de arena, polvo o ventisca", 4: "Niebla o bruma", 5: "Llovizna", 6: "Lluvia", 7: "Nieve, o lluvia y nieve", 8: "Chubasco(s)", 9: "Tormenta (con o sin precipitación)"};
const CL = {0: "Sin nubes bajas", 1: "Cu de buen tiempo (poco desarrollo)", 2: "Cu de desarrollo moderado o fuerte", 3: "Cb sin yunque", 4: "Sc formado por extensión de Cu", 5: "Sc no formado por Cu", 6: "St o Fs (mal tiempo no)", 7: "Fs o Fc de mal tiempo", 8: "Cu y Sc a distinto nivel", 9: "Cb con yunque"};
const CM = {0: "Sin nubes medias", 1: "As delgado", 2: "As grueso o Ns", 3: "Ac delgado, un nivel", 4: "Ac en bancos lenticulares", 5: "Ac en bandas que invaden el cielo", 6: "Ac por extensión de Cu", 7: "Ac doble o con As/Ns", 8: "Ac con torres o flóculos", 9: "Ac de cielo caótico"};
const CH = {0: "Sin nubes altas", 1: "Ci en filamentos", 2: "Ci densos en copos", 3: "Ci densos de Cb", 4: "Ci en ganchos, extendiéndose", 5: "Ci o Cs que invaden el cielo, < 45° de altura", 6: "Ci o Cs que invaden el cielo, > 45° de altura", 7: "Cs que cubre todo el cielo", 8: "Cs que no invade el cielo", 9: "Cc solo o con Ci/Cs"};
const GEN = {0: "Ci (cirros)", 1: "Cc (cirrocúmulos)", 2: "Cs (cirroestratos)", 3: "Ac (altocúmulos)", 4: "As (altoestratos)", 5: "Ns (nimboestratos)", 6: "Sc (estratocúmulos)", 7: "St (estratos)", 8: "Cu (cúmulos)", 9: "Cb (cumulonimbos)", 10: "TCu (cúmulos congestus)"};
const FEN = {1: "DZ llovizna", 2: "RA lluvia", 3: "SN nieve", 4: "SG gránulos de nieve", 5: "IC cristales de hielo", 6: "PL hielo granulado", 7: "GR granizo", 8: "GS granizo pequeño", 9: "BR neblina", 10: "FG niebla", 11: "FU humo", 12: "VA ceniza volcánica", 13: "DU polvo", 14: "SA arena", 15: "HZ calima"};
const FSIG = {1: "DZ", 2: "RA", 3: "SN", 4: "SG", 5: "IC", 6: "PL", 7: "GR", 8: "GS", 9: "BR", 10: "FG", 11: "FU", 12: "VA", 13: "DU", 14: "SA", 15: "HZ", 16: "PO", 17: "SQ", 18: "FC", 19: "SS", 20: "DS"}, DSIG = {1: "MI", 2: "BC", 3: "DR", 4: "BL", 5: "SH", 6: "TS", 7: "FZ", 8: "PR"}, ISIG = {1: "-", 2: "", 3: "+", 4: "VC"};
const DTXT = {1: "MI baja", 2: "BC bancos", 3: "DR transportado por el viento a poca altura (< 2 m)", 4: "BL transportado por el viento a cierta altura (> 2 m)", 5: "SH chubasco(s)", 6: "TS tormenta", 7: "FZ engelante (superenfriado)", 8: "PR parcial (cubre una parte del aeródromo)"}, ITXT = {1: "débil (−)", 2: "moderada o sin intensidad", 3: "fuerte (+)", 4: "VC en la vecindad (8 a 16 km)"};
const RE_T = {1: "REFZDZ llovizna engelante", 2: "REFZRA lluvia engelante", 3: "REDZ llovizna moderada", 4: "RERA lluvia moderada", 5: "RESN nieve moderada", 6: "RESG granos de nieve (cinarra)", 7: "REPL hielo granulado", 8: "RESHRA chubasco de lluvia", 9: "RESHSN chubasco de nieve", 10: "RESHGR chubasco de granizo", 11: "RESHGS chubasco de granizo pequeño y/o nieve granulada", 12: "REBLSN ventisca alta", 13: "REDS tempestad de polvo", 14: "RESS tempestad de arena", 15: "RETS tormenta", 16: "REFC nubes de embudo (tornado o tromba marina)", 17: "REVA cenizas volcánicas"};
const FTXT = n => FEN[n] || (FSIG[n] ? FSIG[n] : "código " + n);
// texto claro del tiempo presente METAR de una observación (para el recuadro al pasar el mouse)
const metarClaro = (W, R) => { const rc = reClaro(R); if (!W) return rc; const n = x => (x == null || x === "SD" || x === "" ? null : +x);
  return [["IntProx", "DESC", ["FEN1", "FEN2", "FEN3"]], ["IntProx2", "DESC2", ["FEN12", "FEN22", "FEN32"]], ["IntProx3", "DESC3", ["FEN13", "FEN23", "FEN33"]]].map(([i, d, f]) => {
    const fe = f.map(k => n(W[k])).filter(x => x != null); if (!fe.length && n(W[d]) == null) return "";
    return [n(i) != null ? "intensidad " + (ITXT[n(i)] || n(i)) : "", n(d) != null ? "descriptor " + (DTXT[n(d)] || n(d)) : "", ...fe.map(FTXT)].filter(Boolean).join(" · "); }).filter(Boolean).concat(rc ? [rc] : []).join("\n"); };
// tiempo presente METAR como texto (p. ej. "-SHSN BR") a partir de las casillas FEN/DESC/IntProx
const reTxt = R => ["reWW", "reWW2", "reWW3"].map(k => R && R[k] != null && R[k] !== "SD" && R[k] !== "" ? (RE_T[+R[k]] || "RE?" + R[k]).split(" ")[0] : "").filter(Boolean).join(" ");
const reClaro = R => ["reWW", "reWW2", "reWW3"].map(k => R && R[k] != null && R[k] !== "SD" && R[k] !== "" ? "tiempo reciente " + (RE_T[+R[k]] || "código " + R[k]) : "").filter(Boolean).join("\n");
const metarTxt = (W, R) => { const re = reTxt(R); if (!W) return re; const n = x => (x == null || x === "SD" || x === "" ? null : +x);
  return [["IntProx", "DESC", ["FEN1", "FEN2", "FEN3"]], ["IntProx2", "DESC2", ["FEN12", "FEN22", "FEN32"]], ["IntProx3", "DESC3", ["FEN13", "FEN23", "FEN33"]]].map(([i, d, f]) => {
    const fe = f.map(k => n(W[k])).filter(x => x != null).map(x => FSIG[x] || "?" + x).join(""); if (!fe && n(W[d]) == null) return "";
    return (n(W[i]) != null ? ISIG[n(W[i])] || "" : "") + (n(W[d]) != null ? DSIG[n(W[d])] || "" : "") + fe; }).filter(Boolean).concat(re ? [re] : []).join(" "); };
const comp = c => /^FEN/.test(c) ? "FEN" : /^reWW\d?$/.test(c) ? "reWW" : /^DESC\d?$/.test(c) ? "DESC" : /^IntProx\d?$/.test(c) ? "IntProx" : /^C$|^C\d$/.test(c) ? "C" : /^Ns\d?$/.test(c) ? "Ns" : /^hshshs\d?$/.test(c) ? "hshshs" : c;
const SIG = {
  ww: n => WW[n] != null ? `ww ${n}: ${WW[n]}` : null, W1: n => WP[n] != null ? `W1 ${n}: ${WP[n]}` : null, W2: n => WP[n] != null ? `W2 ${n}: ${WP[n]}` : null,
  Cl: n => CL[n] != null ? `CL ${n}: ${CL[n]}` : null, Cm: n => CM[n] != null ? `CM ${n}: ${CM[n]}` : null, Ch: n => CH[n] != null ? `CH ${n}: ${CH[n]}` : null,
  C: n => GEN[n] != null ? `Tipo de nube: ${GEN[n]}` : null, N: n => n === 9 ? "N 9: cielo oscurecido" : `N ${n}: ${n} octas de cielo cubierto`, Ns: n => `Ns ${n}: ${n} octas en esta capa`,
  hshshs: n => `Base de la capa: ${n} (altura en pies, según SACLIM)`, VV: n => `Visibilidad: ${n} m`, DESC: n => `Descriptor METAR: ${DTXT[n] || "código " + n}`, IntProx: n => `Intensidad / proximidad METAR: ${ITXT[n] || "código " + n}`, reWW: n => RE_T[n] ? `Tiempo reciente METAR: ${RE_T[n]}` : `Tiempo reciente METAR código ${n}`, FEN: n => FEN[n] ? `Fenómeno METAR: ${FEN[n]}` : `Fenómeno METAR código ${n}`,
};
const NOMBRE = {WWSINOP: "ww", W1W2: "", VVSINOP: "VV", WWMETAR: "", N: "N", Nubes: "", CapaNube: "Capa"};
const ORDEN = ["WWSINOP", "W1W2", "a", "N", "Nubes", "CapaNube", "VVSINOP", "WWMETAR", "Ts", "Td", "HR", "QFE", "QFF", "QNH", "VTO", "RRR6", "TxAM", "TnAM", "TxPM", "TnPM"];
const tiene = (e, hora) => !!(e && e.cas && Object.keys(e.cas).length);
// casillas que intervienen en cada regla (columnas que se señalan); si no está en la lista se buscan nombres de casilla en el mensaje
const POR_REGLA = [[/^E14$/, ["ppp", "QFE"]], [/^E1[56]$/, ["a", "QFE"]], [/^E0[346]$/, ["ww", "Cl", "VV"]], [/^E0[78]$/, ["ww", "N"]], [/^E18$/, ["C", "hshshs"]], [/^S?B?Ts$|^STs/, ["Ts"]], [/^S?B?Td$/, ["Td"]], [/^S?B?HR$/, ["HR"]], [/QFE/, ["QFE"]], [/QFF/, ["QFF"]], [/QNH/, ["QNH"]], [/^Sff|^Sracha/, ["ff"]], [/^Sdd/, ["dd", "ff"]],
  [/^C41/, ["Ts", "Td", "HR"]], [/^SRRR6$|^E1[237]$/, ["RRR6", "Traza", "ww"]], [/^SPRE$/, ["ww"]], [/^C4[3-9]$|^C5[0-9]$/, ["FEN1", "reWW", "reWW2", "reWW3", "ww", "FEN12", "FEN13", "DESC", "DESC2", "DESC3", "IntProx", "IntProx2", "IntProx3", "Ts", "HR"]], [/^C0[147]$|^C35$/, ["ww", "VV", "FEN1", "FEN12", "FEN13"]], [/^C11$/, ["ww", "Cl"]], [/^C15$|^C19$/, ["N", "Ns", "Ns2", "Ns3", "Ns4"]],
  [/^C27$/, ["W1", "W2"]], [/^C32$|^C40$/, ["Cl", "C", "C2", "C3"]], [/^E01$|^E05$/, ["ww", "VV"]], [/^E09$/, ["QFE"]]];
function involucradas(regla, msg){
  const r = POR_REGLA.find(([re]) => re.test(regla)), s = new Set(r ? r[1] : []);
  if (/^SEX/.test(regla)){ const m = (msg || "").match(/T(min|max) (AM|PM)/); if (m) s.add((m[1] === "min" ? "Tn" : "Tx") + m[2]); else ["TxAM", "TnAM", "TxPM", "TnPM"].forEach(x => s.add(x)); }
  const pm = (msg || "").match(/^(Ts|Td|HR|QFE|QFF|QNH|ff|dd|RRR6|VV|N)\b/); if (pm) s.add(pm[1]);
  [["ww", /\bww\b/], ["W1", /\bW1\b/], ["W2", /\bW2\b/], ["Cl", /\bCL\b/], ["Cm", /\bCM\b/], ["Ch", /\bCH\b/], ["N", /\bN\b/], ["VV", /visibilidad|\bVV\b/i], ["RRR6", /RRR6|agua ca[ií]da/i], ["Traza", /traza/i], ["QFE", /QFE/], ["QFF", /QFF/], ["QNH", /QNH/], ["Ts", /\bTs\b|temperatura/i], ["Td", /\bTd\b|rocío/i], ["HR", /\bHR\b|humedad/i],
    ["dd", /direcci[oó]n|\bdd\b/i], ["ff", /viento|racha|\bff\b/i], ["Cl", /\bCl\b|nubes bajas/i], ["Cm", /nubes medias/i], ["Ch", /nubes altas/i], ["C", /capa|TCu|\bCb\b|\bCu\b|\bSc\b|\bSt\b|\bAc\b|\bAs\b|\bNs\b|\bCi\b|\bCs\b|\bCc\b/], ["Ns", /octas|capa/i], ["hshshs", /altura|base|hshshs/i],
    ["FEN1", /METAR|\bBR\b|\bFG\b|\bDZ\b|\bRA\b|\bHZ\b/], ["FEN12", /METAR/], ["FEN13", /METAR/]].forEach(([c, re]) => { if (re.test(msg || "")) s.add(c); });
  return s;
}
function tabla(cas, hora, msg, regla){
  const clave = hora.slice(0, 16).replace("T", " "), todos = Object.keys(cas).sort();
  let i = todos.indexOf(clave); if (i < 0) i = todos.filter(t => t <= clave).length - 1;
  if (i < 0 || todos[i] > clave && false) return `<p class="sgnota">La observación de ${clave.slice(8, 10)}/${clave.slice(5, 7)} ${clave.slice(11, 16)} ya no está en las casillas guardadas (se guardan las últimas ${todos.length} observaciones).</p>`;
  const exacta = todos[i] === clave, ts = todos.slice(Math.max(0, i - 8), i + 4), mal = involucradas(regla || "", msg);
  const cols = []; ORDEN.forEach(el => { const s = new Set(); ts.forEach(t => Object.keys((cas[t] || {})[el] || {}).forEach(c => s.add(c))); [...s].sort().forEach(c => cols.push([el, c])); });
  // capas, fenómenos METAR, descripciones e intensidades: solo las que traen dato; si ninguna lo trae se deja una sola columna del grupo
  const vacio = x => x == null || x === "SD" || x === "";
  const tiene_ = (el, c) => ts.some(t => !vacio(((cas[t] || {})[el] || {})[c]));
  const fam = (el, c) => el === "CapaNube" && /^(C|Ns|hshshs)\d?$/.test(c) ? "Capa " + c.replace(/\d$/, "") : /^FEN\d+$/.test(c) ? "FEN" : /^(DESC|IntProx)\d?$/.test(c) ? c.replace(/\d$/, "") : null;
  const visto = new Set(), cols2 = [];
  cols.forEach(([el, c]) => { const f = fam(el, c);
    if (f){ if (tiene_(el, c) || !visto.has(f)){ if (!tiene_(el, c) && cols.some(([e2, c2]) => fam(e2, c2) === f && tiene_(e2, c2))) return; cols2.push([el, c]); visto.add(f); } }
    else if (tiene_(el, c)) cols2.push([el, c]); });
  cols.length = 0; cols2.forEach(x => cols.push(x));
  if (!cols.length) return "";
  const rot = (el, c) => (NOMBRE[el] ? NOMBRE[el] + (/^(ww|VV|N)$/.test(c) ? "" : " ") : "") + (/^(ww|VV|N)$/.test(c) && NOMBRE[el] === c ? "" : c);
  const usado = (el, c) => (c.length > 2 && (msg || "").includes(c)) || (el === "WWSINOP" && /\bww\b/.test(msg || ""));
  // casillas de las que habla la alerta: juntas, a la izquierda; el resto, más tenue y a la derecha
  const inv = ([el, c]) => mal.has(c) || usado(el, c);
  let nInv = 0; if (cols.some(inv) && cols.some(x => !inv(x))){ const a_ = cols.filter(inv), b_ = cols.filter(x => !inv(x)); nInv = a_.length; cols.length = 0; a_.concat(b_).forEach(x => cols.push(x)); }
  const OFF = {E14: [-3], E15: [-3], E16: [-3], E20: [-1, 1]}, offs = /^E(0[1-9]|1[4-6]|18|19|20)$/.test(regla || "") ? (OFF[regla] || [-1]) : [];
  const cmp = new Set(offs.map(o => new Date(Date.parse(clave.replace(" ", "T") + ":00Z") + o * 3600e3).toISOString().slice(0, 16).replace("T", " ")));
  const sep = ix => nInv ? (ix === nInv ? "border-left:3px solid var(--oro);" : "") + (ix >= nInv ? "opacity:.55;" : "") : "";
  const algunaMal = cols.some(([el, c]) => mal.has(c) && ((cas[clave] || {})[el] || {})[c] != null);
  const filas = ts.map(t => `<tr data-t="${t}"${t === clave ? ' class="sgalerta"' : ""}><td style="white-space:nowrap"><b>${t.slice(8, 10)}/${t.slice(5, 7)} ${t.slice(11, 16)}</b></td><td style="white-space:nowrap;font-weight:700;cursor:help;text-decoration:underline dotted" title="${esc(metarClaro((cas[t] || {}).WWMETAR, (cas[t] || {}).reWW))}">${esc(metarTxt((cas[t] || {}).WWMETAR, (cas[t] || {}).reWW)) || "—"}</td>${cols.map(([el, c], ix) => {
    const x = ((cas[t] || {})[el] || {})[c], k = comp(c), f = SIG[k];
    const tt = x == null ? "" : typeof x === "number" && f ? (f(x) || "") : "";
    const comp_ = cmp.has(t) && mal.has(c) && x != null;
    const falla = t === clave && x != null && (mal.has(c) || (!algunaMal && el !== "Ts" && el !== "Td" && el !== "HR" && el !== "QFE" && el !== "QFF" && el !== "QNH")), est = (tt ? "cursor:help;text-decoration:underline dotted;" : "") + (falla ? "background:var(--err);color:#fff;font-weight:800;outline:2px solid var(--err);" : "") + (comp_ ? "outline:2px dashed var(--oro);background:color-mix(in srgb,var(--oro) 28%,transparent);font-weight:800;" : "");
    return `<td${comp_ ? ` title="${esc((tt ? tt + " · " : "") + "Casilla con la que se compara")}"` : tt ? ` title="${esc(tt)}"` : ""}${(est + sep(ix)) ? ` style="${est}${sep(ix)}"` : ""}>${x == null ? "—" : esc(x)}</td>`; }).join("")}</tr>`).join("");
  return `<div class="sgcas"><h4 style="margin:10px 0 4px">Casillas ingresadas por el observador · ${ts.length} observaciones alrededor de la alerta</h4>
    <div style="overflow-x:auto"><table class="sgtab"><tr><th>Hora UTC</th><th title="Tiempo presente del METAR, armado con IntProx, DESC y FEN" style="color:var(--oro)">METAR</th>${cols.map(([el, c]) => `<th title="${esc(el)} · ${esc(c)}" style="${usado(el, c) || mal.has(c) ? "color:var(--oro);" : ""}${sep(cols.findIndex(x => x[0] === el && x[1] === c))}">${esc(rot(el, c))}</th>`).join("")}</tr>${filas}</table></div>
    <p class="sgnota">La fila de la alerta va resaltada y las casillas cuestionadas en rojo; con borde dorado, la casilla con la que se compara (hora anterior o tres horas antes, según la regla); si la regla no apunta a una casilla concreta, se marcan todas las de codificación de esa hora. Se ocultan las casillas vacías. Pase el mouse sobre un número subrayado para ver qué significa.</p></div>`;
}
const f2 = t => t ? `${t.slice(8, 10)}/${t.slice(5, 7)} ${t.slice(11, 16)}` : "";
function cambios(e, hora){
  return "";        // sección «Cambios detectados en SACLIM» retirada (pedido del usuario)
  const clave = hora.slice(0, 16).replace("T", " "), L = (e && e.cambios || []).slice(-40).reverse();
  if (!L.length) return `<p class="sgnota">Cambios en SACLIM: ninguno detectado desde que se empezó a registrar (el sistema compara cada pasada con la anterior).</p>`;
  return `<h4 style="margin:10px 0 4px">Cambios detectados en SACLIM</h4><table class="sgtab"><tr><th>Detectado (UTC)</th><th>Observación</th><th>Casilla</th><th>Antes</th><th>Ahora</th></tr>${L.map(x =>
    `<tr${x.hora === clave ? ' class="sgalerta"' : ""}><td>${f2(x.visto)}</td><td>${f2(x.hora)}</td><td>${esc(x.el)} · ${esc(x.c)}</td><td>${x.antes == null ? "—" : esc(x.antes)}</td><td>${x.despues == null ? "(borrado)" : esc(x.despues)}</td></tr>`).join("")}</table>
    <p class="sgnota">Si la alerta es de una observación que aparece aquí, la corrección ya se leyó; la alerta se recalcula en la misma pasada.</p>`;
}
/* Imagen GOES-19 de la hora de la observación (NASA GIBS), con círculos de 10 y 30 km; clic en una fila de la tabla cambia la hora */
const GIBS = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/";
const SATC = {ir: {t: "Infrarrojo (día y noche)", id: "GOES-East_ABI_Band13_Clean_Infrared", niv: "GoogleMapsCompatible_Level6", z: 6, ext: "png", op: .8},
  geo: {t: "GeoColor (de noche: nubes bajas en celeste)", id: "GOES-East_ABI_GeoColor", niv: "GoogleMapsCompatible_Level7", z: 7, ext: "jpeg", op: 1},
  cira: {t: "Capas de nubes (CIRA)", cira: "cloud_layers_cira_clavr-x"},
  alt: {t: "Bajas · medias · altas (aprox. IR)", id: "GOES-East_ABI_Band13_Clean_Infrared", niv: "GoogleMapsCompatible_Level6", z: 6, ext: "png", op: .85, clases: true}};
/* Clases por temperatura del tope (banda 13): se decodifica cada píxel con la paleta oficial de GIBS */
const CLASES = [[-30, [236, 72, 153], "Altas (tope < −30 °C)"], [-10, [250, 204, 21], "Medias (−30 a −10 °C)"], [3, [56, 189, 248], "Bajas (−10 a 3 °C)"]];
let PALETA = null;
/* SLIDER (CIRA): disco completo de GOES-19 en la proyección del satélite; se ubica la estación con la fórmula de NOAA (GOES-R PUG) */
const G19 = {lon0: -75.2 * Math.PI / 180, H: 42164160, req: 6378137, rpol: 6356752.31414, e: 0.0818191910435, ext: 0.151872};
function escaneo(lat, lon){ const g = G19, la = lat * Math.PI / 180, lo = lon * Math.PI / 180;
  const pc = Math.atan(g.rpol ** 2 / g.req ** 2 * Math.tan(la)), rc = g.rpol / Math.sqrt(1 - g.e ** 2 * Math.cos(pc) ** 2);
  const sx = g.H - rc * Math.cos(pc) * Math.cos(lo - g.lon0), sy = -rc * Math.cos(pc) * Math.sin(lo - g.lon0), sz = rc * Math.sin(pc);
  return [(Math.asin(-sy / Math.hypot(sx, sy, sz)) + g.ext) / (2 * g.ext), (g.ext - Math.atan(sz / sx)) / (2 * g.ext)]; }
let ESCALA = 0;
const SL = p => "/api/slider?p=" + encodeURIComponent(p), TIEMPOS = {};
async function tiemposCira(prod){ if (TIEMPOS[prod]) return TIEMPOS[prod];
  for (const f of ["latest_times_5760.json", "latest_times.json"]){ try { const r = await fetch(SL(`json/goes-19/full_disk/${prod}/${f}`)); if (!r.ok) continue;
    const L = ((await r.text()).match(/\d{14}/g) || []).map(Number); if (L.length) return (TIEMPOS[prod] = L); } catch (e) {} }
  return []; }
async function dibujarCira(div, nota, e, t, prod){
  div.innerHTML = "Buscando la imagen de CIRA…";
  const L_ = await tiemposCira(prod), obj = +t.replace(/\D/g, "").slice(0, 12) * 100;
  const aMs = n => Date.UTC(+String(n).slice(0, 4), +String(n).slice(4, 6) - 1, +String(n).slice(6, 8), +String(n).slice(8, 10), +String(n).slice(10, 12)), m0 = aMs(obj);
  const ts = L_.map(n => [n, Math.abs(aMs(n) - m0)]).sort((a, b) => a[1] - b[1])[0];
  if (!ts || ts[1] > 40 * 6e4){ div.innerHTML = ""; nota.innerHTML = `<span style="color:var(--err)">CIRA no tiene esta hora</span> (SLIDER guarda solo los últimos días). Use los otros canales.`; return; }
  const ESC = [[3, 90, "≈ 360 km"], [3, 170, "≈ 700 km"], [2, 150, "≈ 1.200 km"], [1, 150, "≈ 2.400 km"]], [z, R, anchoTxt] = ESC[Math.min(ESC.length - 1, ESCALA)];
  const n = String(ts[0]), nt = 2 ** z, T = 678, W = T * nt, [cx, cy] = escaneo(e.lat, e.lon), px = cx * W, py = cy * W;
  const K = Math.max(1, Math.round(560 / (2 * R))), S = 2 * R * K, C0 = S / 2;
  const cv = document.createElement("canvas"); cv.width = cv.height = S; cv.style.cssText = "width:100%;max-width:520px;aspect-ratio:1;display:block;margin:auto;image-rendering:pixelated";
  const g = cv.getContext("2d"); g.imageSmoothingEnabled = false; g.fillStyle = "#000"; g.fillRect(0, 0, S, S); div.innerHTML = "";
  const bar = document.createElement("div"); bar.style.cssText = "display:flex;gap:6px;align-items:center;justify-content:center;margin-bottom:6px;font-size:12px";
  bar.innerHTML = `<button type="button" data-z="-1" style="font:700 14px inherit;width:34px;height:30px;border-radius:6px;border:1px solid var(--bd);background:none;color:inherit;cursor:pointer" title="Acercar">+</button><span>Ancho ${anchoTxt}</span><button type="button" data-z="1" style="font:700 14px inherit;width:34px;height:30px;border-radius:6px;border:1px solid var(--bd);background:none;color:inherit;cursor:pointer" title="Alejar">−</button>`;
  bar.querySelectorAll("button").forEach(b => { const nz = ESCALA + +b.dataset.z; b.disabled = nz < 0 || nz > ESC.length - 1; b.style.opacity = b.disabled ? .4 : 1; b.addEventListener("click", () => { ESCALA = nz; dibujarCira(div, nota, e, t, prod); }); });
  div.appendChild(bar); div.appendChild(cv);
  const x0 = px - R, y0 = py - R, carg = [];
  for (let ty = Math.floor(y0 / T); ty <= Math.floor((py + R) / T); ty++) for (let tx = Math.floor(x0 / T); tx <= Math.floor((px + R) / T); tx++){
    const p = `imagery/${n.slice(0, 4)}/${n.slice(4, 6)}/${n.slice(6, 8)}/goes-19---full_disk/${prod}/${n}/${String(z).padStart(2, "0")}/${String(ty).padStart(3, "0")}_${String(tx).padStart(3, "0")}.png`;
    carg.push(new Promise(ok => { const im = new Image(); im.onload = () => { g.imageSmoothingEnabled = false; g.drawImage(im, (tx * T - x0) * K, (ty * T - y0) * K, T * K, T * K); ok(1); }; im.onerror = () => ok(0); im.src = SL(p); })); }
  const bien = (await Promise.all(carg)).filter(Boolean).length;
  const kmPx = r => { const [ax, ay] = escaneo(e.lat + r / 111.2, e.lon); return Math.hypot((ax - cx) * W, (ay - cy) * W); };
  const anillo = (r, d, col, w) => { g.setLineDash(d); g.beginPath(); g.arc(C0, C0, r, 0, 2 * Math.PI); g.lineWidth = w + 2.5; g.strokeStyle = "rgba(0,0,0,.85)"; g.stroke(); g.beginPath(); g.arc(C0, C0, r, 0, 2 * Math.PI); g.lineWidth = w; g.strokeStyle = col; g.stroke(); };
  if (ESCALA >= 2) anillo(kmPx(100) * K, [6, 6], "#fff", 1.5);
  anillo(kmPx(30) * K, [10, 7], "#ff3b30", 2.5); anillo(kmPx(10) * K, [], "#ff3b30", 2.5);
  g.setLineDash([]); g.beginPath(); g.arc(C0, C0, 3.5, 0, 2 * Math.PI); g.fillStyle = "#ff3b30"; g.fill(); g.lineWidth = 2; g.strokeStyle = "#fff"; g.stroke();
  const hh = `${n.slice(8, 10)}:${n.slice(10, 12)}`;
  nota.innerHTML = (bien ? `Capas de nubes (algoritmo CLAVR-x de NOAA/CIRA) a las ${hh} UTC: separa nubes <b>bajas, medias y altas</b> según la altura del tope; colores según la leyenda de <a href="https://slider.cira.colostate.edu/?sat=goes-19&sec=full_disk&p[0]=${prod}" target="_blank" rel="noopener">SLIDER</a>. Vista del satélite (no es mapa): norte arriba aproximado.` : `<span style="color:var(--err)">No se pudo cargar la imagen de CIRA.</span>`) + " Fuente: NOAA/CIRA RAMMB SLIDER. Círculos de 10 y 30 km; clic en una fila para otra hora.";
}
async function paleta(){
  if (PALETA) return PALETA;
  for (const u of ["https://gibs.earthdata.nasa.gov/colormaps/v1.3/GOES-East_ABI_Band13_Clean_Infrared.xml", "https://gibs.earthdata.nasa.gov/colormaps/v1.3/Clean_Longwave_Infrared_Window_Band.xml", "https://gibs.earthdata.nasa.gov/colormaps/v1.0/Clean_Longwave_Infrared_Window_Band.xml"]){
    try { const r = await fetch(u); if (!r.ok) continue; const x = new DOMParser().parseFromString(await r.text(), "text/xml"), m = new Map();
      x.querySelectorAll("ColorMapEntry").forEach(e => { const rgb = e.getAttribute("rgb"); if (!rgb || e.getAttribute("transparent") === "true") return;
        const n = ((e.getAttribute("value") || "") + " " + (e.getAttribute("label") || "")).match(/-?\d+(\.\d+)?/); if (!n) return;
        let v = +n[0]; if (v > 100) v -= 273.15; m.set(rgb.replace(/\s/g, ""), v); });
      if (m.size > 20) return (PALETA = m); } catch (e) {}
  }
  throw new Error("sin paleta");
}
function capaClases(url, opc){
  const G = L.GridLayer.extend({createTile(co, hecho){ const c = document.createElement("canvas"); c.width = c.height = 256;
    const img = new Image(); img.crossOrigin = "anonymous";
    img.onload = () => { try { const g = c.getContext("2d"); g.drawImage(img, 0, 0); const d = g.getImageData(0, 0, 256, 256), a = d.data;
        for (let i = 0; i < a.length; i += 4){ if (!a[i + 3]){ continue; } const T = PALETA.get(a[i] + "," + a[i + 1] + "," + a[i + 2]);
          const k = T == null ? null : CLASES.find(([lim]) => T < lim); if (!k){ a[i + 3] = 0; continue; } a[i] = k[1][0]; a[i + 1] = k[1][1]; a[i + 2] = k[1][2]; a[i + 3] = 200; }
        g.putImageData(d, 0, 0); hecho(null, c); } catch (e){ hecho(e, c); } };
    img.onerror = () => hecho(new Error("tesela"), c);
    img.src = L.Util.template(url, {z: co.z, x: co.x, y: co.y});
    return c; }});
  return new G(opc);
}
const SAT_REGLA = /^SAT|^E0[3-8]$|^C1[159]$|^C0[147]$|^C3[25]$|^C40$/;
function satelite(cont, e, hora, regla){
  if (!window.L || !e || e.lat == null || e.lon == null) return;
  const box = document.createElement("div"); box.className = "sgsat";
  box.innerHTML = `<h4 style="margin:12px 0 4px">Satélite GOES-19 sobre la estación · <span class="sgsath"></span></h4>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">${Object.entries(SATC).map(([k, c], i) => `<button type="button" data-c="${k}" class="sgsatb" style="font:600 12px inherit;padding:4px 10px;border-radius:6px;border:1px solid var(--bd);background:${i ? "none" : "var(--oro)"};color:${i ? "inherit" : "#000"};cursor:pointer">${esc(c.t)}</button>`).join("")}</div>
    <div class="sgsatm" style="height:320px;border-radius:8px;overflow:hidden;border:1px solid var(--bd)"></div><div class="sgsatc" style="display:none"></div>
    <p class="sgnota sgsatn"></p>`;
  cont.appendChild(box);
  const mapa = L.map(box.querySelector(".sgsatm"), {attributionControl: true, zoomControl: true}).setView([e.lat, e.lon], 9);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 12, attribution: "© OpenStreetMap"}).addTo(mapa);
  mapa.createPane("sat").style.zIndex = 350; mapa.createPane("ref").style.zIndex = 450;
  [[30, "6 6"], [10, ""]].forEach(([r, d]) => L.circle([e.lat, e.lon], {pane: "ref", radius: r * 1000, color: "#ff3b30", weight: 2, dashArray: d, fill: false}).bindTooltip(r + " km").addTo(mapa));
  L.circleMarker([e.lat, e.lon], {pane: "ref", radius: 5, color: "#fff", weight: 2, fillColor: "#ff3b30", fillOpacity: 1}).addTo(mapa);
  let capa = null, canal = "ir", t = hora.slice(0, 16).replace(" ", "T"), desfase = 0;
  const nota = box.querySelector(".sgsatn"), th = box.querySelector(".sgsath");
  const dibujar = () => {
    if (capa) mapa.removeLayer(capa);
    const c0 = SATC[canal], mapaDiv = box.querySelector(".sgsatm"), ciraDiv = box.querySelector(".sgsatc");
    mapaDiv.style.display = c0.cira ? "none" : ""; ciraDiv.style.display = c0.cira ? "" : "none"; if (!c0.cira) setTimeout(() => mapa.invalidateSize(), 30);
    if (c0.cira){ capa = null; th.textContent = `${t.slice(8, 10)}/${t.slice(5, 7)} ${t.slice(11, 16)} UTC`; dibujarCira(ciraDiv, nota, e, t, c0.cira); return; }
    const c = c0, ms = Date.parse(t + ":00Z") - (desfase || 0) * 6e5, iso = new Date(ms).toISOString().slice(0, 19) + "Z";
    th.textContent = `${t.slice(8, 10)}/${t.slice(5, 7)} ${t.slice(11, 16)} UTC`;
    if (Date.now() - ms > 88 * 864e5){ nota.innerHTML = "NASA GIBS guarda GOES solo ~90 días: para esta fecha use Precipitación → Verificar → «GOES original (NOAA)»."; capa = null; return; }
    let ok = 0, mal = 0;
    const url = `${GIBS}${c.id}/default/${iso}/${c.niv}/{z}/{y}/{x}.${c.ext}`, op = {pane: "sat", maxNativeZoom: c.z, maxZoom: 12, opacity: c.op, attribution: "NASA GIBS · NOAA GOES-19"};
    if (c.clases && !PALETA){ nota.textContent = "Cargando paleta de temperaturas…"; paleta().then(dibujar, () => { nota.innerHTML = `<span style="color:var(--err)">No se pudo leer la paleta de GIBS: use Infrarrojo.</span>`; }); return; }
    capa = (c.clases ? capaClases(url, op) : L.tileLayer(url, op)).addTo(mapa);
    const info = () => { nota.innerHTML = (mal && !ok ? `<span style="color:var(--err)">sin imagen para esa hora</span>` : `Imagen de las ${new Date(Date.parse(t + ":00Z") - desfase * 6e5).toISOString().slice(11, 16)} UTC`) + " · círculos de 10 y 30 km (los que usa la regla). Clic en una fila de la tabla para ver otra hora." + (canal === "ir" ? " Infrarrojo: gris = superficie tibia (suelo o nube baja); colores = nubes frías." : canal === "alt" ? " " + CLASES.map(([, c, t]) => `<span style="display:inline-block;width:10px;height:10px;background:rgb(${c});border-radius:2px;vertical-align:-1px"></span> ${t}`).join(" · ") + ". Estimado por la temperatura del tope: una nube baja muy tibia (niebla, estratos de costa) puede no aparecer; confírmela con GeoColor." : " GeoColor de noche: nubes bajas y niebla en celeste, nubes altas en blanco."); };
    capa.on("tileload", () => { ok++; info(); }); capa.on("tileerror", () => { mal++; info(); if (!ok && mal >= 4 && (desfase || 0) < 3){ desfase = (desfase || 0) + 1; dibujar(); } }); info(); };
  box.querySelectorAll(".sgsatb").forEach(b => b.addEventListener("click", () => { canal = b.dataset.c;
    desfase = 0; box.querySelectorAll(".sgsatb").forEach(x => { const on = x === b; x.style.background = on ? "var(--oro)" : "none"; x.style.color = on ? "#000" : "inherit"; }); dibujar(); }));
  cont.querySelectorAll(".sgcas tr[data-t]").forEach(tr => { tr.style.cursor = "pointer"; tr.addEventListener("click", () => {
    t = tr.dataset.t.replace(" ", "T"); desfase = 0; cont.querySelectorAll(".sgcas tr[data-t]").forEach(x => x.style.boxShadow = x === tr ? "inset 3px 0 0 var(--oro)" : ""); dibujar(); }); });
  setTimeout(() => { mapa.invalidateSize(); dibujar(); }, 50);
}
function abrir(cont, e, hora, msg, regla){
  const d = document.createElement("div"); d.innerHTML = (e && e.cas ? tabla(e.cas, hora, msg, regla) : "") + (e ? cambios(e, hora) : "");
  if (!e || !e.cas) d.innerHTML = `<p class="sgnota">No hay casillas guardadas para esta estación (se llenan en la próxima pasada del control).</p>`;
  cont.appendChild(d);
  if (SAT_REGLA.test(regla || "")) try { satelite(d, e, hora, regla); } catch (err) { console.warn("satélite", err); }
}
window.CAS = {abrir, tiene, SIG, comp};
})();
