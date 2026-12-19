"""Lector: encuentra la oración que responde la pregunta dentro de lo que encuentra el buscador.

Razona en 4 pasos (y los devuelve para mostrarlos):
1. Qué tipo de pregunta es (qué, quién, cuándo, dónde, cuántos…).
2. De quién o de qué se habla (entidades: "México", "Mona Lisa") y qué se pregunta sobre ello ("habitantes").
3. Lee primero el artículo de esa entidad y luego lo que encuentra el buscador.
4. Puntúa cada oración y elige la mejor, con una medida de seguridad.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .texto import VACIAS, normalizar, oraciones, raiz, terminos

AÑO = re.compile(r"\b(1[0-9]{3}|20[0-9]{2})\b|\bsiglo\b|\b(enero|febrero|marzo|abril|mayo|junio|julio|agosto|"
                 r"septiembre|octubre|noviembre|diciembre)\b", re.I)
NUMERO = re.compile(r"\d")
UBICACION = re.compile(r"\b(situad[oa]|ubicad[oa]|localizad[oa]|se encuentra|se sitúa|se ubica|está en)\b", re.I)
LUGAR = re.compile(r"\b(?:en|de|del|entre) (?:el |la |los |las )?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+")
NOMBRE = re.compile(r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+ (?:(?:da|de|del|van|von) )?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+")
ENTIDAD = re.compile(r"[A-ZÁÉÍÓÚÑ][\wáéíóúñü]+(?:\s+(?:de|del|la|las|los|y|da)?\s*[A-ZÁÉÍÓÚÑ][\wáéíóúñü]+)*")
PALABRAS_PREGUNTA = {"que", "quien", "quienes", "cuando", "donde", "cuanto", "cuantos", "cuantas", "cual", "cuales",
                     "como", "por", "dime", "hablame", "explicame", "y"}

PATRONES_TEMA = [
    r"^(?:que|quien|quienes|cual|cuales) (?:es|son|fue|fueron|era|eran) (?:el |la |los |las |un |una )?(.+)$",
    r"^(?:hablame|cuentame|dime|explicame|informacion|definicion|significado|resumen)"
    r"(?: algo)? (?:de|sobre|acerca de) (?:el |la |los |las )?(.+)$",
    r"^(?:que sabes) (?:de|sobre) (?:el |la |los |las )?(.+)$",
    r"^(?:define|explica|describe) (?:el |la |los |las |que es )?(.+)$",
]
SEGUIMIENTO = re.compile(r"^(y |su |sus |el |ella |ese |esa |eso |lo |la |donde|cuando|cuantos|como)", re.I)

# Otros nombres con los que la gente llama a un artículo.
ALIAS = {"mona lisa": "La Gioconda", "monalisa": "La Gioconda", "don quijote": "Don Quijote de la Mancha",
         "el quijote": "Don Quijote de la Mancha", "quijote": "Don Quijote de la Mancha",
         "eeuu": "Estados Unidos", "ee uu": "Estados Unidos", "usa": "Estados Unidos",
         "la segunda guerra mundial": "Segunda Guerra Mundial", "la primera guerra mundial": "Primera Guerra Mundial"}
# Palabras que significan lo mismo en una respuesta (por raíz).
SINONIMOS = {
    "habi": {"pobl", "pers", "hab"}, "homb": {"huma", "astr", "trip"}, "lleg": {"alun", "pisa", "alca"},
    "pint": {"pict", "obra", "oleo"}, "escr": {"auto", "nove", "obra", "publ"},
    "muri": {"muer", "fall"}, "inve": {"pate", "crea", "atri"}, "idio": {"leng", "port", "espa", "ingl"},
    "alta": {"elev", "altu", "cumb"}, "larg": {"long", "exte"}, "cayo": {"caid", "derr"},
    "esta": {"ubic", "loca", "situ", "encu"},
}
# Palabras que se añaden a la búsqueda (la pregunta dice una cosa, la enciclopedia otra).
EXPANSION = {"hombre": "ser humano tripulada", "habitantes": "población poblado", "pinto": "pintura obra pictórica",
             "escribio": "autor novela", "invento": "inventor patente", "idioma": "lengua oficial",
             "llego": "llegara alunizaje", "bombilla": "lámpara incandescente"}
VIDA = re.compile(r"\(([^()]*?)[,;]\s*(\d{1,2} de \w+ de \d{3,4})\s*[-–]\s*([^()]*?)[,;]\s*(\d{1,2} de \w+ de \d{3,4})\)")
MUERTE = re.compile(r"\b(muri|murio|muere|fallec|falleci)", re.I)
NACIMIENTO = re.compile(r"\b(naci|nacio|nace)", re.I)

# Verbos de la pregunta que no aparecen en la respuesta ("¿dónde queda…?", "¿cuántos tiene…?").
VERBOS_VACIOS = {"qued", "queda", "esta", "encu", "ubic", "situ", "tien", "tiene", "hay", "habl", "dond"}

UMBRAL_CONFIANZA = 0.45
MAX_PALABRAS_ORACION = 70
PASAJES_POR_ENTIDAD = 6


def tipo_pregunta(pregunta: str) -> str:
    p = re.sub(r"^(?:y|e|pero|entonces)\s+", "", normalizar(pregunta).lstrip("¿¡ ")).lstrip("¿¡ ")
    for tipo, inicio in (("cuando", "cuando"), ("donde", "donde"), ("cuanto", "cuant"), ("quien", "quien"),
                         ("porque", "por que"), ("como", "como"), ("que", "que"), ("cual", "cual")):
        if p.startswith(inicio):
            return tipo
    return "otra"


def extraer_tema(pregunta: str) -> str | None:
    """De "¿Qué es la fotosíntesis?" saca "fotosíntesis" (para buscar el artículo exacto)."""
    original = pregunta.strip().strip("¿?¡!. ")
    norm = normalizar(original)
    for patron in PATRONES_TEMA:
        m = re.match(patron, norm)
        if m:
            inicio = len(norm) - len(m.group(1))
            return original[inicio:].strip()
    return None


def entidades(pregunta: str) -> list[str]:
    """Nombres propios de la pregunta: "¿Quién pintó la Mona Lisa?" → ["Mona Lisa"]."""
    salida = []
    for m in ENTIDAD.finditer(pregunta.strip("¿?¡! ")):
        palabras = m.group(0).split()
        while palabras and normalizar(palabras[0]) in PALABRAS_PREGUNTA:
            palabras = palabras[1:]
        if palabras:
            salida.append(" ".join(palabras))
    return salida


def _raices(texto: str) -> set[str]:
    """Raíz de 4 letras para comparar formas de una palabra: escribió/escrita/escritor → escr."""
    return {t[:4] if len(t) >= 5 else t for t in terminos(texto)}


@dataclass
class Respuesta:
    texto: str
    confianza: float
    titulo: str = ""
    url: str = ""
    relacionados: list[dict] = field(default_factory=list)
    tema: str | None = None
    pasos: list[str] = field(default_factory=list)


@dataclass
class _Candidato:
    titulo: str
    texto: str
    url: str
    rango: int
    de_entidad: bool


def _pasajes_de_articulo(buscador, inicio: int) -> list[dict]:
    salida = []
    titulo = None
    for i in range(inicio, min(inicio + PASAJES_POR_ENTIDAD, buscador.total)):
        p = buscador.pasaje(i)
        if titulo is not None and p["t"] != titulo:
            break
        titulo = p["t"]
        salida.append(p)
    return salida


def _inicio_articulo(buscador, i: int) -> int:
    titulo = buscador.pasaje(i)["t"]
    while i > 0 and buscador.pasaje(i - 1)["t"] == titulo:
        i -= 1
    return i


def _formas_completas(buscador, nombre: str, pregunta: str) -> list[str]:
    """Cómo se escribe completo: «Napoleón» aparece como «Napoleón Bonaparte»; «monte Everest» como «Monte Everest»."""
    formas: dict[str, int] = {}
    previa = re.search(rf"(\w+)\s+{re.escape(nombre)}", pregunta)
    if previa and normalizar(previa.group(1)) not in VACIAS | PALABRAS_PREGUNTA:
        formas[f"{previa.group(1).capitalize()} {nombre}"] = 99
    patron = re.compile(rf"\b{re.escape(nombre)}((?:\s+(?:de\s+)?[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+){{1,2}})")
    for r in buscador.buscar(nombre, k=30):
        for m in patron.finditer(r.texto):
            forma = nombre + m.group(1)
            formas[forma] = formas.get(forma, 0) + 1
            corta = nombre + " " + m.group(1).split()[0]
            formas[corta] = formas.get(corta, 0) + 1
    return [f for f, n in sorted(formas.items(), key=lambda x: -x[1]) if n >= 2][:6]


def _articulo_de(buscador, nombre: str, pregunta: str = "") -> int | None:
    """Encuentra el artículo principal de una entidad: exacto, alias, forma completa, o el más importante."""
    nombre = ALIAS.get(normalizar(nombre), nombre)
    previa = re.search(rf"(\w+)\s+{re.escape(nombre)}", pregunta)
    if previa and normalizar(previa.group(1)) not in VACIAS | PALABRAS_PREGUNTA:
        # «la torre Eiffel» → primero «Torre Eiffel», luego «Eiffel»
        exacto = buscador.titulo_exacto(f"{previa.group(1).capitalize()} {nombre}")
        if exacto is not None:
            return exacto
    exacto = buscador.titulo_exacto(nombre)
    if exacto is not None:
        return exacto
    sin_articulo = re.sub(r"^(?:el|la|los|las|un|una|unos|unas)\s+", "", nombre, flags=re.I)
    singular = " ".join(raiz(p) for p in sin_articulo.split())
    for forma in dict.fromkeys([sin_articulo, singular]):
        exacto = buscador.titulo_exacto(forma)
        if exacto is not None:
            return exacto
    for forma in _formas_completas(buscador, nombre, pregunta):
        exacto = buscador.titulo_exacto(forma)
        if exacto is not None:
            return exacto
    buscados = set(terminos(nombre))
    mejor, mejor_puntos = None, -99.0
    for rango, r in enumerate(buscador.buscar(nombre, k=20, tema=nombre)):
        en_titulo = set(terminos(r.titulo))
        if not buscados <= en_titulo or "(" in r.titulo:
            continue
        inicio = _inicio_articulo(buscador, r.id)
        largo = len(_pasajes_de_articulo(buscador, inicio))   # artículos largos = temas importantes
        sobra = len(en_titulo - buscados)
        empieza = normalizar(r.titulo).startswith(normalizar(nombre))
        puntos = 2 * largo - 1.5 * sobra + (2 if empieza else 0) - 0.1 * rango
        if puntos > mejor_puntos:
            mejor, mejor_puntos = inicio, puntos
    return mejor


def _cubre(termino: str, raices_oracion: set[str]) -> bool:
    if termino in raices_oracion:
        return True
    sinonimos = SINONIMOS.get(termino, ())
    return any(r.startswith(s) or s.startswith(r) for s in sinonimos for r in raices_oracion if len(r) >= 3)


def _fecha_de_vida(pregunta: str, articulo: list[dict]) -> str | None:
    """«¿Cuándo murió Napoleón?» → lee las fechas entre paréntesis de la primera línea de su biografía."""
    if not articulo:
        return None
    m = VIDA.search(articulo[0]["x"])
    if not m:
        return None
    nombre = articulo[0]["t"]

    def lugar(texto: str) -> str:
        partes = [p.strip(" ;,()") for p in texto.split(";")]
        partes = [p for p in partes if p]
        return partes[0] if partes else "un lugar que no se indica"

    if MUERTE.search(normalizar(pregunta)):
        return f"{nombre} murió el {m.group(4)} en {lugar(m.group(3))}."
    if NACIMIENTO.search(normalizar(pregunta)):
        return f"{nombre} nació el {m.group(2)} en {lugar(m.group(1))}."
    return None


def _bono_tipo(tipo: str, oracion: str, ents: list[str]) -> float:
    if tipo == "quien":
        nombres = [n for n in NOMBRE.findall(oracion) if not any(normalizar(e) in normalizar(n) for e in ents)]
        return 2.0 if nombres else 0.0
    if tipo == "donde" and UBICACION.search(oracion):
        return 3.0
    reglas = {"cuando": AÑO, "cuanto": NUMERO, "donde": LUGAR}
    regla = reglas.get(tipo)
    return 2.0 if regla and regla.search(oracion) else 0.0


def _elegir(candidatos, rel, pesos, tipo, ents, ent_raices):
    total = sum(pesos.values()) or 1.0
    mejor = (-1.0, "", None, 0.0)
    for c in candidatos:
        titulo_r = _raices(c.titulo)
        for orden, oracion in enumerate(oraciones(c.texto)):
            r_or = _raices(oracion)
            cobertura = sum(pesos[t] for t in rel if _cubre(t, r_or)) / total if rel else 1.0
            sobre_entidad = 1.0 if (not ent_raices or ent_raices & (r_or | titulo_r)) else 0.0
            bono = _bono_tipo(tipo, oracion, ents)
            puntos = (6 * cobertura + 2 * sobre_entidad + (3.5 if c.de_entidad else 0) + bono
                      + 1 / (1 + c.rango) + (0.5 if orden == 0 else 0))
            confianza = 0.7 * cobertura + 0.3 * sobre_entidad
            if tipo in {"cuando", "cuanto", "donde", "quien"} and not bono:
                puntos -= 3          # no contiene el tipo de dato que se pregunta (fecha, número, lugar, nombre)
                confianza *= 0.6
            if len(oracion.split()) > MAX_PALABRAS_ORACION or len(oracion.split()) < 4:
                puntos -= 2
            if puntos > mejor[0]:
                mejor = (puntos, oracion, c, confianza)
    return mejor


def responder(pregunta: str, buscador, tema_anterior: str | None = None) -> Respuesta:
    pasos: list[str] = []
    tema = extraer_tema(pregunta)
    consulta = pregunta
    es_seguimiento = tema is None and tema_anterior and not entidades(pregunta) and (
        SEGUIMIENTO.match(normalizar(pregunta).lstrip("¿ ")) or len(terminos(pregunta)) <= 2
    )
    if es_seguimiento:
        consulta = f"{pregunta} {tema_anterior}"
        tema = tema_anterior
        pasos.append(f"Es una pregunta de seguimiento: sigo hablando de «{tema_anterior}».")

    tipo = tipo_pregunta(pregunta)
    pasos.append(f"Tipo de pregunta: {tipo}.")

    # Definiciones: si existe el artículo exacto, sus primeras oraciones son la mejor respuesta.
    exacto = buscador.titulo_exacto(tema) if tema else None
    if exacto is not None and tipo in {"que", "quien", "otra", "cual"} and not es_seguimiento:
        p = buscador.pasaje(exacto)
        pasos.append(f"Encontré el artículo «{p['t']}» y tomo su definición.")
        relacionados = [{"titulo": r.titulo, "url": r.url} for r in buscador.buscar(tema, k=4) if r.titulo != p["t"]]
        return Respuesta(" ".join(oraciones(p["x"])[:2]), 1.0, p["t"], p["u"], relacionados[:3], p["t"], pasos)

    ents = entidades(pregunta) + ([tema] if es_seguimiento and tema else [])
    candidatos: list[_Candidato] = []
    for e in dict.fromkeys(ents):
        inicio = _articulo_de(buscador, e, pregunta)
        if inicio is not None:
            arts = _pasajes_de_articulo(buscador, inicio)
            pasos.append(f"Hablas de «{e}»: leo su artículo «{arts[0]['t']}».")
            vida = _fecha_de_vida(pregunta, arts) if tipo == "cuando" else None
            if vida:
                pasos.append("Su biografía empieza con sus fechas de nacimiento y muerte: las leo de ahí.")
                return Respuesta(vida, 0.95, arts[0]["t"], arts[0]["u"], [], arts[0]["t"], pasos)
            candidatos += [_Candidato(p["t"], p["x"], p["u"], 0, True) for p in arts]
    expandida = consulta + "".join(f" {v}" for k, v in EXPANSION.items() if re.search(rf"\b{k}", normalizar(consulta)))
    if expandida != consulta:
        pasos.append("También busco con palabras equivalentes: " + expandida[len(consulta):].strip() + ".")
    resultados = buscador.buscar(expandida, k=10, tema=tema)
    candidatos += [_Candidato(r.titulo, r.texto, r.url, i, False) for i, r in enumerate(resultados)]
    if not candidatos:
        return Respuesta("No encontré nada sobre eso en lo que he leído.", 0.0, pasos=pasos)
    pasos.append(f"Reviso {len(candidatos)} fragmentos de {len({c.titulo for c in candidatos})} artículos.")

    titulos_entidad = {c.titulo for c in candidatos if c.de_entidad}
    ent_raices = set().union(*(_raices(e) for e in [*ents, *titulos_entidad])) if ents else set()
    todos = [t for t in dict.fromkeys(_raices(consulta)) if t not in VACIAS and t not in VERBOS_VACIOS]
    rel = [t for t in todos if t not in ent_raices] if titulos_entidad else [t for t in todos if t not in ent_raices] or todos
    pesos = {t: max(buscador.peso_termino(t), 1.0) for t in rel}
    if rel != todos:
        pasos.append("Lo que preguntas sobre ello: " + ", ".join(sorted(rel)) + ".")
    _, oracion, fuente, confianza = _elegir(candidatos, rel, pesos, tipo, ents, ent_raices)

    relacionados = []
    for c in candidatos:
        if c.titulo not in {x["titulo"] for x in relacionados}:
            relacionados.append({"titulo": c.titulo, "url": c.url})
    if fuente is None or confianza < UMBRAL_CONFIANZA:
        pasos.append(f"La mejor oración solo cubre el {confianza:.0%} de la pregunta: no es suficiente.")
        return Respuesta("No encontré una respuesta segura. Lo más cercano que leí está en los artículos de abajo.",
                         round(confianza, 2), relacionados=relacionados[:4], tema=tema, pasos=pasos)
    pasos.append(f"Elegí la oración de «{fuente.titulo}» (seguridad {confianza:.0%}).")
    return Respuesta(oracion, round(min(1.0, confianza), 2), fuente.titulo, fuente.url,
                     [r for r in relacionados if r["titulo"] != fuente.titulo][:3], tema or fuente.titulo, pasos)
