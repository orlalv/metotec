/* Herramientas · Satélite en una fecha: imágenes GOES-19 (GOES-East), IMERG y productos diarios de la NASA (GIBS, WMS con TIME)
   para un día y una hora UTC, en paneles sincronizados, con las estaciones DMC y sus datos de esa hora (archivo minutario).
   GIBS guarda GOES ~90 días; IMERG y los productos diarios, años. Pantalla informativa: no guarda ni corrige nada. */
window.SATF = (() => {
  const WMS = "https://gibs.earthdata.nasa.gov/wms/epsg3857/best/wms.cgi";
  const p2 = n => String(n).padStart(2, "0");
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const L_ = {   // capas: paso = minutos entre imágenes (0 = diaria), fmt
    geo:   {niv: 7, ext: "png", id: "GOES-East_ABI_GeoColor", t: "Color real (GeoColor)", sub: "GOES-19 · cada 10 min · color realzado · de noche, nubes bajas en celeste", paso: 10, fmt: "image/jpeg", real: true},
    ir:    {niv: 6, ext: "png", id: "GOES-East_ABI_Band13_Clean_Infrared", t: "Topes de nube (IR banda 13)", sub: "GOES-19 · cada 10 min · temperatura del tope", paso: 10, fmt: "image/png",
            leyTxt: `<span style="display:inline-block;width:140px;height:9px;border-radius:2px;vertical-align:middle;background:linear-gradient(90deg,#111,#888,#fff)"></span> oscuro = cálido (suelo, nubes bajas) · blanco brillante = tope muy frío (nubes altas, tormentas)`},
    vis:   {niv: 7, ext: "png", id: "GOES-East_ABI_Band2_Red_Visible_1km", t: "Visible alta resolución (banda 2)", sub: "GOES-19 · cada 10 min · solo de día", paso: 10, fmt: "image/png"},
    air:   {niv: 6, ext: "png", id: "GOES-East_ABI_Air_Mass", t: "Masas de aire (Air Mass RGB)", sub: "GOES-19 · cada 10 min · rojo = aire seco en altura, verde = tropical, azul/morado = frío", paso: 10, fmt: "image/png"},
    imerg: {fondo: "geo", niv: 6, ext: "png", id: "IMERG_Precipitation_Rate_30min", t: "Lluvia estimada (IMERG)", sub: "NASA GPM · cada 30 min · ~5–6 h de atraso · no es radar · fondo: color real atenuado", paso: 30, fmt: "image/png",
            leyImg: "https://gibs.earthdata.nasa.gov/legends/GPM_Precipitation_Rate_H.png"},
    fuego: {id: "VIIRS_NOAA20_Thermal_Anomalies_375m_All", t: "Focos de incendio (VIIRS)", sub: "NOAA-20 · diario · puntos de calor del día", paso: 0, fmt: "image/png", base: "VIIRS_NOAA20_CorrectedReflectance_TrueColor"},
    viirs: {niv: 9, ext: "jpg", id: "VIIRS_NOAA20_CorrectedReflectance_TrueColor", t: "Color real diario (VIIRS)", sub: "NOAA-20 · una pasada al día (~13–15 h local) · alta resolución · color realzado", paso: 0, fmt: "image/jpeg", real: true},
    polvo: {niv: 7, ext: "png", id: "GOES-East_ABI_Dust", t: "Polvo (Dust RGB)", sub: "GOES-19 · cada 10 min · polvo en magenta/rosado, nubes altas en rojo oscuro", paso: 10, fmt: "image/png"},
    fuegoT:{niv: 7, ext: "png", id: "GOES-East_ABI_FireTemp", t: "Temperatura de fuego (Fire Temperature RGB)", sub: "GOES-19 · cada 10 min · incendios activos en amarillo-rojo intenso", paso: 10, fmt: "image/png"},
    nieve: {niv: 8, ext: "png", id: "MODIS_Terra_NDSI_Snow_Cover", t: "Cobertura de nieve (MODIS)", sub: "Terra · diario · nieve en el suelo", paso: 0, fmt: "image/png", base: "VIIRS_NOAA20_CorrectedReflectance_TrueColor"},
  };
  const GRUPOS = {tor: ["Tormentas", ["geo", "ir", "imerg", "air"]], nie: ["Niebla y visibilidad", ["geo", "vis", "ir", "viirs"]],
                  humo: ["Humo, polvo e incendios", ["geo", "polvo", "fuegoT", "fuego"]], nieve: ["Nieve", ["geo", "vis", "nieve", "viirs"]]};
  const ZONAS = {chile: ["Todo Chile", [[-56, -76], [-17.5, -66]]], norte: ["Norte", [[-30, -72.5], [-17.5, -67]]], centro: ["Centro", [[-38.5, -74.5], [-29.5, -69.5]]],
                 sur: ["Sur", [[-44.5, -75.5], [-37.5, -70.5]]], austral: ["Austral", [[-56, -76], [-44, -66]]]};
  const WMTS = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/";
  const BASE = {niv: 9, ext: "jpg", id: "VIIRS_NOAA20_CorrectedReflectance_TrueColor", paso: 0, fmt: "image/jpeg"};
  const urlT = (c, t) => `${WMTS}${c.id}/default/${tiempo(c, t)}/GoogleMapsCompatible_Level${c.niv}/{z}/{y}/{x}.${c.ext}`;
  const capaG = (c, t, o = {}) => Object.assign(c.niv ? L.tileLayer(urlT(c, t), {maxNativeZoom: c.niv, maxZoom: 11, ...o})
    : L.tileLayer.wms(WMS, {layers: c.id, format: c.fmt, transparent: c.fmt === "image/png", time: tiempo(c, t), tileSize: 512, ...o}), {_c: c});
  const ponT = (l, t) => l._c.niv ? l.setUrl(urlT(l._c, t)) : l.setParams({time: tiempo(l._c, t)});
  // secuencia de imágenes de una capa en un mapa: cada hora es una capa propia; la nueva se carga invisible y solo
  // al terminar reemplaza a la anterior (sin parpadeo a negro). Se guardan hasta 16 horas para animar sin recargar.
  function secuencia(m, c, o){
    const cache = new Map(), op = o.opacity ?? 1; let cur = null, want = null;
    const ver = l => { l.setOpacity(op); if (cur && cur !== l) cur.setOpacity(0); cur = l; };
    const crear = t => { const key = tiempo(c, t); let l = cache.get(key);
      if (!l){ l = capaG(c, t, {...o, opacity: 0}); l._ok = false; l.on("load", () => { l._ok = true; if (want === key) ver(l); }); l.addTo(m); cache.set(key, l);
        if (cache.size > 16) for (const [k0, l0] of cache){ if (l0 !== cur && k0 !== want){ m.removeLayer(l0); cache.delete(k0); break; } } }
      return [key, l]; };
    return {ir(t){ const [key, l] = crear(t); want = key; if (l._ok) ver(l); }, precargar(ts){ ts.forEach(crear); }};
  }
  const ahora = () => { const t = new Date(Date.now() - 70 * 6e4); t.setUTCMinutes(Math.floor(t.getUTCMinutes() / 10) * 10, 0, 0); return t; };
  let el, getR, st = {t: ahora(), g: "tor", z: "centro", cod: null}, MAPS = [], CAPAS = [], MARC = [], sinc = false, anim = null, datos = null, tok = 0;

  const iso = d => d.toISOString().slice(0, 16) + ":00Z";
  const tiempo = (c, t) => { if (!c.paso) return t.toISOString().slice(0, 10); const d = new Date(t); d.setUTCMinutes(Math.floor(d.getUTCMinutes() / c.paso) * c.paso, 0, 0); return iso(d); };
  const est = () => ((getR() || {}).estaciones || []).filter(e => e.lat != null);
  const viejo = () => (Date.now() - st.t) / 864e5 > 88;

  function init(g, cont){
    getR = g; el = cont;
    if (!el.dataset.listo){
      el.dataset.listo = 1;
      el.innerHTML = `<style>
        .scard{background:color-mix(in srgb,#7d8fa8 7%,color-mix(in srgb,var(--panel,#171c21) 80%,transparent));border:1px solid color-mix(in srgb,#7d8fa8 22%,var(--bd));border-radius:14px;padding:12px 14px;min-width:0}
        .spill{font-size:12.5px;padding:4px 12px;border-radius:999px;border:1px solid var(--bd);background:none;color:var(--mu);cursor:pointer}
        .spill.on{background:var(--oro);border-color:var(--oro);color:#fff}
        .sctl{padding:5px 8px;border-radius:7px;border:1px solid var(--bd);background:var(--panel,#171c21);color:inherit}
        .scosta{filter:brightness(2.2) drop-shadow(0 0 .6px #fff)}
        .sfondo{filter:brightness(.72) saturate(1.2)}
        .sreal{filter:saturate(1.45) contrast(1.1) brightness(1.04)}
        .sgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}@media (max-width:1000px){.sgrid{grid-template-columns:1fr}}
        .smap{height:300px;border-radius:10px;overflow:hidden;background:#141a22}
        .sley{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:11.5px;color:var(--mu);margin-top:6px}
        .sley i{display:inline-block;width:12px;height:8px;border-radius:2px;margin-right:4px;vertical-align:middle}
      </style>
      <div style="padding:14px 18px;display:flex;flex-direction:column;gap:14px">
        <div class="scard" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
          <b style="font-size:15px;margin-right:6px">Satélite en una fecha</b>
          <input type="date" id="sfF" class="sctl"><select id="sfH" class="sctl"></select><span style="color:var(--mu);font-size:12px">UTC <span id="sfLoc"></span></span>
          <select id="sfZ" class="sctl">${Object.entries(ZONAS).map(([k, [t]]) => `<option value="${k}">${t}</option>`).join("")}</select>
          <div style="position:relative"><input id="sfQ" class="sctl" autocomplete="off" placeholder="Estación (opcional)" style="width:230px"><div id="sfL" hidden style="position:absolute;top:100%;left:0;width:300px;max-height:260px;overflow:auto;z-index:1000;margin-top:3px;background:var(--panel,#161b22);border:1px solid var(--bd);border-radius:8px"></div></div>
          <span style="flex:1"></span>
          <span style="color:var(--mu);font-size:12.5px">¿Qué quiere revisar?</span>
          ${Object.entries(GRUPOS).map(([k, [t]]) => `<button class="spill" data-sg="${k}">${t}</button>`).join("")}
          <div id="sfGd" style="flex-basis:100%;text-align:right;color:var(--mu);font-size:12px"></div>
        </div>
        <div id="sfAviso"></div>
        <div id="sfP" class="sgrid"></div>
        <div class="scard" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
          <button class="spill" data-sp="-60">◀◀ 1 h</button><button class="spill" data-sp="-10">◀ 10 min</button>
          <button class="spill" id="sfAn">▶ Animar 2 h previas</button>
          <button class="spill" data-sp="10">10 min ▶</button><button class="spill" data-sp="60">1 h ▶▶</button>
          <span id="sfT" style="font-weight:600;margin-left:8px"></span><span style="flex:1"></span>
          <small style="color:var(--mu)">Los paneles se mueven juntos; acerque con los botones + y − del primer panel (la rueda del mouse solo baja la página). Imágenes: NASA GIBS (GOES-19, GPM IMERG, VIIRS NOAA-20, MODIS).</small>
        </div>
        <div id="sfD" class="scard"></div>
      </div>`;
      const H = el.querySelector("#sfH"); H.innerHTML = [...Array(144).keys()].map(i => `<option value="${i * 10}">${p2(Math.floor(i / 6))}:${p2(i % 6 * 10)}</option>`).join("");
      el.querySelector("#sfF").onchange = ev => { if (!ev.target.value) return; const d = new Date(ev.target.value + "T00:00Z"); st.t = new Date(+d + (st.t.getUTCHours() * 60 + st.t.getUTCMinutes()) * 6e4); cambio(); };
      H.onchange = ev => { const d = new Date(st.t.toISOString().slice(0, 10) + "T00:00Z"); st.t = new Date(+d + ev.target.value * 6e4); cambio(); };
      el.querySelector("#sfZ").onchange = ev => { st.z = ev.target.value; st.cod = null; el.querySelector("#sfQ").value = ""; encuadrar(); datosHora(); };
      el.querySelectorAll("[data-sg]").forEach(b => b.onclick = () => { st.g = b.dataset.sg; armar(); });
      el.querySelectorAll("[data-sp]").forEach(b => b.onclick = () => { parar(); st.t = new Date(+st.t + b.dataset.sp * 6e4); cambio(); });
      el.querySelector("#sfAn").onclick = animar;
      el.querySelector("#sfZ").value = st.z;
      buscador();
    }
    armar();
  }
  function buscador(){
    const q = el.querySelector("#sfQ"), L = el.querySelector("#sfL"), sin = t => t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    const hallar = () => { const v = sin(q.value.trim()); return v ? est().filter(x => x.codigo.startsWith(v) || sin(x.nombre || "").includes(v)).slice(0, 12) : []; };
    const ver = () => { const H = hallar(); L.hidden = !H.length; L.innerHTML = H.map(x => `<div data-op="${x.codigo}" style="padding:6px 10px;cursor:pointer;font-size:13px;border-bottom:1px solid var(--bd)"><b>${esc(x.nombre)}</b> <small style="color:var(--mu)">${x.codigo}</small></div>`).join(""); };
    q.addEventListener("input", ver); q.addEventListener("focus", ver); q.addEventListener("blur", () => setTimeout(() => L.hidden = true, 150));
    q.addEventListener("keydown", ev => { if (ev.key === "Enter"){ const H = hallar(); if (H.length) elegir(H[0].codigo); } });
    L.addEventListener("mousedown", ev => { const o = ev.target.closest("[data-op]"); if (o){ ev.preventDefault(); elegir(o.dataset.op); } });
  }
  function elegir(cod){ const e = est().find(x => x.codigo === cod); if (!e) return; st.cod = cod; el.querySelector("#sfQ").value = e.nombre; el.querySelector("#sfL").hidden = true; encuadrar(); datosHora(); }
  // abrir desde otra herramienta (p. ej. Vecinas): estación y fecha/hora
  function abrir(cod, fecha, hora){ st.cod = cod || null; if (fecha) st.t = new Date(`${fecha}T${p2(hora ?? 18)}:00Z`); if (el){ const e = est().find(x => x.codigo === cod); el.querySelector("#sfQ").value = e ? e.nombre : ""; cambio(); encuadrar(); } }

  function armar(){                                              // (re)crea los 4 paneles del grupo
    parar(); MAPS.forEach(m => m.remove()); MAPS = []; CAPAS = []; MARC = [];
    el.querySelectorAll("[data-sg]").forEach(b => b.classList.toggle("on", b.dataset.sg === st.g));
    el.querySelector("#sfGd").textContent = {tor: "Para confirmar lluvia, chubascos y tormentas (TS): color real, topes de nube, lluvia estimada y masas de aire.",
      nie: "Para revisar niebla, neblina y visibilidad baja (FG, BR): color real (de noche marca las nubes bajas), visible, infrarrojo y color real diario.",
      humo: "Para revisar calima, humo y polvo (HZ, FU, DU): color real, polvo, temperatura de fuego y focos de incendio del día.",
      nieve: "Para revisar nieve caída o en el suelo: color real, visible, cobertura de nieve y color real diario."}[st.g] + " Cambia los 4 paneles.";
    const P = el.querySelector("#sfP"), ks = GRUPOS[st.g][1];
    P.innerHTML = ks.map((k, i) => { const c = L_[k]; return `<div class="scard"><div style="display:flex;align-items:baseline;gap:8px;margin-bottom:6px"><b style="font-size:13.5px">${c.t}</b><small style="color:var(--mu)">${c.sub}</small></div>
      <div class="smap" id="sfM${i}" title="Clic en la imagen para ampliarla con su secuencia" style="cursor:zoom-in"></div>${c.leyTxt ? `<div class="sley">${c.leyTxt}</div>` : ""}${c.leyImg ? `<div class="sley"><img src="${c.leyImg}" alt="Escala de IMERG en mm/h" style="max-width:100%;height:34px;background:#fff;border-radius:4px;padding:2px"></div>` : ""}</div>`; }).join("");
    ks.forEach((k, i) => {
      const m = L.map("sfM" + i, {zoomControl: i === 0, attributionControl: false, zoomSnap: .5, minZoom: 3, maxZoom: 10, scrollWheelZoom: false});
      const c = L_[k];
      const sb = c.base ? secuencia(m, BASE, {opacity: .9, className: "sreal", zIndex: 1}) : c.fondo ? secuencia(m, L_[c.fondo], {opacity: .75, className: "sfondo", zIndex: 1}) : null;
      const capa = secuencia(m, c, {opacity: k === "imerg" ? .9 : 1, className: c.real ? "sreal" : "", zIndex: 2});
      L.tileLayer.wms(WMS, {layers: "Reference_Features_15m,Coastlines_15m", format: "image/png", transparent: true, tileSize: 512, opacity: 1, className: "scosta", zIndex: 5}).addTo(m);
      m.on("click", () => ampliar(k, m));
      m.on("move", () => { if (sinc) return; sinc = true; MAPS.forEach(o => o !== m && o.setView(m.getCenter(), m.getZoom(), {animate: false})); sinc = false; });
      MAPS.push(m); CAPAS.push({k, capa, sb, m});
    });
    encuadrar(); cambio();
  }
  // ---------------------------------------- vista ampliada de un panel: imagen grande + 6 imágenes antes y 6 después, avanzar, retroceder y animar
  function ampliar(k, mOrig){
    const c = L_[k]; let paso = c.paso || 1440; const t0 = new Date(tiempo(c, st.t).length === 10 ? tiempo(c, st.t) + "T00:00Z" : tiempo(c, st.t));
    let off = 0, an = null;
    const tk = i => new Date(+t0 + i * paso * 6e4), etq = t => c.paso ? `${p2(t.getUTCHours())}:${p2(t.getUTCMinutes())}` : t.toISOString().slice(5, 10).split("-").reverse().join("-");
    const F = document.createElement("div"); F.className = "sfmodal";
    F.style.cssText = "position:fixed;top:0;left:0;width:100vw;height:100vh;z-index:4000;background:rgba(0,0,0,.72);display:flex;align-items:center;justify-content:center;box-sizing:border-box";
    const bt = "background:none;border:1px solid var(--bd);color:inherit;border-radius:7px;padding:5px 12px;cursor:pointer;font-size:13px";
    F.innerHTML = `<div style="background:var(--panel,#171c21);border:1px solid var(--bd);border-radius:14px;width:96vw;max-height:96vh;box-sizing:border-box;padding:12px 16px;display:flex;flex-direction:column;gap:10px;box-shadow:0 20px 60px rgba(0,0,0,.5)">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap"><b style="font-size:15px">${c.t}</b><small style="color:var(--mu)">${c.sub}</small><span style="flex:1"></span>
        <b id="sxT" style="font-size:15px;margin-right:6px"></b>
        <input type="date" id="sxD" title="Ir a un día (misma hora)" style="${bt};background:var(--panel,#171c21);padding:4px 8px">
        ${c.paso ? `<button data-h="-1440" style="${bt}">◀◀ 1 día</button>` : ""}
        ${c.paso && c.paso < 60 ? `<button data-h="-60" style="${bt}">◀◀ 1 h</button>` : ""}
        <button data-x="-1" style="${bt}" id="sxA">◀ ${c.paso ? c.paso + " min" : "1 día"}</button><button id="sxAn" style="${bt}">▶ Animar</button><select id="sxV" title="Velocidad de la animación" style="${bt};background:var(--panel,#171c21)"><option value="800">lenta</option><option value="450" selected>normal</option><option value="220">rápida</option></select><button data-x="1" style="${bt}" id="sxB">${c.paso ? c.paso + " min" : "1 día"} ▶</button>
        ${c.paso && c.paso < 60 ? `<button data-h="60" style="${bt}">1 h ▶▶</button>` : ""}
        ${c.paso ? `<button data-h="1440" style="${bt}">1 día ▶▶</button>` : ""}
        ${c.paso && c.paso < 60 ? `
        <select id="sxI" title="Intervalo entre imágenes de la tira" style="${bt};background:var(--panel,#171c21)">${[10, 30, 60].filter(v => v >= c.paso).map(v => `<option value="${v}">cada ${v === 60 ? "1 h" : v + " min"}</option>`).join("")}</select>` : ""}
        <button id="sxC" style="${bt};margin-left:8px">✕ Cerrar</button></div>
      <div id="sxM" style="height:calc(96vh - 250px);min-height:300px;border-radius:10px;overflow:hidden;background:#141a22"></div>
      <div id="sxF" style="display:flex;gap:6px;overflow-x:auto;padding-bottom:2px"></div></div>`;
    document.body.appendChild(F);
    const M = L.map(F.querySelector("#sxM"), {attributionControl: false, zoomSnap: .5}).setView(mOrig.getCenter(), mOrig.getZoom() + .5, {animate: false});
    const base = c.base ? secuencia(M, BASE, {className: "sreal", zIndex: 1}) : c.fondo ? secuencia(M, L_[c.fondo], {opacity: .75, className: "sfondo", zIndex: 1}) : null;
    const capa = secuencia(M, c, {opacity: k === "imerg" ? .9 : 1, className: c.real ? "sreal" : "", zIndex: 2});
    L.tileLayer.wms(WMS, {layers: "Reference_Features_15m,Coastlines_15m", format: "image/png", transparent: true, tileSize: 512, opacity: 1, className: "scosta", zIndex: 5}).addTo(M);
    const gM = L.layerGroup().addTo(M); let tv = null, tokM = 0;
    const marcasM = t => { clearTimeout(tv); tv = setTimeout(async () => { const q = ++tokM, V = await valores(LISTA, t); if (q !== tokM) return; gM.clearLayers(); marcas(M, LISTA, V, gM); }, 250); };
    const tira = () => {                                          // 13 miniaturas (−6 … +6) del encuadre actual
      const b = M.getBounds(), sw = L.CRS.EPSG3857.project(b.getSouthWest()), ne = L.CRS.EPSG3857.project(b.getNorthEast());
      const w = Math.max(100, Math.floor((F.querySelector("#sxF").clientWidth - 13 * 10 - 12 * 6) / 13)), h = Math.max(70, Math.min(160, Math.round(w * (ne.y - sw.y) / (ne.x - sw.x)))), bb = `${sw.x},${sw.y},${ne.x},${ne.y}`;
      const u = (lay, fmt, t) => `${WMS}?service=WMS&request=GetMap&version=1.1.1&srs=EPSG:3857&styles=&width=${w}&height=${h}&bbox=${bb}&layers=${lay}&format=${encodeURIComponent(fmt)}&transparent=true${t ? "&time=" + t : ""}`;
      const costa = u("Reference_Features_15m,Coastlines_15m", "image/png");
      F.querySelector("#sxF").innerHTML = [...Array(13).keys()].map(j => { const i = j - 6, t = tk(i), fut = t > Date.now();
        return `<div data-i="${i}" style="flex:0 0 auto;cursor:pointer;text-align:center;border-radius:8px;padding:3px;border:2px solid ${i === off ? "var(--oro)" : "transparent"};opacity:${fut ? .35 : 1}">
          <div style="position:relative;width:${w}px;height:${h}px;background:#141a22;border-radius:6px;overflow:hidden">
            ${c.fondo ? `<img src="${u(L_[c.fondo].id, "image/jpeg", tiempo(L_[c.fondo], t))}" class="sfondo" style="position:absolute;inset:0;width:100%;height:100%;opacity:.75">` : ""}
            ${c.base ? `<img src="${u(BASE.id, "image/jpeg", tiempo({paso: 0}, t))}" class="sreal" style="position:absolute;inset:0;width:100%;height:100%">` : ""}
            <img src="${u(c.id, c.fmt, tiempo(c, t))}" loading="lazy" class="${c.real ? "sreal" : ""}" style="position:absolute;inset:0;width:100%;height:100%">
            <img src="${costa}" class="scosta" style="position:absolute;inset:0;width:100%;height:100%"></div>
          <div style="font-size:12px;margin-top:2px;${i === off ? "font-weight:700;color:var(--oro)" : "color:var(--mu)"}">${i === 0 ? "● " : ""}${etq(t)}</div></div>`; }).join("");
      F.querySelectorAll("[data-i]").forEach(d => d.onclick = () => { parar_(); ir(+d.dataset.i); });
    };
    const ir = i => { off = i; const t = tk(i); capa.ir(t); if (base) base.ir(t); marcasM(t); F.querySelector("#sxD").value = t.toISOString().slice(0, 10);
      F.querySelector("#sxT").textContent = `${t.toISOString().slice(0, 10).split("-").reverse().join("-")} ${c.paso ? etq(t) + " UTC" : ""}`;
      F.querySelectorAll("[data-i]").forEach(d => { const on = +d.dataset.i === off; d.style.borderColor = on ? "var(--oro)" : "transparent"; const e = d.lastElementChild; e.style.fontWeight = on ? 700 : 400; e.style.color = on ? "var(--oro)" : "var(--mu)"; }); };
    const parar_ = () => { if (an){ clearTimeout(an); an = null; F.querySelector("#sxAn").textContent = "▶ Animar"; } };
    F.querySelector("#sxD").onchange = ev => { if (!ev.target.value) return; parar_(); const t = tk(off), d = new Date(ev.target.value + "T00:00Z");
      t0.setTime(+d + (t.getUTCHours() * 60 + t.getUTCMinutes()) * 6e4); off = 0; tira(); ir(0); };
    F.querySelectorAll("[data-h]").forEach(b => b.onclick = () => { parar_(); t0.setTime(+tk(off) + +b.dataset.h * 6e4); off = 0; tira(); ir(0); });
    const sel = F.querySelector("#sxI"); if (sel) sel.onchange = () => { parar_(); t0.setTime(+tk(off)); off = 0; paso = +sel.value;
      const e = paso === 60 ? "1 h" : paso + " min"; F.querySelector("#sxA").textContent = "◀ " + e; F.querySelector("#sxB").textContent = e + " ▶"; tira(); ir(0); };
    F.querySelectorAll("[data-x]").forEach(b => b.onclick = () => { parar_(); const n = off + +b.dataset.x; if (n < -6 || n > 6){ t0.setTime(+tk(n)); off = 0; tira(); ir(0); } else ir(n); });
    F.querySelector("#sxAn").onclick = () => { if (an) return parar_(); F.querySelector("#sxAn").textContent = "■ Detener"; let i = -6;
      const ts = [...Array(13).keys()].map(j => tk(j - 6)); capa.precargar(ts); if (base) base.precargar(ts); const go = () => { ir(i); i = i >= 6 ? -6 : i + 1; an = setTimeout(go, i === -6 ? 1400 : +(F.querySelector("#sxV") || {value: 450}).value); }; go(); };
    const cerrar = () => { parar_(); M.remove(); F.remove(); removeEventListener("keydown", tecla); };
    const tecla = ev => { if (ev.key === "Escape") cerrar(); else if (ev.key === "ArrowLeft") F.querySelector('[data-x="-1"]').click(); else if (ev.key === "ArrowRight") F.querySelector('[data-x="1"]').click(); };
    F.querySelector("#sxC").onclick = cerrar; F.addEventListener("click", ev => { if (ev.target === F) cerrar(); }); addEventListener("keydown", tecla);
    let tm = null; M.on("moveend", () => { clearTimeout(tm); tm = setTimeout(tira, 400); });
    setTimeout(() => { M.invalidateSize(); tira(); ir(0); }, 50);
  }
  function encuadrar(){
    if (!MAPS.length) return; const e = st.cod && est().find(x => x.codigo === st.cod);
    MAPS[0].invalidateSize(); if (e) MAPS[0].setView([e.lat, e.lon], 8); else MAPS[0].fitBounds(ZONAS[st.z][1]);
    setTimeout(() => MAPS.forEach(m => m.invalidateSize()), 60);
  }
  function cambio(){                                             // nueva fecha/hora: actualiza capas, controles y datos
    const f = st.t.toISOString().slice(0, 10), min = st.t.getUTCHours() * 60 + st.t.getUTCMinutes();
    el.querySelector("#sfF").value = f; el.querySelector("#sfH").value = Math.floor(min / 10) * 10;
    el.querySelector("#sfLoc").textContent = "· " + st.t.toLocaleString("es-CL", {timeZone: "America/Santiago", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23"}) + " hora de Chile";
    el.querySelector("#sfT").textContent = `${f.split("-").reverse().join("-")} ${p2(st.t.getUTCHours())}:${p2(st.t.getUTCMinutes())} UTC`;
    CAPAS.forEach(({capa, sb}) => { capa.ir(st.t); if (sb) sb.ir(st.t); });
    const av = [];
    if (viejo() && GRUPOS[st.g][1].some(k => L_[k].paso === 10)) av.push("La NASA guarda las imágenes GOES solo ~90 días: para esta fecha los paneles GOES salen vacíos (IMERG y los productos diarios sí están). Para GOES antiguo use Precipitación → Verificar → «GOES original (NOAA)».");
    if ((Date.now() - st.t) / 36e5 < 6 && GRUPOS[st.g][1].includes("imerg")) av.push("IMERG llega con ~5–6 h de atraso: para las últimas horas el panel de lluvia puede salir vacío.");
    el.querySelector("#sfAviso").innerHTML = av.map(t => `<div class="scard" style="color:#e3b341;font-size:13px">${esc(t)}</div>`).join("");
    datosHora();
  }
  function animar(){                                             // recorre las 2 h previas cada 10 min y vuelve a la hora elegida
    if (anim){ parar(); return; }
    const fin = new Date(st.t), fr = [...Array(13).keys()].map(i => new Date(+fin - (12 - i) * 6e5)); let i = 0;
    CAPAS.forEach(({capa, sb}) => { capa.precargar(fr); if (sb) sb.precargar(fr); });
    el.querySelector("#sfAn").textContent = "■ Detener"; el.querySelector("#sfAn").classList.add("on");
    const paso = () => { st.t = fr[i]; cambio(); i = (i + 1) % fr.length; anim = setTimeout(paso, i === 0 ? 1400 : 500); };
    paso();
  }
  function parar(){ if (anim){ clearTimeout(anim); anim = null; } const b = el && el.querySelector("#sfAn"); if (b){ b.textContent = "▶ Animar 2 h previas"; b.classList.remove("on"); } }

  // ---------------------------------------- estaciones en los mapas con su dato de esa hora (archivo minutario, desde el 8-nov-2026)
  async function datosHora(){
    const t = ++tok, D = el.querySelector("#sfD"), f = st.t.toISOString().slice(0, 10), hh = st.t.getUTCHours();
    const E = est(), e0 = st.cod && E.find(x => x.codigo === st.cod);
    const B = MAPS.length ? MAPS[0].getBounds().pad(.05) : null;
    let lista = e0 ? [e0, ...(e0.vecinas || []).map(c => E.find(x => x.codigo === c)).filter(Boolean)] : E.filter(x => B && B.contains([x.lat, x.lon]));
    lista = lista.slice(0, 60);
    LISTA = lista;
    if (f < "2026-11-08"){ pintarEst(lista, {}); D.innerHTML = `<small style="color:var(--mu)">Los datos de las estaciones por hora están desde el 8-nov-2026.</small>`; return; }
    D.innerHTML = `<small style="color:var(--mu)">Leyendo datos de las estaciones…</small>`;
    LISTA = lista; const V = await valores(lista, st.t);
    if (t !== tok) return;
    pintarEst(lista, V);
    const n = (x, d = 1) => x === "" || x == null || !isFinite(+x) ? "—" : (+x).toFixed(d);
    const filas = lista.filter(x => V[x.codigo]).sort((x, y) => (V[y.codigo].pp || 0) - (V[x.codigo].pp || 0));
    D.innerHTML = `<div style="display:flex;align-items:baseline;gap:8px;margin-bottom:8px"><b style="font-size:14px">Estaciones a las ${p2(hh)}:${p2(st.t.getUTCMinutes())} UTC</b>
      <small style="color:var(--mu)">${e0 ? `${esc(e0.nombre)} y sus vecinas` : `las ${filas.length} estaciones DMC del encuadre, de más a menos lluvia`} · en el mapa, círculo azul = llovió en la última hora</small></div>
      ${filas.length ? `<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px">
      <tr style="color:var(--mu);text-align:right"><th style="text-align:left;padding:4px 8px">Estación</th><th style="padding:4px 8px">Lluvia última hora mm</th><th style="padding:4px 8px">Ts °C</th><th style="padding:4px 8px">HR %</th><th style="padding:4px 8px">Viento kt</th><th style="padding:4px 8px">Radiación W/m²</th></tr>
      ${filas.slice(0, 30).map(x => { const d = V[x.codigo]; return `<tr style="border-top:1px solid var(--bd)${x.codigo === st.cod ? ";background:color-mix(in srgb,var(--oro) 14%,transparent);font-weight:600" : ""}"><td style="padding:4px 8px"><a href="#" data-se="${x.codigo}" style="color:inherit">${esc(x.nombre)}</a></td>
        <td style="text-align:right;padding:4px 8px${d.pp > 0 ? ";color:#58a6ff;font-weight:600" : ""}">${d.npp ? d.pp.toFixed(1) : "—"}</td><td style="text-align:right;padding:4px 8px">${n(d.T)}</td><td style="text-align:right;padding:4px 8px">${n(d.HR, 0)}</td>
        <td style="text-align:right;padding:4px 8px">${n(d.ff, 0)}${d.dd != null && d.dd !== "" ? ` <small style="color:var(--mu)">${p2(Math.round(+d.dd / 10))}0°</small>` : ""}</td><td style="text-align:right;padding:4px 8px">${n(d.Rad, 0)}</td></tr>`; }).join("")}</table></div>` : `<small style="color:var(--mu)">Sin datos de estaciones para esa hora.</small>`}`;
    D.querySelectorAll("[data-se]").forEach(a_ => a_.onclick = ev => { ev.preventDefault(); elegir(a_.dataset.se); });
  }
  let LISTA = [];
  const CACHEV = new Map();
  async function valores(lista, t){                              // lluvia de la hora previa y valores al minuto más cercano (±15 min) de cada estación
    if (t.toISOString() < "2026-11-08") return {};
    const key = +t + "|" + lista.map(x => x.codigo).join(","); if (CACHEV.has(key)) return CACHEV.get(key);
    const a = new Date(+t - 3600e3).toISOString().slice(0, 13), b = t.toISOString().slice(0, 13), V = {}, T0 = +t;
    try {
      for (let i = 0; i < lista.length; i += 25){
        const r = await fetch(`/api/minutarios?cod=${lista.slice(i, i + 25).map(x => x.codigo).join(",")}&desde=${a}&hasta=${b}`); const j = r.ok ? await r.json() : null; if (!j || !j.cab) continue;
        const cab = j.cab.split(",");
        j.filas.forEach(l => { const v = l.split(","), o = {}; cab.forEach((c, k) => o[c] = v[k]); const tm = Date.parse(o.momento.replace(" ", "T") + "Z"), d = V[o.codigo] = V[o.codigo] || {pp: 0, npp: 0};
          if (tm > T0 - 3600e3 && tm <= T0 && o.rr1m !== ""){ d.pp += +o.rr1m; d.npp++; }
          const dif = Math.abs(tm - T0); if (dif <= 15 * 6e4 && (d.dif == null || dif < d.dif)){ d.dif = dif; d.T = o.T; d.HR = o.HR; d.ff = o.ff10; d.dd = o.dd10; d.Rad = o.Rad; } });
      }
    } catch (e) { return V; }
    CACHEV.set(key, V); if (CACHEV.size > 60) CACHEV.delete(CACHEV.keys().next().value);
    return V;
  }
  // marcadores: estación elegida con anillos finos de 10 y 60 km; las demás, puntos pequeños (azules si llovió en la hora previa)
  const texto = (x, d) => `<b>${esc(x.nombre)}</b>${d && (d.npp || d.T) ? `<br>${d.npp ? `lluvia hora previa: ${d.pp.toFixed(1)} mm` : "lluvia: —"}${d.T !== undefined && d.T !== "" ? ` · Ts ${(+d.T).toFixed(1)} °C` : ""}${d.HR !== undefined && d.HR !== "" ? ` · HR ${Math.round(+d.HR)} %` : ""}` : "<br><span style='opacity:.7'>sin dato a esta hora</span>"}`;
  function marcas(m, lista, V, capa){
    lista.forEach(x => { const d = V[x.codigo], yo = x.codigo === st.cod, llueve = d && d.pp > 0;
      if (yo){
        [[10000, "2 3", .75], [60000, "5 5", .55]].forEach(([R, da, op]) => {
          L.circle([x.lat, x.lon], {radius: R, color: "#ffffff", weight: .8, opacity: op, fill: false, dashArray: da, interactive: false}).addTo(capa);
          L.marker([x.lat + R / 111320, x.lon], {interactive: false, icon: L.divIcon({className: "", html: `<span style="font:600 10px system-ui;color:#fff;opacity:${op + .15};text-shadow:0 0 3px #000,0 0 2px #000;white-space:nowrap;transform:translate(-50%,-115%);display:inline-block">${R / 1000} km</span>`, iconSize: [0, 0]})}).addTo(capa); });
        L.circleMarker([x.lat, x.lon], {radius: 10, color: "#E8783A", weight: 1, opacity: .55, fill: false, interactive: false}).addTo(capa);
      }
      L.circleMarker([x.lat, x.lon], {bubblingMouseEvents: false, radius: yo ? 5 : llueve ? 4.5 : 3.2, color: "#ffffff", weight: yo ? 1.6 : 1, opacity: .95,
        fillColor: yo ? "#E8783A" : llueve ? "#58a6ff" : "#11161c", fillOpacity: 1})
        .bindTooltip(texto(x, d), {direction: "top", offset: [0, -6], opacity: .95}).on("click", () => elegir(x.codigo)).addTo(capa);
    });
  }
  function pintarEst(lista, V){
    MARC.forEach(x => x.remove()); MARC = [];
    MAPS.forEach(m => { const g = L.layerGroup().addTo(m); marcas(m, lista, V, g); MARC.push(g); });
  }
  return {init, abrir, pintar: () => el && el.dataset.listo && (MAPS.forEach(m => m.invalidateSize()), datosHora())};
})();
