// Worker de «Mis alertas»: cada 5 minutos lee la red EMA de la DMC, evalúa las reglas de cada persona (qc/equipo)
// y avisa por Telegram / correo (Resend) solo lo que aparece. Estado en el KV «DATOS» (qc/avisos_enviados).
// Escribe también qc/ema_rapido (último dato de cada estación) que la página usa para su contador de alertas.
// Secretos: DMC_USUARIO, DMC_TOKEN, TELEGRAM_TOKEN, RESEND_API_KEY, RESEND_FROM (los sube .github/workflows/worker.yml).
import { descargar, resumir } from "./dmc.js";
import { planificar, mensaje } from "./avisos.js";

async function telegram(env, chat, txt){
  if (!(env.TELEGRAM_TOKEN && chat)) return null;      // null = canal sin configurar (no es un fallo)
  const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_TOKEN}/sendMessage`, {method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify({chat_id: chat, text: txt})});
  return r.ok;
}
async function correo(env, dest, txt){
  if (!(env.RESEND_API_KEY && env.RESEND_FROM && dest)) return null;
  const r = await fetch("https://api.resend.com/emails", {method: "POST", headers: {Authorization: `Bearer ${env.RESEND_API_KEY}`, "content-type": "application/json"},
    body: JSON.stringify({from: env.RESEND_FROM, to: [dest], subject: "METOTEC · Mis alertas", text: txt})});
  return r.ok;
}

export async function respaldar(env, crudo, ahora){
  const clave = "respaldo/red/" + new Date(ahora).toISOString().slice(0, 16).replace(/[-:]/g, "");
  const gz = await new Response(new Blob([JSON.stringify(crudo)]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer();
  await env.DATOS.put(clave, gz, {expirationTtl: 3 * 86400});
  return {clave, kb: Math.round(gz.byteLength / 1024)};
}

const REPO = "orlalv/metotec", LIMITE_MIN = 20;
/** Mira la última ejecución del control (qc.yml). Si la más reciente empezó hace más de LIMITE_MIN minutos, o lleva ese tiempo
    en cola sin arrancar, lanza una nueva. Necesita el secreto GH_DISPARO (token de GitHub con permiso Actions: escritura). */
export async function vigilar(env, ahora = Date.now()){
  if (!env.GH_DISPARO) return {estado: "sin token GH_DISPARO"};
  const h = {Authorization: "Bearer " + env.GH_DISPARO, Accept: "application/vnd.github+json", "User-Agent": "metotec-vigilante"};
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/qc.yml/runs?per_page=10`, {headers: h});
  if (!r.ok) throw new Error("GitHub HTTP " + r.status);
  const L = (await r.json()).workflow_runs || [];
  const corriendo = L.find(x => x.status === "in_progress");
  const ult = L.find(x => x.status === "completed");
  const min = x => x ? Math.round((ahora - Date.parse(x)) / 60000) : null;
  const sano = (corriendo && min(corriendo.run_started_at || corriendo.created_at) < 40) || (ult && min(ult.updated_at) < LIMITE_MIN);
  const est = {t: new Date(ahora).toISOString().slice(0, 19) + "Z", ultima_fin: ult ? ult.updated_at : null, min_desde_ultima: ult ? min(ult.updated_at) : null, corriendo: !!corriendo};
  if (!sano){
    const d = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/qc.yml/dispatches`, {method: "POST", headers: {...h, "content-type": "application/json"}, body: JSON.stringify({ref: "main"})});
    est.relanzado = d.status === 204; if (!est.relanzado) est.error = "dispatch HTTP " + d.status;
    const ant = await env.DATOS.get("qc/vigilante", "json");
    est.relanzos = [...((ant && ant.relanzos) || []), est.t].slice(-20);
  } else {
    const ant = await env.DATOS.get("qc/vigilante", "json"); est.relanzos = (ant && ant.relanzos) || [];
  }
  await env.DATOS.put("qc/vigilante", JSON.stringify(est));
  return est;
}

export async function correr(env, ahora = Date.now()){
  const res = {inicio: new Date(ahora).toISOString().slice(0, 19) + "Z", errores: []};
  // Pase lo que pase, al final se deja el estado en el KV (si no, el indicador «Servicios» dice «Sin información» y no se sabe por qué)
  try {
    const [equipo, obs, previo] = await Promise.all(["qc/equipo", "qc/sensorial", "qc/avisos_enviados"].map(k => env.DATOS.get(k, "json")));
    let ema = null, crudo = null;
    try { crudo = await descargar(env); ema = resumir(crudo, ahora); res.estaciones = ema.estaciones.length; res.datos_hasta = ema.datos_hasta; }
    catch (e) { res.errores.push("EMA: " + e.message); }
    // respaldo del minutario: cada 30 min se guarda la respuesta completa del servicio (gzip, 3 días). Si el control de GitHub
    // se detiene, la pasada siguiente rellena el archivo con estos respaldos (qc/respaldo.py) y no se pierden datos.
    try { if (crudo && new Date(ahora).getUTCMinutes() % 30 < 5) res.respaldo = await respaldar(env, crudo, ahora); }
    catch (e) { res.errores.push("Respaldo: " + e.message); }
    if (ema) await env.DATOS.put("qc/ema_rapido", JSON.stringify(ema));

    res.activas = 0; res.envios = 0;
    try {
      const plan = planificar(equipo, ema, obs, previo, {ahora, sinEma: !ema, sinObs: !obs});
      res.activas = plan.activas;
      for (const {persona: p, nuevos} of plan.avisar){
        const txt = mensaje(nuevos), R = [];
        try { R.push(p.telegram ? await telegram(env, p.telegram, txt) : null); } catch (e) { R.push(false); res.errores.push("Telegram: " + e.message); }
        try { R.push(p.correo ? await correo(env, p.correo, txt) : null); } catch (e) { R.push(false); res.errores.push("Correo: " + e.message); }
        res.envios += R.filter(x => x === true).length;
        // si todos los intentos fallaron, no se da por avisado: se reintenta en la pasada siguiente
        if (R.includes(false) && !R.includes(true)){ const ids = new Set(nuevos.map(h => h.id)); plan.estado[p.nombre] = plan.estado[p.nombre].filter(id => !ids.has(id)); }
      }
      const nuevoEstado = JSON.stringify(plan.estado);
      if (nuevoEstado !== JSON.stringify(previo || {})) await env.DATOS.put("qc/avisos_enviados", nuevoEstado);
    } catch (e) { res.errores.push("Alertas: " + e.message); }
  } catch (e) { res.errores.push("Worker: " + e.message); }
  // vigilante: si el control de calidad de GitHub lleva más de 20 min sin arrancar, se relanza desde aquí
  try { res.vigilante = await vigilar(env, ahora); } catch (e) { res.errores.push("Vigilante: " + e.message); }
  // estado del servicio de la DMC y del propio Worker (lo muestra el indicador «Servicios» de la página)
  try {
    const ant = await env.DATOS.get("qc/servicios_worker", "json");
    const ok = res.estaciones != null, desde = ok ? res.inicio : (ant && ant.dmc_ultimo_ok) || null;
    await env.DATOS.put("qc/servicios_worker", JSON.stringify({t: res.inicio, dmc_ok: ok, dmc_ultimo_ok: desde, error: res.errores.slice(0, 3), estaciones: res.estaciones ?? null, datos_hasta: res.datos_hasta ?? null, envios: res.envios ?? 0}));
  } catch (e) { res.errores.push("estado: " + e.message); }
  return res;
}

export default {
  async scheduled(event, env, ctx){
    ctx.waitUntil(correr(env, event.scheduledTime).then(r => console.log(JSON.stringify(r))).catch(e => console.error("alertas: " + e.stack)));
  }
};
