// FAENA AI · panel web (sin dependencias, funciona sin internet)
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const clp = (n) => "$" + Math.round(n || 0).toLocaleString("es-CL");
const fecha = (iso) => iso ? iso.slice(0, 10).split("-").reverse().join("/") : "—";
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const md = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
const sesion = "web-" + Math.random().toString(36).slice(2, 8);
let tablaActual = "solicitudes";

async function api(url, opts = {}) {
  const r = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
  const d = await r.json();
  if (!r.ok && d.error) throw new Error(d.error);
  return d;
}
const post = (url, body) => api(url, { method: "POST", body: JSON.stringify(body || {}) });

function toast(t) {
  const el = $("#toast"); el.textContent = t; el.classList.add("ver");
  clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("ver"), 3200);
}

// ----------------------------------------------------------------------------- estado
async function cargarEstado() {
  const e = await api("/api/estado");
  $("#obra").textContent = `${e.obra.nombre} · ${e.obra.comuna}, ${e.obra.region}`;
  $("#hoy").textContent = e.hoy_cl; $("#dia").textContent = e.dia_semana;
  const m = $("#modo"); m.textContent = e.modo; m.className = "chip-modo " + (e.es_demo ? "demo" : "ia");
  $("#vision").textContent = e.vision;
  mostrarGastoIA(e.gasto_ia);
  aplicarEntorno(e);
  const i = e.impacto;
  $("#impacto").innerHTML = `
    <div class="kpi dinero"><div class="v">${clp(e.plata_detectada)}</div><div class="l">plata detenida detectada en recorridos</div></div>
    <div class="kpi"><div class="v">${i.gestiones_automaticas}</div><div class="l">gestiones resueltas por el agente</div></div>
    <div class="kpi"><div class="v">${i.decisiones_humanas}</div><div class="l">decisiones que pidió a personas</div></div>
    <div class="kpi"><div class="v">${i.duplicados_evitados}</div><div class="l">compras duplicadas evitadas</div></div>
    <div class="kpi" title="${esc(i.nota)}"><div class="v">~${Math.round(i.minutos_ahorrados_estimados / 60)} h</div><div class="l">de trabajo administrativo ahorrado (estimado)</div></div>`;
  $("#monitoreo").innerHTML = e.monitoreando.map((x) => `<li>${esc(x)}</li>`).join("") +
    `<li>Política: OC automática bajo ${clp(e.politica.umbral_oc_automatica_clp)} (firmada por ${esc(e.politica.firmada_por)})</li>`;
  const urgentes = (e.alertas["Crítica"] || 0) + e.decisiones_pendientes;
  $("#badge-agente").textContent = urgentes || "";
}

// ----------------------------------------------------------------------------- operación / demo
let entorno = null;
function aplicarEntorno(e) {
  if (entorno === e.entorno) return;
  entorno = e.entorno;
  const op = e.entorno !== "demo";
  document.body.classList.toggle("operacion", op);
  $(".reloj").title = e.reloj_real ? "Fecha de hoy (America/Santiago)" : "Fecha simulada de la demo: avánzala para ver cómo reacciona el monitor";
  $(".reloj .fecha small").textContent = e.reloj_real ? "Hoy" : "Hoy en la obra (simulado)";
  $("#btn-monitor").title = "Revisar la obra ahora (también lo hace solo cada minuto)";
  if (!op) return;
  usuarioActual = e.usuario_panel;
  $("#texto").placeholder = `Escribe como ${e.usuario_panel.split(" ")[0]} (oficina)…`;
  $(".wa-txt small").textContent = e.whatsapp ? "Oficina · terreno escribe por WhatsApp (conectado)" : "Oficina · WhatsApp aún sin conectar";
  $("#chat .msg.sistema").innerHTML = `Escribes como <b>${esc(e.usuario_panel)}</b> (oficina). La gente de terreno le escribe a FAENA por WhatsApp `
    + `desde su propio número; esas conversaciones aparecen aquí en vivo, marcadas con 📱.`
    + (e.whatsapp ? "" : " <b>WhatsApp todavía no está conectado</b> (faltan las claves de Twilio en .env).");
  const et = $(".panel-datos .etiqueta-sim"); if (et) et.textContent = "Obra ficticia";
}

// ----------------------------------------------------------------------------- plata parada (la pregunta del demo)
async function cargarPlata() {
  const r = await api("/api/plata-parada");
  const parados = {};
  [...r.arriendos, ...r.materiales].forEach((i) => { parados[i.id] = i; });
  const cam = r.camaras[0];
  const cajas = cam ? cam.puntos.map((p) => {
    const it = parados[p.referencia];
    const retiro = (r.en_retiro || []).includes(p.referencia);
    const cls = retiro ? "retiro" : it ? "parado" : "ok";
    const dias = p.dias_sin_movimiento === 0 ? "en uso hoy" : `${p.al_menos ? "≥" : ""}${p.dias_sin_movimiento} ${p.dias_sin_movimiento === 1 ? "día" : "días"} quieto`;
    return `<div class="caja ${cls}" style="left:${p.rect[0] * 100}%;top:${p.rect[1] * 100}%;width:${p.rect[2] * 100}%;height:${p.rect[3] * 100}%"
      title="${esc(p.nombre)} (${esc(p.referencia)}) · ${dias}${it ? " · " + clp(it.monto) : ""}"><span>${esc(p.nombre.split(" (")[0])}<i>${retiro ? "✅ retiro pedido" : dias}</i></span></div>`;
  }).join("") : "";
  $("#plata").innerHTML = `
    <div class="plata-cab">
      <div><small>Plata parada hoy en la obra</small><div class="plata-total">${clp(r.gasto_arriendos + r.capital_materiales)}</div></div>
      <button class="btn-primario" id="btn-preguntar-plata">💰 Que el agente lo resuelva</button>
    </div>
    <div class="plata-partes">
      <div class="parte gasto"><b>${clp(r.gasto_arriendos)}</b><span>arriendos pagados sin uso</span><em>sigue: ${clp(r.gasto_por_dia)} por día</em></div>
      <div class="parte capital"><b>${clp(r.capital_materiales)}</b><span>material quieto en bodega</span><em>no es pérdida: es plata detenida</em></div>
    </div>
    ${cam ? `<div class="camara">
      <div class="camara-cab">📷 ${esc(cam.nombre)} · foto del ${fecha(cam.fecha_foto)}${cam.simulada ? ' <span class="etiqueta-sim">cámara simulada</span>' : ""}</div>
      <div class="camara-img"><img src="${cam.foto}?v=${cam.fecha_foto}" alt="Foto de la cámara de bodega">${cajas}</div>
      <div class="camara-pie">FAENA compara la foto de cada día: lo que no cambia, no se usó (OpenCV, sin IA). ${cam.fotos_en_historial} fotos en el historial.</div>
    </div>` : ""}
    <ul class="plata-lista">${[...r.arriendos, ...r.materiales].map((i) => `<li class="${i.tipo}">
      <b>${clp(i.monto)}</b> ${esc(i.tipo === "arriendo" ? (i.cantidad !== 1 ? i.cantidad + " × " : "") + i.nombre : i.nombre)}
      <small>${esc(i.evidencia)}</small></li>`).join("") || "<li>Nada parado hoy 👍</li>"}</ul>`;
}
document.addEventListener("click", (ev) => {
  if (ev.target.closest("#btn-preguntar-plata")) enviarComo(entorno === "demo" ? "María González" : usuarioActual, "¿Cuánta plata tenemos parada en la obra?");
});

// ----------------------------------------------------------------------------- decisiones y alertas
async function cargarDecisiones() {
  const ds = await api("/api/decisiones");
  const pend = ds.filter((d) => d.estado === "pendiente");
  $("#n-dec").textContent = pend.length;
  const hechas = ds.filter((d) => d.estado !== "pendiente").slice(0, 4);
  $("#decisiones").innerHTML = pend.length || hechas.length ? [...pend, ...hechas].map((d) => `
    <div class="tarjeta decision ${d.estado !== "pendiente" ? "hecha" : ""}">
      <div class="tit">${esc(d.titulo)}</div>
      <div class="det">${esc(d.detalle)}</div>
      ${d.estado === "pendiente" ? `<div class="botones-dec">
        <button class="aprobar" data-dec="${d.id}" data-acc="aprobar">✓ Aprobar</button>
        <button class="rechazar" data-dec="${d.id}" data-acc="rechazar">✕ Rechazar</button></div>`
      : `<div class="meta"><span>${d.estado === "aprobada_por_politica" ? "⚡ Ejecutado por política" : d.estado === "aprobada" ? "✓ Aprobado" : d.estado === "resuelta_por_evidencia" ? "👁 Resuelto con evidencia del recorrido" : "✕ Rechazado"}</span><span>${esc(d.resuelto_por || "")}</span></div>`}
    </div>`).join("") : `<div class="vacio">Nada pendiente. El agente está resolviendo solo lo que cumple la política.</div>`;
}

async function cargarAlertas() {
  const als = await api("/api/alertas");
  const abiertas = als.filter((a) => a.estado === "abierta");
  $("#n-al").textContent = abiertas.length;
  $("#alertas").innerHTML = als.length ? als.slice(0, 14).map((a) => `
    <div class="tarjeta ${a.severidad} ${a.estado}">
      <div class="det"><span class="sev ${a.severidad}">${a.severidad}</span>${md(a.detalle)}</div>
      <div class="acc">➜ ${md(a.accion)}</div>
      ${a.evidencia && a.evidencia.length ? `<div class="evid">${a.evidencia.map((u) => `<a href="${u}" target="_blank"><img src="${u}" alt="evidencia"></a>`).join("")}</div>` : ""}
      <div class="meta"><span>${esc(a.origen)} · ${fecha(a.fecha)}</span>${a.estado === "abierta" ? `<a href="#" data-cerrar="${a.id}">marcar resuelta</a>` : "<span>resuelta</span>"}</div>
    </div>`).join("") : `<div class="vacio">Sin alertas.</div>`;
}

// ----------------------------------------------------------------------------- actividad
async function cargarActividad() {
  const evs = await api("/api/actividad?n=50");
  $("#feed").innerHTML = evs.map((e) => {
    let txt = "";
    if (e.tipo === "herramienta") txt = `<code>${esc(e.herramienta)}</code> <span class="j">${esc(e.justificacion || "")}</span>${e.error ? ` <span class="j">⚠ ${esc(e.error)}</span>` : ""}`;
    else if (e.tipo === "percepcion") txt = `<b>${esc(e.actor)}</b>: <span class="j">${esc((() => { try { const x = JSON.parse(e.entrada || "{}"); return x.texto || e.justificacion; } catch { return e.justificacion; } })())}</span>`;
    else txt = `<span class="j">${esc(e.justificacion || e.tipo)}</span>`;
    const ids = e.ids && e.ids.length ? ` <span class="t">[${e.ids.slice(0, 4).map(esc).join(", ")}]</span>` : "";
    return `<div class="ev ${e.error ? "err" : ""}"><div>${e.icono}</div><div>${txt}${ids}<div class="t">${fecha(e.ts_sim)} · ${esc(e.ts_real.slice(11, 19))} · ${esc(e.actor)}</div></div></div>`;
  }).join("");
}

// ----------------------------------------------------------------------------- chat
let usuarioActual = "Juan Pérez";
const ROLES = { jefe_terreno: ["Jefe de terreno", "#1b3a6b"], bodeguero: ["Bodeguero", "#7a4b00"], administradora_obra: ["Administradora", "#12a150"],
  profesional_terreno: ["Prof. de terreno", "#5b3fd1"], adquisiciones: ["Adquisiciones", "#d92d20"] };
const rolTxt = (r) => (ROLES[r] || [r.replaceAll("_", " ")])[0];
const colorRol = (r) => (ROLES[r] || [0, "#475467"])[1];
const iniciales = (n) => n.split(" ").map((x) => x[0]).slice(0, 2).join("").toUpperCase();
function elegirUsuario(nombre) {
  usuarioActual = nombre;
  $$(".persona").forEach((b) => { const on = b.dataset.nombre === nombre; b.classList.toggle("activa", on); b.setAttribute("aria-checked", on); });
  $("#texto").placeholder = `Mensaje de ${nombre.split(" ")[0]}…`;
}
function agregarMsg(clase, quien, html) {
  const d = document.createElement("div");
  d.className = "msg " + clase;
  d.innerHTML = (quien ? `<div class="quien">${esc(quien)}</div>` : "") + html;
  $("#chat").appendChild(d); $("#chat").scrollTop = 1e9;
  return d;
}

function enviarComo(usuario, texto) {
  elegirUsuario(usuario);
  const tab = document.querySelector('[data-p="p-chat"]');
  if (tab && getComputedStyle(tab).display !== "none") tab.click();
  enviar(texto, usuario);
}
async function enviar(texto, usuario) {
  if (!texto.trim()) return;
  agregarMsg("yo", usuario, esc(texto));
  const esp = document.createElement("div"); esp.className = "escribiendo"; esp.textContent = "FAENA AI está trabajando…";
  $("#chat").appendChild(esp); $("#chat").scrollTop = 1e9;
  try {
    const r = await post("/api/chat", { usuario, texto, sesion });
    esp.remove();
    const pasos = (r.pasos || []).map((p) => p.tipo === "plan"
      ? `<div class="paso plan">🧠 ${esc(p.texto)}</div>`
      : `<div class="paso"><code>${esc(p.herramienta)}</code> ${esc(p.resumen || "")}${p.por_que ? ` — <i>${esc(p.por_que)}</i>` : ""}</div>`).join("");
    agregarMsg("agente", "FAENA AI", md(r.respuesta) + (pasos ? `<details><summary>Ver cómo lo resolvió (${r.pasos.length} pasos)</summary>${pasos}</details>` : "")
      + (textoCosto(r.costo) ? `<div class="costo-ia">${textoCosto(r.costo)}</div>` : ""));
  } catch (e) { esp.remove(); agregarMsg("sistema", "", "Error: " + esc(e.message)); }
  refrescar();
}

// ----------------------------------------------------------------------------- WhatsApp real (Twilio)
let ultimoWa = null;
async function cargarWhatsApp() {
  if (ultimoWa === null) {                       // al abrir el panel, muestra solo los últimos mensajes
    const todos = await api("/api/canal/mensajes?desde=0");
    ultimoWa = todos.length > 6 ? todos[todos.length - 7].id : 0;
  }
  const ms = await api(`/api/canal/mensajes?desde=${ultimoWa}`);
  for (const m of ms) {
    ultimoWa = Math.max(ultimoWa, m.id);
    if (m.rol === "agente") agregarMsg("agente wa", "FAENA AI · respondió por WhatsApp", md(m.texto));
    else agregarMsg("yo wa", `📱 ${m.usuario} · por WhatsApp`, esc(m.texto));
  }
}

// ----------------------------------------------------------------------------- tablas
const COLS = {
  solicitudes: [["id", "Solicitud"], ["fecha", "Fecha", fecha], ["solicitante", "Solicitante"], ["partida", "Partida"], ["nombre", "Material"],
    ["cantidad", "Cant.", null, "num"], ["fecha_requerida", "Requerida", fecha], ["cantidad_reservada", "Reservado", null, "num"],
    ["cantidad_comprar", "A comprar", null, "num"], ["estado", "Estado", "estado"], ["clasificacion", "Clasif."], ["referencia", "Ref."]],
  inventario: [["codigo", "Código"], ["nombre", "Material"], ["unidad", "Unidad"], ["fisico", "Físico", null, "num"], ["reservado", "Reservado", null, "num"],
    ["libre", "Libre", null, "num"], ["en_camino", "En camino (OC)", null, "num"]],
  ordenes: [["id", "OC"], ["razon_social", "Proveedor"], ["fecha", "Emitida", fecha], ["fecha_entrega", "Entrega", fecha], ["estado", "Estado", "estado"],
    ["neto", "Neto", clp, "num"], ["flete", "Flete", clp, "num"], ["autorizacion", "Autorización"], ["lineas", "Detalle", (ls) => ls.map((l) => `${l.cantidad} × ${l.nombre}` + (l.recibida ? ` (rec. ${l.recibida})` : "")).join("<br>")]],
  cotizaciones: [["id", "Cotización"], ["solicitud_id", "Solicitud"], ["razon_social", "Proveedor"], ["fecha", "Fecha", fecha], ["vigencia", "Vigencia", fecha],
    ["plazo_dias", "Plazo (días háb.)", null, "num"], ["flete", "Flete", clp, "num"], ["estado", "Estado", "estado"]],
  proveedores: [["id", "ID"], ["razon_social", "Razón social"], ["rut", "RUT"], ["comuna", "Comuna"], ["distancia_km", "Km a obra", null, "num"],
    ["plazo_habitual", "Plazo", null, "num"], ["cumplimiento", "Cumplimiento", (v) => Math.round(v * 100) + "%", "num"],
    ["despacho_gratis_desde", "Despacho gratis desde", (v) => v ? clp(v) : "—", "num"], ["categorias", "Categorías", (v) => v.join(", ")]],
  arriendos: [["id", "Arriendo"], ["tipo", "Equipo"], ["cantidad", "Cant.", null, "num"], ["zona", "Zona"], ["partida", "Partida"], ["estado_partida", "Estado partida", "estado"],
    ["proveedor", "Arrendador"], ["tarifa_diaria", "Tarifa/día", clp, "num"], ["estado", "Estado", "estado"]],
};
const claseEstado = (v) => /recibida_total|consumida|entregada|reservada$|adjudicada|activo|terminada|cerrada/.test(v) ? "ok"
  : /anulada|rechaz|vencida/.test(v) ? "mal" : /parcial|por_comprar|cotizacion|retiro|orden/.test(v) ? "alerta" : "";

async function cargarTabla(nombre = tablaActual) {
  tablaActual = nombre;
  const filas = await api("/api/tabla/" + nombre);
  const cols = COLS[nombre];
  $("#tabla").innerHTML = `<table><thead><tr>${cols.map((c) => `<th>${c[1]}</th>`).join("")}</tr></thead><tbody>${filas.map((f) =>
    `<tr>${cols.map(([k, , fmt, cls]) => {
      let v = f[k];
      if (fmt === "estado") v = v ? `<span class="estado ${claseEstado(v)}">${esc(String(v).replaceAll("_", " "))}</span>` : "";
      else if (typeof fmt === "function") v = v === null || v === undefined ? "—" : fmt(v);
      else v = v === null || v === undefined ? "" : esc(typeof v === "number" ? v.toLocaleString("es-CL") : v);
      return `<td class="${cls || ""}">${v}</td>`;
    }).join("")}</tr>`).join("")}</tbody></table>`;
}

// ----------------------------------------------------------------------------- recorrido
// ----------------------------------------------------------------------------- gasto en IA
const usd = (n) => "US$" + Number(n || 0).toLocaleString("es-CL", { minimumFractionDigits: 2, maximumFractionDigits: 3 });
function textoCosto(c) {
  if (!c || !c.llamadas) return "";
  if (c.modelo === "mock") return "Costo IA: $0 (visión en modo demo)";
  if (c.usd === null) return `Costo IA: sin precio para ${esc(c.modelo)}`;
  return `Costo IA: ${clp(c.clp)} (${usd(c.usd)})${c.fotos ? ` · ${c.fotos} fotos enviadas` : ""} · ${c.llamadas} llamada${c.llamadas === 1 ? "" : "s"} a ${esc(c.modelo)}`;
}
function mostrarGastoIA(g) {
  if (!g) return;
  const chip = $("#gasto-ia");
  chip.textContent = `IA este mes: ${clp(g.clp)}` + (g.tope_clp ? ` de ${clp(g.tope_clp)}` : "");
  chip.classList.toggle("tope", !!g.tope_alcanzado);
  const por = g.por_origen || {};
  chip.title = `Gasto en IA de ${g.mes}: ${usd(g.usd)} (≈ ${clp(g.clp)} a $${g.usd_clp}/US$)\n` +
    `Recorridos: ${clp(por.recorrido?.clp)} en ${por.recorrido?.veces || 0} · Preguntas: ${clp(por.chat?.clp)} en ${por.chat?.veces || 0}` +
    (g.tope_usd ? `\nTope mensual: ${usd(g.tope_usd)}` : "\nSin tope mensual (FAENA_IA_TOPE_MES_USD)");
  $("#tope-fotos").textContent = `La IA recibe como máximo ${g.fotos_por_zona} fotos por zona y ${g.fotos_por_recorrido} por recorrido.`;
}

function mostrarRecorrido(r) {
  if (r.error) { $("#resultado-recorrido").innerHTML = `<div class="res-rec">⚠ ${esc(r.error)}</div>`; return; }
  $("#resultado-recorrido").innerHTML = `<div class="res-rec">
    <div>${esc(r.recorrido)} · ${esc(r.motor_vision)}${r.es_demo && !/MODO DEMO/.test(r.motor_vision) ? " <b>(MODO DEMO)</b>" : ""}</div>
    <div>Zonas: ${r.zonas.map(esc).join(", ") || "ninguna (¿se vieron los carteles QR?)"}</div>
    ${r.zonas_con_error && Object.keys(r.zonas_con_error).length ? `<div>⚠ No se pudo analizar: ${Object.keys(r.zonas_con_error).map(esc).join(", ")} (revisa la conexión o la clave). No se generaron alertas para esas zonas.</div>` : ""}
    <div class="dinero">${clp(r.plata_detenida)} detenidos</div>
    <div>${r.alertas.length} hallazgos · ${r.acciones.length} acciones ejecutadas por política</div>
    ${r.fotos_sin_zona ? `<div>ℹ ${r.fotos_sin_zona} fotos sin zona no se analizaron (no se vio un cartel QR). Elige la zona antes de analizar para incluirlas.</div>` : ""}
    ${textoCosto(r.costo) ? `<div class="costo-ia">${textoCosto(r.costo)}</div>` : ""}</div>`;
}

// ----------------------------------------------------------------------------- refresco
async function refrescar() {
  try { await Promise.all([cargarEstado(), cargarDecisiones(), cargarAlertas(), cargarActividad(), cargarTabla(), cargarWhatsApp(), cargarPlata()]); }
  catch (e) { console.error(e); }
}

async function init() {
  const us = await api("/api/usuarios");
  $("#personas").innerHTML = us.map((u) => `
    <button type="button" class="persona" role="radio" data-nombre="${esc(u.nombre)}" style="--c:${colorRol(u.rol)}"
      title="${esc(u.nombre)} · ${esc(rolTxt(u.rol))}${String(u.id).startsWith("WA") ? " · contacto real: puede escribir por WhatsApp" : " · FAENA lo reconoce por " + esc(u.telefono)}">
      <span class="ini">${esc(iniciales(u.nombre))}</span><span class="pn"><b>${esc(u.nombre.split(" ")[0])}${String(u.id).startsWith("WA") ? " 📱" : ""}</b><small>${esc(rolTxt(u.rol))}</small></span>
    </button>`).join("");
  $$(".persona").forEach((b) => b.addEventListener("click", () => elegirUsuario(b.dataset.nombre)));
  elegirUsuario(us[0]?.nombre);
  $("#form-chat").addEventListener("submit", (ev) => { ev.preventDefault(); const t = $("#texto").value; $("#texto").value = ""; enviar(t, usuarioActual); });
  $$(".ejemplos button").forEach((b) => b.addEventListener("click", () => {
    const u = entorno === "demo" ? b.dataset.u : usuarioActual;
    elegirUsuario(u); enviar(b.dataset.t, u);
  }));
  $$(".btn-reloj").forEach((b) => b.addEventListener("click", async () => {
    const r = await post("/api/reloj", { dias: +b.dataset.dias }); toast(`📅 Ahora es ${fecha(r.hoy)} · ${r.alertas_nuevas} alertas nuevas`); refrescar();
  }));
  $("#btn-monitor").addEventListener("click", async () => { const r = await post("/api/monitor"); toast(`⏱ Revisión lista: ${r.alertas_nuevas} alertas nuevas`); refrescar(); });
  $("#btn-postergar").addEventListener("click", async () => {
    const r = await post("/api/demo/postergar", { oc_id: "OC-0004" });
    toast(`📧 Llegó correo: ${r.oc_id} se posterga al ${fecha(r.fecha_nueva)}. El monitor lo revisará.`); refrescar();
  });
  $("#btn-recorrido-demo").addEventListener("click", async (ev) => {
    ev.target.disabled = true;
    $("#resultado-recorrido").innerHTML = `<div class="res-rec">Analizando el recorrido de ejemplo (BODEGA y BLOQUE-B-LOSA)…</div>`;
    try { mostrarRecorrido(await post("/api/demo/recorrido")); } catch (e) { toast(e.message); }
    ev.target.disabled = false; refrescar();
  });
  $("#btn-reset").addEventListener("click", async () => {
    if (!confirm("¿Reiniciar todos los datos de la demo?")) return;
    await post("/api/demo/reset"); $("#chat").innerHTML = '<div class="msg sistema">Demo reiniciada.</div>'; $("#resultado-recorrido").innerHTML = ""; refrescar();
  });
  $("#btn-auditoria").addEventListener("click", async () => {
    const r = await api("/api/auditoria");
    $("#auditoria").innerHTML = r.integra ? `<span class="ok">✓ Registro íntegro</span>: ${r.eventos} eventos encadenados, ninguno alterado.`
      : `<span class="mal">✕ Registro alterado</span> en el evento ${r.evento_alterado}.`;
  });
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-dec]");
    if (b) { b.disabled = true; try { const r = await post(`/api/decisiones/${b.dataset.dec}`, { accion: b.dataset.acc, usuario: usuarioActual });
      toast(r.estado === "aprobada" ? "✓ Aprobado y ejecutado" : "Rechazado"); } catch (e) { toast(e.message); } refrescar(); }
    const c = ev.target.closest("[data-cerrar]");
    if (c) { ev.preventDefault(); await post(`/api/alertas/${c.dataset.cerrar}/resolver`); refrescar(); }
  });
  $$("#pestanas button").forEach((b) => b.addEventListener("click", () => {
    $$("#pestanas button").forEach((x) => x.classList.remove("activa")); b.classList.add("activa"); cargarTabla(b.dataset.t);
  }));
  $$(".nav-movil button").forEach((b) => b.addEventListener("click", () => {
    $$(".nav-movil button").forEach((x) => x.classList.remove("activo")); b.classList.add("activo");
    $$(".panel").forEach((p) => p.classList.toggle("activo", p.id === b.dataset.p));
  }));
  api("/api/zonas").then((zs) => { $("#zona-video").innerHTML = `<option value="">según carteles QR</option>` +
    zs.map((z) => `<option value="${esc(z)}">${esc(z)}</option>`).join(""); }).catch(() => {});
  $("#video").addEventListener("change", () => { $("#nombre-video").textContent = $("#video").files[0]?.name || "ningún archivo"; });
  $("#form-video").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = $("#video").files[0]; if (!f) { toast("Elige un video primero"); return; }
    $("#resultado-recorrido").innerHTML = `<div class="res-rec">Analizando el recorrido… (puede tardar un poco)</div>`;
    const fd = new FormData(); fd.append("video", f); fd.append("zona", $("#zona-video").value);
    const r = await (await fetch("/api/recorrido", { method: "POST", body: fd })).json();
    if(r.en_vision){alert("Video recibido. Abre FAENA Vision en el Mac, actualiza la lista y autoriza el análisis en AWS.");return}
    mostrarRecorrido(r); refrescar();
  });
  refrescar();
  setInterval(refrescar, 5000);
}
init();
