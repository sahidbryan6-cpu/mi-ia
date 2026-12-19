// Instrumentos de la interfaz: reloj, estado de Mi IA y lecturas reales de la PC (/api/telemetria).
// No toca la lógica del chat (app.js); solo observa y muestra.
const $ = (id) => document.getElementById(id);
const SVG = 'http://www.w3.org/2000/svg';
const mensajes = $('mensajes');
const reloj = $('hud-reloj');
const modo = $('hud-modo');
const detalle = $('hud-detalle');
const fecha = new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'long' });
const MEMORIA_RIESGO = 86; // % de RAM en uso a partir del cual esta laptop empieza a usar el disco y se traba
const SONDEO_MS = 3000;

/* ---------- Reloj ---------- */
function tic() {
  const ahora = new Date();
  reloj.dateTime = ahora.toISOString();
  const hora = document.createElement('b');
  hora.textContent = ahora.toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
  const dia = document.createElement('small');
  dia.textContent = fecha.format(ahora);
  reloj.replaceChildren(hora, dia);
}

/* ---------- Estado de Mi IA (observa el chat) ---------- */
let inicioTrabajo = 0;
let cronometro = 0;
function revisarActividad() {
  const ocupado = Boolean(mensajes.querySelector('.burbuja.escribiendo'));
  if (ocupado === document.body.classList.contains('procesando')) return;
  document.body.classList.toggle('procesando', ocupado);
  clearInterval(cronometro);
  if (ocupado) {
    inicioTrabajo = performance.now();
    modo.textContent = 'Trabajando';
    const pinta = () => { detalle.textContent = `Procesando tu instrucción, ${Math.round((performance.now() - inicioTrabajo) / 1000)} s`; };
    pinta();
    cronometro = setInterval(pinta, 1000);
  } else {
    modo.textContent = 'En espera';
    detalle.textContent = 'Lista para tu siguiente instrucción';
  }
}

/* ---------- Diales ---------- */
function crearDial(svg) {
  const fondo = document.createElementNS(SVG, 'circle');
  const valor = document.createElementNS(SVG, 'circle');
  for (const [c, clase] of [[fondo, 'dial-fondo'], [valor, 'dial-valor']]) {
    c.setAttribute('cx', 18); c.setAttribute('cy', 18); c.setAttribute('r', 14);
    c.setAttribute('pathLength', 100); c.setAttribute('class', clase);
    svg.append(c);
  }
  for (let i = 0; i < 12; i++) {
    const a = (i * 30 * Math.PI) / 180;
    const l = document.createElementNS(SVG, 'line');
    l.setAttribute('x1', (18 + 16.5 * Math.cos(a)).toFixed(2)); l.setAttribute('y1', (18 + 16.5 * Math.sin(a)).toFixed(2));
    l.setAttribute('x2', (18 + 17.8 * Math.cos(a)).toFixed(2)); l.setAttribute('y2', (18 + 17.8 * Math.sin(a)).toFixed(2));
    l.setAttribute('class', 'dial-marca');
    svg.append(l);
  }
  return valor;
}
const dialRam = crearDial($('i-ram').querySelector('svg'));
const dialCpu = crearDial($('i-cpu').querySelector('svg'));

function fijar(id, valor, texto, nivel = '') {
  const caja = $(id);
  caja.querySelector('b').textContent = valor;
  if (texto !== undefined) caja.querySelector('small').textContent = texto;
  caja.dataset.nivel = nivel;
}
function moverDial(circulo, pct) {
  circulo.setAttribute('stroke-dasharray', `${Math.max(0, Math.min(100, pct))} 100`);
}

/* ---------- Telemetría real ---------- */
async function leerTelemetria() {
  if (document.hidden) return;
  try {
    const t = await (await fetch('/api/telemetria', { cache: 'no-store' })).json();
    const nivelRam = t.ram_uso >= MEMORIA_RIESGO ? 'riesgo' : t.ram_uso >= 75 ? 'alto' : '';
    moverDial(dialRam, t.ram_uso);
    fijar('i-ram', `${t.ram_libre_gb} GB libres`, `Memoria, ${t.ram_uso} % en uso de ${t.ram_total_gb} GB`, nivelRam);
    moverDial(dialCpu, t.cpu);
    fijar('i-cpu', `${t.cpu} %`, 'Procesador', t.cpu >= 90 ? 'riesgo' : t.cpu >= 70 ? 'alto' : '');
    if (t.nube) fijar('i-modelo', t.nube.split('/').pop(), 'Piensa en GitHub Models, sin usar tu RAM', 'activo');
    else if (!t.ollama) fijar('i-modelo', 'Ollama apagado', 'Modelo en memoria', 'riesgo');
    else if (t.modelo) fijar('i-modelo', t.modelo.nombre, `En memoria, ocupa ${t.modelo.gb} GB`, 'activo');
    else fijar('i-modelo', 'Ninguno', 'Se carga al preguntar', '');
    const arco = $('nucleo-ram-arco');
    if (arco) {
      arco.setAttribute('stroke-dasharray', `${t.ram_uso} 100`);
      arco.classList.toggle('en-riesgo', t.ram_uso >= MEMORIA_RIESGO);
      $('nucleo-ram-valor').textContent = `${t.ram_uso} %`;
    }
    document.body.dataset.memoria = nivelRam;
  } catch {
    fijar('i-modelo', 'Sin conexión', 'Abre iniciar.bat', 'riesgo');
  }
}

/* ---------- Última respuesta ---------- */
window.addEventListener('mi-ia:respuesta', (e) => {
  const s = e.detail.segundos;
  fijar('i-latencia', s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`, 'Última respuesta',
    s > 120 ? 'alto' : '');
});

/* ---------- Graticula de fondo (anillos de distancia y rumbos, muy tenue) ---------- */
function dibujarGraticula() {
  const g = $('graticula');
  g.setAttribute('viewBox', '-600 -600 1200 1200');
  const partes = [];
  for (let r = 90; r <= 570; r += 80) partes.push(`<circle r="${r}" class="${r % 240 === 90 ? 'g-fuerte' : ''}"/>`);
  for (let a = 0; a < 360; a += 10) {
    const rad = (a * Math.PI) / 180, interior = a % 30 === 0 ? 90 : 410;
    partes.push(`<line x1="${(interior * Math.cos(rad)).toFixed(1)}" y1="${(interior * Math.sin(rad)).toFixed(1)}" x2="${(570 * Math.cos(rad)).toFixed(1)}" y2="${(570 * Math.sin(rad)).toFixed(1)}"/>`);
    if (a % 30 === 0) partes.push(`<text x="${(588 * Math.cos(rad - Math.PI / 2)).toFixed(1)}" y="${(588 * Math.sin(rad - Math.PI / 2)).toFixed(1)}">${String(a).padStart(3, '0')}</text>`);
  }
  g.innerHTML = partes.join(''); // marcado generado aquí mismo, sin datos externos
}

dibujarGraticula();
tic();
setInterval(tic, 1000);
new MutationObserver(revisarActividad).observe(mensajes, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
revisarActividad();
leerTelemetria();
setInterval(leerTelemetria, SONDEO_MS);
// El núcleo se vuelve a crear al cambiar de conversación: se actualiza en cuanto aparece.
new MutationObserver(() => { if ($('nucleo-ram-arco')?.getAttribute('stroke-dasharray') === '0 100') leerTelemetria(); })
  .observe(mensajes, { childList: true });
