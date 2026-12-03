// Página del brazo EMG: recibe datos del servidor (Server-Sent Events en /stream),
// dibuja las señales, la simulación 3D y la página de entrenamiento.
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const COLORES = ["#ffd84d", "#ff8a3d", "#c9f27a", "#8fd3ff", "#f6a6c9", "#c59cff", "#ff6b5e", "#7be38f"];
const FS = 1000;

let INFO = null;        // datos fijos del servidor (/api/info)
let EST = null;         // último estado
let ver = "filt";       // gráfica filtrada o cruda
let modeloSel = "lda";
let canalEsp = 0;

// ------------------------------------------------------------------ utilidades
async function api(obj) {
  try {
    const r = await fetch("/api", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(obj) });
    const d = await r.json();
    if (!d.ok) aviso(d.error || "Error");
    return d;
  } catch (e) { aviso("Sin conexión con el servidor"); return { ok: false }; }
}
let tAviso;
function aviso(t) {
  const el = $("#toast"); el.textContent = t; el.hidden = false;
  clearTimeout(tAviso); tAviso = setTimeout(() => (el.hidden = true), 3500);
}
function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function ajustarCanvas(c) {
  const dpr = window.devicePixelRatio || 1;
  const w = c.clientWidth, h = c.clientHeight;
  if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
  const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
  return [g, w, h];
}

// ------------------------------------------------------------------ navegación
const TITULOS = { monitor: "Monitor EMG", entrenar: "Entrenar clasificador", filtro: "Filtro de interferencia", sistema: "Conexiones" };
function irA(v) {
  $$(".nav").forEach((b) => b.classList.toggle("activo", b.dataset.vista === v));
  $$(".vista").forEach((s) => s.classList.toggle("activa", s.id === "vista-" + v));
  $("#titulo").textContent = TITULOS[v];
  try { localStorage.setItem("vista", v); } catch (e) {}
  setTimeout(redimensionar3D, 0);
}
$$(".nav").forEach((b) => b.addEventListener("click", () => irA(b.dataset.vista)));
$$("[data-ir]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); irA(a.dataset.ir); }));

function segmento(sel, cb) {
  $$(sel + " button").forEach((b) => b.addEventListener("click", () => {
    $$(sel + " button").forEach((x) => x.classList.toggle("sel", x === b)); cb(b.dataset.v);
  }));
}
segmento("#segVer", (v) => (ver = v));
segmento("#segModo", (v) => api({ accion: "modo", valor: v }));
segmento("#segModelo", (v) => { modeloSel = v; explicarModelo(); });
segmento("#segCanalEsp", (v) => (canalEsp = +v));

const EXPL = {
  lda: "Calcula 5 medidas por canal en cada ventana de 200 ms (MAV, RMS, longitud de onda, cruces por cero y cambios de pendiente) y aprende el «promedio» de cada movimiento. Entrena al instante y funciona bien con pocos ejemplos: es la mejor opción con solo 2 sensores.",
  cnn: "Red neuronal convolucional pequeña (2 capas, ~900 parámetros) que recibe la señal filtrada directamente y aprende sola qué patrones distinguen cada movimiento. Necesita más ejemplos y tarda más en entrenar; sirve para comparar con el LDA.",
};
function explicarModelo() { $("#explModelo").textContent = EXPL[modeloSel]; }
explicarModelo();

// ------------------------------------------------------------------ gráficas de señal
const VENT = 3000;                         // 3 s en pantalla
const buf = { crudo: [new Float32Array(VENT), new Float32Array(VENT)], filt: [new Float32Array(VENT), new Float32Array(VENT)], env: [new Float32Array(VENT), new Float32Array(VENT)] };
const pendiente = [];                      // muestras que llegaron y aún no se dibujan
const NESP = 1024;
const espBuf = { crudo: [new Float32Array(NESP), new Float32Array(NESP)], filt: [new Float32Array(NESP), new Float32Array(NESP)] };
let escala = [50, 50];

function recibirSenal(m) {
  const n = m.crudo[0].length;
  for (let i = 0; i < n; i++) {
    pendiente.push([m.crudo[0][i], m.crudo[1][i], m.filt[0][i], m.filt[1][i], m.env[0][(i / 10) | 0], m.env[1][(i / 10) | 0]]);
  }
  if (pendiente.length > 2000) pendiente.splice(0, pendiente.length - 600);
  $("#rms1").textContent = m.rms[0].toFixed(1) + " mV RMS";
  $("#rms2").textContent = m.rms[1].toFixed(1) + " mV RMS";
  mostrarPrediccion(m.pred);
}

function avanzar(k) {
  for (const t of ["crudo", "filt", "env"]) for (let c = 0; c < 2; c++) buf[t][c].copyWithin(0, k);
  for (const t of ["crudo", "filt"]) for (let c = 0; c < 2; c++) espBuf[t][c].copyWithin(0, k);
  const tom = pendiente.splice(0, k);
  for (let j = 0; j < k; j++) {
    const s = tom[j], i = VENT - k + j, ie = NESP - k + j;
    buf.crudo[0][i] = s[0]; buf.crudo[1][i] = s[1]; buf.filt[0][i] = s[2]; buf.filt[1][i] = s[3];
    buf.env[0][i] = s[4]; buf.env[1][i] = s[5];
    if (ie >= 0) { espBuf.crudo[0][ie] = s[0]; espBuf.crudo[1][ie] = s[1]; espBuf.filt[0][ie] = s[2]; espBuf.filt[1][ie] = s[3]; }
  }
}

function dibujarSenal(c, ch) {
  const [g, w, h] = ajustarCanvas(c);
  g.clearRect(0, 0, w, h);
  const x = buf[ver][ch], e = buf.env[ch];
  // en la cruda se quita el nivel DC solo para poder dibujarla centrada
  let media = 0;
  if (ver === "crudo") { for (let i = 0; i < VENT; i++) media += x[i]; media /= VENT; }
  let max = 1;
  for (let i = 0; i < VENT; i += 3) max = Math.max(max, Math.abs(x[i] - media));
  escala[ch] = escala[ch] * 0.95 + Math.max(max * 1.1, 5) * 0.05;
  const cy = h / 2, k = (h / 2 - 6) / escala[ch];
  // rejilla
  g.strokeStyle = "rgba(255,255,255,.07)"; g.lineWidth = 1;
  for (let i = 1; i < 6; i++) { g.beginPath(); g.moveTo((w * i) / 6, 0); g.lineTo((w * i) / 6, h); g.stroke(); }
  g.beginPath(); g.moveTo(0, cy); g.lineTo(w, cy); g.stroke();
  // señal (mínimo y máximo por columna de píxeles)
  const col = COLORES[ch];
  g.strokeStyle = col; g.globalAlpha = 0.9; g.lineWidth = 1.2; g.beginPath();
  const porPx = VENT / w;
  for (let px = 0; px < w; px++) {
    const i0 = Math.floor(px * porPx), i1 = Math.floor((px + 1) * porPx);
    let mn = Infinity, mx = -Infinity;
    for (let i = i0; i < i1; i++) { const v = x[i] - media; if (v < mn) mn = v; if (v > mx) mx = v; }
    g.moveTo(px + 0.5, cy - mx * k); g.lineTo(px + 0.5, cy - mn * k + 0.5);
  }
  g.stroke(); g.globalAlpha = 1;
  // envolvente RMS (en espejo, blanca)
  if (ver === "filt") {
    g.strokeStyle = "rgba(255,255,255,.85)"; g.lineWidth = 2; g.lineJoin = "round";
    for (const sg of [1, -1]) {
      g.beginPath();
      for (let px = 0; px < w; px += 2) { const v = e[Math.floor(px * porPx)] * 1.41; const y = cy - sg * v * k; px ? g.lineTo(px, y) : g.moveTo(px, y); }
      g.stroke();
    }
    const um = EST && EST.umbral && EST.umbral[ch];
    if (um && EST.modo === "umbrales") {
      g.setLineDash([6, 6]); g.strokeStyle = "rgba(255,107,94,.9)"; g.lineWidth = 1.2;
      g.beginPath(); g.moveTo(0, cy - um * 1.41 * k); g.lineTo(w, cy - um * 1.41 * k); g.stroke(); g.setLineDash([]);
    }
  }
  g.fillStyle = "rgba(255,255,255,.4)"; g.font = "11px Sora, Segoe UI, sans-serif";
  g.fillText("±" + escala[ch].toFixed(0) + " mV", 6, 14);
  g.fillText("3 s", w - 24, h - 6);
}

// ------------------------------------------------------------------ espectro y filtro
function fft(re, im) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1; for (; j & bit; bit >>= 1) j ^= bit; j ^= bit;
    if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = (-2 * Math.PI) / len, wr = Math.cos(ang), wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let j = 0; j < len / 2; j++) {
        const a = i + j, b = a + len / 2;
        const tr = re[b] * cr - im[b] * ci, ti = re[b] * ci + im[b] * cr;
        re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
        const t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t;
      }
    }
  }
}
function espectroDb(x) {
  const n = x.length, re = new Float64Array(n), im = new Float64Array(n);
  let m = 0; for (let i = 0; i < n; i++) m += x[i]; m /= n;
  for (let i = 0; i < n; i++) re[i] = (x[i] - m) * (0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (n - 1)));
  fft(re, im);
  const out = new Float64Array(n / 2);
  for (let i = 0; i < n / 2; i++) out[i] = 10 * Math.log10((re[i] ** 2 + im[i] ** 2) / n + 1e-6);
  return out;
}
function ejesFrecuencia(g, w, h, ymin, ymax, ytxt) {
  g.strokeStyle = "rgba(255,255,255,.07)"; g.fillStyle = "rgba(255,255,255,.4)"; g.font = "11px Sora, Segoe UI, sans-serif";
  for (let f = 0; f <= 500; f += 100) { const x = 34 + ((w - 44) * f) / 500; g.beginPath(); g.moveTo(x, 6); g.lineTo(x, h - 22); g.stroke(); g.fillText(f + " Hz", x - 14, h - 6); }
  for (let v = Math.ceil(ymin / 20) * 20; v <= ymax; v += 20) { const y = 6 + ((h - 28) * (ymax - v)) / (ymax - ymin); g.beginPath(); g.moveTo(34, y); g.lineTo(w - 10, y); g.stroke(); g.fillText(v.toFixed(0), 2, y + 4); }
  g.fillText(ytxt, 38, 16);
}
function curva(g, w, h, xs, ys, ymin, ymax, color, ancho) {
  g.strokeStyle = color; g.lineWidth = ancho; g.lineJoin = "round"; g.beginPath();
  for (let i = 0; i < ys.length; i++) {
    const x = 34 + ((w - 44) * xs[i]) / 500, y = 6 + ((h - 28) * (ymax - Math.max(ymin, Math.min(ymax, ys[i])))) / (ymax - ymin);
    i ? g.lineTo(x, y) : g.moveTo(x, y);
  }
  g.stroke();
}
let tEsp = 0, espProm = null;
function dibujarEspectro() {
  const c = $("#grafEspectro"); if (!c.offsetParent) return;
  const [g, w, h] = ajustarCanvas(c); g.clearRect(0, 0, w, h);
  // promedio exponencial de los espectros: se ve más estable (parecido al método de Welch)
  const a0 = espectroDb(espBuf.crudo[canalEsp]), b0 = espectroDb(espBuf.filt[canalEsp]);
  if (!espProm || espProm.canal !== canalEsp) espProm = { canal: canalEsp, a: a0, b: b0 };
  for (let i = 0; i < a0.length; i++) { espProm.a[i] = 0.75 * espProm.a[i] + 0.25 * a0[i]; espProm.b[i] = 0.75 * espProm.b[i] + 0.25 * b0[i]; }
  const a = espProm.a, b = espProm.b;
  const xs = Array.from(a, (_, i) => (i * FS) / NESP);
  let mx = -1e9; for (const v of a) mx = Math.max(mx, v);
  const ymax = Math.ceil(mx / 20) * 20 + 5, ymin = ymax - 85;
  ejesFrecuencia(g, w, h, ymin, ymax, "dB");
  curva(g, w, h, xs, a, ymin, ymax, "rgba(255,255,255,.45)", 1.2);
  curva(g, w, h, xs, b, ymin, ymax, COLORES[0], 1.6);
}
function dibujarFiltro() {
  const c = $("#grafFiltro"); if (!c.offsetParent || !INFO) return;
  const [g, w, h] = ajustarCanvas(c); g.clearRect(0, 0, w, h);
  const ymin = -60, ymax = 5;
  // banda de paso sombreada
  const xa = 34 + ((w - 44) * INFO.filtro.banda[0]) / 500, xb = 34 + ((w - 44) * INFO.filtro.banda[1]) / 500;
  g.fillStyle = "rgba(255,216,77,.07)"; g.fillRect(xa, 6, xb - xa, h - 28);
  ejesFrecuencia(g, w, h, ymin, ymax, "dB");
  curva(g, w, h, INFO.filtro.f, INFO.filtro.db, ymin, ymax, COLORES[1], 2);
  g.fillStyle = "rgba(255,255,255,.7)";
  for (const f of INFO.filtro.notch) { const x = 34 + ((w - 44) * f) / 500; g.fillText(f + " Hz", x + 4, h - 34); }
}

// ------------------------------------------------------------------ predicción
function barrasHTML(probs, gana) {
  if (!EST) return "";
  return EST.clases.map((c, i) => {
    const p = probs ? probs[i] || 0 : 0;
    return `<div class="barra ${i === gana ? "gana" : ""}"><span class="nombre">${esc(c.nombre)}</span>
      <div class="riel"><div style="width:${(p * 100).toFixed(0)}%;background:${COLORES[i % COLORES.length]}"></div></div>
      <span class="pct">${(p * 100).toFixed(0)}%</span></div>`;
  }).join("");
}
let ultPred = null;
function mostrarPrediccion(pred) {
  ultPred = pred;
  if (!EST) return;
  let nombre = "Sin modelo", conf = "—";
  if (pred) {
    nombre = pred.clase === null ? "No seguro" : (EST.clases[pred.clase] || {}).nombre || "—";
    conf = (pred.conf * 100).toFixed(0) + "% seguro";
  }
  $("#claseGrande").textContent = nombre;
  $("#claseVivo").textContent = nombre;
  $("#confianza").textContent = conf; $("#confianza2").textContent = conf;
  const html = barrasHTML(pred && pred.probs, pred && pred.clase);
  $("#barrasMonitor").innerHTML = html; $("#barrasVivo").innerHTML = html;
}

// ------------------------------------------------------------------ estado general
function actualizarEstado(e) {
  const antes = EST; EST = e;
  const s = e.sensor;
  $("#chipSensor").classList.toggle("ok", s.conectado); $("#chipBrazo").classList.toggle("ok", e.brazo_conectado);
  $("#puntoSensor").classList.toggle("ok", s.conectado); $("#puntoBrazo").classList.toggle("ok", e.brazo_conectado);
  $("#chipSensor").lastChild.textContent = s.conectado ? `Sensores · ${s.fs || "—"} Hz` : "Sensores desconectados";
  $("#chipBrazo").lastChild.textContent = e.brazo_conectado ? "Brazo conectado" : "Brazo simulado";
  $("#chipSim").hidden = !e.simulado;
  $$("#segModo button").forEach((b) => b.classList.toggle("sel", b.dataset.v === e.modo));
  $$(".panel-modo").forEach((p) => p.classList.toggle("activo", p.dataset.modo === e.modo));
  $("#txtUmbral").textContent = e.calibrando ? "Calibrando… mantén el brazo relajado" :
    e.umbral[0] ? `Umbral: ${e.umbral[0].toFixed(1)} mV y ${e.umbral[1].toFixed(1)} mV RMS` : "Sin calibrar";
  $("#btnCsv").classList.toggle("on", e.csv); $("#btnCsv").textContent = e.csv ? "■ Detener CSV" : "● Grabar CSV";
  $("#log").innerHTML = e.log.map((l) => `<li><time>${l.hora}</time><span>${esc(l.texto)}</span></li>`).join("");

  // conexiones
  $("#estSensor").textContent = s.conectado ? "Conectado" : "Esperando…";
  $("#datosSensor").innerHTML = [["IP", s.ip || "—"], ["Tramas recibidas", s.tramas], ["Tramas perdidas", s.perdidas],
    ["Frecuencia medida", (s.fs || 0) + " Hz"], ["Recuantización", s.rq ? "RQ 6 bits (RQ⁻¹ en el servidor)" : "12 bits sin RQ"],
    ["Muestras saturadas", s.saturadas]].map(([a, b]) => `<span>${a}</span><span>${esc(b)}</span>`).join("");
  $("#estBrazo").textContent = e.brazo_conectado ? "Conectado" : "Simulado";

  // entrenamiento
  // usuario actual y lista de usuarios
  $("#chipUsuario span").textContent = e.usuario;
  const firmaU = JSON.stringify([e.usuario, e.usuarios]);
  if (!antes || firmaU !== JSON.stringify([antes.usuario, antes.usuarios])) {
    $("#selUsuario").innerHTML = e.usuarios.map((u) => `<option ${u === e.usuario ? "selected" : ""}>${esc(u)}</option>`).join("");
  }
  $("#txtGuardado").textContent = "Se guarda en " + e.carpeta_datos.replace(/\\/g, "/");
  const firma = JSON.stringify([e.usuario, e.clases, e.grabando && e.grabando.clase]);
  if (!antes || firma !== JSON.stringify([antes.clases, antes.grabando && antes.grabando.clase])) dibujarClases();
  $("#nGrabs").textContent = e.grabaciones.length;
  $("#listaGrabs").innerHTML = e.grabaciones.slice().reverse().map((g) =>
    `<li><i class="c1" style="background:${COLORES[g.clase % COLORES.length]};width:8px;height:8px;border-radius:50%"></i>${esc((e.clases[g.clase] || {}).nombre)}
     <span>${g.segundos} s · ${g.hora}</span><button data-borrar-grab="${g.id}" title="Borrar">✕</button></li>`).join("") || "<li><span>Todavía no hay grabaciones</span></li>";
  const m = e.modelo;
  $("#txtModelo").textContent = m ? `${m.tipo.toUpperCase()} · ${m.fecha}` : "Sin modelo";
  if (m) mostrarResultado(m); else $("#resultado").hidden = true;
  const ent = e.entrenando;
  $("#btnEntrenar").disabled = !!ent;
  $("#btnEntrenar").textContent = ent ? "Entrenando…" : "Entrenar modelo";
  if (!ent) $("#progEntreno").hidden = true;
  $("#simMovs").hidden = !e.simulado;
  if (e.simulado && INFO) {
    $("#chipsSim").innerHTML = INFO.sim_movs.map((n, i) => `<button class="btn chico vidrio-btn ${i === e.sim_mov ? "on" : ""}" data-sim="${i}">${esc(n)}</button>`).join("");
  }
  if (e.grabando) $("#modalProg").style.width = (e.grabando.progreso * 100).toFixed(0) + "%";
  if (!e.grabando && grabandoUI === "grabando") cerrarModal("¡Guardado!");
  mostrarPrediccion(ultPred);
}

function sparkSVG(i) {
  const pts = Array.from({ length: 12 }, (_, k) => `${(k * 40) / 11},${11 + Math.sin(k * 1.3 + i * 2) * (4 + (i % 3) * 2)}`).join(" ");
  return `<svg viewBox="0 0 40 22"><polyline points="${pts}" stroke="${COLORES[i % COLORES.length]}"/></svg>`;
}
function dibujarClases() {
  const acc = INFO ? INFO.acciones : { quieto: "Quieto" };
  $("#listaClases").innerHTML = EST.clases.map((c, i) => `
    <div class="fila-clase">
      <div class="nom"><div class="mini">${sparkSVG(i)}</div><input value="${esc(c.nombre)}" data-nombre="${i}" maxlength="40"></div>
      <div class="cant ${c.n ? "" : "cero"}">${c.n} · ${c.segundos} s</div>
      <select data-accion="${i}">${Object.entries(acc).map(([k, v]) => `<option value="${k}" ${k === c.accion ? "selected" : ""}>${v}</option>`).join("")}</select>
      <div class="acciones"><button class="btn chico blanco" data-grabar="${i}">● Grabar</button>
        <button class="borrar" data-borrar-clase="${i}" title="Borrar movimiento">✕</button></div>
      ${c.ayuda ? `<p class="ayuda">${esc(c.ayuda)}</p>` : ""}
    </div>`).join("");
}
function mostrarResultado(m) {
  $("#resultado").hidden = false;
  $("#exactitud").textContent = m.exactitud === null ? "—" : (m.exactitud * 100).toFixed(1) + "%";
  $("#miniDatos").innerHTML = `<span>Modelo <b>${m.tipo.toUpperCase()}</b></span><span>Ventanas: <b>${m.n_entrenamiento}</b> entren. / <b>${m.n_prueba}</b> prueba</span>
    <span>Entrenó en <b>${m.t_entrenamiento_s} s</b></span><span>Predice en <b>${m.t_prediccion_ms} ms</b></span>`;
  const K = m.confusion.length, cab = m.clases || [];
  let html = `<div></div>` + cab.slice(0, K).map((n) => `<div class="cab" title="${esc(n)}">${esc(n.slice(0, 6))}</div>`).join("");
  m.confusion.forEach((fila, r) => {
    const tot = fila.reduce((a, b) => a + b, 0) || 1;
    html += `<div class="cab" title="${esc(cab[r] || "")}">${esc((cab[r] || "").slice(0, 10))}</div>`;
    html += fila.map((v, c) => { const p = v / tot; const col = r === c ? `rgba(201,242,122,${0.12 + p * 0.6})` : `rgba(255,107,94,${p * 0.8})`; return `<div style="background:${col}">${v}</div>`; }).join("");
  });
  const conf = $("#confusion");
  conf.style.gridTemplateColumns = `70px repeat(${K}, 1fr)`; conf.innerHTML = html;
}

// ------------------------------------------------------------------ eventos de la página
document.addEventListener("change", (ev) => {
  const t = ev.target;
  if (t.dataset.accion !== undefined) api({ accion: "editar_clase", clase: +t.dataset.accion, accion: t.value });
  if (t.dataset.nombre !== undefined) api({ accion: "editar_clase", clase: +t.dataset.nombre, nombre: t.value.trim() || "Clase" });
});
document.addEventListener("click", (ev) => {
  const t = ev.target.closest("button"); if (!t) return;
  if (t.dataset.grabar !== undefined) iniciarGrabacion(+t.dataset.grabar);
  if (t.dataset.borrarClase !== undefined && confirmar2(t)) api({ accion: "borrar_clase", clase: +t.dataset.borrarClase });
  if (t.dataset.borrarGrab !== undefined) api({ accion: "borrar_grabacion", id: +t.dataset.borrarGrab });
  if (t.dataset.sim !== undefined) api({ accion: "sim_mov", valor: +t.dataset.sim });
  if (t.dataset.pose !== undefined) api({ accion: "pose", valor: t.dataset.pose });
});
// borrar un movimiento pide un segundo clic (no se usan diálogos del navegador)
function confirmar2(b) {
  if (b.dataset.armado) return true;
  b.dataset.armado = "1"; b.textContent = "¿Borrar?"; b.style.color = "var(--mal)";
  setTimeout(() => { delete b.dataset.armado; b.textContent = "✕"; b.style.color = ""; }, 2500);
  return false;
}
$("#formClase").addEventListener("submit", (e) => {
  e.preventDefault(); const n = $("#nombreClase").value.trim(); if (!n) return;
  api({ accion: "nueva_clase", nombre: n, accion: "quieto" }); $("#nombreClase").value = "";
});
// usuarios
$("#chipUsuario").addEventListener("click", () => irA("entrenar"));
$("#selUsuario").addEventListener("change", (e) => api({ accion: "elegir_usuario", nombre: e.target.value }));
$("#formUsuario").addEventListener("submit", (e) => {
  e.preventDefault(); const n = $("#nombreUsuario").value.trim(); if (!n) return;
  api({ accion: "nuevo_usuario", nombre: n }); $("#nombreUsuario").value = "";
});
$("#btnBorrarUsuario").addEventListener("click", (e) => {
  const b = e.currentTarget;
  if (!EST || EST.usuarios.length < 2) { aviso("Es el único usuario: crea otro antes de borrar este"); return; }
  if (!b.dataset.armado) {            // segundo clic para confirmar (sin diálogos del navegador)
    b.dataset.armado = "1"; b.classList.add("armado"); b.textContent = "¿Borrar " + EST.usuario + "?";
    setTimeout(() => { delete b.dataset.armado; b.classList.remove("armado"); b.textContent = "Borrar…"; }, 3000);
    return;
  }
  api({ accion: "borrar_usuario", nombre: EST.usuario });
});
$("#btnEntrenar").addEventListener("click", async () => {
  const r = await api({ accion: "entrenar", modelo: modeloSel });
  if (r.ok) { $("#progEntreno").hidden = false; $("#progEntreno div").style.width = "3%"; }
});
$("#btnCalibrar").addEventListener("click", () => api({ accion: "calibrar" }));
$("#btnCsv").addEventListener("click", () => api({ accion: "csv", valor: !(EST && EST.csv) }));
$("#btnInicio").addEventListener("click", () => api({ accion: "pose", valor: "inicio" }));
$("#btnHome").addEventListener("click", () => api({ accion: "home" }));
$$("[data-mov]").forEach((b) => {
  const parar = () => { b.classList.remove("on"); api({ accion: "mover", valor: "quieto" }); };
  b.addEventListener("pointerdown", (e) => { e.preventDefault(); b.classList.add("on"); b.setPointerCapture(e.pointerId); api({ accion: "mover", valor: b.dataset.mov }); });
  b.addEventListener("pointerup", parar); b.addEventListener("pointercancel", parar);
});

// grabación con cuenta regresiva
let grabandoUI = null, tCuenta;
function iniciarGrabacion(k) {
  if (!EST || !EST.sensor.conectado) { aviso("No llegan datos del sensor"); return; }
  grabandoUI = "cuenta";
  $("#modal").hidden = false; $("#modalClase").textContent = EST.clases[k].nombre;
  $("#modalAyuda").textContent = EST.clases[k].ayuda || "";
  $("#modalEti").textContent = "Prepárate para grabar"; $("#modalProg").style.width = "0%";
  const cu = $("#modalCuenta"); cu.classList.remove("ya");
  let n = 3; cu.textContent = n;
  clearInterval(tCuenta);
  tCuenta = setInterval(async () => {
    n--;
    if (n > 0) { cu.textContent = n; return; }
    clearInterval(tCuenta);
    cu.textContent = "¡Ahora! Mantén el movimiento"; cu.classList.add("ya");
    $("#modalEti").textContent = "Grabando…";
    const r = await api({ accion: "grabar_clase", clase: k, segundos: +$("#selDuracion").value });
    if (r.ok) grabandoUI = "grabando"; else cerrarModal();
  }, 1000);
}
function cerrarModal(txt) {
  clearInterval(tCuenta);
  if (txt) { $("#modalCuenta").textContent = txt; $("#modalProg").style.width = "100%"; setTimeout(() => ($("#modal").hidden = true), 700); }
  else $("#modal").hidden = true;
  grabandoUI = null;
}
$("#modalCancelar").addEventListener("click", () => { if (grabandoUI === "grabando") api({ accion: "cancelar_grabacion" }); cerrarModal(); });

// ------------------------------------------------------------------ simulación 3D (three.js)
// Brazo tipo robot humanoide que cuelga de un soporte de hombro:
//   base   -> giro del hombro (eje vertical)
//   hombro -> elevación del brazo hacia adelante (0° = colgando, 90° = horizontal)
//   codo   -> flexión del codo (0° = estirado)
//   pinza  -> mano (0° = abierta, 60° = cerrada)
let render3D, escena, camara, controles, arm = {}, angVis = [0, 0, 0, 0], angObj = [0, 0, 0, 0];
const ALTURA_HOMBRO = 1.1;
function crear3D() {
  const cont = $("#escena3d");
  if (!window.THREE) { cont.innerHTML = '<p class="nota" style="padding:120px 30px">No se pudo cargar three.js (web/lib/three.min.js).</p>'; return; }
  render3D = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  render3D.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  render3D.outputEncoding = THREE.sRGBEncoding;
  render3D.shadowMap.enabled = true; render3D.shadowMap.type = THREE.PCFSoftShadowMap;
  cont.appendChild(render3D.domElement);
  escena = new THREE.Scene();
  camara = new THREE.PerspectiveCamera(36, 1, 0.01, 20);
  camara.position.set(0.75, 0.9, 3.0);
  controles = new THREE.OrbitControls(camara, render3D.domElement);
  controles.target.set(-0.12, 0.66, 0); controles.enableDamping = true; controles.enablePan = false;
  controles.minDistance = 0.9; controles.maxDistance = 3.5; controles.maxPolarAngle = Math.PI * 0.52;

  escena.add(new THREE.HemisphereLight(0xffe2c8, 0x1a1214, 0.8));
  const sol = new THREE.DirectionalLight(0xffb27a, 1.3); sol.position.set(1.6, 2.6, 1.6); sol.castShadow = true;
  sol.shadow.mapSize.set(1024, 1024); Object.assign(sol.shadow.camera, { left: -1.2, right: 1.2, top: 1.6, bottom: -0.4 }); escena.add(sol);
  const borde = new THREE.DirectionalLight(0xb9a0ff, 0.7); borde.position.set(-1.6, 1.2, -1.2); escena.add(borde);

  // piso con anillos
  const piso = new THREE.Mesh(new THREE.CircleGeometry(1.3, 64), new THREE.ShadowMaterial({ opacity: 0.35 }));
  piso.rotation.x = -Math.PI / 2; piso.receiveShadow = true; escena.add(piso);
  for (const r of [0.35, 0.6, 0.85, 1.1]) {
    const anillo = new THREE.Mesh(new THREE.RingGeometry(r, r + 0.003, 96), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.12, side: THREE.DoubleSide }));
    anillo.rotation.x = -Math.PI / 2; anillo.position.y = 0.001; escena.add(anillo);
  }

  const M = (color, metal, rug) => new THREE.MeshStandardMaterial({ color, metalness: metal, roughness: rug });
  const carcasa = M(0x2b2829, 0.45, 0.38), oscuro = M(0x161415, 0.5, 0.45), metal = M(0xc9ccd1, 0.9, 0.25);
  const naranja = M(0xff7a1a, 0.15, 0.4), crema = M(0xe8dcc8, 0.2, 0.5);
  const sombra = (m) => { m.castShadow = true; m.receiveShadow = true; return m; };
  const malla = (geo, mat, padre, x = 0, y = 0, z = 0) => { const m = sombra(new THREE.Mesh(geo, mat)); m.position.set(x, y, z); padre.add(m); return m; };
  const eje = (r, l, mat, padre, y = 0) => { const m = malla(new THREE.CylinderGeometry(r, r, l, 32), mat, padre, 0, y, 0); m.rotation.x = Math.PI / 2; return m; };
  const perfil = (pts) => new THREE.LatheGeometry(pts.map(([r, y]) => new THREE.Vector2(r, y)), 40);

  // soporte fijo: placa de pared, brazo de montaje y motor del hombro
  malla(new THREE.BoxGeometry(0.24, 0.34, 0.025), oscuro, escena, 0, ALTURA_HOMBRO + 0.08, -0.24);
  malla(new THREE.BoxGeometry(0.07, 0.07, 0.2), carcasa, escena, 0, ALTURA_HOMBRO + 0.16, -0.13);
  malla(new THREE.CylinderGeometry(0.058, 0.058, 0.11, 32), crema, escena, 0, ALTURA_HOMBRO + 0.16, 0);
  malla(new THREE.CylinderGeometry(0.062, 0.062, 0.012, 32), naranja, escena, 0, ALTURA_HOMBRO + 0.1, 0);

  // giro del hombro (eje vertical)
  arm.base = new THREE.Group(); arm.base.position.y = ALTURA_HOMBRO; escena.add(arm.base);
  malla(new THREE.CylinderGeometry(0.03, 0.03, 0.1, 20), metal, arm.base, 0, 0.06, 0);
  malla(new THREE.SphereGeometry(0.085, 32, 24), carcasa, arm.base);             // "deltoides"
  eje(0.05, 0.2, oscuro, arm.base);                                              // eje de elevación
  for (const z of [-0.1, 0.1]) { const c = eje(0.052, 0.012, naranja, arm.base); c.position.z = z; }

  // brazo (hombro -> codo)
  arm.hombro = new THREE.Group(); arm.base.add(arm.hombro);
  malla(perfil([[0, 0.0], [0.05, -0.01], [0.066, -0.05], [0.07, -0.1], [0.066, -0.19], [0.055, -0.29], [0.047, -0.34], [0.034, -0.37], [0, -0.375]]), carcasa, arm.hombro);
  malla(new THREE.CylinderGeometry(0.0705, 0.069, 0.03, 40), naranja, arm.hombro, 0, -0.13, 0);
  malla(new THREE.BoxGeometry(0.02, 0.12, 0.06), oscuro, arm.hombro, 0.064, -0.2, 0);   // panel frontal

  // codo
  arm.codo = new THREE.Group(); arm.codo.position.y = -0.4; arm.hombro.add(arm.codo);
  eje(0.038, 0.13, metal, arm.codo);
  for (const z of [-0.055, 0.055]) { const c = eje(0.044, 0.02, oscuro, arm.codo); c.position.z = z; }
  malla(new THREE.SphereGeometry(0.042, 24, 16), oscuro, arm.codo);

  // antebrazo (codo -> muñeca)
  malla(perfil([[0, -0.01], [0.04, -0.02], [0.052, -0.06], [0.05, -0.13], [0.043, -0.24], [0.037, -0.3], [0.028, -0.32], [0, -0.322]]), carcasa, arm.codo);
  malla(new THREE.CylinderGeometry(0.0515, 0.05, 0.035, 40), naranja, arm.codo, 0, -0.1, 0);
  malla(new THREE.BoxGeometry(0.016, 0.1, 0.05), oscuro, arm.codo, 0.045, -0.19, 0);

  // muñeca y mano (la palma mira hacia +x, los dedos se cierran hacia +x)
  arm.muneca = new THREE.Group(); arm.muneca.position.y = -0.34; arm.codo.add(arm.muneca);
  malla(new THREE.CylinderGeometry(0.03, 0.032, 0.03, 24), metal, arm.muneca, 0, 0, 0);
  malla(new THREE.BoxGeometry(0.036, 0.1, 0.088), carcasa, arm.muneca, 0, -0.065, 0);
  malla(new THREE.BoxGeometry(0.006, 0.07, 0.07), oscuro, arm.muneca, 0.02, -0.06, 0);
  arm.dedos = [];
  const LARGOS = [[0.034, 0.024, 0.02], [0.038, 0.027, 0.021], [0.036, 0.025, 0.02], [0.03, 0.021, 0.017]];
  [-0.033, -0.011, 0.011, 0.033].forEach((z, f) => {
    let padre = new THREE.Group(); padre.position.set(0, -0.115, z); arm.muneca.add(padre);
    const falanges = [];
    LARGOS[f].forEach((L, k) => {
      malla(new THREE.SphereGeometry(0.0095, 12, 10), k ? carcasa : metal, padre);
      malla(new THREE.CylinderGeometry(0.0085, 0.009, L, 12), oscuro, padre, 0, -L / 2, 0);
      falanges.push(padre);
      if (k < 2) { const g = new THREE.Group(); g.position.y = -L; padre.add(g); padre = g; }
    });
    arm.dedos.push(falanges);
  });
  // pulgar: sale del costado de la palma y se cierra cruzando hacia los dedos
  const pul0 = new THREE.Group(); pul0.position.set(0.012, -0.04, 0.048); pul0.rotation.x = -0.7; arm.muneca.add(pul0);
  let p = pul0; arm.pulgar = [];
  [0.03, 0.025].forEach((L, k) => {
    malla(new THREE.SphereGeometry(0.01, 12, 10), k ? carcasa : metal, p);
    malla(new THREE.CylinderGeometry(0.0095, 0.01, L, 12), oscuro, p, 0, -L / 2, 0);
    arm.pulgar.push(p);
    if (!k) { const g = new THREE.Group(); g.position.y = -L; p.add(g); p = g; }
  });
  redimensionar3D();
  window.addEventListener("resize", redimensionar3D);
}
function redimensionar3D() {
  if (!render3D) return;
  const c = $("#escena3d"), w = c.clientWidth, h = c.clientHeight;
  if (!w || !h) return;
  render3D.setSize(w, h, false); camara.aspect = w / h; camara.updateProjectionMatrix();
}
function recibirBrazo(m) {
  angObj = m.real || m.sim;
  const nombres = ["#angBase", "#angHombro", "#angCodo", "#angPinza"];
  nombres.forEach((id, i) => ($(id).textContent = Math.round(angObj[i]) + "°"));
  $("#accionActual").textContent = INFO ? INFO.acciones[m.accion] || m.accion : m.accion;
  if (EST) {
    const lim = (v) => v.map((x) => x.toFixed(0) + "°").join(" / ");
    $("#datosBrazo").innerHTML = [["IP", EST.brazo_ip || "— (simulado en el servidor)"], ["Objetivo", lim(m.objetivo)],
      ["Posición real", m.real ? lim(m.real) : "—"], ["Acción", INFO ? INFO.acciones[m.accion] : m.accion]]
      .map(([a, b]) => `<span>${a}</span><span>${esc(b)}</span>`).join("");
  }
}
function animar3D(dt) {
  if (!render3D || !$("#vista-monitor").classList.contains("activa")) return;
  const r = Math.PI / 180;
  for (let i = 0; i < 4; i++) angVis[i] += (angObj[i] - angVis[i]) * Math.min(1, dt * 12);
  arm.base.rotation.y = angVis[0] * r;
  arm.hombro.rotation.z = angVis[1] * r;          // eleva el brazo hacia adelante (+x)
  arm.codo.rotation.z = angVis[2] * r;            // dobla el codo hacia adelante
  const c = Math.max(0, Math.min(1, angVis[3] / 60));   // 0 = mano abierta, 1 = cerrada
  arm.dedos.forEach((fal) => fal.forEach((g, k) => (g.rotation.z = c * [1.25, 1.45, 1.1][k])));
  arm.pulgar[0].rotation.z = c * 0.9; arm.pulgar[1].rotation.z = c * 0.8;
  controles.update();
  render3D.render(escena, camara);
}

// ------------------------------------------------------------------ bucle de dibujo
let tAnt = performance.now();
function cuadro(t) {
  const dt = Math.min(0.1, (t - tAnt) / 1000); tAnt = t;
  // reproduce las muestras al ritmo real (1000 por segundo); si se acumulan, acelera
  let k = Math.round(dt * FS * (pendiente.length > 450 ? 1.5 : pendiente.length < 150 ? 0.85 : 1));
  k = Math.min(k, pendiente.length);
  if (k > 0) avanzar(k);
  if ($("#vista-monitor").classList.contains("activa")) { dibujarSenal($("#graf1"), 0); dibujarSenal($("#graf2"), 1); }
  if (t - tEsp > 250) { tEsp = t; dibujarEspectro(); dibujarFiltro(); }
  animar3D(dt);
  requestAnimationFrame(cuadro);
}

// ------------------------------------------------------------------ inicio
async function iniciar() {
  try { INFO = await (await fetch("/api/info")).json(); } catch (e) { aviso("No se pudo leer /api/info"); }
  if (INFO) {
    $("#urls").innerHTML = INFO.ips.map((ip) => `<li><code>http://${ip}:${INFO.puerto}</code></li>`).join("") || "<li>Sin red detectada</li>";
  }
  crear3D();
  let v = "monitor"; try { v = localStorage.getItem("vista") || v; } catch (e) {}
  if (TITULOS[v]) irA(v);
  const es = new EventSource("/stream");
  es.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.tipo === "senal") recibirSenal(m);
    else if (m.tipo === "brazo") recibirBrazo(m);
    else if (m.tipo === "estado") actualizarEstado(m);
    else if (m.tipo === "entreno") {
      $("#progEntreno").hidden = false;
      $("#progEntreno div").style.width = ((m.epoca / m.epocas) * 100).toFixed(0) + "%";
      $("#btnEntrenar").textContent = m.epocas > 1 ? `Entrenando… época ${m.epoca}/${m.epocas}` : "Entrenando…";
    }
  };
  es.onerror = () => { $("#chipSensor").classList.remove("ok"); };
  requestAnimationFrame(cuadro);
}
iniciar();
