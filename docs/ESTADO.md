# Estado de FAENA (auditoría del 19/12/2026)

## 1. El agente de abastecimiento (`apps/plataforma/faena/agente.py`)

**Dos modos** (variable `FAENA_MODO`, ver `faena/config.py`):

- `demo` (por defecto, y el que usa el lanzador) → `AgenteDemo`: **sin IA**. `parser_demo.py` detecta la intención
  (solicitud, cotizaciones, retiro de bodega, estado, plata parada) y ejecuta un plan escrito con reglas, usando las mismas
  herramientas reales. Se rotula «Modo demo – sin IA».
- `ia` → `AgenteIA`: llama a la API de Anthropic (`FAENA_LLM_MODEL`, por defecto `claude-sonnet-5-5`) con **tool calling**.
  El modelo elige herramientas; el código las ejecuta y le devuelve el resultado. Máximo `FAENA_MAX_ITER` pasos (12).
  Si la conversación pasa de 40 mensajes se reinicia (los datos viven en la base, no en el chat).

**Herramientas** (21, `faena/herramientas.py`, diccionario `HERRAMIENTAS`): contexto y catálogo, stock y reservas,
duplicados, solicitudes, selección de proveedores por costo total puesto en obra, comparación de cotizaciones, órdenes de
compra, riesgo de entrega, salidas y recepciones de bodega, autorizaciones, alertas, monitor, cámaras y plata parada
(arriendos ociosos, material quieto).

**Control:**

- El agente no decide la plata: decide la **política firmada** guardada en la base (`faena/semilla.py`, `POLITICA`).
  Una OC bajo `umbral_oc_automatica_clp` (1.000.000 en la demo) se emite «por política»; sobre eso queda como
  **decisión de un toque** para una persona. Una salida de bodega a una partida no autorizada se bloquea.
  Un arriendo ocioso se devuelve solo si la partida terminó; si no, decide una persona.
- El prompt prohíbe inventar precios, stock, fechas o cantidades: todo dato sale de una herramienta.
- **Auditoría:** `faena/eventos.py` registra cada percepción, plan, herramienta y respuesta en una tabla de solo agregar,
  con el hash del evento anterior (`verificar_cadena` detecta cualquier alteración).
- **Gasto:** `faena/uso_ia.py` registra tokens y costo de cada llamada; `FAENA_IA_TOPE_MES_USD` detiene la IA al llegar al tope.

## 2. La visión

| Parte | Qué usa | Costo |
|---|---|---|
| Inventario por video, recorrido (`apps/plataforma`) | Amazon Bedrock Nova Lite o Claude, según `FAENA_VISION_PROVEEDOR` (por defecto `mock`) | pago solo si se activa |
| Cámaras fijas (`faena/camaras.py`) | OpenCV: diferencia de píxeles entre días. Sin IA | 0 |
| FAENA Vision (`apps/vision`) | Grounding DINO, SAM, YOLO (COCO), CLIP; `conteo.py` busca cantos de tablas con líneas + SAM | 0 (local, CPU) |
| `apps/vision/vision.py` | Nova Lite por AWS CLI, solo con `--autorizar-una-inferencia` | pago, manual |

## 3. ¿Está entrenado?

No. Todos los modelos son **preentrenados usados tal cual**. La única excepción es experimental: `apps/vision/piloto.py`
ajusta YOLO11n con **una sola foto** de bodega (35 cajas provisionales: bidón, saco, balde; 36 pasos, capas base congeladas)
y `evaluar_piloto.py` lo evalúa **sobre la misma foto**. Eso no mide precisión. El dataset público de ladrillos está
preparado (`scripts/preparar_ladrillos.py`) pero no se entrenó nada con él.

## 4. Qué falta y qué mejorar

1. **Medir antes de afinar.** Conteos humanos ciegos (Dataset Studio) en 50–100 fotos de obras, días y ángulos distintos,
   agrupadas por escena para no mezclar entrenamiento y prueba. Caso inicial: `obra-01`, recorte 180,224–317,352 (pendiente).
2. **Contar lo apilado.** Nova Lite reconoce pero cuenta mal las pilas. Camino: DINO para ubicar la pila, SAM / `conteo.py`
   para los cantos, comparado contra el conteo humano. Recién con ese dataset tiene sentido entrenar un detector propio.
3. **Diferencias confiables entre videos.** No marcar como perdido lo que solo quedó fuera de cuadro: comparar solo salas con
   cobertura comparable (ya se informa `salas_sin_comparar`) y exigir evidencia en ambos recorridos.
4. **Cada diferencia, una acción**: reponer, devolver arriendo o investigar, con el monto y quién decide (la política).
5. **Licencias**: confirmar orígenes de los pesos y decidir sobre AGPL-3.0 (YOLO) antes de un uso comercial.

## 5. Cambios hechos al armar este repositorio

- Rutas entre apps por variables (`FAENA_INVENTARIOS_DIR`, `FAENA_VISION_JOBS`) con valores por defecto dentro de `apps/`.
- La plataforma escucha en `127.0.0.1` por defecto (antes `0.0.0.0`); Docker publica solo en `127.0.0.1:8000`.
- Vision ya no abre el acceso por wifi (puerto 8877) salvo `FAENA_VISION_LAN=1`.
- El nombre del bucket, la región, la clave S3 de prueba y el perfil AWS salieron del código a variables de entorno.
- La foto de muestra de Vision es opcional (`apps/vision/muestras/`).
- `puente.py` importa las cajas de DINO como zonas y las de YOLO como unidades (antes todo como zonas).
- El lanzador apunta a `apps/*` y permite reutilizar entornos con `FAENA_PY_*`.
