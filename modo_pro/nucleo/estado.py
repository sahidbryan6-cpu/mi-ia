"""Estado de una tarea guardado en disco después de cada paso, para poder reanudarla.

Si la PC se apaga, Ollama se cierra o se acaba el tiempo, `ModoPro.reanudar(id)` sigue desde
el último paso terminado en lugar de empezar de cero.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path


def ahora() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


@dataclass
class EstadoTarea:
    pedido: str
    proyecto: str = ""
    area: str = ""
    id: str = field(default_factory=lambda: dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6])
    fase: str = "entender"
    plan: dict | None = None
    pasos_hechos: list[int] = field(default_factory=list)
    resultados: dict[str, dict] = field(default_factory=dict)
    archivos_cambiados: list[str] = field(default_factory=list)
    llamadas_llm: int = 0
    segundos: float = 0.0
    terminado: bool = False
    informe: dict | None = None
    creado: str = field(default_factory=ahora)
    actualizado: str = field(default_factory=ahora)

    def guardar(self, carpeta: str | Path) -> Path:
        carpeta = Path(carpeta)
        carpeta.mkdir(parents=True, exist_ok=True)
        self.actualizado = ahora()
        destino = carpeta / f"{self.id}.json"
        tmp = destino.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, destino)
        return destino

    @classmethod
    def cargar(cls, carpeta: str | Path, id_: str) -> "EstadoTarea":
        datos = json.loads((Path(carpeta) / f"{id_}.json").read_text(encoding="utf-8"))
        return cls(**{k: v for k, v in datos.items() if k in cls.__dataclass_fields__})

    @staticmethod
    def listar(carpeta: str | Path) -> list[dict]:
        carpeta = Path(carpeta)
        if not carpeta.exists():
            return []
        salida = []
        for p in sorted(carpeta.glob("*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            salida.append({"id": d["id"], "pedido": d["pedido"][:80], "fase": d["fase"], "terminado": d["terminado"],
                           "actualizado": d["actualizado"]})
        return salida
