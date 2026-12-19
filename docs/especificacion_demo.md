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

## El agente del recorrido (desde el 19/12/2026)

Página **`/agente`** de la plataforma (`apps/plataforma/faena/agente_recorrido.py`). El jefe de terreno elige la fecha,
graba o sube el video, y ve en vivo cada paso del agente y el resultado por partida.

**Cómo trabaja.** Un LLM en Amazon Bedrock (Nova Pro) decide qué herramientas usar y en qué orden:

| Herramienta | Qué hace | Quién calcula |
|---|---|---|
| `ver_plan` | Partidas activas de la semana según `gantt.csv`, con sus materiales y lo comprado por OC | Python |
| `preparar_fotogramas` | Una foto cada N segundos del video (máximo 300); el agente elige N según el largo | Python |
| `analizar_fotogramas` | Nova Pro mira cada foto y responde con un **vocabulario cerrado** de familias, con formato forzado (tool use), cantidad, evidencia y confianza | Modelo de visión; Python valida y descarta lo que no cumple |
| `verificar_material` | **Segunda opinión ciega**: Qwen3 VL analiza la foto completa sin saber qué se busca; se confirma solo si también lo ve, y entonces Qwen cuenta esa familia por filas × capas | Modelo; Python compara |
| `informe_final` | Junta las vistas **sin sumar tomas repetidas** (máximo de una sola foto) y arma el resultado por partida. Antes de cerrar exige segunda opinión de todo material esperado que se dio por visto | Python (`obra_corinto.py`) |

**Resultado por partida:** Está · Está, tipo por confirmar · Revisar · No observado, con lo contado, lo comprado por OC
y la foto de evidencia. Lo visto que no corresponde a la semana va aparte.

**Reglas que el código hace cumplir:**
- La visión solo puede nombrar familias del catálogo, algunos materiales comunes fuera del catálogo (yeso-cartón, tubos
  de PVC, madera elaborada) u "otro". No puede inventar códigos ni marcas.
- Una cámara no distingue medidas: si una familia corresponde a varios materiales esperados (por ejemplo, 5 perfiles de
  acero), queda "tipo por confirmar" y no se reparte la cantidad.
- Lo que se mide en m3 o kg (hormigón, áridos, malla ACMA) se confirma presente, pero nunca se informa una cantidad contada.
- Confianza bajo 0,7 queda "Revisar". "No observado" significa que no apareció en el video, no que falte.
- Cada herramienta queda en `eventos` (encadenado por hash). Tope por recorrido (`FAENA_AGENTE_MAX_USD`, US$ 3) y tope mensual.
- Respaldo: modo "Secuencia fija" con las mismas herramientas en orden fijo, rotulado.

**Prueba de visión del 19/12/2026** (`scripts/evaluar_vision.py`, 10 fotos reales: patio con fierro, ladrillo, pino y sacos;
bodega con unos 30 sacos y bidones; 3 cuadros de un piso en obra; 5 interiores de oficina vacíos). Etiquetas a ojo de
Claude en `docs/vision_etiquetas_prueba.json`, por validar con conteo humano.

| Modelo | Aciertos | No vistos | Inventados | Sacos en bodega (≈30) | Sacos en patio (≈6) | US$ por 10 fotos |
|---|---:|---:|---:|---:|---:|---:|
| Nova Pro | 10 | 0 | 0 | 12 | 3 | 0,034 |
| Nova 2 Lite | 9 | 1 | 2 | 30 | 12 | 0,013 |
| Qwen3 VL 235B | 9 | 1 | 2 | 28 | 5 | 0,017 |
| Gemma 3 27B | 9 | 1 | 3 | 20 | 5 | 0,005 |

Por eso el agente usa **Nova Pro para identificar** (no inventó nada y separó el fierro de los perfiles) y **Qwen3 VL para la
segunda opinión ciega y el conteo** de lo confirmado (en el conteo enfocado dio 24 sacos en bodega y 6 en el patio).
Ningún modelo inventó materiales en los interiores vacíos después de los ajustes (salvo Gemma, que no se usa).

El fierro (barras de enfierradura) no está en el catálogo de la obra, así que se reporta aparte como "fierro_barras"
y ya no se confunde con perfiles o planchas. Las fotos vacías se responden vacías, y "otro material" sin decir qué es se descarta.

**Primera prueba (19/12/2026),** con el único video real disponible (4 s, 478×358 px, interior de obra):
- El agente corrió de punta a punta por unos US$ 0,035: vio los perfiles de acero y los sacos, no inventó ladrillo ni
  plancha de acero, y dejó aparte las planchas de yeso-cartón, la madera y los tubos de PVC.
- Nova Lite inventaba materiales (ladrillo, áridos, sacos de mortero y cemento a la vez); Nova 2 Lite y Nova Pro, menos.
- Preguntarle a un modelo "¿hay X en la foto?" hace que diga que sí; por eso la segunda opinión es ciega.
- Los conteos son estimaciones del modelo (en una foto contó 12 a 20 sacos donde se ven más). **Falta medir aciertos
  con un set de fotos reales con conteo humano.**

## Qué falta

- Un set de prueba: 15 a 30 fotos o videos reales de obra, con lo que hay y cuántos, para medir aciertos.
- Contar material apilado con precisión (hoy es estimado).
- Last Planner más allá del plan semanal (restricciones, compromisos): por definir con Fernando.
- Claude en Bedrock no está habilitado en la cuenta (falta el formulario de caso de uso de Anthropic en la consola).
- Vision local (`apps/vision`) sigue aparte: el agente usa solo Bedrock.

## Pendiente de definir

- **Last Planner:** hoy el agente usa el plan semanal sacado de la Gantt. Si se muestran también restricciones o compromisos, lo define Fernando.
- **Fecha real de inicio de la obra:** la Gantt usa el 04/01/2027 de forma provisional.

## Fuera del alcance por ahora

Compras y órdenes de compra, cotizaciones, proveedores, plata parada y arriendos, cámaras fijas, WhatsApp, control presupuestario (costo real, SPI y CPI), valor ganado, remuneraciones y gastos generales. El código de esas partes sigue en el repo, pero el demo no lo usa.
