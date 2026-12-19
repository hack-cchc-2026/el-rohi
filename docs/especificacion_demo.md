# Especificación del demo: recorrido del jefe de terreno

Alcance fijado por Fernando el 19/12/2026. **El demo hace solo esto.** Todo lo demás queda fuera hasta que él diga otra cosa.

## Qué muestra el demo

El jefe de terreno recorre la obra con la cámara del celular, desde el inicio hasta el término de la obra. El recorrido está vinculado a las partidas del presupuesto, al Last Planner y a la carta Gantt. Con lo que ve la cámara, el agente de IA:

1. **Identifica** los materiales.
2. **Los asigna a su partida.**
3. Dice si cada material **está o no está** donde debería.
4. **Cuenta** cuántos hay.

La obra del demo se llama **Obra Corinto**: un galpón de albañilería y cubiertas (Lote 2 en el presupuesto y las OC). Todos los datos son sintéticos o de ejemplo; no hay información empresarial real.

## Flujo del recorrido

1. **Qué toca hoy.** Con la fecha del recorrido, la carta Gantt dice qué partidas están en ejecución o por empezar.
2. **Qué materiales se esperan.** `material_partida.csv` da los materiales de esas partidas y sus cantidades compradas.
3. **Recorrido con la cámara.** El jefe de terreno graba con el celular. No tiene que llenar nada.
4. **Visión.** El modelo identifica y cuenta los materiales en los cuadros del video.
5. **Cruce.** Python compara lo visto con lo esperado para cada partida: está, no está y cuántos hay. El LLM no calcula.
6. **Resultado.** El agente explica las diferencias por partida, con la evidencia (foto, fecha y hora). Informa, no acusa.

## Datos (`datos/`)

| Archivo | Qué es | Origen |
|---|---|---|
| `materiales.csv` | 41 materiales que el agente debe reconocer | Órdenes de compra del Lote 2 |
| `partidas.csv` | Presupuesto Lote 2: 106 líneas, promesa $288.933.514, plazo 6 meses | Presupuesto entregado por Fernando |
| `material_partida.csv` | Material ↔ partida, una fila por material y OC | Columna VG de las OC, más 3 partidas asignadas por Fernando |
| `gantt.csv` · `gantt.xlsx` · `gantt_project.xml` | Carta Gantt de 38 partidas, del 04/01/2027 al 01/07/2027 | Propuesta de Claude, aprobada por Fernando el 19/12/2026. La fecha de inicio es provisional |

El detalle de cada archivo, y de lo que se sacó y por qué, está en [`datos/README.md`](../datos/README.md). La Gantt se regenera con `python scripts/generar_gantt.py --inicio AAAA-MM-DD`.

## Qué ya existe y qué falta construir

**Ya existe en `main`:**
- Los datos de arriba.
- El recorrido por video (`apps/plataforma/faena/recorrido/recorrido.py`). Toma un cuadro cada N segundos, asigna cada cuadro a una zona leyendo carteles QR, pide un inventario a un modelo de visión (simulado, Anthropic o Bedrock Nova Lite) y lo cruza con un `esperado.json`.
- Detección local sin costo en `apps/vision` (Grounding DINO, SAM, YOLO y CLIP).
- El registro auditable de cada paso del agente (`faena/eventos.py`).

- Cámara del iPhone para el recorrido ([`camara_iphone.md`](camara_iphone.md)) y análisis de fotos y video con Bedrock (`apps/vision/bedrock_real.py`), traídos por Joaquín.

**Falta construir:**
- Que el recorrido lea `gantt.csv` y `material_partida.csv` para armar lo esperado de cada día, en vez del `esperado.json` fijo.
- El resultado agrupado por partida (está o no está, y cuántos), en la app y en el panel.
- Medir qué tan bien cuenta: la visión nunca se ha comparado con un conteo humano (ver [`ESTADO.md`](ESTADO.md)).

## Pendiente de definir

- **Last Planner:** qué se muestra en el demo, por ejemplo el plan semanal con las partidas comprometidas, o también las restricciones. Lo define Fernando.
- **Fecha real de inicio de la obra:** la Gantt usa el 04/01/2027 de forma provisional.

## Fuera del alcance por ahora

Compras y órdenes de compra, cotizaciones, proveedores, plata parada y arriendos, cámaras fijas, WhatsApp, control presupuestario (costo real, SPI y CPI), valor ganado, remuneraciones y gastos generales. El código de esas partes sigue en el repo, pero el demo no lo usa.
