/* Control METAR (pestaña oculta: Ctrl+Shift+M la muestra u oculta en este navegador).
   Muestra el último METAR de cada aeródromo con su semáforo y los casos: reglas de la clave, contraste con la EMA
   en la ventana :40–:00, serie (saltos y repetidos) y comparación entre SACLIM y lo que circuló por la red internacional. */
const METARQ = (() => {
  let el, clave, D = null, f = {niv: "1", grp: "todos", aer: "", auto: true, vrb: true, dia: ""}, cargando = false;
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const GRP = {clave: "Clave", ema: "Contra la EMA", serie: "Serie", red: "SACLIM y red"};
  const COL = ["var(--ok,#3fa66b)", "#d9a400", "#d9534f"];
  const css = `
#met .mq{padding:14px 18px;max-width:1500px}
#met h2{margin:0 0 2px;font-size:18px}#met .mqsub{color:var(--mu);font-size:12.5px;margin-bottom:12px}
#met .mqf{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0 12px;font-size:12.5px}
#met .mqf select,#met .mqf input[type=date]{background:var(--bg2,transparent);color:inherit;border:1px solid var(--bd);border-radius:6px;padding:3px 6px;font:inherit}
#met .mqg{display:grid;grid-template-columns:repeat(auto-fill,minmax(205px,1fr));gap:8px;margin-bottom:16px}
#met .mqc{border:1px solid var(--bd);border-left:4px solid var(--c);border-radius:8px;padding:7px 9px;cursor:pointer;background:color-mix(in srgb,var(--c) 6%,transparent)}
#met .mqc.on{outline:2px solid var(--oro)}
#met .mqc b{font-size:13px}#met .mqc small{color:var(--mu);display:block;font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#met .mqc code{display:block;font-size:10.5px;margin-top:4px;color:var(--mu);white-space:normal;word-break:break-word;line-height:1.35}
#met .mqc .n{float:right;font-size:11px;font-weight:700;color:var(--c)}
#met table{border-collapse:collapse;width:100%;font-size:12.5px}
#met th{text-align:left;color:var(--mu);font-weight:600;border-bottom:1px solid var(--bd);padding:5px 6px;position:sticky;top:0;background:var(--bg,#111)}
#met td{border-bottom:1px solid color-mix(in srgb,var(--bd) 60%,transparent);padding:5px 6px;vertical-align:top}
#met td code{font-size:11.5px;white-space:normal;word-break:break-word}
#met .pill{display:inline-block;border-radius:10px;padding:0 7px;font-size:11px;font-weight:700;color:#fff}
#met .tag{display:inline-block;border:1px solid var(--bd);border-radius:10px;padding:0 6px;font-size:10.5px;color:var(--mu);margin-left:4px}
#met mark{background:color-mix(in srgb,#d9534f 35%,transparent);color:inherit;border-radius:3px;padding:0 1px}
#met .msg2{color:var(--mu)}#met .vacio{color:var(--mu);padding:20px 0}`;

  function init(cl, nodo){
    clave = cl; el = nodo;
    if (!document.getElementById("mqcss")){ const s = document.createElement("style"); s.id = "mqcss"; s.textContent = css; document.head.appendChild(s); }
    if (!D) cargar(); else pintar();
  }
  async function cargar(){
    if (cargando) return; cargando = true;
    el.innerHTML = `<div class="mq"><div class="vacio">Cargando el control METAR…</div></div>`;
    try {
      const r = await fetch("/api/metar" + (f.dia ? "?dia=" + f.dia : ""), {headers: {"x-clave": clave()}, cache: "no-store"});
      if (!r.ok) throw new Error(r.status === 401 ? "clave incorrecta" : "HTTP " + r.status);
      const j = await r.json();
      if (f.dia){ const casos = Object.values(j).sort((a, b) => b.t.localeCompare(a.t)); D = {...(D || {}), casosDia: casos}; }
      else D = {...j, casosDia: null};
    } catch (e){ el.innerHTML = `<div class="mq"><div class="vacio">No se pudo cargar: ${esc(e.message)}</div></div>`; cargando = false; return; }
    cargando = false; pintar();
  }
  // marca en rojo los grupos que no están en el otro mensaje
  function dif(a, b){
    const n = s => String(s || "").replace(/=/g, " ").replace(/^(METAR|SPECI)\s+(COR\s+)?/, "").trim().split(/\s+/);
    const A = n(a), B = new Set(n(b));
    return A.map(x => B.has(x) ? esc(x) : `<mark>${esc(x)}</mark>`).join(" ");
  }
  function lista(){
    let C = (f.dia && D.casosDia) ? D.casosDia : (D.casos || []);
    C = C.filter(c => c.nivel >= +f.niv);
    if (f.grp !== "todos") C = C.filter(c => c.grupo === f.grp);
    if (f.aer) C = C.filter(c => c.cod === f.aer);
    if (!f.auto) C = C.filter(c => !c.auto);
    if (!f.vrb) C = C.filter(c => c.regla !== "VRB con viento de 3 kt o más");
    return C;
  }
  function pintar(){
    if (!el || !D) return;
    const A = D.aerodromos || [], C = lista(), cuenta = {};
    (D.casos || []).filter(c => c.nivel >= 1).forEach(c => cuenta[c.cod] = (cuenta[c.cod] || 0) + 1);
    const gen = D.generado ? new Date(D.generado).toLocaleString("es-CL", {dateStyle: "short", timeStyle: "short"}) : "—";
    el.innerHTML = `<div class="mq">
      <h2>Control METAR</h2>
      <div class="mqsub">${A.length} aeródromos · actualizado ${esc(gen)} · mensajes de la red: ${esc(D.fuentes?.red || "NOAA/IEM")} · SACLIM: historial de codificación · EMA: minutario :40–:00${(D.errores || []).length ? ` · <span style="color:#d9534f">fuentes con falla: ${esc(D.errores.map(x => x.split(":")[0]).join(", "))}</span>` : ""}</div>
      <div class="mqg">${A.map(a => { const u = a.ultimo || {}, c = COL[a.nivel || 0]; return `<div class="mqc ${f.aer === a.cod ? "on" : ""}" data-a="${esc(a.cod)}" style="--c:${c}">
        <span class="n">${cuenta[a.cod] ? cuenta[a.cod] + (cuenta[a.cod] === 1 ? " caso" : " casos") : "sin casos"}</span><b>${esc(a.oaci)}</b><small>${esc(a.nombre)}</small>
        <code>${esc(u.red || u.saclim || "sin mensaje")}</code></div>`; }).join("")}</div>
      <div class="mqf">
        <label>Nivel <select data-f="niv"><option value="0">todos</option><option value="1">aviso y grave</option><option value="2">solo grave</option></select></label>
        <label>Tipo <select data-f="grp"><option value="todos">todos</option>${Object.entries(GRP).map(([k, t]) => `<option value="${k}">${t}</option>`).join("")}</select></label>
        <label>Aeródromo <select data-f="aer"><option value="">todos</option>${A.map(a => `<option value="${esc(a.cod)}">${esc(a.oaci)} · ${esc(a.nombre)}</option>`).join("")}</select></label>
        <label><input type="checkbox" data-f="auto" ${f.auto ? "checked" : ""}> incluir AUTO</label>
        <label><input type="checkbox" data-f="vrb" ${f.vrb ? "checked" : ""}> incluir VRB ≥ 3 kt</label>
        <label>Día <input type="date" data-f="dia" value="${esc(f.dia)}"></label>${f.dia ? `<button data-hoy>Últimas 26 h</button>` : ""}
        <span style="color:var(--mu)">${C.length} casos</span>
      </div>
      ${C.length ? `<table><thead><tr><th>Hora UTC</th><th>Aeródromo</th><th>Caso</th><th>Detalle</th><th>Mensaje</th></tr></thead><tbody>${C.slice(0, 800).map(c => {
        const dos = c.saclim && c.red && c.grupo === "red";
        const msg = dos ? `<div><span class="tag">SACLIM</span> <code>${dif(c.saclim, c.red)}</code></div><div class="msg2"><span class="tag">red</span> <code>${dif(c.red, c.saclim)}</code></div>`
                        : `<code>${esc(c.red || c.saclim)}</code>${c.red && c.saclim ? "" : `<span class="tag">${c.red ? "solo red" : "solo SACLIM"}</span>`}`;
        return `<tr><td>${esc(c.t.slice(8, 10) + "/" + c.t.slice(5, 7) + " " + c.t.slice(11))}${c.tipo === "SPECI" ? '<span class="tag">SPECI</span>' : ""}</td>
          <td><b>${esc(c.oaci)}</b>${c.auto ? '<span class="tag">AUTO</span>' : ""}</td>
          <td><span class="pill" style="background:${COL[c.nivel]}">${c.nivel === 2 ? "grave" : c.nivel === 1 ? "aviso" : "info"}</span> ${esc(c.regla)}<span class="tag">${esc(GRP[c.grupo] || c.grupo)}</span></td>
          <td>${esc(c.detalle)}</td><td>${msg}</td></tr>`; }).join("")}</tbody></table>${C.length > 800 ? `<div class="vacio">Se muestran 800 de ${C.length}. Use los filtros.</div>` : ""}`
        : `<div class="vacio">Sin casos con estos filtros.</div>`}
    </div>`;
    el.querySelectorAll("select[data-f]").forEach(s => s.value = f[s.dataset.f]);
  }
  document.addEventListener("change", ev => {
    const x = ev.target.closest("#met [data-f]"); if (!x) return;
    const k = x.dataset.f; f[k] = x.type === "checkbox" ? x.checked : x.value;
    if (k === "dia") return cargar();
    pintar();
  });
  document.addEventListener("click", ev => {
    const c = ev.target.closest("#met .mqc"); if (c){ f.aer = f.aer === c.dataset.a ? "" : c.dataset.a; return pintar(); }
    if (ev.target.closest("#met [data-hoy]")){ f.dia = ""; D.casosDia = null; pintar(); }
  });
  return {init, recargar: cargar};
})();
// Ctrl+Shift+M: muestra u oculta el grupo METAR (queda recordado en este navegador)
(() => {
  const mostrar = v => { const g = document.querySelector('.grupos button[data-g="met"]'); if (g) g.hidden = !v; };
  const on = () => { try { return localStorage.getItem("qcMetar") === "1"; } catch (e){ return false; } };
  document.addEventListener("DOMContentLoaded", () => mostrar(on() || location.hash === "#met"));
  if (document.readyState !== "loading") mostrar(on() || location.hash === "#met");
  document.addEventListener("keydown", e => {
    if (!(e.ctrlKey && e.shiftKey && (e.key === "M" || e.key === "m"))) return;
    e.preventDefault(); const v = !on();
    try { localStorage.setItem("qcMetar", v ? "1" : "0"); } catch (x){}
    mostrar(v);
    if (v) document.querySelector('.grupos button[data-g="met"]')?.click();
  });
})();
