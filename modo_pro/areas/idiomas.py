"""Idiomas y tono.

- Detección de idioma sin dependencias (palabras frecuentes de 8 idiomas).
- Traducción con el modelo local, protegiendo lo que no se traduce (números, enlaces, correos,
  código y nombres del glosario) con marcadores que luego se restauran y se verifican.
- Registros de tono (formal, informal, escolar, técnico, amable) con instrucciones concretas.
Qwen 2.5 maneja bien muchos idiomas; los menos comunes conviene revisarlos con una persona.
"""
from __future__ import annotations

import re

FRECUENTES = {
    "es": "de la que el en y a los se del las un por con no una su para es al lo como más pero sus le ya o fue este ha sí porque esta son entre cuando muy sin sobre también me hasta hay donde quien desde todo nos durante",
    "en": "the of and to in is you that it he was for on are as with his they at be this have from or one had by word but not what all were we when your can said there use an each which she do how their if will up other about out many then them",
    "pt": "de a o que e do da em um para é com não uma os no se na por mais as dos como mas foi ao ele das tem à seu sua ou ser quando muito há nos já está eu também só pelo pela até isso",
    "fr": "de la le et les des en un du une que est pour qui dans par plus pas au sur ne se ce il sont avec ou mais nous vous elle comme tout aussi être cette leur bien",
    "it": "di e il la che in a per un è non una del si le con da al lo dei come più ma gli sono anche ha nel della alla questo essere tutto",
    "de": "der die und in den von zu das mit sich des auf für ist im dem nicht ein eine als auch es an werden aus er hat dass sie nach wird bei einer um am sind noch wie",
    "ca": "de la i el que a en les els per un una amb del no es és al com més però dels són també ho això seva molt",
    "nl": "de en van het een in is dat op te zijn met voor niet aan er die maar om ook als dan bij nog wel uit naar",
}
NOMBRES = {"es": "español", "en": "inglés", "pt": "portugués", "fr": "francés", "it": "italiano", "de": "alemán", "ca": "catalán", "nl": "neerlandés"}
_CONJ = {k: set(v.split()) for k, v in FRECUENTES.items()}


def detectar_idioma(texto: str) -> tuple[str, float]:
    palabras = re.findall(r"[a-záéíóúàèìòùâêîôûãõçñüäöß']+", texto.lower())
    if not palabras:
        return "desconocido", 0.0
    puntos = {k: sum(1 for p in palabras if p in c) for k, c in _CONJ.items()}
    if re.search(r"[ñ¿¡]", texto):
        puntos["es"] += 2
    if re.search(r"[ãõ]", texto):
        puntos["pt"] += 2
    if re.search(r"ß|[äöü]", texto):
        puntos["de"] += 2
    orden = sorted(puntos.items(), key=lambda x: -x[1])
    mejor, segundo = orden[0], orden[1]
    if mejor[1] == 0:
        return "desconocido", 0.0
    confianza = round((mejor[1] - segundo[1]) / max(1, mejor[1]), 2)
    return mejor[0], confianza


PROTEGER = [r"```.*?```", r"`[^`]+`", r"https?://\S+", r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", r"\b\d[\d.,:/%-]*\b"]


def proteger(texto: str, glosario: list[str] | None = None) -> tuple[str, dict[str, str]]:
    mapa: dict[str, str] = {}

    def reemplazo(m: re.Match) -> str:
        clave = f"⟦{len(mapa)}⟧"
        mapa[clave] = m.group(0)
        return clave

    # Una sola pasada con todas las reglas: así los dígitos de los marcadores (⟦0⟧) no se vuelven a proteger.
    glosa = [re.escape(t) for t in sorted(glosario or [], key=len, reverse=True)]
    patron = "|".join(PROTEGER[:4] + glosa + PROTEGER[4:])
    return re.sub(patron, reemplazo, texto, flags=re.S), mapa


def restaurar(texto: str, mapa: dict[str, str]) -> tuple[str, list[str]]:
    faltan = [k for k in mapa if k not in texto]
    for k, v in mapa.items():
        texto = texto.replace(k, v)
    return texto, [mapa[k] for k in faltan]


REGISTROS = {
    "formal": "Usa usted, frases completas, sin modismos ni emojis, saludo y despedida corteses.",
    "informal": "Usa tú, frases cortas y naturales, como hablarías con un amigo; sin groserías.",
    "escolar": "Lenguaje claro y correcto para un trabajo escolar: tercera persona, sin coloquialismos, con conectores.",
    "tecnico": "Precisión técnica: términos exactos, sin adornos, pasos numerados si hay procedimiento.",
    "amable": "Cálido y empático, reconoce a la otra persona, propone en lugar de exigir.",
}


def traducir(cliente, modelo: str, texto: str, destino: str, registro: str = "", glosario: list[str] | None = None) -> dict:
    origen, conf = detectar_idioma(texto)
    protegido, mapa = proteger(texto, glosario)
    instrucciones = (f"Traduce al {NOMBRES.get(destino, destino)}. Conserva EXACTAMENTE los marcadores como ⟦0⟧, ⟦1⟧ "
                     "(no los traduzcas ni los quites). Devuelve solo la traducción.")
    if registro in REGISTROS:
        instrucciones += " Tono: " + REGISTROS[registro]
    salida = cliente.chat(modelo, [{"role": "system", "content": instrucciones}, {"role": "user", "content": protegido}])
    final, perdidos = restaurar(salida.strip(), mapa)
    if perdidos:
        salida = cliente.chat(modelo, [{"role": "system", "content": instrucciones},
                                       {"role": "user", "content": protegido},
                                       {"role": "assistant", "content": salida},
                                       {"role": "user", "content": "Faltan marcadores. Vuelve a traducir conservando TODOS los ⟦n⟧."}])
        final, perdidos = restaurar(salida.strip(), mapa)
    detectado, _ = detectar_idioma(final)
    return {"origen": origen, "confianza_origen": conf, "destino": destino, "texto": final,
            "protegidos_perdidos": perdidos, "idioma_resultado": detectado,
            "ok": not perdidos and (detectado == destino or detectado == "desconocido")}


def ajustar_tono(cliente, modelo: str, texto: str, registro: str) -> str:
    if registro not in REGISTROS:
        raise ValueError(f"Registros: {', '.join(REGISTROS)}")
    return cliente.chat(modelo, [{"role": "system", "content": "Reescribe el texto sin cambiar su significado ni sus datos. " + REGISTROS[registro]},
                                 {"role": "user", "content": texto}]).strip()
