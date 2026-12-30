/* Boletín diario: revisión del Informe Climatológico Diario Nacional (RE5008) frente a la estación automática,
   lo ingresado por el observador y el boletín del día anterior. La revisión la hace qc/boletin.py entre las 10:00 y
   las 13:00 hora local (cada 30 min); aquí solo se muestra, con la misma forma del boletín. */
(function(){
const $ = s => document.querySelector(s);
const COLS = ["tn", "tn_h", "tx", "tx_h", "rr24", "acum", "ant", "normal_f", "defsup", "normal_a"];
const NCOL = {tn: "T. Mínima", tn_h: "Hora de la mínima", tx: "T. Máxima ayer", tx_h: "Hora de la máxima", rr24: "Agua caída 24 h", acum: "A la fecha",
  ant: "Año pasado", normal_f: "Normal a la fecha", defsup: "Déf/Sup", normal_a: "Normal anual"};
const NIV = {err: 0, warn: 1, info: 2};
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);
let clave = () => "", B = null, selFila = null, modo = "bol";
// modo «ext» = Boletín extendido: estaciones DMC con observador que no salen en el informe (solo mínima, máxima y agua caída 24 h)
const cols = () => modo === "ext" ? COLS.slice(0, 5) : COLS;

function init(fclave){
  clave = fclave || clave;
  const s = $("#bol"); if (s.dataset.ok) return; s.dataset.ok = 1;
  const hoy = new Date(Date.now() - 3 * 3600e3).toISOString().slice(0, 10);
  s.innerHTML = `<div class="htools"><span class="bmodo"><button data-modo="bol" class="on">Boletín</button><button data-modo="ext">Boletín extendido</button></span><button id="bAnt">◀</button><input type="date" id="bDia" value="${hoy}"><button id="bSig">▶</button>
    <span class="tag" id="bRev" style="border-color:var(--oro);color:var(--oro)">—</span><button id="bXls">⬇ Excel con marcas</button></div>
    <div id="bOut"><p style="color:var(--mu)">Cargando…</p></div>`;
  const mover = k => { const d = new Date($("#bDia").value + "T12:00Z"); d.setUTCDate(d.getUTCDate() + k); $("#bDia").value = d.toISOString().slice(0, 10); cargar(); };
  $("#bAnt").addEventListener("click", () => mover(-1)); $("#bSig").addEventListener("click", () => mover(1));
  $("#bDia").addEventListener("change", cargar); $("#bXls").addEventListener("click", excel);
  s.querySelectorAll("[data-modo]").forEach(b => b.addEventListener("click", () => {
    if (modo === b.dataset.modo) return; modo = b.dataset.modo;
    s.querySelectorAll("[data-modo]").forEach(x => x.classList.toggle("on", x === b)); cargar();
  }));
  s.addEventListener("click", async ev => {
    let mk = ev.target.closest("button[data-bm]");           // «Correcto / sin efecto» y «Resuelto»: quitan la marca y quedan registradas
    const tq = !mk && ev.target.closest("td[data-bq]");        // clic en la celda marcada: abre la tarjeta de esa marca y deja el cursor en el campo del valor u hora
    if (tq){
      selFila = tq.dataset.est; pintar();
      const inp = document.querySelector(`#bol .bv[data-est="${CSS.escape(tq.dataset.est)}"][data-col="${CSS.escape(tq.dataset.col)}"]`);
      if (inp){ inp.scrollIntoView({block: "nearest"}); inp.focus(); inp.select(); }
      return;
    }
    if (mk){
      ev.stopPropagation(); if (mk.disabled) return; mk.disabled = true;
      const id = `b|${B.dia}|${mk.dataset.est}|${mk.dataset.col}`;
      let valor = null, accion = mk.dataset.bm;
      if (accion === "guardar"){           // valor u hora correctos escritos en el campo de la tarjeta
        const inp = mk.parentElement.querySelector(".bv"), er = mk.parentElement.querySelector(".berr");
        valor = normalizar(mk.dataset.col, inp.value);
        if (valor == null){ er.textContent = /_h$/.test(mk.dataset.col) ? "Escriba la hora como hh:mm" : "Escriba un número (o S/P)"; inp.focus(); mk.disabled = false; return; }
        accion = "resuelto";
      }
      try {
        const r = await fetch("/api/revision", {method: "POST", headers: {"x-clave": clave(), "content-type": "application/json"},
          body: JSON.stringify({dia: B.dia, id, v: accion, msg: mk.dataset.msg, valor})});
        if (!r.ok) throw new Error(r.status);
      } catch (e){ mk.disabled = false; mk.textContent = "No se pudo guardar"; return; }
      cargar(false, true); return;
    }
    if (ev.target.closest(".bm")) return;                         // clic en el campo o entre los botones: no cambiar la fila elegida
    const f = ev.target.closest("[data-f]"); if (!f) return;
    selFila = selFila === f.dataset.f ? null : f.dataset.f; pintar();
    const t = document.querySelector(`#bol tbody tr[data-f="${CSS.escape(selFila || "")}"]`); t && t.scrollIntoView({block: "nearest"});
  });
  s.addEventListener("keydown", ev => { if (ev.key === "Enter" && ev.target.classList.contains("bv")){ ev.preventDefault(); const g = ev.target.parentElement.querySelector('button[data-bm="guardar"]'); g && g.click(); } });
  cargar(true);
}

async function cargar(ultimo, mantener){
  if (!mantener) $("#bOut").innerHTML = `<p style="color:var(--mu)">Cargando…</p>`;
  try {
    const q = new URLSearchParams(); if (!ultimo) q.set("dia", mantener && B ? B.dia : $("#bDia").value); if (modo === "ext") q.set("tipo", "ext");
    const r = await fetch("/api/boletin" + (q.toString() ? "?" + q : ""), {headers: {"x-clave": clave()}, cache: "no-store"});
    if (r.status === 401){ $("#bOut").innerHTML = `<p style="color:#eb5757">Clave incorrecta.</p>`; return; }
    B = await r.json(); if (ultimo && B.dia) $("#bDia").value = B.dia;
  } catch (e){ $("#bOut").innerHTML = `<p style="color:#eb5757">No se pudo cargar (${esc(e.message)}).</p>`; return; }
  if (!mantener) selFila = null; pintar();
}

// Valor u hora escritos por la persona → texto normalizado para guardar, o null si no es válido.
const COLS_NUM = ["tn", "tx", "acum", "ant", "normal_f", "normal_a", "defsup", "rr24"];
function normalizar(col, t){
  t = String(t ?? "").trim().replace(",", "."); if (!t) return null;
  if (/_h$/.test(col)){ const m = /^(\d{1,2})[:h]?(\d{2})$/i.exec(t); return m && +m[1] < 24 && +m[2] < 60 ? `${m[1].padStart(2, "0")}:${m[2]}` : null; }
  if ((col === "rr24" || col === "ant") && /^s\/?p$/i.test(t)) return "S/P";
  if (!/^-?\d+(\.\d+)?$/.test(t) || !COLS_NUM.includes(col)) return null;
  return parseFloat(t).toFixed(1);
}
// valor sugerido por el control (el «real probable» o «debería ir» del aviso), listo para el campo
function sugerido(x){
  const r = x.real; if (!r) return "";
  if (/_h$/.test(x.col)) return r.hora || (typeof r.valor === "string" && /:/.test(r.valor) ? r.valor : "");
  return typeof r.valor === "number" ? r.valor.toFixed(1) : r.valor == null ? "" : String(r.valor);
}
// Texto para mostrar: los boletines guardados antes de la corrección traen «Debería ir: x Debería ir: x». El texto original
// (data-msg) no se toca: es el que se guarda en la marca y con el que se reconoce el aviso.
const limpio = t => String(t ?? "").replace(/(Debería ir|Probable): ([^()]*?) \1: /g, "$1: ");
function marcasFila(f){ return Object.entries(f.marcas || {}).filter(([, m]) => m.nivel !== "info" || m.msg); }
function pintar(){
  if (!B || B.vacio){
    $("#bRev").textContent = "sin revisión";
    $("#bOut").innerHTML = modo === "ext" ? `<p style="color:var(--mu)">No hay boletín extendido para el ${esc(B ? B.dia : $("#bDia").value)}. Se arma desde las 07:00 hora local, cada 30 minutos, con lo ingresado por el observador; se guarda desde el 30 de diciembre de 2026.</p>` : `<p style="color:var(--mu)">No hay revisión del boletín para el ${esc(B ? B.dia : $("#bDia").value)}. El boletín se revisa desde las 07:00 hora local, cada 30 minutos, a medida que el portal lo va llenando; las revisiones se guardan desde el 9 de noviembre de 2026.</p>`; return;
  }
  const ps = B.pasadas || [];
  $("#bRev").textContent = `Revisado ${ps.length ? ps[ps.length - 1] : ""} hora local` + (ps.length > 1 ? ` · ${ps.length} pasadas (${ps[0]}–${ps[ps.length - 1]})` : "");
  let nErr = 0, nWarn = 0, limpias = 0;
  B.filas.forEach(f => { const m = marcasFila(f); nErr += m.filter(x => x[1].nivel === "err").length; nWarn += m.filter(x => x[1].nivel === "warn").length; if (!m.some(x => x[1].nivel !== "info")) limpias++; });
  const conLluvia = B.filas.filter(f => /^\d/.test(f.v.rr24) && parseFloat(f.v.rr24) > 0).length;
  const celda = (f, c) => {
    const m = (f.marcas || {})[c], val = f.v[c], cls = ["n"]; if (c === "tn") cls.push("tn"); if (c === "tx") cls.push("tx");
    if (m) cls.push(m.nivel);
    const quitable = m && (m.nivel === "err" || m.nivel === "warn");
    return `<td class="${cls.join(" ")}${quitable ? " bq" : ""}"${m && m.msg ? ` title="${esc(limpio(m.msg))}${quitable ? "\n(Clic en la celda: escribir el valor u hora correctos, o quitar la marca)" : ""}"` : ""}${quitable ? ` data-bq="1" data-est="${esc(f.nombre)}" data-col="${esc(c)}" data-msg="${esc(m.msg || "")}"` : ""}>${esc(val)}${m && m.sub ? `<small>${esc(m.sub)}</small>` : ""}</td>`;
  };
  const sep = t => `<tr class="bsep"><td colspan="${cols().length + 2}">${t}</td></tr>`;
  const filas = B.filas.map((f, i) => {
    const titulo = modo !== "ext" ? "" : (f.grupo !== (B.filas[i - 1] || {}).grupo ? sep(f.grupo === "sin" ? "Sin datos en línea · revisión por coherencia de lo que anotó el observador (Ts horaria, bloque de la extrema, RRR6 y ww)" : "En línea · revisión contra la estación automática") : "");
    const m = marcasFila(f), e = m.filter(x => x[1].nivel === "err").length, w = m.filter(x => x[1].nivel === "warn").length;
    const sinObs = modo === "ext" && cols().every(c => f.v[c] === "." || f.v[c] === "");
    const rv = sinObs ? `<span style="color:var(--mu);font-size:11.5px">sin observación</span>` : !e && !w ? `<span class="ok">✓</span>` : (e ? `<span class="bb err">${e} dudoso${e > 1 ? "s" : ""}</span> ` : "") + (w ? `<span class="bb warn">${w} revisar</span>` : "");
    return titulo + `<tr data-f="${esc(f.nombre)}" class="${selFila === f.nombre ? "sel" : ""}"><td class="nom">${esc(f.nombre)}${modo !== "ext" && !f.ema && !f.obs ? ` <span style="color:#8a94a6;font-size:10.5px">(sin automática)</span>` : ""}${(f.ema || f.obs) ? `<div style="font:11px var(--mono);color:#8a94a6;font-weight:400">${esc(f.ema || f.obs)}${f.ema ? ` · <a href="https://climatologia.meteochile.gob.cl/application/diariob/visorDeDatosEma/${encodeURIComponent(f.ema)}" target="_blank" rel="noopener" onclick="event.stopPropagation()" style="color:inherit;text-decoration:underline" title="Abrir la estación en línea en el portal climatológico">en línea ↗</a>` : ""}</div>` : ""}</td>${cols().map(c => celda(f, c)).join("")}<td class="rv">${rv}</td></tr>`;
  }).join("");
  const items = (B.items || []).filter(x => !selFila || x.estacion === selFila).sort((a, b) => NIV[a.nivel] - NIV[b.nivel]);
  const realTxt = r => r ? `<br>Valor ${r.fuente === "cálculo" ? "correcto" : "real probable"}: <em>${typeof r.valor === "number" ? r.valor.toFixed(1) : esc(r.valor)}${r.hora ? " · " + esc(r.hora) : ""}</em> <span style="color:var(--mu)">(${esc(r.fuente)})</span>` : "";
  const cambios = (B.cambios || []).filter(x => !selFila || x.estacion === selFila);
  $("#bOut").innerHTML = `<div class="hres"><div><b>${B.filas.length}</b><span>estaciones ${modo === "ext" ? "DMC fuera del informe" : "del boletín"}</span></div><div><b style="color:#6fcf97">${limpias}</b><span>sin observaciones</span></div>
      <div><b style="color:#eb5757">${nErr}</b><span>datos dudosos</span></div><div><b style="color:#f2c94c">${nWarn}</b><span>para revisar</span></div>
      <div><b>${conLluvia} de ${B.filas.length}</b><span>con lluvia en 24 h</span></div>${(B.cambios || []).length ? `<div><b style="color:#56CCF2">${B.cambios.length}</b><span>datos cambiados entre pasadas</span></div>` : ""}</div>
    <div class="bwrap"><div class="bcard"><div class="bcab">${modo === "ext" ? `<h3>Boletín extendido</h3><h5>Estaciones DMC con observador que no salen en el Informe Climatológico Diario Nacional</h5>` : `<h3>Informe Climatológico Diario Nacional</h3><h5>Totales y normales Estaciones Climatológicas Principales</h5>`}<b>${esc(B.fecha_txt || B.dia)}</b></div>
      <table><thead><tr><th rowspan="2">Nombre de la Estación</th><th colspan="2">T. Mínima (°C)</th><th colspan="2">T. Máxima (°C) Ayer</th><th colspan="${modo === "ext" ? 1 : 6}">Agua Caída (mm)</th><th rowspan="2">Revisión</th></tr>
      <tr><th>Valor</th><th>Hora</th><th>Valor</th><th>Hora</th><th>24 Horas</th>${modo === "ext" ? "" : "<th>A la Fecha</th><th>Año Pasado</th><th>Normal a la Fecha</th><th>Déf/Sup (%)</th><th>Normal Anual</th>"}</tr></thead>
      <tbody>${filas}</tbody></table></div>
    <div class="lado"><h4>Inconsistencias${selFila ? " · " + esc(selFila) + ` <a data-f="${esc(selFila)}" style="color:var(--mu);font-size:12px;cursor:pointer">(ver todas)</a>` : ""}</h4>
      <div class="ley"><span><i style="background:#f8d7da;border:1px solid #dc3545"></i>dudoso</span><span><i style="background:#fff3cd"></i>revisar</span><span><i style="background:#e7f1ff"></i>informativo</span></div>
      ${items.length ? items.map(x => `<div class="bit ${x.nivel}" data-f="${esc(x.estacion)}"><b>${esc(x.estacion)} · ${esc(NCOL[x.col] || x.col)}</b><p>${esc(limpio(x.msg)).replace(/(Debería ir|Probable): ([^(]+)/, "<br>$1: <em>$2</em>")}</p>
          <div class="bm"><input class="bv" data-est="${esc(x.estacion)}" data-col="${esc(x.col)}" value="${esc(sugerido(x))}" placeholder="${/_h$/.test(x.col) ? "hh:mm" : "valor"}" size="6" title="${/_h$/.test(x.col) ? "Hora correcta (hh:mm)" : "Valor correcto"}"><button class="mk ok" data-bm="guardar" data-est="${esc(x.estacion)}" data-col="${esc(x.col)}" data-msg="${esc(x.msg)}" title="Guarda el valor u hora correctos y quita la marca; el boletín lo muestra en azul hasta que el portal lo traiga">Guardar ${/_h$/.test(x.col) ? "hora" : "valor"} correcto</button><span class="berr" style="color:#eb5757;font-size:11.5px"></span><br><button class="mk" data-bm="omitir" data-est="${esc(x.estacion)}" data-col="${esc(x.col)}" data-msg="${esc(x.msg)}" title="La marca no corresponde (p. ej. el dato era correcto): se quita y no vuelve, y queda registrada">✓ Correcto / sin efecto</button><button class="mk" data-bm="resuelto" data-est="${esc(x.estacion)}" data-col="${esc(x.col)}" data-msg="${esc(x.msg)}" title="Ya está corregido en el portal: se quita la marca y queda registrada">✓ Resuelto</button></div></div>`).join("")
        : `<p style="color:#6fcf97;margin:0">${selFila ? "Esta estación no tiene" : modo === "ext" ? "El boletín extendido no tiene" : "El boletín no tiene"} inconsistencias.</p>`}
      ${(B.revisados || []).filter(x => !selFila || x.estacion === selFila).length ? `<h4 style="margin-top:14px">Quitadas a mano</h4>${B.revisados.filter(x => !selFila || x.estacion === selFila).map(x => `<div class="bit info"><b>${esc(x.estacion)} · ${esc(NCOL[x.col] || x.col)}</b> <small style="color:var(--mu)">${x.v === "omitir" ? "correcto / sin efecto" : "resuelto" + (x.valor ? " → <b>" + esc(x.valor) + "</b>" : "")}${x.quien ? " · " + esc(x.quien) : ""}${x.t ? " · " + esc(x.t.slice(0, 16).replace("T", " ")) : ""}</small><p>${esc(limpio(x.msg))}</p></div>`).join("")}` : ""}
      ${cambios.length ? `<h4 style="margin-top:14px">Cambios entre pasadas</h4>${cambios.map(c => `<div class="bit info"><b>${esc(c.estacion)} · ${esc(NCOL[c.col] || c.col)}</b><p>A las ${esc(c.hora)} pasó de <em>${esc(c.antes)}</em> a <em>${esc(c.ahora)}</em>.</p></div>`).join("")}` : ""}
      <p class="nota" style="margin:10px 0 0;color:var(--mu);font-size:12px">${modo === "ext" ? "Valores de lo que ingresó el observador en SACLIM: Tmin AM (12 UTC), la mayor entre Tmax AM y PM, y la suma de los RRR6 de 18, 00, 06 y 12 UTC. Las estaciones en línea se comparan con su automática como el boletín; las sin datos en línea, solo con lo que anotó el observador. Pase el mouse por una celda marcada para ver el detalle." : `Se compara con la estación automática (mínima 00–12 UTC, máxima de ayer 12–24 UTC o el día local completo, agua caída 12–12 UTC), con lo que ingresó el observador (Tmin AM, Tmax PM y los cuatro RRR6) y con el boletín de ayer (A la fecha = ayer + 24 h). Pase el mouse por una celda marcada para ver el detalle.`}</p></div></div>`;
}

function excel(){
  if (!B || B.vacio) return;
  const color = {err: "#F8D7DA", warn: "#FFF3CD", info: "#E7F1FF"}, b = "border:1px solid #DEE2E6;";
  const ext = modo === "ext", nc = cols().length + 2;
  const cab = `<tr><td colspan="${nc}" style="background:#2D4356;color:#fff;font-weight:bold;font-size:15pt">${ext ? "Boletín extendido" : "Informe Climatológico Diario Nacional"}</td></tr><tr><td colspan="${nc}" style="background:#2D4356;color:#fff">${ext ? "Estaciones DMC con observador fuera del informe" : "Totales y normales Estaciones Climatológicas Principales"} · ${esc(B.fecha_txt || B.dia)}</td></tr><tr></tr>
    <tr>${(ext ? ["Nombre de la Estación", "T. Mín", "Hora", "T. Máx ayer", "Hora", "24 Horas", "Observación"] : ["Nombre de la Estación", "T. Mín", "Hora", "T. Máx ayer", "Hora", "24 Horas", "A la Fecha", "Año Pasado", "Normal a la Fecha", "Déf/Sup (%)", "Normal Anual", "Observación"]).map(x => `<td style="${b}background:#84A7A1;font-weight:bold">${x}</td>`).join("")}</tr>`;
  const filas = B.filas.map(f => `<tr><td style="${b}">${esc(f.nombre)}${ext ? (f.grupo === "sin" ? " (sin datos en línea)" : " (en línea)") : ""}</td>${cols().map(c => { const m = (f.marcas || {})[c];
      return `<td style="${b}text-align:right;mso-number-format:'\\@';${c === "tn" ? "color:#0A9FBD;" : c === "tx" ? "color:#DC3545;" : ""}${m ? "background:" + color[m.nivel] + ";" : ""}">${esc(f.v[c])}${m && m.sub ? " (" + esc(m.sub) + ")" : ""}</td>`; }).join("")}
      <td style="${b}">${esc((B.items || []).filter(x => x.estacion === f.nombre).map(x => limpio(x.msg)).join(" | "))}</td></tr>`).join("");
  const html = `<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:x="urn:schemas-microsoft-com:office:excel"><head><meta charset="utf-8"></head><body><table style="font-family:Arial;font-size:10pt">${cab}${filas}</table></body></html>`;
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["﻿" + html], {type: "application/vnd.ms-excel"}));
  a.download = `${ext ? "boletin_extendido" : "boletin_revisado"}_${B.dia}.xls`; a.click();
}
window.BOL = {init};
})();
