import { trabajarConModoPro, preguntarPermiso } from './modo-pro.js';
// Chat de Mi IA. Las conversaciones se guardan en este navegador (localStorage); los archivos, en tu PC.
const $ = (id) => document.getElementById(id);
const ui = {
  mensajes: $('mensajes'), lista: $('lista'), form: $('form'), entrada: $('entrada'), enviar: $('enviar'),
  estado: $('estado'), adjuntos: $('adjuntos'), archivo: $('archivo'), visor: $('visor'),
  visorTitulo: $('visor-titulo'), visorCuerpo: $('visor-cuerpo'), visorAcciones: $('visor-acciones'),
};
const CLAVE = 'mi-ia.chats';
const MAX_MB = 4096;
/* Núcleo: el arco exterior es un medidor real de la RAM en uso (hud.js lo mueve); la franja ámbar marca
   la zona en la que esta laptop empieza a congelarse. Los anillos interiores solo giran rápido mientras Mi IA trabaja. */
function nucleoSVG() {
  const C = 130, R = 104, INICIO = 135, BARRIDO = 270;
  const punto = (ang, r) => {
    const a = (ang * Math.PI) / 180;
    return [(C + r * Math.cos(a)).toFixed(2), (C + r * Math.sin(a)).toFixed(2)];
  };
  const arco = (r, desde, hasta) => {
    const [x1, y1] = punto(desde, r), [x2, y2] = punto(hasta, r);
    return `M${x1} ${y1} A${r} ${r} 0 ${hasta - desde > 180 ? 1 : 0} 1 ${x2} ${y2}`;
  };
  let marcas = '', cifras = '';
  for (const v of [0, 25, 50, 75, 100]) {
    const [tx, ty] = punto(INICIO + (BARRIDO * v) / 100, R + 25);
    cifras += `<text x="${tx}" y="${ty}" class="cifra">${v}</text>`;
  }
  for (let v = 0; v <= 100; v += 2) {
    const ang = INICIO + (BARRIDO * v) / 100, mayor = v % 10 === 0;
    const [x1, y1] = punto(ang, R + 6), [x2, y2] = punto(ang, R + (mayor ? 15 : 10));
    marcas += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="${mayor ? 'm-mayor' : 'm-menor'}${v >= 86 ? ' m-riesgo' : ''}"/>`;
  }
  let radios = '';
  for (let a = 0; a < 360; a += 30) {
    const [x1, y1] = punto(a, 60), [x2, y2] = punto(a, 66);
    radios += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>`;
  }
  return `<svg viewBox="0 0 260 260">
  <defs>
    <radialGradient id="nucleo-luz"><stop offset="0" stop-color="#ffffff"/><stop offset=".3" stop-color="#bfefff"/><stop offset=".62" stop-color="#63d6ff" stop-opacity=".45"/><stop offset="1" stop-color="#63d6ff" stop-opacity="0"/></radialGradient>
    <linearGradient id="nucleo-medidor" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#2f8fc0"/><stop offset="1" stop-color="#9fe6ff"/></linearGradient>
  </defs>
  <g class="arranque-1">
    <path d="${arco(R, INICIO, INICIO + BARRIDO)}" class="medidor-fondo"/>
    <path d="${arco(R, INICIO + BARRIDO * 0.86, INICIO + BARRIDO)}" class="medidor-riesgo"/>
    <path id="nucleo-ram-arco" d="${arco(R, INICIO, INICIO + BARRIDO)}" pathLength="100" class="medidor-valor" stroke-dasharray="0 100"/>
    <g class="escala">${marcas}</g>
    <g class="cifras">${cifras}</g>
  </g>
  <g class="arranque-2"><g class="anillo a1">
    <circle cx="${C}" cy="${C}" r="86" class="r-fino"/>
    <circle cx="${C}" cy="${C}" r="82" class="r-segmentos"/>
  </g></g>
  <g class="arranque-3"><g class="anillo a2">
    <circle cx="${C}" cy="${C}" r="72" class="r-puntos"/>
    <path d="${arco(72, 200, 250)}" class="r-trazo"/><path d="${arco(72, 20, 70)}" class="r-trazo"/>
  </g></g>
  <g class="arranque-4"><g class="anillo a3">
    <g class="radios">${radios}</g>
    <circle cx="${C}" cy="${C}" r="54" class="r-trabajo"/>
  </g></g>
  <g class="centro"><circle cx="${C}" cy="${C}" r="46" fill="url(#nucleo-luz)"/><circle cx="${C}" cy="${C}" r="15" class="c-nucleo"/></g>
  <text x="${C}" y="226" class="lectura" id="nucleo-ram-valor">—</text>
  <text x="${C}" y="242" class="lectura-pie">memoria en uso</text>
</svg>`;
}
const SUGERENCIAS = [
  ['Saber', '¿Quién pintó la Mona Lisa?'], ['Calcular', 'Resuelve x^2 - 5x + 6 = 0'],
  ['Imagen', 'Genera una imagen de montañas nevadas con aurora boreal'], ['Documento', 'Crea un informe en PDF sobre los volcanes'],
  ['Fechas', '¿Cuántos días faltan para Navidad?'], ['Convertir', 'Convierte 100 °F a °C'],
];
const NOMBRES_MODO = {
  cerebro: 'Conversación', wikipedia: 'Desde mi enciclopedia', gpt: 'Cerebro GPT propio', charla: 'Charla',
  razonamiento: 'Motor de razonamiento', imagen: 'Imagen', vision: 'Visión', archivo: 'Archivos',
  memoria: 'Memoria', pro: 'Modo profesional', asistente: 'Asistente experto',
};
const NOMBRES_ESTADO = {
  buscador: 'Buscador', razonamiento: 'Razonamiento', imagenes: 'Imágenes', archivos: 'Archivos',
  cerebro: 'Cerebro (conversación)', vision: 'Ojos (visión)', intenciones: 'Charla rápida', memoria: 'Memoria',
  asistente: 'Asistente experto (v7)',
};

const HORA = new Intl.DateTimeFormat('es-MX', { hour: '2-digit', minute: '2-digit' });
const ICONO_BORRAR = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.6 8.5h5.8l.6-8.5"/></svg>';
const duracionTexto = (s) => (s < 60 ? `${Math.max(1, Math.round(s))} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`);
function cuando(t) {
  const dias = Math.floor((new Date().setHours(0, 0, 0, 0) - new Date(t).setHours(0, 0, 0, 0)) / 864e5);
  if (dias <= 0) return `hoy ${HORA.format(t)}`;
  if (dias === 1) return 'ayer';
  return dias < 7 ? `hace ${dias} días` : new Date(t).toLocaleDateString('es-MX', { day: 'numeric', month: 'short' });
}

let chats = cargar();
let actual = nuevoChat();
let controlador = null;
let pendientes = []; // archivos subidos esperando a enviarse

function cargar() {
  try {
    return JSON.parse(localStorage.getItem(CLAVE)) ?? [];
  } catch {
    return [];
  }
}
function guardar() {
  if (actual.mensajes.length && !chats.includes(actual)) chats.unshift(actual);
  try {
    localStorage.setItem(CLAVE, JSON.stringify(chats.slice(0, 100)));
  } catch {
    chats = chats.slice(0, 30); // localStorage lleno: conserva las más recientes
    localStorage.setItem(CLAVE, JSON.stringify(chats));
  }
}
function nuevoChat() {
  return { id: crypto.randomUUID(), titulo: 'Nueva conversación', mensajes: [], tema: null, contexto: {} };
}
const el = (tag, clase, texto) => {
  const n = document.createElement(tag);
  if (clase) n.className = clase;
  if (texto !== undefined) n.textContent = texto;
  return n;
};
const urlSegura = (u) => (typeof u === 'string' && (/^\/archivos\/[0-9a-f]{32}\.[a-z0-9]+$/.test(u) || /^https:\/\//.test(u)) ? u : '#');
const tamano = (b) => (b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);

/* ---------- Texto enriquecido seguro: **negrita**, listas, citas, títulos, enlaces https ---------- */
function enLinea(nodo, texto) {
  texto.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https:\/\/[^\s)]+\))/).forEach((t) => {
    const negrita = /^\*\*([^*]+)\*\*$/.exec(t);
    const codigo = /^`([^`]+)`$/.exec(t);
    const link = /^\[([^\]]+)\]\((https:\/\/[^\s)]+)\)$/.exec(t);
    if (negrita) nodo.append(el('strong', '', negrita[1]));
    else if (codigo) nodo.append(el('code', '', codigo[1]));
    else if (link) {
      const a = el('a', '', link[1]);
      a.href = link[2];
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      nodo.append(a);
    } else if (t) nodo.append(t);
  });
}
function bloqueCodigo(lenguaje, codigo) {
  const caja = el('div', 'bloque-codigo');
  const barra = el('div', 'barra-codigo');
  const copiar = el('button', 'btn small', 'Copiar');
  copiar.type = 'button';
  copiar.onclick = () => {
    navigator.clipboard?.writeText(codigo);
    copiar.textContent = '¡Copiado!';
    setTimeout(() => { copiar.textContent = 'Copiar'; }, 1500);
  };
  const ext = { python: 'py', javascript: 'js', typescript: 'ts', html: 'html', css: 'css', json: 'json', bash: 'sh', sql: 'sql', java: 'java' }[lenguaje] ?? 'txt';
  const bajar = el('button', 'btn small', 'Descargar');
  bajar.type = 'button';
  bajar.onclick = () => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([codigo], { type: 'text/plain' }));
    a.download = `codigo.${ext}`;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  barra.append(el('span', '', lenguaje || 'código'), copiar, bajar);
  const pre = el('pre');
  pre.append(el('code', '', codigo));
  caja.append(barra, pre);
  return caja;
}

function formatear(nodo, texto) {
  nodo.replaceChildren();
  const partes = texto.split(/```([\w+-]*)\n?([\s\S]*?)(?:```|$)/);
  // partes: texto, lenguaje, código, texto, lenguaje, código…
  for (let i = 0; i < partes.length; i += 3) {
    formatearTexto(nodo, partes[i] ?? '');
    if (i + 2 < partes.length) nodo.append(bloqueCodigo(partes[i + 1], partes[i + 2].replace(/\n$/, '')));
  }
}

function formatearTexto(nodo, texto) {
  let lista = null;
  texto.split('\n').forEach((linea) => {
    if (/^\s*([-•*]|\d+[.)]) /.test(linea)) {
      const ordenada = /^\s*\d+[.)] /.test(linea);
      if (!lista || (lista.tagName === 'OL') !== ordenada) nodo.append((lista = el(ordenada ? 'ol' : 'ul')));
      const li = el('li');
      enLinea(li, linea.replace(/^\s*([-•*]|\d+[.)]) /, ''));
      lista.append(li);
      return;
    }
    lista = null;
    if (/^#{1,3} /.test(linea)) {
      const nivel = linea.match(/^#+/)[0].length;
      const h = el(`h${nivel + 2}`);
      enLinea(h, linea.replace(/^#+ /, ''));
      nodo.append(h);
    } else if (linea.startsWith('> ')) {
      const q = el('blockquote');
      enLinea(q, linea.slice(2));
      nodo.append(q);
    } else {
      const p = el('p');
      enLinea(p, linea);
      nodo.append(p);
    }
  });
}

function enlace(f) {
  const a = el('a', '', f.titulo);
  a.href = /^https:\/\//.test(f.url) ? f.url : '#';
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
}
function botonDescarga(url, texto = '⬇ Descargar') {
  const a = el('a', 'btn small', texto);
  a.href = `${urlSegura(url)}?descargar=1`;
  return a;
}

/* ---------- Mensajes ---------- */
function vistaPasos(p) {
  const d = el('details', 'pasos');
  d.append(el('summary', '', `${p.titulo}: ${p.pasos.length} ${p.pasos.length === 1 ? 'paso' : 'pasos'}`));
  const ol = el('ol');
  p.pasos.forEach((paso) => {
    const li = el('li');
    enLinea(li, paso);
    ol.append(li);
  });
  d.append(ol);
  return d;
}
function vistaImagen(img) {
  const fig = el('figure', 'imagen');
  const im = el('img');
  im.src = urlSegura(img.url);
  im.alt = img.titulo ?? 'Imagen';
  im.loading = 'lazy';
  im.onclick = () => abrirVisor({ nombre: img.titulo, vista: { tipo: 'imagen', url: img.url, antes: img.antes } });
  const pie = el('figcaption');
  pie.append(el('span', '', img.titulo ?? ''), botonDescarga(img.url));
  if (img.antes) {
    const comparar = el('button', 'btn small', '↔ Antes / después');
    comparar.type = 'button';
    comparar.onclick = () => abrirVisor({ nombre: 'Antes y después', vista: { tipo: 'imagen', url: img.url, antes: img.antes } });
    pie.append(comparar);
  }
  fig.append(im, pie);
  return fig;
}
function vistaArchivo(a) {
  const c = el('div', 'tarjeta');
  const extension = (String(a.nombre ?? '').split('.').pop() || 'archivo').slice(0, 4);
  c.append(el('span', `formato ${a.clase ?? ''}`, extension));
  const info = el('div', 'info');
  info.append(el('b', '', a.nombre), el('small', '', `${tamano(a.bytes)} · creado por Mi IA`));
  c.append(info, botonDescarga(a.url));
  return c;
}

function vistaMensaje(m) {
  const art = el('article', `msg ${m.rol}`);
  const avatar = el('div', 'avatar');
  avatar.setAttribute('aria-hidden', 'true');
  const cuerpo = el('div', 'cuerpo');
  art.append(avatar, cuerpo);

  const pintar = (escribiendo = false) => {
    cuerpo.replaceChildren();
    const cabecera = el('header', 'cabecera');
    cabecera.append(el('b', 'quien', m.rol === 'yo' ? 'Tú' : 'Mi IA'));
    if (m.modo) cabecera.append(el('span', `modo ${m.modo}`, NOMBRES_MODO[m.modo] ?? m.modo));
    if (m.hora) {
      const t = el('time', 'hora', HORA.format(m.hora));
      t.dateTime = new Date(m.hora).toISOString();
      cabecera.append(t);
    }
    if (typeof m.duracion === 'number') cabecera.append(el('span', 'duracion', `respondió en ${duracionTexto(m.duracion)}`));
    cuerpo.append(cabecera);
    if (m.adjuntos?.length) {
      const fila = el('div', 'chips');
      m.adjuntos.forEach((a) => fila.append(chip(a)));
      cuerpo.append(fila);
    }
    (m.pasos ?? []).forEach((p) => cuerpo.append(vistaPasos(p)));
    const burbuja = el('div', 'burbuja');
    formatear(burbuja, m.texto || (escribiendo ? '' : ' '));
    burbuja.classList.toggle('escribiendo', escribiendo);
    if (m.texto || escribiendo) cuerpo.append(burbuja);
    (m.imagenes ?? []).forEach((i) => cuerpo.append(vistaImagen(i)));
    (m.archivos ?? []).forEach((a) => cuerpo.append(vistaArchivo(a)));
    (m.vistas ?? []).forEach((v) => {
      const b = el('button', 'btn small ver', `Ver ${v.nombre ?? 'en el visor'}`);
      b.type = 'button';
      b.onclick = () => abrirVisor(v);
      cuerpo.append(b);
    });
    if (m.fuente || m.relacionados?.length) {
      const f = el('div', 'fuentes');
      if (m.fuente) {
        f.append('Fuente: ', enlace(m.fuente));
        if (typeof m.confianza === 'number') {
          const barra = el('span', 'barra-confianza');
          barra.title = `Seguridad: ${Math.round(m.confianza * 100)} %`;
          const relleno = el('i');
          relleno.style.width = `${Math.round(m.confianza * 100)}%`;
          barra.append(relleno);
          f.append(barra);
        }
      }
      const otros = (m.relacionados ?? []).filter((r) => r.titulo !== m.fuente?.titulo);
      if (otros.length) {
        f.append(el('br'), 'Relacionado: ');
        otros.forEach((r) => f.append(enlace(r)));
      }
      cuerpo.append(f);
    }
    if (m.aviso) cuerpo.append(el('div', 'aviso', `⚠️ ${m.aviso}`));
    if (m.rol === 'ia' && !escribiendo && m.texto) {
      const copiar = el('button', 'btn icon copiar', '⧉');
      copiar.type = 'button';
      copiar.title = 'Copiar respuesta';
      copiar.onclick = () => navigator.clipboard?.writeText(m.texto);
      cuerpo.append(copiar);
    }
  };
  pintar();
  return { art, pintar };
}

function pintarChat() {
  if (!actual.mensajes.length) {
    const v = el('div', 'vacio');
    const nucleo = el('div', 'nucleo');
    nucleo.setAttribute('aria-hidden', 'true');
    nucleo.innerHTML = nucleoSVG(); // marcado generado por este archivo, sin datos del usuario
    v.append(nucleo, el('h1', 'marca-grande', 'Mi IA'),
      el('p', 'intro', 'Trabaja en tu computadora, sin internet. Lee, razona, pinta, edita y crea archivos; cuando algo requiere tu permiso, te lo pregunta.'));
    const s = el('div', 'sugerencias');
    s.append(el('p', 'sugerencias-titulo', 'Para empezar, prueba con'));
    SUGERENCIAS.forEach(([categoria, t]) => {
      const b = el('button', 'sugerencia');
      b.type = 'button';
      b.append(el('small', '', categoria), el('span', '', t));
      b.onclick = () => enviar(t);
      s.append(b);
    });
    v.append(s);
    ui.mensajes.replaceChildren(v);
    return;
  }
  ui.mensajes.replaceChildren(...actual.mensajes.map((m) => vistaMensaje(m).art));
  ui.mensajes.scrollTop = ui.mensajes.scrollHeight;
}

function pintarLista() {
  $('contador').textContent = chats.length || '';
  ui.lista.replaceChildren(...chats.map((c) => {
    const item = el('div', `item${c === actual ? ' activa' : ''}`);
    const borrar = el('button', 'borrar');
    borrar.innerHTML = ICONO_BORRAR; // marcado fijo, sin datos del usuario
    borrar.ariaLabel = `Borrar ${c.titulo}`;
    borrar.title = 'Borrar conversación';
    borrar.onclick = (e) => {
      e.stopPropagation();
      chats = chats.filter((x) => x !== c);
      if (c === actual) actual = nuevoChat();
      guardar();
      pintarLista();
      pintarChat();
    };
    const textos = el('span', 'item-textos');
    const n = c.mensajes.filter((x) => x.rol === 'yo').length;
    textos.append(el('span', 'item-titulo', c.titulo), el('small', '', n ? `${n} ${n === 1 ? 'pregunta' : 'preguntas'}${c.actualizado ? `, ${cuando(c.actualizado)}` : ''}` : 'Sin mensajes'));
    item.append(textos, borrar);
    item.onclick = () => {
      if (controlador) return;
      actual = c;
      actual.contexto ??= {};
      pintarLista();
      pintarChat();
      $('sidebar').classList.remove('abierta');
    };
    return item;
  }));
}

/* ---------- Adjuntos ---------- */
function chip(a, quitar) {
  const c = el('span', 'chip');
  if (a.tipo === 'imagen') {
    const im = el('img');
    im.src = urlSegura(a.url);
    im.alt = '';
    c.append(im);
  } else c.append(el('span', '', { tabla: '📊', pdf: '📕', word: '📘' }[a.tipo] ?? '📝'));
  c.append(el('span', 'nombre', a.nombre));
  if (a.estado) c.append(el('small', '', a.estado));
  if (quitar) {
    const x = el('button', '', '✕');
    x.type = 'button';
    x.ariaLabel = `Quitar ${a.nombre}`;
    x.onclick = quitar;
    c.append(x);
  }
  return c;
}
function pintarAdjuntos() {
  ui.adjuntos.replaceChildren(...pendientes.map((a) => chip(a, () => {
    pendientes = pendientes.filter((p) => p !== a);
    pintarAdjuntos();
  })));
}
const leerBase64 = (f) => new Promise((ok, mal) => {
  const r = new FileReader();
  r.onload = () => ok(r.result);
  r.onerror = () => mal(new Error('No pude leer el archivo'));
  r.readAsDataURL(f);
});
async function subir(lista) {
  for (const f of lista) {
    const item = { nombre: f.name, tipo: 'texto', estado: 'subiendo…' };
    if (f.size > MAX_MB * 1048576) {
      alert(`${f.name} pasa de ${MAX_MB} MB.`);
      continue;
    }
    pendientes.push(item);
    pintarAdjuntos();
    try {
      const res = await fetch('/api/subir', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ nombre: f.name, datos: await leerBase64(f) }),
      });
      const datos = await res.json();
      if (!res.ok) throw new Error(datos.error);
      Object.assign(item, datos, { estado: '' });
    } catch (e) {
      pendientes = pendientes.filter((p) => p !== item);
      alert(`No pude subir ${f.name}: ${e.message}`);
    }
    pintarAdjuntos();
  }
}

/* ---------- Visor lateral ---------- */
function abrirVisor(v) {
  ui.visor.hidden = false;
  ui.visorTitulo.textContent = v.nombre ?? 'Visor';
  ui.visorAcciones.replaceChildren();
  const vista = v.vista ?? {};
  if (vista.url) ui.visorAcciones.append(botonDescarga(vista.url));
  const c = ui.visorCuerpo;
  c.replaceChildren();
  const tipo = vista.tipo;
  if (tipo === 'imagen') {
    if (vista.antes) c.append(comparador(vista.antes, vista.url));
    else {
      const im = el('img', 'grande');
      im.src = urlSegura(vista.url);
      im.alt = v.nombre ?? '';
      c.append(im);
    }
  } else if (tipo === 'analisis') {
    const im = el('img', 'grande');
    im.src = urlSegura(vista.url);
    im.alt = 'Imagen analizada';
    c.append(im, el('h4', '', 'Colores dominantes'));
    const pal = el('div', 'paleta');
    (vista.colores ?? []).forEach((col) => {
      const s = el('div', 'muestra');
      const caja = el('i');
      caja.style.background = /^#[0-9a-f]{6}$/i.test(col.hex) ? col.hex : '#000';
      s.append(caja, el('b', '', col.nombre), el('small', '', `${col.hex} · ${col.porcentaje} %`));
      pal.append(s);
    });
    c.append(pal);
    if (vista.objetos?.length) {
      c.append(el('h4', '', 'Lo que reconocen mis ojos'));
      vista.objetos.forEach((o) => {
        const fila = el('div', 'prob');
        const barra = el('span', 'barra');
        const relleno = el('i');
        relleno.style.width = `${Math.round(o.probabilidad * 100)}%`;
        barra.append(relleno);
        fila.append(el('b', '', o.nombre), barra, el('small', '', `${Math.round(o.probabilidad * 100)} %`));
        c.append(fila);
      });
    }
    c.append(el('h4', '', 'Medidas'), tablaDatos(vista.datos ?? {}));
  } else if (tipo === 'tabla') {
    if (vista.grafica) {
      const g = el('img', 'grande');
      g.src = urlSegura(vista.grafica);
      g.alt = 'Gráfica';
      c.append(g);
    }
    const t = el('table', 'datos');
    const cab = el('tr');
    (vista.columnas ?? []).forEach((h) => cab.append(el('th', '', h)));
    t.append(cab);
    (vista.filas ?? []).forEach((f) => {
      const tr = el('tr');
      f.forEach((celda) => tr.append(el('td', '', celda ?? '')));
      t.append(tr);
    });
    const envoltura = el('div', 'desliza');
    envoltura.append(t);
    c.append(envoltura);
  } else if (tipo === 'documento' || tipo === 'pdf') {
    const hoja = el('div', 'hoja');
    formatear(hoja, vista.contenido ?? '');
    c.append(hoja);
  } else {
    const pre = el('pre', 'codigo');
    pre.textContent = vista.contenido ?? '';
    c.append(pre);
  }
  if (v.datos && tipo !== 'analisis') c.append(el('h4', '', 'Datos del archivo'), tablaDatos(v.datos));
}
function tablaDatos(datos) {
  const t = el('table', 'datos mini');
  Object.entries(datos).forEach(([k, v]) => {
    if (typeof v === 'object') v = Array.isArray(v) ? v.join(', ') : JSON.stringify(v);
    const tr = el('tr');
    tr.append(el('th', '', k), el('td', '', String(v)));
    t.append(tr);
  });
  return t;
}
function comparador(antes, despues) {
  const caja = el('div', 'comparador');
  const a = el('img');
  a.src = urlSegura(antes);
  a.alt = 'Antes';
  const d = el('img', 'despues');
  d.src = urlSegura(despues);
  d.alt = 'Después';
  const rango = el('input');
  rango.type = 'range';
  rango.min = 0;
  rango.max = 100;
  rango.value = 50;
  rango.ariaLabel = 'Deslizar para comparar';
  const mover = () => { d.style.clipPath = `inset(0 0 0 ${rango.value}%)`; };
  rango.oninput = mover;
  mover();
  caja.append(a, d, rango, el('small', '', 'Izquierda: antes · Derecha: después'));
  return caja;
}
$('visor-cerrar').onclick = () => { ui.visor.hidden = true; };

/* ---------- Envío con respuesta en vivo (SSE) ---------- */
async function enviar(texto) {
  if (controlador) {
    controlador.abort();
    return;
  }
  texto = texto.trim();
  if (pendientes.some((p) => p.estado)) return; // espera a que terminen de subir
  const adjuntos = pendientes.filter((p) => p.id);
  if (!texto && !adjuntos.length) return;
  ui.entrada.value = '';
  ui.entrada.style.height = 'auto';
  pendientes = [];
  pintarAdjuntos();
  if (!actual.mensajes.length) actual.titulo = (texto || adjuntos[0].nombre).slice(0, 48);
  const inicio = performance.now();
  const respuesta = { rol: 'ia', texto: '', hora: Date.now() };
  actual.actualizado = Date.now();
  actual.mensajes.push({ rol: 'yo', texto, hora: Date.now(), adjuntos: adjuntos.map(({ id, nombre, tipo, url }) => ({ id, nombre, tipo, url })) }, respuesta);
  pintarChat();
  const vista = vistaMensaje(respuesta);
  ui.mensajes.lastElementChild.replaceWith(vista.art);
  vista.pintar(true);

  controlador = new AbortController();
  ui.enviar.textContent = 'Detener';
  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mensaje: texto, tema: actual.tema, adjuntos: adjuntos.map((a) => a.id), contexto: actual.contexto ?? {}, historial: actual.mensajes.slice(0, -2).map((m) => ({ rol: m.rol, texto: m.texto })), conversacion: actual.id }),
      signal: controlador.signal,
    });
    if (!res.ok) throw new Error((await res.json()).error ?? `Error ${res.status}`);
    const lector = res.body.getReader();
    const dec = new TextDecoder();
    let buffer = '';
    for (;;) {
      const { value, done } = await lector.read();
      if (done) break;
      buffer += dec.decode(value, { stream: true });
      const bloques = buffer.split('\n\n');
      buffer = bloques.pop();
      for (const b of bloques) {
        if (!b.startsWith('data: ')) continue;
        const ev = JSON.parse(b.slice(6));
        if (ev.tipo === 'permiso') {
          vista.pintar(true);
          await contestarPermiso(ev); // el asistente espera esta respuesta para seguir
        } else {
          aplicar(respuesta, ev);
        }
      }
      vista.pintar(true);
      ui.mensajes.scrollTop = ui.mensajes.scrollHeight;
    }
    if (respuesta.comandoPro) {
      const comando = respuesta.comandoPro;
      delete respuesta.comandoPro;
      respuesta.texto = 'Trabajo por fases: entender, planear, hacer, verificar e informar. Te pediré permiso cuando haga falta.\n';
      const informe = await trabajarConModoPro(comando, {
        senal: controlador.signal,
        preguntar: preguntarPermiso,
        alNota: (n) => {
          respuesta.texto += `\n• ${n}`;
          vista.pintar(true);
          ui.mensajes.scrollTop = ui.mensajes.scrollHeight;
        },
      });
      respuesta.texto += `\n\n${informe}`;
    }
  } catch (e) {
    if (e.name !== 'AbortError') respuesta.texto += `\n⚠️ ${e.message.includes('fetch') ? 'No puedo conectar con el servidor. ¿Está abierto «iniciar.bat»?' : e.message}`;
  } finally {
    controlador = null;
    ui.enviar.textContent = 'Enviar';
    respuesta.duracion = (performance.now() - inicio) / 1000;
    window.dispatchEvent(new CustomEvent('mi-ia:respuesta', { detail: { segundos: respuesta.duracion } }));
    vista.pintar(false);
    guardar();
    pintarLista();
  }
}

function aplicar(m, ev) {
  switch (ev.tipo) {
    case 'modo': m.modo = ev.modo; break;
    case 'texto': m.texto += ev.delta; break;
    case 'modo_pro': m.comandoPro = ev.comando; break;
    case 'error': m.texto += `\n⚠️ ${ev.mensaje}`; break;
    case 'pasos': (m.pasos ??= []).push({ titulo: ev.titulo, pasos: ev.pasos }); break;
    case 'aviso': grupoDePasos(m, ev.titulo).pasos.push(ev.texto); break;
    case 'plan': grupoDePasos(m, ev.titulo).pasos = ev.pasos; break; // cada cambio trae el plan completo
    case 'reemplazar': m.texto = ev.texto; break; // el texto final del asistente manda
    case 'imagen': (m.imagenes ??= []).push({ url: ev.url, titulo: ev.titulo, antes: ev.antes }); break;
    case 'archivo': (m.archivos ??= []).push({ url: ev.url, nombre: ev.nombre, bytes: ev.bytes, clase: ev.clase }); break;
    case 'vista': {
      const v = { nombre: ev.nombre, vista: ev.vista, datos: ev.datos };
      (m.vistas ??= []).push(v);
      abrirVisor(v);
      break;
    }
    case 'contexto': {
      const { tipo, ...resto } = ev;
      actual.contexto = { ...(actual.contexto ?? {}), ...resto };
      break;
    }
    case 'fuentes':
      m.fuente = ev.fuente;
      m.relacionados = ev.relacionados;
      m.confianza = ev.confianza;
      m.aviso = ev.aviso;
      if (ev.tema) actual.tema = ev.tema; // para preguntas de seguimiento
      break;
    default: break;
  }
}

// Avisos del asistente («Uso la habilidad…») y su plan: se agrupan bajo un título dentro de la respuesta
function grupoDePasos(m, titulo) {
  m.pasos ??= [];
  let g = m.pasos.find((p) => p.titulo === titulo);
  if (!g) {
    g = { titulo, pasos: [] };
    m.pasos.push(g);
  }
  return g;
}

async function contestarPermiso(ev) {
  const { si, confirmacion } = await preguntarPermiso({
    accion: ev.accion, detalle: ev.detalle, riesgo: ev.riesgo, confirmar_con_si: ev.confirmar_con_si,
  });
  const r = await fetch('/asistente/permiso', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: ev.id, si, confirmacion }),
  });
  if (!r.ok) console.warn('Permiso no aceptado:', (await r.json()).error);
}

async function mostrarEstado() {
  try {
    const e = await (await fetch('/api/estado')).json();
    const filas = Object.entries(NOMBRES_ESTADO).map(([k, n]) => {
      const valor = String(e[k] ?? '—');
      const listo = valor.startsWith('listo');
      const d = el('div', `modulo${listo ? ' ok' : ''}`);
      d.title = `${n}: ${valor}`;
      d.append(el('span', 'punto'), el('b', '', n), el('span', 'valor', valor.replace(/^listo\s*/, '') || 'listo'));
      return d;
    });
    ui.estado.replaceChildren(...filas);
    const listos = filas.filter((f) => f.classList.contains('ok')).length;
    $('resumen-estado').textContent = `${listos} de ${filas.length} listos`;
  } catch {
    ui.estado.textContent = 'Servidor apagado';
  }
}

/* ---------- Eventos ---------- */
ui.form.addEventListener('submit', (e) => {
  e.preventDefault();
  enviar(ui.entrada.value);
});
ui.entrada.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    enviar(ui.entrada.value);
  }
});
ui.entrada.addEventListener('input', () => {
  ui.entrada.style.height = 'auto';
  ui.entrada.style.height = `${Math.min(ui.entrada.scrollHeight, 200)}px`;
});
ui.entrada.addEventListener('paste', (e) => {
  const archivos = [...(e.clipboardData?.files ?? [])];
  if (archivos.length) {
    e.preventDefault();
    subir(archivos);
  }
});
$('adjuntar').onclick = () => ui.archivo.click();
ui.archivo.onchange = () => {
  subir([...ui.archivo.files]);
  ui.archivo.value = '';
};
const main = $('main');
main.addEventListener('dragover', (e) => {
  e.preventDefault();
  main.classList.add('arrastrando');
});
main.addEventListener('dragleave', (e) => {
  if (!main.contains(e.relatedTarget)) main.classList.remove('arrastrando');
});
main.addEventListener('drop', (e) => {
  e.preventDefault();
  main.classList.remove('arrastrando');
  subir([...e.dataTransfer.files]);
});
$('nueva').onclick = () => {
  if (controlador) return;
  actual = nuevoChat();
  pintarLista();
  pintarChat();
  ui.entrada.focus();
};
$('menu').onclick = () => $('sidebar').classList.toggle('abierta');

pintarLista();
pintarChat();
mostrarEstado();
setInterval(mostrarEstado, 30000);
