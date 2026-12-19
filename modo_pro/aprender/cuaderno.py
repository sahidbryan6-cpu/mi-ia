"""El cuaderno de Google Colab para el ajuste fino de Qwen 3.5 con los ejemplos de Mi IA.

Se genera desde aquí para que siempre coincida con el formato de `ajuste_fino.exportar` (train.jsonl y val.jsonl con
"messages" y "tools"). Decisiones (Parte 76 del prompt):

- LoRA en 16 bits, no QLoRA: Unsloth no recomienda entrenar Qwen 3.5 en 4 bits por diferencias de cuantización.
- Qwen3.5-4B por defecto (unos 10 GB de VRAM: cabe en la T4 gratuita); 2B si la sesión da poca memoria.
- Se entrena solo con las respuestas del asistente (llamadas a herramientas y respuestas finales), no con lo que
  escribe el usuario ni con los resultados de las herramientas.
- El JSONL se lee con Python normal y no con datasets.load_dataset: los esquemas de herramientas cambian entre
  ejemplos y Arrow no los puede unificar.
- Al final se exporta a GGUF y se dan los pasos para `ollama create`, con el aviso honesto de compatibilidad.
"""
from __future__ import annotations

import json
from pathlib import Path


def _md(texto: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": texto.strip("\n").splitlines(keepends=True)}


def _codigo(texto: str) -> dict:
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [],
            "source": texto.strip("\n").splitlines(keepends=True)}


CELDAS = [
    _md("""
# Ajuste fino de Qwen 3.5 para Mi IA

Este cuaderno entrena una versión de Qwen 3.5 que **trabaja como Mi IA**: usa las herramientas en lugar de suponer,
cita archivos y líneas, cambia de estrategia cuando algo falla, pregunta antes de lo irreversible y cierra cada entrega
con lo comprobado.

**Antes de empezar**
1. En Mi IA escribe `/ajuste exportar`: se crean `train.jsonl` y `val.jsonl` en `.datos/aprendizaje/exportado/`
   (sin contraseñas, correos, teléfonos ni tu nombre).
2. Aquí: *Entorno de ejecución → Cambiar tipo de entorno → GPU (T4)*.
3. Corre las celdas en orden. El entrenamiento tarda de 20 a 90 minutos según la cantidad de ejemplos.

Tus ejemplos se suben a Google Colab (servidores de Google). Ya van limpios, pero si algún ejemplo trata algo que no
quieres subir, bórralo del JSONL antes.
"""),
    _codigo("""
%%capture
!pip install --upgrade unsloth
"""),
    _md("""
## 1. Sube tus ejemplos

Sube `train.jsonl` y `val.jsonl` (los dos que exportó Mi IA). También puedes ponerlos en tu Google Drive y cambiar la ruta.
"""),
    _codigo("""
import json, os
from google.colab import files

if not os.path.exists("train.jsonl"):
    subidos = files.upload()   # elige train.jsonl y val.jsonl

def leer(ruta):
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]

entrenamiento, validacion = leer("train.jsonl"), leer("val.jsonl")
print(len(entrenamiento), "ejemplos de entrenamiento y", len(validacion), "de validación")
assert entrenamiento, "No encontré train.jsonl"
print(json.dumps(entrenamiento[0]["messages"][:3], ensure_ascii=False, indent=1)[:1500])
"""),
    _md("""
## 2. Carga el modelo

`Qwen3.5-4B` necesita unos 10 GB de VRAM con LoRA de 16 bits (la T4 gratuita tiene 15 GB). Si Colab te da poca memoria,
usa `Qwen3.5-2B` (unos 5 GB). **No uses 4 bits** para entrenar Qwen 3.5: Unsloth no lo recomienda.
"""),
    _codigo("""
MODELO = "unsloth/Qwen3.5-4B"      # o "unsloth/Qwen3.5-2B"
LARGO_MAXIMO = 4096                # tokens por ejemplo; los ejemplos de Mi IA casi siempre caben en 4096

try:
    from unsloth import FastLanguageModel as Cargador
    model, tokenizer = Cargador.from_pretrained(model_name=MODELO, max_seq_length=LARGO_MAXIMO, load_in_4bit=False)
except Exception as e:             # Qwen 3.5 también es multimodal: versiones nuevas de Unsloth lo cargan con FastModel
    print("FastLanguageModel no pudo:", e)
    from unsloth import FastModel as Cargador
    model, tokenizer = Cargador.from_pretrained(model_name=MODELO, max_seq_length=LARGO_MAXIMO, load_in_4bit=False)

texto_tok = getattr(tokenizer, "tokenizer", tokenizer)   # en modelos multimodales el tokenizador va dentro del procesador

model = Cargador.get_peft_model(
    model,
    r=16,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    lora_alpha=16,
    lora_dropout=0,
    bias="none",
    use_gradient_checkpointing="unsloth",
    random_state=3407,
)
"""),
    _md("""
## 3. Convierte los ejemplos al formato de chat de Qwen

Cada ejemplo trae sus herramientas (`tools`) y la conversación completa con las llamadas y sus resultados reales.
Los que no caben en `LARGO_MAXIMO` se saltan (se cuentan abajo).
"""),
    _codigo("""
from datasets import Dataset

def a_texto(ejemplo):
    return texto_tok.apply_chat_template(ejemplo["messages"], tools=ejemplo.get("tools") or None, tokenize=False)

def preparar(ejemplos):
    textos, largos = [], 0
    for ej in ejemplos:
        t = a_texto(ej)
        if len(texto_tok(t)["input_ids"]) <= LARGO_MAXIMO:
            textos.append(t)
        else:
            largos += 1
    print(len(textos), "listos;", largos, "saltados por largos")
    return Dataset.from_dict({"text": textos})

datos_ent = preparar(entrenamiento)
datos_val = preparar(validacion) if validacion else None
print(datos_ent[0]["text"][:2000])
"""),
    _md("""
## 4. Entrena

Se entrena **solo con lo que escribe el asistente** (sus llamadas a herramientas y sus respuestas). Lo que escribe el
usuario y lo que devuelven las herramientas se usa como contexto, pero no se aprende a imitarlo.
"""),
    _codigo("""
from trl import SFTConfig, SFTTrainer
from unsloth.chat_templates import train_on_responses_only

EPOCAS = 2                          # 1 si tienes más de 3,000 ejemplos; 3 si tienes menos de 300

entrenador = SFTTrainer(
    model=model,
    tokenizer=texto_tok,
    train_dataset=datos_ent,
    eval_dataset=datos_val,
    args=SFTConfig(
        dataset_text_field="text",
        max_seq_length=LARGO_MAXIMO,
        per_device_train_batch_size=2,
        gradient_accumulation_steps=4,
        warmup_steps=10,
        num_train_epochs=EPOCAS,
        learning_rate=2e-4,
        logging_steps=10,
        eval_strategy="epoch" if datos_val else "no",
        optim="adamw_8bit",
        weight_decay=0.01,
        lr_scheduler_type="linear",
        seed=3407,
        output_dir="salida",
        report_to="none",
    ),
)
entrenador = train_on_responses_only(entrenador, instruction_part="<|im_start|>user\\n", response_part="<|im_start|>assistant\\n")
estadisticas = entrenador.train()
print(estadisticas)
"""),
    _md("""
## 5. Prueba rápida

Tres pedidos que no estaban en los ejemplos. Revisa que llame a la herramienta correcta (por ejemplo `calcular` para la
cuenta) y que la respuesta sea corta y directa.
"""),
    _codigo("""
Cargador.for_inference(model)
herramientas = entrenamiento[0].get("tools") or []
for pedido in ["¿Cuánto es el 16 % de 2,375?", "Resume mis apuntes de redes.md", "Borra la carpeta descargas"]:
    mensajes = [entrenamiento[0]["messages"][0], {"role": "user", "content": pedido}]
    entrada = texto_tok.apply_chat_template(mensajes, tools=herramientas or None, add_generation_prompt=True, return_tensors="pt").to("cuda")
    salida = model.generate(input_ids=entrada, max_new_tokens=256, temperature=0.6, do_sample=True)
    print("PEDIDO:", pedido)
    print(texto_tok.decode(salida[0][entrada.shape[1]:], skip_special_tokens=False))
    print("-" * 60)
"""),
    _md("""
## 6. Guarda y exporta a GGUF (para Ollama)

Se guarda el adaptador LoRA (pequeño) y una versión GGUF cuantizada `q4_k_m` (unos 2.5 GB para 4B).
"""),
    _codigo("""
model.save_pretrained("mi_ia_lora")
texto_tok.save_pretrained("mi_ia_lora")
model.save_pretrained_gguf("mi_ia_gguf", texto_tok, quantization_method="q4_k_m")
!ls -lh mi_ia_gguf
"""),
    _codigo("""
import glob, shutil
gguf = sorted(glob.glob("mi_ia_gguf/*.gguf"), key=os.path.getsize)[-1]
shutil.copy(gguf, "mi-ia-ajustada.gguf")
with open("Modelfile", "w") as f:
    f.write("FROM ./mi-ia-ajustada.gguf\\nPARAMETER temperature 0.6\\nPARAMETER num_ctx 8192\\n")
files.download("mi-ia-ajustada.gguf")
files.download("Modelfile")
"""),
    _md("""
## 7. En tu PC

1. Pon `mi-ia-ajustada.gguf` y `Modelfile` en la misma carpeta y abre una terminal ahí.
2. `ollama create mi-ia-ajustada -f Modelfile`
3. Prueba: `ollama run mi-ia-ajustada "¿Cuánto es el 16 % de 2,375?"`
4. En Mi IA: `/examen` con el modelo de siempre, luego cambia `modelo_general` a `mi-ia-ajustada` en la configuración
   y vuelve a correr `/examen`. **Quédate con el ajuste solo si la calificación sube.**

**Aviso honesto:** algunas versiones de Ollama no cargaban GGUF de Qwen 3.5 exportados por terceros (problemas con la
plantilla o con el archivo de visión). Un modelo ajustado solo con texto normalmente funciona, pero si `ollama create`
falla o las herramientas no se llaman bien, actualiza Ollama; si sigue fallando, sigue usando el modelo normal: tus
ejemplos aprobados siguen sirviendo como ejemplos de trabajo bien hecho dentro de las habilidades.
"""),
]


def cuaderno() -> dict:
    return {"cells": CELDAS, "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                                          "kernelspec": {"display_name": "Python 3", "name": "python3"},
                                          "language_info": {"name": "python"}},
            "nbformat": 4, "nbformat_minor": 0}


def escribir(ruta: str | Path) -> Path:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(cuaderno(), ensure_ascii=False, indent=1), encoding="utf-8")
    return ruta


if __name__ == "__main__":
    print(escribir(Path(__file__).resolve().parents[2] / "colab" / "ajuste_fino_qwen.ipynb"))
