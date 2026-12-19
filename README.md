# FAENA

**El problema:** en obra se pierde plata en materiales que se mueven, se acaban o quedan parados sin que nadie lo note.
**FAENA** lo detecta (recorridos en video, cámaras fijas, conversaciones con el equipo) y lo traduce a pesos y a acciones:
reponer, devolver un arriendo, frenar una compra o investigar una pérdida.

## Foco del demo (desde el 19/12/2026)

El demo se limita a una cosa en la **Obra Corinto** (galpón de albañilería y cubiertas): **el recorrido del jefe de terreno con la cámara del celular**. El agente identifica los materiales de cada partida, dice si están o no y los cuenta, vinculado a las partidas del presupuesto, la carta Gantt y el Last Planner.
Especificación completa, con lo que ya funciona y lo que falta: [`docs/especificacion_demo.md`](docs/especificacion_demo.md). Datos de la obra: [`datos/`](datos/README.md).

## Las tres aplicaciones

| App | Carpeta | Puerto (lanzador) | Qué hace |
|---|---|---|---|
| **Vision** (portada) | `apps/vision` | 8875 | Detección local en fotos y videos con Grounding DINO, SAM, YOLO y CLIP. Sin costo, en CPU |
| **Plataforma** | `apps/plataforma` | 8874 | Agente de abastecimiento: solicitudes, stock, compras por política, plata parada, inventario por video, registro auditable |
| **Dataset Studio** | `apps/studio` | 8876 | Catálogo de 138 materiales, anotación y conteo humano ciego, comparación de modelos contra la referencia humana |

`apps/studio/puente.py` lleva las vistas clave de Vision a Studio **como propuestas** (nunca como etiquetas humanas).

## Arranque

Requisitos: macOS o Linux, [uv](https://docs.astral.sh/uv/) y Python 3.11 y 3.12 (uv los instala).

```bash
scripts/descargar_modelos.sh --desde /ruta/a/una/copia/de/Vision/modelo   # o sin argumentos cuando las URL estén confirmadas
python3 iniciar.py            # o doble clic en "Iniciar FAENA.command"
```

El lanzador crea un entorno por app la primera vez y abre http://127.0.0.1:8875/. **Siempre arranca en modo demo**:
sin IA de pago, visión simulada en la plataforma y sin claves AWS, Anthropic ni Twilio en el entorno. Todo escucha solo en `127.0.0.1`.
Para reutilizar entornos existentes: `FAENA_PY_VISION`, `FAENA_PY_STUDIO` y `FAENA_PY_PLATAFORMA`.

Cada app también se puede iniciar sola: `apps/plataforma/run.py --demo`, `apps/vision/app.py` (puerto 8875), `apps/studio/run.py`.

## Tests

```bash
scripts/correr_tests.sh
```

Plataforma (pytest), Studio (pytest) y Vision (unittest), cada una con su entorno.

## Configuración

Copia `.env.example` como `.env` en `apps/plataforma/` (es la única app que lo lee). Nunca subas `.env` a git.
Para usar IA real: `FAENA_MODO=ia` + `ANTHROPIC_API_KEY`, y fija `FAENA_IA_TOPE_MES_USD` (tope de gasto mensual).

## Estado (resumen honesto)

- Los modelos de visión son **preentrenados usados tal cual**. No hay ningún modelo propio validado.
  El único ajuste (`piloto.py`, YOLO11n) usó una sola foto y se evaluó sobre esa misma foto: no mide precisión.
- El agente de compras decide dentro de una **política firmada** (OC automática bajo un monto; sobre eso, decisión humana)
  y deja cada acción en un registro encadenado por hash.
- Falta la evaluación independiente: conteos humanos en fotos de obras y días distintos (Dataset Studio).

Detalle: [`docs/ESTADO.md`](docs/ESTADO.md) · Modelos y licencias: [`docs/MODELOS_Y_LICENCIAS.md`](docs/MODELOS_Y_LICENCIAS.md)

## Reglas del proyecto

1. Sin gasto por defecto: toda llamada a un proveedor de pago se activa explícitamente y tiene tope.
2. Una predicción de un modelo **nunca** vale como conteo humano ni valida un dato; tampoco mueve stock.
3. No se suben a git fotos de obra, videos, bases de datos, pesos de modelos ni credenciales (ver `.gitignore`).
4. Los servidores escuchan solo en este equipo (`127.0.0.1`), salvo que se active algo explícitamente.

## Estructura

```
apps/plataforma   agente, herramientas, recorrido, inventario por video, panel web, tests
apps/vision       detector, segmentos, conteo de tablas, seguimiento, portal, tests (modelo/ se descarga)
apps/studio       API de dataset, anotador, conteo ciego, comparación, catálogo, puente, tests
datos/            materiales, partidas, vínculo material-partida y carta Gantt de la obra del demo
docs/             especificación del demo, estado, modelos y licencias, y la documentación de cada app
scripts/          descargar modelos, preparar el dataset de ladrillos, generar la carta Gantt, correr tests
```
