"""La mente de Mi IA (versión 9): memoria de trabajo, recuerdos de lo que pasó, lecciones aprendidas y pendientes.

No es conciencia: es una forma ordenada de **acordarse** y de **pensar antes de actuar**. Antes de cada respuesta Mi IA
junta lo que sabe que importa para ese pedido (qué estaba haciendo, qué pasó la última vez que se habló de eso, qué
le corrigió el usuario, qué quedó pendiente) en un bloque corto que entra al mensaje de sistema. Después de cada
respuesta actualiza esas memorias. Así:

- no pierde el hilo cuando la conversación es larga (en la nube los turnos viejos se recortan; la memoria de trabajo no),
- no repite errores que el usuario ya corrigió,
- retoma lo que quedó pendiente en vez de olvidarlo,
- y puede contestar "¿te acuerdas de…?" con lo que realmente pasó.

Todo se guarda en la carpeta de datos (`mente/`), viaja cifrado en la caja y el usuario lo puede ver y borrar con
`/mente`, `/recuerdas`, `/lecciones`, `/pendientes` y `/mente olvida`.
"""
from .mente import Mente, Recuerdo  # noqa: F401
