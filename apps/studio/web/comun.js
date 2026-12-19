// Utilidades compartidas de FAENA Dataset Studio
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fecha = (iso) => iso ? new Date(iso).toLocaleString("es-CL", { dateStyle: "short", timeStyle: "short" }) : "";
const pct = (x, d = 1) => x == null ? "—" : (100 * x).toFixed(d) + " %";

async function api(url, opciones = {}) {
  const o = { ...opciones };
  if (o.json !== undefined) { o.body = JSON.stringify(o.json); o.headers = { "Content-Type": "application/json", ...(o.headers || {}) }; delete o.json; }
  const r = await fetch(url, o);
  const t = await r.text();
  let d; try { d = t ? JSON.parse(t) : null; } catch { d = t; }
  if (!r.ok) throw new Error((d && d.detail) ? (typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail)) : `Error ${r.status}`);
  return d;
}

function usuario() { return localStorage.getItem("fds_usuario") || ""; }
function pedirUsuario(forzar = false) {
  let u = usuario();
  if (!u || forzar) {
    u = (prompt("¿Quién trabaja? (nombre del responsable; queda registrado en cada cambio)", u) || "").trim();
    if (u) localStorage.setItem("fds_usuario", u);
  }
  pintarUsuario();
  return u;
}
function pintarUsuario() { const el = $("#usuario-actual"); if (el) el.textContent = usuario() || "sin responsable"; }

function cabecera(activo) {
  const paginas = [["/", "Imágenes"], ["/conteo", "Conteo y validación"], ["/evaluacion", "Evaluación"],
                   ["/catalogo", "Catálogo"], ["/calidad", "Calidad"], ["/exportar", "Exportar"], ["/docs", "API"]];
  document.body.insertAdjacentHTML("afterbegin", `<header>
    <span class="marca"><b>FAENA</b> Dataset Studio</span>
    <nav>${paginas.map(([u, t]) => `<a href="${u}" class="${u === activo ? "activo" : ""}">${t}</a>`).join("")}</nav>
    <span class="der muted" style="color:#cfd8e6">Responsable: <b id="usuario-actual"></b>
      <button class="btn sec" style="padding:3px 8px" onclick="pedirUsuario(true)">Cambiar</button></span></header>`);
  pintarUsuario();
}

// Color estable por clase
function colorClase(id) {
  let h = 0; for (const c of String(id)) h = (h * 31 + c.charCodeAt(0)) % 360;
  return `hsl(${h}, 85%, 55%)`;
}
