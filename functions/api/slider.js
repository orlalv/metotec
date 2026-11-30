// Puente a RAMMB/CIRA SLIDER (slider.cira.colostate.edu) para el panel de satélite de «ver casillas»:
// el navegador no puede pedir las imágenes de SLIDER directo (otro dominio). Solo deja pasar rutas de GOES-19 disco completo.
//   GET ?p=json/goes-19/full_disk/cloud_layers_cira_clavr-x/latest_times_5760.json
//   GET ?p=imagery/AAAA/MM/DD/goes-19---full_disk/cloud_layers_cira_clavr-x/AAAAMMDDhhmmss/04/007_012.png
// Fuente: NOAA/CIRA RAMMB SLIDER (citar). Se guarda en la caché de Cloudflare para no repetir pedidos.
const OK = /^(json\/goes-19\/full_disk\/[a-z0-9_.-]+\/(latest_times(_5760)?|available_dates)\.json|imagery\/\d{4}\/\d{2}\/\d{2}\/goes-19---full_disk\/[a-z0-9_.-]+\/\d{14}\/0[0-5]\/\d{3}_\d{3}\.png)$/;
export async function onRequestGet({ request }){
  const p = new URL(request.url).searchParams.get("p") || "";
  if (!OK.test(p)) return new Response("Ruta no permitida", { status: 400 });
  const img = p.startsWith("imagery/");
  const r = await fetch("https://slider.cira.colostate.edu/data/" + p, { cf: { cacheTtl: img ? 86400 : 120, cacheEverything: true }, headers: { "user-agent": "metotec.cl control de calidad (DMC)" } });
  if (!r.ok) return new Response("SLIDER " + r.status, { status: r.status === 404 ? 404 : 502 });
  return new Response(r.body, { headers: { "content-type": img ? "image/png" : "application/json; charset=utf-8", "cache-control": img ? "public, max-age=86400" : "public, max-age=120", "access-control-allow-origin": "*" } });
}
