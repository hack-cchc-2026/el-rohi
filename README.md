# FAENA · Agente de recorrido de obra

**Hackathon CChC 2026 · track "Agentes para La Obra"**

El jefe de terreno recorre la obra con la cámara del celular. Con lo que ve, el agente de IA de FAENA:

1. **identifica** los materiales,
2. los **asigna a su partida** del presupuesto,
3. dice si cada material **está o no está** según lo que toca esta semana en la carta Gantt y el plan semanal,
4. y los **cuenta**.

El jefe de terreno no llena planillas ni cambia lo que ya hace: graba el recorrido y recibe el resultado por partida, con la evidencia.

> **Obra del demo:** Obra Corinto, un galpón de albañilería y cubiertas (Lote 2). Presupuesto de $288.933.514 y plazo de 6 meses.
> Especificación completa: [`docs/especificacion_demo.md`](docs/especificacion_demo.md).

---

## 1. Qué es el agente

Es un **agente**, no una pantalla de datos. El LLM decide qué herramientas usar y en qué orden; Python hace los cálculos; cada paso queda registrado.

| El agente… | Cómo |
|---|---|
| **Percibe** | El video o las fotos del recorrido, la fecha y los datos de la obra (`datos/`). |
| **Planifica** | Decide qué partidas revisar hoy (Gantt y plan semanal) y qué materiales buscar en cada una. |
| **Actúa** | Llama a las herramientas de visión, conteo y comparación. |
| **Evalúa y se corrige** | Si la visión duda o la cobertura del video no alcanza, lo dice o pide otra toma. No adivina. |
| **Informa** | Explica el resultado por partida, con foto, fecha y hora. Informa diferencias; no acusa. |

Reglas que no se negocian:
- **Nunca inventa** materiales, cantidades ni fechas. Todo sale de `datos/` o de lo que la visión vio, con evidencia.
- **El LLM interpreta y explica; Python calcula** (esperado, detectado, diferencias).
- **Una predicción de un modelo no es un conteo verificado.** Se rotula como estimada.
- Toda llamada a una herramienta queda en un registro auditable de solo agregar, encadenado por hash.

## 2. Cómo debe funcionar (flujo objetivo)

```
 Fecha del recorrido ─► gantt.csv ─► partidas activas esta semana (plan semanal)
                                            │
                       material_partida.csv ▼
                                     materiales esperados y cantidades (OC)
                                            │
 Video o fotos del celular ─► visión ─► materiales detectados y conteo, con evidencia
                                            │
                                  Python compara ▼
                    por partida: esperado · detectado (sí/no) · contado · esperado según OC
                                            │
                                    El agente explica ▼
                     resultado por partida + fotos + qué revisar
```

**Entradas**
- Video o fotos del recorrido, tomados con el celular (página `/camara` de la plataforma).
- `datos/gantt.csv`: qué partidas tocan según la fecha.
- `datos/partidas.csv`: el presupuesto (ítems, unidades y cantidades).
- `datos/material_partida.csv`: qué materiales pertenecen a cada partida, con sus cantidades compradas por OC.
- `datos/materiales.csv`: los 41 materiales que el agente debe reconocer.

**Salidas**
- Para cada partida activa: material esperado, detectado (sí/no), cantidad contada y cantidad esperada según las OC.
- La evidencia de cada fila: la foto, la fecha y la hora.
- Lo que no se pudo verificar, por ejemplo una zona que el video no cubrió, rotulado como tal.

## 3. Qué existe hoy y qué falta

Revisado en el código el 19/12/2026.

| Pieza | Estado | Dónde |
|---|---|---|
| Datos de la obra: materiales, partidas, vínculo material-partida y carta Gantt | ✅ Existe | [`datos/`](datos/README.md) |
| Cámara del iPhone: graba el recorrido y lo sube a la plataforma por la wifi, con código de acceso | ✅ Existe | `apps/plataforma/web/camara.html` · [`docs/camara_iphone.md`](docs/camara_iphone.md) |
| Inventario por video: toma cuadros, los asigna a salas leyendo carteles, cuenta con un modelo de visión y compara contra un recorrido base | ✅ Existe | `apps/plataforma/faena/inventario_video.py` |
| Visión en la nube con Amazon Bedrock (Nova Lite por defecto) o Claude, con tope de gasto mensual | ✅ Existe, se activa a mano | `FAENA_VISION_PROVEEDOR=bedrock` · `apps/vision/bedrock_real.py` |
| Visión local sin costo: Grounding DINO, SAM, YOLO y CLIP, con Nova Pro como árbitro cuando DINO y CLIP no coinciden | ✅ Existe | `apps/vision/identificacion.py` |
| Dataset Studio: catálogo de materiales, anotación y conteo humano ciego para medir los modelos | ✅ Existe | `apps/studio` |
| Registro auditable encadenado por hash | ✅ Existe | `apps/plataforma/faena/eventos.py` |
| **Agente del recorrido**: un LLM que planifica con herramientas de recorrido (hoy el recorrido es un flujo fijo, y el agente LLM existente solo tiene herramientas de abastecimiento) | ❌ Falta | — |
| Comparar contra las partidas activas según la Gantt, en vez de contra el recorrido base | ❌ Falta | — |
| Resultado por partida: esperado, detectado, contado y esperado según OC | ❌ Falta | — |
| Reconocer específicamente los 41 materiales de la obra | ❌ Falta | ver sección 4 |
| Last Planner: plan semanal sacado de la Gantt | ❌ Falta, pendiente de definir con Fernando | — |
| Medir la precisión contra conteos humanos | ❌ Nunca se ha medido | [`docs/ESTADO.md`](docs/ESTADO.md) |

En modo demo, que es como arranca por defecto, la visión de la plataforma **no mira el video**: devuelve respuestas de ejemplo y se rotula «MODO DEMO – sin IA».

## 4. Conocimiento visual y entrenamiento (plan)

Hoy **no hay ningún modelo entrenado ni ajustado** para esta obra: todos son preentrenados y se usan tal cual. El único ajuste (`apps/vision/piloto.py`) usó una foto y se evaluó sobre esa misma foto, así que no mide nada.

Plan propuesto, en este orden:
1. **Lista cerrada de los 41 materiales.** Dar a Vision y a Bedrock el vocabulario exacto de `materiales.csv` (nombres, sinónimos chilenos y cómo se ven), en vez de categorías genéricas. No requiere entrenar.
2. **Fotos de referencia.** Usar las fotos etiquetadas en Dataset Studio como ejemplos para cada material, priorizando ladrillo, cemento, malla ACMA, perfiles de acero, hormigón y paneles.
3. **Medir.** Comparar lo que cuentan los modelos con los conteos humanos ciegos de Studio, en fotos de días y ángulos distintos.
4. **Ajustar solo si hace falta.** Si con 1 a 3 no alcanza, ajustar un detector con esas fotos etiquetadas, separando las de entrenamiento de las de prueba por escena. Lo más difícil es contar material apilado.

## 5. Modelos en AWS

> **Pendiente.** Joaquín está evaluando qué modelo o modelos de Amazon Bedrock usar, y para qué parte: planificar, identificar y contar.

| Rol | Modelo | Por qué | Costo aproximado |
|---|---|---|---|
| Agente (planifica y explica) | _por definir_ | | |
| Identificación de materiales | _por definir_ (hoy: Nova Lite por defecto) | | |
| Conteo y árbitro | _por definir_ (hoy: Nova Pro en Vision) | | |

## 6. Cómo correrlo

Requisitos: macOS o Linux, [uv](https://docs.astral.sh/uv/) y Python 3.11 y 3.12 (uv los instala).

```bash
scripts/descargar_modelos.sh --desde /ruta/a/una/copia/de/Vision/modelo
python3 iniciar.py            # o doble clic en "Iniciar FAENA.command"
```

El lanzador abre http://127.0.0.1:8875/ y **siempre arranca en modo demo**: sin IA de pago y sin claves en el entorno. Todo escucha solo en `127.0.0.1`.

**Recorrido con el iPhone**, en la misma wifi:

```bash
cd apps/plataforma
FAENA_PLATAFORMA_LAN=1 FAENA_PORT=8874 .venv/bin/python run.py --demo
```

Abre `http://127.0.0.1:8874/inventario` en el Mac y escanea el QR con el iPhone. Los pasos completos están en [`docs/camara_iphone.md`](docs/camara_iphone.md).

**Visión real:** copia `.env.example` (en la raíz) como `apps/plataforma/.env` y define `FAENA_VISION_PROVEEDOR=bedrock` (credenciales AWS de la cadena normal de boto3) y `FAENA_IA_TOPE_MES_USD`. Nunca subas `.env` a git.

**Carta Gantt** con otra fecha de inicio: `python scripts/generar_gantt.py --inicio AAAA-MM-DD`.

**Tests:** `scripts/correr_tests.sh` (plataforma, Studio y Vision) y `python -m unittest scripts/test_generar_gantt.py`.

---

## Repositorio

### Las tres aplicaciones

| App | Carpeta | Puerto (lanzador) | Qué hace |
|---|---|---|---|
| **Vision** (portada) | `apps/vision` | 8875 | Detección local en fotos y videos con Grounding DINO, SAM, YOLO y CLIP. Sin costo, en CPU |
| **Plataforma** | `apps/plataforma` | 8874 | Cámara del recorrido, inventario por video y registro auditable. También trae el agente de abastecimiento (compras, plata parada), que queda fuera del demo |
| **Dataset Studio** | `apps/studio` | 8876 | Catálogo de materiales, anotación y conteo humano ciego, comparación de modelos contra la referencia humana |

`apps/studio/puente.py` lleva las vistas clave de Vision a Studio **como propuestas**, nunca como etiquetas humanas. Cada app también se puede iniciar sola: `apps/plataforma/run.py --demo`, `apps/vision/app.py` y `apps/studio/run.py`. Para reutilizar entornos existentes: `FAENA_PY_VISION`, `FAENA_PY_STUDIO` y `FAENA_PY_PLATAFORMA`.

### Estructura

```
datos/            materiales, partidas, vínculo material-partida y carta Gantt de la Obra Corinto
apps/plataforma   cámara del recorrido, inventario por video, agente, panel web, tests
apps/vision       detector, identificación, conteo, seguimiento, Bedrock, portal, tests (modelo/ se descarga)
apps/studio       API de dataset, anotador, conteo ciego, comparación, catálogo, puente, tests
docs/             especificación del demo, estado, cámara del iPhone, modelos y licencias, docs de cada app
scripts/          descargar modelos, generar la carta Gantt, preparar el dataset de ladrillos, correr tests
```

### Fuera del alcance del demo

Compras y órdenes de compra, cotizaciones, plata parada y arriendos, cámaras fijas, WhatsApp y control presupuestario. El código sigue en `apps/plataforma`; el detalle está en [`docs/ESTADO.md`](docs/ESTADO.md).

### Reglas del proyecto

1. Sin gasto por defecto: toda llamada a un proveedor de pago se activa explícitamente y tiene tope.
2. Una predicción de un modelo **nunca** vale como conteo humano ni valida un dato; tampoco mueve stock.
3. No se suben a git fotos de obra, videos, bases de datos, pesos de modelos ni credenciales (ver `.gitignore`).
4. Los servidores escuchan solo en este equipo (`127.0.0.1`), salvo que se active algo explícitamente.
5. Colaboración: ramas `fernando/…` y `joaquin/…`, y PR a `main` ([`AGENTS.md`](AGENTS.md)).

Modelos y licencias: [`docs/MODELOS_Y_LICENCIAS.md`](docs/MODELOS_Y_LICENCIAS.md). YOLO tiene licencia AGPL-3.0; hay que revisarla antes de un uso comercial.
