---
name: llave-y-caja
description: Usar Mi IA desde fuera de casa de forma segura: la PC es la llave (Ollama, Qwen y el cerebro), la caja guarda los datos cifrados y un túnel seguro conecta la página. Úsala para configurar, revisar o explicar el acceso remoto, el respaldo cifrado o el PIN.
palabras: [desde el celular, fuera de casa, acceso remoto, llave, caja, tunel, tailscale, cloudflare, respaldo cifrado, pin]
license: Propia de Mi IA (escrita desde cero; uso libre)
---

# Llave y caja

- **La llave es la PC del usuario:** Ollama, Qwen, `cerebro.py`, el modo profesional y la clave de cifrado. El cerebro nunca sale de ahí.
- **La caja son los datos:** memoria, conversaciones, tareas y habilidades del usuario, **cifrados** con AES-256-GCM. Sin la llave son ilegibles, aunque estén en la nube.
- **La puerta es un túnel:** Tailscale (privado, solo dispositivos del usuario) o Cloudflare Tunnel (dirección pública con inicio de sesión). La PC abre la conexión hacia afuera; no se abren puertos.

## Reglas que nunca se rompen

1. **Ollama nunca se expone a internet.** Queda en 127.0.0.1. Solo el servidor de Mi IA (puerto 8765), con token, pasa por el túnel.
2. **Acciones peligrosas desde fuera piden PIN:** borrar, publicar, enviar, instalar.
3. **La clave de cifrado nunca sale de la PC** ni se sube a la caja.
4. Si se pierde la clave, los datos de la caja no se pueden recuperar. Por eso el respaldo de la clave se guarda en una USB o se imprime.

## Comandos

| Comando | Qué hace |
|---|---|
| `/llave` | Estado: Ollama (y si está expuesto), PIN, túnel e instrucciones |
| `/caja guardar` | Cifra y copia los datos a la carpeta de la caja |
| `/caja restaurar` | Trae y descifra los datos (por ejemplo, en una PC nueva con la misma clave). Pide permiso y conserva los cambios locales más nuevos |
| `/caja estado` | Versión, fecha y si la caja se abre con esta llave |
| `/llave respaldo <frase>` | Texto de respaldo de la clave, protegido con la frase (mínimo 12 caracteres). Solo desde la PC |
| `/llave pin` | Cambia el PIN para acciones peligrosas desde fuera |
| `/llave token` | Crea un token nuevo para el celular (invalida el anterior). Solo desde la PC |

## Respaldo automático de la caja

Si el usuario pide "guarda la caja todos los días", usa `programar_tarea` con `pedido` exactamente `/caja guardar` y `cuando`
por ejemplo `diario 23:00`. Esa tarea no usa el modelo: solo cifra y copia lo que cambió. Requiere que el usuario haya hecho
`/caja guardar` a mano una vez (así recibe el aviso de respaldar la clave).

## Configurar el túnel (resumen)

- **Tailscale (recomendado para empezar):** instalar en la PC y en el celular con la misma cuenta. Una sola vez, en una terminal de administrador de la PC: `tailscale serve --bg 8765` (la primera vez da un enlace para activar HTTPS en la red). La página queda en `https://<pc>.<red>.ts.net`, solo para tus dispositivos, y sigue activa después de reiniciar. **Nunca** `tailscale funnel` (eso la abre a todo internet).
- **Cloudflare Tunnel:** `cloudflared tunnel --url http://127.0.0.1:8765` da una dirección temporal. Para una fija y con inicio de sesión, hace falta una cuenta gratuita de Cloudflare.

## Si algo falla

- Página "desconectada": la PC está apagada o dormida, o sin internet. Configura Windows para no suspenderse con la corriente conectada.
- "Token inválido": crea uno nuevo con `/llave token` desde la PC.
- La caja no descifra: la clave no es la misma con la que se cifró. En la PC nueva, importa el respaldo de la clave.
- `/llave` dice "PELIGRO" en Ollama: quita la variable `OLLAMA_HOST=0.0.0.0` y reinicia Ollama.
