# ROHI, Inteligencia Operacional Constructiva

**Equipo El Rohi · Hack 2026 CChC (18 al 20 de diciembre de 2026) · track "Agentes para La Obra"**

Agente de recorrido de obra. En el código el sistema se llama FAENA (carpetas, variables `FAENA_*`).
Arquitectura y diagramas: [`docs/architecture.md`](docs/architecture.md).

El jefe de terreno camina la obra con la cámara del celular. El agente de IA de FAENA mira el video y le dice, partida por
partida de la semana, **qué materiales están, cuáles no se vieron y cuántos hay**, con la foto como evidencia.
Nadie llena planillas: se graba el recorrido y se recibe el resultado.

> **Obra del demo:** Obra Corinto, un galpón de albañilería y cubiertas. Presupuesto de $288.933.514, plazo de 6 meses.
> Especificación completa: [`docs/especificacion_demo.md`](docs/especificacion_demo.md).

---

## 1. Cómo trabaja el agente

Es un **agente**, no una secuencia fija: el LLM (Nova Pro) decide qué herramienta usar y cuándo; Python hace todos los
cálculos; cada paso queda en un registro auditable encadenado por hash. Se ve trabajando en vivo en la página `/agente`.

| Paso | Herramienta | Quién lo hace |
|---|---|---|
| Revisa qué partidas tocan esa semana en la carta Gantt y qué materiales llevan | `ver_plan` | Python sobre `datos/` |
| Saca fotos del video (elige cada cuántos segundos) | `preparar_fotogramas` | Python (OpenCV) |
| Mira cada foto y nombra los materiales de una lista cerrada | `analizar_fotogramas` | Nova Pro |
| Pide una **segunda opinión ciega** de lo dudoso y, si se confirma, lo **cuenta tres veces** | `verificar_material` | Qwen3 VL; Python toma la mediana |
| Arma el resultado por partida: está, no observado o revisar; contado y comprado por OC | `informe_final` | Python |

Reglas que no se negocian:
- **Nunca inventa** materiales, cantidades ni fechas. Todo sale de `datos/` o de lo que se vio en una foto.
- La segunda opinión es **ciega**: el segundo modelo no sabe qué se busca, porque preguntar "¿hay X?" hace que diga que sí.
- Si los conteos no coinciden, el informe dice **"cantidad aproximada, contar a mano"** en vez de dar un número.
- Antes del informe, el agente se controla a sí mismo: no cierra sin verificar los materiales esperados que vio.
- Tope de gasto por recorrido (US$ 3) y por mes.

## 2. Qué tan bien funciona

Medido el 20/12/2026 con 24 fotos de acopios contadas a mano ([`datos/dataset_recorrido`](datos/dataset_recorrido/README.md)):

| | Resultado |
|---|---|
| Sacos de cemento | encontrados en 13 de 14 fotos; conteo dentro de ±25% en 11 de 13 |
| Ladrillo | encontrado en 13 de 13 fotos; el conteo de pilas grandes todavía es débil y queda marcado para contar a mano |
| Materiales inventados | 1 en todo el set; ninguno en las fotos sin materiales |
| Costo | unos US$ 0,005 por foto; un recorrido de 10 minutos, alrededor de US$ 1 (estimado) |

La regla de conteo se ajustó con estas mismas fotos, así que hay que confirmarla con fotos nuevas. El fierro de
enfierradura se reconoce como tal y ya no se confunde con perfiles o planchas.

## 3. Modelos (Amazon Bedrock, región `us-east-2`, perfil `faena`)

| Rol | Modelo | Por qué |
|---|---|---|
| Planificar y explicar | Amazon Nova Pro | Usa bien las herramientas |
| Identificar materiales | Amazon Nova Pro | En la prueba de 4 modelos fue el único que no inventó nada |
| Segunda opinión y conteo | Qwen3 VL 235B | Cuenta mejor las pilas |

Se probaron también Nova 2 Lite y Gemma 3 27B (inventan más, no son tan precisas). Claude no está habilitado en la cuenta. Rekognition Custom
Labels se descartó: pide cientos de recuadros dibujados a mano y cuesta unos US$ 4 por hora encendido.

## 4. Cómo correrlo

Requisitos: [uv](https://docs.astral.sh/uv/), Python 3.12 y AWS CLI con el perfil `faena` (`aws login --profile faena`).

```powershell
cd apps\plataforma
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe run.py
```

En macOS o Linux es igual, con `.venv/bin/python`. Abre http://127.0.0.1:8000/agente.

- **Desde el iPhone en la misma wifi:** en `apps/plataforma/.env` pon `FAENA_PLATAFORMA_LAN=1` y `FAENA_PORT=8874`; la
  consola muestra el link con el código de acceso.
- **Desde cualquier red:** `cloudflared tunnel --url http://127.0.0.1:8874` da un link público; se le agrega
  `/agente?codigo=<código>`. El PC tiene que quedar prendido.
- **Gasto:** por defecto se detiene a los US$ 20 en el mes (`FAENA_IA_TOPE_MES_USD`). Para no gastar nada,
  `FAENA_VISION_PROVEEDOR=mock`. Ver [`.env.example`](.env.example). Nunca subas `.env` a git.
- **Medir de nuevo:** `python scripts/medir_dataset.py` (unos US$ 0,11).
- **Tests:** `.venv\Scripts\python.exe -m pytest` dentro de `apps/plataforma`.

## 5. Datos

| Archivo | Qué es |
|---|---|
| `datos/partidas.csv` | El presupuesto de la obra |
| `datos/gantt.csv` | La carta Gantt: qué partida toca cada semana |
| `datos/materiales.csv` | Los 41 materiales de la obra |
| `datos/material_partida.csv` | Qué materiales lleva cada partida y cuánto se compró por OC |
| `datos/dataset_recorrido/` | 25 fotos con conteo a mano, para medir y entrenar |

Todos los datos son sintéticos para el demo. Para agregar fotos al dataset: copiarlas a `fotos/` y agregar las filas a
`conteo.xlsx` (ver su README).

## 6. Repositorio

```
apps/plataforma   el agente (faena/agente_recorrido.py, obra_corinto.py), la página /agente, la cámara y los tests
apps/vision       detección local sin costo (Grounding DINO, SAM, YOLO, CLIP) y la demo en AWS de Joaquín (aws/)
apps/studio       Dataset Studio: catálogo, anotación y conteo humano ciego
datos/            la obra y el dataset
docs/             especificación del demo y documentos de cada app
scripts/          carta Gantt, modelos locales, tests
```

Fuera del alcance del demo: compras y OC, cotizaciones, valor ganado, control presupuestario y WhatsApp. Ese código sigue
en `apps/plataforma` (detalle en [`docs/ESTADO.md`](docs/ESTADO.md)).

Colaboración: ramas `fernando/…` y `joaquin/…`, con PR a `main` ([`AGENTS.md`](AGENTS.md)).
Modelos locales y licencias: [`docs/MODELOS_Y_LICENCIAS.md`](docs/MODELOS_Y_LICENCIAS.md) (YOLO es AGPL-3.0).
