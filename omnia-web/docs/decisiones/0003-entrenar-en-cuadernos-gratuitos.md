# 0003 · Entrenar en cuadernos gratuitos con GPU, no en el equipo personal

**Contexto.** En una laptop de 16 GB con programas abiertos, el entrenamiento llenó la RAM y congeló el
equipo. Con lote 4, un vigilante tuvo que detenerlo a los 5 minutos (0.8 GB libres).

**Decisión.** El entrenamiento se hace en un cuaderno gratuito con GPU: `entrenamiento/omnia_colab.ipynb`
y el paquete de `python entrenamiento/entrenar_local.py colab`. El equipo personal solo exporta
(`entrenar_local.py exportar --punto …`). Si alguna vez se entrena en local, debe correr un vigilante
de RAM que lo detenga con menos de 1 GB libre.

**Consecuencias.** Depende de la cuota gratuita de GPU. La alternativa documentada es entrenar menos
pasos por sesión y reanudar desde el punto de control.

**Revisores.** Responsable del proyecto · fecha 2026-12-14.
