"""¿Preguntar o hacer? Saber cuándo una pregunta ahorra trabajo y cuándo solo estorba.

Regla del método (la misma que sigue un asistente profesional):
- Si el pedido es claro, o equivocarse cuesta poco y se puede rehacer rápido: se hace, diciendo qué se supuso.
- Si falta un dato que cambia todo el resultado y equivocarse cuesta mucho (enviar, borrar, publicar, un trabajo
  largo): se pregunta UNA sola cosa, la más importante.
- Nunca se pregunta lo que se puede averiguar leyendo los archivos, la memoria o la conversación.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

VAGO = re.compile(r"^\s*(hazlo|haz eso|arr[eé]glalo|c[aá]mbialo|ponlo|eso|lo de antes|lo mismo|otra vez|sigue|contin[uú]a)\s*[.!?]*\s*$", re.I)
ENVIAR = re.compile(r"\b(manda|env[ií]a|envia|mándale|mandale|responde)\b.*\b(correo|mail|mensaje|whatsapp)\b", re.I)
DESTINATARIO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|\ba\s+(mi\s+)?[A-ZÁÉÍÓÚ][a-záéíóúñ]+|\b(al|a la|a mi)\s+(profe|profesor|maestr[oa]|jefe|cliente|mam[aá]|pap[aá])", re.I)
BORRAR_TODO = re.compile(r"\b(borra|elimina|limpia|formatea)\b.*\b(todo|todos|todas|completo|completa)\b", re.I)
PROGRAMAR = re.compile(r"\b(todos los d[ií]as|cada (semana|d[ií]a|lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo|hora)|recu[eé]rdame|programa(r)? una tarea)\b", re.I)
HORA = re.compile(r"\b(\d{1,2})(:\d{2})?\s*(am|pm|a\.\s?m\.|p\.\s?m\.|hrs?|horas)?\b|\b(mañana|tarde|noche|mediod[ií]a)\b", re.I)
PUBLICAR = re.compile(r"\b(publica|sube|push|despliega)\b", re.I)
DOCUMENTO = re.compile(r"\b(informe|reporte|ensayo|documento|trabajo escrito)\b", re.I)
FORMATO = re.compile(r"\b(word|docx|pdf|markdown|md|google docs|correo|texto|excel|xlsx|csv|hoja de c[aá]lculo|powerpoint|"
                     r"pptx|presentaci[oó]n|html|p[aá]gina web|json|png|imagen|python|\.py|programa|script|c[oó]digo)\b", re.I)


@dataclass
class Decision:
    preguntar: bool
    pregunta: str = ""
    supuesto: str = ""


def decidir(pedido: str, hay_contexto: bool = False) -> Decision:
    p = pedido.strip()
    if VAGO.match(p) and not hay_contexto:
        return Decision(True, "¿Qué quieres que haga exactamente? No tengo claro a qué te refieres.")
    if ENVIAR.search(p) and not DESTINATARIO.search(p):
        return Decision(True, "¿A quién se lo mando? (nombre o correo)")
    if BORRAR_TODO.search(p):
        return Decision(True, "Borrar todo no se puede deshacer. ¿Qué carpeta o archivos exactamente?")
    if PROGRAMAR.search(p) and not HORA.search(p):
        return Decision(True, "¿A qué hora lo hago?")
    if PUBLICAR.search(p) and re.search(r"\b(github|internet|web|servidor)\b", p, re.I) and not re.search(r"\b(repo|repositorio|rama|branch)\b", p, re.I):
        return Decision(False, supuesto="Preparo todo y te pido confirmación antes de publicar (no se puede deshacer).")
    if DOCUMENTO.search(p) and not FORMATO.search(p):
        return Decision(False, supuesto="Lo hago en Word (.docx) porque no dijiste el formato; si lo quieres en otro, dime.")
    return Decision(False)
