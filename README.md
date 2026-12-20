# FAENA · Agente de recorrido de obra

**Hackathon CChC 2026 · track "Agentes para La Obra"**

El jefe de terreno recorre la obra con la cámara del celular. Con lo que ve, el agente de IA de FAENA:

1. **identifica** los materiales,
2. los **asigna a su partida** del presupuesto,
3. dice si cada material **está o no está** según lo que toca esta semana en la carta Gantt y el plan semanal,
4. y los **cuenta**.

El jefe de terreno no llena planillas ni cambia lo que ya hace: graba el recorrido y recibe el resultado por partida, con la evidencia.

> **Obra del demo:** Obra Corinto, un galpón de albañilería y cubiertas. Presupuesto de $288.933.514 y plazo de 6 meses.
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
| Visión en la nube con Amazon Bedrock (Nova Lite) o Claude, con tope de gasto mensual | ✅ Existe. En la plataforma es el proveedor **por defecto** (tope US$ 20 al mes); en Vision se autoriza video por video | `apps/plataforma/faena/config.py` · `apps/vision/bedrock_real.py` |
| Visión local sin costo: Grounding DINO, SAM, YOLO y CLIP, con Nova Pro como árbitro cuando DINO y CLIP no coinciden | ✅ Existe | `apps/vision/identificacion.py` |
| Dataset Studio: catálogo de materiales, anotación y conteo humano ciego para medir los modelos | ✅ Existe | `apps/studio` |
| Registro auditable encadenado por hash | ✅ Existe | `apps/plataforma/faena/eventos.py` |
| **Agente del recorrido**: Nova Pro planifica con 5 herramientas (plan semanal, fotos, visión, segunda opinión ciega e informe por partida) y se ve en vivo en `/agente` | ✅ Existe (19/12/2026) | `apps/plataforma/faena/agente_recorrido.py` · `obra_corinto.py` · `web/agente.html` |
| Cruce con las partidas activas del día o de la semana según la Gantt: por material, si está, cuánto se contó y cuánto se compró por OC | ✅ Existe en Vision (flujo fijo, PR 7) | `apps/vision/corinto.py` |
| Reconocer específicamente los 41 materiales de la obra | 🟡 Empezado: Bedrock recibe el catálogo y hasta 4 fotos de Studio, pero en la prueba del 19/12 inventó un material (ver abajo) | `apps/vision/bedrock_real.py` · sección 4 |
| Last Planner: plan semanal sacado de la Gantt | 🟡 Solo el plan semanal, sin restricciones ni lookahead | `apps/vision/corinto.py` › `plan(..., semana=True)` |
| Medir la precisión contra conteos humanos | ❌ Falta un set de fotos reales con conteo | [`docs/especificacion_demo.md`](docs/especificacion_demo.md) |

Con `FAENA_VISION_PROVEEDOR=mock`, la visión de la plataforma **no mira el video**: devuelve respuestas de ejemplo y se rotula «MODO DEMO – sin IA».

**Prueba con Bedrock real (19/12/2026, Windows, perfil `faena`)**, con un video de obra de 4 segundos:
- **Plataforma** (`/api/inventario/video`): funcionó de punta a punta. 1 llamada a Nova Lite con 5 fotos, US$ 0,00053. No contó nada, porque ese flujo agrupa por **carteles de sala** y el video no tenía ninguno.
- **Vision** (`bedrock_real.py`, con el catálogo de Corinto del PR 7): Nova Lite respondió por US$ 0,00026, pero el análisis **se cayó**. La respuesta no traía el campo `grupo` que exige el formato, y además nombró pernos A325 que no aparecen en el video, copiados del catálogo. Hay que corregir el prompt y la validación antes de usarlo en el demo.

## 4. Conocimiento visual y entrenamiento (plan)

Hoy **no hay ningún modelo entrenado ni ajustado** para esta obra: todos son preentrenados y se usan tal cual. El único ajuste (`apps/vision/piloto.py`) usó una foto y se evaluó sobre esa misma foto, así que no mide nada.

Plan propuesto, en este orden:
1. **Lista cerrada de los 41 materiales.** Dar a Vision y a Bedrock el vocabulario exacto de `materiales.csv` (nombres, sinónimos chilenos y cómo se ven), en vez de categorías genéricas. No requiere entrenar.
2. **Fotos de referencia.** Usar las fotos etiquetadas en Dataset Studio como ejemplos para cada material, priorizando ladrillo, cemento, malla ACMA, perfiles de acero, hormigón y paneles.
3. **Medir.** Comparar lo que cuentan los modelos con los conteos humanos ciegos de Studio, en fotos de días y ángulos distintos.
4. **Ajustar solo si hace falta.** Si con 1 a 3 no alcanza, ajustar un detector con esas fotos etiquetadas, separando las de entrenamiento de las de prueba por escena. Lo más difícil es contar material apilado.

## 5. Modelos en AWS

> **Provisional.** Estos son los modelos que usa el código hoy. Joaquín está evaluando cuáles conviene usar; la tabla se actualiza cuando termine.

Todos en la cuenta AWS de FAENA, región `us-east-2`, perfil `faena`.

| Rol | Modelo actual (provisional) | Dónde se usa | Precio Bedrock según el código (US$ por millón de tokens, entrada / salida) |
|---|---|---|---|
| Agente del recorrido (planifica y explica) | Amazon Nova Pro (`us.amazon.nova-pro-v1:0`) | `agente_recorrido.py` (`FAENA_AGENTE_MODELO`) | 0,80 / 3,20 |
| Visión del agente (identificar en cada foto) | Amazon Nova Pro | `agente_recorrido.py` (`FAENA_AGENTE_VISION`) | 0,80 / 3,20 |
| Segunda opinión ciega y conteo | Qwen3 VL 235B (`qwen.qwen3-vl-235b-a22b`) | `agente_recorrido.py` (`FAENA_AGENTE_VERIFICA`) | 0,53 / 2,66 |
| Inventario por salas | Amazon Nova Lite (`amazon.nova-lite-v1:0`) | Plataforma (por defecto) y `apps/vision/bedrock_real.py` | 0,06 / 0,24 |
| Árbitro y conteo por pila | Amazon Nova Pro | `apps/vision/identificacion.py`, cuando DINO y CLIP no coinciden | 0,80 / 3,20 |

Claude en Bedrock no está habilitado en la cuenta.

**Prueba de visión del 19/12/2026** (`scripts/evaluar_vision.py`, 10 fotos reales: patio con fierro, ladrillo, pino y sacos;
bodega con unos 30 sacos y bidones; 3 cuadros de un piso en obra; 5 interiores de oficina vacíos). Etiquetas a ojo de
Claude en `docs/vision_etiquetas_prueba.json`, por validar con conteo humano.

| Modelo | Aciertos | No vistos | Inventados | Sacos en bodega (≈30) | Sacos en patio (≈6) | US$ por 10 fotos |
|---|---:|---:|---:|---:|---:|---:|
| Nova Pro | 10 | 0 | 0 | 12 | 3 | 0,034 |
| Nova 2 Lite | 9 | 1 | 2 | 30 | 12 | 0,013 |
| Qwen3 VL 235B | 9 | 1 | 2 | 28 | 5 | 0,017 |
| Gemma 3 27B | 9 | 1 | 3 | 20 | 5 | 0,005 |

**Medición con conteo a mano (20/12/2026)**, 24 fotos de acopios de `datos/dataset_recorrido`: encontró los sacos en
13 de 14 fotos y el ladrillo en 13 de 13, e inventó 1 material en total. El conteo de sacos quedó dentro de ±25% en 8 de 13
fotos; falla en pallets envueltos en film, donde cuenta de más. Con el **conteo por consenso** (tres conteos
independientes, Python toma la mediana y marca para contar a mano cuando no coinciden) los sacos quedan dentro de ±25% en
11 de 13 fotos. Detalle en `datos/dataset_recorrido/README.md`.

Por eso el agente usa **Nova Pro para identificar** (no inventó nada y separó el fierro de los perfiles) y **Qwen3 VL para la
segunda opinión ciega y el conteo** de lo confirmado (en el conteo enfocado dio 24 sacos en bodega y 6 en el patio).
Ningún modelo inventó materiales en los interiores vacíos después de los ajustes (salvo Gemma, que no se usa).


Referencia de costo: el agente completo sobre el video de prueba de 4 segundos costó unos US$ 0,035. Un recorrido de 10 minutos con una foto cada 2 segundos debería quedar alrededor de US$ 0,5 a 1, según cuántas segundas opiniones pida el agente (estimado, no medido).

## 6. Cómo correrlo

Requisitos: [uv](https://docs.astral.sh/uv/) y Python 3.11 y 3.12 (uv los instala). Para Bedrock, AWS CLI con el perfil `faena` (`aws login --profile faena`).

**Todo junto (Vision, Plataforma y Studio), en macOS o Linux:**

```bash
scripts/descargar_modelos.sh --desde /ruta/a/una/copia/de/Vision/modelo
python3 iniciar.py            # o doble clic en "Iniciar FAENA.command"
```

El lanzador abre http://127.0.0.1:8875/. Deja la visión en Vision, donde Bedrock se autoriza video por video, y borra del entorno las claves AWS, Anthropic y Twilio. Todo escucha solo en `127.0.0.1`.

**En Windows** (probado el 19/12/2026 en Windows 11):
- `Iniciar-Windows.bat` llama al mismo lanzador, pero **no parte** si faltan los modelos de Vision (`apps/vision/modelo/`). Esos pesos no tienen descarga pública confirmada y hoy solo están en el Mac de Joaquín, así que hay que copiarlos de ahí. `descargar_modelos.sh` es un script bash: córrelo en Git Bash.
- La **plataforma sola** sí funciona en Windows, con Bedrock real. En PowerShell:

```powershell
cd apps\plataforma
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe run.py
```

  Abre http://127.0.0.1:8000/agente para el **agente del recorrido** (o /inventario para el inventario por salas). Para usarla desde el iPhone, antes de `run.py` define `$env:FAENA_PLATAFORMA_LAN="1"` y `$env:FAENA_PORT="8874"`.
- En Windows, el QR para el iPhone de **Vision** no aparece, porque Vision busca la IP de la wifi con un comando de macOS. El de la plataforma sí.

**Recorrido con el iPhone**, en la misma wifi:

```bash
cd apps/plataforma
FAENA_PLATAFORMA_LAN=1 FAENA_PORT=8874 .venv/bin/python run.py --demo     # macOS o Linux
```

Abre `http://127.0.0.1:8874/inventario` en el Mac y escanea el QR con el iPhone. Los pasos completos están en [`docs/camara_iphone.md`](docs/camara_iphone.md).

**Bedrock por defecto:** la plataforma usa Amazon Bedrock (Nova Lite) sin configurar nada. Si no hay claves ni `AWS_PROFILE` en el entorno, usa el perfil `faena`, y se detiene al llegar a US$ 20 en el mes. Para cambiar eso, copia `.env.example` (en la raíz) como `apps/plataforma/.env` y ajusta `FAENA_IA_TOPE_MES_USD`. Para no gastar nada, pon `FAENA_VISION_PROVEEDOR=mock`. Nunca subas `.env` a git.

**Carta Gantt** con otra fecha de inicio: `python scripts/generar_gantt.py --inicio AAAA-MM-DD`.

**Tests:** `scripts/correr_tests.sh` (plataforma, Studio y Vision) y `python -m unittest scripts/test_generar_gantt.py`.

---

## Repositorio

### Las tres aplicaciones

Hoy el **agente del recorrido vive en la Plataforma** (`/agente`) y ve con Amazon Bedrock. **Vision** es la detección local sin costo (necesita sus modelos descargados), y **Dataset Studio** junta las fotos etiquetadas y los conteos humanos con que se mide, y después se mejora, la visión.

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

1. Gasto con tope: la plataforma usa Bedrock por defecto con un tope mensual (US$ 20 si no se define otro); Vision pide autorización por video.
2. Una predicción de un modelo **nunca** vale como conteo humano ni valida un dato; tampoco mueve stock.
3. No se suben a git fotos de obra, videos, bases de datos, pesos de modelos ni credenciales (ver `.gitignore`).
4. Los servidores escuchan solo en este equipo (`127.0.0.1`), salvo que se active algo explícitamente.
5. Colaboración: ramas `fernando/…` y `joaquin/…`, y PR a `main` ([`AGENTS.md`](AGENTS.md)).

Modelos y licencias: [`docs/MODELOS_Y_LICENCIAS.md`](docs/MODELOS_Y_LICENCIAS.md). YOLO tiene licencia AGPL-3.0; hay que revisarla antes de un uso comercial.
